# L7 · The lunar boundary in a CoronaHDR stack

[Implementation brief](roadmap/long-term/07-lunar-limb-protection.md) · [Solar curves](radial-quality.md) · [Joint CoronaHDR and EIP examination](coronahdr-eip-limb-audit.md)

## Before changing the pipeline

On 30 December 2026 the working tree at 399abe8 included L2 and L6. Three local SHA-matched, floating-point CoronaHDR masters have a missing frame around the observed field. OpenCV external contours therefore omit the separate missing Moon inside it. All three full-frame automatic measurements returned no gap. The sidecars supplied identical solar and lunar references within each file. A local closed-component measurement gives the following independent check. Distances in this table are native pixels relative to the reference circumference, sampled on missing contour pixel centres.

|Master|Canvas|Reference R|Contour offset range|Fitted semiaxes|Circle / ellipse RMS|Stack margin already applied|Swept / single exposure|
|---|---|---:|---:|---:|---:|---:|---:|
|A|5810 × 4587|273.64|−14.45 to +0.73|271.92 × 265.70 at 106.67°|2.325 / 0.582|0|19004 / 1298|
|B|7033 × 4694|447.12|−0.91 to +1.60|447.83 × 447.72|0.391 / 0.389|0|4770 / 750|
|C|5809 × 4586|273.64|−17.66 to −1.25|269.87 × 263.22|2.467 / 0.577|−2|19752 / 1088|

A and C are related reductions. B gives different sampling. These data cannot identify calibration, registration, optical scatter or the exposure responsible for a particular feature. Small serrations already visible in the unfiltered coverage survive all tests. Motion flags indicate lower support, not proof of false detail. Keep the original samples, including swept-only RGB, and exclude those pixels from the statistical estimate. No new stack margin. The optional conservative filter margins are 12.87, 1.34 and 13.64 px.

At 1:1, east of the gap on A, the reference circle leaves a strip of the base visible inside the enhanced region. There are 7612, 0 and 11294 finite pixels inside the circle respectively. Using 1024², 1216² and 1024² native crops, revised encoding and 40% independent layers, measure the absolute difference of (composite − common grayscale base) between adjacent finite samples across the reference. The 95th percentile in percentage points on A / C is 22.88 / 17.57 for NRGF even with solar cutoff off, 20.23 / 17.40 for reference FNRGF, 25.24 / 25.23 for Continuous, 16.17 / 18.53 for RHEF, 12.82 / 11.92 for MGN and 14.88 / 16.71 for original NAFE. No such pairs on B. The alpha step precedes presentation. Multiply darkens immediately, Overlay may jump either way. Combining layers can increase that difference. Repeated broad concentric bands appear in the reference Fourier model on A before stacking layers. Continuous removes the obvious staircase here but retains its configured solar start. Its existing 8 px fade reduces the first step to 0.63 pp on A while shifting the brightness change outward.

A separate null on a 384² constant 0.4 float64 field, centre (191.3,192.7), R62 and ±3°, produced a Larson–Sekanina residual of ±1.6653e−16 from rotated bilinear arithmetic. The zero input span lets this scale to the entire 0–1 encoding range, producing 6.506 pp RMS at 40% Linear Light. Unsupported footprints return zero. Neither the sensor nor the export caused this texture.

## Test design and decision rules established before selection

The script records eight 45° sectors clockwise from image +x in native exterior bands [0,1), [1,2), [2,4), [4,8), [8,16), [16,32), [32,64), [64,96). Last band is a comparison region, potentially still affected by broad filters. Distance is Euclidean to the nearest pixel centre of the connected missing component minus 0.5 px. Missing samples have a negative sentinel and never enter a statistic. Local detail is RMS about a support-normalized σ1.5 Gaussian. Band amplitude and derivative use one-pixel means of the difference from the base. Low/high are excursions against that base, not proof of overshoot. Jumps use adjacent valid pairs. The paired controls subtract a smooth radial scene from the same scene plus straight and curved rays and a loop. Sign only counts injections above 0.001 magnitude. Noise gain compares two independent realizations (4000 photoelectrons per unit, read σ4). A false hole enlarges the excluded region by four square-kernel pixels each side and compares only common observed samples. Additional fixtures include two inclined off-axis ellipses, a moving jagged intersection, RGB emission and a clipped arc.

