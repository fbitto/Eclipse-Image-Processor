"""Capture raw UI ticks, including hidden/advanced controls and ACHF panels."""
from dataclasses import asdict
from core.export_crop import ExportCrop
from core.source_crop import SourceCrop
import math
from core.filter_settings import RESET_OPACITIES
from core.project_settings import normalize_v4
from PySide6.QtWidgets import QAbstractButton,QComboBox,QSlider
from .components import CollapsibleSection


def controls(window):
    result={}
    def visit(key,value):
        if isinstance(value,(QSlider,QAbstractButton,QComboBox)):
            result[key]=value
        elif isinstance(value,(list,tuple)):
            for index,item in enumerate(value):visit(f'{key}.{index}',item)
        elif isinstance(value,dict):
            for name,item in value.items():visit(f'{key}.{name}',item)
    for name,value in vars(window).items():
        if name.startswith(('sl_','chk_','combo_','achf_ael_controls')) or name == 'btn_psb_preview':
            visit(name,value)
    return result


def _selector_text(name, widget, index):
    # Version 5 readers validate the original label as well as the index.
    if name == 'combo_layers_format' and widget.itemData(index) == 'psb':
        return 'Photoshop · PSB (16-bit layers)'
    return widget.itemText(index)


def capture_settings(window):
    values={}
    for name,widget in controls(window).items():
        if isinstance(widget,QSlider):values[name]=dict(kind='slider',value=widget.value())
        elif isinstance(widget,QAbstractButton):values[name]=dict(kind='check',value=widget.isChecked())
        else:
            index = widget.currentIndex()
            values[name] = dict(kind='combo', value=index, text=_selector_text(name, widget, index))
    sections={name:dict(active=widget.is_filter_active(),expanded=widget.is_expanded)
        for name,widget in vars(window).items() if isinstance(widget,CollapsibleSection)}
    # Keep untouched projects readable by versions with strict widget lists.
    for key in ('chk_natural_prominences', 'chk_prominence_fine_tones', 'chk_fnrgf_adaptive_fade'):
        if not values[key]['value']:
            del values[key]
    if not values['sl_limb_width']['value']:
        del values['sl_limb_width']
    if not sections['sec_limb']['expanded']:
        del sections['sec_limb']
    crop = window.export_crop.selection
    paused = window.export_crop.paused
    source_crop = window.source_crop
    hidden = window.background.hidden_samples
    from copy import deepcopy
    profiles = getattr(window, 'radial_profiles', {})
    contrast = getattr(window, 'radial_contrast', {})
    return dict(**({'radial_profiles': deepcopy(profiles)} if profiles else {}),
                **({'radial_contrast': deepcopy(contrast)} if contrast else {}),
                **({'source_crop': asdict(source_crop)} if source_crop and (hidden or paused or not source_crop.entire) else {}),
                **({'paused_export_crop': asdict(paused)} if paused else {}),
                **({'hidden_background_samples': [list(p) for p in hidden]} if hidden else {}),
                **({'export_crop': asdict(crop)} if crop else {}),
                limb=window.limb.snapshot(), background_samples=([list(p) for p in window.background.points] if window.background.points is not None else None),controls=values,sections=sections,
                geometry={key:getattr(window,'txt_'+key).value_text() for key in ('x','y','r')},
                auto_calculate=window.auto_calculate,ui_mode=window.ui_level.currentData())



def filter_widgets(window):
    from core.layer_engine import ORDER
    sections=[getattr(window,'sec_'+name) for name in (*ORDER,'achf')]
    sections += list(getattr(window,'achf_cards',{}).values())
    sections.append(window.sec_limb)
    return {name:widget for name,widget in controls(window).items()
            if any(section.isAncestorOf(widget) for section in sections)}


