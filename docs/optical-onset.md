# L7.15 · Optical footprint, registration and the edges of enhancement

30 December 2026 · [Decision criteria and progress](roadmap/long-term/07-15-optical-onset.md) · [L7.14 controls](hdr-contributions.md) · [Processing guide](processing.md)

**Decision.** Keep CoronaHDR sampling, transforms, weights, masks and handoff intact. Keep EIP numerical modes, the default bypass and the 2.5 px maximum. The most useful reversible intervention on these images used the existing radial opacity curves. No new numerical method, field or dependency passed the evidence threshold. A [follow-up preset](#soft-lunar-limb-preset) now applies the photographic recommendation on demand.

The hard line can sit **12–17 native pixels outside the gap**. Moving just the filter radius moved that line. Changing the lunar contour to cover it would discard real observations. There is also a separate, very visible outer FNRGF cutoff in wide fields.

## Using the evidence

Open the private [interactive comparison](../artifacts/l715/index.html) locally. Its data and the following images live only in the ignored study folder. For an unbiased first look choose **Anonymous pairs**, inspect both limbs at 1:1, hold the position fixed and switch A/B with Space. Reveal afterwards. Zoom labels are CSS scales. The full-field comparisons use the entire master for statistics. Their tone and model fits can differ from Crop first. Never subtract across grids.

| Native witnesses | Unfiltered | Off | 2.5 px | Existing radial opacity | Signed change ×5 |
|---|---|---|---|---|---|
| Nikon | [Base](../artifacts/l715/A/base.png) | [A](../artifacts/l715/A/off.png) | [B](../artifacts/l715/A/soft.png) | [C](../artifacts/l715/A/radial.png) | [B−A](../artifacts/l715/A/softGain.png) |
| Canon | [Base](../artifacts/l715/J/base.png) | [A](../artifacts/l715/J/off.png) | [B](../artifacts/l715/J/soft.png) | [C](../artifacts/l715/J/radial.png) | [B−A](../artifacts/l715/J/softGain.png) |
| Sony | [Base](../artifacts/l715/Sony/base.png) | [A](../artifacts/l715/Sony/off.png) | [B](../artifacts/l715/Sony/soft.png) | [C](../artifacts/l715/Sony/radial.png) | [B−A](../artifacts/l715/Sony/softGain.png) |
| EcMov | [Base](../artifacts/l715/EcMov/base.png) | [A](../artifacts/l715/EcMov/off.png) | [B](../artifacts/l715/EcMov/soft.png) | [C](../artifacts/l715/EcMov/radial.png) | [B−A](../artifacts/l715/EcMov/softGain.png) |

**Scientific use.** Preserve linear RGB, missing pixels, measured motion, calibration, statistical exclusion and reviewed solar reference. Inspect the original and the individual layers. Keep the transition off for measurements. Use the same filter mode and settings for comparisons. The retained jobs were aesthetic HDR jobs. None of their enhanced displays is a calibrated radiance measurement.

**Aesthetic use.** Try Continuous FNRGF and RHEF at 40% each. Compare off, 2 and 2.5 native px. If a collar remains, try 30% radial opacity at 1.0 solar radius rising to 100% at 1.2 and staying there through 3.0 on both layers. These are multipliers on the layer opacity. For the tested outer cutoff of 6 radii, take FNRGF alone down to 0% by 5.9. Adapt this last point to the actual outer radius. Inspect the entire frame as well as a prominence, quiet limb and fine ray at 1:1. Back off the suppression if genuine structures fade. Do not shift the Sun or enlarge the missing region to hide an arc.

## Inputs and safeguards

EIP 399abe8 and CoronaHDR 54b5066 with pre-existing local changes. The [L7.13 evidence](registration-stability.md) and [L7.14 replay](hdr-contributions.md) supplied the retained identity checks, companion digests, calibrated samples, per-frame flags, transforms, weights, split coadds, false-edge controls and independent frequency tests. All 89 sampled frame archives matched across studies. Rechecked four FITS digests against their companions, three planar channels, BITPIX −32, CHDRMETA and BUNIT. EIP loaded the matched settings. The unprotected Nikon and Canon float32 RGB crop composites reproduced the earlier arrays exactly. Calculating display levels with the original circle before switching to the contour shifts the base by up to 0.929 and 0.291 display points. We recomputed levels with the contour and froze them for all crop comparisons.

| Acquisition | Frame evidence | FITS dimensions | Native crop | Calibration context |
|---|---|---|---|---|
| A · Nikon Z50 II | 26 in 84 s | 5810 × 4587 | 1024² | Dark including bias, corrected flat |
| J · Canon EOS 90D | 63 in 81 s | 7293 × 4966 | 1030² | Declared black level only |
| Sony | Master only | 7033 × 4694 | 1216² | Downstream transfer check |
| EcMov | Master only | 8201 × 5470 | 1416² | Downstream transfer check |

Also verified eleven Nikon partial-phase NEFs by digest. No independent star-field calibration or comparable frame series for the additional masters was established. No new RAW reduction or in-place writes. Full provenance, observations and hashes stay private. Neither the two companion-only checks nor fresh noise on a shared scene constitutes a new independently calibrated eclipse.

The AEL calibration/stacking, artefact diagnosis, filter-layer and colour guidance informed the same-shutter tests, exposure handover, support normalization, individual-layer checks, matched display and separate RGB preservation. Existing AEL ports, credit, license and Gate L were left intact. We kept [the predeclared limits](roadmap/long-term/07-14-contributions.md#decision-rules-fixed-before-candidate-runs) for every relevant scenario. Require exact coverage, null, singleton and missing behavior, finite nonnegative normalized mass, constant fields to numerical precision, ≥10% lower exchanged green median without worse p95, ≤0.5% median drift, ≤5% support loss or additional noise/repeat disagreement, ≤1 point loss of emission overlap or polarity, and ≤2% increase in RGB or gradient RMSE. Require independent registration and optical support before changing measurements. For appearance require ≥15% lower onset p99 on both primary crops with ≤5% outer-detail loss. A new control must also beat 2.5 px by ≥10% on both, avoid larger collars or lost emission and transfer. An unresolved gate blocks adoption.

## Optical response

[Edge, sampling and registration code](../scripts/research/study_optics.py) · [Frame bootstrap](../artifacts/l715/intervals.csv) · [Recorded sampling controls](../artifacts/l715/phase/sampling.csv)

The diagnostic fits the edge-spread function to half-pixel medians at signed distance x over ±14 native pixels in eight angular sectors, independently for each registered exposure and channel. The fit is b + (h + mx) E((x−c)/s), allowing background, height, bright-side slope and center displacement. Require ≥200 samples, ≥48 populated bins with ≥3 samples each, both flanks, sufficient contrast, no active fit bound and median absolute normalized residual below .08. Reject saturation footprints. Prepared values inside exclusions are used only to estimate edge profiles, never as master contributions. Partial measurements use the two original green phases at their own detector centers, below 98% of the ceiling, at least 16 px from the other limb.

This borrows subpixel sampling from [Burns' slanted-edge analysis](https://www.imaging.org/common/uploaded%20files/pdfs/Papers/2000/PICS-0-81/1621.pdf) and considers the unknown edge problem in [Joshi et al.](https://www.microsoft.com/en-us/research/wp-content/uploads/2008/06/Joshi-CVPR08.pdf). For Gaussian E the derivative is the line spread, FWHM = √(8 ln 2) s and MTF(f) = exp(−2π²s²f²). The MTF50 below is **model-equivalent**, not an independent chart measurement. Intervals resample usable frames 2,000 times, preserving within-frame sectors and phases. They condition on selection and do not include model error, confounding or temporal correlation.

| Edge | Fits / frames | Apparent Gaussian σ px (95% interval) | FWHM px | MTF50 cycles/px | Sector median range px |
|---|---:|---:|---:|---:|---:|
| A green | 75 / 24 | 1.400 (1.312–1.497) | 3.30 | .134 | 1.18–3.49 |
| J green | 226 / 45 | 2.289 (2.232–2.346) | 5.39 | .082 | 1.89–2.42 |
| Partial solar | 62 / 10 | 3.268 (2.987–3.720) | 7.70 | .057 | 2.51–3.96 |
| Partial lunar | 63 / 11 | 2.871 (2.646–3.395) | 6.76 | .065 | 2.01–3.74 |

Red/green/blue medians were 1.50/1.40/1.60 px and 2.31/2.29/2.45 px. Sector availability is unequal. Green widths at 0.5, 1, 2, 4, 16.7, 33, 67 and 125 ms on A were 1.26, 1.28, 1.33, 1.28, 1.29, 1.65, 1.82 and 3.01 px. At 4, 10, 25, 67 and 167 ms on J they were 2.15, 2.21, 2.40, 2.37 and 2.39. No qualified green profile at 250 ms on A or 400 and 1000 ms on J. Visibility, signal, emission and clipping change with shutter. Do not extrapolate the long tail.

Compared Gaussian, scaled Student-t (5 degrees of freedom, Moffat-like wings), a 90/10 Gaussian mixture at scales s and 4s and a narrow Gaussian with 13 uniformly spaced motion offsets. Median green fit residuals in this order were .0063/.0054/.0062/.0071 and .0064/.0045/.0055/.0087. Different fits survive selection. [Trujillo et al.](https://arxiv.org/abs/astro-ph/0109067) motivate wing sensitivity, without identifying atmospheric seeing here. The directional motion controls simplify the more general spatially varying camera motion discussed by [Whyte et al.](https://www.robots.ox.ac.uk/~vgg/publications/2010/Whyte10/whyte10.pdf). Airy and anisotropic controls were synthetic. Diffraction, defocus, field aberration, chromatic shifts, flare, sky, topography, true emission, solar darkening and shutter motion cannot be separated from these observations. The partial observations have different acquisition conditions.

Outside 2.5 solar radii a high-pass search above six local RMS found 37/22 peaks. Fit 32/22 strongest with an axis-aligned elliptical Gaussian and plane. At the predicted detector locations no candidate exceeded the five-sigma local screen twice in **each** half. A compact peak or a non-detection does not establish a stellar PSF. There is no defensible absolute optical resolution for Sony or EcMov from these masters.

## Sampling, geometry and registration

Detector correction precedes bilinear demosaicing. Valid native samples are copied. At missing sites the normalized 3×3 product of [1,2,1] interpolates same-colour samples. Missing red/blue along one axis adds variance 1 px² on that axis, missing green averages four axial neighbors with variance ½ per axis. These are phase-specific stencil moments. Masks propagate defects, lunar exclusion and saturation across the footprint, with edge coverage removed. Bias, dark, flat and empirical gain/plane corrections change values and noise. They do not constitute another global geometric resampling.

For every verified frame the mapping is inverse(matrix_yx) applied to homogeneous output coordinates plus the retained reference origin. Phase is evaluated **after rounding to the discrete output grid**, at 1,024 positions around the exposure track. Bilinear phase t has variance t(1−t). Project the two variances on the local normal with squared direction cosines. Median of frame medians was 0.429 px A and 0.422 J, range 0–0.500 and 0–0.485. [A mapping statistics](../artifacts/l715/phase/optA/sampling-phase.csv) · [J mapping statistics](../artifacts/l715/phase/optJ/sampling-phase.csv). This is one registered sample per exposure. Integration mixes different kernels and centers with changing shares. Only for a locally stationary normalized mixture does variance equal mean within-kernel variance plus variance of the centers. Subtracting these phase moments from the apparent widths cannot recover seeing or pointing.

On impulses, Gaussian points, Airy and Moffat profiles, thin lines, slanted steps, quarter-cycle sinusoids and synthetic rays/rim we compared phases 0/.25/.5, translation and rotation with scale, one and two passes. At half phase a unit Gaussian variance became 1.25 then 1.50. Bilinear sine RMS ratios were .712 and .506. Cubic retained .979 and .958 but overshot a unit step to −.161 and 1.161 on the first pass. A signed cubic kernel also requires different treatment of invalid footprints. No interpolation replacement. Registered flags and sampled support were reused from the [independent audit](hdr-contributions.md). No hidden-side value entered the HDR estimate.

The registered lunar centers span 17.20 × 5.81 px A and 21.79 × 6.85 J. Median fitted residuals are 1.63 and 2.70 px. The gap ellipses have semiaxes 271.92 × 265.70 and 353.13 × 345.31. We use these only to locate the actual connected gap. Distances are Euclidean center-to-opposite-class distance minus ½ px, negative inside. The gradient of this signed field smoothed at one pixel estimates the local normal. Pixel quantization and individual fit residuals limit interpretation. Individual exclusion distance, solar distance, statistics, emission, filter domain and first nonzero alpha remain separate.

[Drückmüller's eclipse alignment](https://iopscience.iop.org/article/10.1088/0004-637X/706/2/1605) and [Guizar-Sicairos et al.](https://opg.optica.org/ol/abstract.cfm?URI=ol-33-2-156) motivate independent frequency checks. A precise fitted peak need not be the same feature. The [earlier translation, rotation, scale, reverse, split-sector, closure, color and temporal tests](registration-stability.md#registration-evidence) gave broad sector disagreements of 1.76/0.79 px and closure residuals .95/.59 px. These are disagreement proxies. Synthetic 0.125 px shifts were measurable on textured controls. Real absolute errors remain unknown.

Repeated 21/70 same-shutter links on outer log-band patches at +80 and +140 px, eroding valid support seven pixels. No extra blur, one-sided σ1.5 and both-sided σ1.5 yielded 40/43/45 and 48/50/55 accepted local matches respectively. **Zero global links passed**. Neither broadening nor a higher correlation identifies a correct transform. The prior shift stress changed Continuous FNRGF disagreement by −.55 pp on J, with differing interactions on A. Registration can affect texture, but no measured fraction of the outline can be assigned to pointing. No distortion fit, alignment to the Moon or change to the original override.

## Exposure reliability

[Implementation](../scripts/research/study_optical_weights.py) · [Synthetic sequence](../scripts/research/study_hdr_truth.py) · [Nikon](../artifacts/l715/optA/optical-real.csv) · [Canon](../artifacts/l715/optJ/optical-real.csv) · [Nikon split map](../artifacts/l715/optA/deficit0.png) · [Canon split map](../artifacts/l715/optJ/deficit0.png)

For one calibrated channel, Yᵢ ≈ Sᵢ ∫ Kᵢₜ ∗ (Vᵢₜ Lₜ) dt / Tᵢ + Bᵢ + Nᵢ. Visibility V precedes image formation. S includes pixel and CFA sampling and the registered mapping. The detector actually integrates before response, clipping, demosaic and interpolation. Once clipping or blooming occurs this linear approximation fails. We retain the exclusion flags. K ∗ V gives the fraction of a unit constant scene that could contribute under this kernel. Two scenes with identical fractions can have very different hidden emission. **Never divide the samples by this fraction.** Normalized support follows the reasoning of [Knutsson and Westin](https://ieeexplore.ieee.org/abstract/document/341081/). Quality-weighted [exposure fusion](https://documentserver.uhasselt.be//handle/1942/7992) provides an appearance comparison principle, without radiometric guarantees.

Given archived normalized shares p, try q ∝ p R⁴. Known simulations use the projected blurred visibility. Real trials use a local straight-edge approximation R = Φ(dᵢ/σ) based on each registered exclusion. The exponent is experimental. For interval handover, divide successive increments of sorted R⁴ among remaining observations proportional to p. For the limited candidate use p + λ(q−p) and constrain effective count 1/Σp². Writing v = q−p, enforce

    λ² Σv² + 2λ Σpv ≤ (1/.96 − 1) Σp².

Take the nonnegative root clipped to [0,1] and multiply by confidence. Zero confidence returns the archive exactly. Zero candidate mass falls back to p. Missing columns stay missing and a singleton stays exact. The cap bounds concentration, not fidelity, color or noise. There is no spatial blur of the finished master. The two deficit maps per camera visualize 5 Σp(1−R) by half within 32 px. Black elsewhere is outside this diagnostic.

### Known truth

The [main](../artifacts/l715/optical-truth.csv), [extended](../artifacts/l715/wide-truth.csv) and [varying](../artifacts/l715/variable-truth.csv) tables contain 2,700 + 1,080 + 1,800 estimator records on 620 simulated sequences. Seeds 15/16 were for development, 101–103 for held noise. We varied nominal σ from .25 through .5, .85, 1.25, 1.75, 2.5 and 3 pixels. The controls include stationary, moving and corrugated lunar exclusions, offset centers, a loop, fine rays, chromosphere, red prominence and a compact bead surrogate. They include sparse/single support, abrupt shutter changes, saturation spill, shot/read noise, missed samples, matching error, scatter and residual translations. Additional tests doubled one Gaussian axis, integrated five directional motion phases, or added shutter-dependent broadening, a narrow white rim and diffuse veil. The latter uses a fixed nominal unobscured target. Extreme shutter ratios are artificial stress cases. The original clean Gaussian path was checked array for array.

Percent changes below compare mean held RMSE to archived weights within each round, extreme bracket scenario. Negative favors the candidate. The target is the complete blurred sky on the same samples. It does not reward deconvolution.

| σ | 4 px constrained RGB | Optical limited RGB | Optical limited gradient | Optical limited red |
|---:|---:|---:|---:|---:|
| .25 | +10.58 | ≈0 | ≈0 | +.01 |
| .50 | −4.21 | −2.86 | −3.27 | −4.23 |
| .85 | −8.21 | −6.85 | −10.72 | −8.86 |
| 1.25 | −8.14 | −6.76 | −10.72 | −9.16 |
| 1.75 | −7.32 | −5.99 | −8.15 | −8.65 |
| 2.50 | −6.04 | −5.08 | −4.97 | −7.78 |
| 3.00 | −5.23 | −4.54 | −2.97 | −7.30 |

A sharp, accurate sample can be the best observation even next to an exclusion. The geometric taper throws away precision in this case. When the footprint substantially overlaps occulted light the ranking reverses. This independently replicates the sign of the [earlier sharp failure](hdr-contributions.md) with different seeds. Optical support predicts the reversal in controlled data. The confidence fallback with **known** σ below .5 was exact. A fitted shoulder on an actual eclipse cannot supply this oracle.

Across non-null, multi-frame main and extended cases, worst mean held gradient increases were 13.44% and 16.67% for constrained 4/8, 9.80% for interval handover and .45% for limited optical. The latter's worst noise proxy increase was .51%, polarity loss .31 points and red-minus-green RMSE increase 2.41%. The planar proxy reached +.22% RGB and +.63% gradient error. With variable blur and a veil the registration proxy raised RGB error by 3.11% in the combined-error σ.5 case. Singletons, normalized support and nulls passed. A weight cap plus exact optical visibility and a sharp-case bypass is the most defensible experimental direction. It has no validated real-data trigger.

### Real observations

The exchange metric removes the shared mass of adjacent green samples and scales the residual by the pair mean as in the [L7.14 derivation](hdr-contributions.md#why-the-brightness-changes). These are percentages on swept neighbors inside 32 px. The support figure is the median effective count in the swept sample. Values are A / J.

| Rule | Median exchange | p95 exchange | Effective count | Median signed green drift % |
|---|---:|---:|---:|---:|
| Archived | .408 / .642 | 6.20 / 9.57 | 4.39 / 7.22 | 0 / 0 |
| Direct | .357 / .530 | 4.65 / 8.16 | 4.04 / 5.80 | .402 / .850 |
| Interval | .362 / .530 | 4.63 / 7.83 | 3.92 / 5.40 | .425 / .926 |
| Limited optical | .345 / .573 | 5.63 / 9.20 | 4.24 / 6.94 | .243 / .377 |
| Opposite sector | .346 / .575 | 5.71 / 9.22 | 4.30 / 6.94 | .184 / .378 |
| Same shutter, opposite sector | .391 / .575 | 6.13 / 10.10 | 4.36 / 6.95 | 0 / .338 |
| Registration proxy | .366 / .593 | 5.64 / 9.37 | 4.22 / 6.93 | .202 / .305 |

For directional widths use opposite frame parity and sector, requiring two measurements, otherwise neutral visibility. The pooled fit is diagnostic. Limited optical reduced median exchange 15.41% / 10.69% but the actual median absolute green step **rose** from 3.325 to 3.346% and 2.742 to 2.763%. Red relative absolute changes reached 1.78% / 2.28% at p95. Direct and interval alternatives breached support and drift limits. The same-shutter variant increased the Canon tail.

On [A](../artifacts/l715/optA/held.csv) and [J](../artifacts/l715/optJ/held.csv) we estimated σ from the other balanced half, then independently from the opposite shutter group (≤4 ms versus longer). The two balanced median exchange reductions were 7.24% and 14.28% on A, 12.26% and 12.61% on J. Balanced green disagreement increased 2.13% / 1.37%. Emission intersection over union on common seen pixels inside 16 px went from .6318 to .6285 and .8238 to .8278. Short/long overlap went from .5671 to .5722 and .7311 to .7346. These are repeatability estimates with shared calibration, geometry and scene. One split missed the screen. In particular there is no evidence for adopting a handover solely from apparent σ, or for sharing a new confidence field across applications.

## Why the outline forms

[Layer audit, complete-scene controls and transition sweep](../scripts/research/study_onset.py) · [Nikon layer table](../artifacts/l715/A/layers.csv) · [Canon layer table](../artifacts/l715/J/layers.csv)

The display base B includes normalization and tone mapping of the unchanged master. Let R = F(B,L)−B for the encoded, contrast-adjusted layer L. Effective a includes opacity, validity, any emission and lunar protection and the radial mask. C = B + aR gives ∇C = ∇B + a∇R + R∇a on smooth, observed branches. Clipping, binary support and quantization violate differentiability. For two observed pixels the exact finite identity is

    ΔC = ΔB + mean(a) ΔR + mean(R) Δa.

When response is undefined at one inactive endpoint we extend the active response there for the decomposition only. This assigns the full entry step to alpha. Both inactive endpoints contribute zero. This allocation is a convention, not a reconstruction of a missing value. Exclude missing base endpoints entirely. The identity agreed with the actual blends to 2×10⁻¹⁵. In a stack recompute B after each layer. Color restoration and clipping follow the luminance steps.

| Blend | Full response | Practical implication |
|---|---|---|
| Multiply | B(L−1) | White is neutral. Switching on a dark layer draws a dark rim. Reducing contrast around gray does not remove its mean darkening. |
| Overlay | 2 min(B,1−B)(L−½) | Middle gray is neutral. Positive and negative outlines depend on local encoding and base. |
| Linear Light | clip(B+2L−1,0,1)−B | Clipping precedes alpha. Neutral interpolation is equivalent only if the blend stays in the linear branch. |

For Multiply and Overlay, moving L toward its true neutral by t equals scaling alpha by t before rounding. We checked equality in the sweep. No separate neutral control is justified. Quantized alpha, clipped gamut and layer order still matter.

The following p99 values are absolute display percentage points at 40% opacity on valid neighbor pairs within 64 px. Active response measures mean(a) ΔR with both endpoints active. Cutoff columns use one active endpoint. Independent percentiles do not add.

| Layer | Active response A / J | Cutoff base A / J | Cutoff alpha A / J | Combined cutoff A / J |
|---|---:|---:|---:|---:|
| NRGF | 2.03 / 1.46 | 12.03 / 5.55 | 23.45 / 22.28 | 23.77 / 22.55 |
| Reference FNRGF | 4.77 / 6.03 | 12.65 / 8.00 | 21.82 / 13.97 | 16.60 / 14.03 |
| Continuous FNRGF | 1.78 / 1.90 | 12.65 / 8.00 | 26.23 / 23.84 | 26.14 / 23.58 |
| RHEF | 2.85 / 2.65 | 12.03 / 5.55 | 19.36 / 18.87 | 24.68 / 18.89 |

Reference FNRGF encoded active p99 fell from 18.82/24.81 to 6.46/6.04 pp with Continuous. The [bin-grid control](registration-stability.md#identifying-the-concentric-bands) isolated this numerical effect. Continuous can still have **larger** single-cutoff response. The onset term reached 13.00/15.30 for MGN, 12.49/13.24 and 12.09/12.25 for the isotropic ACHF presets, 6.89/9.76 for angular ACHF, below .001 for adaptive ACHF, 6.30/6.60 for AEL WOW, 16.54/17.48 for plain WOW, 15.42/16.77 for bilateral WOW and 12.57/14.53 for tangential. Both NAFE variants and Larson–Sekanina had no observed-to-observed zero-alpha crossing here. Larson–Sekanina active response was .23/.29 pp. Texture, kernel support and wavelet boundaries can still affect active pixels. No common numerical defect was isolated.

**Causal intervention.** On the right in sector 0, Continuous began 12.09/17.39 px from the observed gap at 1.0 solar radius. There the nearest statistical support was a median 4.24/3.16 px away, detected emission 8.06/11.66 px away. On A in sector 4 the gap was only .91 px away. J had no equivalent crossing there. With unchanged masters, moving the cutoff to 1.1 radii moved the right edge to 39.35/52.74 px from the gap. At .9 it remained near 12.84/18.10 because fitting support still limits the model. RHEF also remained at its inner supported edge. This explains the asymmetry. The earlier constrained HDR intervention alone moved the stack onset from 29.41/22.83 to 29.30/22.80. A physical gradient, noisy handover and display onset can coexist. It would be misleading to assign a universal fraction of the outline to either application.

## Which transitions worked?

[Native comparisons and gallery generator](../scripts/research/study_appearance.py) · [Local viewer template](../scripts/research/onset_gallery.html) · [Nikon sweep](../artifacts/l715/A/onset.csv) · [Canon sweep](../artifacts/l715/J/onset.csv) · [Complete-scene controls](../artifacts/l715/references.csv)

For each of four layers and the stack on each master, tested 84 settings. Off and increasing native widths .5, 1, 1.5, 2, 2.5, 3, 4, 6, 8, 12, 16, 24, 32 covered linear, cubic smoothstep, quintic smootherstep, half cosine and rescaled normal CDF. Six other methods at 2.5, 4 and 8 varied width with local 11² statistical coverage, angle, distance from emission, or split low/detail onset, attenuated local mean or neutral interpolation. These are isolated numerical experiments. Production soft alpha itself was used for 2.5 px. The support fade starts at the connected unsupported layer region on observed data. A gap without such a seed cannot be repaired by changing this parameter.

A normalized Gaussian with σ2.5 on active samples estimates coarse layer response, using a longer onset for that term than for detail. This is a two-scale control, distinct from the nonlinear pyramid in [Paris et al.](https://people.csail.mit.edu/hasinoff/pubs/ParisEtAl11-lapfilters-lowres.pdf). Other tests used the actual boundary normal, exposure count, registration proxy, opposite-sector optical width, distance to the gap itself and 25 independent width pairs. Existing [held emission evidence](emission-support.md) was kept separate from the soft distance heuristic. No dilation of the validation mask.

Onset p99 uses the same observed pairs crossing the region affected by the original 2.5 px adjustment for every setting. This metric can miss a newly displaced edge. Check it alongside **all** adjacent steps inside 32 px, angular profiles, emission and the collar. Values are display percentage points.

| 40% Continuous FNRGF and RHEF | Nikon | Canon | Sony | EcMov |
|---|---:|---:|---:|---:|
| Off | 29.41 | 22.83 | 14.80 | 24.74 |
| Existing 2.5 | 20.37 | 7.56 | 14.57 | 7.80 |
| Linear 6 | 11.03 | 6.80 | 12.73 | 6.99 |
| Cubic 8 | 11.60 | 7.59 | 12.12 | 6.82 |
| Detail 8, mean 16 | 11.66 | 7.69 | 11.83 | 5.45 |

- The strongest Canon result in the main sweep, 6.80349, narrowly missed 90% of 7.55746. This tiny difference is not scientifically meaningful. The **independent objections** are the broader collar and detail losses. Maximum absolute inner 16 px radial residual against the linear fit to the 16–40 px change rose from 10.90/6.76 to 11.05/7.39 on linear 6. All 16 bins were above one point on A/J so this width measure saturates. Two-scale easing lowers some mean residuals but displaced the change outward.
- At 2.5 px on Continuous alone the stack score was 26.39/12.64. On RHEF alone it was 26.10/22.80. Independent widths 2.5/6 gave 12.19/6.89 and worsened the Canon collar. A gap-only 4 px ramp gave 23.59/22.20, actual normal 13.61/8.33, count 12.18/8.47, registration 15.00/8.49 and optical 19.82/8.51. No new method cleared both primary gates.
- The [A](../artifacts/l715/A/profiles.csv) and [J](../artifacts/l715/J/profiles.csv) profiles retain input intensity, statistics, emission, display and base by eight clockwise sectors from image right and bands starting at 0, 1, 2, 4, 8, 16, 32, 64 and 128 native px. Sector 2 at 4–8 px showed the largest absolute off-stack mean change inside 16 px on both primaries, 27.96/27.32 points. These are real changes, not necessarily errors.
- On all four masters the original, 2.5 and linear 6 alpha checks each gave **15 Gate L failures and one warning** per 16-layer set. A warning on adaptive ACHF is not a pass. Several median 50% onset errors worsened under the wider fade despite unchanged verdicts. The trials did not cure the inherited failures.

### What gets lost?

The 540 filter comparisons used an unobscured complete sky and an occulted version, identical controls, common noise and the same underlying base. Three exclusions (static, displaced moving envelope and irregular), σ .25/.85/1.75, seeds 15/101/102, four layers and five onsets. Evaluate observed targets inside 16 px. The complete reference includes information unavailable to a real filter. This is an enhancement fidelity test, separate from linear reconstruction.

| Held mean error, pp | Off | 2.5 px | Linear 6 | Smooth 8 |
|---|---:|---:|---:|---:|
| NRGF RMS | .804 | 1.217 | 1.590 | 1.847 |
| Reference FNRGF RMS | 1.132 | 1.415 | 1.631 | 1.880 |
| Continuous RMS | 1.106 | 1.859 | 2.190 | 2.424 |
| Continuous gradient RMS | .556 | 1.311 | 1.264 | 1.322 |
| Continuous emission-region mean absolute error | 1.919 | 2.441 | 3.421 | 3.892 |
| RHEF RMS | 1.497 | 1.680 | 1.869 | 2.009 |

Continuous detail polarity agreement went from 97.83% to 95.43%, 95.88% and 95.54% across these columns. The transition can sacrifice actual crossing rays or loop structure. This rules out calling a softer image a scientific recovery. The compact bead and chromosphere are synthetic targets and the real red mask is a proxy. There is no independent flux truth for individual real prominences, chromosphere, loops or Baily's beads.

## Photographic judgment

The [Nikon](../artifacts/l715/A/blind.png) and [Canon](../artifacts/l715/J/blind.png) randomized strips show the strongest off-stack step, peak red excess, left and right limbs and a quieter lower sector. The first inspection preceded reading the order and amplified differences. Nikon row 3 and Canon row 6 showed the most pronounced thin dark line and sharp lower edge. Both were off. The Nikon row 2 and Canon row 5 appeared flatter and were 20% each. A broader glow was conspicuous in Nikon rows 5–6 and Canon row 3, the wide or two-scale trials. [Sony](../artifacts/l715/Sony/blind.png) showed much less separation and [EcMov](../artifacts/l715/EcMov/blind.png) retained clear holes across the bright feature in every row. The wider methods traded a line for a pale collar. A pink prominence, uneven color and some abrupt texture survived. These are visual observations by the assistant, without a human preference study. The anonymous order changes on regeneration.

All crop comparisons except the separately labeled asinh master use fixed contour-derived display, unchanged source color and the same final SetLum operation. Signed changes around middle gray and ×5, raw alpha, response, normal, local detail and high-frequency maps are under Diagnostics. Grain includes real detail and is not an independent sensor noise estimate. Emission proximity and optical confidence cannot identify a true edge alone.

| Presentation | All inner 32 px step p99 A / J | Outer gradient RMS relative to off A / J |
|---|---:|---:|
| Off | 16.52 / 11.76 | 100 / 100% |
| 2.5 px | 9.93 / 8.88 | 100 / 100% |
| 20% each with 2.5 px | 6.14 / 6.21 | 73.5 / 74.5% |
| 2.5 px and radial opacity | 4.57 / 5.28 | 101.9 / 100.7% |
| 2.5 px and radial contrast on FNRGF | 9.10 / 8.61 | 99.2 / 97.0% |

Use both horizontal and vertical steps 32–128 px for this outer proxy. L7.14 used selected horizontal edges only. The profile reduces inner enhancement by design. Mean absolute change from base over classified red pixels dropped from 4.45/7.89 to 1.18/2.68 points with radial opacity. It can leave nearby genuine detail less enhanced. On Sony and EcMov radial opacity yielded 3.26/3.00 pp all-inner p99, with 104.9/113% outer RMS. It is not a universal contrast match. Continuous and RHEF alone and 14 other layer/variant views are available. At matched outer RMS adding NAFE required about 22/20% per layer, WOW 4/3% and adaptive ACHF 40/40%. The first two mixes change the balance substantially. High-frequency grain can match RMS without matching resolved structure. No preference ranking from this proxy.

**Full-field check.** At the 6-radius outer cutoff, the lunar transition alone left the same 13,134/15,243 valid crossing pairs and p99 steps 10.29/9.00 pp. The recommended PCHIP roll-off reduced these to 5.26/2.58. The sharp outer circle became far less apparent. The real sky gradient, grain, frame edges and vignetting remain. This is an existing editable option. A separate artistic rendition uses luminance to power 1.42 and reduces saturation except at red excess. It changes color and faint contrast and is for visual review only.

| Full frame | Unprotected | Protected | Radial taper | Artistic print |
|---|---|---|---|---|
| Nikon | [Field](../artifacts/l715/A/field.png) | [2.5](../artifacts/l715/A/protected.png) | [Taper](../artifacts/l715/A/taper.png) | [Print](../artifacts/l715/A/print.png) |
| Canon | [Field](../artifacts/l715/J/field.png) | [2.5](../artifacts/l715/J/protected.png) | [Taper](../artifacts/l715/J/taper.png) | [Print](../artifacts/l715/J/print.png) |

## Independent crop finding

The Nikon preview thresholded coverage differed from the reduced full alpha at 0.188% of samples. Native Crop first vs the same bounds after full processing differed at exactly (0,0), alpha 0 versus 65535 before and after protection. The translated solar center was (512.487734, 511.849795). Distance 724.316 px lies in half-open radial bin [724,726), 450.68 px outside the reference. The last five 2 px bins have 120, 72, 54, 19 and **one** geometric samples. With a minimum of 12 the last estimate is undefined even with AEL 1.6.1 partial-annulus handling. The full canvas contributes other angles. Input validity and statistics masks agreed at this point. [The padded regression](../tests/test_optical_onset.py) reproduces the undefined numerical result without encoding, rounding, export or lunar protection. Preserve this distinction between crop modes.

## Integration and limits

- The initial study changed no production estimator, cache identity, scheduling, defaults, project format, export architecture or AEL attribution. Its experiments live under research and tests. The synthetic generator has an optional optical callback. Overlay/Multiply alpha equivalence does not extend to an arbitrary clipped Linear Light response. The existing lunar fade stays in layer transparency, radial opacity in editable masks and radial contrast in pixels re-editable in EIP. Color and emission protection keep their existing ordering. No experimental maps are exported.
- Original linear RGB and validity were compared separately from display. Canon 1030² real export through both layered TIFF and PSB routes yielded identical 16-bit flattened TIFFs, JPEG companions and exact float32 source RGB on all 677,059 valid pixels. Missing pixels were zero with a separate exact validity plane. Photoshop 28.1.0 read the 16-bit PSB with seven layer entries and two editable user masks. Its flattened copy differed by mean .622, p99 3 and maximum 6 levels out of 65,535. This was the NRGF/FNRGF radial mask interoperability recipe. The wider onset trials and artistic proofs are research renderings. No native layered TIFF editor comparison or additional Affinity testing.
- Additional metadata for PSF, direction, registration, effective count, angular uncertainty and emission could support a future confidence inspection. A full float32 map would cost about 102/138 MiB per quantity per master. The existing membership data and local sparse diagnostics suffice. The available estimates cannot justify new exchange semantics.
- Physical 24 GiB Apple Silicon Mac only. The existing 10,242 × 7,169 synthetic master was copied with a byte check, Crop first (3380,1977), 4096 × 3072, graded with radial contrast and 2.5 px protection. Automatic admission passed. Sampled process RSS was 5.46 GiB in the external probe and 5.50 GiB in the internal sampler. Peak reserved 3.39 GiB, tracked plus reserved 4.68 GiB. Sampling can miss transient peaks. Eighteen layers, 945,334,702-byte PSB, matching earlier TIFF pixel digest. No pins or reservations remained. The ignored EIP study used about 3.2 GiB including the master copy, exports and gallery. No new runtime memory cost.
- The diagnostic code streams full-field color in 128-row strips, works on cropped frame stacks and evaluates sparse neighbor arrays near the contour. It retains multiple crop layers offline. It is not designed for application-wide full-frame parallel execution. Numerical layers were reused for full-field opacity changes. Repeated protected/unprotected renders matched byte for byte. EIP tests cover worker parity, cache invalidation, disabled controls, cancellation, failure cleanup, presets, projects and both crop modes. No cancellation latency claim or new interactive research worker.
- **878 EIP tests passed** including [six new cases](../tests/test_optical_onset.py). **674 CoronaHDR tests passed**, with two Windows-specific skips and two aesthetic-only alignment skips in other modes. No eligible failures. Excluded six EIP and two CoronaHDR RAM scenarios as [listed in the prior reproduction instructions](hdr-contributions.md#reproduction). No simulated RAM tiers. Qt WebEngine's offscreen GPU lost its context. With software rendering the gallery passed anonymous reveal, 4× zoom, switching, maps, all four crops and full-field loading. Checked 424 local asset/table references across the four sets. No cross-browser or human-preference claim.

## Reproduction

Use fresh destinations. Keep private assets out of version control. Follow [L7.14 reproduction](hdr-contributions.md#reproduction) to obtain the retained A/J replays and AuditA/AuditJ arrays. Set A_SETTINGS, J_SETTINGS, SONY_SETTINGS, ECMOV_SETTINGS to matched companions, A_JOB and J_JOB to retained result folders. Set PARTIAL_RAW and ARC_RECEIPT to absolute paths for the partial Nikon folder and L7.13 arcs.csv. Run the partial step from CoronaHDR with the external artifacts link mounted and its pinned uv environment. The rest runs from EIP.

```bash
export PYTHONPATH="$PWD" QT_QPA_PLATFORM=offscreen
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
P=.venv/bin/python
U=scripts/research
Z=artifacts/l714
D=artifacts/l715-repeat
mkdir -p "$D/phase/optA" "$D/phase/optJ" "$D/optA" "$D/optJ"
K="$PWD/$U/study_optics.py"
(cd ../CoronaHDR && uv run --offline --frozen python "$K" partial "$PARTIAL_RAW" "$ARC_RECEIPT" artifacts/l715-repeat.csv)
for k in A J; do
    "$P" "$K" total "$Z/$k" "$D/opt$k"
done
"$P" "$K" intervals "$D" ../CoronaHDR/artifacts/l715-repeat.csv
"$P" "$K" sampling "$D/phase" "$A_JOB" "$A_SETTINGS" "$J_JOB" "$J_SETTINGS" "$Z"
"$P" "$U/study_optical_weights.py" "$D" "$Z"
"$P" "$U/study_onset.py" truth "$D"
study_native_onset() {
    k=$1
    settings=$2
    "$P" "$U/study_onset.py" audit "$settings" "$D/$k" "$Z/Audit$k/archive/result.npy"
    "$P" "$U/study_onset.py" sweep "$D/$k"
    "$P" "$U/study_onset.py" adaptive "$D/$k" "$Z/Audit$k"
    "$P" "$U/study_appearance.py" crops "$settings" "$D/$k"
    if [ "$k" = A ] || [ "$k" = J ]; then
        "$P" -c 'from scripts.research.study_optical_weights import held
from pathlib import Path
import sys
held(*map(Path,sys.argv[1:]))' "$Z/Audit$k" "$Z/$k" "$settings" "$D/opt$k"
        "$P" "$U/study_appearance.py" full "$settings" "$D/$k"
    fi
}
study_native_onset A "$A_SETTINGS"
study_native_onset J "$J_SETTINGS"
study_native_onset Sony "$SONY_SETTINGS"
study_native_onset EcMov "$ECMOV_SETTINGS"
"$P" "$U/study_appearance.py" gallery "$D"
"$P" -m unittest discover -s tests -p test_optical_onset.py -v
```

Open the resulting index.html directly. No server, network or observation upload is needed. The earlier real-export and large-job drivers were reused with a fresh destination. The optional gallery links in this report target only the original local run.

## Soft lunar limb preset

Following the study, EIP added [Presets → Soft lunar limb · FNRGF + RHEF](processing.md#lunar-limb-protection). The [implementation](../gui/edit_session.py) uses the existing preset and history paths. Applying it selects only these two layers, switches Basic to Standard if needed and keeps Expert when already selected. Loading a portable preset with RHEF active also selects Standard from Basic. No new project fields. Existing projects retain their saved interface and geometry.

It sets both Continuous modes to 40%, starts them at 1 R, applies 2.5 px protection where available and installs the two editable opacity profiles above. FNRGF uses order 3, 32 sectors, no coefficient removal, standard deviation, linear spacing, a 6 R outer limit and no additional boundary fade. Its integer ring width approximates 100 rings over 5 R, bounded by the existing 1–32 native px range. Here it selected 14 and 18 px. RHEF uses 2 px. The preset bypasses custom FNRGF radial contrast and keeps the points. Shared normalization, other advanced settings, statistics and appearance stay at their current values. This makes the preset a starting point, with different exact pixels from the isolated study.

### Verification on the original companions

Triggered the menu action in the themed offscreen Mac application, checked the fast previews and ran native Crop first compositions. Compared the same two layers with both radial profiles and the 2.5 px transition removed. The metric here is p99 absolute luminance step across **all** valid adjacent pairs inside 32 px, in display percentage points. It differs from the original fixed crossing metric. These are repeat checks of the recipe, with no new independent observations.

| Selected lunar geometry | Nikon before → preset | Canon before → preset |
|---|---:|---:|
| Reference circle | 14.53 → 4.38 | 10.11 → 5.35 |
| Observed contour | [14.61](../artifacts/l715/preset/contourA/off.png) → [4.42](../artifacts/l715/preset/contourA/starter.png) | [10.10](../artifacts/l715/preset/contourJ/off.png) → [5.36](../artifacts/l715/preset/contourJ/starter.png) |
| Fitted ellipse | 14.61 → 4.42 | 10.14 → 5.35 |

On the full fields the outer step at 6 R fell from 10.59 to 5.46 on Nikon and 7.70 to 2.71 on Canon when adding only the final taper point. The tapers are fixed solar curves. Moving the Moon or changing the outer radius does not move their control points. Inspect remaining pale collars, gaps and weaker local texture at 100%.

All six native trials produced matching flattened 16-bit TIFFs through both layered export paths, full-size JPEG previews and separate FNRGF and RHEF 16-bit opacity masks. Original float32 RGB and validity matched all observed pixels. The full-field comparison reused the cached layers with zero remaining reservations or pins. The existing native Photoshop result above covers the prior interoperability recipe. The new preset was checked on disk. [Edit-session tests](../tests/test_edit_session.py) cover history, A/B, manual mode, saved settings, recovery, lifetime of contrast points, radius limits and preservation of Expert emission protection.

## Next priority

Acquire a held sequence with an independent, unsaturated stationary target at the same focus and shutter settings, retained detector phases, verified pointing, and separate short-exposure color references. Measure field and shutter variation before fitting any reliability trigger. Predeclare a sharp-case bypass and test it blind against new cameras. For EIP, compare the existing radial recipe with photographer assessments of labeled emission and quiet sectors before considering another control. The absence of an independent PSF, real detail truth and a human preference study is the main remaining limit.