|Layer at 40%|Injected correlation|Same sign %|Noise gain|False hole RMS pp, first 8 px|
|---|---:|---:|---:|---:|
|NRGF|.888|58.1|1.74|.18|
|FNRGF reference|.822|78.5|1.31|2.12|
|FNRGF continuous|.976|99.9|1.44|1.11|
|RHEF|.950|99.8|1.99|.16|
|MGN|.931|54.5|2.42|1.69|
|Adaptive at benchmark threshold|1|100|1|0|
|ISO 01|.976|91.3|1.13|.23|
|ISO 04|.989|99.0|1.28|.22|
|Angular|.999|99.9|1.00|.12|
|WOW guided|.466|55.4|2.24|1.25|
|WOW plain|.925|53.8|2.07|1.77|
|WOW bilateral|.920|64.6|2.51|2.17|
|NAFE original|.968|99.3|1.54|2.10|
|NAFE limb-aware|.994|99.1|1.42|.39|
|Tangential|.878|95.1|2.46|1.59|
|Larson–Sekanina|.974|94.9|1.87|1.30|

These are response tests of nonlinear display blends. A brightness offset alone can change a sign. Adaptive was effectively inactive at this threshold. On a float32 flat the only substantial inner texture was Larson–Sekanina (5.138 pp RMS). Require its effect to round to zero within one 16-bit code and retain nonconstant results exactly. Require any geometry repair to recover the independently cropped component, leave unrelated invalid and swept support excluded as before, and reduce the misaligned step on both affected stacks without displacing it to a new unsupported edge. Require no change on an already correct selection. Reject universal attenuation if a sector develops a new band, if distant pixels change, or if it weakens known detail unnecessarily. Preserve all AEL gates and require independent editable opacity and channel alignment.

## Candidate comparison

With the true contour on A and C, the reference-circle step p95 drops from 12.82 to 0.18 and 11.92 to 5.49 pp in MGN. NRGF on C falls from 17.57 to 2.97 with solar cutoff off. A still has a 22.88 pp step. The first well-sampled annulus or convolution footprint can lie outside the actual missing gap. Lowering FNRGF to 0.9 R shifts its model and lowers the C Continuous reading to 3.64 pp, but leaves A at 23.70. Changing a user's radial settings cannot be an automatic repair.

For a fitted ellipse, rotate to its axes and write ρ = hypot(x/a,y/b). The linearized distance (ρ−1)ρ / hypot(x/a²,y/b²) errs by at most 0.00023, 0.023 and 0.802 px at normal offsets 0.75, 8 and 64 px on a 70 × 56 ellipse (721 angles). Rotation preserves that Euclidean error. This gives a smooth geometric guide but misses irregular and partially sampled support. A binary layer already has a raster edge. Use its exterior pixel-centre distance with a half-pixel correction. This is a sampled approximation, especially at diagonals.

A separate sweep examines the first supported samples less than one pixel from the **observed** part of the central zero-alpha component, after masking missing data. Compare p95 absolute effect against the common base in pp. This is a different sample set from the reference-circle pairs.

|Layer|A hard → 8 px|B hard → 8 px|C hard → 8 px|A mean change within 8 px of actual gap|
|---|---:|---:|---:|---:|
|NRGF|22.77 → 0.68|14.76 → 0.53|18.89 → 0.58|+2.58|
|FNRGF reference|20.52 → 0.53|no step|17.69 → 0.61|+1.96|
|FNRGF continuous|25.04 → 0.81|no step|25.13 → 0.85|+2.76|
|RHEF|17.59 → 0.47|19.41 → 0.54|18.28 → 0.43|−1.55|
|MGN|12.30 → 0.43|no step|12.08 → 0.41|−1.82|
|Guided WOW|5.30 → 0.17|4.75 → 0.15|5.14 → 0.16|+0.02|

