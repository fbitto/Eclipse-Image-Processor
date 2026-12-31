# L7.9 · CoronaHDR and EIP at the moving lunar limb

30 December 2026 · [L7 measurements](lunar-limb-study.md) · [Roadmap](roadmap/long-term/07-lunar-limb-protection.md)

**Finding.** The handoff preserved all three masters exactly. The missing region, the partially observed region, the first usable statistical neighbourhood and the solar start of a filter have different boundaries. On long stacks, treating them as one can produce a visible arc. Preserve the observed samples and keep the current defaults while testing better estimators. This is a pipeline examination only.

## Sources and lineage

Read CoronaHDR v0.4.0 at 54b5066, the v0.3.0 integration code and EIP 399abe8 with the existing L2, L6 and L7 working changes. The producer version recorded by each stack can predate the portable export. The current exchange uses the version 1 limb fields. The earlier CoronaHDR handoff plan describes proposals as well as shipped behavior.

All three products use aesthetic weighted empirical matching. They are floating-point RGB with relative camera response. They have no absolute radiance calibration. The file SHA-256 matched both the EIP companion and the corresponding published aesthetic FITS for each case. The checks below use those original products, without the separate highlight-recovery images.

|L7 master and digest prefix|Recorded producer|Frames / EXIF span|Track range x, y (px)|Stack margin (px)|Swept pixels|Single contributor|At least 3|At least 2 shutter times|
|---|---|---|---|---:|---:|---:|---:|---:|
|A · 528857ff7507|0.3.0|26 / 84 s|17.20, 5.81|0|19,004|1,298|16,057|17,282|
|B · a2327f3584ff|0.3.0|9 / 3 s|1.02, 1.46|0|4,770|750|3,059|4,020|
|C · c26226f19518|0.1.2|26 / 84 s|16.51, 5.97|−2|19,752|1,088|17,114|18,617|

A and C are related reductions. Differences in processing, alignment, calibration records, canvas and margin prevent attributing their differences to margin alone. The spans use whole-second EXIF times. Track ranges include motion and measurement errors. A's log reports seven recovered frames and one explicit override, frame 16, with 0.5543 px translation-path disagreement against 0.5 px. B's log reports no recovered frames. The visual alignments lack independent graph validation. The tests do not isolate calibration errors, optical scatter or registration residuals.

## Path from exposures to visible pixels

1. **CoronaHDR** uses a lunar exclusion per input. In the inspected implementation, `lunar.py` applies the signed stacking margin to the fitted radius. Demosaiced inputs also expand the exclusion by one pixel in each direction for the sampling footprint. `aesthetic_pipeline.py`, `aesthetic.py` and `streaming.py` taper reliability, transform the masks and reject invalid footprints. Positive weights combine the empirically matched samples. With no weight the output remains missing. A gap in a moving stack can be offset, elliptical or irregular.
2. **Portable data.** In `src/coronahdr/exchange.py`, `coverage_bits` marks detector coverage in at least half the accepted frames. It does not count useful exposures. A swept pixel has a lunar exclusion in at least one frame **and** a positive contribution in at least one other. Each frame's `used_bits` records positive weight in row-major swept positions only. The companion also carries exposure times, track, fit residuals, unresolved saturation when available and the review choice. It lacks individual weight magnitudes. The master digest authenticates the file association but does not independently verify every metadata value.
3. **Geometry.** All three companions record a shared solar/lunar estimate, a circle review and an empty gap fit. CoronaHDR's external-contour search can miss an internal hole enclosed by a missing frame. EIP's [nested component search](../core/eclipse_geometry.py) recovers it. The optional conservative motion allowance is computed separately in CoronaHDR's `corona_filters.py`. Never add the stack margin a second time. EIP remeasures the gap and does not import the complete review or track. No independent solar centre is established by these files.
4. **EIP statistics.** With coverage enabled, [the reader](../core/eclipse_geometry.py) uses geometric coverage excluding the entire swept region. All swept pixels in these three files pass geometric coverage, are finite and have zero overlap with the unresolved saturation mask. The exclusion therefore removes all 43,526 swept positions across the three products from fitting. The [GUI](../gui/limb_controls.py) passes this as a statistics mask. The original source remains intact. The selected lunar boundary can separately remove finite samples from enhancement targets.
5. **Operators and display.** [NRGF](../core/nrgf.py) needs populated, varying annuli even at zero solar cutoff. [FNRGF and RHEF](../core/layer_export.py) also enforce explicit solar limits. [MGN](../core/masked_filters.py) can return a nonfinite sum if even one active scale lacks support. [Guided WOW](../core/layer_engine.py) uses statistics as targets unless separate AEL support is enabled. The Basic starter enables separation and excludes FNRGF initially. The measurements below are isolated layer tests. The L7 transition only adjusts alpha after numerical processing. It cannot supply missing samples or fix a poorly constrained solar reference.

