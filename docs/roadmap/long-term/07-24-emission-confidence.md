# L7.24 · Joint emission-aware statistical support

[Parent](07-lunar-limb-protection.md) · [Baseline](07-23-validation.md)

## Criteria set before experiments

Freeze registration, the measured moving lunar contour, solar center, display, original RGB, target validity and conservative statistics ceiling. Missing, unreliable and emission are separate properties. Count an absent short observation as unknown. Do not recover samples by relaxing coverage. Compare unprotected, 2.5 px, Soft lunar limb and Smooth start. Use Nikon and Canon independently, with Sony and EcMov as transfer checks.

- Repeat the L7.20 test on the 172-column sector. Reduce the Canon 17–18 px step by at least 20% and the 8–28 px peak by at least 10% on **both** primary images vs Smooth start. No increase over 5% in worst sector, inner p99, split RMS or split p99. Keep 95% of outer contrast. Check displaced edges, support and nuisance rings. Measure the unavoidable base independently.
- Require finite bounded confidence, exact nulls on neutral inputs, no added targets, no change to missing pixels, no new clipping, and unchanged original foreground. In controlled scenes compare the same measured sky with and without injected emission, on clean observed rays. Require at least 10% reduction of off-emission gradient error on both moving and irregular scenes, no scene with more than 2% worse RMS, no polarity loss over one percentage point and no damage to real bright knots. Include a colored non-emission control. Check independent shutter groups where available. A color label alone is insufficient.
- For a grade change require fewer clipped channels on both primary crops, no added clipping, no increase of near-edge p99, no visible new contour or color loss and at least 95% outer contrast. Preserve ungraded pixels when bypassed. Require visual agreement at native scale and on complete compositions before any adoption. No alteration to CoronaHDR output without a separate decision.
- Exercise all filters and ACHF variants, guard against new sampling holes and preserve editability, automatic memory safeguards and cancellation. Recheck the 73 MP Crop first workflow and eligible suite. No time, Affinity or simulated RAM tests.

## Decision · 31 December 2026

**Complete as an isolated experiment. Retain the current production path.** The combined model reduced measured peaks on both primary crops. It also reassigned real colored structure in a negative control. The same observations are compatible with two different physical explanations. Further tuning on these two cameras cannot resolve that ambiguity. No new preset, project setting, hidden mask, CoronaHDR output or AEL change.

[Local gallery](../../../artifacts/l724/index.html) · [Nikon and Canon comparison](../../../artifacts/l724/comparison.png) · [Study script](../../../scripts/research/study_emission_confidence.py) · [Regression tests](../../../tests/test_emission_confidence.py). Private images, registered inputs and intermediate files stay outside version control.

## Trace and confidence maps

CoronaHDR samples each prepared frame with its registered inverse transform. In the archived feathered-reliability jobs, coverage must survive the sampling footprint. Lunar occultation, saturation, low signal and defects exclude contributions. Integration divides weighted RGB sums by weight mass. Zero mass leaves missing data. Checked the current streaming and aesthetic paths against retained per-frame samples and the version 1 history. Kept the transforms fixed following [L7.13](07-13-registration.md). Track spans include registration and fitting uncertainty.

| Master | Frames | X / Y center span in px | Swept pixels | Single contributors there | Red candidates / statistically eligible / repeated eligible |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nikon | 26 | 17.20 / 5.81 | 19,004 | 1,298 | 3,327 / 322 / 312 |
| Canon | 63 | 21.79 / 6.85 | 30,675 | 1,584 | 6,310 / 577 / 562 |
| Sony | 9 | 1.02 / 1.46 | 4,770 | 750 | 952 / 882 / unknown |
| EcMov | 63 | 14.14 / 4.51 | 23,292 | 802 | 0 / 0 / unknown |

Each native study crop matched the current master RGB, mono, translated coverage and swept mask exactly. Reconstructed Nikon and Canon from 89 registered samples. Counts, positive support and effective sample sizes matched the archived replay. P99 absolute RGB differences were .0051 and .0067 in linear source units using float32 sample archives. All observed RGB satisfied the prior tolerance of .005 absolute plus 2 ppm relative. No independent registration, optical calibration or equivalent Sony and EcMov sample archives. [Identity checks](../../../artifacts/l724/check.log) · [Replay](../../../artifacts/l724/replay.log)

The seven diagnostic planes separate four questions.

1. **Was anything observed?** Missing means the original RGB is invalid. The independent statistical ceiling requires observation, coverage and absence from the swept mask. Never extend that ceiling.
2. **How concentrated are the weights?** Use min(1, effective count / 4), where effective count is (Σw)² / Σw². On the other two cameras only the swept positions have a count and shutter-diversity proxy. Elsewhere reliability is unknown. A missing count leaves the existing weight alone.
3. **Is the red signal repeatable?** Compute the original unfeathered Natural red heuristic in lunar coordinates. For the two primary cameras make separate ≤4 ms weighted coadds in disjoint shutter halves. Take the smaller of the two short scores where both exist. The repeated score E is the minimum of that result and the master score. Unknown short evidence abstains. Repetition measures consistency and cannot identify an emission line.
4. **How should a sample affect a solar ring?** Trial mass is the eligibility indicator times (1−E), optionally multiplied by reliability. The target image stays untouched. Solar annuli remain circular, with the observed moving lunar boundary and source validity handled separately. [Nikon maps](../../../artifacts/l724/A/map.png) · [Canon maps](../../../artifacts/l724/J/map.png)

