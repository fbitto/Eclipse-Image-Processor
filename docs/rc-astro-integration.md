# RC-Astro integration handoff for Eclipse Image Processor

**Status — proposed experiment, 17 December 2026.** CLI capabilities were checked locally. Neither model has been evaluated on the eclipse masters. All settings below are test points. No image-quality gains have been demonstrated.

## Recommendation

Prototype NoiseXTerminator (NXT) first. Mild denoising before multiscale enhancement may reduce outer-corona grain and chromatic noise, but it may also erase faint filaments. Compare with EIP's existing WOW noise reduction and check whether combining them oversmooths detail.

Treat BlurXTerminator (BXT) as experimental. Seeing, registration residuals and varying exposure contributions can produce different effective point spread functions (PSFs) across the HDR stack. A single estimate may sharpen one region and introduce rings or false rays elsewhere. The installed BXT manual recommends a manual PSF for star-poor lunar and planetary images. Its suitability for eclipse data remains open.

Keep CoronaHDR calibration, registration, stacking, highlight recovery and both master exports unchanged. EIP already has coverage, limb protection, caching and native verification. A separate CoronaHDR derivative could be considered after validation. Avoid processing individual exposures or applying BXT to stretched or enhanced layers. Final cosmetic NXT would come too late to prevent noise amplification by the filters.

## Proposed processing path

1. Load the original linear master and matching CoronaHDR settings. Derive geometry, coverage, inner limits, prominence sources and reference measurements from the original. Preserve missing samples and the existing moving-limb exclusion.
2. After optional linear background correction, retain an untouched working baseline. Run optional BXT then optional NXT at native resolution on a separate copy before stretching or dispatching enhancement branches. Skip both on nonlinear inputs for this prototype.
3. Blend the processed copy with the baseline on eligible corona pixels only. Use baseline + amount × (processed − baseline), with amount from 0 to 1. Preserve protected pixels exactly. Check for model effects extending beyond mask edges. Defer radial blend controls until validated.
4. Feed the blend to the existing enhancement branches in [EIP's pipeline](architecture.md), including FNRGF, MGN, NAFE, WOW and ACHF where enabled. Keep composition, prominence recovery and presentation downstream. Reuse the same native result for preview and export.

## CLI and data contract

The [standalone RC-Astro CLI](https://www.rc-astro.com/stand-alone-rc-astro-tools/) runs independently of PixInsight. Local discovery found /usr/local/bin/rc-astro 2.6.7 build 687 with permanent licenses through BXT ML5 and NXT ML3. Check each host separately with `rc-astro --help`, `rc-astro bxt --help` and `rc-astro nxt --help`. License ceilings do not establish which models are installed.

- Discover the executable on PATH or by user selection. Use an asynchronous subprocess with an argument list, JSON diagnostics, explicit model version and unique output path. Record device, parameters and versions without account identifiers. Support cancellation and discard partial output.
- First test a 32-bit floating-point round trip with synthetic ramps, negative values, values above one, NaNs, infinities, gaps and RGB channel markers. Verify dimensions, orientation, channel order, scaling and clipping separately from model changes. Record and reverse any normalization. Block unsupported inputs if valid samples or mask boundaries cannot be preserved. Never fill gaps in delivered pixels.
- For CoronaHDR experiments use its external artifacts/scratch directory on Astro for intermediates and external artifacts storage for reports. Leave source folders and masters untouched. Cache by input digest, background preparation, masks, normalization, tool order, CLI and model versions, device and settings. Blend changes should reuse inference.
- Expose independent Expert toggles, both off by default. Persist parameters in projects. Older projects bypass both tools. Report missing executables, licenses, models and failed runs explicitly. Never silently export an unprocessed substitute for a requested result.

## Controlled comparison

Use one full-resolution master and matching coverage. Freeze background, downstream filters, masks, colour and presentation. Save the baseline, each result and signed differences at both preprocessing and final presentation stages.

| Run | Processing |
| --- | --- |
| A | Existing EIP baseline |
| B / C | NXT strength 0.30 / 0.50, one iteration |
| D / E | BXT nonstellar sharpening 0.10 / 0.25 |
| F | D followed by B |
| G | B followed by D |

- NXT's local defaults are 0.90 strength and two iterations. Separately test frequency separation with high 0.40 and low 0.10. Repeat A and B with WOW noise reduction disabled to isolate its contribution.
- Disable automatic BXT PSF estimation, stellar sharpening and halo adjustment. Use a measured stellar FWHM in native pixels from comparable optics and processing. If unavailable, sweep 1.5, 2.0 and 2.5 pixels as sensitivity tests only. Include a correction-only control.
- Inspect the full canvas and identical 100% crops of prominences, lunar limb, inner loops, middle-corona filaments, faint outer streamers, coverage seams and corners. Record noise in fixed quiet regions, edge overshoot, filament continuity, runtime and peak memory. Check removed signal and new detail against independent exposure subsets where possible. Mark unsupported features as unverified. Reject candidates with new rings, false rays, lost reproducible structure or changed protected pixels even if average noise improves.

## Delivery sequence and acceptance

1. Build a standalone comparison script before GUI work. Review the native comparisons and report each tool's limitations separately. Advance only candidates that pass the checks above.
2. Add the optional preprocessing stage, cache and cancellation, then Expert controls and project persistence. Use deterministic synthetic tests and a fake CLI for bypass, invalid outputs, cancellation, missing dependencies and cache invalidation.
3. Verify identical disabled-path pixels, unchanged source hashes and masks, project reopen, native preview agreement and TIFF/JPEG and layered exports. Check dimensions, bit depth and presentation. Keep both tools opt-in pending real-image review.