## What the real weights show

For A, the retained job master matched the portable file. Its support, geometric coverage, swept region and all 26 per-frame positive-weight masks agreed with the master or companion. The summed frame weights in a 680² central window agreed with the combined weight map within 3.73 × 10⁻⁷ absolute. No matching retained job was found in the configured job locations for B or C.

Within A's swept area the median contributor count was 9. The median effective count, (Σw)² / Σ(w²), was **4.39**. A single frame carried over 90% of the weight at 1,468 pixels. Of 16,057 pixels with at least three contributors, 752 had an effective count below two. Frame 16 participated at 9,083 swept positions and never exceeded half the weight there. Neither count establishes independence or correct registration.

Before EIP, compare adjacent horizontal and vertical positive-luminance samples within 296 px of the rounded Moon reference on A. The 95th percentile of 200 × |a − b| / (a + b) was 5.67% across the swept boundary, 33.68% within the swept region and 4.66% outside. Corresponding p95 changes in normalized frame shares, half the sum of absolute differences, were 0.085, 0.184 and 0.034. Real emission and gradients can contribute. These populations occupy different radii. They establish pre-existing variation, without assigning a cause to individual structures.

## Controlled replay in EIP

Use the native contour crops, base and revised filter parameters from [the study script](../scripts/research/study_lunar_limb.py), 40% isolated layers, no solar curves, no transition and no emission detector. Keep validity and the Moon fixed. Decode `used_bits` over the true `swept_bits` positions, sum in integration order, check positive counts and verify the single-contributor total. For the contributor trial, restore swept samples with at least three contributors **only** to the statistical mask, still requiring geometric coverage. For the radius trial, change FNRGF and RHEF from 1.0 to 0.9 solar radii. These are sensitivity tests, not recommended thresholds.

Within the first 16 native pixels outside the actual missing component, swept fractions by 45° sector ranged from 26–98% on A, 8–13% on B and 27–100% on C. The most distant swept pixel lay 16.62, 2.50 and 17.75 px from the measured edge respectively. The default 1.0 solar start alone excluded 7,612, zero and 11,294 finite swept pixels from both FNRGF modes. NRGF with solar cutoff off still left 8,147, 148 and 8,534 swept pixels transparent.

The table reports p99 absolute differences between adjacent samples of (composite − common base) in percentage points. Both members of each horizontal or vertical pair are observed in the first 16 px. This fixed region catches gradients displaced away from the original solar reference. It differs from L7's changed-pair p95. Each cell gives baseline → trial. The trial uses the contributor change alone for NRGF and MGN, and both changes for the other three rows.

|Layer|A|B|C|
|---|---:|---:|---:|
|NRGF|20.32 → 4.69|2.00 → 1.71|16.40 → 4.17|
|Reference FNRGF|14.65 → 9.45|1.96 → 1.97|15.90 → 10.16|
|Continuous FNRGF|21.43 → 7.82|4.82 → 4.65|22.67 → 8.95|
|RHEF|13.68 → 5.37|3.82 → 2.88|13.17 → 6.65|
|MGN|11.35 → 6.44|7.06 → 7.12|11.13 → 7.54|

Continuous FNRGF on A gave 21.43 initially, 18.57 changing contributors alone, 22.04 changing radius alone and 7.82 together. On C the sequence was 22.67, 19.45, 10.21 and 8.95. On B lowering the start also introduced 153 transparent swept positions where none existed. Lowering a solar limit changes radial bin placement. It does not guarantee a usable bin.

The unchanged AEL Gate L with only the gap as the limit failed for all five baseline rows on A and C. With the indicated trials, reference FNRGF passed on both, Continuous warned on A and passed on C, and the other three warned on both. A warning still needs inspection. Separate AEL support moved guided WOW's median onset error from 10 to 0 px on A and 10.5 to 0 on C. Its p95 step across the swept boundary increased from 4.33 to 5.30 pp on A and 4.07 to 5.19 on C. A better onset can still reveal noise or genuine structure.