## Radial trials and the counterexample

Tested hard exclusions at E ≥ .5, continuous log-intensity ranks, median/MAD upper-tail gating, effective count, partial weights, green as a statistical proxy and local overlap. Weighted quantiles interpolate at cumulative sample mass centers with the largest weight scaled to one. Equal weights recover the reference grid. Keep the existing distribution below 12 effective samples. The overlap trial blends only affected quantile tables within three adjacent populated bins using a Gaussian of σ 1.5 bins and strength min(1, mean(E)/.01). No spatial convolution of the photograph.

With Smooth start, weighted RHEF reduced Canon's 17–18 px step from 1.124 to .543 display points but **increased Nikon's peak** from .865 to .996 at 15–16 px. Nikon's RHEF contribution there grew from .299 to .430. Half weighting left .869, green .875, and count alone .865. Local overlap reduced Nikon to .762 but left Canon's step at .949, missing the 20% gate. Applying the high-confidence cut solely to Continuous FNRGF left peaks .796 and 1.072. For NRGF + RHEF the changes were .592 → .587 and .936 → .935. [Nikon](../../../artifacts/l724/A/radial.csv) · [Canon](../../../artifacts/l724/J/radial.csv)

### Follow-up combination

Used the high-confidence cut for Fourier statistics and the rounded mean of weighted and locally overlapping RHEF layer codes on identical support. This exploratory combination was chosen after inspecting both cameras. The numbers below are absolute display percentage points in the original L7.20 sector, before the display edge and restored prominence layer.

| Recipe | Nikon 8–28 px peak | Canon 8–28 px peak | Canon 17–18 px step |
| --- | ---: | ---: | ---: |
| Off | 2.028 → 1.714 | 2.858 → 1.831 | 2.858 → 1.831 |
| Soft lunar limb | .899 → .758 | 1.177 → .762 | 1.177 → .749 |
| Smooth start | .865 → .716 | 1.124 → .882 | 1.124 → .698 |

With Smooth start the peak fell 17.2% and 21.5%. The Canon peak moved to 8–9 px, where the base accounts for .577 of .882 points. The worst 12-sector step changed from 1.584 to 1.580 and 5.768 to 5.767. Outer gradient RMS stayed within .2%, with no added clipping or alpha change. On disjoint halves each side used its own short coadd and RGB. RMS disagreement fell from .2576 to .2572 and .2146 to .2144 points, while p99 rose from .8186 to .8203 and .5879 to .5898. These small differences do not establish noise reduction. [Nikon decomposition](../../../artifacts/l724/A/joint-smooth.csv) · [Canon decomposition](../../../artifacts/l724/J/joint-smooth.csv) · [Other metrics](../../../artifacts/l724/combination.csv) · [Split results](../../../artifacts/l724/combination-pairs.csv)

**Why it fails.** On known skies compare adjacent observed pixels outside an injected knot with the identical occulted image before injection. Ten scenes × three noise seeds × four recipes × twenty layer or stack cases gave [2,400 measurements](../../../artifacts/l724/truth.csv). Smooth start results below are mean RMS gradient error in display points.

| Scene | Current | Combination |
| --- | ---: | ---: |
| Flat null | 0 | 0 |
| Moving | .1886 | .0846 |
| Irregular | .1789 | .0856 |
| Weak red injection | .0906 | .0557 |
| Uniform warm cast without emission | 0 | .0586 |
| Genuine stable colored structure | 0 | .2044 |

Off-knot p99 absolute errors fell from 2.889 to .726 points on the moving sky and 3.035 to .835 on the irregular sky. In the colored control, the same RGB feature is part of the desired signal. P99 error rose from zero to 4.081 points. Normalizing RGB by the median channel ratios at 1.2–1.5 solar radii removed all 21,145 false red votes in the seeded warm control but retained all 387 in the colored control. In the real data the normalization expanded eligible votes to 744 and 1,378. Treating every repeatable red feature as contamination has no defensible automatic fallback here. [Balance check](../../../artifacts/l724/calibrated.log)

## Spatial filters, display and visual checks

Ran all 19 L7.18 configurations with the original support and a red-only stress test on all four masters. Also compared the repeated-red exclusion on the primaries. Checked original alpha and the 2.5 px treatment separately. The Soft and Smooth preset comparisons apply to the two-layer radial stack.