def initialize_filter_defaults(window):
    """Capture opacity-only defaults; Linear Light keeps its independent Gain."""
    from core.layer_engine import ORDER
    settings=capture_settings(window)
    names=filter_widgets(window)
    values={name:record for name,record in settings['controls'].items() if name in names}
    values['sl_limb_width'] = dict(kind='slider', value=0)
    values['chk_fnrgf_adaptive_fade'] = dict(kind='check', value=False)
    for name in ORDER+('achf',):
        values['sl_'+name+'_opacity']['value']=getattr(RESET_OPACITIES, name)
    values['sl_larson_sekanina_str']['value']=25
    for variant in window.achf_ael_controls:
        values[f'achf_ael_controls.{variant}.opacity']['value']=RESET_OPACITIES.achf
        values[f'achf_ael_controls.{variant}.enabled']['value']=False
    values['chk_achf_adaptive']['value']=False
    values['sl_wow_scales']['value']=8
    values['sl_wow_noise_floor']['value']=30
    for name,index in (('combo_wow_bilateral',2),('combo_achf_variant',2)):
        values[name]=dict(kind='combo',value=index,text=names[name].itemText(index))
    window._filter_defaults=values
    for name,record in values.items():
        if record['kind']=='slider':names[name].setProperty('reset_value',record['value'])
    reset_filter_defaults(window,ael=False)


def reset_filter_defaults(window, *, ael=False):
    """Never carry filter edits or inclusion flags from the preceding image/project."""
    from core.layer_engine import ORDER
    widgets=filter_widgets(window)
    previous=window.auto_calculate
    window.auto_calculate=False
    try:
        values=window._filter_defaults
        for name,record in values.items():
            if record['kind']=='combo':widgets[name].setCurrentIndex(record['value'])
        for _ in range(2):
            for name,record in values.items():
                if record['kind']=='slider':
                    widget=widgets[name]
                    if name=='sl_fnrgf_rmax' or name.startswith('sl_mgn_sigmas.'):
                        widget.setMaximum(max(widget.maximum(),record['value']))
                    widget.setValue(record['value'])
        for name,record in values.items():
            if record['kind']=='check':widgets[name].setChecked(record['value'])
        for variant in ('ael_iso_04','ael_angular_4'):
            window.achf_ael_controls[variant]['enabled'].setChecked(ael)
        for name in ORDER+('achf',):
            section=getattr(window,'sec_'+name)
            section.chk_active.setChecked(ael and name in ('fnrgf','mgn','wow','achf'))
        window.update_wow_controls()
    finally:
        window.auto_calculate=previous
        window.recalculation_timer.stop()
        window.presentation_timer.stop()


def apply_basic_starter(window):
    """Apply the reviewed six-layer recipe once, after first-image heuristics."""
    previous=window.auto_calculate
    window.auto_calculate=False
    try:
        for name,index in (('combo_fnrgf_mode',1),('combo_tangential_encoding',1)):
            getattr(window,name).setCurrentIndex(index)
        for name,value in (('fnrgf_opacity',15),('fnrgf_rad',10),('fnrgf_rmax',126),
                           ('fnrgf_bin_px',2),('fnrgf_ord',16),('fnrgf_seg',6),
                           ('wow_noise_reduction',30)):
            slider=getattr(window,'sl_'+name)
            slider.setMaximum(max(slider.maximum(),value))
            slider.setValue(value)
            slider.setProperty('reset_value',value)
        window.chk_statistics_separate_ael.setChecked(True)
        for variant in ('ael_iso_04','ael_angular_4'):
            controls=window.achf_ael_controls[variant]
            controls['encoding'].setCurrentIndex(1)
            controls['contrast'].setValue(30)
            controls['contrast'].setProperty('reset_value',30)
        from core.layer_engine import ORDER
        for name in ORDER+('achf',):
            getattr(window,'sec_'+name).chk_active.setChecked(
                name in ('nafe','nrgf','wow','tangential','achf'))
    finally:
        window.auto_calculate=previous
        window.recalculation_timer.stop()
        window.presentation_timer.stop()


