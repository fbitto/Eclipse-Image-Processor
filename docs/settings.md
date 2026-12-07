# Processing settings JSON

Only **version 4** is accepted. Other schema versions and unknown controls are rejected; explicitly supported optional/retired keys have documented compatibility handling.

Save Settings Only writes controls and a source reference without running filters. Image export writes the same reloadable settings after TIFF/JPEG. Open Image / Settings restores the referenced original source and settings; pixels and numerical caches are not embedded.

## File envelope

`core/project_settings.py` owns the envelope:

| Field | Meaning |
| --- | --- |
| `format` | `eclipse-image-processor-settings` |
| `version` | Integer 4 |
| `source` | Absolute source path |
| `source_relative` | Relative source path, preferred on reopen; new writes use portable forward slashes; null across Windows drives |
| `settings` | Validated GUI snapshot |
| `parameters` | Numerical parameter receipt |
| `display` | Display receipt; not a second set of GUI controls |

The source must exist and cannot itself be JSON. The reader limits files to 2 MiB. Writes reject nonfinite JSON numbers and publish through a same-directory temporary file, fsync and replace. The image and JSON can move together using the relative source path, with the absolute path as fallback. Older Windows relative paths containing backslashes are also tried with portable separators; literal local paths are checked first.

## Relocating a missing original

If neither saved source path exists, the GUI validates the saved controls before opening **Locate original image**. Select the relocated original or an identical copy; loading continues through the normal image decoder and source-size-aware recipe restoration. JSON files cannot be selected as replacement images. Cancelling leaves the current image, controls and pending work unchanged.

The original JSON is not rewritten by loading. The active source path becomes the selected file; saving settings or exporting a new recipe records that location. The source pixels remain external to JSON, and selecting a different image is not automatically checked against an original content hash.

The core reader remains usable without a GUI: missing sources raise `MissingSourceImage`, a `FileNotFoundError` subclass carrying the saved source and settings. An explicit `source_override` selects a replacement without silently falling back to another image.

## GUI snapshot

`gui/project_settings.py` validates these top-level settings keys: `background_samples`, `controls`, `sections`, `geometry`, `auto_calculate`, `ui_mode`. The mode is `basic`, `standard` or `expert`; older v4 snapshots infer Standard or Expert from their Advanced checkbox.

- Controls identify widget kind and value; combo boxes also carry validated text/index information. Slider values use raw integer ticks, not formatted physical-unit labels.
- Non-filter/global controls are required. Filter controls and sections can be omitted: filters reset to prepared defaults first, absent filter sections remain disabled, and absent ACHF Include flags remain unchecked. Previous-image edits are never inherited for omitted filters.
- Geometry contains finite numeric strings for x, y and radius, including decimals, with positive radius. Their original text is preserved on reopening. Section states and auto-calculation are booleans. Geometry section state is required.
- Background samples are null or a list of native integer coordinate pairs, at most 5000 points.

Explicit values must match supported controls and types. Slider restoration respects current bounds, with the supported dynamic upper bounds for FNRGF maximum radius/MGN sigma. Image-dependent WOW limits use the referenced source's dimensions, even when a different image is currently open. Restoration uses two passes for linked slider bounds and rolls widgets/ranges back if restoration fails. Use a generated current JSON as a template rather than inventing control identifiers.

The PSB-preview toggle, exposure and export options are saved. Existing v4 recipes without the toggle restore it enabled. Disk-overlay visibility, zoom and View Original remain transient. Source load resets the red circle/cross to visible.

Directly loading another image is a separate action from restoring JSON: it retains current filter settings and active/include flags, detects new geometry and regenerates background samples. First-load defaults are listed in [layer composition](layer-composition.md).

Basic now permits FNRGF and Tangential. Its reviewed six-layer starter applies only to the first direct image load in Basic, after image heuristics. Restoring JSON never applies that starter: omitted filters remain disabled and optional missing controls keep their compatibility defaults. Switching control levels retains eligible settings rather than resetting them to the starter.

## Export failure boundaries

Settings-only publication is atomic. Image export writes layers first, TIFF/JPEG next, JSON last. Failure at a later stage can leave previously completed outputs; the complete multi-file export is not a single atomic transaction. The JSON is a recipe for the original source, not an instruction to reprocess its rendered output.

The retired adaptive ACHF `sl_achf_background` control is ignored when opening existing v4 recipes and omitted when saving. Background retention remains available to direct numerical API callers, outside GUI detail-layer construction.

RHEF/FNRGF ring-width ticks now denote native pixels. Reopening an older v4 recipe retains its raw ticks but recalculates under the corrected units; earlier preview-pixel RHEF and target-pixel FNRGF previews are not reproduced. MGN and AEL isotropic fast previews omit unresolved subpixel bands; their native recipes are unchanged.

`chk_statistics_separate_ael` records the opt-in experimental AEL statistics/output policy. Missing fields default off. The mode retains observed positive operator samples while restricting ACHF radial fits and display statistics, rather than reconstructing missing pixels.

