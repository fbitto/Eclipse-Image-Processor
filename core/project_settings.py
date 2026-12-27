"""Versioned JSON processing settings; source pixels remain in the original file."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile

FORMAT='eclipse-image-processor-settings'
VERSION=5


class MissingSourceImage(FileNotFoundError):
    """Valid settings envelope whose original image needs to be located."""
    def __init__(self, source, settings):
        super().__init__(f'Original image not found: {source}')
        self.source = source
        self.settings = settings


def write_settings(output_path, source_path, settings, parameters, display, *, relative_to=None):
    from .image_data import recipe_parameters
    destination=Path(output_path).with_suffix('.json')
    from .export_paths import protect_source
    protect_source([destination], source_path)
    source=Path(source_path).resolve()
    try:
        relative=Path(os.path.relpath(source, Path(relative_to or destination.parent).resolve())).as_posix()
    except ValueError:
        relative=None
    document=dict(format=FORMAT,version=VERSION,source=str(source),
        source_relative=relative,
        settings=settings,parameters=recipe_parameters(parameters),display=display)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=destination.parent,
                prefix='.'+destination.stem+'-',suffix='.json.tmp',delete=False) as stream:
            temporary=Path(stream.name)
            json.dump(document,stream,indent=2,ensure_ascii=False,allow_nan=False)
            stream.write('\n')
            stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,destination)
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
    return destination


def read_settings(path, *, source_override=None, allow_companion=False):
    """Return the source and controls, or defer a CoronaHDR companion to the loader."""
    path=Path(path)
    if path.stat().st_size>2*1024**2:
        # Compressed CoronaHDR masks can exceed the project size limit.
        if allow_companion and path.name.endswith('_settings.json'):
            return path, None
        raise ValueError('Settings JSON is too large')
    data=json.loads(path.read_text(encoding='utf-8'))
    if allow_companion and isinstance(data, dict) and data.get('format') == 'coronahdr-eip':
        return path, None
    if not isinstance(data,dict) or data.get('format')!=FORMAT:
        raise ValueError('Not a supported Eclipse Image Processor settings file')
    if type(data.get('version')) is not int or data['version']!=VERSION:
        raise ValueError(f'Unsupported settings version; expected version {VERSION}')
    if not isinstance(data.get('settings'),dict) or not isinstance(data.get('source'),str):
        raise ValueError('Settings JSON has no controls or source image')
    candidates=[]
    relative=data.get('source_relative')
    if source_override is not None:
        candidates.append(Path(source_override))
    else:
        if isinstance(relative,str):
            candidates.append(path.parent/relative)
            # Older Windows recipes used backslashes; retain literal POSIX names first.
            candidates.append(path.parent/relative.replace('\\','/'))
        candidates.append(Path(data['source']))
    source=next((p.resolve() for p in candidates if p.is_file()),None)
    if source is None:
        raise MissingSourceImage(str(source_override) if source_override is not None else data['source'],data['settings'])
    if source.suffix.lower()=='.json':
        raise ValueError('Settings source must be an image, not another JSON file')
    return source,data['settings']


def normalize_v4(settings, *, background_limits, input_options):
    """Import current v4 recipes without reinterpreting selector indices."""
    if not isinstance(settings,dict):return settings
    result=deepcopy(settings)
    values=result.get('controls',{})
    if not isinstance(values,dict):return result
    for name, old_limit in (('sl_background_radius', 300), ('sl_background_grid', 40)):
        record = values.get(name)
        if isinstance(record, dict) and type(record.get('value')) is int:
            limit = background_limits[name]
            if limit < record['value'] <= old_limit:
                record['value'] = limit
    for retired in ('chk_calibrate_colour', 'chk_color_correction', 'sl_warmth',
                    'sl_general_warmth', 'chk_reduce_green_sky', 'sl_green_reduction'):
        values.pop(retired, None)
    old=values.get('combo_input_state')
    if isinstance(old,dict):
        mapping={(0,'Input: linearity unspecified'):'linear',(1,'Input: linear'):'linear',
                 (2,'Input: already stretched / nonlinear'):'nonlinear'}
        state=(mapping.get((old.get('value'),old.get('text')))
               if type(old.get('value')) is int and isinstance(old.get('text'),str) else None)
        if state is not None:
            index, label = input_options[state]
            values['combo_input_state']=dict(kind=old.get('kind'),value=index,
                                             text=label)
    if 'ui_mode' not in result:
        advanced=values.get('chk_advanced',{})
        result['ui_mode']='expert' if isinstance(advanced,dict) and advanced.get('value') is True else 'standard'
    sections=result.get('sections',{})
    if isinstance(sections,dict) and isinstance(sections.get('sec_achf'),dict) and sections['sec_achf'].get('active') is False:
        # Old include flags under a disabled parent were not active filters.
        for name,record in values.items():
            if name=='chk_achf_adaptive' or (name.startswith('achf_ael_controls.') and name.endswith('.enabled')):
                if isinstance(record,dict) and record.get('kind')=='check' and type(record.get('value')) is bool:
                    record['value']=False
        for name,record in sections.items():
            if name.startswith('sec_achf_') and isinstance(record,dict) and type(record.get('active')) is bool:
                record['active']=False
    return result
