# L6 — Validate smooth radial opacity and study contrast control

[Long-term plan](README.md) · [Session handoff](../README.md) · Verified in development on macOS, no assigned release

## Original starting point

The current editor already uses smooth, shape-preserving PCHIP interpolation, independent profiles per filter and ACHF variant, and the nearest endpoint outside the curve. Controls store solar radii and relative opacity. The [radial study](../../radial-strength-study.md) discusses an additional contrast idea that remains experimental.

## Proposed work

1. Preserve smooth transitions as the default. Check two-point curves, steep transitions, local extrema, zero opacity, bypass, uniform curves, off-canvas points and radii near the solar limb. Validate the existing 2–16 strictly increasing finite points and fractional range.
2. Compare the editor graph, mask preview, full-resolution render and exported 16-bit pixel masks from `core/radial_profile.py`. Exercise noninteger solar centers, source crop edits and both export modes. Keep the solar reference distinct from the displaced lunar boundary.
3. Use a constant field, smooth gradient, synthetic rays, realistic noise and an actual eclipse. Examine NRGF and FNRGF Multiply layers for brightness bands. Measure radial brightness and detail before and after each curve and check clipped pixels.
4. Evaluate optional contrast variation around neutral gray in a research comparison first. Keep the shipping opacity behavior unless there is a measured benefit, an explicit product decision, a compatible project representation and a faithful export strategy. Do not silently reinterpret existing profiles.

## Evidence for completion

Run `test_radial_profile`, `test_edit_session`, `test_export_crop`, `test_psb_export` and native editor comparisons. Verify output continuity and lack of overshoot, exact bypass parity, cached filter reuse, one undo operation per gesture and original mask positions after cropping. Document representative positive and negative outcomes, including any brightness tradeoff.

Update the [session log](../README.md#session-log) with results, outstanding risks and the next decision. Conclude with a recommendation to retain, revise or defer the experiment.

## Progress

- L6.1 Verified on 30 December 2026. [Opacity baseline](../../radial-quality.md#opacity-baseline) covers 14 configurations, six synthetic scenes and two native crops. Uniform and masked strips and 224 CSV rows are in local artifacts/l6-opacity. Next compare encoded contrast against these same layers.
- L6.2 Verified. [Contrast comparisons](../../radial-quality.md#results-and-recommendation) support an optional midpoint for Multiply only. All 224 control rows matched in 672 renders. Annular means copied an isolated arc across the disk. L6.3 requires an [export decision](../../radial-quality.md#export-decision).
- L6.3 Implemented after approval of option 1. [Control guide](../../processing.md#radial-contrast). Cached uint16 layer samples feed the same lazy row reader for display and export. Contrast stays in the project and exported filter pixels. Opacity masks remain independently editable. Next verify native editors, large-master memory and regressions.
- L6.4 Verified on the 24 GiB Mac. [Validation and remaining risks](../../radial-quality.md#validation) include 839 passing tests, native preview parity, Photoshop 2027, both crop modes, matching pressure output and modeled Windows/macOS capacity. Affinity is assumed at user request. Keep the optional Multiply control. Inspect legacy rings, genuine detail loss and subpixel mask previews before recommending aggressive curves. The flat-field Larson–Sekanina finding requires separate investigation.
