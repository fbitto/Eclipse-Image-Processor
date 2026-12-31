# L7.25 · Independent emission evidence and photographic integration

[Parent](07-lunar-limb-protection.md) · [L7.24 controls](07-24-emission-confidence.md)

## Criteria before comparing structures

Use archived off-limb Hα observations on the actual acquisition dates. Require verified time, orientation, disk geometry and useful off-limb signal. Exclude an occulted reference sector and never declare a missing witness negative. Keep all source images, contours, registration, weights and production settings fixed. No copying intensity or structure from another telescope. Work only in a private study directory.

A broad structure can be corroborated qualitatively if separate observations place it within two degrees, and the match persists away from the alignment sector. Withhold the strongest feature when evaluating any orientation inferred from that feature. Compare both parities, chance rotations, scale and center sensitivity. Require at least two separated held features, agreement above the 99th percentile of rotations and stability to plausible geometry changes before recommending even a coarse automatic association. Do not equate spatial match with spectral purity.

For pixel-level use, require independent registration residuals below one native pixel, verified UTC overlap, quantified blur and a suitable continuum reference. Keep all L7.24 image-quality criteria and colored null controls. A lower apparent step does not authorize an unverified mask. Retain the current production path if any of these checks fail. No time, Affinity or simulated memory tests.

## Analysis protocol

After examining the raw disk strips, use 0.25° bins and positive evidence only. Compare a 1.015–1.105 R solar annulus with the median along each row over a 20° neighborhood to reduce off-limb background. Average radially, then smooth the diagnostic profile by 0.5° in angle. Compare ordinary and camera-balanced red confidence integrated over 0.90–1.20 R. Exclude missing RGB from all votes. Select peaks at least 5° apart, above the higher of 5% of maximum or median plus five scaled MAD. Remove ±18° around the principal feature from each peak list for the held test. Score the nearest matches within 2° by summing 1 − separation/2°. Compare all 1,440 rotations in each parity. This is exploratory after profile inspection. Do not assign a formal probability of discovery.

Predict Nikon orientation independently from the partial-phase displacement slope and the apparent Sun-minus-Moon direction at the NASA 18:30 UTC centerline point. Use the two path limits and alternate partial fits as sensitivity checks. Treat an alignment using the dominant prominence on the other cameras as conditional. Include alternative camera timestamps and never select a clock by maximizing the fit.

## Decision · 31 December 2026

**Keep the comparison offline.** The broad features are plausible, but their angular offsets depend on where we put the Sun and how far above it we sample. A mask built from those offsets could reject genuine coronal light. Leave CoronaHDR, EIP, projects, caches, exports and all defaults unchanged. No external pixels enter the render.

[Three Nikon sectors](../../../artifacts/l725/comparison.png) · [Four-camera gallery](../../../artifacts/l725/index.html) · [Measurements](../../../artifacts/l725/associations.csv) · [Summary](../../../artifacts/l725/summary.log)

## Observations

Inspected [161 acquisition records](../../../artifacts/l725/acquisitions.tsv) and the existing four registered study crops. The camera masters contain processed broadband RGB. No simultaneous calibrated off-limb continuum pair was identified in the supplied material. Time windows below come from the camera clocks and recorded UTC offsets. The one-hour alternatives are sensitivity checks. Neither the Nikon site nor a clock correction for the other cameras was established.

