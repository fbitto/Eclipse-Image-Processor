# L6 radial quality measurements

30 December 2026 · [Brief](roadmap/long-term/06-radial-curves.md) · [Earlier study](radial-strength-study.md)

## Opacity baseline

Run the following from the root with the development environment. Supply the two local 5810 × 4587 reference companions in order or omit both for synthetic only. Each run needs a fresh output directory. The CSV and 16-bit PNG contact sheets contain private image data and stay outside Git.

```sh
python -B scripts/research/study_radial_opacity.py
python -B scripts/research/study_radial_contrast.py artifacts/l6-opacity "$MASTER_A" "$MASTER_B"
```

At 399abe8 with local L2 changes, measured each encoded layer separately at 40% over the same display luminance, before RGB and grading. A and B are related HDR reductions of the same eclipse. Crop first at (2144, 1718), 2048 × 1536 native samples, local solar circles (1023.488, 768.850, 273.638) and (1023.564, 806.609, 272.464). Revised normalization, benchmark recipe plus adaptive ACHF, Larson–Sekanina, continuous FNRGF and native WOW. Eight guided scales on real images, five on 512² synthetic scenes to keep supported noise samples. Strong profile at 1, 1.3, 2, 4 and 6 solar radii with weights 20, 60, 100, 75 and 30%.

- Shift is the signed change from uniform in percentage points of display range at 1.05–1.25 R. Band is peak-to-trough change of annular means in 0.02 R bins over 1.05–2.70 R. It includes broad intentional gradients. It cannot alone identify a spurious ring.
- Detail is inner RMS after subtracting a two-pixel Gaussian. Noise gain compares the RMS difference of two independent Poisson plus read-noise renders to their base difference. Ray gain measures projection onto the injected 91-cycle angular signal relative to the base. Both include the base. Values above one mean amplification.
- Halo is maximum overshoot beyond the 25–65% input step within four pixels of 1.3 R. A global brightness change can contribute. Check against uniform. CSV includes support, clipping, flat and smooth-gradient controls and full precision. Zero support means a bypass.

| Layer | Shift A | Shift B | Band A | Detail A uniform → opacity | Noise gain | Ray gain | Halo uniform → opacity |
|---|---:|---:|---:|---:|---:|---:|---:|
| NRGF | 7.036 | 6.968 | 9.416 | 0.130 → 0.086 | 1.428 | 1.388 | 0.000 → 0.000 |
| FNRGF legacy | 12.558 | 14.452 | 15.958 | 0.907 → 0.292 | 1.339 | 1.250 | 0.000 → 0.000 |
| FNRGF continuous | 8.473 | 8.185 | 12.471 | 0.385 → 0.156 | 1.376 | 1.361 | 0.000 → 0.000 |
| RHEF | 0.294 | 0.193 | 0.688 | 0.190 → 0.111 | 1.713 | 1.595 | 11.990 → 7.194 |
| MGN | -0.950 | -1.162 | 3.669 | 2.126 → 0.933 | 1.428 | 1.375 | 14.000 → 8.400 |
| Adaptive ACHF | -0.000 | -0.000 | 0.000 | 0.072 → 0.072 | 1.000 | 1.000 | 0.001 → 0.001 |
| ISO 01 | 0.552 | 0.404 | 1.034 | 0.307 → 0.117 | 0.977 | 0.973 | 3.653 → 2.305 |
| ISO 04 | 0.220 | 0.112 | 0.490 | 0.344 → 0.147 | 1.047 | 1.083 | 10.941 → 6.372 |
| Angular 4 | 0.007 | 0.005 | 0.023 | 0.150 → 0.086 | 1.001 | 1.001 | 0.221 → 0.130 |
| WOW guided | -0.021 | -0.010 | 0.529 | 2.877 → 1.179 | 1.521 | 1.697 | 13.999 → 8.391 |
| WOW native | -5.120 | -5.209 | 8.129 | 1.857 → 0.844 | 1.280 | 1.329 | 14.000 → 8.400 |
| NAFE | -2.022 | -2.193 | 5.441 | 0.196 → 0.119 | 1.031 | 1.030 | 6.068 → 3.638 |
| Tangential | 0.016 | -0.015 | 0.098 | 0.336 → 0.114 | 1.929 | 2.381 | 14.000 → 8.400 |
| Larson–Sekanina | 0.008 | 0.000 | 0.081 | 0.261 → 0.099 | 1.353 | 1.310 | 14.000 → 8.400 |

