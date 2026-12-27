# Experimental NoiseXTerminator

Open **Expert → Preparation → NoiseXTerminator**. Both passes start disabled. Each has independent **Intensity** and **Colour** controls, both defaulting to **0.50**. Setting both strengths to zero bypasses that pass.

## Windows setup

1. Install the [standalone RC-Astro tools](https://www.rc-astro.com/stand-alone-rc-astro-tools/) separately. Activate your NXT licence and install model 3.1 through RC-Astro.
2. Use **Browse** to select `rc-astro.exe` if EIP cannot find it on PATH. The selection stays on this computer. An explicit `EIP_RC_ASTRO` environment variable takes priority over the saved selection and PATH. On macOS EIP also checks `/usr/local/bin/rc-astro`.
3. Click **Test installation**. EIP sends a synthetic RGB gradient to the model and reports success or an error. This check uses no project images. EIP does not download, activate or update the model.

## Choosing the passes

- **Preprocessing** runs at native resolution on linear RGB after optional background correction, before enhancement. It requires a measured lunar boundary. Layer edits, zoom and export reuse the prepared image. Original RGB and automatic exposure retain their existing references.
- **Postprocessing** runs on the enhanced RGB composite after base tone mapping and RGB reconstruction, before final colour grading, dark structures, edge treatment and prominence recovery. Fast previews run at preview resolution. Use full-resolution PSB preview to assess the native result. EIP reuses the most recent matching preview when only later adjustments change. Exports compute the pass at native resolution.
- **Both** runs the two passes in sequence. Check for loss of fine streamers and colour. For a gentler starting point, try one pass with Intensity 0.00 and Colour 0.10.

Use **Calculate** when Auto Calculate is off. Choose **Inspect removed signal** under either stage to compare that stage's input and output. Grey means unchanged or excluded. Brighter values show what was removed and darker values show what was added. The viewer scales differences using the sampled 99th percentile. It never changes export.

## Source crops and saved projects

The [source crop editor](processing.md#source-crop) skips both external passes when calculating a new preview. Apply the crop to assess the enabled passes on the new working area. **View Original** bypasses postprocessing and keeps any preprocessing already applied.

[Version 5 projects](settings.md) retain both sets of controls. If postprocessing settings are absent, that pass defaults to off. The executable path stays on the local computer. Opening a fresh image resets both stages. An active section remains accessible at other control levels.

## Protection and output

The working array uses a single affine normalization across channels from the lesser of zero and the eligible minimum to the eligible maximum. Missing samples, verified coverage exclusions, lunar protection and the optional inner-limit core are excluded. The CLI receives temporary zeros there. In source units EIP retains the baseline through 8 pixels inside supported regions and increases the effect linearly to full strength at 32 pixels. These experimental distances reduce edge effects. They do not guarantee isolation. A changed placeholder can affect valid pixels hundreds of pixels away.

TIFF and JPEG include the selected passes. Layer packages include a Normal snapshot named **NXT Postprocessing** when the second pass runs. Hide it to reveal the editable layers underneath. The companion float sources retain the pre-NXT working data, including background equalization if selected. An NXT failure or cancellation during export prevents publication. Retry or explicitly disable the affected pass.

## Evidence and limits

A single full-resolution CoronaHDR experiment added curved neutral, red-only and blue-only profiles with widths 2, 6 and 14 native pixels. With intensity zero, colour 0.10 retained about 90–91% of faint red or blue contrast and nearly all neutral contrast. Colour 0.30 retained about 70–73% of faint colour contrast. These figures describe injected contrast in well-supported areas. Real filament preservation, the effect of strong colour gradients and other cameras remain unverified. Keep NXT off for quantitative analysis.
