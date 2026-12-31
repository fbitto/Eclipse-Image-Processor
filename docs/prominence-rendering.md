# L7.16 · Natural prominence rendering

[Stage log](roadmap/long-term/07-16-prominences.md) · [L7.17 inspection and tone experiments](roadmap/long-term/07-17-prominence-inspection.md) · [Earlier shoulder study](prominence-detail-20261102.md) · [Optical limits](optical-onset.md)

[L7.19 Fine tones study](roadmap/long-term/07-19-emission-fidelity.md) · [Using Natural and Fine tones](processing.md#natural-prominences)

## Photographic references

Visual readings of the published files at native web resolution, with no transfer of pixels, masks, hue targets or photometric calibration.

- [Druckmüller, Aniol, Dietzel and Rušin, Mongolia 2008](https://apod.nasa.gov/apod/ap100316.html), 1600 × 1112. Several very pale cores alternate with fine red lines above the lower left. Dark gaps survive between loops. A detached wispy structure on the right is fainter against the textured gray corona. A single opaque red tint would lose this hierarchy.
- [Solar Wind Sherpas, Svalbard 2015, 800 mm](https://project.ifa.hawaii.edu/solarwindsherpas/wp-content/uploads/sites/2/2017/07/Tse_2015_Svalbard_800mm_Nikon_D810-1.png), 1000 × 716. The small pink accents on the left occupy little of the circumference. Quiet sectors matter as much as bright features. The lunar surface in these photographs is visible. Retain the source gap in our masters.
- [Peter Ward, 2017 and 2023](https://apod.nasa.gov/apod/ap240405.html), 1780 × 1082. The unwrapped view separates narrow arcs, a brighter triangular complex and long quiet intervals. Inspect a complete sweep as well as native Cartesian pixels.
- [Druckmüller et al., 2006, pp. 131–148](https://www.ta3.sk/caosp/Eedition/FullTexts/vol36no3/pp131-148.pdf) discuss multiple exposures, adaptive filtering and limb edge effects. These observations motivate separate checks of registration, source signal and display. The proposed color treatment is our own photographic interpretation. Broadband RGB does not identify a spectral line.

### The three Spain references

I inspected the complete 12 August 2026 fields and native crops of both active limbs from each linked Vhr PNG. The authors describe phase correlation, LDIC 6 composition, Corona 6 structure processing and ACC 6.1 finishing.

- [Itero del Castillo, 800 mm](http://www.zam.fme.vutbr.cz/~druck/Eclipse/Ecl2026s/White-light/Itero_del_Castillo/TSE_2026_800mm_DSS/0-info.htm) · 155 exposures, 2899 × 2035. The large fork has a bright center with darker spaces between branches. Small detached red features remain separate on the other side.
- [Pico Trigaza, 530 mm](http://www.zam.fme.vutbr.cz/~druck/Eclipse/Ecl2026s/White-light/Trigaza/TSE_2026_530mm_DHS/0-info.htm) · 225 exposures, 3066 × 2087. More subdued thin pink and pale prominences, much less conspicuous in the whole field. Lunar surface detail is visible.
- [Pico Trigaza, 800 mm](http://www.zam.fme.vutbr.cz/~druck/Eclipse/Ecl2026s/White-light/Trigaza/TSE_2026_800mm_DHS/0-info.htm) · 298 exposures, 3084 × 2095. A narrow, bright ribbon and a more saturated outer edge follow only part of the limb. Both 800 mm notes explicitly describe a gap formed by the intersection of two disks with emission from both contact intervals. Keep the actual moving gap.

In these delivered files a simple strong-red screen (8-bit R−G >65 and R−B >32) gives median RGB 255/105/140, 243/139/165 and 248/120/158 respectively. This is a biased display sample. The pale cores are largely outside that screen. Use it to ask why our reds look orange, never to assign a color or reproduce highlight clipping. Different focal lengths, processing, sites and contact intervals preclude matching individual strands.

## Input and baseline

Read the four original companions through EIP and verified the luminance crops and fitted axes against L7.15. Nikon and Canon RGB matched the archived replay within 0.005 + 2 ppm. In a ±36 × ±38 px window about (238,519) and (150,505), intersect original nonzero alpha. Split the 26 and 63 contributing registered samples using the earlier alternating shutter repeats and recompute each half on its own positive weights. These halves share matching and transforms. They test repeatability, not absolute resolution.

| Red-channel observation | Nikon | Canon |
|---|---:|---:|
| ≤4 ms common pixels | 867 | 1447 |
| ≤4 ms split correlation | .798 | .793 |
| ≤4 ms half mean vs HDR | .966 | .985 |
| Longer split correlation (different support) | .197 | .478 |
| All shutters split correlation | .802 | .871 |

Nikon 1 ms (.877, 867) is more consistent than 0.5 ms (.417, 468). Canon 4 ms has much better overlap and agreement than 10 ms (.108, 778). Short green/blue repeat correlations .703/.761 and .709/.750 support broad chromatic variations. No independent proof of new strands. The [3.30/5.39 px apparent green widths](optical-onset.md) include optics, motion and sampling. Sony and EcMov have no corresponding frame archive. EcMov selects zero original red pixels. Keep that negative result.

Display Y′ uses .2126/.7152/.0722 on normalized display numbers. Core is ≥6 px inward in the region above with x < center + 21. Edge is the inner two px. Nearby exterior uses finite unselected samples less than 6 px away. Reproduction used the L7.15 contour Soft lunar limb 16-bit flattened base. The 316/878 core samples gave all eight preliminary values within .0005. The underlying core medians were .726/.703, the exterior .606/.531. At +3 EV and 43%, core was .470/.479 with P90−P10 .110/.123. At +5 the medians rose to .589/.579 but spans fell to .041/.081. Widening the inward feather from 3 to 7 px raised edge medians from .470/.369 to .609/.520 and barely moved cores.

Normal composition replaces the base in fully selected pixels. At fixed chromaticity a shared shoulder caps display luminance below the peak. More exposure therefore has diminishing returns. On a near-limb annulus (1.08–1.11 fitted radii) median B/G is .328/.314. An uncorrected warm continuum also pulls red toward orange. These are separate effects.

### Detector check

Re-read all 89 original NEFs/CR3s with the producer's rawpy and matched each SHA-256. Project masked coordinates through the crop, reference origin and inverse registration. Count distinct 2×2 RGGB cells per frame whose samples meet recorded white levels. This measures exposure headroom in the mapped region, including occultation. It does not assign individual clipped samples to a final RGB pixel.

Nikon 0.5–2 ms had no clipped sites there. At 4 ms red clipped in 14 of 1,445 cells, at 1/60 s in 401 of 1,159, with 27 each on G1 and G2. Blue first clipped at 1/30 s. Canon red clipped in 56 of 4,467 cells at 4 ms and 985 of 4,518 at 10 ms. Green began clipping at 25 ms and blue at 1/15 s. At 1 s Canon lost 3,463 red and 2,685 blue sites among 4,477 cells. Longer exposures cannot establish missing highlight structure. No RAW samples are injected into the presentation.

## Experiments

Use the [private viewer](../artifacts/l716/index.html) after generating local artifacts. A is the approved +3/43% legacy comparison. Default shows the enabled 0/65% setting. The checkbox itself starts off. Compare the same native coordinates.

- B replaces the peak curve and rolls saturation off gradually. C adds the annular blue balance. B looks salmon, C pinker. First C gave .108/.117 core span, below the original. A steeper highlight transition retained saturation longer in the midtones and passed both comparisons.
- D adds 40% of the bounded difference between support-normalized log-peak Gaussian averages at 1.5 and 5 px. Applied to the finalist this raised split p95 absolute Y′ differences from .089 to .106 and .168 to .189. No added sharpening.
- E adds a smooth opacity fade up to .18 of reference. It weakens narrow emission and does little for the opaque center. The C + mask trial isolates this change. Preserve the existing inward feather. F compresses each channel separately and washes the cores nearly white (median saturation .064/.057).
- Removing half the local coarse log variation reduced spans to .084/.088. Local exposure from surrounding display brightness gave .118/.119 and creates a dependency on background edits. Retain the independent Normal layer. No new blending semantics.
- Shuffled rows show a darker silhouette with A, a faint peach patch with the layer off and clearer pale knots with both finalists. Rose has more separation and stronger edges. Canon retains small black lacunae and Sony's selected area is patchy. The red mask is a heuristic. Avoid drawing a complete ribbon or extrapolating detail from the 800 mm references.

## Rendering equation

The [production implementation](../core/prominences.py) uses the original image, before background extraction and independent of filters. The Prominences panel’s Active checkbox and the original selection decide whether the layer is shown. Natural is a second, opt-in curve. Both looks requested by the photographer are positions on one continuous saturation slider. The application does not choose a new preset or move any slider.

For a nonnegative observed pixel, let P be its largest channel and u = RGB/P, zero at black. The original P99.5 reference H comes from the existing sampled lunar annulus. Compute g as the median G/B among strictly positive finite samples in 1.08 ≤ fitted lunar radius < 1.20, bounded to [1,3.2], or 1 for fewer than 64 samples. On the Nikon and Canon native crops this gives 3.011 and 3.152. The band samples the nearby cast without depending on the grade or on individual edge pixels. Sparse crops, strongly colored inner corona or non-linear data can bias it. The gain cap and minimum count are engineering safeguards, not measured camera calibration.

Replace only the normalized blue component by max(B, min(gB, (R+G)/2)) using normalized R,G,B. This leaves an already higher blue untouched. No blue is added to a zero blue channel. There is no prescribed pink hue.

```
x = (P/H) × 2^EV
t = 0.4 × (x/0.4)^contrast
q = sqrt(t / (t + 0.05))
p = 1.5 by default, 1.65 with Fine tones
s = saturation / (1 + (t/0.55)^p)
layer = q × (1 + s × (u − 1))
```

**Fine tones** increases the color fraction below t = 0.55 and reduces it above that point. It preserves q and the hue direction. The luma of the displayed RGB can still shift. All L7.16 numbers below use p = 1.5. See the [paired comparison and noise limits](roadmap/long-term/07-19-emission-fidelity.md#photographic-results) for p = 1.65.

The contrast pivot is near the primary core intensities. The square-root shoulder lifts weak signal and retains headroom. Rolloff near .55 lets bright knots approach white while the weaker edges retain more of their color. Exponent 1 left too little separation on both main examples. Exponent 2 gave stronger, more abrupt changes and emphasized small variations. The intermediate power keeps the existing EV, saturation and contrast controls useful. This is a bounded photographic transform for linear masters. At fixed chromaticity q increases, s decreases and each displayed component increases or stays fixed. There is no neighborhood sharpening. The map can change contrasts between different chromaticities.

The unaltered original red score and intensity gates precede this transform. Pixels with nonfinite or negative inputs are excluded in Natural. The observed gap stays missing even when the fitted ellipse differs from the true boundary. The Moon and solar reference remain independent. Crop first samples its own reference and cast, so a change of extent or sampling phase can change the tone. Full image computes the layer before cutting. For the primary study the native crop vs full-field reference was 3,712,720 vs 3,630,688 on Nikon and 2,353,584 vs 2,332,819 on Canon. No promise of identical exposure between different working canvases.

## Results

[Side by side at 200%](../artifacts/l716/comparison.png) · [Neutral at 400%](../artifacts/l716/neutral4.png) · [Amber at 400%](../artifacts/l716/amber4.png) · [Interactive comparison](../artifacts/l716/index.html). Rows are Nikon and Canon. Columns are legacy +3 EV 43%, Natural 0 EV 65%, and the same Natural curve at 85%. These links require the local private study. The HTML has full-resolution fields, native crops, unwrapped strips, masks, signed differences and anonymous rows. Use Space to blink. The unwrapped diagnostic takes nearest samples from 72 px outside to 7 px inside the first observed sample on each clockwise ray from the fitted center. Sampling can produce steps. Check these on the native view. The line plot shows a horizontal cut at the selected feature center over a unit display range.

| Look | Nikon median | Nikon P90−P10 | Canon median | Canon P90−P10 |
|---|---:|---:|---:|---:|
| Original layer off | .726 | .034 | .703 | .070 |
| Original 0 EV, 65% | .152 | .095 | .169 | .100 |
| Original +3 EV, 43% | .470 | .110 | .479 | .123 |
| Natural 0 EV, 65% | .763 | .141 | .790 | .154 |
| Natural 0 EV, 85% | .704 | .172 | .738 | .191 |

Both settings reduce artificial darkening and keep more of the knots' brightness variation. No newly clipped display channels among the 3,324 Nikon or 6,307 Canon selected pixels at these settings. The ungraded edge medians for 65% are .633/.589 and for 85% .599/.537. The median absolute step across observed mask borders in neutral grade fell from .058 to .030/.035 on Nikon and from .028 to .016/.019 on Canon. Under amber grade the corresponding changes were .064 to .035/.041 and .037 to .023/.026. The extreme tail did not consistently improve. Neutral p99 went from .441 to .446/.438 and .426 to .433/.433. The inner edge against black is more pronounced with higher luminosity. Avoid interpreting a brighter rim as recovered information.

At 400% the new treatment leaves a narrow pink edge, a pale center and several real dark discontinuities. The stronger color setting makes the edge more apparent. On Sony the 65%/85% spans .046/.055 are **lower** than the legacy .065 and the mask fragments the feature. Retain the old curve or lower exposure there. EcMov was an exact no-op. The two primary cameras share an eclipse and are insufficient to establish a universal default.

### Controls and limitations

- The closest original-curve match in median Y′ and median HSV saturation at contrast 1 reaches the +5 EV limit. For a numerical control only, allowing higher exposure gives matched 65% cases at +5.54/+5.53 EV with .047/.069 spans. At 85%, equivalent legacy spans were .049/.076. The larger Natural spans survive matching. These extra EV values are outside the UI.
- Added identical independent Gaussian perturbations (σ .005 of H per channel, seed 216) to the measured cores. At 65% the Natural display error standard deviations .00368/.00407 compare with .00452/.00475 in the matched legacy control. At 85% they are .00478/.00532 vs .00531/.00542. This is a sensitivity test. It cannot certify noise levels in a different camera or near the mask threshold.
- Four fixed-color 10% sinusoidal injections at 4, 8, 16 and 32 px periods retained all 64/32/16/8 maxima in 256 columns. Fundamental amplitude stayed near .01627 vs .01381 with legacy +3/43%. There was no selective high-frequency boost. The synthetic neutral and warm ramp test included noise, a 0.2 px red ramp offset, white and clipped features, curved one-pixel arcs, a dark gap and missing values. Zero detections outside injected support and all line samples retained positive coverage. A red cast or a real channel fringe can still fool this simple classifier.
- Frozen native L7.15 layers covered 16 variants including both FNRGF modes, NRGF, RHEF, ACHF, NAFE, WOW, MGN, tangential and Larson–Sekanina, plus seven mixtures and radial or transition cases per selected master. The new layer leaves all pixels outside selection unchanged. This check is on presentation PNGs. The separate end-to-end runs used floating inputs. No revised statistical masks or changed order of processing.
- Full fields are native-resolution 8-bit diagnostic renderings over the L7.15 two-filter radial stack. The Nikon and Canon contour crops use the actual 16-bit preset export. Secondary crops use the corresponding 40% two-layer stack with 2.5 px transition. Neutral and amber compare the actual grade at corona/sky settings 0/0 and .2/.7, level 1, using a local study grid. General warmth is separately tested at .7. The neutral and amber grades are useful for reviewing against a less green background than the ungraded fields.

## Validation and memory

- Compared the previous `core/prominences.py` from 399abe8 with the opt-out path using four recipes across all four original crops. Settings, RGB16 and masks were pixel-identical in all 16 comparisons. At both saturation settings the independent study and production native display PNGs matched exactly. An independent repeat into a fresh directory reproduced 237 nonrandom data, measurement and image files byte for byte. The anonymous order, keys and run logs were excluded.
- Inspected the offscreen PySide6 [controls](../artifacts/l716/A/controls.png) and both real native crops. Switching from 65% to 85% reused the numerical filter cache. No filter call was allowed during the check. Across both cameras and saturations the 100% preview was within one 8-bit display code of the exported TIFF. Reduced preview selects and premultiplies before reduction. Preview resizing and recomputing a filter on another grid need not give identical display numbers.
- Read TIFF and PSB packages for each camera using both crop modes with channel shifts, protected alignment, atmospheric correction, grade and antialiasing. Enabled Protect emission on Canon. Nikon output was 998 × 993 and Canon 1004 × 999. Verified exact RGB and editable mask planes, merged PSB, matching 16-bit flattened TIFFs, JPEG dimensions and standalone RGB-on-black and masks. Read back the stored method and gain. Prepared background subtraction did not change the original emission companion on either camera. No new native editor comparison.
- Used the existing 10,242 × 7,169 synthetic master verified by SHA-256, Crop first (3380,1977,4096,3072), ten filters with radial contrast and opacity, grade, 2.5 px transition and the earlier stress settings +3 EV, 40%, contrast 1.25, feather 10. On the physical 24 GiB Apple Silicon Mac, measured **5,683,707,904 bytes** peak sampled process RSS (5.29 GiB), 18 PSB layers, 13 masks and 953,352,836 PSB bytes. Verified the merged composite, ICC profile, original float32 RGB and luminance, validity, JPEG and output dimensions. Automatic admission was active. Zero pins and reservations remained. The previous run peaked at 5.46 GiB. Separate process peaks do not establish savings.
- Alternated legacy / Natural / Natural / legacy on the same memory-mapped crop. Python and NumPy traced peaks were 192.03–192.05 MiB for settings and 201.06–201.07 MiB for rendering, including 96 MiB of RGB16 plus mask. The largest observed peak difference was below .02 MiB. Under 18 KiB remained traced after releasing each result. These are traced allocations, not all native RSS. The original sample is bounded to 2048 per side and the additional curve operates on private 64-row strips. There is no added retained full-frame plane.
- On macOS arm64 with Python 3.14.11, **887 tests passed** including six new tests. The six [RAM scenario methods](hdr-contributions.md#reproduction) were excluded at the photographer's request. No simulated memory tiers or Affinity tests. Local Qt WebEngine checked gallery switching, zoom, maps and full-field loading. No Windows GUI or Photoshop recomposition claim.

## Reproduction

Use an empty output path. Private research inputs are required. Follow the [earlier replay](optical-onset.md#reproduction) to populate `artifacts/l714` and `artifacts/l715`. The two reference contour TIFFs are the original ungraded Soft lunar limb exports with the observed contour and original prominence layer **off**, cropped around the rounded solar center at 1024² and 1030². Put them at `artifacts/l715/preset/contourA/psb.tif` and `contourJ/psb.tif`. Set the four companion variables to the corresponding local EIP settings paths. Use the same retained A and J job reports with their original RAW paths accessible. The sensor check uses the producer's existing rawpy installation and only reads the inputs.

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH=.
P=.venv/bin/python
D=artifacts/l716-repeat
"$P" scripts/research/study_prominences.py "$D" "$A_SETTINGS" "$J_SETTINGS" "$SONY_SETTINGS" "$ECMOV_SETTINGS"
../CoronaHDR/.venv/bin/python -B scripts/research/prominence_sensor.py "$A_JOB/report.json" "$D/A"
../CoronaHDR/.venv/bin/python -B scripts/research/prominence_sensor.py "$J_JOB/report.json" "$D/J"
PYTHONPATH=tests:. "$P" -m unittest test_prominences test_edit_session -v
```

Open `index.html` in the output directory. Both primary folders contain per-frame weights, repeats, sensor counts, fixed-region metrics and matched appearance controls. The 200% and 400% summary collages linked above are local selections from the gallery. Use the view zoom to inspect the same PNGs. For the large proof, reuse [the large export verifier](../scripts/validate_large_export.py) with a byte-verified fixture supplied at its generator entry and `natural_prominences=True` passed to its export call. The private scripts and outputs remain under `artifacts/l716`.

Further progress on the broken edges needs independent unsaturated exposure references, detector response and tighter motion registration. No CoronaHDR production changes, handoff fields, compositing changes, borrowed structures or external uploads were required.
