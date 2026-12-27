# PSB presentation and export

The application uses independent encoded layers for fast/native preview and export. **The main TIFF/JPEG and PSB share the presentation base.** No installed AEL runtime is required. The PSB writer adapts AEL 1.3.3 by Pere Guerra Serra under MIT and uses pinned psd-tools 1.26.0; see [attribution](../ATTRIBUTIONS.md).

For a smaller working image throughout processing, use a [source crop](processing.md#source-crop). To keep your current working area and trim only the exported files, use [Crop for export](#crop-for-export).

## Output contracts

| Product | Base / presentation |
| --- | --- |
| Main full-resolution TIFF | RGB16 PSB presentation plus active filter layers, exposure and optional prominences; embedded sRGB |
| Preview JPEG | Same presented RGB composition; native dimensions, 8-bit, quality 95, embedded sRGB |
| PSB or TIFF layer package | PSB presentation base plus active filter layers, independent of preview toggle |
| Hidden scaled input preview | Working RGB or mono scaled and quantized to 16 bits for inspection |
| Working float source and validity | Float32 mono and available RGB before NXT, with missing samples stored as zero and a separate validity mask |

The main TIFF is an enhanced composition, not a photometric linear master. JPEG has no additional gamma transform. PSB Exposure changes the presented TIFF/JPEG and layer export. The preview toggle affects only the viewport. GUI exports always add a float32 working-source package; layer exports through the numerical API include it too. Direct image-only API callers can omit that companion explicitly.

## Automatic presentation

Preview PSB presentation starts enabled, with exposure 0 EV. Controls sit above export options and remain usable when layer export is off. Double-click Exposure restores 0 EV; no separate reset button or Display Stretch selector exists.

`core/presentation.py` estimates P99.5 from positive native luminance outside 1.2 reference-disk radii, sampled at stride `ceil(max(shape)/1024)`. RGB estimation uses weights 0.25/0.5/0.25 and uses the working RGB after any enabled background preparation. The scale is `automatic_scale * 2**(-EV)`, with EV from −6 to +6. Empty positive sample domains fall back to scale 1. **Automatic scale selection is an application heuristic, not an AEL default.** The native scale is shared across resolutions and export.

The tone curve follows AEL 1.3.3 `ael.develop.tone_map`:

```text
u = asinh(max(RGB, 0) / scale * 10) / asinh(10)
peak = max(u across RGB channels)
shoulder = 0.9 * (1 - exp(-peak / 0.9))
mapped = u * shoulder / peak       # zero at peak = 0
```

Positive values above scale are not pre-clipped. A shared shoulder preserves the post-Asinh channel ratios. Row tiles bound float temporary storage. Mapped RGB is quantized to 16 bits; its 0.30/0.59/0.11 luminance forms Display base and a Color layer supplies RGB. This mono-base/Color architecture is application-specific, not a copy of AEL's complete workflow. Fast preview tone-maps reduced data; native verification tone-maps natively before reducing, so the latter is authoritative.

## Package and layers

Enable **Also export editable Photoshop layers** and select PSB (the default) or the TIFF package. The following list runs from the bottom of the Photoshop stack to the top.

1. Opaque **00_BACKGROUND_Black**.
2. Hidden **Scaled input preview (16-bit)**.
3. Visible **Display base**.
4. Active filter layers in [fixed order](layer-composition.md), with their modes, opacity and alpha.
5. RGB Color layer when applicable.
6. **NXT Postprocessing** when the optional postprocessing pass runs.
7. Editable **Sky grade** and **Corona grade** layers when Neutral color grade is active.
8. **Dark structures (DSE)** when enabled.
9. **Edge Antialias** when needed.
10. Optional **Prominences and chromosphere**, Normal at 100%, with an editable 16-bit pixel mask. Its RGB comes from the original loaded file, before working-source preparation or color grading.

NXT Postprocessing and DSE are Normal layers containing snapshots of the image at their respective stages. Hide them to see changes to layers underneath. Recalculate in EIP to update the snapshots. The [NXT preprocessing pass](noisexterminator.md) changes the filter input. The separate `_sources/` folder keeps the working data before denoising, including any background equalization.

### Original prominences

Prominence image and mask previews run in the presentation worker. Selection always runs at native resolution before reducing the mask and premultiplied RGB for the fast view, so narrow red features are not erased by averaging RGB with neutral neighbours before selection. The native original supplies a shared P99.5 peak-RGB reference in red candidates between 0.9 and 1.5 lunar radii (fallback: all positive observed pixels in that annulus). Exposure multiplies original RGB independently of corona exposure, followed by a shared soft shoulder after saturation adjustment. Expert contrast c changes the mapped peak x to `x**c / (1 + x**c)`, scaling all RGB channels together; c=1 retains `RGB / (1 + peak RGB)` exactly. This keeps bright intensity differences instead of normalizing every over-range pixel to the same peak. The initial mask uses smooth red-excess fractions 0.05–0.25 and peak/reference levels 0.005–0.03 and fades out from 1.3 to 1.5 lunar radii. It applies no geometric lunar-disk exclusion: valid pixels inside the fitted circle are retained according to their original colour and intensity, while missing pixels remain excluded. A margin already removed from the loaded HDR cannot be recovered. These are presentation heuristics requiring review on real images. The mask does not change with EV or contrast. The mask softens inward by 3 native pixels by default. Local thickness limits the width to protect thin features. No image blur, mask expansion or missing-data filling is applied.

Basic and Standard allow 0 to +5 EV. Expert allows −3 to +5 EV. New sessions start at 0 EV. A negative saved value remains active in Basic mode with an explanatory notice rather than being silently clamped. Advanced prominence contrast is 0.5…2.0 in 0.05 steps, default 1.0; missing old recipe values default to 1.0. Higher contrast can exaggerate noise, and bright exposure can still compress visible highlight differences.

The TIFF layer package stores unmasked RGB and a separate mask; its JSX imports that mask as an editable Photoshop layer mask. The separate `PROMINENCES.tif` is instead composited onto black for viewing. PSB verification checks mask bounds, enabled/non-inverted flags and exact 16-bit mask bytes as well as RGB and transparency. Presented TIFF/JPEG and PSB include the selected prominence layer; the preview toggle affects only the viewport.

The mask's red score is `(R - max(G,B) - max(G-B,0)) / peak(RGB)`. The extra green-minus-blue term discounts yellow/orange continuum, which otherwise passes a simple red-dominance test and creates a dark Normal-blend ring around a warm corona. This score only selects pixels; the shared shoulder preserves the saturation-adjusted RGB channel ratios. The same score supplies reference candidates and the native mask, with the existing 0.05–0.25 smooth transition. Strong pure red and pink signals remain selected in synthetic controls; this is not a calibrated emission-line measurement.

### Reference and companion files

The hidden scaled input preview includes enabled background correction and NXT preprocessing. Its positive observed maximum is divided by 0.98 to obtain the recorded storage scale. Mono is repeated into RGB when needed. Negative values clip in this 16-bit reference; it is not an untouched original or a replacement for floating input.

The TIFF package includes `01_LINEAR_REFERENCE_Normal.tif`, numbered base/filter files, `REFERENCE_COMBINED.tif` (the PSB presentation), `SOURCE_float32.tif` (working mono), `VALID.tif`, `STATISTICS_SUPPORT.tif`, `recipe.json`, `Load_layers_Photoshop.jsx` and `Layers.md`. Missing float samples store zero; VALID distinguishes missing observations from measured black. GUI export always adds the matching `_sources` folder with float32 mono, available RGB, a validity mask and `sources.json`. This receipt records preprocessing and any crop origins. The original source remains unchanged; numerical source files do not carry a display profile.

The PSB route keeps the layers in memory and writes no temporary TIFF package; a selected TIFF directory persists. The PSB pixels, layer order, names, modes and opacities are the same on both routes. Without layer files, each recipe row in the PSB metadata records the sha256 of its uint16 pixels (`layer_sha256` in the recipe says how), not of a TIFF file. The layer package and the main TIFF/JPEG use the same presentation, so the export computes the 16-bit presentation base once for both. Hide the black background to inspect transparency; original layer alpha remains separate.

## Display profile

TIFF, JPEG and PSB display exports embed **sRGB**. EIP assigns that profile to its display RGB values. Source ICC profiles are outside this conversion path.

## Verification and publication

EIP streams the merged RGB16 image into the PSB one channel at a time through a reusable buffer of up to 4 MiB. It checks for cancellation between row blocks. Reopening still loads the merged image through psd-tools. EIP checks its exact byte length and compares each block against the prepared RGB pixels before publication. See the [memory measurements](performance-scheduling-results.md#streaming-the-merged-rgb).

The writer creates PSB version 2, RGB16, full-canvas layers, separate 16-bit alpha and Lr16 records; its current opaque merged RGB needs no Mt16 merged-transparency block. Recipe metadata is embedded in XMP. Reopening verifies dimensions, names, modes, visibility, byte opacity, original channel bytes, hashes when supplied, background and cached reference. Every distinct channel plane is compressed once, on helper threads (zlib releases the GIL), with the same row prediction and zlib call as psd-tools, so the file is byte-identical to adding the layers one at a time. Verification decompresses each distinct stored channel once, on threads, by blocks of rows; thread counts are bounded by an eighth of physical memory. Optional adjustment/profile structures are verified separately. This is structural/pixel verification, not proof of Photoshop colour-managed recomposition.

### What happens if an export stops

EIP stages all requested files and folders beside the destination. It verifies the PSB before publishing any part of the bundle. If preparation, encoding or verification fails, the temporary bundle is discarded. **Cancel export** requests a stop at the next safe checkpoint. A write in progress may finish first.

For GUI exports, a name conflict on any requested file or folder makes EIP choose one unused stem for the entire bundle. For example, `eclipse_2.tif`, `eclipse_2_preview.jpg`, `eclipse_2.json` and `eclipse_2_PS_layers.psb` belong together. Existing exports remain intact.

Once publication begins, EIP disables cancellation. It moves the staged items into place and attempts to undo completed moves on ordinary I/O errors. If rollback fails, check the error for affected files and any recovery copies. A crash or power loss during publication can leave an incomplete bundle.

### Memory and validation

The progress bar tracks completed work. Open **Log** to distinguish a long filter from PSB encoding or verification. EIP reserves memory separately for assembling layers, encoding channels and reopening the staged file. Reopening can need more memory than writing because the file contains repeated channels and the full merged image. See [diagnostic fields and recovery options](processing.md#diagnosing-a-slow-or-failed-job).

The [writer comparisons](performance-scheduling-results.md#streaming-the-merged-rgb) produced byte-identical files on a synthetic 10242 × 7169 image and a real 5810 × 4587 FITS image. A separate synthetic 2.20 GB PSB passed export and verification. Both crop modes produced merged pixels matching the corresponding RGB16 TIFF in the real-image check. The full ten-filter combination at 10242 × 7169 and the 300,000-pixel dimension limit remain untested.

These checks cover file structure and stored pixels. Photoshop can produce small differences when it recomposes layers. The latest writer has not been checked in Photoshop. See [validation](validation.md) and [earlier native measurements](psb-validation-history.md).

## Crop for export

Select **Crop for export** above the image. Drag to draw a rectangle, move it from the interior or resize it by an edge or corner. X and Y count native pixels from the top left of the current working image, starting at zero. Width and Height specify the output size. Middle-drag pans a zoomed image. **Center on Sun** keeps the rectangle inside the source. **Reset** clears the export rectangle, including a [paused selection](processing.md#combine-source-and-export-crops). It keeps the source crop.

When exporting a selection, EIP asks which area to process. The displayed memory estimate covers output assembly. The estimate excludes resident images, filter workspaces, PSB encoding and verification. These also draw on the shared image budget.

- **Process the full working image, then crop** reuses compatible cached layers and preserves full-frame statistics, presentation and adjustment masks. Use this for an off-center detail that excludes the Sun. Filter memory requirements stay the same.
- **Crop first, then calculate filters** starts from the prepared working source and runs the filters at native pixel scale in the selection. Keep the solar and lunar centers inside the rectangle. Automatic sky grids follow the new frame. Manual samples outside the crop are excluded. If there are too few samples, enlarge the crop or use full-image processing. Edge detail, exposure, color and radial contrast can change.

All exported images, layers, masks and float source copies use the same bounds. The [project JSON](settings.md#crop-and-sky-sample-coordinates) keeps the original source path, working geometry, both crop selections when present and the most recent processing choice. Reopening restores the selection. Each export prompts again with full-image processing selected.
