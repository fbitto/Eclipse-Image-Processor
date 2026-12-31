# L7.18 · Elliptical limb and filter validation

[Parent](07-lunar-limb-protection.md) · [Earlier criteria](07-15-optical-onset.md) · [Inspection](07-17-prominence-inspection.md)

## Criteria before trials

Keep circular solar models centered on the Sun. Derive visibility separately from the lunar contour or rotated ellipse. Treat statistical eligibility as a third field. Never fill gaps or move a measured boundary to disguise a residual. Separate input, filter response, support, opacity, edge treatment and restored RGB.

Use all production families and ACHF variants. Compare known complete skies with circular, tilted, displaced, moving and irregular holes, uniform fields and injected signals. Inspect four native masters, the existing 2.5 px transition and the Soft lunar limb recipe. Check normal profiles and sectors, native cartesian crops, emission and the outer field. Preserve the L7.15 adoption criteria. Require ≥15% lower onset p99 on both primaries against off and ≥10% against 2.5 px for a new control, ≤5% loss of outer detail, no new clipping, gaps, stronger collars, worsened detail polarity by over one percentage point or worse emission outcomes. Check transfer independently. A change to a familiar look requires photographer review. Leave compatibility paths, originals, attribution and admission intact.

## Result · 30 December 2026

**Implemented in development.** The photographer selected [Presets → Smooth start · FNRGF + RHEF](../../processing.md#lunar-limb-protection) as a separate option. It reduces the circular edge visible where enhancement begins on observed sky. It also gives up some local enhancement. Keep Soft lunar limb, the defaults and saved recipes unchanged. **No candidate qualified for a new processing control or an automatic change.** The fixed boundary comparison and emission test below still matter.

[Native application comparison](../../../artifacts/l718/native.png) · [Six study treatments](../../../artifacts/l718/compare.png) · [Four local fields and 360° strips](../../../artifacts/l718/index.html) · [Nikon inspector](../../../artifacts/l718/verify/A/inspect.png) · [Canon inspector](../../../artifacts/l718/verify/J/inspect.png). These links require the private study artifacts. No camera data or reference images are distributed.

## Why an ellipse still shows circular arcs

Three fields answer different questions.

1. The distance from the **solar** center divided by the solar radius defines circular annuli, rotation and the editable radial curves. The radius at which a model starts can cross the measured lunar outline. For FNRGF Multiply on base B with layer L and effective opacity w, the added signal is w B (L − 1). Turning on a gray layer at nonzero opacity darkens the sky, even for a weak feature. Continuous fitting reduces repeated bin edges but leaves the activation cutoff.
2. The **lunar** outline determines which part of the sky is occulted. Motion can make the common gap an intersection of disks. A circle or ellipse can reject observed data. Holding the solar reference and coverage fixed gave the following counts of additional observed pixels excluded from the layer targets. The circle here has the fitted center and equal area, with radius √(ab). The contour respects each finite input pixel.
3. **Statistical support** determines which observations can estimate a local mean, spread, rank or angular fit. Coverage loss and incomplete footprints can delay a layer even where RGB survives. Conservative coverage can exclude genuine prominences. The [L7.13 registration](07-13-registration.md), [L7.14 weighting](07-14-contributions.md) and [L7.15 optical](07-15-optical-onset.md) limits still apply. The selected coverage mask alone cannot identify blur, exposure reliability or true emission.

| Master | Semiaxes px | Solar R px | Circle excluded | Ellipse excluded | Contour excluded | FNRGF switches coincident with 1 R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nikon | 271.92 × 265.70 | 273.64 | 1,267 | 26 | 0 | 1,153 / 1,153 |
| Canon | 353.13 × 345.31 | 354.91 | 2,583 | 619 | 0 | 1,143 / 1,143 |
| Sony | 447.83 × 447.72 | 447.12 | 43 | 42 | 0 | No observed crossing |
| EcMov | 547.00 × 543.14 | 547.10 | 1,498 | 425 | 0 | 1,888 / 1,888 |

Counted transitions between zero and positive alpha on pairs of observed samples of the [L7.17 sweep](07-17-prominence-inspection.md), separately for each FNRGF mode. Sony has no observed samples inside 1 R in that strip. A large gradient near 1 R can still exist on the active side. The two primary ellipses are rotated by 106.67° and 106.75°. Their solar centers differ from their lunar centers.

### The dark gaps

Nikon and Sony each had one connected missing region. Canon had the central gap plus **nine disconnected islands totaling 40 pixels**. Every pixel with a positive contribution across the 26 Nikon or 63 Canon frames corresponded to a finite master pixel, and conversely. For Canon, all 2,520 frame/pixel combinations at the islands were rejected. Counting lunar masks first gave 2,383 occulted and 137 saturated. At the visible one-by-five slit near the pink knot at crop (156, 481), those counts were 248 and 67. The slit was already present before enhancement. The existing two-pixel display antialias retains 15.625% of the adjacent corona at the first pixel center before the separate prominence overlay, making a thin hole look wider.

EcMov had seven other islands totaling 262 missing pixels in the study crop. Their origin is upstream of EIP. Individual rejection reasons remain unverified without retained frames. All four Soft lunar limb and Smooth start color proofs had zero fully black observed pixels and zero lit missing pixels. Keep these holes explicit. A neighboring luminous pixel supplies no measurement inside the gap.

## Filter audit

Used the production layer engine on four native crops with the observed contour and L7.15 statistical support. Verified identical encoded pixels, alpha and 2.5 px protected alpha for all 16 archived configurations per camera. Also measured legacy RHEF, log Larson–Sekanina and Adaptive ACHF at a 6.7 px kernel radius. The baseline uses shared AEL support. A separate run below checks the experimental split used in Basic.

- **FNRGF** fits circular solar sectors. Sparse arcs change angular estimates. Both modes switched at 1 R. A 2.5 px fade changes the size of the first response without moving this cutoff. Changing the lunar ellipse to match the solar circle loses data.
- **NRGF and RHEF** use populated solar bins. At NRGF's 0 R setting, missing statistics still leave some inner bins without a usable result. With 2 px bins, their first positive alpha lay a median 2 / 3 px beyond the first observation on Nikon / Canon. Only 821 of 1,318 and 77 of 1,231 switches respectively coincided with 1 R. Rank interpolation also matters on smooth fields.
- **NAFE** had no internal zero-alpha crossing. Local normalization can change strongly near an asymmetric neighborhood. Removing the radial background in the limb-aware method greatly reduced synthetic sensitivity. That changes the look and requires separate assessment.
- **WOW and MGN** depend on spatial footprints. Plain and bilateral starlet kernels normalize available taps. MGN can lack usable local spread. Median active delays for MGN were 6 / 10 px and for plain WOW 9 / 12 px. Shared AEL bilateral WOW followed statistical support at 12 / 15 px.
- **ACHF** uses opposite accepted pairs for Adaptive. A 0.5 px radius has no off-center pair, so the archived trial was effectively neutral. The 6.7 px run uses the 10% relative threshold. The two AEL isotropic variants use supported solar profiles and normalized Gaussian estimates. Their shared-support alpha switches all coincided with the coverage edge. Angular ACHF additionally needs supported polar interpolation. It had six observed exits on Canon and 35 on EcMov.
- **Tangential** needs angular support on solar-centered arcs. Median delay was 11 / 14 px. **Larson–Sekanina** rotates about the Sun. An unsupported shifted footprint can produce neutral detail even with nonzero alpha. Log mode also requires positive input. Neither mode had an observed alpha switch on the primary strips. Check the response as well as transparency.

### Controls for coverage and direction

For irregular edges, sampled 16 outward steps along gradients of the central gap's signed distance, differentiated after a 1.5 px Gaussian on distance alone. Excluded pairs with a missing endpoint. P99 absolute normal steps of the **change from base**, in display percentage points, without transition were as follows.

| Operator | Nikon with / without coverage | Canon with / without coverage |
| --- | ---: | ---: |
| Continuous FNRGF | 23.20 / 18.07 | 19.54 / 17.39 |
| NRGF | 21.41 / 4.38 | 19.29 / 4.86 |
| RHEF | 14.97 / 5.82 | 13.64 / 5.48 |

Removing conservative coverage made some steps smaller but changed the statistics and darkened the mean NRGF response from −7.88 to −11.58 points on Nikon and −6.67 to −10.61 on Canon. Separating AEL targets from statistics took WOW active coverage from 32% / 21% to 100% / 100% along these normals. Its p99 rose from 7.09 / 6.40 to 8.21 / 8.71. Isotropic 01 rose from 4.88 / 2.86 to 12.15 / 18.66. More active pixels alone cannot establish better detail. Keep both support policies intact.

## Known signals and artifacts

Compared each 40% layer on the same complete and masked scene. The Sun, injected texture, bright knot, radial law and noise stayed fixed when removing data. Used a flat case, a radial gradient and five structured scenes with a circle, rotated ellipse, displaced ellipse, two moving disks and a corrugated boundary. Each nonflat field used clean, seed 101 and seed 102 inputs. The 19 configurations produced 3,610 band records and 456 paired noise measurements.

The following means use the five structured scenes, three seeds and equal weight for the 0–2, 2–5 and 5–10 px bands, without protection. Error is RMS difference from the same layer on the complete sky in display points. Step is p99 absolute normal difference of the added signal in points. Noise is the median ratio of noisy-minus-clean output RMS to input noise RMS over the first 16 px. Values include true structure, nonlinear response and changes to fitted statistics. A low value alone can result from a nearly inactive layer.

| Operator | Error | Step | Noise ratio |
| --- | ---: | ---: | ---: |
| FNRGF reference / Continuous | 1.12 / 0.27 | 10.32 / 12.00 | 7.81 / 1.77 |
| NRGF | 0.23 | 2.44 | 1.56 |
| RHEF legacy / Continuous | 0.13 / 0.11 | 7.45 / 5.53 | 2.61 / 2.60 |
| NAFE / limb-aware | 9.11 / 0.50 | 2.36 / 1.17 | 1.60 / 1.48 |
| WOW AEL / plain / bilateral | 1.87 / 8.33 / 5.15 | 6.11 / 4.72 / 5.67 | 5.01 / 4.13 / 4.06 |
| Adaptive ACHF 0.5 / 6.7 px | 0.00 / 1.23 | 0.00 / 20.09 | 1.00 / 8.49 |
| ACHF ISO 01 / ISO 04 / angular 4 | 3.98 / 4.07 / 0.05 | 1.21 / 1.65 / 0.26 | 1.06 / 1.21 / 1.00 |
| MGN | 6.84 | 4.99 | 4.38 |
| Tangential | 0.70 | 7.75 | 3.35 |
| Larson–Sekanina linear / log | 0.48 / 0.63 | 3.26 / 4.85 | 1.71 / 2.74 |

The flat field had at most 0.011 points RMS change for legacy RHEF and under 0.001 for the others. The bright synthetic signal already had 1,260 samples at or above unity in these structured bands. Retained the overshoot to stress the operators. No layer exceeded that count. The real 0–50 px bands had no clipped values before the black overlay.

The normal sweep also records the 1st and 99th percentiles of signed changes, range of row means and standard deviation of 12 equal-arc sector means. In the 2–5 px band on Nikon / Canon, Continuous FNRGF gave a dark tail of −26.03 / −23.72 points and sector deviations of 8.99 / 7.72. Continuous RHEF gave bright tails of +14.79 / +15.97 and row ranges of 0.48 / 0.75. An angularly localized step can be large while a circumferential average looks smooth. The L7.17 strip follows measured radial intersections along fitted normals, with nearest samples that can repeat. The separate distance-gradient check above and Cartesian pairs below avoid relying on a single unwrap.

## Photographic decision

The [Druckmüller Spain photographs](../../prominence-rendering.md#the-three-spain-references) show fine forks, quiet intervals, small detached features and occasional strong emission. Used these as visual references only. In the native comparisons a bright curved shelf above the quiet upper limb and a thin dark seam beside a bright knot persisted at 2.5 px. Smooth start brought the quiet limb closer to the base. The pink structures stayed distinct, with less local contrast in adjacent rays. Slow start removed still more of that texture. Canon's black slit and some pale or dark shading remained. The underlying observation, emission overlay and filter response must be inspected separately.

Both recipes use 40% Continuous FNRGF and RHEF with the existing 2.5 px transition where allowed. **Smooth start** uses the existing shape-preserving cubic opacity interpolator through (1 R, 0), (1.05 R, 0.40), (1.2 R, 1) and (3 R, 1). The first derivative is zero at 1 R. FNRGF still falls to zero by 5.9 R. Soft lunar limb begins at 0.30 at 1 R. The masks coincide outside 1.2 R. The independent layer contrast setting, lunar support and emission protection follow the existing preset rules.

### Filter-induced step

P99 absolute difference of **result minus base** between adjacent observed horizontal or vertical pixels, both within 4 px of 1 R and 34 px of the measured gap. Display percentage points before edge and prominence overlays. Same 100-ring revised-normalization study throughout.

| Master | Off | 2.5 px | Soft lunar limb | Smooth start | Slow start |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nikon | 25.188 | 17.352 | 4.984 | 0.720 | 0.167 |
| Canon | 21.331 | 13.360 | 4.232 | 0.593 | 0.133 |
| Sony | 13.841 | 12.524 | 3.675 | 0.295 | 0.066 |
| EcMov | 24.417 | 15.643 | 4.703 | 0.244 | 0.053 |

Compared with Soft lunar limb, the reductions on the primary crops were 85.5% and 86.0%. The high-pass RMS of the added signal at 1–1.08 R fell from 0.549 / 0.632 points to 0.132 / 0.131. This measure includes the artificial edge itself. Slow start fell further to 0.055 / 0.048. Across 32–128 px, added gradient RMS changed by less than 2% from Soft lunar limb on each master.

Other trials kept the same baseline. An 8 px smoothstep from lunar distance gave 3.94 / 3.40 points. Independent 4 / 6 px fades from connected inactive FNRGF / RHEF support gave 3.67 / 3.60. Scaling by blurred statistical coverage gave 2.90 / 2.29. A mask-normalized Gaussian of layer response at σ 2.5 gave 3.81 / 3.88 and lost 54% / 47% of outer gradient RMS. Tapering only FNRGF gave 3.30 / 2.83. Moving both cutoffs to 0.9 R gave 5.35 / 4.82. Retain the original kernels, limits and coverage policy.

### Total step and adoption criteria

Here the metric includes **base brightness**. Fix the adjacent observed pixel pairs crossing the edge of the region affected by the old 2.5 px treatment, inside 32 px. Report p99 absolute step in points. The last column uses all adjacent observed pairs inside 32 px.

| Master | Base | Off | 2.5 px | Soft lunar limb | Smooth start | All pairs Soft → Smooth |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nikon | 11.52 | 29.41 | 20.37 | 11.08 | 11.52 | 4.57 → 3.66 |
| Canon | 8.41 | 22.83 | 7.56 | 6.82 | 7.95 | 5.28 → 4.79 |
| Sony | 9.27 | 14.80 | 14.57 | 7.70 | 9.19 | 3.26 → 1.76 |
| EcMov | 2.33 | 24.74 | 7.80 | 3.37 | 2.31 | 3.00 → 1.16 |

Canon fails the required improvement over 2.5 px. In three fields the fixed step increases from Soft as more of the base shows through. The AEL Gate L emission check still returns FAIL for both layers in both recipes on the primary images with emission protection off. It measures risk in emission zones before RGB restoration. No extra fade, new algorithm, default change or scientific recovery claim follows from these results. The approved preset exposes a reversible photographic choice using existing controls.

A separate synthetic stack test paired the same filtered scene before and after occultation, with a common clean display base. Four silhouettes × Gaussian σ 0.25, 0.85 and 1.75 px × three paired shot-noise seeds gave 36 comparisons within 16 px. From Soft to Smooth, gradient RMS error fell from 0.005143 to 0.004366 and polarity agreement for reference gradients above 0.005 rose from 97.68% to 98.25%. Mean absolute error in injected emission fell from 0.010158 to 0.006721. All three measures improved in all 36 cases. No clipping. Mean p99 total step rose slightly from 5.158 to 5.177 points. Each control has its own complete-scene reference, so a weaker filter can reduce these errors. The test cannot prove preservation of real fine structure.

### Residual band beside the Canon prominence

The [native comparison](../../../artifacts/l718/native.png) shows a faint pale band in the lower right strip. To locate its cause, averaged the 172 columns from midpoint +58 through +229 of the L7.17 sweep. From 17 to 18 px outside the Canon contour, luminance fell 1.124 points. The base contributed −0.165, FNRGF −0.193 and RHEF −0.767. Both protected alphas were 100% throughout those samples. The RHEF opacity mask rose smoothly by 1.64 points while the encoded rank layer fell 9.74 points.

Holding the base, FNRGF, geometry and opacity fixed, recomputed only Continuous RHEF. The 2 px covered result matched the exported layer exactly. Using all observed pixels for statistics reduced the total step there to 0.218 points. Using 4 px covered bins gave 0.321. The largest step anywhere from 8 to 28 px was still 0.877 points with 4 px bins, now at 9 px. On Nikon, 1 px bins increased this peak from 0.865 to 1.347. This implicates changes in the solar annuli's sampled brightness distributions. Widening bins can move the residual, and disabling coverage admits partly occulted samples. Keep the existing bin width. Compare RHEF alone and reduce its opacity locally if the band competes with genuine detail. Evaluate angular support and rank stability on independent data before revising the operator.

## Application validation

Tested the actual themed PySide6 window offscreen on a physical 24 GiB Apple Silicon Mac. Used the archived native RGB crops, their own solar coordinates, observed contour, matched CoronaHDR coverage, Natural rendering at 0 EV and 65% saturation. Selected each menu action. The application used compatible normalization and integer widths of 14 / 18 px (98 / 99 FNRGF rings). The gallery above shows the isolated study. The menu preserves shared settings, so exact pixels depend on the session.

- Recombined the actual 16-bit base, filter pixels and alpha with the two mask choices. The cutoff metric fell from **4.303 to 0.569** points on Nikon and **4.042 to 0.553** on Canon. Inspected both native L7.17 windows, the upper limb and the active prominence sectors.
- Full-resolution RGB8 preview versus exported TIFF converted to 8 bits had zero p99 difference and at most one code on both crops. A separate half-size engine replay compared the pre-overlay luminance to an area reduction of the full render. Within 32 px the Smooth start p99 difference was 0.67 / 0.56 points, versus 2.18 / 1.28 for Soft. The largest Canon discrepancy still reached 9.38 points. Use native preview for narrow features.
- Exported uncropped 1,024² and 1,030² fields, then both crop modes at (31, 35) with sizes 959 × 951 and 965 × 957. All six PSB and layered TIFF pairs yielded identical flattened 16-bit RGB TIFFs within each pair. Verified twelve JPEG companions. Process full image matched the corresponding full-image rectangle exactly. Crop first recalculates statistics on a smaller field, so its rendering can differ. The two radial masks, validity, statistics and float input crops matched the translated rectangles exactly in both modes.
- Independently decoded six PSBs with psd-tools. Both filter RGB planes, transparency and editable radial masks, plus prominence RGB and mask, matched the layered TIFF files exactly. Verified original float32 RGB for every observed pixel in the twelve source packages. No black observed pixels, filled holes or clipped highlights in the native Smooth start TIFFs.
- Applying the second recipe reused cached numerical results. Interrupted composition during radial mask evaluation, verified cancellation, zero residual pins and reservations, then rendered identical pixels from cache. No changes to admission, scheduling, layer storage, export schema, project version or AEL code.
- Measured incremental traced Python/NumPy allocation during warmed cached composition. With one composition worker, Soft and Smooth both peaked at **27.70 MiB** on Nikon and **28.95 MiB** on Canon. The normal threaded GUI runs varied with strip overlap, 64.48 / 58.51 MiB on Nikon and 65.67 / 69.16 on Canon, Soft / Smooth. These are allocation peaks on these crops, not process RSS or full-master forecasts. One additional point per existing curve adds no image plane.
- **897 eligible tests passed**. The two new tests exercise a real numerical cutoff on a rotated synthetic hole and a reversible preset with manual ellipse, A/B, Undo/Redo and recovery. Skipped the six simulated memory fixtures and Affinity as requested. No new native editor or Windows comparisons.

## Reproduction and limits

Run from the root with the project environment and `PYTHONPATH=.`. Each command writes private study outputs beneath `artifacts/l718/`. The two truth runs need no camera data. The real runs require the matching L7.15 source and layer archives, L7.16 RGB and L7.17 coverage for A, J, Sony and EcMov. Replay requires the corresponding L7.14 registered samples and the original CoronaHDR job result directory.

```sh
python scripts/research/study_elliptical_limb.py truth
python scripts/research/study_solar_onset.py truth
python scripts/research/study_elliptical_limb.py real
python scripts/research/study_solar_onset.py real
python scripts/research/study_solar_onset.py gallery
python scripts/research/study_elliptical_limb.py replay J "/path/to/Canon/job/result"
```

Per camera, `edges.csv` records switches, delays and exits. `normal.csv` records profiles before presentation. On real data the reference is the base, so the error column measures change. `sensitivity.csv` holds the independent normal and support tests. `trials.csv` and `gates.csv` separate filter change from total brightness. Multiply display values by 100 for points. Keys off, soft, preset, short and zero mean unprotected, 2.5 px alone, Soft lunar limb, Smooth start and Slow start respectively. The private verification folder holds application captures and export packages.

Further work requires independently resolved short exposures of emission, faint rays and quiet sectors. Assess close-to-limb texture and real flux on new sequences before relaxing coverage, shifting any model cutoff or making a photographic preset automatic. No local recipe can reconstruct frame samples rejected upstream.