On A, 8 px lunar opacity, mid-gray contrast and both leave NRGF onset at 20.45, 21.00 and 20.43 pp. The corresponding 1 R solar opacity and contrast give 1.68 and 14.43 here. A fixed solar fade darkens or lightens unrelated sectors when the Moon moves. On the smooth synthetic case with injected rays, ordinary lunar opacity changes NRGF's mean by +4.57 pp even though it has no observed step. Targeting only the unsupported observed strip leaves that layer unchanged. Overlay opacity and mid-gray contrast coincide to rounding in unclipped regions. Linear Light clipping breaks that equivalence. Neither NAFE nor Larson–Sekanina has a demonstrated support step on these contour crops.

At widths 0/1/2/4/8/16/32/64 the A NRGF onset with cubic smoothstep is 22.77/18.43/8.20/2.50/0.68/0.18/0.05/0.01 pp. At 8 px linear gives 2.15, quintic 0.23 and a three-point PCHIP 0.57. The cubic has zero endpoint slopes, less central steepness than quintic and no extra control point. The 64 px cubic changes pixels beyond 64 px from the actual gap by up to 1.50 pp. Wider ramps remove real detail and can form a bright Multiply collar. No universal sampling or scale law emerged. The initial 0–16 px prototype was rejected in the follow-up onset tests below. The 8 px results above describe that experiment only. On C even 8 px can change an individual sector's Continuous ring mean by 20.98 pp at 40% opacity. The original source remains visible under the attenuated enhancement.

### Operator and emission limits

- Existing NRGF local polynomial and continuous estimates, chained and anchored partial annuli and the AEL multiple-anchor fit cannot define an unsupported ring. Keep its alpha zero. Continuous FNRGF can reduce the reference staircase farther out. The strongest 1 px sector gradient in legacy on A remains 11.15 pp at 8 px.
- MGN uses normalized Gaussian support. Keep the AEL unbiased ISO fits, angular pairs and classic options. A guard removes samples and can move a discontinuity outward. Excluding bright pixels or separating AEL target support changes the estimator. These choices must stay independent.
- WOW's multiscale whitening and bilateral guide can reverse apparent fine contrast even away from a support transition. A fade cannot validate the response. Retain the guided option in the transition test only where the central component actually suppresses coverage. Keep the plain and bilateral recipes unchanged. For NAFE the fuzzy FFT reference changes with the hole. Prefer comparing the existing limb-aware radial reference on affected data. No boundary extension, inpainting or extra FFT pass.
- Rotated samples near emission can create paired bright/dark responses. Keep complete interpolation footprints and independent target/statistics masks. Correct only an exactly constant input across support and targets, without an epsilon cutoff.
- The separate emission test keeps detected cores out of enhancement. Guard, bright-percentile exclusion and core protection are different experiments. Preserve the existing original-RGB layer and its own edge softness. Channel alignment, grades and the final two-pixel black edge can still change displayed colors. They follow the grayscale layer test and cannot explain the earlier discontinuity. Check against the source before identifying any faint feature.

## Selection and validation

### Keep the actual boundary

The missing outer frame in a CoronaHDR master is one connected component. A valid stack reference gives a second way to locate a closed disk inside that frame. Flood the missing component at the **Moon** reference, reject contact with the image edge or an implausible extent and fit on its local box with a one-pixel border. Keep the existing completeness and fit checks. Reject a closed defect elsewhere when the reference is available. The recovered semiaxes and centre agreed with the independently cropped fit to within 0.01 px on A, B and C. This does not certify the physical shape of the Moon.

For newly recovered gaps the GUI preserves the prior reference circle and offers the measured contour explicitly. Choosing Automatic again follows that contour. A measured contour cannot silently disappear on a source edit. For partial arcs keep the working geometry and crop the final output if necessary. A manual ellipse can describe an independently known outline. The existing conservative choice adds only the **filter** margin. A zero width cannot change the layer channels. The separate Larson–Sekanina fix changed 30,289 encoded samples on the float32 flat to neutral 32768. Its residual is exactly zero and the remaining 40% blend effect is 0.4 of one 16-bit code. The other 217 saved image/alpha pairs from twelve synthetic scenes and controls, including nonconstant rotations, were identical. All 218 alpha planes matched.

### One-sided transition

Use the layer's actual zero-coverage component containing the selected lunar centre. It incorporates the selected geometry, footprint, statistical exclusions and any solar cutoff already in the layer. From this component take **only observed, valid** centres as seeds. A missing pixel alone cannot cause a fade. If there are no seeds, leave the original alpha alone. This is intentionally narrower than fading every observed pixel near the Moon.

