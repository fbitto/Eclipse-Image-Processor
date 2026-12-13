# AEL 1.6.1 filter comparison

13 December 2026 · [upstream revision 13d946a4](https://github.com/PeterWar/Agentic-Eclipse-Library/tree/13d946a4) · macOS arm64

Run `PYTHONPATH=/path/to/Agentic-Eclipse-Library .venv/bin/python scripts/compare_ael.py` from the application root with an independent checkout of that revision. The script compares the application's native float layers with upstream `filterbank.make_filter` before quantization or blending. It prints common finite samples, finite-mask differences, mean absolute error and maximum absolute error in 0–1 layer units. Exact results below apply to these fixtures only.

## Implemented updates

The Expert NRGF selector now offers **Multi-anchor chain (AEL 1.6.1)**. It applies the upstream correction to both the radial profile and the spread. New projects and resets use Multi-anchor. Recipes with no selector retain Legacy.

Each isotropic ACHF card now offers **Edges: Unbiased (AEL 1.6.1)**. For the upstream display, select Compatible normalization, Follow filter normalization and the original sigma presets. Revised and Bounded still apply their own display curves. New projects and resets use Unbiased for both ISO cards. Older version 4 projects without edge settings load Classic even after using Unbiased. These choices enter the per-layer cache, saved project controls and export metadata. They require no new runtime packages.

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
