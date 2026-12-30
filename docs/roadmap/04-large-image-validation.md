# 04 — Validate a complete 10,242 × 7,169 export

[Roadmap and baseline](README.md) · v0.7.5 · After the memory and PSB changes

**29 December 2026 · [Results and replay instructions](04-validation-results.md)** — Both [full-size synthetic exports](04-validation-results.md#full-size-staged-exports) passed with automatic admission on the 24 GiB Mac. Photoshop 2027 opened both PSBs and verified editable masks. All ten smaller real-master cases passed. The [repeatable pressure tests](04-validation-results.md#reproducible-pressure-checks) cover admission, NAFE concurrency and diagnostics. The full-size Affinity test, a real master at the larger size and Windows hardware remain unverified.

**Goal.** Demonstrate the full path from native RGB data through all ten filters to a verified layered PSB and its companion files. Distinguish application limits from editor limits and machine capacity.

The [Compatible normalization checks](04-validation-results.md#compatible-normalization-under-pressure) cover the GUI default on the real FITS master, cold single filters and a partially cached three-filter export. For the ten-filter benchmark below, retain Revised normalization. Use a separate run with `--normalization compatible` to check the default on Windows or macOS.

## Known evidence

The 5810 × 4587 graded master produced a 1,790,690,088-byte PSB with 18 layers and 13 masks. Affinity 3.3.4 also read a 2.33 GB synthetic PSB. The large writer benchmark at 10,242 × 7,169 exercised encoding and verification only. The original report of a 64 GB Windows machine failing during NAFE is a separate historical observation. Its actual source is not assumed to be available.

## Reconstruct the reference

1. On the 24 GiB Mac locate `226FFT_EIP_aesthetic.fits` and `226FFT_EIP_settings.json` together in CoronaHDR’s `HDR_output`. Use `gui.background_tasks.load_source` with automatic metadata. Verify shape 4587 × 5810 in array order, approximately 97.4% observed coverage and circle near (3167.49, 2486.85) with radius 273.64 pixels.
2. Use `scripts/benchmark_layers.py` and its `recipe(source, [])` for the ten-filter reconstruction. It includes NRGF, FNRGF, RHEF, MGN, ACHF ISO 01, ISO 04 and Angular, WOW, NAFE and Tangential Detail. Preserve valid and statistics masks and prepare parameters at native scale. The photographer’s original interactive settings were unavailable.
3. In request order, use each variant or filter name as its radial profile key. For zero-based index `i`, use radii 1, 2, 4 and 6 R with fractions `1 − .03i`, `.84 − .04i`, `.29 + .03i` and `.10 + .02i`. Keep 0 EV presentation. First run without grades or prominences, then enable both.
4. For the graded case use a 15-point-per-side automatic sky grid with exclusion radius 2 R. Set corona temperature 0.22, sky temperature −0.46, sky level 0.79, RGB offsets [0.33, −0.15, −0.22, 0.15], edge protection on, gradient strength 0.3 and angle 10°. Use original RGB for prominences at +3 EV, saturation 0.4, contrast 1.25 and edge softness 10 native pixels. Keep external postprocessing and Photoshop adjustment groups off for this reference.
5. Check full image, then full processing followed by a crop and crop-first processing. Reference rectangles are (2144, 1718, 2048, 1536) and (1119, 950, 4096, 3072) in x, y, width, height order. A full-processing crop must match the corresponding full-image rectangle. Crop-first statistics can differ.

## Exercise the larger canvas

- First run `python scripts/benchmark_psb.py --large --workers 10` on a suitable host with ample local scratch space. It creates a temporary writer fixture. Record available disk space and the result separately.
- Prefer a real local 10,242 × 7,169 RGB master with valid metadata. Otherwise build a deterministic synthetic scene at that exact size with a disk, red limb, radial streamers, background gradient, missing margins, nonfinite holes and seeded noise. Provide explicit geometry and coverage. Label the test synthetic and keep real-source validation open. Never silently upscale the smaller reference and call it native data.
- Estimate memory and disk first. Run the normal application export with automatic admission and a fresh destination. Keep the decoded original and every requested layer. Repeat on a larger-memory host when needed. Report refusal, partial success or unavailable hardware precisely. A fixed-budget harness can diagnose an issue but cannot satisfy the automatic-admission test.
- Record hardware, versions, source class, dimensions, filter settings, peak RSS and claims, cache state, worker counts, durations, temporary disk peak, output sizes and final reservations. Do not retain local paths in public reports.

## Verification and handoff

- Run `PYTHONPATH=tests python -B -m unittest test_export_safety test_export_crop test_psb_export test_psb_speed test_presented_export test_linear_export test_radial_profile`. Run large manual cases separately.
- Inspect RGB16 TIFF pixels and ICC, native JPEG dimensions and profile, float working source, validity, prominence image and mask, project reopen and all PSB channels. Compare the embedded composite against the TIFF exactly for this recipe. Verify layer names, blend modes, opacities, mask coordinates and counts. Check cancellation during filters, encoding and verification without overwriting existing files.
- Repeat the [native editor checks](../validation.md) in Photoshop and Affinity 3.3.4 where available. Do not test Affinity Photo 1.10.8. Report differences from the stored merged image separately from native save/reopen stability. Avoid universal claims from one machine.

Record the result, limitations and next action in the [session log](README.md#session-log). Hand the validation matrix to [06](06-release-readiness.md).