For each supported pixel, let D be the Euclidean distance to the nearest seed centre and w the requested width in native pixels. With t = clamp((D − 0.5) / w, 0, 1), store round(alpha16 × t² × (3 − 2t)). This preserves zero coverage, never increases opacity and stays on the same side of the underlying brightness for an individual blend. The native sample at D = 1 is unchanged for w ≤ 0.5. Fast preview scales w and integrates the cubic over [D − 1, D]. That approximation cannot recover information missing from the preview grid. A transition that would be truncated at the artificial calculation window is bypassed.

|Moving irregular mask, Continuous FNRGF, east, 1:1|Same crop with 2.5 px transition|
|---|---|
|![Hard start on the synthetic moving limb](images/lunar-motion-before.png)|![Reduced first step with the existing loop retained](images/lunar-motion-after.png)|

The arc of unenhanced samples remains visible. This method cannot infer the Fourier statistic in an unsupported annulus or correct optical scatter. A broad residual ring deserves a check of the actual solar start, statistical coverage, brightness and per-layer opacity.

### Quantitative results at 2.5 native pixels

For each contour crop measure p95 of the absolute adjacent difference of the enhancement effect on observed horizontal and vertical pairs with at least one changed alpha. This includes both the first step and the remainder of the transition. Values are percentage points at 40% opacity. A dash means no change. The final column measures the mean brightness shift within 8 px of the actual gap on A.

|Layer|A before → after|B before → after|C before → after|A mean shift|
|---|---:|---:|---:|---:|
|NRGF|20.99 → 7.22|12.41 → 7.90|16.75 → 7.54|+1.07|
|FNRGF reference|14.00 → 7.05|—|15.89 → 8.21|+0.77|
|FNRGF continuous|22.08 → 10.34|—|22.62 → 11.27|+1.08|
|RHEF|13.82 → 7.67|8.34 → 4.60|13.14 → 4.75|−0.54|
|MGN|11.56 → 5.93|—|11.21 → 5.94|−0.77|
|AEL bilateral WOW|5.93 → 4.68|5.71 → 4.37|5.89 → 4.60|+0.02|

The first-sample effect on A fell from 22.77 to 5.71 pp for NRGF, 20.52 to 4.44 for reference FNRGF, 25.04 to 6.79 for Continuous, 17.59 to 3.98 for RHEF, 12.30 to 3.58 for MGN and 5.30 to 1.39 for guided WOW. All 36 targeted layer/crop comparisons agreed exactly with the unrestricted experimental masks. No changes were measured beyond 64 px on these six scenes. A deliberate solar cutoff farther out can change pixels there on other images.

**Local exceptions matter.** On C the strongest one-pixel sector-mean gradient for Continuous rose from 9.27 to 11.46 pp, despite the smaller adjacent-pair p95. One ring sector changed by 12.75 pp. Across the fixed solar reference on C, NRGF went from 17.57 with the circle to 2.97 with the contour alone and 8.48 with the transition. MGN on A went from 12.82 to 0.18 then 6.04. A ramp redistributes the change. Try geometry alone first, especially when Multiply already leaves a bright strip. Use zero if the local result gets worse. Combining ten strong layers can amplify texture and clipping. The stack in the gallery is a stress test.

For injected structure in the first 8 px, reference FNRGF correlation changed from .822 to .838, sign agreement from 78.54% to 79.37%, noise gain from 1.307 to 1.291 and false-hole RMS from 2.116 to 1.648 pp. Continuous correlation changed from .9760 to .9752 and false-hole RMS from 1.112 to .994 pp. RHEF correlation changed from .950 to .951 but false-hole RMS **increased** from .164 to .250 pp. NRGF, MGN and guided WOW had no relevant step on the injected rays. The moving-mask NRGF result affected only 14 pixels. These tests do not establish preservation of every faint structure.

### Scientific gates and defaults

The bundled AEL Gate L measures the onset of usable detail. With the gap alone as the limit and the same thresholds, verdicts at zero and 2.5 px agree for all six layers on all six test crops. On A and C **all six already fail**. For example C reference FNRGF median onset error grows from 2.5 to 5.5 px. The gap alone is a poor predictor of usable support in those stacks. Further exposure-level work is needed to distinguish real structure from low-support artifacts. Gate D against the unchanged display passed all 18 comparisons on the real crops. The three small synthetic scenes were too small for a verdict. A pass here does not exclude short arcs or local brightness changes.

