# L7.26 · Exposure contributions and the moving lunar limb

[Parent](07-lunar-limb-protection.md) · [Independent emission evidence](07-25-independent-emission.md)

## Criteria fixed before new trials

Use the L7.13–25 inputs, exposure splits, geometry and recipes. Reproduce the 172-column 17–18 px result, the 8–28 px peak and the 2 px upper tails. Keep the two primary cameras separate. Use Sony and EcMov to test behavior without the retained samples. Short means ≤4 ms for these observations only.

- Reproduce the integrated RGB within .005 plus 2 ppm, exact positive support and counts, recorded effective counts and swept membership. Unknown evidence must remain distinguishable from zero. Require bounded shares, no source changes, no frame cube, exact masks and no invented observations.
- Accept a nested gap correction only for an enclosed missing component consistent with the lunar reference. Recover synthetic rotated axes within 1 px, retain native contour coordinates including mild irregularity, reject clipped, ambiguous and unrelated holes and preserve existing valid fits. Compare to EIP on the actual masters. Do not change registration, the Sun, manual review, output format or integration defaults.
- Compare unprotected, 2.5 px, Soft lunar limb and Smooth start. Require the [L7.20](07-20-rhef.md) and [L7.24](07-24-emission-confidence.md) screens including ≥20% smaller Canon step and ≥10% lower peak on both, no more than 5% worse tails, noise or split error, ≥95% outer contrast, no new clipping or coverage changes and exact colored nulls. Retain the [L7.14](07-14-contributions.md) integration criteria including ≥10% smaller median exchange without higher p95, ≤5% effective count loss and ≤2% synthetic error regression per case. Require held detail, visual and angular checks before adoption. A failed necessary condition rejects a treatment.
- Check all filter families, independent short observations and synthetic motion. Inspect both native sides, full compositions and strips. Run both eligible suites and the physical Mac 73 MP Crop first check. No simulated memory or Affinity. New portable fields require a separate decision.

## Results · 31 December 2026

**Adopt the geometry fix and two read-only maps. Keep the existing HDR weights and filter statistics.** Some gaps have no usable observation. The concentric step also involves how a filter ranks other rays in the same solar ring. Changing the stack cannot solve both.

[Canon gap at 400%](../../../artifacts/l726/comparison.png) · [Study gallery](../../../artifacts/l726/index.html) · [Full compositions](../../../artifacts/l726/fields.png) · [Unwrapped limbs](../../../artifacts/l726/strips.png) · [Measurement summary](../../../artifacts/l726/summary.log)

### From detector to display

Traced the current CoronaHDR calibration, registration, lunar exclusions, aesthetic matching, tiled integration and exchange against the retained products. The Nikon preparation subtracted a full dark containing bias and divided by a normalized flat. Dark temperature matching included user confirmation. Canon used the declared black level and selective defect repair, without measured dark or flat correction. Empirical exposure matching applies a green-derived gain and channel planes. These are relative, processed camera values. Neither acquisition establishes absolute radiance or an independent optical point spread function.

The inverse map samples at native centers. Each frame keeps its own lunar exclusion and detector footprint. Coverage must survive interpolation. Lunar, saturated, low-signal and defective samples receive no weight. The tested jobs used feathered reliability. Positive weight mass determines observed RGB. Zero mass stays missing. The first step in diagnosis is to check the unenhanced master. The second is to separate the display edge, solar cutoff and change in the filter distribution. See [L7.13](07-13-registration.md), [L7.15](07-15-optical-onset.md) and [L7.20](07-20-rhef.md).

CoronaHDR's outer-contour search missed **all four** gaps inside a missing outer frame. In [exchange.py](../../../../CoronaHDR/src/coronahdr/exchange.py), find the eight-connected missing component containing the lunar reference in a temporary validity mask. Reject a finite or off-canvas seed and any path to the border. Apply the existing native circle, rotated ellipse, angular coverage, residual and lunar proximity checks. Preserve the measured contour. The existing initial **Observed gap** option can now appear where the preview previously fell back to a circle. No change to a linear master, solar reference, margin, manual review, calibration or integration.

