# L7.13 · Where lunar limb artifacts enter the image

30 December 2026 · [Implementation log](roadmap/long-term/07-13-registration.md) · [L7.12](emission-support.md) · [Pipeline audit](coronahdr-eip-limb-audit.md) · [Reproduction](#reproduction)

**Decision. Keep the existing registration, exchange format and EIP defaults.** Three measurable effects require different responses.

- **Reference FNRGF creates concentric steps.** The jumps move with the numerical bin edges on four different masters. For this particular artifact, compare the existing Continuous FNRGF at native resolution. It removes the concentration of jumps at the grid edges. It can still enhance noise or change a prominence.
- **The changing mix of exposures affects the master.** Even before filtering, the contribution from changing exposure shares is much larger in the swept region. Physical emission and real coronal gradients also affect that measurement.
- **A sudden change in filter support adds a separate rim.** A fixed emission boundary prevents classification switching but can leave an outline around genuine emission. Broad-scale alignment measurements alone cannot justify shifting the originals.

All changes are offline EIP research tools and documentation. No new runtime dependency, metadata field, project conversion, filter, default, cache policy or export layer. No production image-quality gain is claimed.

## Evidence and provenance

The study used EIP 399abe8 with the existing uncommitted optimizations and controls, and read CoronaHDR 54b5066. The archived jobs have their own producer versions. We verified the 26 Nikon NEFs and 63 Canon CR3s against the retained preparation and job identities, the single response group per job, shutter times, registered lunar track, companion digests, contribution membership, weights and master replay. See [the replay errors and camera details](emission-support.md#two-acquisitions-with-retained-weights). Every observed crop sample again passed the existing tolerance. All four subset arrays, replay receipts, frame tables and support maps matched byte-for-byte.

The current L7.11 Nikon witness, matched-target, location, filter, native and synthetic outputs reproduced. The older repeatability.csv has been superseded by matched.csv. All 11 Nikon crescent measurements and the L7.12 detection, solar, filter, repeatability, native and synthetic outputs reproduced. The Sony and EcMov master digests, geometry and support were checked independently for filter testing. They have no matching retained job among the two available result directories. They contribute no frame alignment estimates.

| Master | Digest prefix | Native crop | Frame-level evidence |
|---|---|---:|---|
| A · Nikon Z50 II | 528857ff7507 | 1024² | 26 over 84 s |
| J · Canon EOS 90D | 5c5e97ebe88c | 1030² | 63 over 81 s |
| Sony | a2327f3584ff | 1216² | Companion only |
| EcMov | 42934b4c5127 | 1416² | Companion only |

The producer path starts with RAW mosaic decoding and detector limits. Nikon used full dark subtraction including bias and a corrected flat. Canon used the declared black level without measured bias, dark or flat. Linear bilinear demosaicing, defect preparation and registration precede the archived matched contribution. The replay starts from retained defect-corrected linear RGB, maps native centers through the inverse registered transform and output origin, interpolates once, divides by shutter time, then applies the saved gain and additive planes. Positive weights include the producer's lunar exclusion, detector footprint and exposure taper. The application preserves the delivered floating-point master and its gaps. EIP distinguishes the observed contour, geometric coverage, swept exclusions, solar model, filter support, encoded image and presentation alpha. The native checks below follow these separately through composition and export.

This is a fixed-preparation replay. We did not refit calibration, classify the RAW mosaics directly, repeat interpolation on an already resampled master to estimate real corrections, or infer absolute radiance. Differences between camera results can reflect the different optics, calibration, demosaicing, exposure ladders and seeing.

## Registration evidence

[Independent diagnostic](../scripts/research/study_registration.py). Starting in registered coordinates, compare same-shutter repeats in triples plus the earlier disjoint pairs. This gives 21 Nikon and 70 Canon links, including all 12 and 28 earlier pairs. Links overlap. They are not independent replicates.

The local search uses 16 azimuths on two staggered rings 78 and 138 native px beyond the reference radius. Each 72² template has a ±12 px search. Require complete, positive 96² footprints, positive weight, unsaturated interpolation and log-band standard deviation over 0.001. This avoids using the Moon as a landmark. An extreme log contrast cap of ±0.06 reduces the influence of bright outliers. The rings and support checks cannot establish the absence of diffuse flare.

Fit subpixel peaks by parabolic interpolation. Reject search-edge maxima. Require two-way normalized correlation at least 0.45, a lead of 0.025 over alternatives outside ±4 px and forward/reverse error at most 0.75 px. Fit a robust translation, rotation and uniform scale to displacements relative to the crop center. Each alternating angular split needs four accepted matches covering three quadrants. Evaluate the other split and require median held error and inter-fit displacement at the typical radius at most 1 px. These are exploratory screens, separate from AEL gates.

**No link qualified for a global similarity fit.** The fine green band at σ1.5–5 px retained 6 local matches on A and 0 on J. Before empirical matching the counts were identical. Red and blue retained zero. The broad green band at σ3–11 px retained 56 and 74, dispersed across pairs. Gradient correlation and windowed Fourier phase agreed with the broad peak within 1 px on only 20/361 and 26/769 interior patch matches. Only ten per camera also passed the local screen. There is insufficient evidence to estimate a channel shift, a lens warp or a reliable replacement transform.

### Why some earlier peaks looked convincing

The original narrow diagnostic smoothed a log image with a dark floor beside missing pixels. The Gaussian reached beyond the six-pixel exclusion. Repeating the same ±3 search and ring with support-normalized log smoothing changed the median best correlation from **0.128 to 0.041** on A and **0.842 to 0.095** on J. Edge peaks fell from 8 to 7 of 12 and 14 to 11 of 28. A substantial part of the score depended on how missing samples entered the convolution. The masked calculation still has ambiguous peaks. A boundary maximum supplies no trustworthy displacement.

A second estimator pooled eight equally weighted sectors from 45–170 px outside the reference, with a 12 px valid margin, every fifth row and column, log-band clipping at ±0.04 and at least six usable sectors. The table gives medians over available interior peaks, **not estimates of registration accuracy**. Split is the separation between peaks on alternating sectors. Reverse is the displacement remaining after reversing the match. Closure is the translation residual around a complete triangle.

| Acquisition / σ pair | Usable links | Peak NCC | Apparent X, Y px | Displacement magnitude px | Split px | Reverse px | Triangle closure px |
|---|---:|---:|---:|---:|---:|---:|---:|
| A 1.2–6 | 20 | .066 | +1.07, −0.05 | 2.86 | 4.34 | 2.88 | 4.02 (4) |
| A 3–12 | 20 | .390 | −0.06, +0.21 | 1.25 | 1.76 | 0.68 | 0.95 (4) |
| J 1.2–6 | 59 | .107 | +0.23, +0.72 | 1.91 | 3.66 | 1.88 | 2.40 (17) |
| J 3–12 | 60 | .539 | +0.10, +0.24 | 0.78 | 0.79 | 0.27 | 0.59 (18) |

The broad unscreened sector fits suggested rotations of +0.094° and −0.012° and scale shifts of −2,487 and −2,155 ppm. Median local residuals were 1.88 and 1.02 px. Strong sensitivity to scale, region and shutter time prevents identifying these as real optical changes. Broad split disagreement at ≤4 ms versus longer exposures was 3.31 versus 0.88 px on A and 3.18 versus 0.70 px on J. At intervals ≤12 s versus longer it was 1.47 versus 2.01 px and 0.66 versus 1.21 px. Exposure, elapsed time and feature visibility are confounded. The data do not distinguish tracking, camera shake, seeing, refraction or a failed alignment. We retained the original matrices, including the reviewed override.

## Solar and lunar coordinates

The partial-phase diagnostic carried the independently measured Sun-minus-Moon vectors through the archived 2×2 linear transforms before adding the registered lunar centers. It used the [same two fitted arcs](emission-support.md#independent-partial-phase-evidence-on-a) and sampled levels 30%, 50%, 70%, linear and quadratic time fits, seven near-totality images with each left out in turn, and ±1 s timing perturbations. The 144 combinations give a sensitivity envelope, not confidence limits.

| A crop | X | Y | Radius or semiaxes, px |
|---|---:|---:|---:|
| Shared reference | 512.49 | 511.85 | 273.64 |
| Half-peak, linear, all seven | 507.30 | 504.70 | 258.67 |
| Sensitivity range | 502.67–508.57 | 502.88–506.33 | 254.56–259.99 |
| Measured gap ellipse | 506.38 | 510.22 | 271.92 × 265.70 |

The primary transferred center has 0.69 px median radial scatter about its median. Its dependence on the lunar track, limb darkening, near-horizon refraction and unknown lens distortion remains. No verified observation site and optical calibration were available for an absolute ephemeris comparison. Canon retains its own shared reference. The registered lunar center spans 17.20 × 5.81 px on A and 21.79 × 6.85 px on J. This includes motion and fit error. The analysis uses the actual missing component for the stack. Its fitted ellipse only locates the region. Per-frame disk measurements apply only to their own exposure.

## What changes in the master

For adjacent observed samples x and y, let p and q be normalized contribution weights, I the registered matched green intensity, and mᵢ = min(pᵢ, qᵢ). Split the measured difference into Σ mᵢ (Iᵢ(y) − Iᵢ(x)) and the residual due to the exchanged shares. This is an accounting identity up to replay precision. It makes no prediction about a hidden sample. Values are median absolute magnitudes normalized by the pair mean. Medians do not add.

| Acquisition | Swept pairs | Total change | Common-share term | Exchanged term | Exchanged p95 | Exchanged median at 32–64 px outside sweep |
|---|---:|---:|---:|---:|---:|---:|
| A | 38,044 | 3.33% | 2.85% | 0.41% | 6.20% | 0.0088% |
| J | 61,110 | 2.74% | 2.36% | 0.64% | 9.57% | 0.0082% |

The median change of contributor share was 3.81% and 4.17% respectively. The master has a real sensitivity to which exposures see the limb. A physical gradient, clipped exposure, residual matching error or moving occultation can contribute to the exchanged term. It would be incorrect to subtract this entire signal as an artifact.

## Held-out emission stability

The [classification study](../scripts/research/study_limb_causality.py) used the unchanged AEL 1.6.1 classifier. It compared classes over the first 32 px on common classified samples. Individual registered frames exclude missing, saturated and nonpositive RGB samples. The per-frame disk locates the occultation. A class with empty union receives no score. The table shows median intersection over union on same-shutter links. Positive detections varied with available color and brightness support. Nine Canon frames warned about insufficient sector evidence.

| Class | A | J |
|---|---:|---:|
| Ordinary corona | .944 | .944 |
| Limb and white rim | .124 | .223 |
| Chromosphere | .120 | .221 |
| Prominence | .099 | .217 |
| Bead | .000 | .000 |
| Clipped haze | .048 | .083 |
| Chromosphere or prominence | .284 | .379 |

The combined emission label reached .663 and .840 between the L7.11 halves and .584 and .734 between short and long. Only 18/21 and 51/70 individual repeat links had a nonempty union for that label. Low bead overlap cannot distinguish a transient event, noise and blooming. Saturation footprints were measured separately. No independent spectral or temporal truth is available.

Sort by shutter then frame index and allocate every third frame to the same fold. The training fold contains 9 frames on A and 21 on J. The two held groups contain 9 and 8, or 21 and 21. Fixed labels come from one independent training coadd. Equal votes and archived-weight votes use only observed training classifications. Missing samples abstain. A vote requires at least half the available mass. With no evidence the target remains eligible. The frame identifiers of the training fold are saved. Coordinates, empirical matching, full-stack support maps and display base remain shared, so these are conditional repeatability tests.

| Acquisition | Fixed coadd IoU, two held groups | Equal votes | Weight votes | Fixed boundary p90 distance, px |
|---|---:|---:|---:|---:|
| A | .719 / .794 | .341 / .406 | .111 / .225 | 5.0 / 2.0 |
| J | .786 / .589 | .355 / .261 | .319 / .242 | 2.4 / 35.2 |

Boundary distance pools both directed nearest-edge distances inside common support. A missing component can yield a large distance to an unrelated feature. Independent positive labels serve as witnesses, never absolute truth. Scaling red by 1.2 and blue by 0.8 gave IoUs of .964–.973 against the original held classification. Replacing weights with equal positive membership gave .824–.941. Alternating ±0.75 px horizontal perturbations gave .862–.936. Classification is sensitive to spatial support and intensity formation even when geometry is frozen.

## Controlled filter comparisons

With the L7.11 inward-extended grid, cross four layers, the original and stressed registrations, archived or equal positive weights, strict or all-covered statistics, and five target choices. A uses its shared reference, propagated partial estimate and the lowest-X fit in the sensitivity envelope (502.67, 504.37, 259.99). J uses only its shared reference. Additional native runs test eight nested confidence fits with or without statistical emission exclusion, except at the stress geometry. This yields 560 A and 200 J rows. No realignment was independently qualified.

Targets use unchanged alpha, separate held detections, fixed training classification, training majority or alpha multiplied by one minus the weighted training probability. These act on classes 3 and 4 alone after the fit. Existing Protect emission also removes the larger core from fitting and cleans haze. Its separate [L7.12 comparison](emission-support.md#native-results) remains the production reference.

The ±0.75 px stress translates weighted signal and weight together on alternating exposures. The original gap stays missing. The common band intersects both held groups and all four source variants, leaving 25,936 A pixels and 29,831 J pixels in the first 16 px. This excludes 2,565 and 7,297 positions respectively. The two held outputs use a fixed full-stack grayscale base. The following entries are medians over four layers in percentage points of display range. RMS includes asymmetric dropout. The p99 jump is computed on neighboring common samples of the first group's enhancement alone.

| Shared reference, archived weights | A RMS | A jump | J RMS | J jump |
|---|---:|---:|---:|---:|
| Strict, unchanged alpha | 2.20 | 17.11 | 2.43 | 13.97 |
| All covered, unchanged alpha | 2.99 | 5.70 | 3.18 | 4.12 |
| Confidence, unchanged alpha | 2.69 | 5.58 | 3.09 | 4.19 |
| Confidence excluding emission from statistics | 3.18 | 5.77 | 3.96 | 4.43 |
| All covered, independent targets | 4.00 | 9.86 | 4.38 | 5.94 |
| All covered, fixed targets | 2.74 | 13.65 | 2.65 | 6.71 |
| All covered, majority targets | 2.92 | 9.18 | 3.03 | 4.94 |
| All covered, probability attenuation | 2.93 | 8.01 | 3.00 | 4.72 |

For Continuous FNRGF on A, all-covered support restored 5,879 targets absent from at least one strict fit. Independent protection kept 4,204 of those active in both halves. Fixed protection kept 4,905. Switching to fixed eliminated 1,161 asymmetric targets overall, yet raised the jump from 9.50 to 14.92 pp. On J fixed protection kept 9,021 of 10,280 added targets. Their RMS rose from 14.51 pp unprotected to 15.13 pp. This is a selection effect as well as a change of appearance. The displayed bright outline in the held crops follows the mask.

All-covered Continuous FNRGF RMS on J was 15.46 pp with archived weights, 14.91 with the stress shift, 15.13 with equal weights and 14.42 with both. The interaction (both − shifted − equal + original) was −0.16 pp, versus +0.23 pp on A. Artificial misalignment can reduce disagreement through interpolation blur. With A's partial geometry the strict median jump fell from 17.11 to 16.65 pp and mean enhancement shifted from −8.88 to −10.91 pp. A smaller edge score alone does not establish a better image.

## Identifying the concentric bands

The [native witnesses](../scripts/research/study_limb_witnesses.py) collect the numerical operator output directly at return, the 16-bit layer, alpha and isolated 40% blend. For each of 16 configurations per master, eight angular sectors and eight distance bands cover 0–1, 1–2, 2–4, 4–8, 8–16, 16–32, 32–64 and 64–96 native px. The last interval samples the 64+ region. The set includes all four ACHF variants, MGN, NAFE variants, WOW variants, Tangential and Larson–Sekanina, with their actual Multiply, Overlay or Linear Light blend. No inner-band final values clipped. With protection off the full-core AEL check failed for 15 layers and warned on one per master. No gate was relaxed.

On A, Continuous FNRGF's p99 adjacent effect jump was 21.43 pp across all observed neighbors but 4.93 pp with both active. The corresponding J values were 16.65 and 6.20 pp. The measured alpha changes by its full range there. NRGF on A likewise went from 20.32 to 4.27 pp. This localizes an important discontinuity to support. Reference FNRGF also shows steps **within** active support.

To separate an optical ring from filter binning, vary the bin count from 80 to 100 to 125 while holding the image and 1–6 solar radius interval fixed. In the 32–128 px band, measure median absolute adjacent changes crossing actual model boundaries, divided by the same statistic at half-bin offset boundaries. Both endpoints must be active. A ratio near one means the jumps do not preferentially occur at the boundaries.

| Master | Source, 100 | Raw reference, 80 / 100 / 125 | Raw continuous, 100 | Blended effect, reference → continuous, 100 |
|---|---:|---:|---:|---:|
| Nikon | 0.94 | 21.55 / 17.07 / 13.92 | 1.00 | 30.97 → 0.97 |
| Canon | 0.98 | 30.35 / 22.38 / 18.12 | 0.99 | 37.56 → 0.99 |
| Sony | 1.20 | 36.98 / 29.56 / 23.15 | 0.99 | 44.45 → 1.01 |
| EcMov | 1.01 | 44.19 / 35.67 / 28.19 | 1.00 | 42.10 → 0.95 |

The reference steps are already present before layer encoding and move with the trial grid. Continuous FNRGF is an existing EIP alternative for this specific failure. A separate halo indicator measures peak absolute departure from a line fitted to the mean effect at 16–40 px and counts first-16 radial bins above half that peak. At 100 bins A went from 13.41 pp / 11 bins to 10.82 / 8, J from 11.49 / 15 to 7.56 / 11. Sony went from 1.56 / 7 to 5.67 / 2. The count need not be contiguous. Genuine coronal gradients can also produce this profile.

## Synthetic checks

[Known-truth sequence](../scripts/research/study_limb_truth.py). These are separate controlled simulations. A textured 640² field tests translations, rotation, scale and local warp. A nine-frame RGB sequence tests a moving irregular Moon, rays, loop, red emission, 1:4:16 exposures, Gaussian blur, shot and read noise, clipping, gaps, taper weights and an exposure-dependent scattering perturbation. The sensor model is illustrative.

- For ten noise seeds, the worst absolute X error at the smallest tested nonzero translation of 0.125 px was 0.039 px locally, 0.055 px for fine pooling and 0.047 px for broad pooling. Noisy zero-shift maxima were 0.007, 0.026 and 0.013 px. Smaller displacements were not resolved experimentally. All ten 13 px out-of-range and ten 2 px sinusoidal warp cases failed the local consistency screen.
- The combined +0.50 px, +0.25° and +2,000 ppm injection returned median +0.499 px, +0.249° and +2,007 ppm. These measurements do not transfer to weakly resolved real features.
- Motion from −9 to +9 px in X and −3 to +3 in Y changed the measured gap semiaxes from 112.55 × 112.53 to 110.43 × 103.80. Green RMS error against unobscured truth in each scene's own first 16 px rose from 2.25 to 3.52 pp. The observed sets differ. This is a sensitivity test, not a pure motion-only estimate on identical samples.
- Of 1,809 moving-scene red truth samples above 0.03, the classifier missed 770 with zero false positives in the band. Expanding the statistics exclusion by four pixels lowered correct Continuous FNRGF ray/loop polarity from 97.4% to 85.3%. A shifted emission exclusion produced 2.02 pp RMS drift. See [L7.12 noise gains](emission-support.md#controlled-injection) for the paired noise control.

## Reliability and interoperability

Physical measurements on the 24 GiB Apple Silicon Mac with Python 3.14.11. No other hardware scenarios were run.

- The existing 10,242 × 7,169 synthetic recipe loaded the full source and processed (3380, 1977, 4096, 3072) with automatic admission, compatible normalization, grading, contrast and 2.5 px transition. It verified 18 PSB layers and the TIFF. Export RSS started at 3.28 GiB and peaked at 5.39 GiB. Maximum reservation was 3.39 GiB. Pins and reservations returned to zero.
- Isolated A research probes traced a 121.2 MiB peak for a nine-frame training coadd and 200.5 MiB for eight confidence fits of Continuous FNRGF. The stack accumulates one exposure at a time. Fits reuse one numerical engine within a prediction and retain accumulated premultiplied intensity and mass. After result release and collection, traced allocations were below 0.12 MiB each. Process high water including source decode was 1.60 GiB. These developer scripts add no production buffers.
- Three in-flight A NRGF cancellations returned in 0.90–3.70 ms after signalling and published no cached layer. Empty statistical support raised the intended error. Neither path leaked pins or reservations. An opacity edit reused the numerical layer, a solar-center edit missed it and clearing released the plane.
- On the 1030² Canon crop, NRGF and continuous FNRGF at 40% with radial masks produced equal RGB16 display TIFFs and byte-identical preview JPEGs through PSB and layered TIFF export paths. Source RGB and luminance hashes stayed fixed. Photoshop 28.1.0 reopened seven 16-bit layers. Its separate flattened TIFF differed from EIP by mean 0.622, p99 3 and maximum 6 codes out of 65,535. The native comparison tests the existing renderer only. No experimental masks were exported. No Affinity testing.

## Reproduction

Use a fresh private directory inside the ignored EIP artifacts folder. Use the original companion, retained result and original light folder for each camera. The arguments below are local path variables. Recreate arcs.csv as described in [L7.12](emission-support.md#reproduction) in the acquisition environment. No AEL stack command or new production job is needed.

```sh
export PYTHONPATH="$PWD" QT_QPA_PLATFORM=offscreen
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
p=.venv/bin/python
s=scripts/research
out=artifacts/l713-new
mkdir "$out"
"$p" "$s/study_registration.py" "$out/A" --acquire "$NIKON" "$NIKON_JOB" "$NEFS" --partial arcs.csv --origin 73786
"$p" "$s/study_registration.py" "$out/J" --acquire "$CANON" "$CANON_JOB" "$CR3S"
for id in A J Sony EcMov; do
    case "$id" in
        A) file="$NIKON" ;;
        J) file="$CANON" ;;
        Sony) file="$SONY" ;;
        EcMov) file="$ECMOV" ;;
    esac
    if [ "$id" = A ] || [ "$id" = J ]; then
        "$p" "$s/study_limb_causality.py" "$out/$id" "$file" "$out/held$id"
        "$p" "$s/study_limb_causality.py" "$out/$id" "$file" "$out/held$id" --factorial
    fi
    "$p" "$s/study_limb_witnesses.py" "$out/native$id" "$file"
done
"$p" "$s/study_limb_truth.py" "$out/truth"
"$p" scripts/validate_large_export.py "$out/large" --crop-first 3380 1977 4096 3072 --graded --contrast --normalization compatible --limb-width 2.5
"$p" -m unittest discover -s tests -p test_limb_causality.py -v
```

Local evidence is under `artifacts/l713-20261230/`. Each native directory contains index.html, native and magnified views, profiles, sector plots, measure.csv, stages.csv and rings.csv. The held directories contain the fold assignments, overlap, missing-data control, transfer measurements, factorial table and held.png. Read the latter left to right as unchanged, independent, fixed, majority, probability and fixed minus independent ×2 about mid-gray. Rows are NRGF, reference FNRGF, continuous FNRGF and RHEF. Local cross/patches.csv adds gradient and phase comparisons. Fresh runs include those columns directly in patches.csv. No private images or acquisition records belong in version control.

## Recommended next work

Keep the measured contour independent of the solar reference. Start with the existing swept exclusion and transition off. Check the original base and isolated layers at 100%. For repetitive Fourier bands compare Continuous at matched opacity. For a single step on the gap inspect the contribution history and alpha before trying the existing narrow transition. Do not copy the Nikon solar estimate to other projects. Review the original RGB prominence layer wherever detection is uncertain.

**Next priority** is an independent reference for the inner corona. Obtain short, high-signal, unsaturated repetitions with externally verified pointing and an observation log. Compare a static optical target for distortion and a separately registered red-emission witness for boundary accuracy. Then test a support estimator with matched targets and an explicit refusal when correspondence is weak. This would separate optical motion, exposure-dependent light spread and classifier errors before any change to the exchange format.

## Regression scope

EIP discovery passed **867 tests** including [nine new controls](../tests/test_limb_causality.py). The local regression.py runner omitted six whole methods containing the excluded RAM sizes. These cover adaptive ceilings, reported six-layer capacity, cache staging, the ten-filter pressure matrix, installed-memory limits and memory-bounded threading. Some methods also contain unrelated assertions. The other tests ran unchanged. The local probe.py records the live cancellation and allocation measurements. CoronaHDR was read-only and its own test suite was not run. No commit, release or workflow was created.

## Follow-up on exposure weights

[L7.14](hdr-contributions.md) reproduced the registered samples and the adjacent-pixel decomposition. A confidence proxy from outer broad-band links gave little change by itself. A geometry taper constrained by effective exposure count reduced exchanged brightness but failed on sharp synthetic observations. Keep the original transforms. The next reference should include measured optical blur and independently verified pointing for unsaturated repeats at each shutter time.

## Optical follow-up

[L7.15](optical-onset.md#sampling-geometry-and-registration) found no qualifying global link in 21 Nikon and 70 Canon same-shutter comparisons even after varying the two sampling footprints. Apparent green edge FWHM of 3.30 and 5.39 native pixels includes the scene and sampling. Keep the original transforms pending independent pointing and optical references.
