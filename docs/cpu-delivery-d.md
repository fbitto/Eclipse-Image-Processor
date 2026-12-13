# Delivery D — CPU compatibility and code structure

13 December 2026 · macOS arm64 · Python 3.14

## Rendering decisions for version 4 recipes

**Revised continuous FNRGF** keeps cubic extrapolation beyond the first and last bin centers. Clamping introduced a large radial bias on a synthetic steep profile. The test samples 128 azimuths and uses a radial power law of −5 with a 1.5% seventh harmonic, four-pixel bins, order 3, 16 segments and no smoothing.

| Radius (pixels) | Median contrast with extrapolation | Median contrast with clamping |
| --- | ---: | ---: |
| 20–22 | 0.10374 | 0.95814 |
| 22–58 | −0.00428 | −0.00428 |
| 58–60 | 0.06992 | −0.81734 |

The interior matched sample for sample. The edge result applies to this profile. It does not establish optimal behavior for every eclipse image.

**MGN** keeps the configured band count in the divisor. At quarter scale the finest default sigma falls to 0.3125 pixels and receives zero weight. With the global contribution disabled, local contrast is 5/6 of the result obtained by removing that band. A sigma of exactly 0.5 pixels remains active. Renormalizing would change previews.

**Linear Light** retains the current CPU equation and layer encoding. A neutral value of 0.5 rounds to 32768 in unsigned 16-bit output. At full opacity the CPU adds one code to each of the 65,535 levels below white. White clips and zero opacity preserves every level.

In Photoshop 2027 (28.0, Mac), a 256 × 256 RGB TIFF contained every unsigned 16-bit code once per channel. A saved copy served as the control. A second TIFF filled with 32768 was duplicated over the ramp in Linear Light at 100%, flattened and saved. All 196,608 channel samples matched the control. Photoshop's own TIFF round trip shifted some input codes by one, so the control is essential. This test covers a uniform neutral layer at full opacity. Any correction for CPU parity should be versioned to preserve existing renders.

## Structure and verification

The GUI worker owns Qt signals, dispatch and cancellation. Export and headless rendering use `NumericalFilters` directly. The old explicit import of `FilterWorker` from `core.filters` remains available lazily. Typed settings cover MGN parameters and reset opacities. A missing gamma in a direct MGN parameter dictionary now defaults to 32 tenths. Legacy project migration stays separate from new-project defaults and the JSON version remains 4.

- The synthetic legacy v4 fixture passed restoration, save and reload before and after extraction. The test checks the parameter signature, inactive ACHF parent, input selector, normalization mode and custom MGN bands.
- Against Delivery C, all 20 real-image preview and full-resolution float32 compositions matched exactly. The GUI export matched at 2750 × 2084 in both the RGB uint16 TIFF and decoded RGB JPEG.
- A separate masked RGB case matched all 19 decoded TIFF arrays and 31 PSB channels, including the merged image.
- All 592 tests passed in 70.3 seconds. Run `python -m unittest discover -s tests -v` for the automated checks. The external Photoshop comparison and real-image comparisons were local checks. Windows was not tested.