**Multiply** darkens even with a gray layer. On a flat 0.4 base with full coverage and sample 0.5 the two endpoint weights 0.2 and 1 give 0.384 and 0.320. Actual constant NRGF and legacy FNRGF have no inner support here. On the smooth gradient legacy FNRGF shows 15.46 pp of radial change. In native east-limb strips its narrow concentric pattern is already present before masking. Reducing opacity fades it and brightens the inner corona.

**Overlay** gives 0.4 at both weights in that flat blend probe. Real layers can have a substantial mean offset. Native WOW, MGN and NAFE visibly change brightness. Both WOW modes and MGN show grain at this stress opacity. ISO 01 softens the streamer, while adaptive and angular changes are subtle.

**Linear Light** also gives 0.4 on the flat blend probe. Clipping precedes opacity. In A, 0.0058% of Larson–Sekanina mixed samples exceed gamut before opacity. The final inner-to-2.7 R composite clips 0% for all tested layers in A. The step test exposes strong shoulders even where real changes look small.

The graph and mask use the same guarded PCHIP. Checked a two-point 0.001 R rise, endpoints, flat extrapolation, fractional center, independent lunar support, rounded preview axes, translated and trimmed masks, native PSB channels and bypass. A subpixel rise can still look abrupt. Interpolation does not add spatial resolution.

## Contrast experiment

Repeat the study with a new directory and `--experiment`. Each of 112 layer/scene pairs has six renders in index.html. They show uniform, opacity, gray contrast, both, annular contrast and annular contrast with opacity from left to right. Scroll horizontally at native size. Combination tests intentionally use the same stress curve for both knobs.

With encoded sample S, strength 100%, weight c, the gray sample is round16(0.5 + c(S − 0.5)). Contrast acts before blending. Opacity multiplies coverage separately. Multiply returns B(1 − a + aS) where a includes opacity and support. White has no effect, so zero contrast preserves the gray attenuation. It does **not** disable a layer. Existing global strength g maps samples to 1 + g(S − 1), so the corresponding midpoint is 1 − g/2. With zero strength it stays white.

### Export decision

