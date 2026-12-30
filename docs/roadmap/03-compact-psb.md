# 03 — Compact PSB assembly for remaining processing options

[Roadmap and baseline](README.md) · v0.7.5 · After 01 and 02

**Verified individually on 29 December 2026.** See [assembly measurements and fallback rules](../performance-scheduling-results.md#compact-psb-options) and [editor results](../validation.md#compact-psb-option-checks). Continue with [04](04-large-image-validation.md).

**Goal.** Reduce peak memory when extra presentation stages are active. Keep Photoshop document structure, masks, compositing order, original input buffers and exported sidecars intact.

## Baseline before implementation

`compact_psb` in `core/export_crop.py` admitted RGB PSB working canvases at least 1024 rows high. Neutral grading and original prominences already worked. The ten-mask graded case reserved 212 bytes per working pixel at preflight, including prepared buffers. Dark Structure Enhancement (DSE), NXT postprocessing, TSE calibration and the Photoshop Color Correction group selected the general path. These last two options are distinct numerical export API switches. Do not add UI switches just to test them.

## Implement one option at a time

1. **DSE.** Trace the enhanced luminance, multiscale workspace and Normal snapshot. Preserve the full-image support required by multiscale smoothing. Reduce redundant RGB copies and bound conversions by rows. Keep DSE after grading and before edge antialiasing.
2. **NXT postprocessing.** Preserve the input that follows luminosity blending, snapshot and normalization metadata before grading. Account for the external process, temporary files and cancellation separately. Exercise a deterministic test substitute, then the native integration if installed and licensed. Record untested native cases explicitly.
3. **TSE calibration.** Account for the calibrated RGB guide separately from the original prominence input. Verify the calibration report, white reference, validity and sample coordinates. Retain only the arrays needed by later stages.
4. **Photoshop Color Correction.** Preserve adjustment order, mask generation, geometry, visibility and the correction group’s existing verification contract. Retain the pre-prominence corona when used as correction input. Keep uncorrected composite checks separate from the editor’s rendered adjustments.
5. For each option, measure live buffers in `core/export.py` and `core/layer_package.py`. Reserve stage scratch before allocation and transfer retained planes into tracking before releasing scratch. Update preflight, forecast and crop-choice estimates together. Do not strip-process nonlocal filters without proving boundary equivalence.
6. Enable the compact route per verified configuration. Keep a general fallback for unverified combinations, mono, short working canvases and TIFF layer packages. Do not change the default output format or project schema.

## Comparison protocol

Use the same input and fixed recipe in separate processes with forced general and candidate compact paths. Compare native and crop-first working canvases, full-processing crops, partial last strips, missing pixels, off-center geometry, all grades and prominence masks. Compare every decoded channel, layer order, opacity, mask, mode, enabled state, merged reference and companion pixels. ICC creation dates can differ. Preserve profile semantics.

## Verification and handoff

- Run `PYTHONPATH=tests python -B -m unittest test_dark_structure test_nxt test_color_correction test_export_crop test_export_estimate test_psb_export test_psb_speed test_presented_export test_prominences test_export_safety`.
- Include cancellation and exceptions after every retained snapshot and during encoding. Require unchanged user inputs, no staged leftovers and no outstanding claims. Record measured per-stage RSS, workspace estimates and whole-job peak.
- Only enable paths with demonstrated savings and equivalent output. Repeat native checks for changed features. Report Photoshop-specific adjustment behavior independently from Affinity’s ordinary layers.

Record the result, limitations and next action in the [session log](README.md#session-log). Proceed to [04](04-large-image-validation.md) with the verified configuration matrix.
