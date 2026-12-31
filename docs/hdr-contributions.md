# L7.14 · HDR contributions, emission and appearance

30 December 2026 · [Decision rules and stage log](roadmap/long-term/07-14-contributions.md) · [L7.13](registration-stability.md)

**Keep the archived weighting, registration, coverage and default processing.** The most promising experiment limited the loss of effective support while tapering individual exposures near their own lunar masks. It reduced one component of the brightness gradient. It also worsened sharp-image reconstruction and left the conspicuous enhanced arc visible. The best visual adjustment in these examples was an existing EIP layer transition.

The private native comparison is in `artifacts/l714/index.html`. Open it locally alongside the two Audit directories. No photographs, complete hashes or acquisition records belong in Git. The gallery allows independent layer selection, an adjustable split, 1×/2×/4× views, signed differences, registration and contribution maps, per-frame shares, radial and sector tables. The CSVs carry the unrounded measurements.

## What was replayed

EIP 399abe8 with the existing working changes and CoronaHDR 54b5066. See [retained inputs](emission-support.md#two-acquisitions-with-retained-weights) and [the registration audit](registration-stability.md). The two cameras observed the same eclipse at 250 mm, f/8, ISO 800. The Nikon Z50 II had dark subtraction including bias and a corrected flat. The Canon EOS 90D used the recorded black level without measured bias, dark or flat. Both retained jobs used the aesthetic empirical method. The results are linear camera response per second. They cannot establish absolute radiance or validate the separate strict scientific mode.

| Native measurement | Nikon A | Canon J |
|---|---:|---:|
| Frames, distinct shutter times | 26, 9 | 63, 7 |
| Shutter range | 0.5–250 ms | 4–1,000 ms |
| Disjoint repeat halves | 13 + 13 | 32 + 31 |
| Crop, observed pixels | 1024², 820,807 | 1030², 677,059 |
| Swept pixels, single contributors | 19,004, 1,298 | 30,675, 1,584 |
| Measured gap semiaxes in px | 271.92, 265.70 | 353.13, 345.31 |
| Absolute RGB replay p99, max | .00517, .24705 | .00664, .12433 |

The [replay](../scripts/research/study_limb_reliability.py) verified RAW and preparation identities, shutter metadata, output origin, matrices, projected lunar track, companion digests, membership and weights. It sampled calibrated RGB once by inverse bilinear mapping. Every channel met the existing tolerance of .005 + 2×10⁻⁶ |master|. The 89 sampled frame archives, split arrays, tables, receipts, maps and transfer CSVs matched L7.13 byte for byte. This verifies the actual native study crops. No new full-sensor RAW reduction was needed. Sony and EcMov lack equivalent retained contributions and supply only the earlier independent filter evidence.

All interpolation coordinates lay inside the detector. We checked each positive mass against registered lunar, saturation, low-signal and defect flags and against the independently resampled saturation footprint. The latter coincided with saturation for the audited entry events. Distances use the exact Euclidean distance to the opposite class of each registered binary mask, minus half a pixel, signed negative inside. The output distance uses the central connected gap. Solar coordinates, the trajectory, that irregular gap, support for fitting and detected emission stay separate. A fitted ellipse locates the gap. It never sets an individual exposure's taper.

## Why the brightness changes

Write H = Σ pᵢ Iᵢ, where pᵢ = wᵢ / Σ wⱼ. For finite differentiable samples and weights with positive total and locally fixed support, the product rule and Σ ∇pᵢ = 0 give

    ∇H = Σ pᵢ ∇Iᵢ + Σ (Iᵢ − H) ∇pᵢ.

This is unsafe across missing data. At adjacent observed centers a and b let cᵢ = min(pᵢa, pᵢb). Then

    C = Σ cᵢ (Iᵢb − Iᵢa)             over common observations only
    E = Σ (pᵢb − cᵢ) Iᵢb − Σ (pᵢa − cᵢ) Iᵢa
    Hᵦ − Hₐ = C + E
    exchanged mass = 1 − Σ cᵢ = ½ Σ |pᵢb − pᵢa|.

No observation is evaluated on its hidden side. E is the difference of two equal-mass mixtures. It vanishes for equal constant signals even at a hard switch. If only one exposure remains, its normalized share must be one. No smooth taper can keep that endpoint, require a different sole contributor next door and guarantee continuity for arbitrary data.

For each right/down pair with either endpoint swept we scaled signed differences by 200/(Hₐ + Hᵦ) and summarized absolute values. All sampled reference green values were positive. These are descriptive statistics. Medians do not add, C includes noise, and E can contain real gradients, emission and temporal differences. The following event classes overlap.

| Median absolute green change, % | A | J |
|---|---:|---:|
| Total, 38,044 / 61,110 pairs | 3.325 | 2.742 |
| Common part | 2.849 | 2.357 |
| Exchanged part | .408 | .642 |
| Exchanged, outer control 32–64 px | .00878 | .00818 |
| Entry / exit | .576 / .676 | .796 / 1.123 |
| No change of membership | .180 | .242 |
| Lunar exclusion change | .609 | .825 |
| Saturation / moving exclusion together | 1.348 | 1.420 |
| Saturation footprint change | 1.102 | 1.283 |
| Low signal change | .862 | 1.366 |
| Shutter range change | 1.292 | 1.666 |
| Effective count changes by ≥1 | .820 | .768 |
| Largest share above 80% | 2.044 | 1.392 |

A dominant-frame switch raised the exchanged p95 to 22.20% / 31.73% against 6.20% / 9.57% overall. The shutter range changed in 242/381 and 470/612 of the largest 1% of exchanges. Low signal events were sparse (208 / 7), with no separate defect events. Lunar motion changes which shutter times can see a location. Saturation and imbalance between the remaining exposures magnify the change. It is impossible to assign a defensible percentage of the visible artifact to each program from these images. The upstream mixture is measurable before enhancement. The filter grid and the onset of nonzero layer alpha introduce separate, measurable effects downstream.

## Matching and registration

The jobs used a shared green-derived gain and per-channel additive planes at binning 32. The source reliability was already smoothed at σ8 on eligible support and feathered over 192 native pixels before registration. Smoothing weights does not smooth the samples. Empirical gains ranged from .753 to 1.119 and .933 to 1.113. The [audit](../scripts/research/study_hdr_audit.py) inverted the saved planes at the archived coordinates and checked the result against the retained pre-match green. Exchanged RGB medians decreased from .475/.475/.549 to .417/.408/.486 on A and .699/.681/.769 to .670/.642/.709 on J.

We also estimated a robust green ratio using ≥100 common pixels at 32–66 px on alternating sectors and evaluated only the opposite sectors inside 16 px. The two sides of each comparison use disjoint exposures. Entries are medians of available group and fold medians, in symmetric percent. The extra gain is a diagnostic on the second coadd. It never changes the original samples or a singleton.

| Comparison | A before / matched / extra gain | J before / matched / extra gain |
|---|---:|---:|
| Same shutter | 6.268 / 6.231 / 6.228 | 4.157 / 3.987 / 3.967 |
| Adjacent shutter | 6.156 / 5.868 / 5.806 | 5.521 / 3.919 / 3.818 |
| Balanced halves | 3.949 / 3.241 / 3.261 | 2.134 / 2.048 / 2.047 |
| ≤4 ms versus longer | 4.104 / 3.224 / 2.982 | 3.869 / 4.019 / 3.685 |

One extra gain helped short/long agreement but failed to transfer consistently. The spatial holdout shares the original matching reference and calibration. No independent absolute response, measured flare kernel, transparency record or channel-specific PSF is available here. Black level, flat uncertainty, scattering, saturation spill, changing visibility and subpixel interpolation remain confounded. Fitting a flexible local plane to bright structures could remove genuine emission.

The [independent registration work](registration-stability.md) found zero globally qualified similarity links. Median broad forward/reverse residuals were .68/.27 px and triangle closure .95/.59 px. Fine-scale closure was 4.02/2.40 px. The independent sector, channel, frequency and temporal checks disagree. For a sensitivity test only, retain broad outer links with NCC ≥.45, alternative margin ≥.025 and reverse residual ≤.75 px. Multiply by 1/(1+s²) using median split discrepancy s in pixels for each linked frame (10 / 33 frames). Unlinked frames retain unit confidence. This cannot identify which member of a pair caused the discrepancy. No shift, local warp, shutter penalty or automatic rejection is justified.

## Candidate screen

[Weight implementation](../scripts/research/study_hdr_weights.py) · [Support constraint](../scripts/research/study_hdr_bound.py). Each camera had 125 settings including the archived zero-width reference. The grid was specified before choosing a preferred setting. The constraint was added after the initial support losses and is exploratory.

- For distance d and width L set u = clip(d/L,0,1). Compare u²(3−2u), u³(10−15u+6u²), a half cosine, and a normal CDF mapped from [−3,3] to [0,1]. Test .5, 1, 2, 3, 4, 6, 8, 12, 16, 24 and 32 px, and each multiplied by the companion radius / 355. This tests relative image scale. Absolute angular resolution is uncertain.
- Normalizing wᵢ fᵢ or pᵢ fᵢ gives the same answer. The AEL gradual handover principle instead divides each interval between successive entry levels among frames reaching that level, in proportion to prior mass. We used the archived weights as priors. This adds an entry test to an already feathered result. The inverse-feather approximation cannot recover the original pre-registration reliability exactly.
- The other 4, 12 and 24 px trials blend toward alternative shares with a smooth fade from the combined gap. Compare a .6 power, shutter and saturation proximity, a 5% relative Huber reweighting, weighted median by green with linked RGB, quality plus geometry, registration alone or combined, and a width depending on alternatives, shutter and disagreement. These are heuristic sensitivities. No physical photon gain or read noise was assigned to the cameras.
- The constrained trial takes q from the direct smoothstep. Choose the largest t in [0,1] with Σ(pᵢ+t(qᵢ−pᵢ))² ≤ Σpᵢ²/.96. Solve the scalar quadratic per pixel. This guarantees at least 96% of the original effective count, 1/Σpᵢ². Test 2, 4, 8, 12, 16 and 24 px.
- Every rule starts on positive support. A zero proposed total restores the original shares. Zero original mass stays missing. Normalization, singleton, constant, empty and saturated cases are tested. The first weighted-median implementation selected a row on an empty subset. The regression test caught it. The corrected split results replace those rows. No filtered master was spatially smoothed.

| Setting | Exchanged median A / J % | p95 A / J % | Median effective count A / J | Half disagreement A / J % |
|---|---:|---:|---:|---:|
| Archived | .408 / .642 | 6.20 / 9.57 | 4.39 / 7.22 | 3.24 / 1.97 |
| Smooth 4 | .322 / .559 | 4.20 / 8.69 | 3.80 / 5.88 | 3.27 / 2.03 |
| Smooth 12 | .233 / .376 | 2.85 / 6.65 | 2.99 / 4.37 | 3.50 / 2.24 |
| Interval shares 12 | .234 / .354 | 2.67 / 5.54 | 2.73 / 3.85 | 3.65 / 2.35 |
| Temper 12 | .390 / .624 | 8.26 / 10.75 | 4.87 / 7.86 | 3.23 / 1.97 |
| Huber 12 | .436 / .637 | 5.70 / 10.08 | 4.13 / 6.99 | 3.19 / 1.97 |
| Weighted median 12 | .481 / .738 | 5.44 / 12.39 | 1.94 / 3.33 | 3.28 / 2.05 |
| Registration 12 | .404 / .643 | 5.68 / 9.36 | 4.31 / 7.19 | 3.23 / 2.00 |
| Quality 12 | .429 / .633 | 4.61 / 9.03 | 3.80 / 6.40 | 3.22 / 2.00 |
| Quality + registration 12 | .423 / .637 | 4.35 / 8.98 | 3.71 / 6.41 | 3.23 / 2.02 |
| Constrained 4 | .329 / .575 | 5.69 / 9.26 | 4.23 / 6.94 | 3.29 / 1.99 |
| Constrained 8 | .355 / .572 | 5.71 / 9.16 | 4.22 / 6.94 | 3.31 / 2.00 |

The real split screen uses observed overlap within the union of the sweep and inner 16 px. Each rule is evaluated afresh per subset. Full-crop classification also uses that localized intervention in each half. The finalist replay updates the complete affected area before evaluating emission on common seen pixels. Short/long and alternating shutter groups are separate from repeat halves. The masks, geometry, empirical fits and scene are shared across splits.

At band starts 0, 1, 2, 4, 8, 16, 32, 64 and 128 px, median archived effective counts were 1.9, 2.1, 3.0, 5.0, 9.0, 12.6, 12.4, 11.5, 4.6 on A and 2.0, 3.0, 3.8, 7.0, 14.6, 27.5, 31.2, 31.1, 31.3 on J. The last band extends to the crop edge. All candidates retained every observed pixel. The number of positive contributors and the effective count are different. See the candidate tables for entropy, dominance, signed channel drift, disagreement, changed pixels, sectors and shutter diversity.

73 settings on A and 63 on J met the 10% median reduction and p95 screen. Only constrained 4 and 8 also retained the required median support on each. The 4 px median improvements were 19.22% and 10.47%. Resampling eight clockwise sectors with replacement 500 times yielded descriptive 2.5–97.5 percentiles of 9.48–26.08% and 8.64–11.81%. These are correlated sectors, not independent eclipses. On J, 3.5 px gave 9.32% and 4.5 px gave 10.92%. In its first repeat half the tail rose from 9.48% to 9.67% at 4 px and 9.55% at 8 px. Even the full-stack exchanged mass rose from 4.17% to 4.25% at 4 px. A smaller E does not guarantee smoother shares.

## Known truth and independent emission checks

[Generator and scoring](../scripts/research/study_hdr_truth.py). A fixed solar scene has radius 104 px, a power-law background, rays, fine texture, a loop, red chromosphere, prominence and compact bright knot. The individual circular lunar masks have radius 113 px. A ±9 px path with transverse motion makes the combined boundary asymmetric. Two stress cases add an irregular edge. Integer camera motion is inverted with a controlled residual in the error cases. The synthetic linear sensor uses a Gaussian optical blur, Poisson arrivals at 8,000 electrons per unit exposure, four-electron read noise, a 30,000-electron ceiling, vertical spill, missing samples and soft saturation weighting. The extreme bracket spans .04 to 128 relative time units. The gain challenge adds up to 4% scale error and a tilted offset. Scatter increases with exposure. These are controlled stresses, not measured camera constants.

Truth is the unobscured, optically blurred RGB scene on the same observed coordinates within 16 px. This target tests contamination from occultation. A change in the Moon's true visibility is not itself an error. The null control bypasses contamination using identical measured target samples. Three noise seeds × ten scenarios × 125 settings gave 3,750 rows in `ground-truth.csv`. The trials include stationary, single-frame, two-frame, noisily registered, gain-only, combined, scatter-only and extreme observations. The null reproduced the input to floating precision and the singleton was exact.

| Scenario at σ .85 px | Archived RGB RMSE | Constrained 4 | Gradient RMSE change | Red-minus-green RMSE change |
|---|---:|---:|---:|---:|
| Moving, correct alignment and gain | .02934 | .02881 | −1.31% | −.66% |
| Gain error | .03092 | .03027 | −1.28% | −.90% |
| Residual displacement | .01964 | .01935 | −1.79% | +.98% |
| Combined errors | .01946 | .01920 | −1.54% | +.99% |
| Stationary | .02259 | .02259 | 0% | 0% |
| Extreme exposure ratio | .03196 | .02935 | −9.70% | +6.07% |

For the correctly registered moving sequence, agreement of green gradient signs above .005 increased from 88.58% to 88.77%. The 90th percentile symmetric emission edge displacement stayed at 1 px, using observed adjacent threshold crossings of R−G = .08. Strong false gradients on weak truth edges fell from 3.42% to 3.25% of all pairs. These are small gains under one blur assumption.

**The blur challenge rejects both finalists.** Five additional seeds, four scenarios, four configurations and σ = .25, .5, .85, 1.25, 1.75 px gave 400 rows in `blur.csv`. The scene was fixed. At σ .25 the correctly registered moving scene worsened in RGB / gradient RMSE by 2.34% / 2.43% at 4 px and 4.20% / 4.35% at 8 px. With extreme bracketing the losses reached 10.89% / 11.67% and 13.74% / 14.83%. Red emission RMSE rose 19.41% and 24.44%. The sharp limit stresses already clean boundaries. Blur can mix occulted light into an apparently valid sample. With little mixing, the same reduction of support mostly sacrifices signal. A usable adaptive rule needs independent optical evidence.

The [emission comparison](../scripts/research/study_hdr_audit.py) reuses the L7.13 training fold, per-frame masks and continuous votes. Occulted, unsupported and unclassified samples supply no negative evidence. Two held folds were never used to define the reference. For detected chromosphere and prominence combined, the two IoUs were as follows. Each comparison uses its own common support.

| Training reference | Nikon | Canon |
|---|---:|---:|
| Balanced coadd | .719 / .794 | .786 / .589 |
| Short only | .671 / .674 | .468 / .391 |
| Intersection of those detections | .671 / .675 | .468 / .391 |
| Per-frame majority | .341 / .406 | .355 / .261 |
| Contribution-weighted majority | .111 / .225 | .319 / .242 |

The continuous vote Brier scores are in `emission.csv`. The full balanced reference is most consistent here. A fixed intersection can miss transient features. Constrained 4 changed 19 / 33 complete-master emission labels. In the full repeat-half reconstruction, common seen inner overlap moved .632 → .629 and .824 → .827. No consistent improvement. The red-channel p95 change in the original detected inner core was 2.30% / 3.12% at constrained 4 and 21.18% / 49.80% at unrestricted 12. White rim, haze, limb gaps and inter-emission structure remain visible in the plates. No independent real bead, flare or prominence truth establishes their physical origin. Keep emission diagnostic and preserve every observed RGB sample.

## Appearance

[Native rendering](../scripts/research/study_hdr_appearance.py) · [Local gallery template](../scripts/research/hdr_gallery.html). The private files `AuditA/appearance.png` and `AuditJ/appearance.png` show both sides at 1:1, top to bottom in the order below. Use the gallery for full native crops. The linear view uses asinh(30 RGB / archived p99.99) / asinh(30), with one common RGB scale per acquisition. The enhanced view uses the archived EIP presentation, Continuous FNRGF Multiply then RHEF Overlay, and the original camera color layer of the corresponding master. Display PNGs are clipped to eight bits. Numerical differences use the underlying arrays.

| Existing setting, archived master | Onset p99 A / J | Inner mean A / J | Outer detail A / J |
|---|---:|---:|---:|
| 40% each, transition off | 29.41 / 22.83 | 54.06 / 52.95 | .755 / .729 |
| 40% each, 2.5 px | 20.37 / 7.56 | 54.04 / 53.29 | .755 / .729 |
| 20% each, 2.5 px | 11.62 / 6.88 | 58.78 / 57.46 | .513 / .492 |

These are display percentage points. Onset uses observed neighbors crossing the support of the 2.5 px alpha adjustment, even for the unadjusted comparison. Inner means use the first 32 px. Outer detail is the standard deviation of horizontal luminance steps at 32–128 px where the original enhanced step exceeded .005. It includes grain. The transition alone preserved the outer measure. Halving opacity lowered it by about a third and brightened the field. The constrained 4 px HDR change alone left the onset at 29.30 / 22.80. Its p99 absolute inner RGB display change was only .76 / .82 points.

**Visual assessment.** Shuffled native plates compared the reference, constrained 4, unrestricted 4 and unrestricted 12 at the left prominence, right limb and strongest archived red excess before examining amplified changes. The upstream treatments tied visually. The bright arc on the right, dark line beside the left prominence, small black gaps, warm pink emission and green-yellow camera cast persisted. EIP enhancement made the narrow edge easier to see. The 2.5 px transition at 40% gave the best balance in these examples. The right edge softened most on J. A still showed a pale collar. At 20% the arc receded further but the fine texture looked flatter. This is a qualitative inspection of two datasets without a human preference panel or calibrated display study. No missing pixels were painted in. Signed stack differences in the gallery are ×10 around 50% gray.

**Scientific check.** Five masters per acquisition, including constrained 8, went through 16 native layer configurations and eight extra protected configurations each, 240 records total. The frozen recipe covers NRGF, both FNRGF modes, RHEF, MGN, four ACHF variants, three WOW paths, two NAFE paths, Tangential and Larson–Sekanina. Recorded raw, encoded, alpha and composite steps separately. Each uses its production blend at 40%, including Linear Light for Larson–Sekanina. Per-sector measurements include clipping, local contrast and radial derivatives. Bright and dark collar proxies are excursions from a linear fit over 16–40 px. Their width counts inner bins exceeding one display point. None is a direct artifact label.

The archived FNRGF ratio of median effect steps at bin edges versus half-bin offsets was 31.51 / 37.72. Continuous gave .964 / .986. Constrained 4 gave 31.49 / 37.77 and .964 / .986 respectively. These steps belong to the filter grid. Gate L still reported 15 failures and one warning in every 16-layer unprotected set. Applying frozen original emission protection and evaluating against newly detected zones changed warnings into failures at both constrained widths. Recomputing both the emission exclusion and protection returned the prior warning/failure pattern for the finalists. This demonstrates sensitivity to mask mismatch. There is no scientific clearance for an automatic change.

## Cost, compatibility and validation

- All measurements used the physical 24 GiB Apple Silicon Mac. No simulated memory tiers or Affinity tests. EIP admission, reservations, scheduler and caches were unmodified. EIP's ignored private study directory used about 5.2 GiB including the retained synthetic copy and validation exports. CoronaHDR test scratch remained on Astro.
- The [bounded check](../scripts/research/study_hdr_bound.py) processed 4,096 positions at a time. One and two workers agreed exactly. macOS process high-water RSS after the two-worker check was 339 / 520 MiB, including loaded arrays. With retained whole-study shares it reached 423 / 742 MiB. This measures the research harness, not a production RAW job. Cancellation was observed at the next block check in under .05 ms after signaling between blocks. It does not bound an in-flight kernel. Production would need joint frame mass in a narrow strip and one normalization pass before accumulating RGB. Independent tapers can reuse streamed weight planes.
- Sparse effective counts in existing swept order compressed with zlib to 63,467 / 104,810 bytes at float32. Float16 used 29,273 / 48,527 bytes but lost 537 / 1,191 positive squared sums when used for that quantity. A full float32 plane would cost about 102 / 138 MiB. One could use an optional digest-bound sidecar, compressed FITS image or versioned sweep payload. A local retained-job link is precise but nonportable. The current used bits already encode membership and allow shutter diversity. No measured benefit justifies duplicating mass, dominance, confidence, emission, uncertain solar fits or provenance. Keep the existing transform, masks and hash checks. No change to projects, bypass, UI, defaults, PSB or TIFF layer semantics.
- Reused the 10,242 × 7,169 synthetic master by verified copy. Crop first at (3380, 1977), 4096 × 3072, graded with contrast, compatible normalization and 2.5 px transition. Automatic admission passed. Sampled peak RSS 4.06 GiB. TIFF pixel digest matched L7.13. Verified the 945,334,702-byte PSB with 18 layers. Zero final reservations and pins.
- Real Nikon NRGF used a 1500 × 1184 preview and 5810 × 4587 native frame. Thresholded alpha differed from area-reduced native alpha on .188% of preview pixels. Full-then-crop and Crop first agreed on the statistics mask and across the limb. One upper-left crop corner at (0,0), 450.68 px outside the solar radius, changed alpha from 65535 to zero already before protection. Native crop statistics differ from full-field statistics. Never use preview as pixel truth. Cached-only rerenders agreed exactly.
- Canon native 1030² real export produced matching 16-bit RGB TIFF composites through both layered paths and full-size JPEG previews. Float32 RGB agreed exactly on all 677,059 observed samples. Missing source TIFF samples are zero with a separate exact VALID mask. The source buffers were unchanged. Photoshop 28.1.0 opened the 16-bit PSB with seven visible/hidden layer entries and two editable user masks. A separate flattened copy differed from EIP by mean .622, p99 3 and maximum 6 levels out of 65,535. The native editor check covered PSB. The layered TIFF package was checked on disk.
- **872 EIP tests passed**, including [five new regressions](../tests/test_hdr_contributions.py). Excluded six RAM fixtures by method name, listed below. **674 CoronaHDR tests passed**, four suite skips and two excluded fixtures. No outstanding test failures. Gallery logic and 1,163 asset and link resolutions were checked locally with a scripted DOM. No platform-wide browser compatibility claim.

## Reproduction

Use an empty ignored EIP directory. Set A_SETTINGS, J_SETTINGS to the verified companions, A_JOB, J_JOB to their retained result directories and A_LIGHTS, J_LIGHTS to the corresponding RAW directories. PRIOR points to the L7.13 study root with pooled links, held training maps and transfer tables. Use the EIP environment for these read-only research commands.

```bash
export PYTHONPATH="$PWD" QT_QPA_PLATFORM=offscreen
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
P=.venv/bin/python
U=scripts/research
OUT=artifacts/l714-repeat
mkdir "$OUT"
study_camera() {
    id=$1
    settings=$2
    job=$3
    lights=$4
    folder="$OUT/$id"
    dest="$OUT/Audit$id"
    "$P" -c 'from scripts.research.study_limb_reliability import acquire
from pathlib import Path
import sys
acquire(*map(Path,sys.argv[1:]),save_samples=True)' "$settings" "$folder" "$job" "$lights"
    "$P" "$U/study_hdr_weights.py" prepare "$folder" "$settings" "$job" "$PRIOR/$id" "$dest"
    "$P" "$U/study_hdr_audit.py" "$folder" "$settings" "$PRIOR/held$id" "$dest"
    "$P" "$U/study_hdr_weights.py" score "$folder" "$settings" "$dest"
    "$P" "$U/study_hdr_weights.py" bounded "$folder" "$settings" "$dest"
    "$P" "$U/study_hdr_bound.py" "$dest"
    "$P" "$U/study_hdr_bound.py" "$dest" "$folder" "$settings"
    "$P" "$U/study_hdr_appearance.py" render "$folder" "$settings" "$dest" archive smooth4 smooth12 bounded4 bounded8
    "$P" "$U/study_hdr_appearance.py" appearance "$folder" "$settings" "$dest"
}
study_camera A "$A_SETTINGS" "$A_JOB" "$A_LIGHTS"
study_camera J "$J_SETTINGS" "$J_JOB" "$J_LIGHTS"
"$P" "$U/study_hdr_truth.py" "$OUT/ground-truth.csv" "$OUT/blur.csv"
"$P" "$U/study_hdr_appearance.py" plates "$OUT"
"$P" "$U/study_hdr_appearance.py" gallery "$OUT"
"$P" -m unittest discover -s tests -p test_hdr_contributions.py -v
"$P" scripts/validate_large_export.py "$OUT/large" --crop-first 3380 1977 4096 3072 --graded --contrast --normalization compatible --limb-width 2.5
```

The last command regenerates the same deterministic fixture. The actual run substituted a byte-verified copy at the generator entry point. The EIP discovery run used the L7.13 private regression runner and omitted these six methods.

```text
test_adaptive_ceiling_pressure_and_fallback
test_reported_six_layer_export_capacity
test_only_stage_cache_misses_with_space_for_the_complete_bundle
test_memory_bound
test_cold_ten_filter_admission_with_and_without_disk
test_installed_limits_and_unavailable_metrics
```

From CoronaHDR on the external working volume configuration, use a fresh pytest base directory for every run.

```bash
QT_QPA_PLATFORM=offscreen uv run --offline --frozen python -m pytest -q --basetemp=artifacts/l714-pytest-$(date +%s) -k 'not test_detector_workers_obey_memory_cpu_and_work_limits and not test_integration_rows_respect_memory_and_user_limit'
```

## Recommendation

Keep the measured contour, reviewed solar coordinates and swept statistical exclusion. Start with the transition off. For repeated rings compare Continuous FNRGF. For one layer-onset arc try 2 px then 2.5 px at native scale and compare the unfiltered RGB. Do not trade a prominence for a smoother edge. Preserve the original registration, weights, source data and AEL attribution.

**Next priority** is shutter-specific measurement of the effective optical and resampling footprint using independently registered, unsaturated repeats. Include a separate acquisition, measured PSF or stationary sharp reference, and short-exposure color truth. A blind test should stratify sharp versus blurred scenes before deciding if a constrained rule can be enabled. The crop-corner NRGF outlier merits a separate partial-annulus regression. No new release or processing mode is proposed.

## Follow-up outcome

[L7.15](optical-onset.md#exposure-reliability) tested the sharp-case reversal with known optical visibility. Limited optical weighting helped blurred simulations but missed a held Nikon exchange screen. Real edge widths could not independently calibrate the trigger. Keep the archive. The Nikon corner was expected under limited annulus support. See [the native comparisons and editable settings](optical-onset.md#using-the-evidence).
