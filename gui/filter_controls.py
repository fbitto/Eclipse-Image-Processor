"""Additional numerical controls with explicit physical units and conversions."""
from PySide6.QtWidgets import QCheckBox, QLabel
from core.filter_settings import MGN
from .components import OpacitySlider, ScrollSafeComboBox
from .factories import create_slider_float, create_slider, update_slider_display, set_parameter_title

# attribute, recipe key, title, min, max, default, divisor, help
CONTROLS = {
    'nafe': [
        ('nafe_sigma', 'nafe_sigma', 'Gate sigma (working units)', 1, 1000000, 10000, 1000000., 'Enter the noise threshold in linear working-image units. Rescale it if the input units change. Display exposure has no effect on this value.'),
        ('nafe_noise_multiple', 'nafe_noise_multiple', 'Noise multiplier', 20, 120, 120, 10., 'Multiply the measured noise to set the automatic threshold. Larger values suppress more weak variations. AEL starts at 12.'),
        ('nafe_noise_region', 'nafe_noise_region', 'Noise region starts (R)', 10, 100, 40, 10., 'Measure noise beyond this solar radius. With fewer than 20,000 usable pixels there, EIP uses the outermost fifth of observed pixels and records the fallback.'),
        ('nafe_noise_smooth', 'nafe_noise_smooth', 'Noise residual sigma (native px)', 10, 320, 40, 10., 'Set the Gaussian width in native pixels for estimating noise from small fluctuations. Adjust the equalization window separately.')],
    'nrgf': [
        ('nrgf_min_count', 'nrgf_min_count', 'Minimum samples per ring', 2, 128, 12, 1., 'Reject rings with fewer observed pixels than this. The radial model needs at least four usable rings in a row.'),
        ('nrgf_smooth_bins', 'nrgf_smooth_bins', 'Profile smoothing (rings)', 0, 100, 0, 10., 'Smooth the radial brightness model across neighboring rings. Zero keeps the original profile. Excessive smoothing can distort curved profiles.')],
    'fnrgf': [
        ('fnrgf_smooth', 'fnrgf_smooth', 'Model smoothing (preview px)', 0, 640, 80, 10., 'Smooth the radial model in Continuous mode. Compatible uses a quadratic fit and Revised uses a quartic fit. The width scales from preview to native pixels. Zero turns smoothing off.'),
        ('fnrgf_fade', 'fnrgf_fade', 'Boundary fade (preview px)', 0, 1280, 80, 10., 'Fade Continuous FNRGF at both radial limits. Increase the width for a gentler transition. Zero gives a hard edge. EIP scales preview pixels for export.'),
        ('fnrgf_ridge', 'fnrgf_ridge', 'Harmonic regularization', 0, 1000, 10, 1000., 'Reduce fine angular variations in the Continuous fit. Increase this to stabilize partly covered rings. Zero removes the penalty.'),
        ('fnrgf_floor', 'fnrgf_floor', 'Minimum width fraction', 0, 100, 5, 100., 'Limit contrast gain in nearly uniform rings. Set the minimum brightness spread as a fraction of a typical ring’s spread.'),
        ('fnrgf_robust', 'fnrgf_robust', 'Robust fit iterations', 0, 5, 2, 1., 'Reduce the influence of unusual sectors by repeating the Continuous fit. Zero keeps the initial fit.'),
        ('fnrgf_min_pixels', 'fnrgf_min_pixels', 'Minimum samples per sector', 1, 32, 1, 1., 'Ignore sectors with too few observed pixels. Each spread estimate needs at least two samples. A ring needs three such sectors to contribute detail.'),
        ('fnrgf_mean_tail', 'fnrgf_mean_tail', 'Highest-harmonic mean weight', 0, 100, 0, 100., 'Lower this weight to smooth the finest variations in brightness around each ring. A value of 1 keeps the highest retained harmonic at full strength.'),
        ('fnrgf_width_tail', 'fnrgf_width_tail', 'Highest-harmonic width weight', 0, 100, 0, 100., 'Lower this weight to smooth the finest variations in contrast around each ring. A value of 1 keeps the highest retained harmonic at full strength.')],
    'rhef': [
        ('rhef_upsilon_high', 'rhef_upsilon_high', 'Upper-tail exponent', 1, 500, 35, 100., 'Adjust ranks above the median separately. Values below 1 pull highlights toward gray. Values above 1 push them toward white.'),
        ('rhef_min_count', 'rhef_min_count', 'Minimum samples per ring', 2, 128, 12, 1., 'Set the minimum number of positive pixels per ring in Continuous mode. Rings with too few samples stay transparent.'),
        ('rhef_quantiles', 'rhef_quantiles', 'Quantile samples', 17, 1025, 257, 1., 'Increase the number of brightness samples per ring to resolve finer rank differences in Continuous mode. More samples take longer. The default 257 includes the median.'),
        ('rhef_noise_confidence', 'rhef_noise_confidence', 'Noise confidence (0 = off)', 0, 100, 0, 10., 'Reduce the layer’s effect where variations around a ring approach the noise estimate. Zero disables this check. Noise estimates can be less reliable on stacked images.')],
    'larson_sekanina': [
        ('larson_sekanina_angular', 'larson_sekanina_angular', 'Angular increment (degrees)', 0, 1800, 30, 10., 'Rotate the image by this angle in both directions. Small angles isolate fine detail. At 180° the comparison uses the opposite side of the Sun. Zero disables the effect.'),
        ('larson_sekanina_nearby_delta', 'larson_sekanina_nearby_delta', 'Nearby angle delta (degrees)', 0, 100, 0, 100., 'Average the selected rotation with two nearby angles to smooth interpolation noise. This costs about three times the sampling work. Zero uses a single angle.')],
    'tangential': [
        ('tangential_arc', 'tangential_arc', 'Angular Gaussian sigma (degrees)', 1, 300, 30, 10., 'Set the width of the smoothing arc in degrees. The same angle covers more pixels farther from the Sun.'),
        ('tangential_gain', 'tangential_gain', 'Detail gain', 0, 50, 10, 10., 'Amplify bright and dark departures from the smoothed arc. Higher gain can reveal noise. Zero produces a neutral layer. Use opacity to blend the result.'),
        ('tangential_denoise', 'tangential_denoise', 'Noise threshold (sigma)', 0, 100, 0, 10., 'Suppress weak detail using noise estimated from adjacent pixels. Increase gradually to protect faint rays. Zero leaves detail unchanged.'),
        ('tangential_inner', 'tangential_inner', 'Inner radius (disk radii)', 0, 40, 10, 10., 'Start enhancing angular detail at this distance from the solar center, measured in solar radii.'),
        ('tangential_outer', 'tangential_outer', 'Outer radius (disk radii)', 11, 200, 40, 10., 'Stop enhancing angular detail at this solar radius. Enable Limit outer radius to use this value.'),
        ('tangential_fade', 'tangential_fade', 'Boundary fade (preview px)', 0, 1280, 80, 10., 'Soften the transition at the inner and optional outer limits. Zero gives a sharp boundary. EIP scales the width from preview pixels to native resolution.')],
}


