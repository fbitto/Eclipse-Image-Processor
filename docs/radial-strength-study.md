# Per-filter radial strength

28 December 2026 · Feasibility study against EIP v0.7.4 · [Interactive comparison](radial-strength.html) · [Reproduction script](../scripts/research/study_radial_opacity.py)

**Recommendation.** Add an optional **Radial opacity** curve to each enhancement layer, including separate curves for all four ACHF variants. Start with Overlay and Linear Light. Keep NRGF and FNRGF uniform by default and evaluate a separate mid-gray contrast option for them. Changing the opacity of these two Multiply layers can create a visible brightness profile even when the layer contains no detail.

This study describes the original proposals. See the [implemented radial opacity editor](processing.md#radial-opacity) for the controls available in v0.7.5. The [L6 study](radial-quality.md) led to optional [radial contrast](processing.md#radial-contrast) for Multiply layers in the development build. Open the HTML file locally to compare a simulated flat field under all three blend modes. Select **Uniform 100%** to see the baseline. With **Linear Light**, try 100% layer gray to see how clipping changes the two responses.

## Place in the v0.7.5 plan

Keep the five packages in the requested order. Each can prepare for radial controls without requiring the feature to ship.

| Order | Work package | Connection to radial controls |
| --- | --- | --- |
| 1 | Streaming PSB verification and disk-backed export | Decode and verify the user mask and alpha independently in bounded row blocks. Allow masks to be generated on demand. |
| 2 | NAFE and WOW profiling and optimization | Measure cold filter time separately from the cost of changing a curve on cached layers. |
| 3 | Predictive memory, disk and time estimates | Count enabled profiles, stored mask channels, encoding scratch and verification work. Distinguish a cached edit from a fresh render. |
| 4 | Automatic recovery and global Undo / Redo | Store one curve edit per completed drag, along with enable state and a stable layer identifier. |
| 5 | A/B comparison and reusable presets | Compare two curves with identical geometry and zoom. Store relative radii so presets transfer between images. |

Build a small Expert-mode trial after those foundations. Gate wider use on native Photoshop and image-quality checks.

## Interaction

Put a collapsed **Radial opacity** editor below each filter's existing opacity control. The ordinary slider sets the maximum. The curve sets the fraction applied at each distance from the solar center. For example, 40% opacity times a 60% curve value gives about 24% at full coverage. The numeric value should show both percentages. A 100% curve everywhere preserves current behavior.

Offer draggable points with numeric radius and percentage fields, a current-radius readout, **Show mask**, **Bypass**, **Copy curve**, **Paste curve** and **Reset to uniform**. Show guide circles only while editing. Keep the same mask on the image when zooming or cropping. Indicate the range currently in view without deleting off-canvas points. Basic mode should indicate an active saved curve even when the editor is hidden.

A possible first use is keeping a strong WOW layer over the middle corona while tempering sky grain farther out, with a different curve for Tangential Detail. First inspect the unmodified layers. A profile can conceal artifacts, and an apparent ray can be processing noise. Keep the measured lunar boundary, emission protection, missing pixels, confidence weights and existing filter fades intact. Show the unmodified layer and the effective contribution separately.

## Why blend mode matters

Let B be the underlying display level, S the encoded layer sample, A its existing alpha, O the existing global layer opacity including the comparison blend, and M(r) the 0–1 radial weight. All samples are in display units. Use the existing blend result F before varying the contribution.

```text
r = hypot(x - solar_x, y - solar_y) / solar_radius
output = B + (A × O × M(r)) × (F(B,S) - B)
```

| Layers | Blend | Behavior |
| --- | --- | --- |
| RHEF, MGN, guided or standard WOW, NAFE, Tangential and ACHF variants | Overlay | Mid-gray is neutral. Modulating opacity changes the local contribution. A biased layer can still change brightness. |
| Larson–Sekanina | Linear Light | Apply the curve after the blend clips. Moving it before clipping changes the highlights and shadows. |
| NRGF and FNRGF | Multiply | White is neutral. For S = 0.5, output is B × (1 − A × O × M / 2). A varying M can create a broad ring. |

A second experiment for Multiply keeps alpha and global opacity fixed and substitutes **S′ = 0.5 + M × (S − 0.5)**. This keeps the mid-gray contribution constant. At M = 0 the layer still darkens the base. Call this control **Radial contrast** if adopted. It changes encoded pixels and cannot be reproduced by an ordinary opacity mask alone. Keep it separate from the editable-mask path. It does not guarantee a constant mean on real images.

## Evidence

### Synthetic checks

On a uniform 40% gray base with a 50% gray layer, full coverage and 40% global opacity, moving the weight from 20% to 100% changed Multiply output from **38.4% to 32.0%**. Overlay and Linear Light stayed at 40%. A smooth curve removes steps but cannot remove this broad tonal change.

The [probe](../scripts/research/study_radial_opacity.py) checked a translated crop, control point values, zero and full weight, fractional coverage and missing pixels. It used the EIP writer to create a temporary 257 × 191 RGB16 PSB with a base, black background and three independently masked blend layers. Reopening verified 23 channels, including three editable masks, and the merged RGB. The follow-up on 29 December covered [Photoshop recomposition](validation.md#photoshop-2027-and-radial-masks) and [full-size export memory](performance-scheduling-results.md#ten-mask-export). Native validation of the TIFF/JSX loader remains separate.

### Native sample

One 2,048 × 1,536 crop at (2144, 1718) from the 5,810 × 4,587 CoronaHDR RGB FITS master used a local solar center of (1023.488, 768.850) and radius 273.638 px. Each filter was tested **alone** over the same quantized PSB luminance base at 0 EV, before color reconstruction. NRGF used multi-anchor statistics at 40% opacity. Guided WOW used eight scales, noise reduction 3 and 10% opacity. The comparison used the benchmark recipe and matching coverage.

The deliberately strong test curve ran through (1.0, 20%), (1.3, 60%), (2.0, 100%), (4.0, 75%) and (6.0, 30%) in solar radii. These measurements use the editor’s shape-preserving cubic interpolation with flat endpoints. Each cell gives the **mean signed change / mean absolute change** from uniform opacity, in percentage points of display range, over supported pixels.

| Radius | NRGF radial opacity | NRGF radial contrast | WOW radial opacity |
| --- | ---: | ---: | ---: |
| 1.05–1.25 R☉ | +7.036 / 7.036 | −0.609 / 2.867 | −0.005 / 0.575 |
| 1.90–2.10 R☉ | +0.007 / 0.007 | −0.001 / 0.003 | −0.00003 / 0.00051 |
| 3.00–3.50 R☉ | +0.290 / 0.290 | −0.007 / 0.078 | −0.004 / 0.009 |

The 29 December repeat added legacy FNRGF at 40% opacity, order 3 and 32 sectors. Measurements use the same signed / absolute convention.

| Radius | FNRGF radial opacity | FNRGF radial contrast |
| --- | ---: | ---: |
| 1.05–1.25 R☉ | +12.558 / 12.558 | +4.913 / 5.536 |
| 1.90–2.10 R☉ | +0.011 / 0.011 | +0.003 / 0.005 |
| 3.00–3.50 R☉ | +0.260 / 0.260 | −0.037 / 0.060 |

In the inner band, the opacity curve brightened both Multiply layers. The mid-gray contrast approach reduced the shift but still moved the FNRGF mean by nearly five percentage points. Keep the existing uniform defaults and evaluate the contrast option on more images before adding it. WOW changed detail with little average shift in this example. The different starting opacities and encodings preclude a ranking of the filters. These measurements do not establish greater fidelity, noise performance or the best profile for a different eclipse.

To reproduce from the repository root with the EIP dependencies installed, run the first command for synthetic checks, or the second to include the reference master. Keep the matching CoronaHDR metadata beside the FITS file. No photographs are stored in the repository by the probe.

```bash
python scripts/research/study_radial_opacity.py
python scripts/research/study_radial_opacity.py /path/to/226FFT_EIP_aesthetic.fits
```

### Native PSB mask check

The [editor example](processing.md#radial-opacity) uses ACHF ISO 04 at 10% global opacity. Its four points are (1 R, 100%), (1.9841 R, 74.52%), (3.95 R, 34.2%) and (5.75 R, 20%). With both **Crop first** and **Process full image**, all 3,145,728 stored mask samples matched an independent cubic Hermite calculation at the original pixel centers. Each PSB’s merged RGB matched its own 16-bit TIFF exactly. Filter statistics can still differ between crop modes. The [automated crop test](../tests/test_export_crop.py) checks both modes with a synthetic image and known slopes.

## Implementation notes

- **Coordinates.** Use the solar reference, separate from the lunar boundary. Preserve the existing pixel-center convention in [prepare_parameters](../core/pipeline.py). Map preview pixel centers back to native coordinates with the exact two axis scales if rounding changes the aspect ratio. A source edit or crop-first export translates the origin once. A full-image export crops the completed mask and image together. Never normalize to frame dimensions.
- **Curve.** Require finite, strictly increasing nonnegative radii and weights in [0,1]. Hold the nearest endpoint outside the range. The original experiment used smoothstep on each interval. The editor uses shape-preserving cubic interpolation (PCHIP) with flat endpoints to keep a continuous slope through increasing or decreasing points without overshoot. Warn about very narrow transitions. Bypass an absent, disabled or all-100% curve without allocating a mask or altering any output bytes.
- **Composition.** Keep curves in a separate map keyed by filter and ACHF variant, outside numerical signatures. Carry them through [composition settings](../core/presentation.py), [the PSB preview](../gui/background_tasks.py), [crop proposals](../gui/source_jobs.py), [export](../core/export.py) and [layer packaging](../core/layer_package.py). Some paths rebuild the display dictionary. Preserve the map explicitly. In [LayerEngine](../core/layer_engine.py), calculate radii once per active row strip, generate one weight strip at a time and reuse cached image and alpha planes. Never mutate cached arrays. Invalidate the composite and dependent postprocessing, including NXT postprocessing and DSE.
- **Precision.** Quantize each mask to uint16 once and use that normalized value for preview and merged pixels. Preserve EIP’s existing 8-bit layer opacity rounding. Keep alpha and mask separate. Coverage zero must remain invisible even if a user disables the Photoshop mask.
- **Export.** The [PSB writer](../core/psb_export.py) stores a separate user mask. The [TIFF loader](../core/layer_export.py) reads a unique mask file for each active profile. A 10,242 × 7,169 uint16 plane takes about **140 MiB** uncompressed. Ten simultaneous planes take **1.37 GiB** before compression scratch. EIP accounts for these planes during assembly, can spool compressed channels to disk and verifies channel data in blocks.
- **Persistence.** Keep old version 5 projects uniform. Store profile type, points, enabled flag and stable layer ID. Decide compatibility explicitly so older readers cannot silently discard active curves. Exclude source paths, absolute centers, rendered masks and cached pixels from reusable presets.

## Release checks for a future implementation

1. Confirm identical outputs with all profiles off and with a flat 100% profile. Test all twelve layer identities, including each ACHF variant independently.
2. Test ramps, flat fields, known radial signals, missing wedges, fractional support, clipped values and offset solar/lunar centers. Inspect radial means and gradients for new rings. Compare two independent stacks before claiming improved detail.
3. Compare mask positions at Fit, 50%, 100%, source edits and both export modes. Exercise a full-render crop that excludes the Sun. Changes in filter statistics for crop-first are expected.
4. Verify that curve edits do not rerun cached numerical filters. Check cancellation, peak memory, undo, recovery, A/B snapshots and preset round trips.
5. Check every mask and alpha in PSB and TIFF/JSX output. Open both in Photoshop, toggle masks and compare recomposition to the TIFF. Test a large multichannel export with distinct masks under memory pressure.

## Upstream AEL review

Checked 28 December 2026. [AEL 1.7.0](https://github.com/PeterWar/Agentic-Eclipse-Library/releases/tag/v1.7.0), published 25 December, is the latest engine release. [Codex plugin 1.2.0](https://github.com/PeterWar/Agentic-Eclipse-Library/releases/tag/codex-plugin-v1.2.0) bundles that engine. Both matched the installed plugin. EIP includes [selected adaptations from earlier releases](../ATTRIBUTIONS.md), with 1.6.1 the latest source used.

The [1.6.1 to 1.7.0 changes](https://github.com/PeterWar/Agentic-Eclipse-Library/compare/v1.6.1...v1.7.0) add a [coronal color analysis workflow](https://github.com/PeterWar/Agentic-Eclipse-Library/blob/v1.7.0/docs/COLOUR.md). The [development code](https://github.com/PeterWar/Agentic-Eclipse-Library/blob/v1.7.0/ael/develop.py) still takes one scalar opacity per filter. The [blend notes](https://github.com/PeterWar/Agentic-Eclipse-Library/blob/v1.7.0/docs/PAPER_AND_LIBRARY.md) explain the Multiply level shift. No upstream filter update is required for radial opacity. Evaluate color analysis separately using suitable linear input and independent validation, away from artistic adjustments.