| Master | Semiaxes, px | Ellipse RMS, px | Unresolved saturation in study crop | Detached missing pixels |
| --- | ---: | ---: | ---: | ---: |
| Nikon | 271.92 × 265.70 | 0.58 | 2,213 | 0 |
| Canon | 353.13 × 345.31 | 1.18 | 8,658 | 40 in 9 islands |
| Sony | 447.83 × 447.72 | 0.39 | 3,031 | 0 |
| EcMov | 547.00 × 543.14 | 5.19 | 14,730 | 262 in 7 islands |

All four SHA-256 digests of the ordered native contour coordinates match between [CoronaHDR](../../../../CoronaHDR/artifacts/l726/real.log) and [EIP](../../../artifacts/l726/check.log). The EcMov ellipse alone misses local irregularities. A synthetic rotated, rippled, nested gap failed before the change and matched the isolated contour afterward. Tested a competing hole, reference mismatch, crop clipping, a channel-specific invalid sample, finite black data and a connection to the border.

**Detached gaps.** All 40 Canon pixels had a detector view outside the Moon and zero unsaturated eligible views. At working pixel (156, 483), all 13 such views flagged saturation. Checked all 63 per-frame masks against the combined flag. EcMov's portable record marks all 262 detached pixels as unresolved. Individual masks were unavailable for that camera. Flags describe the registered sampling footprint and cannot show that every individual sensor site clipped. Saturation somewhere in the sequence is common even at observed pixels. [Per-pixel evidence](../../../artifacts/l726/J/gaps.csv) · [All four checks](../../../artifacts/l726/gaps.log).

### What the maps establish