def add_controls(window):
    window.combo_normalization_mode = ScrollSafeComboBox()
    window.combo_normalization_mode.addItem('Filter normalization: Compatible', 'compatible')
    window.combo_normalization_mode.addItem('Filter normalization: Revised (experimental)', 'revised')
    window.combo_normalization_mode.setAccessibleName('Filter normalization')
    window.combo_normalization_mode.setToolTip('Choose how ACHF, Tangential and Continuous FNRGF map contrast. Revised also changes radial fitting. Bounded ACHF and Source-relative Tangential override this choice. It stays active in Basic.')
    window.combo_normalization_mode.currentIndexChanged.connect(lambda _: window.dispatch_pipeline_request_if_auto())
    window.filter_settings_layout.addWidget(window.combo_normalization_mode)
    window.combo_tangential_encoding = ScrollSafeComboBox()
    window.combo_tangential_encoding.addItem('Contrast: Follow filter normalization', 'normalization')
    window.combo_tangential_encoding.addItem('Contrast: Source-relative (experimental)', 'source_relative')
    window.combo_tangential_encoding.setAccessibleName('Tangential contrast mapping')
    window.combo_tangential_encoding.setToolTip('Follow uses the shared normalization. Source-relative scales detail to local brightness with a noise floor. Check faint rays and edges at 100% for extra noise.')
    window.combo_tangential_encoding.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_tangential))
    window.sec_tangential.content_layout.insertWidget(0,window.combo_tangential_encoding)
    window.combo_nafe_method = ScrollSafeComboBox()
    window.combo_nafe_method.addItem('AEL original', 'ael')
    window.combo_nafe_method.addItem('Limb-aware (experimental)', 'limb_aware')
    window.combo_nafe_method.setAccessibleName('NAFE implementation')
    window.combo_nafe_method.setToolTip('AEL applies fuzzy equalization directly. Limb-aware subtracts the response of a smooth radial model to reduce edge artifacts. It needs more coverage and time. Check for a dark inner rim at 100%.')
    window.combo_nafe_method.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_nafe))
    window.sec_nafe.content_layout.insertWidget(0,window.combo_nafe_method)

    window.combo_nafe_sigma = ScrollSafeComboBox()
    window.combo_nafe_sigma.addItem('Automatic noise sigma (AEL)', 'auto')
    window.combo_nafe_sigma.addItem('Manual sigma in working units', 'manual')
    window.combo_nafe_sigma.setAccessibleName('NAFE noise sigma source')
    window.combo_nafe_sigma.setToolTip('Automatic estimates noise in the outer region and applies the multiplier. Manual uses the Gate sigma you enter in working units. Layer metadata records any fallback.')
    window.combo_nafe_sigma.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_nafe))
    window.sec_nafe.content_layout.addWidget(window.combo_nafe_sigma)
    window.combo_nafe_window = ScrollSafeComboBox()
    for n in (65,129,257,513):
        window.combo_nafe_window.addItem(f'{n} × {n} native-pixel window',n)
    window.combo_nafe_window.setCurrentIndex(1)
    window.combo_nafe_window.setAccessibleName('NAFE native support window')
    window.combo_nafe_window.setToolTip('Set the square neighborhood in native pixels. Wider windows include more distant samples. Reduced previews scale the window and all twelve Gaussian widths together.')
    window.combo_nafe_window.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_nafe))
    window.sec_nafe.content_layout.addWidget(window.combo_nafe_window)
    window.combo_nrgf_partial_annuli = ScrollSafeComboBox()
    window.combo_nrgf_partial_annuli.addItem('Legacy shared-angle chain', 'chain')
    window.combo_nrgf_partial_annuli.addItem('Anchored shared-angle chain (EIP)', 'chain_anchored')
    window.combo_nrgf_partial_annuli.addItem('Multi-anchor chain (AEL 1.6.1)', 'ael_161')
    window.combo_nrgf_partial_annuli.setCurrentIndex(window.combo_nrgf_partial_annuli.findData('ael_161'))
    window.combo_nrgf_partial_annuli.setAccessibleName('NRGF partial-annulus algorithm')
    window.combo_nrgf_partial_annuli.setToolTip('Multi-anchor uses every complete ring to correct partial rings. Anchored uses the first complete ring. Legacy starts a new correction chain after each gap.')
    window.combo_nrgf_partial_annuli.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_nrgf))
    window.sec_nrgf.content_layout.addWidget(window.combo_nrgf_partial_annuli)
    for family, specs in CONTROLS.items():
        section = getattr(window, 'sec_'+family)
        for attr, key, label, minimum, maximum, default, divisor, help_text in specs:
            if divisor == 1:
                slider, _ = create_slider(label, minimum, maximum, default,
                                           section.content_layout, tooltip=help_text,
                                           on_release_callback=lambda section=section: window.on_filter_slider_released(section))
            else:
                slider, _ = create_slider_float(label, minimum, maximum, default, divisor,
                                                section.content_layout, tooltip=help_text,
                                                on_release_callback=lambda section=section: window.on_filter_slider_released(section))
            slider.setObjectName('sl_'+attr)
            setattr(window, 'sl_'+attr, slider)
    def update_nafe_controls():
        manual = window.combo_nafe_sigma.currentData() == 'manual'
        for attr, *_ in CONTROLS['nafe']:
            getattr(window,'sl_'+attr).parameter_row.setEnabled(manual if attr=='nafe_sigma' else not manual)
    window.combo_nafe_sigma.currentIndexChanged.connect(update_nafe_controls)
    update_nafe_controls()
    window.combo_larson_input=ScrollSafeComboBox()
    window.combo_larson_input.addItem('Linear input (compatible)','linear')
    window.combo_larson_input.addItem('Log intensity (HDR detail)','log')
    window.combo_larson_input.setToolTip('Choose Linear to scale detail by the input range. Log intensity compares relative changes in positive pixels across a wide brightness range.')
    window.combo_larson_input.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_larson_sekanina))
    window.sec_larson_sekanina.content_layout.insertWidget(0,window.combo_larson_input)
    window.combo_fnrgf_mode = ScrollSafeComboBox()
    window.combo_fnrgf_mode.addItem('Continuous · observed support', 'continuous')
    window.combo_fnrgf_mode.addItem('Reference-compatible', 'legacy')
    window.combo_fnrgf_mode.setToolTip('Continuous blends fitted brightness and spread between rings. Reference-compatible treats rings separately. Check at 100% for concentric bands.')
    window.sec_fnrgf.content_layout.insertWidget(0, window.combo_fnrgf_mode)
    window.combo_fnrgf_mode.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_fnrgf))
    adaptive = window.chk_fnrgf_adaptive_fade = QCheckBox('Adaptive limb fade')
    adaptive.setToolTip('Soften the inner edge using FNRGF brightness and the lunar boundary. Try a Boundary fade of 24 native pixels (6 preview pixels on a 6,000 px image). Narrow fades can strengthen arcs. Check both sides at 100%.')
    layout = window.sec_fnrgf.content_layout
    layout.insertWidget(layout.indexOf(window.sl_fnrgf_fade.parameter_row)+1, adaptive)
    adaptive.toggled.connect(window.on_layer_mix_changed)
    def mode_changed():
        continuous = window.combo_fnrgf_mode.currentData() == 'continuous'
        adaptive.setEnabled(continuous and window.sl_fnrgf_fade.value() > 0)
        for name in ('smooth', 'fade', 'ridge', 'robust'):
            slider = getattr(window, 'sl_fnrgf_'+name)
            slider.parameter_row.setEnabled(continuous)
    window.combo_fnrgf_mode.currentIndexChanged.connect(mode_changed)
    window.sl_fnrgf_fade.valueChanged.connect(mode_changed)
    mode_changed()
    window.chk_rhef_symmetric = QCheckBox('Use the same exponent for both tails')
    window.chk_rhef_symmetric.setChecked(True)
    window.chk_rhef_symmetric.setToolTip('Use the lower-tail exponent on both halves of the rank curve. Clear this to adjust highlights separately.')
    window.chk_rhef_symmetric.toggled.connect(lambda _: window.on_filter_slider_released(window.sec_rhef))
    window.sec_rhef.content_layout.addWidget(window.chk_rhef_symmetric)
    def update_rhef_controls():
        continuous = window.combo_rhef_mode.currentData() == 'continuous'
        for name in ('min_count', 'quantiles'):
            getattr(window, 'sl_rhef_'+name).setEnabled(continuous)
        window.sl_rhef_upsilon_high.setEnabled(not window.chk_rhef_symmetric.isChecked())
    window.chk_rhef_symmetric.toggled.connect(update_rhef_controls)
    window.combo_rhef_mode.currentIndexChanged.connect(update_rhef_controls)
    update_rhef_controls()
    window.chk_tangential_outer = QCheckBox('Limit outer radius')
    window.chk_tangential_outer.setToolTip('Stop at the chosen outer radius. Clear this to extend detail to the edge of the observed area.')
    window.sec_tangential.content_layout.addWidget(window.chk_tangential_outer)
    def sync_tangential():
        window.sl_tangential_outer.setMinimum(window.sl_tangential_inner.value()+1)
        window.sl_tangential_outer.setEnabled(window.chk_tangential_outer.isChecked())
    window.chk_tangential_outer.toggled.connect(sync_tangential)
    window.chk_tangential_outer.toggled.connect(lambda _: window.on_filter_slider_released(window.sec_tangential))
    window.sl_tangential_inner.valueChanged.connect(sync_tangential)
    sync_tangential()
    window.sl_mgn_sigmas, window.sl_mgn_weights = [], []
    for index, sigma in enumerate(MGN.sigmas):
        for collection, title, maximum, default, help_text in (
            (window.sl_mgn_sigmas, 'sigma (native px)', 12800, round(sigma*100), 'Set the Gaussian width in original-image pixels. A reduced preview skips scales narrower than half a preview pixel. Check at 100% to see every scale.'),
            (window.sl_mgn_weights, 'weight', 200, 100, 'Set the contribution of this scale. Zero removes it from the mix. The remaining weights keep their original strength.')):
            slider, _ = create_slider_float(f'Scale {index+1} {title}', 25 if collection is window.sl_mgn_sigmas else 0,
                                            maximum, default, 100., window.sec_mgn.content_layout,
                                            tooltip=help_text, on_release_callback=lambda: window.on_filter_slider_released(window.sec_mgn))
            collection.append(slider)
    window.sl_wow_bilateral, _ = create_slider_float('Bilateral intensity scale', 1, 50, 10, 10.,
        window.sec_wow.content_layout, tooltip='In watroo bilateral mode, increase this value to blend across larger brightness differences. Smaller values preserve stronger edges.',
        on_release_callback=lambda: window.on_filter_slider_released(window.sec_wow))
    window.sl_wow_noise_reduction, _ = create_slider_float('Noise reduction', 0, 50, 0, 10.,
        window.sec_wow.content_layout,
        tooltip='Suppress weak variations in AEL edge-aware WOW. Each scale needs 64 fully supported samples. If too few are available, reduce the scale count in Expert or set this to zero.',
        on_release_callback=lambda: window.on_filter_slider_released(window.sec_wow))
    # Retain the hidden widget so existing v4 control snapshots still load.
    window.sl_wow_noise_floor, _ = create_slider_float('AEL noise floor', 0, 100, 30, 10.,
        window.sec_wow.content_layout, tooltip='This saved value is inactive. Adjust Noise reduction for AEL edge-aware WOW.',
        on_release_callback=lambda: window.on_filter_slider_released(window.sec_wow))


