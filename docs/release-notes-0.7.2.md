# Eclipse Image Processor v0.7.2

**Release · 13 December 2026** · [Previous release](release-notes-0.7.1.md) · [User guide](../README.md)

This release changes how Eclipse Image Processor handles incomplete rings, blends layers and grades RGB images. **Keep a copy of your previous render before reopening a project.** Version 4 settings still load, but the same settings can produce a different image.

## Major changes

- **New AEL 1.6.1 defaults.** NRGF now uses every complete ring as an anchor and interpolates corrections across gaps. ACHF ISO 01 and ISO 04 use shared angles near the limb and quadratic fits at data edges. These changes reduce the influence of missing samples on local contrast. Unbiased ACHF costs more CPU time, especially ISO 01. Expert mode retains the earlier algorithms. [Comparison and timings](ael-parity-1.6.1.md)
- **Revised layer order.** ACHF now blends before WOW, and NAFE follows WOW. From the bottom up, the filter stack is NRGF, FNRGF, RHEF, MGN, ACHF, WOW, NAFE, Tangential and Larson–Sekanina. Each filter still reads the same working input. Changing the blend order can change the composite even with identical layer pixels. [Layer composition](layer-composition.md)
- **Neutral color grade for RGB.** Separate corona temperature, sky temperature and sky level controls replace the previous calibration, warmth and green-reduction controls. The grade starts enabled for RGB. Review the sky samples in Background Gradient, even when gradient equalization is off. Editable exports separate the sky and corona grades.
- **Dark Structure Enhancement.** Standard and Expert can darken detail below a locally smoothed background. Start at zero and inspect the limb and sky at 100% before increasing the amount. The effect can amplify noise. [Controls and credits](../README.md#dark-structure-enhancement-dse)
- **Memory-aware CPU processing and safer exports.** Preview, cache and export jobs share an estimated image-memory budget. The app can reduce parallel work when memory is tight. Half-resolution preparation and export copying run outside the GUI thread. Exports stage companion files together, reuse matching layers and roll back ordinary publication failures. [Memory policy](cpu-delivery-b.md) · [Preview and export checks](cpu-delivery-c.md)

## Minor changes and fixes

- Continuous FNRGF leaves unsupported zero-spread rings transparent. Tangential preserves small signed differences and applies its taper and gain once. Cached presentations account for validity-mask changes.
- **Reset Filter Settings** restores the current control level’s defaults after confirmation. **Copy** copies the full status message and **Log** opens the timestamped session history. Tooltips now explain the AEL choices and track status changes.
- Background sampling starts at three reference radii with five grid positions per axis. The neutral grade can retry a denser grid without overwriting saved points.
- The [README](../README.md) includes updated screenshots, matched before-and-after views and an illustrated PSB stack. The macOS builder checks the app signature before packaging and verifies the staged copy.

## Upgrading from v0.7.1

1. Keep the original image, settings JSON and a reference TIFF together. Open the JSON with **Open Image / Settings**. The settings schema remains at version 4.
2. Check NRGF and both ISO cards in Expert. Saved algorithm choices take precedence. Missing selectors restore Legacy NRGF and Classic ACHF edges. New projects and filter resets use the new AEL algorithms. To try them on an existing project, change the selectors individually to preserve your other adjustments.
3. Review RGB color and layer balance at 100%. The loader ignores retired color controls. Recreate the desired appearance with Neutral color grade, then save a separate JSON. Keep v0.7.1 available if you need to reproduce its rendering.

## Validation and limits

The new NRGF and both isotropic ACHF modes matched AEL 1.6.1 pixel for pixel on one 2750 × 2084 eclipse TIFF with matching masks and display settings. These checks cover individual layers. They do not establish equivalence between the full workflows. Reduced previews remain approximate. [Compatibility checks](cpu-delivery-d.md)

- **Automated checks.** All 601 tests passed in 73.439 seconds on macOS arm64 with Python 3.14 and offscreen Qt, including generated macOS and Windows version metadata.
- **Mac package.** The Apple silicon app and its staged copy passed strict ad-hoc signature verification. Both bundle version fields read 0.7.2. The DMG passed integrity verification. The packaged executable stayed running during an eight-second offscreen startup check. The app has no Developer ID signature or Apple notarization.
- **Remaining checks.** Full interactive image processing and export in the packaged app, a Windows build and Linux desktop testing remain unverified for this release.
