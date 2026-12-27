# AEL 1.6.1 filter comparison

13 December 2026 · [upstream revision 13d946a4](https://github.com/PeterWar/Agentic-Eclipse-Library/tree/13d946a4) · macOS arm64

Run `PYTHONPATH=/path/to/Agentic-Eclipse-Library .venv/bin/python scripts/compare_ael.py` from the application root with an independent checkout of that revision. The script compares the application's native float layers with upstream `filterbank.make_filter` before quantization or blending. It prints common finite samples, finite-mask differences, mean absolute error and maximum absolute error in 0–1 layer units. Exact results below apply to these fixtures only.

## Implemented updates

The Expert NRGF selector now offers **Multi-anchor chain (AEL 1.6.1)**. It applies the upstream correction to both the radial profile and the spread. New projects and resets use Multi-anchor. Recipes with no selector retain Legacy.

Each isotropic ACHF card now offers **Edges: Unbiased (AEL 1.6.1)**. For the upstream display, select Compatible normalization, Follow filter normalization and the original sigma presets. Revised and Bounded still apply their own display curves. New projects and resets use Unbiased for both ISO cards. [Version 5 projects](settings.md) without edge settings load Classic even after using Unbiased. These choices enter the per-layer cache, saved project controls and export metadata. They require no new runtime packages.

The comparison script asserts exact equality for the new ISO modes on four synthetic fixtures and for the new NRGF mode on both large gap fixtures below. The historical measurements below describe the unchanged original options.

On a 2750 × 2084 linear mono eclipse TIFF with center (1366, 1042) and radius 279 px, each new layer matched the AEL 1.6.1 reference pixel for pixel. Positive finite data outside the disk were supplied identically to both engines. NRGF had 5,485,551 common finite pixels and each ISO layer had 5,485,560. All three finite masks agreed. On this Mac, local calculations took approximately 2.5 s for NRGF, 25 s for ISO 04 and 100 s for ISO 01 under concurrent load. These are individual observations. The amount and distribution of missing data affect the cost of the edge fits.

The offscreen macOS GUI run enabled all three new options together. The 1500 × 1136 preview took 8 s and the 2750 × 2084 full composite about 105 s under concurrent load. Export reused the calculated layers. The RGB16 TIFF matched the application presentation exactly. The companion JPEG differed from the displayed preview by 0.577 levels on average on a 0–255 scale. The project JSON contained both Unbiased selections and Multi-anchor. A separate synthetic layer-package test verifies 16-bit alpha and the upstream version in the recipe.

To reproduce with your own mono TIFF, substitute its measured center and radius. The second command exercises the application GUI and export using its loaded geometry and settings.

```bash
PYTHONPATH=/path/to/Agentic-Eclipse-Library .venv/bin/python scripts/compare_ael.py --tiff image.tif --geometry 1366 1042 279
QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/validate_real_image.py image.tif new-output-directory --ael-161
```

## Baseline with the original options

The 384 × 320 cases use a seeded noisy radial profile with angular modulation, a masked disk and either no further cut, an offset occulting disk, or a missing 55° sector. Both implementations receive identical masks. All paired finite masks agreed. The application uses Compatible normalization, preset scales, no optional WOW suppression and no separate statistics mask.

| Filter | Result across the three structured cases |
| --- | --- |
| Guided edge-aware WOW, eight scales | Exact |
| Angular ACHF, 1° high pass and 4 px blur | Exact |
| Global continuous RHEF, reference precision | Exact ranks before Upsilon or display mapping |
| NAFE original, automatic sigma | Maximum absolute error 0.00000471. Local NAFE rescales intensity and sigma internally. |
| Isotropic ACHF 01 and 04 | Exact with classic edges. With current default edges, mean errors reached 0.0353 and 0.0352 respectively, and maxima reached 0.722 and 0.702. |
| NRGF | Both chain modes matched on the small fixtures. Larger rings reveal differences below. |

On a uniform positive field with the missing sector, RHEF, WOW and all three ACHF layers agreed. NRGF had no measurable spread. AEL raised a display error and EIP returned an undefined layer. The flat case skipped automatic NAFE because it needs a noise estimate.

## Differences that matter

[Isotropic ACHF](https://github.com/PeterWar/Agentic-Eclipse-Library/blob/13d946a4/ael/filterbank.py) uses a chained radial profile and second-order local fits in the current unbiased recipe. The application retains the classic profile and normalized Gaussian means. Revised and bounded modes are local extensions. Neither is a substitute for the upstream unbiased implementation.

[NRGF](https://github.com/PeterWar/Agentic-Eclipse-Library/blob/13d946a4/ael/radial.py) anchors every complete annulus and interpolates corrections between complete annuli. New EIP projects use the first fully sampled anchor. Older projects can use the unanchored cumulative sum. On a 768 × 768 field with a 180 px solar radius and a 105° missing sector, the results were as follows.

| Missing radii | EIP mode | Mean absolute error | Maximum |
| --- | --- | ---: | ---: |
| 180–220 px | Legacy | 0.0130 | 0.0478 |
| 180–220 px | Anchored | 0 | 0 |
| 240–290 px | Either | 0.0169 | 0.0948 |

Both new options reduced the corresponding errors above to zero in the matched fixtures.

This comparison excludes the upstream automatic inner-limit map and quality gates, preview resampling, display composition, optional noise suppression, and local experimental variants. MGN, continuous FNRGF, Tangential, Larson–Sekanina and watroo WOW are independent implementations here. The results do not establish parity for those families or for a complete AEL workflow.

## Tiled Unbiased fits and limb checks, 15 December 2026

On the same 2750 × 2084 mono master and geometry, both optimized float layers matched the saved pre-change arrays exactly, including missing pixels. Direct layer calls used one OpenCV thread. Other workloads were running, so these are indicative wall times.

| Layer | Before | After, two runs |
| --- | ---: | ---: |
| ISO 04 | 25.52 s | 4.26 s, 4.16 s |
| ISO 01 | 95.86 s | 13.48 s, 13.58 s |

The edge fit now works in 512 × 256 tiles with full kernel halos. It reuses the zeroth moments and each horizontal pass. Both ISO layers share a radial residual within one batch when their profile settings match. Unbiased fits can overlap two scales for images of at least two megapixels with sigmas up to 32 px and at least two available filter threads. The sum retains its original order.

The offscreen GUI check with both ISO layers and Multi-anchor NRGF took 2.75 s for preview and 14.12 s for the full composite. The RGB16 TIFF matched the presentation exactly. The companion JPEG differed by 0.577 levels on average. Guided WOW matched the AEL 1.6.1 layer on all 5,485,560 common pixels and on the four synthetic fixtures. This guided path uses linear luminance directly.

For repeatable synthetic workloads run `python scripts/benchmark_cpu.py iso` and `python scripts/benchmark_cpu.py iso_cancel`. With a 2 MP masked field under concurrent load, a fresh ISO pair took 6.40 s cold and 7.39 s median over five further uncached renders (6.14–9.41 s). Peak process RSS was 872 MiB. Median cancellation latency was 53 ms after requesting cancellation at 0.5 s.

### Experimental inner limit

With an independent AEL checkout on PYTHONPATH, run the following using measured Sun and Moon geometry in native pixels and a new output directory.

```sh
python scripts/diagnose_inner_limit.py linear.tif report \
    --sun SX SY SR --moon MX MY MR --false-hole
```

This research tool writes a class map, its PNG preview and a JSON report. It compares binary-support Overlay layers with and without AEL's emission cleaning and core exclusion. It adds no margin or feather. The optional false-hole check measures raw detail changes after withholding another 80 px from the operators, only for the diagnostic.

For this mono test only, both circles used the provisional reference disk above. AEL marked 4,461 limb pixels and 95 possible bead pixels. Mono data cannot identify chromospheric or prominence emission by colour. All three original layers failed the core-detail test. With protection ISO 04 passed, while WOW and ISO 01 retained streak warnings at 1 px (8.9 and 13.9 levels out of 255). The concentric-ring test warned on WOW in both cases.

On a centred 1200 × 1200 native crop the artificial edge changed raw detail at 3–6 px by 0.564 (WOW), 2.056 (ISO 04) and 2.869 (ISO 01) times the reference fine-detail RMS. All exceed AEL's 0.5 threshold. This measures edge sensitivity, not the authenticity of individual features. Keep protection experimental pending checks with independently measured geometry, linear RGB data and independent stacks for fine-detail fidelity.

### EIP native emission protection

On linear input, open Expert → Solar Disk Geometry and enable **Protect emission (experimental)**. Calculate a native preview and select **Inspect inner limit**. Protection starts off. Inspection reports the native layers before opacity and blending. Warnings and failures are advisory and do not change layer activation or prevent export. Check the classification visually. A low response inside the mask cannot establish that the mask is correct.

The detector uses the selected lunar boundary and native solar radius. Contour mode measures distance to the connected missing region. Ellipse and circle modes rasterize the chosen boundary. The stacking margin is already present in the input. No extra margin or feather is applied. The algorithm flags probable emission by colour and brightness. Mono lacks the colour information needed for chromosphere and prominence recognition.

All corona branches exclude core pixels from their input, statistics and alpha, including Multiply layers. Fainter contamination changes only the working luminance using the observed RGB differences. Original RGB, the base and original prominence presentation stay available. Reduced previews exclude footprints touching the native core. Narrow gaps can therefore show up only at native resolution.

Run the paired test with an unused output directory.

```sh
python scripts/validate_real_image.py input.fits report --ael-161 --prominences --inner-limit
```

The test writes a native classification preview, per-layer gate L results with and without protection, and gate D solar ring measurements for the protected layers. Gate D scans the full frame about five centres and runs only in the validation script.

On the 5414 × 2903 CoronaHDR RGB stack with a −2 px margin, the detector flagged 416 rim pixels, 4,432 chromosphere candidates, 2,379 prominence candidates and 1,167 possible bead pixels. It cleaned another 1,972 pixels. The white rim fit lacked support over 4°. The following measurements are in levels out of 255.

| Layer | Core detail off → on | Peak limb streak off → on | Protected solar ring check |
| --- | ---: | ---: | --- |
| NRGF | 23.6 → 0 | 19.9 → 18.7 | Warn |
| ACHF ISO 01 | 25.8 → 0 | 36.8 → 31.5 | Pass |
| ACHF ISO 04 | 26.3 → 0 | 40.0 → 49.2 | Pass |

Starts agreed within four pixels in 11 of 12 sectors. All protected layers still triggered streak warnings. These results support continued inspection, particularly for ISO 04. Independent stacks are needed to judge whether the retained fine detail is real.

### NRGF solar cutoff and ACHF edge sensitivity

The preceding measurements used a 1 R NRGF cutoff. New projects and filter resets now start at 0 R. The selected lunar boundary and optional emission protection determine support. A positive solar cutoff still restricts both fit and output. The original source and prominence layer are unchanged. No extra stacking margin is applied.

On the same RGB stack the change restored 5,040 supported NRGF pixels within 12 px of the protected boundary. All 22,067 supported pixels in that band matched AEL 1.6.1 at 16 bits when both operators used the same luminance and support. The protected peak residual fell from 18.75 to 3.47 levels out of 255. Gate L passed and the three layers agreed in all 12 sectors. Gate D still warned on NRGF rings further out. With protection off the peak fell from 19.9 to 4.6 and gate L still detected detail inside the emission core.

Both ISO layers matched upstream AEL on all 22,070 samples in the same band. To measure edge sensitivity independently of the visible limb, we ran AEL gate F on the protected native working luminance and support in the 1500 × 1500 crop starting at (2225, 910). Solar and lunar centres were translated into the crop separately. We grew the actual missing and protected region for the test only and compared raw ACHF detail against the original result. Values below are RMS changes 3–6 px outside the artificial edge divided by reference fine-detail RMS. The gate threshold is 0.5.

| Extra withheld width | ISO 04 Unbiased | ISO 04 Classic | ISO 01 Unbiased | ISO 01 Classic |
| --- | ---: | ---: | ---: | ---: |
| 80 px | 0.718 | 2.400 | 1.514 | 4.864 |
| 160 px | 0.327 | 1.710 | 1.025 | 6.025 |
| 240 px | 0.214 | 1.178 | 0.447 | 4.751 |

Unbiased reduced the error at every tested width. ISO 01 remained sensitive over a wider range. The experiment demonstrates a response to missing data. It cannot determine how much of the actual limb signal is solar structure. Keep Unbiased and inspect both layers before blending.

To separate the operator from display normalization, we measured the signed peak departure of the median native signal from a linear trend fitted over 12–40 px. The input, protected contour, unbiased operator and sigmas stayed fixed. Raw values are natural-log detail. Display values are levels out of 255 before opacity. Positive values indicate a bright band and negative values a dark band.

| Layer | Raw | Compatible rings | Revised | Bounded |
| --- | ---: | ---: | ---: | ---: |
| ISO 04 | +0.0292 at 3 px | +49.2 at 3 px | +29.4 at 3 px | +77.7 at 3 px (gain 3) |
| ISO 01 | −0.0237 at 1 px | +31.5 at 4 px | −23.3 at 1 px | −39.7 at 1 px (gain 2) |

ISO 04 already carries the bright arc before encoding. The dominant ISO 01 departure changes sign and location under ring normalization. Revised reduces the absolute display peak on this stack, but it changes the contrast of other detail too. The measurements do not establish an improvement in the underlying operator.