On B, 3 px newly fails Gate L for guided WOW. At 4 px the moving scene also loses acceptable onsets. With Protect emission active, adding a second 2 px fade introduces an MGN failure on A. At 8 px all six synthetic emission cases newly fail even though the between-layer check passes. The existing guided WOW failure and between-layer failure on A with emission protection remain open. No threshold was changed. The shipping candidate therefore caps width at 2.5, pauses it during emission protection and defaults to **0**. There is no automatic width or per-filter override. Try **2** only on a visible step and inspect every affected layer at native resolution. Revisit broader transitions only with more independent instruments, labelled emission and exposure coverage.

### Operator comparisons

These are RMS local contrasts in percentage points within eight native pixels of A's measured boundary. Each value pools the squared sector RMS by observed count. An edge contributes to this measure just like a real ray. Lower contrast alone cannot justify a change.

|Layer or setting|Contrast pp|Interpretation|
|---|---|---|
|NRGF multiple anchors / chain / anchored chain / solar cut|2.82 / 1.87 / 2.82 / 2.82|Removing the explicit cutoff alone can leave a statistical threshold.|
|Continuous revised / compatible / existing 8 px fade|3.12 / 2.15 / 1.54|Encoding and model support independently affect appearance.|
|RHEF current / legacy|3.16 / 3.42|Equalization can emphasize a poorly sampled innermost rank.|
|MGN / adaptive / adaptive low threshold|2.21 / 1.43 / 1.43|The adaptive comparison on this stack gives little evidence for a new edge method.|
|ISO 01 unbiased / classic / separate support|1.52 / 1.79 / 2.24|Separate statistics change the response at the first valid footprint.|
|ISO 04 unbiased / classic / separate support|1.45 / 1.81 / 2.16|Retain selectable edge handling.|
|Angular revised / bounded / compatible|1.43 / 1.47 / 1.58|Weak response on A at this setting.|
|WOW guided / plain / bilateral|1.66 / 2.38 / 2.34|With denoising disabled, cumulative guided scales 1–6 give 2.08, 1.97, 1.86, 1.79, 1.76 and 1.74.|
|NAFE original / limb-aware|2.97 / 2.57|The false-hole control favours the existing limb-aware reference.|
|Tangential revised / compatible / relative|1.59 / 2.59 / 2.17|Encoding changes the apparent edge.|
|Larson–Sekanina linear / log|1.43 / 1.50|Log input changes the response to bright features.|
|Ten-layer stack, 0 / 2.5 px|4.80 / 3.81|The same comparison on B is 6.51 / 6.41 and on C 5.60 / 5.02.|

There was no 0 or 1 clipping within the first eight pixels of these grayscale stack comparisons. This does not measure source-channel saturation. In the synthetic motion control a 4 px statistical guard increased Continuous contrast from 2.41 to 3.64 and lowered MGN from 2.57 to 2.11. Bright exclusion raised the rotation response from 2.58 to 2.78. A universal guard is inappropriate.

Within 2.5 px of the two known rotated ellipses the sampled Euclidean distance differed from the analytic closest point by 0.251 and 0.248 px RMS, with maxima 0.498 and 0.499 px. This is pixel-grid accuracy. The centre of a moving stack and a fitted ellipse are not measurements of the subpixel chromosphere.

### Prominence overlap

On the PSB display base with Continuous at 40%, compare widths 0 and 2.5 before grading. With mask softness 3 px, 68 changed pixels overlap the red selection on the moving synthetic case, 513 on A, none on B and 479 on C. All fully opaque prominence pixels are identical at softness 0, 3 and 10. Maximum change in red minus green across these overlaps was less than 2 × 10⁻¹⁴ pp. A partly transparent mask still reveals the underlying corona. Absolute channel brightness there changed by up to 12.70 pp on the synthetic and 20.73 and 19.40 pp on A and C. Inspect semi-transparent edges with original RGB visible. The red selection and the experimental emission detector are distinct heuristics. Neither verifies physical origin.

