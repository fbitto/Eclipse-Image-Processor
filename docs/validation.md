# Validation and evidence boundaries

Each result below applies to the checkout and platform tested on that date.

The [v0.7.5 candidate record](roadmap/06-release-readiness.md#local-candidate-checks) separates clean-environment regression and source launch results from the outstanding GitHub builds and packaged tests.

The [29 December large-image matrix](roadmap/04-validation-results.md) covers ten real-master exports, project reopening, graded Photoshop and Affinity checks, the 10,242 × 7,169 writer fixture, earlier memory refusals and two complete synthetic exports at that size.

## Automated checks

From the project root with runtime dependencies installed:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

On Windows, set the environment variable in PowerShell or run with a desktop session.

## Photoshop 2027 and radial masks

On 29 December 2026, Adobe Photoshop 2027 (28.1.0, macOS) opened three EIP development-build PSBs from the same 5810 × 4587 RGB CoronaHDR master. All three opened as 16-bit RGB with 15 layers, including the hidden reference, black background, base, Color and edge layers. Photoshop reported the expected names, order, blend modes, byte-equivalent opacity, visibility and ten enabled user masks. Turning off the Tangential Detail mask changed pixels in every document. Restoring it before flattening forced Photoshop to recompose the image.

Absolute per-channel errors below compare Photoshop's recomposition with the matching EIP TIFF in levels out of 65,535. The embedded PSB composite matched the EIP TIFF exactly in every case.

| Processing | Output | Mean error | 99th percentile | Maximum | Pixels changed by disabling one mask |
| --- | --- | ---: | ---: | ---: | ---: |
| Full image | 5810 × 4587 | 1.399 | 5 | 30 | 19,566,062 |
| Process full image, then crop | 2048 × 1536 | 1.530 | 5 | 13 | 2,250,263 |
| Crop first | 2048 × 1536 | 1.534 | 5 | 12 | 1,911,568 |

Both crops began at (2144, 1718). The full-processing TIFF crop exactly matched the corresponding rectangle of the uncropped TIFF. Photoshop's own renders also matched their corresponding rectangles exactly with the Tangential Detail mask enabled and disabled. All 30 mask planes matched their native radial profiles, including the translated crop coordinates.

The crop-first native-resolution preview renderer produced exactly the EIP TIFF after RGB16 quantization. Changing all ten curves reused all ten calculated filters and took 0.56 s to recompose that crop. The original and reduced-memory crop-first paths produced identical TIFF samples and all 70 compressed PSB channels matched.

The test used the ten-filter [benchmark recipe](../scripts/benchmark_layers.py) at 0 EV without additional grading or prominences. In stack order, filter index `i` runs from 0 to 9. The four control points at 1, 2, 4 and 6 solar radii had weights `1 − .03i`, `.84 − .04i`, `.29 + .03i` and `.10 + .02i`. See [memory and timing results](performance-scheduling-results.md#ten-mask-export). This check covers the direct PSB route on one Mac. The TIFF layer loader, Windows, other Photoshop versions and other color settings need separate checks.

### Graded export with prominences

The same full-size master and ten profiles were exported with sky temperature −46, sky level 79%, corona temperature 22, RGB alignment and atmospheric gradient correction. Original prominences used +3 EV, 40% saturation, 1.25 contrast and 10 pixels of edge softness.

Photoshop 2027 on macOS reported 18 layers and 13 enabled masks, including the two Linear Light grades and the Normal prominence layer. Disabling the mask on **Prominences and chromosphere** changed 25,955,776 pixels. With the mask restored, the mean absolute channel error against the EIP TIFF was 1.789 levels out of 65,535, the 99th percentile was 6 and the maximum was 28. The embedded PSB composite matched the TIFF exactly. See the [memory comparison](performance-scheduling-results.md#color-grading-and-prominences).

### Large synthetic exports

Photoshop 2027 (28.1.0, macOS) opened both [10,242 × 7,169 PSBs](roadmap/04-validation-results.md#full-size-staged-exports) on 29 December 2026. Layer order, names, visibility, opacity, blend modes and enabled masks matched the exported records. Each stored RGB16 composite exactly matched the corresponding EIP TIFF. Differences below are absolute RGB16 channel errors after restoring the selected mask and letting Photoshop recompose.

| Stack | Layers / masks | Mask disabled | Pixels changed | Mean | 99th percentile | Maximum |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Plain | 15 / 10 | Tangential Detail | 70,140,189 | 1.545 | 5 | 14 |
| Graded | 18 / 13 | Prominences and chromosphere | 71,943,918 | 1.819 | 6 | 14 |

### Compact PSB option checks

On 29 December 2026 Photoshop 2027 (28.1.0) opened four 2059 × 1547 RGB16 crop-first exports from the [individual option comparison](performance-scheduling-results.md#compact-psb-options). The inventory matched the PSB records. Each had four enabled top-level masks. Disabling the prominence mask changed 2,957,305 pixels in each document. With the mask restored, the absolute differences from the main TIFF in RGB16 levels were as follows.

| Option | Top-level layers | Mean | 99th percentile | Maximum |
| --- | ---: | ---: | ---: | ---: |
| DSE | 10 | 0.465 | 1 | 3 |
| Licensed NXT 3.1 | 10 | 1.121 | 3 | 5 |
| TSE | 9 | 1.287 | 4 | 7 |
| Color Correction hidden | 10 | 1.273 | 4 | 6 |
| Color Correction visible | 10 | 369.029 | 2728 | 3591 |

All four stored composites matched the uncorrected TIFF exactly. In a separate duplicate-render check, Photoshop exposed a visible Normal group at 128/255 below prominences. From bottom to top it contained the base snapshot, Gradient Map, Color Balance and Hue/Saturation. All three native adjustments had enabled masks. Switching the group changed 2,955,047 pixels. The visible-group difference includes Photoshop's intentional color edits.

### Repeat the check on macOS

The [native probe](../scripts/research/check_photoshop_masks.jsx) runs on a test copy of a flat EIP PSB layer stack. It reads the canvas, layer order, blend modes, opacity, visibility and mask state from Photoshop, disables one visible layer mask, then restores it. Each state is flattened in a separate duplicate. The script closes only the test documents and restores the previous dialog setting. The two TIFFs are uncompressed RGB16. Allow at least 12 bytes per output pixel for the pair, plus Photoshop scratch space.

Use a fresh export with at least one visible nonuniform radial mask. Close the test PSB in Photoshop first. Set `base` to the absolute TIFF path without the `.tif` suffix. The example uses Photoshop 2027 and a clean output folder. Run from the repository root.

```bash
base="/path/to/test"
(
  set -C
  osascript - "$PWD/scripts/research/check_photoshop_masks.jsx" "$base" > "${base}_layers.tsv" <<'APPLESCRIPT'
on run argv
    set probe to read (POSIX file (item 1 of argv)) as «class utf8»
    set stem to item 2 of argv
    set paths to {stem & "_PS_layers.psb", stem & "_native.tif", stem & "_disabled.tif"}
    with timeout of 600 seconds
        tell application "Adobe Photoshop 2027" to do javascript probe with arguments paths
    end timeout
end run
APPLESCRIPT
) && .venv/bin/python scripts/research/compare_photoshop_masks.py "${base}.tif"
```

The [offline comparison](../scripts/research/compare_photoshop_masks.py) checks the Photoshop inventory against the PSB records and the exact stored composite against the original TIFF. It reports absolute RGB16 errors and the number of pixels changed by the mask toggle. A missing mask, unchanged control render or inventory mismatch fails the check. Rendering differences are reported without a universal pass threshold.

## Affinity 3.3.4 on macOS

**Compatible for the tested PSB and TIFF workflows.** On 29 December 2026, Affinity 3.3.4 (build 5118) opened direct PSB exports from the EIP development build as RGBA/16 with the built-in sRGB profile. The three eclipse cases used the same CoronaHDR master. Both crops used **Crop first** with NRGF, ACHF ISO 04 and Tangential Detail. The larger crop and the full image included the [two grades and original prominences](#graded-export-with-prominences).

| Test | Size | Layers | Masks | Mean error | 99th percentile | Maximum |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Affinity, basic crop | 2048 × 1536 | 8 | 3 | 0.393 | 1 | 3 |
| Affinity, graded crop | 4096 × 3072 | 11 | 6 | 0.398 | 1 | 3 |
| Affinity, full image | 5810 × 4587 | 18 | 13 | 0.641 | 2 | 6 |
| Photoshop 2027, same full recipe | 5810 × 4587 | 18 | 13 | 1.789 | 6 | 28 |
| Affinity, synthetic PSB over 2 GB | 7000 × 6400 | 6 | 4 | 0 | 0 | 0 |
| Affinity, standalone TIFF | 5810 × 4587 | 1 | 0 | 0 | 0 | 0 |

Errors are absolute differences from EIP’s main TIFF in channel levels out of 65,535. The embedded PSB composites matched the EIP TIFFs exactly. The full Affinity stack preserved layer names, order, visibility, displayed opacities and Normal, Multiply, Overlay, Color and Linear Light modes. The hidden scaled input stayed hidden. The lunar edge, prominences, faint streamers and background showed no visible new artifacts.

- **Mask editing.** Disabling only the Tangential Detail mask changed 2,266,135 pixels in the basic crop. Disabling only the prominence mask changed 12,354,944 pixels in the graded crop. The sky and corona masks could each be switched independently.
- **Native editing.** Saving the graded crop and full document as `.af` and reopening preserved all six and 13 child masks respectively. The NAFE mask was still independently editable after reopening. Both reopened documents rendered pixel for pixel like their initial Affinity imports.
- **Large files.** The 2,330,697,606-byte synthetic PSB opened in about 23 seconds. It had a black background, a visible opaque noise layer and four hidden noise layers with separate masks. All four masks survived import. The visible layer provides a known pixel reference for testing large-file decoding. The eclipse cases test blending.
- **Flattened fallback.** The standalone TIFF opened as a single Background layer in about four seconds. Its RGB16 pixels survived re-export exactly.

The full PSB measured 1,790,690,088 bytes. Its import took about 45 seconds including UI observation. Affinity process RSS sampled once per second peaked at 5035 MiB during that import and 5071 MiB during the synthetic import. These are whole-process readings on one 24 GiB Mac. EIP’s automatic memory check initially declined to generate the full fixture under the current system load. The isolated fixture generator used a fixed 7 GiB budget. Application defaults were unchanged.

The larger [10,242 × 7,169 PSBs](#large-synthetic-exports) still need Affinity verification. The connection to the desktop failed before import.

These results cover Affinity 3.3.4 on macOS only. Windows, other Affinity versions, optional Photoshop adjustment groups, JSX loading and re-exporting layers to Photoshop formats remain unverified.

Affinity 3.3.4 also opened the [DSE, licensed NXT and TSE crops](#compact-psb-option-checks) with 10, 10 and 9 ordinary layers respectively. The hidden scaled input remained hidden. Toggling DSE above the grades, NXT below them or the calibrated RGB Color layer changed the histogram and undo restored visibility. This follow-up checked imports and layer controls only. It did not repeat native save/reopen or compare flattened Affinity pixels for these options.

### Repeat the Affinity check

1. Open a fresh `_PS_layers.psb` directly. Check dimensions, profile and layer order. Export a baseline before changing any selection. With the Move tool active, an arrow key can shift a selected layer.
2. Choose **File → Export → TIFF RGB 16-bit**, whole document at original size, with **Save Affinity layers** off and the document ICC profile embedded. Use a new filename.
3. In **Layers**, expand the parent, switch only its **Mask** child off, export separately and restore it. Save a native copy with **Save As**, reopen it and repeat the baseline export. Expand the layers again to count the masks.
4. Compare decoded RGB16 arrays using [the per-channel histogram helper](../scripts/research/compare_photoshop_masks.py). Compare the baseline against EIP’s main TIFF for fidelity, against the disabled-mask export for editability and against the reopened render for native round-trip stability.

## Earlier source checks

### Source check, 27 December 2026

On macOS with Python 3.14 and Qt running offscreen, **93 focused tests passed** in 43.205 seconds. They covered project settings, source and export crops, session diagnostics, layer scheduling, PSB export and presentation. To repeat this subset from the project root on macOS or Linux, run

```bash
PYTHONPATH=tests QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest \
  test_project_settings test_export_crop test_source_crop test_diagnostics \
  test_layer_scheduler test_psb_export test_psb_presentation
```

The [version 5 crop example](settings.md#crop-and-sky-sample-coordinates) was also checked in both export modes. The export rectangle returned to its original image coordinates after the working frame was reduced and restored.

See [native scheduling measurements](performance-scheduling-results.md) for peak memory and timings, [merged RGB streaming](performance-scheduling-results.md#streaming-the-merged-rgb) for PSB comparisons and [source cropping](performance-scheduling-results.md#source-cropping) for preview checks. The focused run did not exercise Windows packaging or native Photoshop recomposition.

### Earlier checks, 2 November 2026

The 2 November P3 complete suite passed **394 tests** in 178.151 seconds on the local macOS development environment after current-AEL RHEF precision and immutable ICC-profile fixes. Two subsequent tooltip-only corrections passed 33 GUI interaction tests; the rebuilt macOS app passed its legacy-recipe/export smoke test. See [P3 package evidence](p3-release-validation-20261102.md). The AEL runtime self-test passed 124/124, zero skipped. See the [P0/P1 acceptance report](p0-p1-acceptance-20261102.md) for native and platform evidence.

## Real-image validation tool

Inspect the current options before running:

```bash
.venv/bin/python scripts/validate_real_image.py --help
```

For example, with a source file and an output directory that does not yet exist:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/validate_real_image.py /path/to/master.fits /path/to/new-validation-directory
```

The tool loads supported image input, exercises filters/combined output and writes validation artifacts to the requested output location. Use a separate output directory, keep source files unchanged and retain the generated measurements alongside exact settings and environment versions. Large native runs can take significant memory and time.

An earlier full real-data cleanup check, before the presented-TIFF contract, used a 5608 × 3744 RGB float32 FITS with 273,060 missing pixels. Native and reduced tests exercised eight filter families and combined output; the source-file hash remained unchanged. The GUI-produced RGB16 TIFF matched the expected un-stretched composition pixel for pixel. The native JPEG differed from its expected floating presentation by mean absolute error 1.9881 levels on an 8-bit scale, consistent with lossy storage. Layer export was disabled in that check: it supplies no current native PSB/Photoshop evidence.

In the earlier UI check, 56 focused tests passed for interactions, image painting and responsiveness. Offscreen synthetic captures of Disk overlay on/off confirmed the circle and cross toggle together, without numerical recomputation, and reset visible when loading an image. These captures do not substitute for testing every native desktop/display configuration.

## Historical and unperformed checks

Earlier native Photoshop 2026 tests are preserved in [PSB validation history](psb-validation-history.md) and the [colour-correction report](propuesta-color-atardecer-psb.md). Their measured layer/pixel results belong to those older exports. The 2 November Photoshop recomposition and physical exFAT checks are recorded in the [P0/P1 acceptance report](p0-p1-acceptance-20261102.md); older native results remain historical. The [Windows validation report](windows-validation-20261102.md) covers the 2 November build.

The [19 October filter report](filter-validation-20261019.md) and [21 October performance report](performance-optimization-20261021.md) retain historical datasets/timings. They are not benchmarks of the current full pipeline. No new performance benchmark, Windows/macOS package build, signing/notarization, external scientific-link check or native Photoshop run was performed for the documentation update.

## P1 layer values and real-image checks, 1 November 2026

Regressions cover operator NaNs and missing alpha, fade/confidence changing alpha only, RHEF ranks surviving encoding, post-encoding detail gain, zero-MAD thresholded detail, continuous radial-model targets excluded from statistics, retired-control recipe loading, RGBA layer-package values/alpha, and smoothing on a structure-free power-law corona. With radial smoothing 0 and 8 px, the synthetic 1.0–1.1 R median remains about −0.037; this measures the absence of the former smoothing bias, not exact reconstruction of a radial profile.

The supplied `nikon-lunar-margin-negative-trials/margin--2px/master.tiff` was checked read-only at 5608×3744 and preview 1500×1001 for NRGF, FNRGF, RHEF, MGN, WOW, tangential, Larson–Sekanina and all four ACHF variants. Geometry/filter settings came from its companion JSON; no saved sky correction was reapplied. Source SHA-256 remained `39f1544b4e7485f05e91b08282b74f0cdb48fde8c0810be781b3b5192dbf7ac1`. All 226,939 missing pixels retained zero layer alpha. There were no exact zeros; 40 RGB pixels contained a negative channel, while the derived mono intensity remained positive (403.1264–2,632,430.75), so this image does not test nonpositive mono operator support.

Encoded preview/native RMSE on common near-opaque support was 2.36% NRGF, 7.84% FNRGF, 2.72% RHEF, 8.49% MGN, 6.98% WOW, 9.27% tangential, 21.60% adaptive ACHF, 3.75% ISO 01, 4.73% ISO 04 and 3.54% angular ACHF. These are fractions of the 0–1 layer range, not scientific acceptance thresholds. Larson–Sekanina's 0.01% accompanies a nearly neutral layer and does not establish useful HDR contrast. Native verification remains necessary, especially for adaptive ACHF. WOW/ISO 04 show strong grain at the saved settings. No full-size Photoshop recomposition/export or astrophysical ground-truth validation was performed for this case.

At that P1 checkpoint, item 33 was addressed only for continuous FNRGF/RHEF. The subsequent follow-up separated statistics/output targets for NRGF, compatible radial modes and local operators, and added optional AEL separation with compatibility defaults preserved. Broader native-image acceptance of the optional mode remains pending. See [layer conventions](layer-composition.md#layer-values-and-support-issue-3-p1).

## Presented export follow-up

The supplied margin--2px TIFF completed native/preview checks for all eight families and combined output with the current pipeline. The actual asynchronous GUI export produced RGB16 at 5608×3744 matching the expected PSB presentation pixel for pixel; the JPEG mean absolute error was 1.8908 eight-bit levels. The separate float32 RGB and validity products matched the source data exactly (missing pixels stored as zero), and the original SHA-256 stayed unchanged. TIFF/JPEG embedded RGB profiles were checked. Outputs were kept outside Git. This run used a direct image load and current application defaults, not a replay of the old background-fit JSON.

Synthetic PSB tests confirm TIFF/merged-PSB byte equality and profiles; no native Photoshop recomposition is claimed. Optional log Larson–Sekanina was also measured on the native source with unchanged checksum and masks. Its increased display amplitude does not establish improved astrophysical SNR.

## Follow-up native-image check — 1 November 2026

The supplied 3744×5608 RGB float32 margin--2px TIFF passed all eight filter-family cases, their combined case and asynchronous GUI export. Main output was RGB uint16 and exactly matched the expected presented pixels; JPEG mean absolute error was 1.89 levels. Float32 RGB working sources and VALID exactly preserved original measured pixels and missing support. Source SHA-256 remained unchanged. No background recipe was silently reapplied.

The installed current AEL 1.4.1 runtime passed 124/124 self-tests, with no skips. Compatibility and opt-in support paths have same-mask parity tests; experimental support separation remains off by default. Real-image filter composition is an operational check, not proof of astrophysical detail recovery or fast-preview equivalence.

Local artifacts: `/tmp/eclipse-follow-up-real-20261101/`; full-suite log: `/tmp/eclipse-final-suite.log`. These private/generated products are outside Git.

## P0/P1 follow-up, 2 November 2026

See the [acceptance report](p0-p1-acceptance-20261102.md) for current AEL parity, native Photoshop differences, physical exFAT exports, two native-image support/log-mode comparisons and remaining limits.

## P2 native performance follow-up

[Native adaptive ACHF and Cocoa responsiveness checks](p2-native-performance-20261102.md) completed on 2 November: default/doubled-radius layers 10.48/35.76 seconds, maximum-setting cancellation latency 71 ms, latest-geometry queue completion and inactive-edit preservation. These measurements did not change application code or defaults.
