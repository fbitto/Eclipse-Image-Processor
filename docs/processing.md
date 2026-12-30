# Processing guide

[Back to Eclipse Image Processor](../README.md) · [Crop](#source-crop) · [Preview](#inspecting-the-image) · [Diagnostics](#diagnosing-a-slow-or-failed-job) · [Editing](#editing-and-saved-settings) · [Export](psb-export.md#crop-for-export)

![Expert mode at 100% zoom with the upper left limb and NAFE controls for automatic noise estimation and a 129 × 129 pixel window](images/expert-nafe.png)

*Expert mode at 100%. The NAFE panel shows the settings behind the 40% layer. Check the fine rays against the grain in the outer sky before increasing opacity.*

## Source crop

When you open an image directly, **Prepare Image** normally opens before disk detection and filtering. Opening an [EIP project](settings.md) restores its working area instead. Drag to draw a rectangle, adjust its edges or enter native pixel coordinates measured from the top left. Use **Preview brightness** to find faint streamers. The slider affects only the editor. **Apply Crop** sets the working area. **Use Full Image** keeps the entire frame.

Use **Undo** and **Redo** in **Prepare Image** or **Edit Source Crop** to revisit up to 100 changes to the rectangle and aspect lock. Each drag counts as one change. The buttons show the keyboard shortcuts in their tooltips. Zoom, preview brightness, sky sample visibility and the choice of preview stay as you set them. Making a new crop edit after Undo clears the redo history. Closing the dialog clears its history, so use **Reset** to preview the full frame before deciding whether to apply it.

### Revise a filtered crop

**Edit Source Crop** shows the complete original from memory. When a filtered composition is available, the editor displays it at its original position. As you expand the rectangle, EIP fills newly visible areas with an earlier filtered preview where available. Other areas show the original luminance.

**Earlier preview at edges** means the editor is using an older view to help you frame the image. Its brightness or color may differ from the current crop. EIP can keep one extra display image for this purpose across crop edits, using at most 6.5 MiB. It clears this image when you load a file. These pixels never feed the filters or exports.

After you stop dragging for 400 ms, EIP calculates a filtered preview for the selection. For selections longer than 960 pixels on either side, a 640-pixel draft appears first. If you leave the selection in place, EIP refines it up to 1,500 pixels on the longest side. Smaller selections use a single pass. Moving the rectangle cancels pending refinement. Both preview passes are approximate and you can apply the crop before refinement finishes.

The editor remembers the last three selections with a filtered preview until you close it. Return to the same position and size to see the cached preview immediately. If only a draft is ready, EIP resumes refinement after you stop moving the selection. If you apply a draft and reopen **Edit Source Crop** before a new filtered result is available, the draft stays visible while EIP finishes the detailed preview. Click **Apply Crop** to keep that preview. Leaving the rectangle unchanged preserves the working image and its calculated layers.

Switch to **Original** to compare or adjust the rectangle without running filters. This cancels pending preview work. Switch back to **Filtered** to resume. Applying from either view keeps the cached filtered preview if it matches the selected rectangle. Live updates skip external NXT processing. Applying the change prepares the source again with the selected settings, including NXT. With automatic calculation disabled, press **Calculate** for the new filter result.

When editing an existing crop, include both the solar and lunar centers. If either center falls outside the rectangle, EIP pauses preview calculations and disables **Apply Crop** in both views. Choose **Center on Sun** or enlarge the rectangle to continue. The initial **Prepare Image** dialog runs before disk detection, so it checks only the minimum size of 4 × 4 pixels.

### Keep enough sky for the fit

Leave sky around the corona. EIP rebuilds regular grids for the new frame. It keeps manual sky samples in their original positions and hides any whose sampling patches cross the frame edge or the corona exclusion circle. The editor shows how many positions are active, restored or hidden. Larger frames use larger patches, so expanding the frame can restore some samples and hide others.

In **Edit Source Crop**, turn on **Sky samples** to inspect the proposed frame in either **Filtered** or **Original**. Green squares mark retained samples or automatic grid positions. Cyan plus signs show manual samples that would return, and pink crosses show those that would remain hidden or become hidden. The dashed circle marks the corona exclusion radius. Drag the crop edges to see the markers update, even when too few samples fit to apply the crop. These guides are off by default and never appear in exports. To add or remove positions, use **Background Gradient → Show / edit sky samples** in the main window.

Only active samples contribute to the fit. Background equalization needs at least six positions for a plane or twelve for a quadratic surface. Neutral color grading needs six when trimming manual samples and can retry a sparse automatic grid at higher density. The editor checks positions only. The fit can still fail if samples are clustered, contaminated or missing too many pixels.

**Restore Full Image** recovers the original frame. Hidden samples return when their patches fit again, including after saving and reopening settings. Samples you delete stay deleted. **Regenerate samples** and changes to grid density or exclusion radius replace the whole sample set, including hidden positions. Older settings can only restore positions they recorded.

**Cancel** discards the proposed change. To see the opening dialog again after disabling it, open **Edit Source Crop**, clear the skip checkbox and confirm.

### Combine source and export crops

The complete decoded original stays in RAM during editing. Smaller crops reduce the filter workspace. For framing an off-center detail without changing the working canvas, use [Crop for export](psb-export.md#crop-for-export). Its coordinates refer to the current working area.

When you edit the source crop, a dashed blue rectangle shows the saved export frame. Uncheck **Export frame** to hide just this guide. If the new source frame cuts off any part of the export rectangle or exactly matches it, EIP pauses the export crop. **While paused, exports use the full working image.** The export controls show the output dimensions and the size of the saved frame.

Expand the source frame to contain the entire export rectangle with some extra space on at least one side. EIP restores the export crop at its original pixel positions. The saved frame survives closing and reopening a settings file. To discard it, click **Reset** in the main window's export controls or turn off **Crop for export**. Drawing a new export rectangle replaces the saved one.

## Inspecting the image

An amber ring spins in the lower-right corner during preview calculations and rendering. After three seconds, an amber progress bar replaces the zoom controls above the image. It shows the current task and elapsed time. Each filter that needs calculating counts as one step, and the final render counts as one more. The percentage can hold steady while NAFE works through intensity levels or WOW processes a scale. If only rendering is needed, the bar animates without a percentage.

**Cancel preview** stops filter calculation at the next safe point. The button disappears during the final render. [Export](psb-export.md) uses the same three-second delay.

**Fit** normally calculates on a preview up to 1,500 pixels on its longest side. Check **Full-resolution preview** to calculate at native resolution while fitting the result to the window. **50%** always calculates at half the working width and height, even with that box checked. **100%** and **200%** request native calculations. Wait for the view to be ready. At 100%, one image pixel occupies one physical screen pixel. At 200%, the same pixel occupies a 2 × 2 block. Zooming in adds no new evidence.

At 50%, 100% or 200%, drag, scroll or use arrow keys to pan. While cropping or editing sky samples, use middle-drag for panning. Ctrl-click / Command-click moves the disk center. Returning to Fit restores fast numerical editing unless **Full-resolution preview** is checked.

Fast preview, native verification and export share normalization levels measured on the native working image, including background correction. Fast filters remain approximate, but resizing does not independently choose a different brightness window. RGB color and the neutral grade appear in both preview modes.

**View Original** bypasses the filters, NXT postprocessing, Dark Structure Enhancement, Neutral color grade and the separate prominence layer. Background equalization, NXT preprocessing and the selected presentation can still affect what you see. Switch off **Preview PSB presentation** to inspect the working composition without that stretch. Export still uses the presentation and exposure.

## Diagnosing a slow or failed job

**Copy** copies the current status message, including any text clipped on screen. **Log** opens the color-coded history for this session. Follow the job number from the first processing message to completion, cancellation or error.

| Log entry | How to interpret it |
| --- | --- |
| **Scheduler** | Lists running and waiting filters, CPU allocations and memory shortfalls. A filter may wait for another to finish even when some cores are idle. |
| **Filter / Timing** | Distinguishes fresh calculations from cached layers. Overlapping filter times can add up to more than the elapsed job time. |
| **Memory** | EIP RSS measures the whole process. The peak reported during one filter includes other work running at the same time. Tracked counts live image buffers. Reserved covers estimated workspaces. |
| **CPU / Disk** | CPU percentages use the entire machine as 100%. For exports, check free space on the destination volume and the final output sizes. |
| **Error** | Find the stage that failed and any exception details. A filter memory error and a PSB verification memory error call for different changes. |

EIP samples resident memory about every 100 ms during processing. Very short peaks can fall between samples. Long jobs report resource summaries every 15 seconds. The image budget has a ceiling of 80% of installed RAM and also takes currently available memory into account. A reservation can fail even when the process is below the ceiling. See [memory and scheduling](architecture.md#memory-and-scheduling).

- **Two memory shortfalls appear.** The whole export forecast includes pending filters and identifies the limiting stage. The output check covers assembly alone. The stages reuse memory, so do not add the two shortfalls. Check **Estimate…** again after freeing memory.
- **A filter needs more memory.** Wait for other jobs, disable an expensive filter or reduce the working area. For one export, [crop first](psb-export.md#crop-for-export) to reduce filter work. Trimming after processing still requires the full working image.
- **PSB encoding or verification needs more memory.** Try a smaller output rectangle while retaining full-image processing. If the composition is all you need, turn off editable layers. The main TIFF remains 16-bit RGB.
- **You need to report a problem.** Scroll up to pause Auto-scroll. Use **Copy All** or **Save Log…** for a UTF-8 text file. Review paths and exception details before sharing. The window keeps up to 10,000 lines. **Clear** discards retained entries and quitting ends the session.

## Solar coordinates and the lunar boundary

| Overlay | What to check | Where EIP uses it |
| --- | --- | --- |
| Yellow solar circle and cross | Solar center and radius R | Radial filters, sky exclusion and coronal color sampling |
| Blue Moon circle | Reference lunar center and radius | Circular boundary and automatic fallback |
| White contour | Edge of missing data in the stack | Observed boundary for corona filters |
| Cyan ellipse | Oval fitted to the gap or selected boundary approximation | Elliptical limits and the geometry used to estimate RGB offsets |

**Automatic boundary** follows the actual missing pixels when EIP finds a closed, disk-like gap. Its fitted ellipse describes the stacked gap. A moving Moon and different frame masks can give that gap a different shape from the Moon in a single exposure. If there is no reliable gap, EIP uses the reference Moon circle. Review both references before processing a cropped or off-centre image.

**Expert** lets you toggle the yellow solar reference, blue Moon reference, white measured contour and cyan ellipse independently. Choose **Fitted ellipse** or enter a **Manual ellipse** with its own centre, semiaxes in native pixels and clockwise angle from the horizontal. Equal semiaxes make a circle. These choices constrain the corona layers. The original RGB remains available to **Prominences** even inside a filter boundary. Explicit inner and outer radii on individual filters still use solar coordinates. NRGF defaults to 0 R so the selected lunar boundary alone limits the inner edge. Positive values add a solar cutoff for both ring statistics and layer visibility. Saved projects retain their explicit radius.

You can [open a single-master CoronaHDR companion](settings.md#opening-a-coronahdr-master) or open the image directly. For CoronaHDR files ending in `_aesthetic` or `_scientific`, keep the matching `_settings.json` beside the image. EIP checks the file hash and canvas, then imports the Sun and Moon references. Identical references are a shared estimate. The stack already includes the stacking margin. For example, if you used −2 px to retain more prominence data, leave that adjustment in the stack. Applying it again in EIP would move the boundary twice. **CoronaHDR conservative circle** adds only the separate filter margin, when supplied. The coverage checkbox limits statistical sampling to positions covered by at least half the accepted frames. With a version 1 moving-limb mask it also excludes locations that contributed to the stack but were occulted in other frames. Their original RGB remains available to **Prominences**. Inspect both sides at 100%, especially when the summary reports single-frame support. A changing visibility mask alone does not identify emission. Missing, invalid or mismatched metadata is ignored for direct image loads.

In Expert mode, **Protect emission (experimental)** uses linear RGB to mask probable chromosphere, prominences, bright beads and the limb in corona filters. Mono can detect only the rim and bright beads. This option starts off. After a native calculation, use **Inspect inner limit** to review the colour map and filter warnings. Original RGB remains available for presentation. Check the limb at 100% before export. [Validation and limitations](ael-parity-1.6.1.md#eip-native-emission-protection)

The optional **Lunar guard** adds a statistics exclusion in native pixels. The default is zero. No mode fills unavailable data. The controls and reference geometry travel with version 5 projects. Reopen with the original source and matching CoronaHDR settings when using coverage or the conservative margin.

## Sky samples and background equalization

**Neutral color grade** uses sky samples even with equalization off. Check the sample positions before adjusting coronal color. Avoid streamers, bright stars and the edge of the frame.

**Background Gradient** equalization is optional and off by default. On linear inputs, enable **Equalize background gradient**, choose a coronal exclusion radius and review **Show / edit sky samples**. The radius defaults to 3 disk radii and goes up to 6. The candidate grid defaults to 5 samples per row and goes up to 25. Green squares are sky samples, and the dashed yellow circle excludes the corona and lunar disk. Left-click adds a sample, right-click removes a nearby one, and middle-drag pans while editing. Changing radius or grid density regenerates samples. In manual mode, press Calculate to apply changes.

**Background model** selects **Plane (degree 1)**, the default, or **Quadratic (degree 2)** for smooth curvature. Changing the model keeps your sky samples and updates the preview when automatic calculation is enabled. The correction robustly fits each RGB channel (or mono) to native patch medians, requiring at least 6 samples for a plane or 12 for a quadratic surface, distributed over both axes. It subtracts spatial variation only, preserving the fitted mean sky level; it does not make the sky black or subtract a constant colour cast. Original source arrays remain available when disabled. Enhancement, color grading and export use the corrected working input. The model and sample positions are saved in JSON; they are regenerated for a new image. NaNs and explicit missing-data masks remain excluded; finite zeros are measurements. Sky samples containing faint corona can bias either fitted model: inspect and edit them. Method references: [Siril background extraction](https://siril.readthedocs.io/en/stable/processing/background.html) and [Seti Astro ABE](https://github.com/setiastro/setiastrosuitepro/blob/main/src/setiastro/saspro/abe.py).

## Optional noise reduction

In **Expert**, open **NoiseXTerminator** under **Preparation**. Use **Test installation** to check the local RC-Astro tool. Preprocessing works on native linear RGB after background correction. Postprocessing works on enhanced RGB before the final grade. Both passes start off. Try one pass at a time and inspect the removed signal for faint streamers. Crop previews skip both passes until you apply the selection. See [installation, settings and limitations](noisexterminator.md).

## Filter statistics and starting values

Standard/Expert first-load opacities are NRGF and NAFE 40%; WOW, Tangential and all ACHF variants 10%; FNRGF, MGN and RHEF 20%; and Larson–Sekanina 75% with Gain 25%. Basic uses the six-layer starter below.

**Filter Statistics & Normalization** appears before **Radial Enhancement**. The group is hidden in Basic and retains its values. Standard shows **Filter normalization**; Expert also shows AEL support separation, lunar/bright statistical exclusions, lunar guard, bright-limb percentile and annulus radius. These exclusions control filter estimation/support; they do not replace the missing-data mask.

**Filter normalization** offers the original **Compatible** path and an optional **Revised (experimental)** path for ACHF, Tangential and continuous FNRGF. Revised reduces demonstrated ring/normalization artifacts and preserves the tested detail signs, while changing contrast. Recipes retain their saved choice; older recipes without the selector use Compatible. Per-filter Bounded or Source-relative mappings override the global policy for those layers. See [method, validation and limits](revised-filter-normalization.md).

In Standard/Expert, Tangential offers **Contrast: Source-relative (experimental)** below Opacity. It restores outer visibility using a source-continuum/noise reference and bounded signed contrast; noise becomes more visible too. Existing recipes keep their prior mapping. See [method and validation](tangential-source-relative.md).

AEL ACHF cards offer optional **Bounded signed contrast** and a Detail contrast slider below Opacity: up to 2× for ISO01 and 4× for ISO04/Angular. Weak detail and noise become more visible while strong detail is compressed more gradually. Standard/Expert retain the original default mappings; Basic starts ISO04/Angular at Bounded contrast 3. See [validation and preview limits](achf-bounded-contrast.md).

AEL edge-aware WOW also offers **Noise reduction** (0–5, default 0; Basic starter 3). Start at 1 and compare native detail: stronger suppression reduces sky grain but can remove faint corona. This control is available in Basic mode; other WOW backends retain their existing denoise thresholds. See [method and validation](wow-noise-reduction.md).

On the first direct load in Standard or Expert, FNRGF, MGN, AEL guided WOW, ACHF ISO 04 and ACHF Angular start enabled. Loading another image directly keeps your filter choices. Opening a settings JSON restores its saved choices. See the [complete defaults table](layer-composition.md#layer-order-and-initial-controls).

### Basic starting preset

On the first direct image load, Basic enables these six layers. Here they are in blend order, from bottom to top.

| Layer | Starting settings | Opacity |
| --- | --- | ---: |
| NRGF | AEL 1.6.1 multi-anchor chain, median/MAD | 40% |
| ACHF ISO 04 | AEL 1.6.1 Unbiased edges, Bounded signed contrast 3 | 10% |
| ACHF Angular | Bounded signed, Detail contrast 3 | 10% |
| WOW | AEL guided edge-aware, eight scales, Noise reduction 3 | 10% |
| NAFE | AEL original, automatic sigma, window 129 | 40% |
| Tangential | Source-relative, gain 1, angular sigma 3° | 10% |

Experimental AEL support separation is enabled. FNRGF and MGN remain available but off. RHEF, ISO01, adaptive ACHF and Larson–Sekanina are excluded in Basic. Basic retains simple opacity controls plus the available NAFE method, WOW noise reduction and bounded ACHF contrast controls; use Standard/Expert for further numerical adjustments.

The starter applies once after first-image initialization. Later direct loads preserve filter edits; changing control levels does not reapply it. Saved recipes restore their own settings, with omitted filters disabled. Disk geometry is detected for each image; Full-resolution preview remains a separate viewing choice.

If WOW reports too few samples, each scale needs 64 fully supported pixels for noise reduction. Reduce the number of scales in Expert or set **Noise reduction** to 0. A 550 × 417 reduction of our test image triggered this error. The 2750 × 2084 source exported with the Basic settings unchanged.

### Dark Structure Enhancement (DSE)

In **Standard** or **Expert**, **Appearance → Dark structures (DSE)** selectively darkens features below a B3-wavelet-smoothed background. The amount starts at **0**. Set it above zero to reveal **DSE layers** and **DSE iterations**. Their values are retained when hidden. All DSE controls are hidden in Basic. More layers include broader structures, and more iterations repeat darkening with the same mask. Layer scale uses native pixels, with approximate scale adaptation in fast preview.

DSE runs after colour appearance and before edge antialiasing and the separate original-prominence layer. Missing samples are excluded from smoothing. It affects preview and presented TIFF/JPEG exports; Photoshop export includes a **Dark structures (DSE)** Normal snapshot layer that can be hidden to reveal the underlying composition. View Original bypasses DSE. Review native-resolution dark edges and noise before exporting: this is a visual enhancement, not a photometric measurement.

The implementation is inspired by **DarkStructureEnhance v1.1 (2009)** for PixInsight: original algorithm by **Carlos Sonnenstein (PTeam)**, JavaScript/PixInsight implementation by **Oriol Lehmkuhl (PTeam)**. The Python implementation in [`core/dark_structure.py`](../core/dark_structure.py) approximates the multiscale-mask and masked-midtones approach; its mask cleanup does not reproduce PixInsight's deringing and recursive noise reduction, and numerical parity is not claimed.

## Editing and saved settings

The development build adds these controls above the image. The v0.7.4 downloads predate this toolbar.

- **Undo** and **Redo** move through up to 60 project edits per open image. Use the platform undo and redo shortcuts or the buttons. A drag counts as one edit. The source crop dialog keeps its own history until you apply a crop. Undoing that crop rebuilds the working canvas from the decoded original.
- **Set A** stores the current settings. Make changes, then use **Set B**. Click **A** or **B** to recall either complete project state. Each slot belongs to the current source. Zoom and pan stay in place for comparisons on the same canvas. Changing the source crop returns the view to Fit. With automatic calculation disabled, press Calculate after changing a numerical filter.
- **Presets** saves or loads a portable filter recipe. It includes layer selection, filter parameters, opacities, statistics options and radial curves. The current source, geometry, sample positions, crops and appearance stay with the image. Load a preset through this menu. Use **Open Image / Settings** for complete projects and [Recover…](settings.md#automatic-recovery) for interrupted sessions.
- **Estimate…** checks the destination folder without writing files. It reports cached filters, expected time, extra image memory and disk space, including temporary PSB channels. It uses recent filter timings from this window where available. With an export crop, it compares both processing modes. The actual export logs a fresh estimate for the chosen mode. [Read the assumptions](performance-scheduling-results.md#estimate-assumptions).

### Radial opacity

Choose **Radial opacity…** and select an enhancement layer. Each of the four ACHF variants has its own curve. A radius of 1 R is the reference solar limb. Drag a point or select it and type a radius and percentage. The dashed guide follows the selected point. **+** and **−** insert and remove points. Keep 2–16 points in increasing order.

![ACHF ISO 04 radial opacity curve with point 2 at 74.52% near two solar radii](images/radial-opacity.png)

At a global opacity of 10%, the selected point gives about 7.45% opacity before source coverage and rounding. The curve passes through every point without flattening along a continuous rise or fall. It levels off at peaks, valleys and the two ends. Beyond the endpoints the opacity stays constant. New points start on the existing curve. **Show mask** displays the curve alone. White gives full slider strength and black gives zero. NRGF and FNRGF use Multiply, so a steep change can create a brightness ring. Inspect these transitions at native resolution.

Use **Copy** and **Paste** between layers, **Bypass** to retain the curve temporarily or **Uniform** to remove it. **OK** records the edits together. **Cancel** restores the starting curves. Changing the curve reuses the computed filter planes. It leaves noise estimation, normalization, lunar protection and missing pixels unchanged. The PSB stores a separate editable user mask. TIFF layer packages include a corresponding grayscale mask for the Photoshop script.

### Reset and save

**Reset Filter Settings**, to the right of the Controls selector, asks for confirmation before restoring the selected mode's filter defaults, including hidden parameters, opacity, radial curves, active filters and statistical settings. It recalculates image-dependent defaults using the current image and disk radius. Geometry, background correction, Appearance (including DSE) and export settings remain unchanged. Save custom settings first if you want to keep them.

[Settings JSON version 5](settings.md) records the source path, crop selections, independent geometries, sky samples, filter controls and appearance. Earlier EIP project versions are rejected.

**New projects and resets use AEL 1.6.1 multi-anchor NRGF and Unbiased edges for ACHF ISO 01 and ISO 04.** To compare the algorithms, open Expert and change one selector at a time.

| NRGF · Multi-anchor | ACHF ISO 04 · Unbiased |
| --- | --- |
| ![Expert NRGF panel with Median / MAD and the AEL 1.6.1 multi-anchor chain selected](images/nrgf-multi-anchor.png) | ![Expert ACHF ISO 04 panel with Bounded signed contrast at 3 and AEL 1.6.1 Unbiased edges](images/achf-unbiased.png) |

**Auto Calculate** waits 650 ms after numerical edits. Turn it off to edit several parameters, then use the manual calculation button. Disabling and re-enabling an unchanged filter reuses its cached layer. Native verification layers are reused for export while the source and filter settings match. Independent filters run in parallel within CPU and memory limits.

Pause over a label, slider or button for help. Tooltips explain units, effects and when a setting applies. The crop editor, export choice and log show help inside their own windows. Type a value beside a parameter slider and press Enter to apply it. Double-click the slider to restore its default. The mouse wheel scrolls the sidebar without changing values.

**Controls** near the top selects Basic, Standard or Expert. The app opens in Basic mode. Basic offers NRGF, NAFE, FNRGF, MGN, AEL edge-aware WOW, Tangential, ACHF ISO 04 and ACHF Angular with opacity controls. It disables other filters while retaining numeric settings; returning to Standard or Expert does not enable them again. Standard offers all filters with common controls; Expert reveals all parameters.

## Challenge a suspicious feature

1. **Can you see it at 100%?** Wait for native processing. If the feature appears only in Fit or 50%, check what resampling did to the noise and fine detail.
2. **Which layer put it there?** Save a JSON, then turn off one active layer at a time. Keep exposure fixed. If a band appears only with one layer, inspect that layer’s mask and settings before calling it solar structure.
3. **Does it follow the geometry?** For a suspicious arc, move the reference center a few pixels and recalculate. An arc that moves with the fitted circle deserves skepticism. Restore the saved geometry afterward.
4. **Can you reproduce it independently?** Check another exposure or a separately processed stack when available. Running two filters on the same pixels gives you two views of the same evidence.

## Filters and blending

Every filter reads the same working mono input, including any background correction. **Blend order matters.** A layer that finishes first on the CPU gets no special priority. The application composites active layers from bottom to top in this order, starting over the presentation base.

| Layer | Blend mode | Main use |
| --- | --- | --- |
| NRGF | Multiply | Normalize radial brightness and spread. Multi-anchor uses every complete ring and interpolates corrections across gaps. |
| FNRGF | Multiply | Fourier radial normalization; check radial bounds, angular order and reference geometry. |
| RHEF | Overlay | Radial histogram equalization; compatible or continuous mode, with Upsilon redistribution. |
| MGN | Overlay | Local contrast at six Gaussian scales plus a global gamma component. |
| ACHF | Overlay | Active variants blend in order from Adaptive to ISO 01, ISO 04 and Angular. The two ISO variants default to Unbiased edges. |
| WOW | Overlay | Wavelet contrast with optional noise suppression and edge-aware processing. |
| NAFE (AEL) | Overlay | Noise-adaptive fuzzy equalization of linear HDR; AEL original or optional limb-aware experimental response. Enabled in the Basic starter; disabled in Standard/Expert first-load defaults. Expert exposes noise/window controls. |
| Tangential Detail | Overlay | Angular-blur residuals around the reference center. |
| Larson–Sekanina | Linear Light | Signed rotational detail; radial increment fixed at zero. |

MGN uses six Gaussian scales of **1.25, 2.5, 5, 10, 20 and 40 original-image pixels**. Each weight starts at 1, with gamma 3.2, k 0.7, h 0.7 and truncation 3. A preview scale below 0.5 target pixels contributes zero but still counts in the divisor. With one of six equally weighted bands skipped, the local component is 5/6 as strong as it would be if you removed that band. [Numerical checks](cpu-delivery-d.md)

ACHF cards independently enable any combination of variants. Each retains its own settings and opacity. All active ACHF variants are automatically included in layer export; inactive ones are omitted. Angular's default angular sigma is a parameter, not part of its name.

Filter opacity sliders use a 1.5 power curve for finer adjustment at low opacity: halfway along the track gives about 35%. Displayed, typed and saved values remain actual percentages; keyboard arrows adjust by one percentage point.

Each filter has its own **Opacity**; there is no global Reveal slider. Increase enhancement cautiously: more contrast can reveal noise and processing artifacts as well as structure.

## Presentation

**Appearance** starts with Exposure and Neutral color grade, followed by Dark structures (DSE) where available and the original-prominence controls. The prominence preview selector sits below its adjustments. **Preview PSB presentation** and its scale readout are together at the bottom of Appearance, above Export.

**Preview PSB presentation** starts enabled and works even when layer export is off. The presentation uses per-channel Asinh strength 10 and a shared 0.9 highlight shoulder, following AEL 1.3.3. EIP sets the automatic scale from the 99.5th percentile of positive samples outside 1.2 reference disk radii at native resolution. For RGB, this step weights the channels as `0.25 R + 0.50 G + 0.25 B`. The filter input uses different weights, listed under [Input, color and limitations](#input-color-and-limitations).

**Exposure (EV)** adjusts the presentation from −6 to +6 stops. Double-click the slider to restore 0 EV. The value is saved in JSON and affects presented TIFF/JPEG and layer export. Switch presentation off to inspect the un-stretched working composition in the viewport; exports remain presented. Native verification is authoritative; reduced preview is approximate.

**Neutral color grade** is on by default for RGB images in **Appearance**. The grade uses saved samples from **Preparation → Background Gradient** and generates a grid if none are saved. If the regular grid cannot support a fit, it retries at 25 samples per row using the same exclusion radius and preserves the saved points and grid setting. It uses sky patches and the inner corona to establish separate neutral color references. The grade covers all observed pixels with positive luminance, including recovered light inside the solar reference circle. The original prominence layer is applied afterward. Center **Corona temperature** and **Sky temperature** for neutral. Move Corona temperature toward cool or warm, and Sky temperature toward blue or sunset gold. **Sky level** adjusts the estimated sky from 60% to 140%, with 100% as the baseline. Turn the grade off to use the working image’s color in the selected presentation. Native preview and export use the same presentation operation. PSB export includes separate editable Sky grade and Corona grade layers. Recipes save the mode and slider settings.

### Correct limb fringes and coronal color

Open **Appearance → Neutral color grade** with **Input type** set to **Linear** for an unstretched RGB source. Both corrections start off. They affect the color grade in preview and export. The filter inputs, missing pixels, float32 working sources and separate original prominence layer stay unchanged.

| What you see | First check |
| --- | --- |
| A narrow blue or yellow edge along the Moon | Check the lunar boundary, then try **RGB channel alignment**. |
| A blue upper corona and yellow lower corona, or another broad color difference | Review sky samples, then try **Atmospheric color gradient**. |
| A bright or dark ring visible even with the grade off | Check the solar center, lunar boundary and individual filter layers. |
| Uneven sky brightness well outside the corona | Review [background equalization](#sky-samples-and-background-equalization). |

#### Align red and blue to green

1. Enable **Full-resolution preview** and inspect the limb at **100%**. Save any manual offsets you want to keep.
2. Enable **RGB channel alignment** and click **Estimate from image**. A successful estimate replaces all four offsets. Run it again after changing the lunar boundary. EIP saves the values in the project.
3. Compare opposite sides of the limb. Fine-tune the offsets in native pixels from −5 to +5 in 0.01 px steps. Positive X moves right and positive Y moves down. For example, entering `0.25` for **Red X** moves red a quarter pixel right. Enter `0` to remove that shift.

The estimator samples detail in the original RGB 7–25 native pixels outside the selected ellipse or circle. For an observed contour it uses the fitted ellipse. It skips missing patches and accounts for broad color trends. It keeps existing values if coverage or texture is insufficient, the fit is poor, alternating sectors disagree by more than 0.3 px, or any component exceeds 2 px.

If alignment introduces yellow at the very edge, try **Protect the inner 2 px**. It leaves the RGB guide unshifted within two native pixels of missing or black samples and increases the shift smoothly to full strength at four pixels. This option starts off. Compare at 100% because the protected strip may retain the original fringe. The original prominence layer remains independent.

A single shift per channel can leave residual fringes when alignment varies across the frame. Where interpolation would cross missing data, EIP keeps the original channel value. No shift can restore detail lost during stacking.

#### Reduce a directional color cast

1. Check the yellow solar center and radius, then review **Preparation → Background Gradient** sky samples.
2. Enable **Atmospheric color gradient**. Choose **Axis** along the direction of color change. Use 0° for top to bottom or ±90° for left to right. Positive angles tilt the lower end to the right. EIP estimates the sign of the cast.
3. Start with low **Strength** and increase it while comparing opposite sides of the corona. At 0% the correction is off. At 100% EIP applies the full estimate within its correction limits.

EIP fits red/green and blue/green trends in the sky-subtracted corona between 1.15 and 1.65 solar radii. The correction fades from 2 to 3 solar radii. A directional trend alone cannot identify its physical cause. Reduce Strength if genuine color differences start to disappear.

**Check each result independently.** Toggle one correction at a time with the same exposure and zoom. **View Original** bypasses the entire grade and several other layers. When either correction pushes highlights beyond the display range, EIP reduces saturation to preserve brightness. Check bright regions in the exported TIFF as well as the JPEG.

### Color layers and original prominences

The PSB contains a hidden **Scaled input preview (16-bit)**, storing the working RGB (including enabled background correction) or mono input divided by its recorded storage scale. Negative values clip in this 16-bit reference; floating working-source and validity files preserve numerical mono input information. This quantized preview is not a recoverable linear master. Use the companion float32 working sources and validity for numerical data. See [presentation and export details](psb-export.md).

**Original prominences and chromosphere** optionally creates a dark image from the originally loaded RGB, before background extraction, filters or color grading. Its independent **Prominences (EV)** exposure runs from 0 to +5 in Basic and Standard modes and −3 to +5 in Expert mode (new-session default 0), relative to the original red limb highlights. Negative values in older recipes remain active, with a notice in Basic or Standard mode until you edit them. Expert **Prominence contrast** runs from 0.5 to 2.0 (default 1.0), adjusting the separate soft highlight curve without changing the mask. Preview the image on black or its mask with the selector below it. In composition view it appears whether PSB presentation is on or off; presented TIFF/JPEG include the selected prominence layer.

![A red prominence on the left lunar limb at 200% zoom beside the Expert prominence controls](images/prominence-support.png)

*At 200% zoom, the PSB preview shows a red prominence on the left lunar limb. Overall exposure is 0 EV. The prominence layer uses +5 EV, contrast 1.85, saturation 38% and edge softness 13.2 px.*

The automatic mask selects red excess with soft transitions and an outer fade from 1.3 to 1.5 lunar radii. Its colour score discounts yellow/orange continuum so a warm corona does not become a dark ring when the low-exposure layer is blended. It does not exclude the lunar disk geometrically: observed pixels inside the fitted circle remain available, and original dark lunar signal stays faint. Review it for noise, colour casts and correct geometry; this is an editable presentation selection, not a physical separation of emissions. Monochrome input cannot supply original red prominences. Saturated colour or pixels already removed from the loaded HDR cannot be recovered by lowering exposure.

**Prominence edge softness (px)** adjusts the inward mask feather from 0–20 native image pixels (default 3). Increase it to soften the blend boundary; 0 disables feathering. Large values can make prominences appear fainter, and local feature thickness limits the effective width. It preserves image detail and protects thin chromosphere features without expanding the selection. Use **Preview prominence mask** to inspect it. Preview and exports use the same mask.

## Photoshop layers

For an editable document in Photoshop or Affinity, choose [PSB in the Export panel](psb-export.md#package-and-layers). The example below shows the stack in Photoshop.

![Layer order, blend modes and opacities in a 14-layer RGB16 PSB](images/Photoshop_Layers.png)

Read the stack from the bottom up. The six highlighted filter layers sit between the display base and RGB color. Hide **00_BACKGROUND_Black** in Photoshop to reveal transparency. [PSB export details](psb-export.md)

## Input, color and limitations

- RGB is retained for color presentation; filters use float32 luminance (`0.299 R + 0.587 G + 0.114 B`). Nonfinite values and zero-alpha pixels are missing data. Not all source metadata is preserved.
- Lunar/statistical exclusions differ from missing-data masks. Verify the center, radius and bright-limb exclusions before trusting radial enhancement.
- **Prominence saturation (%)** softens intense reds; default 65%, with 100% preserving source saturation. Use Prominences (EV) to reduce brightness independently. The mask is unchanged.
- PSB and final display images use a black backdrop. Filter layers retain transparency. Display products are not linear masters or scientific brightness measurements.
- Fast preview and native processing can differ because resampling changes noise and local statistics. Full-resolution verification is authoritative; it does not establish astrophysical reality or eliminate filter artifacts.