## Preview and exports

On the 2048 × 1536 native source crop of A at (2144,1718), the offscreen PySide6 window exposed the same numerical edit in Basic, Standard and Expert. Editing width in manual mode succeeded with numerical calculation forbidden. Switching to automatic and requesting full resolution populated the native cache. The fast 1500 × 1125 display and the reduced native image differed by 0.01005 RMS on [0,1] with NRGF and FNRGF. The native worker input quantized to 16 bits matched its exported display TIFF exactly. Always judge narrow arcs at 100%.

A separate Crop first replay used the same rectangle, observed boundary, verified statistical coverage, both L6 contrast profiles and editable opacity masks. Only the two enhancement transparency channels changed between zero and 2.5 in the seven-layer PSB. Both filter RGB planes, masks and all other channels matched. The layered TIFF replay matched those filter channels, the flattened RGB16 TIFF and the decoded RGB JPEG. The JPEG is a lossy preview. A synthetic red feature overlapping the transition left the dedicated RGB prominence TIFF and its mask byte-identical in both crop workflows. Width never rewrites the original master.

Photoshop 28.1.0 reopened that PSB with both masks. The native flattened TIFF differed from EIP by 0.814 codes on average, p99 3 and maximum 5 out of 65,535. Disabling the FNRGF mask changed 8,623,126 channel samples. No Affinity checks were run. The existing layer model is unchanged. Re-edit transition width and contrast in EIP and radial opacity in either application.

## Memory and reproducibility

The filter result and support cache exclude transition width. A support or geometry edit still uses the normal numerical cache keys. Store a uint16 alpha patch per affected layer and supply it by row, including when a cached filter pair lives on disk. A neighbourhood can extend around a jagged gap or a sector of partial coverage. A thin analytic annulus can miss these pixels. Independent strips cannot establish connectivity by themselves. A cached distance map would require a new key for each support revision and keep a larger float array alive through export. Calculate it locally and release it after forming alpha.

The working half-size is ceil(1.2 × longer semiaxis + scaled width) + 3 px, clipped to the processing canvas. Admission adds 48 bytes per window pixel for simultaneous patches, arithmetic, input and distance-transform work. The charge is zero during bypass or emission protection. With a very large Moon the box may span the crop. No full-size mask is added merely because the source is large.

- **Physical Mac.** Apple M4, ten cores, 24 GiB, macOS 27.3.1, Python 3.14.11, NumPy 2.5.4, SciPy 1.18.1. On A/B/C, one active native patch held 0.84/2.25/0.83 MiB with 7.59/20.28/7.50 MiB traced peaks. No charged patch remained after dropping the reader.
- **Isolated allocation test on that Mac.** A synthetic lazy alpha reader supplied an identical 1.1 R cutoff on both 10,242 × 7,169 and 4096 × 3072 logical grids, radius 465.985. The 1131² box costs 58.56 MiB of admission. One patch retained 2.44 MiB. Five simultaneously active patches retained 12.20 MiB and peaked at 34.17 MiB traced. This test simulates five active cutoffs. Python allocation tracing can miss native workspaces. Process samples below include native allocations but can miss brief peaks.
- **Forecast simulation only.** Replayed Windows and macOS installed-memory APIs at 16, 32 and 64 GiB, ten threads, 17 bytes per loaded source pixel, the graded crop and both contrast settings. With 1 GiB OS available after loading, the 1.71 GiB minimum exceeds admission by about 829 MiB. At 2 GiB, estimated workspace is 1.72 GiB with 480 MiB of staged pairs and three NAFE levels. At 9 GiB or installed minus 2 GiB available, the 3.80 GiB plan starts six NAFE levels alongside ISO 01. Same staging and first dispatch in all 24 paired forecasts. Free memory and temporary storage matter even on a 64 GiB PC. Keep Crop first and automatic checks enabled.

### Physical large-image checks

All runs loaded the deterministic 10,242 × 7,169 RGB master. The automatic process samples below use 50 ms intervals. RSS includes source storage, Python, codecs, native workspaces and caches. These are separate runs with varying headroom.