The user selected option 1 on 30 December 2026. [Using the controls](processing.md#radial-contrast).

A single user mask controls layer opacity. With a 0.5 Multiply layer, different contrast weights all give the same gray, but reducing opacity brightens it. A single mask therefore cannot represent both controls independently.

1. **Keep the current stack.** Encode the contrast-adjusted 16-bit samples into the filter layer in PSB and layered TIFF. Keep the existing independent opacity mask, coverage, layer order, opacity and blend modes. Retain the original numerical results in EIP and the independent curve in the project. Changing contrast after export requires re-export from EIP. No extra editor mask or full source duplicate is required.
2. **Prototype isolated groups.** Investigate original samples over a midpoint fill with a contrast mask inside a Multiply group and opacity mask outside. Fractional coverage, group blending, native rounding, TIFF loader, PSB reader/writer, extra planes, admission estimates and editor round-trips need separate validation. Cross-editor fidelity is uncertain.
3. **Defer shipping.** Retain today's opacity masks and leave contrast in the research tool.

### Results and recommendation

All 224 baseline metric rows repeated exactly in the 672-render comparison. All native samples in each set decoded as 16-bit grayscale. Across both native crops final clipping was 0% over the measured region. A and B shifts below use identical masks and opacity. Noise and ray gains include the unchanged base.

| Layer | Opacity shift A / B | Gray shift A / B | Gray band A / B | Both shift A / B | Noise uniform → gray | Ray uniform → gray |
|---|---:|---:|---:|---:|---:|---:|
| NRGF | +7.04 / +6.97 | −0.61 / −0.76 | 0.95 / 1.26 | +6.81 / +6.71 | 2.16 → 1.31 | 2.04 → 1.26 |
| FNRGF legacy | +12.56 / +14.45 | +4.91 / +6.73 | 6.55 / 8.94 | +14.36 / +16.86 | 1.91 → 1.22 | 1.67 → 1.12 |
| FNRGF continuous | +8.47 / +8.19 | +0.83 / +0.46 | 2.26 / 1.65 | +8.72 / +8.31 | 2.00 → 1.25 | 1.96 → 1.23 |

**Recommend optional gray-centered contrast for NRGF and both FNRGF modes only.** It reduced inner absolute brightness drift relative to opacity on both crops. It cannot guarantee photometric fidelity. On A the local RMS fell to 0.078, 0.289 and 0.151 pp respectively. The visual strips show weaker narrow rays and grain along with the reduced inner brightening. Real detail can be lost. Legacy FNRGF retains visible rings. The gray curve reduces the smooth-gradient band from 15.46 to 4.91 pp there. Applying both curves can increase the drift. Start with uniform opacity and inspect at 1:1.

- Overlay is affine in the sample with 0.5 neutral. Gray modulation duplicates opacity within at most 0.2 of a 16-bit output level at 40% opacity before final rounding. This applies to every ACHF variant, RHEF, MGN, both WOW modes, Tangential and NAFE. Each keeps its own existing opacity control.
- Linear Light only differs at gamut clipping aside from quantization. The step shoulder grew from 8.40 to 14.00 pp versus opacity. A flat 0.4 test also exposed an existing Larson–Sekanina issue. The input span is zero and the linear encoding scales interpolation residuals as small as 1.67e−16 to visible grain (uniform RMS 6.87 pp). Preserve baseline parity here. Investigate separately before changing that encoding.
- A single support-weighted layer mean still left legacy shifts of +4.24 and +5.63 pp and worsened continuous B to +0.66. It changes with crop content. The annular alternative linearly distributes each supported sample to adjacent 0.02 R bins and interpolates their means. It reduced legacy shifts to −0.08 and +0.06 pp and helped native WOW and NAFE. But an isolated white arc in a gray layer produced **+0.456 pp on the opposite side** of a flat 0.4 base versus 0.00012 pp for gray. Reject that transfer of structure across position angles. The measurements are display diagnostics and cannot establish astrophysical signal recovery.

## Validation

Tested on macOS 27.3.1, Apple Silicon M4, ten cores, 24 GiB, Python 3.14.11, NumPy 2.5.4 and SciPy 1.18.1 with the uncommitted L2 changes. These results cover the development build.

### Preview and editing

The real RGB crop loaded into the offscreen Qt app with NRGF and FNRGF enabled. Changed the NRGF curve, displayed the mask and pasted the curve into FNRGF. The 1500 × 1125 fast RGB preview differed from the reduced native presentation by 0.008024 RMS on a unit scale. Native RGB captured before display reduction and quantized to 16 bits matched all 9,437,184 exported TIFF channel samples. A native render remains important for judging filament visibility.

The graph uses the spline derivatives directly. Qt's grayscale mask preview uses sampled gradient stops. On a 2048 × 1536 1:1 offscreen canvas excluding the colored guide, the mean deviation from the native mask was 0.32 of 255 and the 99th percentile was 1.61. A 0–100% rise across 0.001 R (0.27 px) gave 162 pixels with error over two levels and a worst error near 255. Inspect the actual composition. The overlay never supplies export samples.

Tests cover fractional centers, unequal horizontal and vertical preview ratios, crop-first and full-then-trim alignment, a staged source plane, cancellation and reuse, uniform bypass, independent opacity, strength, variant selection, drag, copy/paste, cancel, reset, undo/redo, A/B, old presets and recovery. As with opacity, one accepted dialog records one undo transaction, including all its gestures. No new project version or dependencies.

### Real exports

Two active Multiply layers at 40% with separate opacity masks through (1, 0.75), (1.8, 1), (4, 0.2) on crop A. The disabled contrast profiles reproduced the pre-change main TIFF (pixel SHA-256 `9fe7ac0ba76e383ff7e42abdc15fbf07276cb44932209a96f6be01d9427a4cc7`), decoded JPEG and all PSB channels. With both contrast curves active, all six Multiply RGB planes matched an independent full-array calculation from the pre-change PSB and all other channels matched byte for byte. The originals retained their hashes. Separate regression cases compare layered TIFF samples with PSB, including the disk-backed route.

Photoshop 2027 (28.1.0) [native probe](validation.md#repeat-the-check-on-macos) verified seven layers, two visible editable masks, order, blend modes, visibility and opacities. Toggling FNRGF changed 2,876,208 pixels. After restoring, the mean, 99th percentile and maximum differences from EIP were 0.814, 3 and 5 RGB16 levels. The stored merged image was exact. Affinity is assumed compatible at the user's request. No L6 Affinity comparison is claimed.

### Large master and memory

```sh
python -B scripts/validate_large_export.py /path/to/new-folder --graded --normalization compatible --crop-first 3380 1977 4096 3072 --contrast
```

Omit `--contrast` for the control. Both use the same seeded 10,242 × 7,169 RGB master, ten opacity masks, neutral grades and prominences. Automatic admission and worker limits remained active. Both used six NAFE level workers alongside ISO 01. Main RGB16, preview JPEG, float sources, validity, prominence outputs, 18 PSB layers and 13 masks passed verification. Of 85 PSB channels, the six Multiply color channels matched independently transformed control samples. The six downstream sky and corona grade color channels changed as expected. The other 73 channels matched byte for byte, including the masks. The two exports released all pins and reservations.

| Crop first | Peak RSS MiB | Reserved MiB | Tracked plus reserved MiB | PSB bytes |
|---|---:|---:|---:|---:|
| Original control | 5539.58 | 3475.95 | 4792.35 | 947,289,276 |
| Contrast on | 5574.34 | 3475.95 | 4792.35 | 945,503,654 |
| Contrast on, additional 2 GiB ceiling | 4032.03 | 1960.61 | 3224.40 | 945,503,654 |

These are separate 50 ms process samples. The +34.76 MiB automatic peak difference includes variation in filter execution and sampling. It does not isolate the cost of the new code. No new retained full-resolution buffer or mask channel is needed. A warmed single contrast reader over a 4096-wide uint16 plane peaked at **2.66 MiB** traced allocations for a 64-row composition read and **6.16 MiB** for a 512-row codec read, including the 0.5 and 4 MiB output blocks. At width 10,242, corresponding peaks were 2.56 and 6.06 MiB. These are per-reader tracemalloc peaks on synthetic array views. Concurrent workers and native allocations can add to them. Interpolation evaluates up to 65,536 samples per block at these widths.

The pressure replay used the same Mac with a diagnostic limit of 2 GiB above the loaded image, preview and validity storage. Live admission stayed on. It staged 480 MiB of filter pairs and started NAFE alone with four level workers. All 85 compressed channels and the TIFF, JPEG, source, validity and prominence samples matched the automatic contrast run. Both TIFF pixel hashes were `3fc56699bfa6637caf6cb7acb71587079df9198284d0f195841b52f4e22324c0`. No pins, reservations or temporary plane directories remained.

### Windows and macOS simulations

Replayed the crop forecast with ten CPU threads, 17 bytes per loaded source pixel, both installed-memory API paths, 16, 32 and 64 GiB installed, and four OS-available values after loading. The 24 scenarios had identical admission, staging and first-dispatch forecasts with and without contrast. The simulated first tasks below apply only if admitted.

| Available after load | Estimated workspace | Outcome at all three capacities and both OS paths |
|---|---:|---|
| 1 GiB | 1.65 GiB minimum | Short by about 770 MiB. Refuse before dispatch. |
| 2 GiB | 1.72 GiB | Stage 480 MiB. Start NAFE alone with three levels. |
| 9 GiB or installed minus 2 GiB | 3.80 GiB | Start six NAFE levels alongside ISO 01. No staging. |

Two GiB available to the OS yields 1.8 GiB under the 90% policy, less than the diagnostic 2 GiB allowance. These are predictions. Windows, actual 16/32/64 GiB computers and unrelated eclipse datasets remain unmeasured.

### Regression

With `PYTHONPATH=.:tests` and `QT_QPA_PLATFORM=offscreen`, `python -B -m unittest discover -s tests -v` passed 839 tests and exited successfully after Qt cleanup. No release, build or dependency changes.
