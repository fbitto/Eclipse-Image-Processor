"""Additional numerical controls with explicit physical units and conversions."""
from PySide6.QtWidgets import QCheckBox, QLabel
from core.filter_settings import MGN
from .components import OpacitySlider, ScrollSafeComboBox
from .factories import create_slider_float, create_slider, update_slider_display, set_parameter_title

# attribute, recipe key, title, min, max, default, divisor, help
CONTROLS = {
    'nafe': [
        ('nafe_sigma', 'nafe_sigma', 'Gate sigma (working units)', 1, 1000000, 10000, 1000000., 'Manual intensity-noise gate in the linear working image units. Rescale sigma if input units change. Exposure and display curves do not affect it.'),
        ('nafe_noise_multiple', 'nafe_noise_multiple', 'Noise multiplier', 20, 120, 120, 10., 'Multiply the measured noise by this factor to set the automatic gate. Higher values classify a wider range of weak variations as noise. AEL defaults to 12.'),
        ('nafe_noise_region', 'nafe_noise_region', 'Noise region starts (R)', 10, 100, 40, 10., 'Estimate noise beyond this many reference disk radii. If fewer than 20,000 usable pixels are available there, use the outermost fifth of observed pixels and record the fallback in layer metadata.'),
        ('nafe_noise_smooth', 'nafe_noise_smooth', 'Noise residual sigma (native px)', 10, 320, 40, 10., 'Set the Gaussian width used to separate small fluctuations from the background when measuring noise. Enter it in native pixels. The equalization window has a separate control.')],
    'nrgf': [
        ('nrgf_min_count', 'nrgf_min_count', 'Minimum samples per ring', 2, 128, 12, 1., 'Annuli with fewer observed samples remain undefined; at least four consecutive usable annuli are needed.'),
        ('nrgf_smooth_bins', 'nrgf_smooth_bins', 'Profile smoothing (rings)', 0, 100, 0, 10., 'Optional local quadratic smoothing of radial model nodes, never image pixels. AEL default is zero; smoothing may bias curved profiles.')],
    'fnrgf': [
        ('fnrgf_smooth', 'fnrgf_smooth', 'Model smoothing (preview px)', 0, 640, 80, 10., 'Smooth the Continuous FNRGF radial model, not image pixels. Compatible uses a local quadratic fit; Revised preserves curvature with a quartic fit. Width is in preview pixels and scales for native output. Zero disables smoothing; ignored by Reference-compatible mode.'),
        ('fnrgf_fade', 'fnrgf_fade', 'Boundary fade (preview px)', 0, 1280, 80, 10., 'Fade Continuous FNRGF in at the inner radius and out at the outer radius. Width is in preview pixels and scales with resolution. Zero gives a hard boundary.'),
        ('fnrgf_ridge', 'fnrgf_ridge', 'Harmonic regularization', 0, 1000, 10, 1000., 'Continuous mode: limit higher angular harmonics to stabilize partially covered annuli. Larger values increase regularization; zero removes the penalty. Ignored by Reference-compatible mode.'),
        ('fnrgf_floor', 'fnrgf_floor', 'Minimum width fraction', 0, 100, 5, 100., 'Set a minimum spread relative to a typical ring. Increase it to limit excessive gain where a ring has very little variation.'),
        ('fnrgf_robust', 'fnrgf_robust', 'Robust fit iterations', 0, 5, 2, 1., 'Set how many times Continuous FNRGF reduces the influence of outlying sectors when fitting the model. Zero uses the initial fit.'),
        ('fnrgf_min_pixels', 'fnrgf_min_pixels', 'Minimum samples per sector', 1, 32, 1, 1., 'Sectors with fewer observed pixels do not constrain the model. Widths always need at least two samples; rings without three measured sector widths have undefined, transparent layer output.'),
        ('fnrgf_mean_tail', 'fnrgf_mean_tail', 'Highest-harmonic mean weight', 0, 100, 0, 100., 'Set how much of the finest angular variation remains in the fitted brightness. Lower values damp fine variation. Continuous mode preserves the average unless all coefficients are removed.'),
        ('fnrgf_width_tail', 'fnrgf_width_tail', 'Highest-harmonic width weight', 0, 100, 0, 100., 'Set how much of the finest angular variation remains in the fitted spread. Lower values damp fine variation. Continuous mode keeps the overall spread scale.')],
    'rhef': [
        ('rhef_upsilon_high', 'rhef_upsilon_high', 'Upper-tail exponent', 1, 500, 35, 100., 'Exponent for the upper half of the rank curve. One leaves this tail unchanged.'),
        ('rhef_min_count', 'rhef_min_count', 'Minimum samples per ring', 2, 128, 12, 1., 'Continuous mode: rings with fewer positive samples remain undefined and transparent.'),
        ('rhef_quantiles', 'rhef_quantiles', 'Quantile samples', 17, 1025, 257, 1., 'Set how finely Continuous RHEF samples the intensity distribution in each ring. More samples resolve smaller rank differences and cost more. The default of 257 includes the median and both endpoints.'),
        ('rhef_noise_confidence', 'rhef_noise_confidence', 'Noise confidence (0 = off)', 0, 100, 0, 10., 'Optional blend attenuation where angular spread is near estimated noise. Adjacent-pixel noise is approximate, particularly on correlated stacks.')],
    'larson_sekanina': [
        ('larson_sekanina_angular', 'larson_sekanina_angular', 'Angular increment (degrees)', 0, 1800, 30, 10., 'Symmetric rotations by plus/minus this angle. Small angles (up to about 15 degrees) target fine structure; 180 degrees compares the opposite side of the corona. The radial increment is fixed at zero; zero angular increment bypasses the operator.'),
        ('larson_sekanina_nearby_delta', 'larson_sekanina_nearby_delta', 'Nearby angle delta (degrees)', 0, 100, 0, 100., 'Average the selected rotation and its two neighbors at plus/minus this delta. Zero keeps the classic operator. Reduces interpolation noise variation but changes fine-detail response and costs about three times the sampling. Spacing shrinks near 0 and 180 degrees.')],
    'tangential': [
        ('tangential_arc', 'tangential_arc', 'Angular Gaussian sigma (degrees)', 1, 300, 30, 10., 'Angular blur sigma, 0.1 to 30 degrees. The corresponding arc length increases with radius.'),
        ('tangential_gain', 'tangential_gain', 'Detail gain', 0, 50, 10, 10., 'Scale signed Tangential contrast; zero gives a neutral layer. Follow normalization uses the selected global encoding; Source-relative uses its source-based contrast scale. Higher gain also increases visible noise. Opacity controls the final mixture.'),
        ('tangential_denoise', 'tangential_denoise', 'Noise threshold (sigma)', 0, 100, 0, 10., 'Soft threshold on signed detail, using a robust adjacent-pixel noise estimate. Zero bypasses it; not calibrated detector noise.'),
        ('tangential_inner', 'tangential_inner', 'Inner radius (disk radii)', 0, 40, 10, 10., 'Start of tangential processing in reference disk radii.'),
        ('tangential_outer', 'tangential_outer', 'Outer radius (disk radii)', 11, 200, 40, 10., 'Outer processing radius in reference disk radii, used only when Limit outer radius is checked.'),
        ('tangential_fade', 'tangential_fade', 'Boundary fade (preview px)', 0, 1280, 80, 10., 'Fade Tangential detail in at the inner radius and out at the optional outer limit. Width is in preview pixels and scales with resolution. Zero disables the fade.')],
}


