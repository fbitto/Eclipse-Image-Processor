# L7.21 · FNRGF and NRGF stability

[Parent](07-lunar-limb-protection.md) · [Prior controls](07-18-elliptical-limb.md)

## Criteria fixed before trials

Compare reference and continuous Fourier processing, partial-annulus NRGF and RHEF combinations. Keep the L7.18 onset gates on each primary (≥15% lower onset p99 vs off, ≥10% vs 2.5 px), require a further ≥10% reduction vs the corresponding Smooth start stack at the same observed switch pairs, and check gradient tails inside 32 px. Preserve the L7.20 sector, contrast, truth, clipping and coverage limits. A smaller peak on a displaced set of switches is insufficient.

## Outcome · 31 December 2026

**Completed. Keep the existing operators and presets.** No tested normalization change meets the onset requirement. A constraint on the composite explains why. For fixed layer opacity and alpha, Multiply and Overlay are monotone in base and layer values on [0,1]. Render all-black and all-white layer codes to get the attainable interval [L,H] per pixel, starting from the same display base. For any neighboring pixels i,j, even independently chosen codes must leave at least max(0, Lᵢ−Hⱼ, Lⱼ−Hᵢ) of absolute contrast. Its p99 bounds the p99 of every such rendering from below. This is an optimistic bound and applies only to these fixed masks, blends, base and coordinates.

| Crop | Fixed pairs | Base | Smooth start | Minimum possible p99 | 10% improvement target |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nikon | 3619 | 11.522 | 11.518 | ≥11.518 | 10.367 |
| Canon | 3602 | 8.412 | 7.955 | ≥7.665 | 7.160 |
| Sony | 748 | 9.272 | 9.209 | ≥9.180 | 8.288 |
| EcMov | 6588 | 2.327 | 2.318 | ≥2.288 | 2.086 |

Numbers are display percentage points. Pairs cross the border of the area affected by the original 2.5 px treatment, inside 32 px of missing data. At one solar radius Smooth start has zero opacity. The total step includes real structure and input transitions. Reducing the total by erasing the base would be a poor photographic objective. Raising the initial weight from zero to .30 while keeping .40 at 1.05 R reduced the total on Nikon/Canon to 10.925/6.949 but raised the p99 step **added** within 4 px of the solar cutoff from .569/.553 to 4.322/4.055. Starting both operators at .9 R instead left 11.521/7.948 at the same pairs. Retain the distinct solar, lunar and coverage boundaries.

### What the fits changed

- FNRGF models sector mean and log width on populated annuli. A single observation cannot estimate spread. The fit reduces harmonic order for sparse sectors, penalizes harmonics above two as coverage falls, and confines interpolation to runs with measured width. Compared reference, Continuous compatible, Revised with cubic interpolation and revised encoding, .100 regularization, 64 sectors, 18 px smoothing, MAD spread, six-sample minimum and order six with .25 mean tail. All were paired with the same RHEF. Reference increased the Canon 8–28 px peak from 1.124 to 3.386. Revised reduced it to 1.015 but increased Nikon's worst sector from 1.584 to 1.724 and split RMS from .001338 to .002339.
- **Harmonic regularization .100** vs .010 in Continuous reduced paired single-layer RMS by 4.5% on Nikon and 6.8% on Canon. Mean synthetic gradient error declined 1.8–15.3% across the eight scenes. The Canon peak only fell to 1.110 and onset increased to 7.969. This is an existing control worth comparing for unstable angular structure. No new preset is justified.
- For NRGF substitute the Multiply layer using the same display opacity curve. Compared the AEL multi-anchor treatment, 1.5-ring local smoothing, observed-only statistics, chain, single anchor, 1 px bins and mean. The current NRGF/RHEF combination yielded peaks .592/.936 and onset 11.518/7.947. Local smoothing increased radial-only gradient error by 55%. One-pixel rings changed alpha at 1,674/1,990 positions. Mean increased the synthetic knot gradient error by 187%. The unanchored chain lost 7.3% outer gradient RMS on Nikon vs multi-anchor.
- Results use the native GUI Compatible recipes from L7.18 on Nikon and Canon. Sony and EcMov are transfer tests using the same experimental settings with approximately 14 px Fourier rings. The L7.18 revised benchmark had a different encoding. Compare within each study. Independent halves hold geometry, reference base and conservative coverage fixed while using separate frame samples. Exposure variation is a repeatability test, with no independent registration or absolute flux calibration.

[Fourier strips](../../../artifacts/l720/J/fnrgf.png) · [NRGF strips](../../../artifacts/l720/A/nrgf.png) · [Bounds](../../../artifacts/l720/J/bounds.csv) · [Opacity sweep](../../../artifacts/l720/J/onset.csv). Strips use the L7.20 layout and dictionary order in the [research script](../../../scripts/research/study_radial_stability.py). Run its `real`, `truth` and `pairs` stages with `--family fnrgf` and `--family nrgf`, then `bounds` and `onset`. No production changes.