The optional Expert `combo_nrgf_partial_annuli` selector stores legacy shared-angle chaining (index 0, `chain`) or the EIP anchored variant (index 1, `chain_anchored`). New sessions and filter resets use anchored chaining. Older v4 recipes without this control use legacy chaining, even if the preceding image used anchoring. Hiding Expert controls retains the selected algorithm. The numerical receipt records `nrgf_partial_annuli`; layer normalization receipts also identify the anchored revision and per-run fallback. The settings envelope remains version 4.

Exports now use the PSB presentation for TIFF/JPEG regardless of the viewport toggle. Exposure affects all display products, and GUI export includes a separate float32 working-source package. Existing recipes keep their raw controls but recalculate under this corrected output contract. The optional Larson–Sekanina log input selector defaults to linear when omitted.

## Prominence control compatibility

Prominence contrast is optional in older v4 recipes and restores to 1.0 when omitted. The new-session exposure is 0 EV; legacy recipes preserve saved negative EV values, including the historical −2 EV fallback when the exposure field is absent. Basic and Standard exposure edits cover 0…+5 EV, while Expert permits −3…+5 EV. A saved negative exposure remains active when switching to Basic or Standard, with a visible notice; moving the limited-range control explicitly replaces it. Mode changes do not alter exposure or hidden contrast. Preview and export use that same saved exposure and contrast.

## NAFE compatibility

The optional `sec_nafe`, `combo_nafe_sigma`, `combo_nafe_window` and `sl_nafe_*` controls use the existing version-4 envelope. Older recipes without them restore NAFE disabled, automatic residual-MAD sigma, multiplier 12, noise region 4 reference radii, residual guide sigma 4 native pixels and window 129. Manual `nafe_sigma` uses working linear input units; automatic mode records null in the parameter snapshot and the effective measured sigma in the layer receipt. `nafe_scale` identifies target/native resolution for the window and residual guide. Hidden Expert values persist. See [NAFE](nafe-ael.md) for noise fallbacks and the approximate-preview contract.

## General and corona colour controls

The optional `chk_neutral_grade` enables an independent sky/corona display grade using `background_samples`. Its sliders are `sl_corona_temperature` and `sl_sky_temperature` (−100 to 100, both default 0) and `sl_sky_level` (60–140, default 100). Recipes without these controls use the neutral defaults. The retired `chk_calibrate_colour` setting is ignored. Legacy warmth and green settings retain their values while the grade is active. The grade reuses the robust sampled RGB plane fit, measures a corona reference from 1.05–1.6 disk radii, and applies separate display deltas above the existing detail layers. If the regular grid cannot support a fit, the grade retries at 25 samples per row using the same exclusion radius. This retry leaves the saved points and grid setting intact. Edited sample lists are used as supplied. Reduced preview recalculates the fit from the reduced image. Use native preview to inspect the export result.

`sl_warmth` retains the existing Corona warmth percentage. Optional
`sl_general_warmth` (integer 0–100, default 0) and `chk_reduce_green_sky`
(boolean, default false), and optional `sl_green_reduction` (integer 0–100, default 75) are presentation settings. Older version-4 recipes
restore warmth to 0, green enablement to off and green strength to 75% while retaining their saved corona value.
Direct image loads reset both new controls. All modes expose them for RGB input.
General warmth precedes additive corona warmth and sky-only green suppression;
changes reuse numerical filters. Sky masks use the untinted presentation and
native sky-sample coordinates. A failed sky fit bypasses only the masked stages.

AEL WOW noise reduction is saved as raw slider ticks in `sl_wow_noise_reduction` (0–50, displayed 0–5). Missing controls reset to 0. The numerical `wow_noise_reduction` value enters the WOW cache signature and exported recipe. Other WOW backends ignore it and retain its saved value.

`combo_normalization_mode` is an optional v4 selector: Compatible (default) or Revised (experimental), collected as `normalization_mode`. Missing fields reset to Compatible. The choice is retained across UI levels and participates only in affected ACHF/Tangential/continuous-FNRGF caches and their export recipes. See [revised normalization](revised-filter-normalization.md).

Tangential's optional `combo_tangential_encoding` control collects `tangential_encoding=normalization` (default) or `source_relative`. Missing fields reset to the original mapping. The source-relative choice overrides the global normalization selection for Tangential only, participates in its numerical cache/recipe, and records empirical reference/noise metadata. See [source-relative contrast](tangential-source-relative.md).

AEL ACHF's optional per-variant `encoding` and `contrast` controls select Follow filter normalization (default) or Bounded signed contrast. Missing controls reset to Follow and the qualified bounded gain limit (ISO01 2×, ISO04/Angular 4×). Bounded mode overrides global normalization for that variant only; unused contrast is excluded from Follow caches. See [bounded contrast](achf-bounded-contrast.md).

The **Reset Filter Settings** button beside Controls asks for confirmation, then restores the selected mode’s filter parameters, opacities, activations and statistical settings, including hidden controls. Image-dependent defaults use the current image and disk geometry. Geometry, background correction, Appearance (including DSE), and export settings remain unchanged. Auto Calculate schedules a refresh; manual mode requires Calculate.
