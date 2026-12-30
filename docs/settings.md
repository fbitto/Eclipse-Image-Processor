# Processing settings JSON

[Back to the README](../README.md) · [Source crop](processing.md#source-crop) · [Export crop](psb-export.md#crop-for-export)

## Reopen a project

**Save Settings Only** writes a project without running filters. **Export Final Image** includes a project beside the rendered files. Open either JSON with **Open Image / Settings** or drop it on the window. EIP loads the original image, restores the working area and applies the saved controls. The opening crop prompt is skipped.

EIP accepts **project version 5**. The project version is independent of the application version. Use the application that created an earlier project to reopen it, or open the original image and save a new project. Changing the version number by hand cannot supply missing geometry or controls.

Keep the original image and any matching CoronaHDR metadata. The JSON contains references and settings. It contains no image pixels, preview cache or calculated filter layers. A rendered TIFF and a layer folder’s `recipe.json` serve different purposes and cannot replace the original project inputs.

### Automatic recovery

In the development build, EIP saves a local recovery JSON after about 1.5 seconds of inactivity following a recorded change. It keeps one snapshot per running instance in the application data directory under `recovery/`. The snapshot includes the original path and project controls. The original image and any required companion must remain available. History and A/B slots last only for the open image.

After an interruption, use **Recover…** above the image and choose **Restore** by timestamp and source name. Save the recovered settings in your project folder. Use **Discard** to remove the old snapshot once the saved project reopens correctly. A normal exit removes the current session’s temporary snapshot. Closing normally still requires **Save Settings Only** or an export to keep your work.

Projects with radial edits add an optional `radial_profiles` field to version 5. Each filter or ACHF variant stores an enabled flag and pairs of solar radii and fractional opacity. Projects without this field open with uniform opacity. Earlier builds reject the additional field. Portable filter presets have their own `eip-filter-preset` format and open through **Presets**.

## Opening a CoronaHDR master

EIP also recognizes the CoronaHDR companion format `coronahdr-eip`, version 1. Opening this file starts a **new image**, including the usual source crop prompt if enabled. To continue previous EIP edits, open the JSON saved by EIP.

For example, keep `Eclipse_EIP_settings.json` beside `Eclipse_EIP_aesthetic.fits`. Direct opening requires one entry in `filter_data` naming a regular, adjacent FITS or TIFF master with the same prefix and an `_aesthetic` or `_scientific` suffix. If the file lists several masters, open the desired image directly. Companion files can be up to 64 MiB.

EIP checks the master’s SHA-256 and canvas before using its geometry and coverage. Direct image loading can continue without verified metadata. A project that uses CoronaHDR coverage requires matching coverage and moving-limb data. Conservative boundary mode also requires the same filter margin. See [solar and lunar references](processing.md#solar-coordinates-and-the-lunar-boundary).

## Relocating a missing original

Move the project and source together, preserving their relative locations. EIP checks the relative path first, including Windows path separators, then the absolute path. If both fail, the app validates the settings and offers **Locate original image**. Select the same image or an identical copy. EIP checks saved crop dimensions but does not generally verify a replacement image by hash.

Cancel to keep the current work. Opening a relocated image leaves the JSON unchanged. Save the settings again to record its new location. For numerical callers, `read_settings` raises `MissingSourceImage` and accepts an explicit `source_override`.

## Crop and sky sample coordinates

All coordinates are in native pixels with the origin at the top left. The two rectangles use different origins.

| Saved field | Meaning |
| --- | --- |
| `source_crop` | Working rectangle in the original image, with the original width and height. The minimum size is 4 × 4 pixels. |
| `export_crop` | Output rectangle relative to the working image. Mode `full` processes the working image first. Mode `first` calculates filters on the selection. |
| `paused_export_crop` | Saved output rectangle in original coordinates. While paused, export uses the whole working image. |
| `background_samples` | Active manual sky positions as working-image pixel pairs, or null for automatic positions. |
| `hidden_background_samples` | Manual positions that no longer fit, stored as original order, original X and original Y. Active and hidden samples together are limited to 5,000. |

For a source crop starting at (800, 600), an export crop starting at (120, 40) begins at (920, 640) in the original. EIP shifts the active rectangle when you move the working frame. If the export rectangle falls partly outside the source crop or matches it exactly, EIP pauses it. Expand the working frame to surround it with extra space on at least one side to restore it. **Reset** in the export controls clears an active or paused rectangle.

The project can store the last export mode. Each cropped export asks again and initially selects full working image processing. The crop editor’s undo history, preview brightness, zoom and filtered previews last only for that editing session. The preference to skip **Prepare Image** is saved locally.

## File envelope

`core/project_settings.py` reads EIP project files up to 2 MiB. Settings-only saves reject nonfinite JSON values and replace the destination through a temporary file in the same directory. See [export publication](psb-export.md#verification-and-publication) for multi-file exports.

| Field | Meaning |
| --- | --- |
| `format` | `eclipse-image-processor-settings` |
| `version` | Integer 5 |
| `source` | Absolute original image path |
| `source_relative` | Portable path relative to the project, or null when the paths are on different Windows drives |
| `settings` | GUI state used for restoration |
| `parameters` | Numerical settings recorded with the project |
| `display` | Presentation settings recorded with the project |

## GUI snapshot

`gui/project_settings.py` validates the required fields below plus the optional crop and hidden-sample fields listed above. Generate a project with EIP to obtain valid widget names and values.

- `geometry` stores the solar center and positive radius as finite numeric strings. The displayed coordinates may be rounded while the stored values retain precision.
- `limb` stores the lunar boundary mode, ellipse axes, measured model, coverage choice and emission protection. Solar and lunar geometry are independent.
- `controls` records widget type and value. Sliders store integer ticks. Combo boxes store both the index and text. The PSB option keeps its original Photoshop label in version 5 files so older readers still recognize the format. EIP checks linked ranges against the restored working image.
- `sections` stores expansion and activation. Individual ACHF inclusion flags live in `controls`. Expanding a card leaves its activation unchanged.
- `background_samples`, `auto_calculate` and `ui_mode` restore sky sampling, calculation behavior and the Basic, Standard or Expert level.

## Restoration defaults

Loading a project restores its saved choices, including hidden controls. It does not apply the [first-image Basic starter](processing.md#basic-starting-preset). EIP resets omitted filter sections to inactive and rejects unknown controls except for explicitly supported retired fields. The following defaults apply to optional fields missing from an otherwise valid version 5 project.

| Missing setting | Restored behavior |
| --- | --- |
| NRGF partial rings or isotropic ACHF edges | Legacy shared-angle chaining or Classic edges. New projects and resets use Multi-anchor and Unbiased. |
| Filter normalization and contrast overrides | Compatible normalization. Tangential and AEL ACHF follow the shared mapping. |
| NAFE controls | Automatic noise estimate, multiplier 12, outer region starting at 4 R, 4 px noise smoothing and a 129 px window. [NAFE details](nafe-ael.md) |
| AEL WOW noise reduction or experimental support separation | Noise reduction 0 and separation off. |
| NoiseXTerminator pass | Off when its complete group of controls is absent. The executable path stays on the local computer. [NXT setup](noisexterminator.md) |
| PSB preview or neutral color grade | Preview enabled and neutral grading enabled for RGB. Channel alignment and atmospheric gradient correction start off. |
| Original prominence controls | Layer off, exposure −2 EV when omitted, contrast 1, saturation 65% and edge softness 3 px. New sessions start at 0 EV. |

Zoom, disk overlay visibility, **View Original** and the prominence inspection view are temporary. **Reset Filter Settings** asks for confirmation and restores the current level’s filters and statistics while preserving geometry, crop, background, appearance and export choices.