- Ten configurations changed raw alpha on each primary. MGN, Adaptive ACHF at two scales, the three AEL ACHF variants, three WOW modes and Tangential lost coverage or changed response. With protection, guided WOW changed alpha at 423/701 positions. Isotropic 01 changed 290/507. Switching to separate AEL sampling activated 9,188/14,075 extra ISO 01 targets and 19,104/30,434 Angular 4 targets. Bilateral WOW still lost targets. Reject a shared veto. [Separate target check](../../../artifacts/l724/separate.log)
- NAFE and its limb-aware variant retained alpha but changed the display by up to 3.3/6.1 and 3.1/5.8 points respectively. Larson–Sekanina retained alpha with larger displaced responses, reaching 27.5/26.7 points in log mode. The radial configurations retained alpha. [Nikon](../../../artifacts/l724/A/others.csv) · [Canon](../../../artifacts/l724/J/others.csv) · [Sony](../../../artifacts/l724/Sony/others.csv) · [EcMov](../../../artifacts/l724/EcMov/others.csv)
- On observed adjacent pairs within 32 px, Nikon/Canon display luma p99 was 3.86/4.90 points before the display edge and 37.50/34.89 after the black overlay, before foreground restoration. All pairs in that final top percentile touched the two-pixel antialiasing zone on every field. Away from that zone, p99 remained 1.54/2.85. This intentional boundary is separate from the 17–18 px annular effect. Keep display antialiasing out of filter statistics. [Stage measurements](../../../artifacts/l724/inspection.log)
- The sky grade had zero ceiling hits. Neutral corona grading left 318/351/542/237 clipped channel values after foreground restoration, all outside selection. Tested a shoulder above .95, mapping excess t to .05t/(.05+t), encoded back into the existing RGB16 Linear Light layer. Preserving channel ratios removed clipping but darkened Nikon by up to .220 luma and emphasized colored outlines. Per-channel compression removed the hits with much smaller changes, but raised amber Nikon p99 from 36.107 to 36.128 points. The conspicuous Sony rim and EcMov holes persisted. Reject both. [Crops and differences](../../../artifacts/l724/clipping.png)
- Reviewed full fields, rectangular crops, signed differences and full unwrapped strips. Used the L7.17 inspector sampling code at 100%, 200% and 400% with Natural, Fine tones and 65% saturation. [Nikon](../../../artifacts/l724/A/inspect-mix.png) · [Canon](../../../artifacts/l724/J/inspect-mix.png). Compared against the [three Spanish reference photographs](../../prominence-rendering.md#the-three-spain-references) for restrained color and separation of thin rays. The trial slightly changes the shoulder beside the primary features. At field scale the distinction is difficult to see. Bright cores, the Canon gap and the fragmented Sony structure remain. The full-field combined Smooth start trial changed 155,599/159,113 pixels by at most 5/3 levels in 8-bit proofs. Coverage-only cameras abstained, yielding unchanged crops. No new emission, filled holes or fully selected foreground changes. A single visual review cannot establish physical accuracy.

## Validation and reproduction

[905 eligible tests passed](../../../artifacts/l724/tests.log), with six simulated memory methods excluded. Rechecked the three targeted tests after the final research helper changes. The expanded run reproduced all 1,728 original synthetic rows and the 240 current and mixed stack controls exactly. Unmodified reference crops for base, Soft and Smooth matched the archived L7.22 PNGs pixel for pixel. Verified [cancellation, map release and cache reuse](../../../artifacts/l724/safety.log). The study uses scoped substitutions in an isolated process, never in the application. No changes to user settings, file formats, admission or scheduling.

On the physical 24 GiB Mac the seven research planes retained 22.00/22.26/31.02/42.07 MiB. Traced peaks during crop map construction including inputs loaded by the helper were 111.17/112.47/93.09/126.23 MiB. Full-field weighted RHEF proof processes peaked at 5.12/5.79/6.61/6.20 GiB RSS. The full-field experiments translated sparse evidence from the native crop, avoiding a full-size confidence cube. There is no added application allocation. [73 MP synthetic Crop first](../../../artifacts/l724/large.log) used 4096 × 3072, ten filters and automatic admission. Sampled peak RSS was 5.02 GiB, with zero final reservations and pins. TIFF pixel SHA-256 matched L7.23. Checked JPEG, linear companions, PSB composite, 18 layers and 13 masks. No Affinity, native editor or Windows runs.

From the project root run the [study](../../../scripts/research/study_emission_confidence.py) with the project environment and `PYTHONPATH=.`. Stage `truth` requires no private data. For real tests use `verify KEY SETTINGS_PATH` with the matching CoronaHDR companion, then `replay KEY` on A and J. Run `radial KEY`, `others KEY` and `proof KEY` on A, J, Sony and EcMov, and `paired KEY` on A and J. Use the retained L7.14–18 archives. Outputs go to the ignored `artifacts/l724` directory. Additional local procedures cover the [combined exposure comparison](../../../artifacts/l724/combination.py), [peak decomposition](../../../artifacts/l724/joint.py), [native proofs](../../../artifacts/l724/mixedfields.py) and [gallery](../../../artifacts/l724/gallery.py).

The next useful evidence is an independently registered emission reference, ideally simultaneous narrowband and continuum observations with measured passbands, blur and timing. Test blind on another eclipse before deciding whether an automatic statistical exclusion is justified.
