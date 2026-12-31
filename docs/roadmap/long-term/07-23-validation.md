# L7.23 · Validation and release preparation

[Parent](07-lunar-limb-protection.md)

## Acceptance

Require unchanged baseline RGB16 and masks, native preview within one display level of the corresponding TIFF, accurate JPEG dimensions, editable PSB layer data and matching companion sources. Check both crops, cache, cancellation, automatic admission, measured allocations, history, comparison, presets, projects and recovery. Run all eligible tests except the six simulated memory cases. No Affinity checks or publication.

## Outcome · 31 December 2026

**Development checks passed on a physical 24 GiB Mac.** Keep the existing processing, controls and presets. No candidate satisfied all of the photographic and numerical criteria. This result leaves visible residuals. No package was built or released.

- [L7.20](07-20-rhef.md) isolated an upper-rank jump. Guarded overlap reduced the local Canon step from 1.124 to .453 display points, but the largest step moved and injected-knot gradient error rose 6.83% against a 2% limit.
- [L7.21](07-21-normalization.md) bounded the residual at fixed mask coordinates. On Nikon the measured p99 step was 11.5184 display points. Even optimally chosen layer codes must leave at least 11.5177 points at fixed opacity. The measured base already has a large step. More regularization modestly improved repeatability, with little change to the band.
- [L7.22](07-22-photography.md) separated the effects of grade clipping, granular detail, observed black edges and missing input from solar-ring artifacts. A later fade transferred a circular contrast change into the sky. A fixed outer fade, new grade or stronger detail preset would be premature.

The [visual gallery](../../../artifacts/l722/index.html) and logs linked here require the private local study files. The [troubleshooting guide](../../processing.md#checking-a-remaining-limb-artifact) and [v0.7.6 release notes](../../release-notes-0.7.6.md) summarize the results without requiring those files.

## Regression and compatibility

[902 tests passed](../../../artifacts/l723/tests.log) with Python 3.14 and offscreen Qt. The [local runner](../../../artifacts/l713-20261230/regression.py) discovered 908 and excluded the six simulated memory fixtures listed at the start of the log. The eligible suite covers history, Undo/Redo, per-document A/B, preset portability, older projects, recovery and cancellation coverage. The [two new tests](../../../tests/test_radial_stability.py) check histogram experiment isolation, unchanged support and the composite lower bound. Both passed again after research command-line validation changes.

The experiments run in separate processes. The temporary rank substitution touches a module global within that process. Keep it out of the application and concurrent production work. No new runtime buffers, project fields, dependencies, cache keys, filter defaults, AEL changes or export encodings. Original and Natural with Fine tones off matched the pre-L7.19 foreground and masks exactly across five settings on four cameras. The 16 archived operators per camera matched the L7.15 numerical and alpha planes. With Fine tones on, selected pixels matched the reference curve and the mask stayed identical.

## Native preview and editable outputs

- Loaded native Nikon, Canon, Sony and EcMov RGB study crops of 1024², 1030², 1216² and 1416² pixels with archived coverage and solar geometry. Exercised both presets, Natural with Fine tones at 65% and 85%, comparison buttons, diagnostics and the native unwrapped inspector at 100%, 200% and 400%. Checked the native rectangular views against the canvas. Original RGB remained unchanged. [GUI replay](../../../artifacts/l722/verify.py)
- Exported each whole crop and both Crop first and Process full image on the two primary fields. The latter two used origin (31, 35) and dimensions 959 × 951 or 965 × 957. Process full image matched the corresponding rectangle of the whole result exactly. Crop first recalculates statistics on a different population. Compare each mode to its own baseline.
- All 16 composite TIFFs were RGB16. The two layer delivery paths produced identical composites per mode. For the four whole crops, native preview vs TIFF converted to 8 bits had median and p99 absolute difference zero, maximum one channel level. All 96 TIFF comparisons against the L7.19 archive matched pixel for pixel, including composites, standalone prominence images, masks, float source channels and validity maps. Decoded the JPEG companions and verified their dimensions. The [independent PSB check](../../../artifacts/l723/channels.py) decoded FNRGF, RHEF and prominence channels in eight PSBs with psd-tools. RGB, filter transparency and editable masks matched the corresponding TIFF layers exactly. No inference about native editor recomposition.
- At half resolution on the two primary crops, Smooth start differed from the reduced native mono result near the limb by .040/.021 points median, .674/.557 p99 and 3.27/9.38 maximum. Soft lunar limb gave .058/.032 median and 2.179/1.285 p99. Downsampling changes annular support and filter fits. Use the native view to judge a narrow line. [Reduced-grid check](../../../artifacts/l723/reduced.log)

## Memory, cache and cleanup

| Master | Native field peak RSS, GiB | Concurrent filter limit observed | Cached Soft / Smooth peak, MiB |
| --- | ---: | ---: | ---: |
| Nikon | 5.08 | 2 | 69.73 / 69.73 |
| Canon | 5.81 | 1 | 70.91 / 65.67 |
| Sony | 6.60 | 2 | 89.05 / 91.23 |
| EcMov | 6.54 | 1 | 113.64 / 118.67 |

RSS is the macOS process high-water mark including loading and generating both full-field proofs. Cached figures are traced allocation peaks on the smaller native study crops, sensitive to overlapping worker lifetimes. They cannot be added to RSS. Automatic admission was active. Blocking numerical recalculation still allowed the cached render. Cancelling during radial mask application released pins and reservations, then a retry reproduced the original composite exactly. Separate [prominence tests](../../../artifacts/l723/memory.log) checked cancellation and collection of foreground, masks and coordinate arrays on all four crops and the large synthetic crop.

The [73 MP synthetic rerun](../../../artifacts/l723/large.log) used Crop first at (3380, 1977), 4096 × 3072, ten filters, grade, radial contrast, 2.5 px transition and Natural without Fine tones. Sampled process peak was 5.14 GiB and peak reservation 3.39 GiB. Final pins and reservations were zero. Verified the RGB16 TIFF, JPEG, PSB composite and profile, 18 layers and 13 masks. The decoded TIFF SHA-256 matched L7.16 exactly, `8e89e5787485af645546ac8ad92a8bf81557b1f96c66bdcc4714f0f14d864e39`.

## Readiness and outstanding work

This evidence supports the existing development behavior on this Mac. Prioritize independently registered short exposures, measured blur and repeat observations of the faint outer corona before deciding that a residual is expendable. Separate unavoidable base contrast from filter-induced variation in future onset criteria. Check the grade before increasing prominence feathering. Preserve missing observations and distinguish them from conservative statistical exclusions.

Windows hardware, platform packaging, a real 73 MP master and native Photoshop reopening remain unverified in this pass. No Affinity checks or simulated RAM scenarios. No change to release status.