Using A's actual weights to require effective counts of 2, 3 or 5 retained 15,305, 12,798 or 7,813 swept samples. NRGF p99 was 4.78, 5.42 and 12.49 pp. Continuous FNRGF at 0.9 R gave 8.48, 10.96 and 4.62 pp. There is no single best threshold. These limited tests do not validate recovered structure, colour, clipping, noise gain or photometry.

## Recommended next experiment

1. Start with a read-only EIP inspector for the existing track and contributor data. Validate optional maps, frame indices, bit lengths, crop origin and counts. Keep earlier projects and missing metadata on the existing path. In CoronaHDR compare the nested measured component with the registered track and flag disagreement.
2. On retained jobs compare concentration of weights, exposure diversity, registration and frame-to-frame residuals with known emission and independent exposure subsets. Recheck A without the override only in a separate, explicitly chosen reduction. Keep signed stacking margins fixed across comparisons.
3. Test filter-specific statistical support with a separately measured solar reference. Require unchanged scientific gates, injected-detail sign, noise, false-hole and prominence checks across independent events. Keep the existing coverage option and zero transition default. Decide whether to extend the portable format only if actual weights improve held-out validation.

## L7.10 · Read-only inspector

30 December 2026 · [User guide and screenshot](processing.md#coronahdr-coverage-and-motion)

The [reader](../core/coverage_inspector.py) checks the selected companion against the loaded master digest, geometry, original canvas and packed mask digests. It validates frame indices, track circles, compressed lengths, nonempty support at every swept position and the single-contributor total when available. It selects sparse positions in original row-major order before translating to the working crop. Frame masks stay packed. No new fields enter EIP projects or CoronaHDR files.

The [dialog](../gui/coverage_inspector.py) samples the visible map and probes exact native pixels. The white contour is the boundary of the measured missing component, including any irregularity left by motion. Its signed offset uses distance to the current solar center minus the current solar radius. The selected cyan circle comes from the fitted per-exposure track. No extra stacking margin is applied.

**Filter support** reuses the native observation and statistics masks or builds private ones with the same preparation code. It shows eligibility before fitting, smoothing, normalization and interpolation. It accounts for explicit solar domains, positive-only modes, separate AEL targets and Tangential's output-only radius limits. The mask cannot predict empty bins or missing neighborhoods. A matching active native cache entry supplies the actual numerical alpha before the L7 transition. The inspector never runs a filter to fill a cache miss. An unavailable emission map or empty statistical support leaves the source diagnostics accessible.

**Retained weights** require an explicitly selected job with an identical master. EIP checks input order, shutter times, weight shapes and values, positive membership on the swept region, count planes and weight sums in the working crop. It reads one frame at a time in row strips and groups frames by shutter time. The weight sums use float32 with a relative comparison tolerance of 0.00002 to allow different summation orders. This path supports unscaled planes, including the float32 weights and byte counts in A. A separately exported, physically cropped master with a different digest cannot use a parent job. EIP's reversible source crop retains the original association.

### Verification

On macOS, the full working images reproduced 19,004 / 4,770 / 19,752 swept samples on A / B / C, including 1,298 / 750 / 1,088 single contributors. For an 800 × 1,024 working crop starting 180 px left and 500 px above each integer-truncated Moon center, totals were 12,740 / 3,068 / 13,222. The fitted centers shifted with the crop. A's retained maps agreed with the companion at every swept position in both views. The full swept median effective count was 4.385589 and 1,468 pixels exceeded 90% largest share. Only A had a matching retained job available.

For A, the sum of inspector array sizes in the uncached full-frame check was 152.7 MiB plus 355.8 MiB for optional job maps. These are retained array sizes, excluding temporary storage, shared input and Qt overhead. They are not process peaks. Sparse count and diversity storage saved 50.8 MiB. Weak references to the count, validity and effective-count arrays cleared after closing the offscreen dialog without forced garbage collection. Native Windows display behavior remains unverified.

[Tests](../tests/test_coverage_inspector.py) cover crop origin, sparse ordering, duplicate and unknown shutter times, missing masks, corrupted records, unequal weights, mismatched jobs, cache reuse and invalidation, statistical eligibility, read-only GUI interactions and cancellation. The full suite passed 854 tests. The inspector tests were repeated after the final storage and close changes. This work adds no automatic correction or new support threshold. Independent exposure subsets and registration review remain necessary.

## L7.11 · Exposure-level follow-up

The [reliability study](limb-reliability.md) compares the original statistical exclusion with contributor, shutter-time and effective-count rules and a confidence-weighted experiment. It separates repeatability on existing targets from the risk of enhancing additional pixels near candidate emission. The inspector remains read-only.