def validate_settings(window,settings):
    """Normalize once and validate the resulting records against the active widgets."""
    combo = window.combo_input_state
    settings = normalize_v4(settings, background_limits={
        name: getattr(window, name).maximum() for name in ('sl_background_radius', 'sl_background_grid')
    }, input_options={combo.itemData(i): (i, combo.itemText(i)) for i in range(combo.count())})
    from core.radial_profile import validate_profiles
    if isinstance(settings, dict):
        validate_profiles(settings.get('radial_profiles', {}))
        validate_profiles(settings.get('radial_contrast', {}), contrast=True)
    optional_crops = {'radial_profiles', 'radial_contrast', 'export_crop', 'paused_export_crop', 'source_crop', 'hidden_background_samples'}
    if not isinstance(settings,dict) or set(settings) - optional_crops != {'limb','background_samples','controls','sections','geometry','auto_calculate','ui_mode'}:
        raise ValueError('Settings do not match the current format')
    source_crop = SourceCrop.read(settings['source_crop']) if 'source_crop' in settings else None
    if 'paused_export_crop' in settings:
        if source_crop is None:
            raise ValueError('Paused export crop requires source dimensions')
        source_crop.export_frame(settings)
    elif 'export_crop' in settings:
        ExportCrop.read(settings['export_crop'])
    if settings['ui_mode'] not in ('basic','standard','expert'):
        raise ValueError('Unknown interface level')
    widgets=controls(window)
    values=settings.get('controls')
    if isinstance(values,dict):
        values={k:v for k,v in values.items() if k != 'sl_achf_background'}
    optional={'sl_dark_structure_amount','sl_dark_structure_layers','sl_dark_structure_iterations'} | set(filter_widgets(window)) | {'combo_normalization_mode','chk_statistics_separate_ael','btn_psb_preview','chk_prominences','sl_prominence_exposure','combo_background_degree','sl_prominence_saturation','sl_prominence_contrast','sl_prominence_edge_softness'}
    post = {'chk_nxt_post', 'sl_nxt_post_intensity', 'sl_nxt_post_colour'}
    if isinstance(values, dict) and not post.intersection(values):
        optional.update(post)
    nxt = {'chk_nxt', 'sl_nxt_intensity', 'sl_nxt_colour'}
    if isinstance(values, dict) and not nxt.intersection(values):
        optional.update(nxt)
    optional.update(('chk_natural_prominences', 'chk_prominence_fine_tones'))
    optional.update(('chk_neutral_grade', 'sl_corona_temperature', 'sl_sky_temperature', 'sl_sky_level'))
    optional.update(('chk_rgb_protect_edge', 'chk_rgb_alignment', 'chk_atmospheric_gradient', 'sl_gradient_strength', 'sl_gradient_angle'))
    optional.update(f'sl_rgb_offsets.{i}' for i in range(4))
    if (not isinstance(values,dict) or set(values)-set(widgets) or
            set(widgets)-set(values)-optional):
        raise ValueError('Settings controls do not match this application version')
    for name,record in values.items():
        if not isinstance(record,dict):raise ValueError(f'Invalid control: {name}')
        widget=widgets[name];value=record.get('value')
        kind='slider' if isinstance(widget,QSlider) else 'check' if isinstance(widget,QAbstractButton) else 'combo'
        expected=bool if kind=='check' else int
        if record.get('kind')!=kind or type(value) is not expected:
            raise ValueError(f'Invalid control value: {name}')
        if name.startswith('sl_prominence_') and not widget.minimum() <= value <= widget.maximum():
            raise ValueError('Invalid prominence slider value')
        if name == 'sl_limb_width' and not widget.minimum() <= value <= widget.maximum():
            raise ValueError('Invalid lunar transition width')
        legacy_wow = name=='combo_wow_bilateral' and record.get('text') in {
            0: ('Standard WOW',), 1: ('Edge-aware WOW (adjustable bilateral)',),
            2: ('AEL bilateral',)}.get(value, ())
        if kind=='combo' and (not 0<=value<widget.count() or (_selector_text(name, widget, value)!=record.get('text') and not legacy_wow)):
            raise ValueError(f'Unknown selector value: {name}')
        if kind=='slider' and not -10**9<=value<=10**9:
            raise ValueError(f'Invalid slider value: {name}')
    limb = settings['limb']
    if (not isinstance(limb, dict) or set(limb) != {'mode', 'axes', 'coverage', 'model', 'protect'}
            or limb['mode'] not in ('auto', 'manual', 'ellipse', 'circle', 'contour', 'conservative')
            or (limb['model'] is None and (limb['coverage'] or limb['mode'] != 'auto'))):
        raise ValueError('Invalid lunar boundary mode')
    axes = limb.get('axes')
    if (type(limb.get('protect')) is not bool or type(limb.get('coverage')) is not bool or not isinstance(axes, list) or len(axes) != 5
            or any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1e6 for v in axes)
            or min(axes[2:4]) < .001):
        raise ValueError('Invalid lunar ellipse')
    geometry=settings.get('geometry',{})
    try:
        coords=[float(geometry[key]) for key in ('x','y','r')]
    except (KeyError,ValueError,TypeError):raise ValueError('Invalid saved disk geometry')
    if not all(math.isfinite(v) for v in coords) or coords[2]<=0:raise ValueError('Saved disk radius must be positive')
    if type(settings.get('auto_calculate')) is not bool:raise ValueError('Invalid automatic calculation mode')
    points=settings.get('background_samples')
    if points is not None:
        if (not isinstance(points,(list,tuple)) or len(points)>5000 or any(
                not isinstance(p,(list,tuple)) or len(p)!=2 or any(type(v) is not int or v<0 or v>10**9 for v in p)
                for p in points)):
            raise ValueError('Invalid background sample coordinates')
    if 'hidden_background_samples' in settings:
        hidden = settings['hidden_background_samples']
        if (source_crop is None or points is None or not isinstance(hidden, list)
                or len(hidden) + len(points) > 5000):
            raise ValueError('Invalid hidden sky samples')
        # Each record stores the original order and absolute native coordinates.
        used = {(x + source_crop.x, y + source_crop.y) for x, y in points}
        last = -1
        for record in hidden:
            if (not isinstance(record, list) or len(record) != 3 or
                    any(type(value) is not int for value in record)):
                raise ValueError('Invalid hidden sky sample record')
            index, x, y = record
            if (not last < index < 5000 or (x, y) in used or
                    not 0 <= x < source_crop.original_width or not 0 <= y < source_crop.original_height):
                raise ValueError('Invalid hidden sky sample position')
            used.add((x, y))
            last = index
    sections=settings.get('sections')
    expected={n for n,w in vars(window).items() if isinstance(w,CollapsibleSection)}
    optional_sections={name for name in expected if name != 'sec_geo'}
    if (not isinstance(sections,dict) or set(sections)-expected or expected-set(sections)-optional_sections):
        raise ValueError('Invalid saved filter sections')
    for record in sections.values():
        if not isinstance(record,dict) or any(type(record.get(k)) is not bool for k in ('active','expanded')):
            raise ValueError('Invalid saved filter activation')
    return settings