|Run|Width|Peak RSS GiB|Observed result|
|---|---:|---:|---|
|Crop first at (3380,1977), 4096 × 3072, graded|2.5|5.41|Six NAFE level workers alongside ISO 01. Verified 18 layers, 13 masks and 945,334,654 PSB bytes.|
|Same crop with an additional 2 GiB ceiling after load|2.5|4.52|Four NAFE levels alone, 480 MiB of staged pairs and automatic admission still active.|
|Full-frame NRGF with solar opacity, cached off comparison|2.5|6.12|8,216 changed pixels. Finite output, unchanged source and no remaining pins or reservations.|
|Earlier full-frame graded stress test|8|7.93|One NAFE level worker, staged pairs, 18 layers and 85 verified channels. PSB size 5,618,222,352 bytes.|

The last row exercised the prototype before the scientific limit was tightened. Its width is unavailable in the final build. Full-frame verification at 2.5 used the isolated NRGF case. All graded runs used ten enhancements, L6 contrast, independent opacity masks and original prominences. Staging directories were removed. The full-frame run's destination peaked at 10.34 GiB excluding the input. Leave the larger forecast disk allowance available for different data.

The two final-width crop exports had identical compressed data in all 85 channels, matching RGB16 TIFF pixels, JPEG samples, linear float channels, validity, prominence pixels and masks. Their TIFF pixel SHA-256 was `9e075daa2c73fd78a8c2e4f12b97dc78f018a83709fc515cef89298e3ade4bb1`. The two PSB file sizes differed by two bytes. Channel identity does not require byte-identical metadata. The 2 GiB replay lowered the image budget ceiling after loading. It was a constraint on additional tracked memory on this Mac, not an operating-system RAM limit.

### Repeat the tests

Use the project environment, a fresh private directory for each command and enough space for intermediate planes. The first run retains native scientific samples. Omit the three companion arguments to use synthetic cases alone. A synthetic-only run needs no private data. Do not publish a real-image run.

```sh
python -B scripts/research/study_lunar_limb.py /private/path/study A_EIP_settings.json B_EIP_settings.json C_EIP_settings.json --synthetic --experiment
python -B scripts/validate_large_export.py /private/path/crop --graded --normalization compatible --crop-first 3380 1977 4096 3072 --contrast --limb-width 2.5
QT_QPA_PLATFORM=offscreen python -B -m unittest discover -s tests -v
```

Open the generated `index.html` at 100%, 200% or 400% with nearest-neighbour scaling. Real 1, 2 and 3 correspond to A, B and C in argument order. The gallery compares a reference circle with measured contour renders where they differ. The image transfer and crop stay fixed. The extra 8 px ramp images are experimental. The partial scene clips the eastern arc.

- `baseline.csv` contains per-layer sector values at zero transition. New runs include the corrected constant-field rotation. The historical null is recorded above.
- `verification.csv` compares alpha, the fixed solar reference, first sample, distant pixels and adjacent pairs in the affected strip. `sectors.csv` adds per-band protected layers and the two ten-layer composites.
- `ramps.csv` contains the isolated sweeps. `pairs*.csv` holds the injection, noise and false-hole controls. Sector −1 combines 0–8 px.
- `gates.csv`, `colour.csv` and `inner_limit.json` retain the onset, ring, prominence overlap and rejected double-transition evidence. The console records fitted geometry and peak traced bytes.
- For a full-frame stress run omit the crop arguments and check the forecast and free disk first. The large-image validator uses a known circular gap with a deliberate 1.1 R solar start. This is separate from the displaced and moving geometries in the research script.

## Regression and remaining evidence

All 848 offscreen tests passed on the final run. The first run exposed a missing tooltip on the paused-state label. The focused test and full rerun passed after adding the explanatory text. The suite includes original-input and mask checks, both crop routes, history, presets, recovery, cancellation, reservations and cached-only rendering. The final synthetic study reproduced the paired statistics and colour overlap CSV exactly. The companion checks were repeated against all three matching real masters.

Before considering any default change, compare independent eclipses and optical sampling, relate the persistent A/C onset failures to registered exposures and inspect the strongest angular sectors at 1:1. Recheck under native Windows pressure and on physical 16/32/64 GiB hosts. A real 73 MP exposure set was unavailable. The synthetic and real results here support only a narrow, reversible display correction. They do not establish quantitative photometry.