def collect_controls(window):
    params = {'larson_sekanina_radial': 0., 'normalization_mode': window.combo_normalization_mode.currentData(),
              'tangential_encoding': window.combo_tangential_encoding.currentData()}
    params['nrgf_partial_annuli'] = window.combo_nrgf_partial_annuli.currentData()
    for specs in CONTROLS.values():
        for attr, key, label, minimum, maximum, default, divisor, help_text in specs:
            value = getattr(window, 'sl_'+attr).value()/divisor
            params[key] = int(value) if divisor == 1 else value
    params['nafe_method'] = window.combo_nafe_method.currentData()
    params['nafe_window'] = window.combo_nafe_window.currentData()
    if window.combo_nafe_sigma.currentData() == 'auto':
        params['nafe_sigma'] = None
    params['rhef_upsilon_high'] = window.sl_rhef_upsilon_high.value()
    if window.chk_rhef_symmetric.isChecked():
        params['rhef_upsilon_high'] = window.sl_rhef_upsilon.value()
    if not window.chk_tangential_outer.isChecked():
        params['tangential_outer'] = 0.
    params['larson_sekanina_mode']=window.combo_larson_input.currentData()
    params['fnrgf_mode'] = window.combo_fnrgf_mode.currentData()
    if window.chk_fnrgf_adaptive_fade.isChecked():
        params['fnrgf_adaptive_fade'] = True
    params['mgn_sigmas'] = tuple(sl.value()/100 for sl in window.sl_mgn_sigmas)
    params['mgn_weights'] = tuple(sl.value()/100 for sl in window.sl_mgn_weights)
    params['wow_bilateral'] = window.sl_wow_bilateral.value()/10 if window.combo_wow_bilateral.currentIndex() else None
    params['wow_mode'] = 'ael_bilateral' if window.combo_wow_bilateral.currentIndex() == 2 else 'native'
    params['wow_noise_reduction'] = window.sl_wow_noise_reduction.value()/10
    params['wow_noise_floor'] = window.sl_wow_noise_floor.value()/10
    return params


