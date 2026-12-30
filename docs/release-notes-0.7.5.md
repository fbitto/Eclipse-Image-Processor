# Eclipse Image Processor v0.7.5

30 December 2026 · [GitHub release and SHA-256 checksums](https://github.com/fbitto/Eclipse-Image-Processor/releases/tag/v0.7.5) · [Previous release](release-notes-0.7.4.md)

## Downloads

- [**macOS on Apple Silicon**](https://github.com/fbitto/Eclipse-Image-Processor/releases/download/v0.7.5/Eclipse-Image-Processor-0.7.5-macOS-arm64.dmg) · Open the disk image and drag Eclipse Image Processor into Applications.
- [**Windows x64**](https://github.com/fbitto/Eclipse-Image-Processor/releases/download/v0.7.5/Eclipse_Image_Processor.exe) · Run the standalone executable. It unpacks its dependencies at startup.

The macOS build has an ad-hoc signature and no Apple notarization. The Windows build is unsigned.

## Editing a corona

- **Undo** and **Redo** keep up to 60 edits for the open image. Use **Set A** and **Set B** to store two versions, then **A** and **B** to compare them. Opening a different image clears history and both slots.
- Use **Presets** to transfer filters, opacity, statistics settings and radial curves. The destination image keeps its geometry, crop, sky samples and appearance.
- **Radial opacity…** changes the strength of a layer with distance from the solar center. Start with a few points, preview the mask and check the limb at native resolution. Steep changes on Multiply layers can create brightness rings. Changing a curve can reuse the calculated filter. [Editing guide and examples](processing.md#radial-opacity)

## Saving and recovering work

**Save Settings Only** and **Export Final Image** still write [version 5 projects](settings.md). Keep the original master and any CoronaHDR companion. A project without radial settings opens with uniform opacity. When present, the optional `radial_profiles` field includes bypassed curves. Older readers including v0.7.4 reject the extra field. Keep a separate copy of the earlier project before editing. **Uniform** removes a curve, while **Bypass** keeps it. Projects from earlier format versions still require the EIP version that wrote them.

After an interruption, look for **Recover…** on the next launch. EIP writes a local settings snapshot after a pause in editing. The snapshot references the original file and contains local paths. Save a recovered project explicitly. A normal exit removes the current session’s snapshot. [Recovery and relocation](settings.md#automatic-recovery)

## Exporting and checking memory

**Estimate…** previews extra RAM, destination space, temporary storage and approximate duration. With an export selection, compare **Process full image** and **Crop first**. The first preserves the full rendering. The second may change contrast and edge detail. Estimates use recent timings when available and can change with system load. Check **Log** for the actual memory decision.

NRGF, legacy FNRGF, continuous RHEF, masked MGN, guided WOW, Tangential Detail and the ACHF Angular and unbiased ISO presets use less working memory on large images. EIP reserves filter outputs as work starts and checks whether the remaining filters and final assembly can fit. [Standalone TIFFs and TIFF layer folders](performance-scheduling-results.md#general-export-assembly) can reuse the assembly budget for composition. Large PSBs can use temporary files for compressed channels. Keep space free on the export volume. If memory is tight, try a smaller working area or turn off editable layers. [Memory and export measurements](performance-scheduling-results.md#incremental-output-admission)

With the default [Compatible normalization](roadmap/04-validation-results.md#compatible-normalization-under-pressure), ACHF and Tangential Detail measure contrast one ring at a time. You can keep your existing normalization setting when working with limited RAM.

When RAM is tight, large RGB16 PSB exports can assemble the image in strips and use temporary files for new filter layers. EIP keeps cached layers available. The disk estimate includes this temporary storage. The new path covers plain exports and eligible neutral grades with original prominences. Other options can require more RAM.

**Also export editable layers** offers two choices. Open the default **PSB · Photoshop and Affinity (16-bit)** directly in either editor. **TIFF layers + Photoshop script** saves separate files with a Photoshop-only JSX loader. Radial profiles become editable masks. In Affinity, expand the layer to see its mask and use **Save As** for an editable native copy. Both editors can round differently when blending. Use the main TIFF for EIP’s exact rendered pixels.

## Tested limits

- On a 24 GiB Apple Silicon Mac, the 5810 × 4587 reference produced a graded PSB with 18 layers and 13 masks. [Photoshop 2027 and Affinity 3.3.4 checks](validation.md#photoshop-2027-and-radial-masks) cover specific macOS configurations. Windows editor behavior and Affinity handling of Photoshop adjustment groups remain unverified.
- A 24 GiB Mac completed [two 10,242 × 7,169 synthetic exports](roadmap/04-validation-results.md#full-size-staged-exports) with all ten filters. Photoshop 2027 opened the 15-layer plain PSB and 18-layer graded PSB. Both stored composites exactly matched the RGB16 TIFFs. The [memory estimates](roadmap/04-validation-results.md#assembly-under-pressure) for other RAM sizes are simulations.
- On the same Mac, **Crop first** produced graded 18-layer PSBs at [4096 × 3072](roadmap/04-validation-results.md#crop-first-on-the-73-megapixel-master) and [5450 × 4000](roadmap/04-validation-results.md#larger-crop-with-automatic-admission) from the full synthetic input. Both checks used Compatible normalization. Crop first recalculates contrast and sky samples within the selection, so it can differ from trimming a full-frame result.
- [Apple Silicon and Windows x64 packages](roadmap/06-release-readiness.md#verified-github-packages) passed version, resource and launch checks. Windows export performance remains unverified.

See [algorithm credits](credits.md) and [third-party notices](../ATTRIBUTIONS.md) for the original methods, the Agentic Eclipse Library ports by Pere Guerra Serra and the software used by EIP.
