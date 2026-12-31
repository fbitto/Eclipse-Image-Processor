# Eclipse Image Processor v0.7.6

## Preparing an image

- Expand or collapse each sidebar group independently. The preview controls wrap on narrower windows.
- Draw a source crop in **Prepare Image**, then use **Center on Sun** to move it without changing its size. Check the framing before applying it.
- Crops use a **15 × 15** automatic sky grid. Full images retain **5 × 5**. Check [sky samples](processing.md#keep-enough-sky-for-the-fit) when little sky remains around the corona.
- **Estimate…** displays expected export time, peak memory and disk requirements immediately. It checks free space on the source drive without asking for a folder or writing files.

## Editing the corona and prominences

- [Radial contrast](processing.md#radial-contrast) lets you reduce NRGF and FNRGF contrast near the Sun independently of layer opacity. The project keeps the curve. Layer exports apply contrast to the pixels and retain editable opacity masks.
- Inspect CoronaHDR coverage and compare the moving lunar outline with the solar reference. [Lunar Limb Protection](processing.md#lunar-limb-protection) offers an optional transition up to 2.5 native pixels. **Soft lunar limb** preserves more nearby texture. **Smooth start** reduces the effect of the circular solar cutoff.
- [Natural prominences](processing.md#natural-prominences) lifts bright cores using original RGB. Compare **Fine tones** for slightly greater separation. It starts off and can reveal more noise. The [limb inspector](processing.md#inspect-prominences) shows native regions, the unwrapped limb and hold-to-compare views. Original rendering remains available.
- [NAFE](roadmap/long-term/02-memory-analysis.md#nafe-implementation-trial) releases input buffers earlier and shares masks to reduce peak memory demand. Automatic memory admission remains active.

## Before exporting

Check fine details at 100% after native processing completes. [Troubleshooting a remaining artifact](processing.md#checking-a-remaining-limb-artifact) covers faint RHEF rings, color clipping outside prominence selection and black gaps already present in the input. Keep the EIP project to revise baked adjustments. Missing observations remain empty.

[L7.20–L7.23 validation](roadmap/long-term/07-23-validation.md) added research tools and regression coverage. Processing defaults and presets are unchanged by these studies.

## Compatibility

Keep a separate copy of your [project](settings.md) for older versions. v0.7.5 rejects projects containing the new radial contrast field. Clear both contrast curves with **Uniform** and reset Lunar Limb Protection to zero before saving for an older version.

The macOS DMG is for Apple Silicon and has an ad-hoc signed app without Apple notarization. The standalone Windows x64 executable is unsigned.