- In [EIP's inspector](../../processing.md#coronahdr-coverage-and-motion), **Unresolved saturation** comes from the existing optional version 1 mask. Validate its bounded length, canvas, association and absence of observed conflicts. A malformed map gives a warning and leaves usable history intact. **Short exposure share (≤4 ms)** sums weights of exposures no longer than 1/250 s and divides by total weight. Require all shutter times, verified retained weights, contributor counts and agreement with swept membership. Zero is distinguishable from unavailable. [Canon saturation](../../../artifacts/l726/J/saturation.png) · [Nikon weights](../../../artifacts/l726/A/inspector.png) · [Canon weights](../../../artifacts/l726/J/inspector.png).
- The [offline study](../../../scripts/research/study_exposure_support.py) streams 26 Nikon and 63 Canon samples in exposure order using 128-row arithmetic blocks. Recovered 820,807 and 677,059 observed positions within the specified RGB tolerance. Verified counts, effective count (Σw)²/Σw², positive support and diversity against archived evidence. The largest absolute short-share difference from the GUI was 1.79 × 10⁻⁷ and 3.58 × 10⁻⁷. The user-facing maps never adjust the filters.
- [Nikon](../../../artifacts/l726/A/atlas.png) and [Canon](../../../artifacts/l726/J/atlas.png) diagnostics also show each rejection count, maximum share, motion, and the disagreement of disjoint short RGB coadds. The median symmetric green difference on jointly measured swept positions was 7.36% and 6.31%. The halves share calibration and transforms. They test repeatability, without establishing emission identity. For [Sony](../../../artifacts/l726/Sony/atlas.png) and [EcMov](../../../artifacts/l726/EcMov/atlas.png) continuous weights and split tests are unavailable. Counts and shutter diversity are known only in the swept region. No transfer of weights between cameras.
- Registration uncertainty remains partial. Reused the L7.13 broad-band shift checks with correlation ≥.45, reverse error ≤.75 px and peak margin ≥.025. Ten of 26 and 33 of 63 frames had a qualifying split-sector comparison. The map averages each linked frame's median split displacement with its local integration weight. Median estimates on linked swept pixels were .55 and .95 px. Median linked weight fractions over the whole swept region were only 23% and 18%. Report coverage separately and abstain without links. These are disagreement proxies. No transform correction is justified.

### Where the step originates

For neighboring positions take the smaller of each frame's two normalized weights. The green difference at this common mass measures a within-frame change. The remaining contributions give an exchanged term. The two add to the observed change. Neither term by itself identifies an artifact. Real gradients, optical spill and registration error can enter both.

| 17–18 px along 172 contour normals | Nikon | Canon |
| --- | ---: | ---: |
| Changed frame membership | 13 | 163 |
| Median mass exchanged | 2.93% | 3.31% |
| Mean common green change relative to row 17 | −2.985% | −1.674% |
| Mean exchanged green change | −0.175% | −0.957% |
| Combined change | −3.160% | −2.631% |

[Native Nikon pairs](../../../artifacts/l726/A/rays.csv) · [Native Canon pairs](../../../artifacts/l726/J/rays.csv). In the brightest 1% of [Nikon rings](../../../artifacts/l726/A/tails.csv) starting at 284 and 286 px, median short share rose from 39.0% to 99.7% and median effective contributors fell from 9.76 to 6.14. For [Canon rings](../../../artifacts/l726/J/tails.csv) starting at 372 and 374 px, the share rose from 37.1% to 97.4%, median saturation flags from 34 to 53 and effective count fell from 15.03 to 4.86. The full-ring median share barely moved, from 14.87% to 14.89%. The upper tail influences other rays via RHEF. In display units, the Canon step of −1.124 points contains −.165 from the base, −.193 from FNRGF and −.767 from RHEF, rounded independently. Do not equate display points with linear green percentages.

### Rejected alternatives

**Integration.** [Adjacent swept pairs](../../../artifacts/l726/exchange.csv) covered 35,806 Nikon and 58,204 Canon comparisons. Boosting short mass by 25% and renormalizing reduced median absolute exchanged green by 2.0% and 1.0%, below the 10% minimum. Penalizing dominant shares by multiplying each share p by 1−p/2 or raising p to .85 increased median exchange and p95 on both. All retained positive support. The [120 optical control rows](../../../artifacts/l726/optical.csv) include fixed and moving masks, irregularity, shift, gain, scatter, extreme brackets, one or two observations and nulls. On ordinary motion the boost improved gradient RMS by only .59% and worsened the static case by .08%. Identical-signal differences remained at floating-point roundoff. No new integration default.

**Statistics.** Set q to twice the excess of short share over .5, clipped to [0,1]. Tested hard cuts at 90% share, continuous RHEF mass 1−q, FNRGF and NRGF eligibility, and a second score multiplying q by the L7.24 repeated red confidence. Mixed trials used the L7.24 half weighted-rank, half overlapping-rank combination and FNRGF score threshold .5. Original targets, solar center and display stayed fixed. Compare [Nikon](../../../artifacts/l726/A/trials.csv) and [Canon](../../../artifacts/l726/J/trials.csv) results in absolute display percentage points.

| Recipe | Nikon 8–28 px peak | Canon 8–28 px peak | Canon 17–18 px step |
| --- | ---: | ---: | ---: |
| Off | 2.028 | 2.858 | 2.858 |
| Existing 2.5 px | 2.028 | 2.858 | 2.858 |
| Soft lunar limb | .898 | 1.177 | 1.177 |
| Smooth start | .865 | 1.124 | 1.124 |
| Smooth with continuous short weighting in RHEF | .962 | .877 | .766 |
| Smooth with short-share mixture | .694 | .882 | .804 |
| Smooth with repeated red and short-share mixture | .713 | .881 | .810 |

The final mixture lowered the primary peaks by 17.5% and 21.6%. [Split RMS](../../../artifacts/l726/split.csv) changed by less than .2% and p99 rose by less than 1%. Outer contrast stayed within .2%. In the [synthetic test](../../../artifacts/l726/controls.csv), a long-exposure channel limit created identical short shares for a red feature under two physical interpretations. Gradient RMS fell from .001886 to .000968 on moving emission and .001789 to .000980 on irregular emission. It rose from zero to .001510 for a genuine red coronal feature with identical RGB. Both mixed trials fail the colored null. Flat fields remained exact.

The NRGF substitution barely changed the peaks. Applying the ≥90% exclusion across [19 Nikon](../../../artifacts/l726/A/others.csv) and [19 Canon](../../../artifacts/l726/J/others.csv) configurations changed raw alpha in ten per camera, including WOW, MGN, Tangential and ACHF variants. NAFE and Larson–Sekanina preserved coverage but altered local contrast. In those two tables the legacy column labels “confirmed” and “red” denote the short-only and repeated-score stress tests respectively. Reject the shared exclusion. Missing evidence left [Sony](../../../artifacts/l726/Sony/trials.csv) and [EcMov](../../../artifacts/l726/EcMov/trials.csv) unchanged.

**Photographs.** Compared with the [three Spain references](../../prominence-rendering.md#the-three-spain-references) for separation of narrow emission and fine coronal rays. Reviewed Natural, Fine tones, 65% saturation at 100%, 200% and 400%, both limbs and entire fields. [Nikon](../../../artifacts/l726/A/inspect-mix.png) and [Canon](../../../artifacts/l726/J/inspect-mix.png) retained pink cores and the small Canon gap. The subtle shoulder difference is hard to distinguish at field scale. Sony still shows a split feature and EcMov holes remain. Smooth start full-field trial changes reached at most 5 and 3 code values in 8-bit proofs. No newly clipped channels in [ungraded crops](../../../artifacts/l726/color.csv). Fully selected foreground and missing pixels remained exact. This review cannot certify a physical improvement or resolve the separate L7.24 grading issue.

## Portable exchange design · proposed only

Keep the current two-file exchange usable on its own. [Reopened all four copied pairs](../../../artifacts/l726/portable.log) without a job folder. Verified original mono, RGB, saturation, swept mask, counts and shutter diversity after translating the native crop. The file digest ties the record to the image. It does not authenticate every claim about acquisition. The inspector checks saturation consistency against the image but cannot verify the camera decision without individual exposures.

If approved later, compare an optional lossless tiled attachment with a compact region-only extension. Bind the attachment to the exact master and companion digests, dimensions, origin, parent crop and axis order. Include units, shutter threshold and explicit validity per field. Prioritize contributor counts, shutter diversity, effective count, largest share and short share. Include the relevant annuli beyond the swept positions. Keep split disagreement and registration coverage separate from absolute accuracy. No paths, source names, serial numbers, exposure cube or inferred emission label. Validate sizes, finite ranges, tile offsets and checksums before allocating. Allow safe cancellation, atomic publication and verified legacy fallback. Test nested crops, missing or swapped files, and reopening after removing job access. The [CoronaHDR handoff plan](../../../../CoronaHDR/docs/eip-handoff-plan.md) records the same proposal. No production schema, new export setting or writer was introduced.

## Validation and reproduction

- [EIP](../../../artifacts/l726/final.log) passed 913 tests with six simulated memory fixtures excluded. [CoronaHDR](../../../../CoronaHDR/artifacts/l726/recheck.log) passed 664 tests with 13 memory fixtures excluded and four existing skips for Windows and mode restrictions. Rechecked the targeted inspector, exposure and geometry tests. No Affinity, native editor or Windows execution.
- On the physical 24 GiB Mac, the new retained arrays cost one byte per working pixel for optional saturation and four for short share when verified shutters are available. Both are tracked and admitted. Boolean unpacking uses a temporary native mask. Retained FITS planes stream in 128-row sections. The two real short-share planes took 4.00 and 4.05 MiB and [released on close](../../../artifacts/l726/ui.log) with no reservations. The proof processes peaked at 4.55 and 5.67 GiB RSS on [Nikon](../../../artifacts/l726/A/field.log) and [Canon](../../../artifacts/l726/J/field.log).
- The [73 MP synthetic Crop first test](../../../artifacts/l726/large.log) used 4096 × 3072 and ten filters with automatic admission. Sampled peak RSS was 3.75 GiB. Final pins and reservations were zero. The RGB16 TIFF digest matched L7.25. Verified the full-size JPEG preview, linear sources, composite, 18 layers and 13 masks. This run measures the export path with the inspector closed.
- Run the offline study with the EIP environment and PYTHONPATH set to the project root. Supply the camera key (A, J, Sony or EcMov) and matching settings path. Retain the L7.13 registration, L7.14 samples and audits, L7.15–18 native study sources and L7.24 split archives. The program writes only under ignored artifacts/l726. Local companion procedures include [gap flags](../../../artifacts/l726/gaps.py), [integration](../../../artifacts/l726/exchange.py), [optical controls](../../../artifacts/l726/optical.py), [filters](../../../artifacts/l726/trials.py), [split exposures](../../../artifacts/l726/split.py), [colored controls](../../../artifacts/l726/controls.py), [inspector proofs](../../../artifacts/l726/photography.py), [fields](../../../artifacts/l726/fields.py) and [gallery](../../../artifacts/l726/gallery.py). These links require the private workspace. CoronaHDR tests and diagnostics use that project's external artifacts link.

The next useful observation for a saturated island is an independently verified shorter exposure with usable signal at that lunar position. For a band traced to upper-tail statistics, preserve those observations and evaluate a new estimator against genuine red structures before changing a filter.