def restore_settings(window,settings, *, source_shape=None):
    """Apply a recipe atomically, including ranges changed by selector callbacks."""
    settings = validate_settings(window, settings)
    previous=capture_settings(window)
    ranges={name:(widget.minimum(),widget.maximum()) for name,widget in controls(window).items()
            if isinstance(widget,QSlider)}
    window._restoring_settings=True
    previous_shape=window.full_raw_image.shape if window.full_raw_image is not None else (5120,5120)
    window._restoring_source_shape=source_shape if source_shape is not None else previous_shape
    try:
        _apply_settings(window,settings)
    except Exception:
        window._restoring_source_shape=previous_shape
        _apply_settings(window,previous)
        for name,(minimum,maximum) in ranges.items():
            controls(window)[name].setRange(minimum,maximum)
        raise
    finally:
        del window._restoring_source_shape
        window._restoring_settings=False
        window.recalculation_timer.stop()
        window.presentation_timer.stop()


def _apply_settings(window,settings):
    from copy import deepcopy
    window.radial_profiles = deepcopy(settings.get('radial_profiles', {}))
    window.radial_contrast = deepcopy(settings.get('radial_contrast', {}))
    window.export_crop.restore_project(window._restoring_source_shape, settings)
    widgets=controls(window)
    values={k:v for k,v in settings['controls'].items() if k != 'sl_achf_background'}
    previous=window.auto_calculate
    window.auto_calculate=False
    try:
        from .nxt_controls import reset
        reset(window)
        reset_filter_defaults(window,ael=False)
        if 'combo_nrgf_partial_annuli' not in values:
            window.combo_nrgf_partial_annuli.setCurrentIndex(0)
        # Projects predating the edge selector used classic Gaussian means.
        for variant, controls_for_variant in window.achf_ael_controls.items():
            if 'edges' in controls_for_variant and f'achf_ael_controls.{variant}.edges' not in values:
                edges = controls_for_variant['edges']
                edges.setCurrentIndex(edges.findData('classic'))
        window.combo_background_degree.setCurrentIndex(0)
        window.btn_psb_preview.setChecked(True)
        window.chk_statistics_separate_ael.setChecked(False)
        window.combo_normalization_mode.setCurrentIndex(0)
        window.prominence_view.setCurrentIndex(0)
        window.chk_prominences.setChecked(False)
        window.chk_natural_prominences.setChecked(False)
        window.chk_prominence_fine_tones.setChecked(False)
        window.sl_prominence_exposure.setValue(-200)
        window.sl_prominence_saturation.setValue(65)
        window.sl_prominence_contrast.setValue(20)
        window.sl_prominence_edge_softness.setValue(30)
        window.sl_dark_structure_amount.setValue(0)
        window.sl_dark_structure_layers.setValue(8)
        window.sl_dark_structure_iterations.setValue(1)
        window.chk_neutral_grade.setChecked(True)
        window.sl_corona_temperature.setValue(0)
        window.sl_sky_temperature.setValue(0)
        window.sl_sky_level.setValue(100)
        window.reset_corona_colour()
        window.background.restore_samples(settings)
        window.background.dirty=window.background.base is not None
        window.limb.restore(settings['limb'])
        for key,value in settings['geometry'].items():getattr(window,'txt_'+key).setText(value)
        # Selector callbacks establish slider ranges and variant-panel visibility.
        for name,record in values.items():
            if record['kind']=='combo':widgets[name].setCurrentIndex(record['value'])
        # Resolve linked filter bounds after the selectors and geometry.
        for _ in range(2):
            for name,record in values.items():
                if record['kind']=='slider':
                    widget=widgets[name]
                    if name=='sl_fnrgf_rmax' or name.startswith('sl_mgn_sigmas.'):widget.setMaximum(max(widget.maximum(),record['value']))
                    widget.setValue(record['value'])
        for name,record in values.items():
            if record['kind']=='check':widgets[name].setChecked(record['value'])
        if 'sec_limb' not in settings['sections'] and window.sec_limb.is_expanded:
            window.sec_limb.toggle_expanded()
        for name,record in settings['sections'].items():
            section=getattr(window,name)
            # ACHF inclusion is canonical in controls; cards persist expansion only.
            if section.chk_active is not None and section not in window.achf_cards.values():
                section.chk_active.setChecked(record['active'])
            if section.is_expanded!=record['expanded']:section.toggle_expanded()
        for name,record in values.items():
            if record['kind']=='slider' and widgets[name].value()!=record['value']:
                raise ValueError(f'Saved value is outside the supported range: {name}')
        from PySide6.QtCore import QSignalBlocker
        from .ui_levels import sync_achf_master
        sync_achf_master(window)
        with QSignalBlocker(window.ui_level):
            window.ui_level.setCurrentIndex(window.ui_level.findData(settings['ui_mode']))
        window.apply_ui_level(recalculate=False)
        window.auto_calculate=settings['auto_calculate']
        window.btn_auto_calc.setChecked(window.auto_calculate)
        window.btn_auto_calc.setText('Auto Calculate' if window.auto_calculate else 'Man Calc')
        window.btn_recalc.setVisible(not window.auto_calculate)
    except Exception:
        window.auto_calculate=previous
        raise
    finally:
        window.recalculation_timer.stop()
        window.presentation_timer.stop()