def set_control_visible(control, visible):
    """Keep each factory slider's title and displayed value with its track."""
    if hasattr(control, "parameter_row"):
        control.parameter_row.setVisible(visible)
    control.setVisible(visible)
    if hasattr(control, 'title_label'):
        control.title_label.setVisible(visible)
        control.value_label.setVisible(visible)


def add_advanced_mode(window, header_layout):
    window.chk_advanced = QCheckBox('Advanced mode')
    window.chk_advanced.setToolTip('Expert shows individual wavelet thresholds, separate RHEF exponents and the full prominence exposure range. Hidden settings can still affect the image.')
    # Retain the flag for existing recipes; the visible selector has three levels.
    window.chk_advanced.setParent(window)
    window.chk_advanced.hide()
    window.sl_wow_noise, _ = create_slider_float(
        'Noise threshold (all scales, sigma)', 0, 100, 0, 10.,
        window.sec_wow.content_layout,
        tooltip='Set one threshold for every Standard or watroo band. This replaces individual Expert values. Zero disables thresholding. AEL has a separate Noise reduction control.',
        on_release_callback=lambda: window.on_filter_slider_released(window.sec_wow))
    window.lbl_advanced_values = QLabel('Individual WOW thresholds or separate RHEF tails remain active. Edit the Standard control to link them again.')
    window.lbl_advanced_values.setWordWrap(True)
    window.lbl_advanced_values.setStyleSheet('color: #aaaaaa; font-size: 10px;')
    window.lbl_advanced_values.setToolTip('Expert settings are still active. Changing the shared WOW threshold replaces all band values. Changing Upsilon in Standard links both RHEF exponents.')
    header_layout.addWidget(window.lbl_advanced_values)
    advanced = [window.sl_mgn_trunc, *window.sl_mgn_sigmas, *window.sl_mgn_weights,
                window.sl_wow_scales, *window.sl_wow_denoise,
                window.sl_wow_bilateral, window.combo_nrgf_partial_annuli,
                window.combo_nafe_sigma, window.combo_nafe_window,
                window.combo_rhef_mode, window.sl_rhef_rad, window.sl_rhef_bin,
                window.chk_rhef_symmetric, window.chk_tangential_outer, window.chk_fnrgf_adaptive_fade,
                window.sl_achf_boost,
                window.chk_statistics_lunar, window.chk_statistics_bright,window.chk_statistics_separate_ael,
                window.sl_statistics_guard, window.sl_statistics_percentile,
                window.sl_statistics_outer]
    for family, specs in CONTROLS.items():
        for attr, *_ in specs:
            if attr not in ('tangential_arc', 'tangential_denoise', 'larson_sekanina_angular', 'larson_sekanina_nearby_delta'):
                advanced.append(getattr(window, 'sl_' + attr))

    def update_visibility(checked):
        for control in advanced:
            set_control_visible(control, checked)
        set_control_visible(window.sl_wow_noise, not checked)
        set_parameter_title(window.sl_rhef_upsilon.title_label, 'Lower-tail Upsilon' if checked else 'Upsilon (both tails)')
        update_custom_values()

    def update_custom_values():
        mixed_noise = any(slider.value() != window.sl_wow_noise.value()
                          for slider in window.sl_wow_denoise if slider.isEnabled())
        window.lbl_advanced_values.setVisible(
            not window.chk_advanced.isChecked() and
            (mixed_noise or not window.chk_rhef_symmetric.isChecked()))

    def apply_noise(value):
        for slider in window.sl_wow_denoise:
            blocked = slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(blocked)
            update_slider_display(slider)
        window.on_filter_slider_released(window.sec_wow)
        update_custom_values()

    def apply_upsilon(_):
        if not window.chk_advanced.isChecked():
            window.sl_rhef_upsilon_high.setValue(window.sl_rhef_upsilon.value())
            window.chk_rhef_symmetric.setChecked(True)

    window.sl_wow_noise.valueChanged.connect(apply_noise)
    window.sl_rhef_upsilon.valueChanged.connect(apply_upsilon)
    for slider in window.sl_wow_denoise:
        slider.valueChanged.connect(update_custom_values)
    window.sl_wow_scales.valueChanged.connect(update_custom_values)
    window.chk_rhef_symmetric.toggled.connect(update_custom_values)
    window.chk_advanced.toggled.connect(update_visibility)
    window.update_detail_visibility=update_visibility
    update_visibility(False)