| Camera | Recorded UTC window | Hα comparison and result |
| --- | --- | --- |
| Nikon Z50 II, 12 Aug 2026 | 18:29:46–18:31:10 | Big Bear at 18:29:02, 18:30:02 and 18:31:02. The latter two overlap. See the independent orientation test below. |
| Canon 90D, same date | 19:41:14–19:42:35 | Big Bear at 19:41:02 and 18:41:02. Neither clock scenario establishes totality timing against the [NASA path](https://eclipse.gsfc.nasa.gov/SEpath/SEpath2001/SE2026Aug12Tpath.html). Assuming the principal match, one or two secondary matches rank at 57.5 and 56.6 percentiles. |
| Sony, same date | 19:29:32–19:29:35 | Big Bear at 19:29:02 and 18:29:02. Original red selection yields only the main peak. After balancing, two other peaks match at both times above the 99th percentile. The apparent success depends on channel gains and the assumed anchor. |
| EcMov, 8 Apr 2024 | 17:41:35–17:42:39 | Teide at 17:42:22 and Cerro Tololo at 17:42:42 agree within 0.25° for their three strongest peaks. The second observation is three seconds late. Original selection has no peaks. After balancing only one secondary match survives at either site. |

Used [NSO/NISP GONG Hα science files](https://nso.edu/data/nisp-data/h-alpha/) from Big Bear, Teide and Cerro Tololo. See the [August 2026](https://gong2.nso.edu/ftp/HA/haf/202608/20260812/) and [April 2024](https://gong2.nso.edu/ftp/HA/haf/202404/20240408/) archives and [local hashes](../../../artifacts/l725/references.csv). Eight distinct files qualified. Both August Teide candidates at 18:30:22 and 18:41:22 had zero fitted radius and were rejected. The [disk and annulus check](../../../artifacts/l725/check.log) found no dark occulting sector in the inner 0.10–0.97 R of accepted disks. Off-disk zeros remain ambiguous. At 18:30:02 about 24% of annular samples were nonpositive. Only 26 of 90 samples on the 31° ray were positive. These profiles cannot establish absence or spectral purity.

## Geometry and photographic review

Angles start at solar west and increase toward north. Used the FITS reference pixels with one-based indexing, a 900 px fitted radius and the camera's downward Y axis reversed. Predicted the Nikon camera rotation from the seven nearby partial phases at half height, Astropy's built-in apparent positions at 18:25 and 18:35 UTC, the [NASA 18:30 centerline and limits](https://eclipse.gsfc.nasa.gov/SEpath/SEpath2001/SE2026Aug12Tpath.html) and the reference solar position angle. The nominal correction was +31.748°. The 26 archived camera transforms had median rotation zero and ranged from −0.09° to +0.88°. Registration, refraction, time and unknown site add uncertainty.

- At 18:30:02 the shared center puts the two smaller red peaks at 31.25° and 65.50°, close to GONG's 31° and 65.50°. The held score outranks 99.93% of rotations. The main peak misses by 1.50°, about seven pixels at the shared radius.
- With the [partial-phase center](../../registration-stability.md#solar-and-lunar-coordinates), the main peak matches within the angular sampling interval. The smaller peaks move to 29.75° and 63.75°. Their errors correspond to roughly 5.6 and 7.9 px at the fitted solar radius. The rank drops to 73.19%. Narrowing the reference window to 1.015–1.029 R [moves the principal peak](../../../artifacts/l725/inner.log) from 209.25° to 207°. Different parts of the same inclined feature can dominate.
- Crossed three times with seven solar fits (shared, partial and five distinct extrema) and seven motion estimates (nominal plus two limits at three levels). Only **7 of 147** original-color combinations passed the angular screen. Dividing each channel by its median ratio to green on positive, supported 1.2–1.5 R pixels yielded **0 of 147**. The reflected nominal motion passed 0 of 42 across both color choices. These correlated variations test sensitivity. They do not measure a detection probability.
- In the 200% Nikon crops the principal prominence has a broad pink body, while the two smaller structures form a broken ribbon and a fine raised point. The Hα arch reaches higher and its base has several peaks. In the unwrapped views the Canon gaps, split Sony feature and black EcMov holes remain visible. Balancing emphasizes some unrelated spots as well. The plots compare angles only. Vertical scales, time, blur and stretches differ. A blank camera strip can reflect missing observations or weak red selection.

## Controlled line and continuum test

Used the [L7.24 combined RHEF and FNRGF experiment](07-24-emission-confidence.md) on moving and irregular silhouettes with three noise seeds. For each sky the RGB knot is identical under two hypotheses. It either adds to the line band only or occurs equally in the line and continuum bands. Both synthetic instruments use Gaussian σ = 1 px. Limit the repeated-red weight by the positive band difference divided by 0.05, capped at one. This scale is in synthetic units. Missing evidence gives zero exclusion. Stress a one-pixel shift or broaden the line instrument to σ = 2 px. The real GONG images never enter this test.

| Smooth start, mean of three seeds | Moving | Irregular |
| --- | ---: | ---: |
| Current gradient RMS error outside emission | 0.001886 | 0.001789 |
| Matched pair, true emission | 0.000846 | 0.000857 |
| RGB alone, non-emitting red feature | 0.001847 | 0.001618 |
| Matched pair, non-emitting red feature | 0 | 0 |
| One-pixel error, non-emitting red feature | 0.000851 | 0.000673 |
| Blur mismatch, non-emitting red feature | 0.000477 | 0.000390 |

The 55% and 52% reductions on true emission also occur with RGB alone. The extra evidence protects the red control **only when matched**. One pixel of misalignment gave positive exclusion votes on average at 156 and 27 eligible locations on the two red controls. Missing evidence reproduced the current encoded layers exactly. No new clipping on measured pairs or changed alpha across [288 rows](../../../artifacts/l725/controls.csv) covering all four recipes. These idealized tests do not validate a real mask. No filter migration or production color change is justified.

## Reproduction and checks

Run the [offline study](../../../scripts/research/study_line_evidence.py) with the project Python, PYTHONPATH set to the project root and the local FITS folder as its sole argument. Use the archive names in EPOCHS with the .fits.fz suffix. Keep the L7.13 arcs and geometry, L7.15 sources, L7.16 RGB and L7.17 coverage locally. Outputs go to the ignored artifacts/l725 directory. The [paired controls](../../../artifacts/l725/controls.py) run without private images. The [gallery script](../../../artifacts/l725/gallery.py) also uses L7.24 proofs. Additional local procedures cover the [disk check](../../../artifacts/l725/check.py) and [inner range](../../../artifacts/l725/inner.py).

[909 eligible tests passed](../../../artifacts/l725/tests.log). Six simulated memory fixtures were excluded. Rechecked four [targeted tests](../../../tests/test_line_evidence.py) after reading the exact partial fit from the archive and confirmed identical association CSV hashes. The independent study peaked at [675 MiB RSS](../../../artifacts/l725/run.log) on the physical 24 GiB Mac. No extra production allocation. The [73 MP Crop first check](../../../artifacts/l725/large.log) used ten filters and automatic admission. Peak sampled RSS was 5.19 GiB with zero final reservations and pins. The 4096 × 3072 RGB16 TIFF matched the L7.24 pixel digest. Verified JPEG, linear companions, PSB composite, 18 layers and 13 masks. No native editor, Affinity or Windows runs.

The next useful test requires synchronized line and nearby continuum exposures with independently measured registration, passbands and blur. Validate on a withheld acquisition before considering any production exclusion. Until then use the comparison for human inspection only.
