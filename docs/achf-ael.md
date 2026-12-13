# AEL ACHF variants

The bundled port in `core/ael_achf.py` copies/adapts Agentic Eclipse Library, with classic 1.4.1 (17029c9) and unbiased 1.6.1 (13d946a4) paths, by Pere Guerra Serra, under MIT. See [attribution](../ATTRIBUTIONS.md) and the [retained notice](third-party/AEL-MIT.txt). No installed AEL package is required at runtime.

## Edge treatment

In Expert mode each ISO card has its own **Edges** selector. New images and resets use Unbiased. Classic preserves existing recipes. Unbiased (AEL 1.6.1) chains inner annuli by shared angular cells and fits a quadratic Gaussian mean at incomplete neighborhoods. It requires more CPU time. Its radial profile takes precedence over Revised and Bounded profile choices. The display curve remains independently selectable. For upstream ring contrast use **Compatible** and **Follow filter normalization**. See [measurements and limitations](ael-parity-1.6.1.md).

## Operators

ISO 01 and ISO 04 use positive observed log-luminance. They remove a cubic-spline radial profile fitted to annular log-intensity medians in log radius, average five Gaussian high-pass residuals and apply outer Gaussian smoothing.

| Variant | Native Gaussian sigmas | Outer sigma | Initial inclusion / opacity |
| --- | --- | --- | --- |
| ISO 01 | 2, 4, 8, 16, 32 px | 3 px | Off / 10% |
| ISO 04 | 1, 2, 4, 8, 16 px | 1.5 px | On / 10% |
| Angular | 1° angular Gaussian | 4 px | On / 10% |

Angular subtracts an angular Gaussian in log-luminance on a linear polar grid, maps detail back with complete bilinear observed support, and smooths in Cartesian space. Polar rows are tiled. The AEL 1.3.5 encoding is `0.5 + 0.5*tanh((detail-level)/(2.5*spread))`. Level and MAD spread are measured in two-native-pixel annuli (at least 50 samples), smoothed over three annuli and interpolated continuously. Fewer than three populated annuli fall back to global encoding. The spread floor is 1e-5; NRGF keeps its global encoding. Observed-support Gaussian approximations follow upstream. Nonpositive samples do not enter the logarithm; missing data are not filled. Insufficient radial-profile support raises an explicit error.

## GUI and composition

All variants start from the shared working mono input, not a preceding enhancement or a tone-mapped image. Native-pixel widths scale down for fast preview; angular widths stay in degrees. Reduced annular statistics are approximate.

Each variant has a separate card with independent parameters, opacity and Active state. Basic shows ISO 04 and Angular; Standard and Expert also show ISO 01 and Adaptive. ISO 04 and Angular start active at internal strength 100 and opacity 10%. There are no per-variant Strength sliders. Adaptive is a separate application implementation, initially inactive at opacity 10%. An Angular 8 variant is not exposed.

Encoded AEL layers use Overlay unchanged by adaptive ACHF's Background Retention or the application's other neutral-detail normalizers. Export writes active variants only. Main TIFF and PSB share filter layers and the presented base; see [composition](layer-composition.md) and [PSB export](psb-export.md).

The numerical blend helper can return results in input units for developer use; the GUI uses encoded independent layers. Recipes retain variant, widths, target scale, spline diagnostics and display scale.

## Evidence and limits

Frozen AEL 1.3.5 fixtures cover ISO 01, ISO 04 and Angular, with finite-pixel agreement within absolute 1e-7. See [fixture provenance](../tests/fixtures/ael_achf_iso04.md). Tests also cover support contamination, nonpositive/sparse/constant inputs, geometry, scaling, inclusion, encoding and exported alpha. Earlier AEL 1.4.1 comparisons also match exactly on even and odd/off-center masked scenes. Current suite results and optional-support boundaries are in [validation](validation.md).

Partial radial coverage and the lunar boundary can bias the profile and produce bands. A protective geometry circle need not be a physical solar-radius measurement. These filters are visualization operators, not calibrated photometric products.