def add_achf_variants(window):
    """One persistent panel per AEL variant; switching never overwrites edits."""
    from PySide6.QtWidgets import QWidget, QVBoxLayout
    from core.ael_achf import AEL_PRESETS, BOUNDED_CONTRAST_LIMITS
    window.achf_ael_controls = {}
    for variant, preset in AEL_PRESETS.items():
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0,0,0,0)
        controls = dict(panel=panel)
        controls['enabled']=QCheckBox('Include in composition')
        controls['enabled'].setToolTip('Include this variant as a separate layer. Turning it off keeps its settings for later.')
        controls['enabled'].toggled.connect(lambda _: window.on_filter_slider_released(window.sec_achf))
        layout.addWidget(controls['enabled'])
        controls['opacity'], _=create_slider('Opacity (%)',0,100,50,layout,
            slider_class=OpacitySlider,
            tooltip='Blend this Overlay layer with the image. Zero hides the effect and 100% applies it fully. Changing opacity reuses the calculated layer.')
        controls['opacity'].setProperty('mix_only',True)
        controls['opacity'].valueChanged.connect(window.on_layer_mix_changed)
        controls['encoding']=ScrollSafeComboBox()
        controls['encoding'].addItem('Contrast: Follow filter normalization','normalization')
        controls['encoding'].addItem('Contrast: Bounded signed (experimental)','bounded')
        controls['encoding'].setAccessibleName(variant+' contrast mapping')
        controls['encoding'].setProperty('bounded_contrast_control',True)
        contrast_help = ('Follow uses the shared normalization. Bounded signed limits strong responses '
                         'and lets you adjust bright and dark detail together.')
        if 'sigmas' in preset:
            contrast_help += ' In Bounded mode, Classic uses the revised fit and Unbiased keeps its AEL radial fit.'
        controls['encoding'].setToolTip(contrast_help)
        layout.addWidget(controls['encoding'])
        limit=int(10*BOUNDED_CONTRAST_LIMITS[variant])
        controls['contrast'],_=create_slider_float('Detail contrast',10,limit,limit,10.,layout,
            tooltip=f'In Bounded signed mode, increase contrast from 1 to {limit/10:g} to reveal stronger detail. Check for noise before raising opacity.',
            on_release_callback=lambda variant=variant: window.on_filter_slider_released(window.sec_achf,variant))
        controls['contrast'].setProperty('bounded_contrast_control',True)
        controls['contrast'].setProperty('achf_variant',variant)
        def update_encoding(_, controls=controls, variant=variant):
            controls['contrast'].parameter_row.setEnabled(controls['encoding'].currentData()=='bounded')
            window.on_filter_slider_released(window.sec_achf,variant)
        controls['encoding'].currentIndexChanged.connect(update_encoding)
        controls['contrast'].parameter_row.setEnabled(False)
        if 'sigmas' in preset:
            edges = controls['edges'] = ScrollSafeComboBox()
            edges.addItem('Edges: Classic', 'classic')
            edges.addItem('Edges: Unbiased (AEL 1.6.1)', 'unbiased')
            edges.setCurrentIndex(edges.findData('unbiased'))
            edges.setAccessibleName(variant + ' edge treatment')
            edges.setToolTip('Unbiased uses shared angles near the limb and a quadratic fit near missing data. Classic is faster and reproduces the edge treatment of older projects.')
            edges.currentIndexChanged.connect(
                lambda _, key=variant: window.on_filter_slider_released(window.sec_achf, key))
            layout.addWidget(edges)
            controls['sigmas'] = []
            for i, value in enumerate(preset['sigmas']):
                slider, _ = create_slider_float(f'Scale {i+1} sigma (native px)',1,1280,round(10*value),10.,layout,
                    tooltip='Set the Gaussian width in native pixels. Check at 100% because fast previews skip scales narrower than half a preview pixel.',
                    on_release_callback=lambda variant=variant: window.on_filter_slider_released(window.sec_achf,variant))
                slider.setProperty('achf_variant',variant)
                controls['sigmas'].append(slider)
        else:
            controls['angular_sigma'], _ = create_slider_float('Angular sigma (degrees)',1,300,10,10.,layout,
                tooltip='Set the blur width in degrees along circles centered on the Sun. Larger angles include detail over longer arcs.',
                on_release_callback=lambda variant=variant: window.on_filter_slider_released(window.sec_achf,variant))
        controls['outer_sigma'], _ = create_slider_float('Final smoothing (native px)',0,640,
            round(10*preset['outer_sigma']),10.,layout,
            tooltip='Smooth the extracted detail in native pixels. Increase the width to soften small features or set zero to skip smoothing.',
            on_release_callback=lambda variant=variant: window.on_filter_slider_released(window.sec_achf,variant))
        for key in ('angular_sigma','outer_sigma'):
            if key in controls:controls[key].setProperty('achf_variant',variant)
        window.achf_ael_controls[variant] = controls
        window.sec_achf.content_layout.addWidget(panel)