def add_controls(window):
    window.combo_normalization_mode = ScrollSafeComboBox()
    window.combo_normalization_mode.addItem('Filter normalization: Compatible', 'compatible')
    window.combo_normalization_mode.addItem('Filter normalization: Revised (experimental)', 'revised')
    window.combo_normalization_mode.setAccessibleName('Filter normalization')
    window.combo_normalization_mode.setToolTip('Choose the shared contrast mapping for ACHF, Tangential and Continuous FNRGF. Compatible uses the original mapping. Revised changes signed contrast and radial fitting to reduce artifacts. Bounded ACHF and Source-relative Tangential choose their own mappings. The saved choice stays active in Basic.')
    window.combo_normalization_mode.currentIndexChanged.connect(lambda _: window.dispatch_pipeline_request_if_auto())
    window.filter_settings_layout.addWidget(window.combo_normalization_mode)
    window.combo_tangential_encoding = ScrollSafeComboBox()
    window.combo_tangential_encoding.addItem('Contrast: Follow filter normalization', 'normalization')
    window.combo_tangential_encoding.addItem('Contrast: Source-relative (experimental)', 'source_relative')
    window.combo_tangential_encoding.setAccessibleName('Tangential contrast mapping')
    window.combo_tangential_encoding.setToolTip('Source-relative scales signed contrast to the local input brightness with a noise floor. It can reveal faint outer detail and make noise more visible. Follow filter normalization uses the shared mapping. Basic starts with Source-relative. Check faint detail and coverage boundaries at full resolution.')
    window.combo_tangential_encoding.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_tangential))
    window.sec_tangential.content_layout.insertWidget(0,window.combo_tangential_encoding)
    window.combo_nafe_method = ScrollSafeComboBox()
    window.combo_nafe_method.addItem('AEL original', 'ael')
    window.combo_nafe_method.addItem('Limb-aware (experimental)', 'limb_aware')
    window.combo_nafe_method.setAccessibleName('NAFE implementation')
    window.combo_nafe_method.setToolTip('AEL original applies fuzzy equalization. Limb-aware also filters a smooth radial reference and subtracts that response to reduce limb artifacts. It needs enough radial coverage and takes longer. A dark inner rim can remain, so compare both at full resolution.')
    window.combo_nafe_method.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_nafe))
    window.sec_nafe.content_layout.insertWidget(0,window.combo_nafe_method)

    window.combo_nafe_sigma = ScrollSafeComboBox()
    window.combo_nafe_sigma.addItem('Automatic noise sigma (AEL)', 'auto')
    window.combo_nafe_sigma.addItem('Manual sigma in working units', 'manual')
    window.combo_nafe_sigma.setAccessibleName('NAFE noise sigma source')
    window.combo_nafe_sigma.setToolTip('Automatic measures residual noise in the selected outer region and applies the Noise multiplier. Manual uses the Gate sigma you enter in linear working-image units. Exported layer metadata records the estimate and any fallback.')
    window.combo_nafe_sigma.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_nafe))
    window.sec_nafe.content_layout.addWidget(window.combo_nafe_sigma)
    window.combo_nafe_window = ScrollSafeComboBox()
    for n in (65,129,257,513):
        window.combo_nafe_window.addItem(f'{n} × {n} native-pixel window',n)
    window.combo_nafe_window.setCurrentIndex(1)
    window.combo_nafe_window.setAccessibleName('NAFE native support window')
    window.combo_nafe_window.setToolTip('Set the width of the square neighborhood in original-image pixels. A wider window includes more distant samples without changing the 12 Gaussian scales. Reduced previews scale both the window and the Gaussians.')
    window.combo_nafe_window.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_nafe))
    window.sec_nafe.content_layout.addWidget(window.combo_nafe_window)
    window.combo_nrgf_partial_annuli = ScrollSafeComboBox()
    window.combo_nrgf_partial_annuli.addItem('Legacy shared-angle chain', 'chain')
    window.combo_nrgf_partial_annuli.addItem('Anchored shared-angle chain (EIP)', 'chain_anchored')
    window.combo_nrgf_partial_annuli.addItem('Multi-anchor chain (AEL 1.6.1)', 'ael_161')
    window.combo_nrgf_partial_annuli.setCurrentIndex(window.combo_nrgf_partial_annuli.findData('ael_161'))
    window.combo_nrgf_partial_annuli.setAccessibleName('NRGF partial-annulus algorithm')
    window.combo_nrgf_partial_annuli.setToolTip('Multi-anchor (AEL 1.6.1) is the default. It uses every complete ring and interpolates corrections across gaps. EIP Anchored uses the first fully sampled ring. Legacy accumulates corrections from the start of each run.')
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
    window.combo_larson_input.setToolTip('Linear scales the rotational residual by the observed input range. Log intensity measures relative detail from positive pixels using a fixed display scale, useful across a wide brightness range.')
    window.combo_larson_input.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_larson_sekanina))
    window.sec_larson_sekanina.content_layout.insertWidget(0,window.combo_larson_input)
    window.combo_fnrgf_mode = ScrollSafeComboBox()
    window.combo_fnrgf_mode.addItem('Continuous · observed support', 'continuous')
    window.combo_fnrgf_mode.addItem('Reference-compatible', 'legacy')
    window.combo_fnrgf_mode.setToolTip('Continuous interpolates the fitted brightness and spread between populated radial bins and uses the selected global normalization. Reference-compatible keeps the original annular method and is the Basic starting mode. Check native output for concentric banding.')
    window.sec_fnrgf.content_layout.insertWidget(0, window.combo_fnrgf_mode)
    window.combo_fnrgf_mode.currentIndexChanged.connect(lambda _: window.on_filter_slider_released(window.sec_fnrgf))
    def mode_changed():
        continuous = window.combo_fnrgf_mode.currentData() == 'continuous'
        for name in ('smooth', 'fade', 'ridge', 'robust'):
            slider = getattr(window, 'sl_fnrgf_'+name)
            slider.parameter_row.setEnabled(continuous)
    window.combo_fnrgf_mode.currentIndexChanged.connect(mode_changed)
    mode_changed()
    window.chk_rhef_symmetric = QCheckBox('Use the same exponent for both tails')
    window.chk_rhef_symmetric.setChecked(True)
    window.chk_rhef_symmetric.setToolTip('Apply the main Upsilon exponent to both halves of the intensity rank curve. Turn off to set the upper half independently.')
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
    window.chk_tangential_outer.setToolTip('Apply the Outer radius limit. With this off, Tangential detail extends to the edges of observed data.')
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
            (window.sl_mgn_sigmas, 'sigma (native px)', 12800, round(sigma*100), 'Gaussian scale in original-image pixels. Fast preview omits contributions below 0.5 target pixels without increasing the other weights. Native processing uses the specified scales.'),
            (window.sl_mgn_weights, 'weight', 200, 100, 'Nonnegative weight of this local MGN scale. Zero disables its contribution; normalization still divides by six scales.')):
            slider, _ = create_slider_float(f'Scale {index+1} {title}', 25 if collection is window.sl_mgn_sigmas else 0,
                                            maximum, default, 100., window.sec_mgn.content_layout,
                                            tooltip=help_text, on_release_callback=lambda: window.on_filter_slider_released(window.sec_mgn))
            collection.append(slider)
    window.sl_wow_bilateral, _ = create_slider_float('Bilateral intensity scale', 1, 50, 10, 10.,
        window.sec_wow.content_layout, tooltip='Range sensitivity for the watroo bilateral WOW backend, from 0.1 to 5. Larger values allow more mixing across intensity differences. Does not control AEL guided edge-aware WOW.',
        on_release_callback=lambda: window.on_filter_slider_released(window.sec_wow))
    window.sl_wow_noise_reduction, _ = create_slider_float('Noise reduction', 0, 50, 0, 10.,
        window.sec_wow.content_layout,
        tooltip='Higher values suppress more noise and may remove faint detail. AEL needs 64 fully supported samples per scale. It tries beyond four disk radii first, then the whole image. If there are too few samples, reduce scales in Expert or set this to zero.',
        on_release_callback=lambda: window.on_filter_slider_released(window.sec_wow))
    # Retain the hidden widget so existing v4 control snapshots still load.
    window.sl_wow_noise_floor, _ = create_slider_float('AEL noise floor', 0, 100, 30, 10.,
        window.sec_wow.content_layout, tooltip='Retired compatibility value with no effect. Use Noise reduction for AEL edge-aware WOW.',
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
    window.chk_advanced.setToolTip('Show full filter and presentation controls, including prominence contrast and negative prominence exposure. Hidden settings remain active. Standard WOW noise edits apply to every scale; Standard Upsilon edits link both tails.')
    # Retain the flag for existing recipes; the visible selector has three levels.
    window.chk_advanced.setParent(window)
    window.chk_advanced.hide()
    window.sl_wow_noise, _ = create_slider_float(
        'Noise threshold (all scales, sigma)', 0, 100, 0, 10.,
        window.sec_wow.content_layout,
        tooltip='Standard/watroo modes: apply this noise threshold to every native wavelet scale. Zero disables thresholding in these backends. Editing replaces individual Expert thresholds. AEL guided WOW uses its separate Noise reduction control.',
        on_release_callback=lambda: window.on_filter_slider_released(window.sec_wow))
    window.lbl_advanced_values = QLabel('Individual WOW thresholds or separate RHEF tails remain active. Edit the Standard control to link them again.')
    window.lbl_advanced_values.setWordWrap(True)
    window.lbl_advanced_values.setStyleSheet('color: #aaaaaa; font-size: 10px;')
    window.lbl_advanced_values.setToolTip('Individual WOW thresholds and separate RHEF tails stay saved. Editing the shared WOW threshold in Standard replaces all bands. Editing Upsilon in Standard links both tails.')
    header_layout.addWidget(window.lbl_advanced_values)
    advanced = [window.sl_mgn_trunc, *window.sl_mgn_sigmas, *window.sl_mgn_weights,
                window.sl_wow_scales, *window.sl_wow_denoise,
                window.sl_wow_bilateral, window.combo_nrgf_partial_annuli,
                window.combo_nafe_sigma, window.combo_nafe_window,
                window.combo_rhef_mode, window.sl_rhef_rad, window.sl_rhef_bin,
                window.chk_rhef_symmetric, window.chk_tangential_outer,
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
        controls['enabled'].setToolTip('Enable this variant independently of the other ACHF layers; cached results are retained when disabled.')
        controls['enabled'].toggled.connect(lambda _: window.on_filter_slider_released(window.sec_achf))
        layout.addWidget(controls['enabled'])
        controls['opacity'], _=create_slider('Opacity (%)',0,100,50,layout,
            slider_class=OpacitySlider,
            tooltip='Blend this Overlay layer into the image. At 0% the layer is invisible, and 100% uses its full effect. Opacity changes reuse the calculated layer.')
        controls['opacity'].setProperty('mix_only',True)
        controls['opacity'].valueChanged.connect(window.on_layer_mix_changed)
        controls['encoding']=ScrollSafeComboBox()
        controls['encoding'].addItem('Contrast: Follow filter normalization','normalization')
        controls['encoding'].addItem('Contrast: Bounded signed (experimental)','bounded')
        controls['encoding'].setAccessibleName(variant+' contrast mapping')
        controls['encoding'].setProperty('bounded_contrast_control',True)
        contrast_help = ('Follow uses the shared normalization setting. Bounded signed centers contrast '
                         'on zero detail and limits strong responses.')
        if 'sigmas' in preset:
            contrast_help += (' Bounded uses the revised fit with Classic edges. '
                              'Unbiased keeps its AEL radial fit.')
        if variant in ('ael_iso_04', 'ael_angular_4'):
            contrast_help += ' Basic starts with Bounded at 3.'
        controls['encoding'].setToolTip(contrast_help)
        layout.addWidget(controls['encoding'])
        limit=int(10*BOUNDED_CONTRAST_LIMITS[variant])
        controls['contrast'],_=create_slider_float('Detail contrast',10,limit,limit,10.,layout,
            tooltip=f'Set how strongly this variant displays bright and dark detail in Bounded signed mode. Higher values can bring out noise. The range is 1 to {limit/10:g}. Use Opacity to blend the layer.',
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
            edges.setToolTip('Unbiased (AEL 1.6.1) is the default. It uses shared angles near the limb and a quadratic fit at data edges. Classic is faster and preserves older projects. For AEL ring contrast, choose Compatible and Follow filter normalization.')
            edges.currentIndexChanged.connect(
                lambda _, key=variant: window.on_filter_slider_released(window.sec_achf, key))
            layout.addWidget(edges)
            controls['sigmas'] = []
            for i, value in enumerate(preset['sigmas']):
                slider, _ = create_slider_float(f'Scale {i+1} sigma (native px)',1,1280,round(10*value),10.,layout,
                    tooltip='Gaussian sigma at full source resolution. Fast preview omits bands below 0.5 target pixels.',
                    on_release_callback=lambda variant=variant: window.on_filter_slider_released(window.sec_achf,variant))
                slider.setProperty('achf_variant',variant)
                controls['sigmas'].append(slider)
        else:
            controls['angular_sigma'], _ = create_slider_float('Angular sigma (degrees)',1,300,10,10.,layout,
                tooltip='Gaussian angular width along circles around the reference center, in degrees.',
                on_release_callback=lambda variant=variant: window.on_filter_slider_released(window.sec_achf,variant))
        controls['outer_sigma'], _ = create_slider_float('Final smoothing (native px)',0,640,
            round(10*preset['outer_sigma']),10.,layout,
            tooltip='Smooth the extracted detail using this Gaussian width in native pixels. Higher values soften small features. Zero bypasses smoothing.',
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
        if name == 'larson_sekanina':
            gain=window.sl_larson_sekanina_str
            help_text='Gain scales the signed residual before Linear Light clipping; opacity controls the mixture after clipping.'
            for control in (gain,gain.title_label,gain.value_label):
                control.setToolTip(help_text)
        mode='Multiply' if name in ('nrgf', 'fnrgf') else 'Linear Light' if name == 'larson_sekanina' else 'Overlay'
        slider,_=create_slider('Opacity (%)',0,100,40 if name == 'nrgf' else 50,layout,
            slider_class=OpacitySlider,
            tooltip=f'Blend this {mode} layer into the image. At 0% the layer is invisible, and 100% uses its full effect. Opacity changes reuse the calculated layer.')
        slider.setProperty('mix_only',True)
        slider.valueChanged.connect(window.on_layer_mix_changed)
        row=slider.parameter_row
        layout.removeWidget(row)
        layout.insertWidget(0,row)
        setattr(window,'sl_'+name+'_opacity',slider)
    window.sec_wow.content_layout.insertWidget(1,window.sl_wow_noise_reduction.parameter_row)
    window.chk_achf_adaptive=QCheckBox('Include Adaptive in composition')
    window.chk_achf_adaptive.setToolTip('Include the adaptive ACHF layer; the other variants can be enabled independently.')
    window.chk_achf_adaptive.setChecked(True)
    window.chk_achf_adaptive.toggled.connect(lambda _: window.on_filter_slider_released(window.sec_achf))
    window.achf_adaptive_panel.layout().insertWidget(0,window.chk_achf_adaptive)
