# Eclipse Image Processor v0.7.4

## Downloads

GitHub Actions builds both packages. Choose the file for your platform under **Assets** on the [v0.7.4 release page](https://github.com/fbitto/Eclipse-Image-Processor/releases/tag/v0.7.4).

- **macOS on Apple Silicon** — Open `Eclipse-Image-Processor-0.7.4-macOS-arm64.dmg` and drag Eclipse Image Processor into Applications. The app is ad-hoc signed and has no Apple notarization.
- **Windows x64** — Run `Eclipse_Image_Processor.exe`. This unsigned executable includes its dependencies and may take a moment to unpack at startup.

## Working with large images

- **Choose a working area before processing.** Use **Prepare Image** to crop or open the full image. **Edit Source Crop** keeps the filtered view while you drag and calculates a reduced preview when you pause. The decoded original stays in RAM so you can restore it at any time.
- **Crop for export** lets you trim the rendered image or calculate filters only on the selection. Processing the full working image preserves its rendering. Cropping first can save memory and change contrast, color and edge detail.
- **Memory and speed** — EIP schedules compatible filters together as memory permits. NAFE can use up to eight parallel levels on large images. RHEF and RGB presentation share work across CPU cores. The PSB writer streams the merged image and checks the staged file before publishing the export.
- **Session log** — Review per-filter timings, memory, CPU load, disk space, scheduling decisions and errors. Long jobs report every 15 seconds. Use **Copy All** or **Save Log…** before quitting to retain the details.

## Other changes

- Expert mode offers optional NoiseXTerminator passes before enhancement and after RGB reconstruction. Both start off and require a separate RC-Astro installation, model and license.
- Updated tooltips explain controls and units. Sliders stop tracking the pointer after a missed mouse release.

## Opening projects

EIP continues to use settings JSON version 5. Keep the original master and matching CoronaHDR metadata. Saved projects can now include both crops and a paused export selection. Save a separate copy before returning to an older build.

Opening a CoronaHDR companion JSON starts a new image when it identifies a single matching master. If it lists multiple masters, open the desired FITS or TIFF directly. To resume EIP edits, open the project JSON saved by EIP.