def collect_achf_variants(window):
    result = {}
    for variant, controls in window.achf_ael_controls.items():
        settings = dict(strength=100,outer_sigma=controls['outer_sigma'].value()/10.,
                        opacity=controls['opacity'].value(),enabled=controls['enabled'].isChecked(),
                        encoding=controls['encoding'].currentData(),contrast=controls['contrast'].value()/10.)
        if 'sigmas' in controls:
            if controls['edges'].currentData() == 'unbiased':
                settings['edges'] = 'unbiased'
            settings['sigmas'] = [slider.value()/10. for slider in controls['sigmas']]
        else:
            settings['angular_sigma'] = controls['angular_sigma'].value()/10.
        result[variant] = settings
    return result


def add_layer_opacities(window):
    """Opacity controls composition; only Linear Light retains a separate Gain."""
    from .factories import create_slider
    for name in ('nrgf','nafe','fnrgf','rhef','mgn','wow','tangential','larson_sekanina','achf'):
        layout=(window.achf_adaptive_panel.layout() if name == 'achf'
                else getattr(window,'sec_'+name).content_layout)
        mode='Multiply' if name in ('nrgf', 'fnrgf') else 'Linear Light' if name == 'larson_sekanina' else 'Overlay'
        slider,_=create_slider('Opacity (%)',0,100,40 if name == 'nrgf' else 50,layout,
            slider_class=OpacitySlider,
            tooltip=f'Blend this {mode} layer with the image. Zero hides the effect and 100% applies it fully. Changing opacity reuses the calculated layer.')
        slider.setProperty('mix_only',True)
        slider.valueChanged.connect(window.on_layer_mix_changed)
        row=slider.parameter_row
        layout.removeWidget(row)
        layout.insertWidget(0,row)
        setattr(window,'sl_'+name+'_opacity',slider)
    window.sec_wow.content_layout.insertWidget(1,window.sl_wow_noise_reduction.parameter_row)
    window.chk_achf_adaptive=QCheckBox('Include Adaptive in composition')
    window.chk_achf_adaptive.setToolTip('Include Adaptive as its own layer. Other ACHF variants remain independent.')
    window.chk_achf_adaptive.setChecked(True)
    window.chk_achf_adaptive.toggled.connect(lambda _: window.on_filter_slider_released(window.sec_achf))
    window.achf_adaptive_panel.layout().insertWidget(0,window.chk_achf_adaptive)
