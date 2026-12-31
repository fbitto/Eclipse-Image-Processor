# L2 — Profile and optimize NAFE, WOW and remaining bottlenecks

[Long-term plan](README.md) · [Session handoff](../README.md) · In progress, no assigned release

**30 December 2026.** The [first memory analysis](02-memory-analysis.md) covers NAFE followed by guided WOW on a 24 GiB Mac. The [first implementation trial](02-memory-analysis.md#nafe-implementation-trial) shortens NAFE input lifetimes and reuses observed support masks. The v0.7.5 numerical reference and scheduler claims remain the controls. Repeat the measurements on Windows before changing FFT policy. The [WOW Gaussian experiment](02-memory-analysis.md#next-experiments) remains open.

## Starting point

The scheduler supports per-filter scratch estimates, up to eight NAFE levels and CPU limits for compatible work. The [historical measurements](../../performance-scheduling-results.md) include optimization attempts that did not produce repeatable gains. Reproduce the current behavior before revisiting them.

The [ten-filter batch](../04-validation-results.md#full-size-ten-filter-batch) and [full exports](../04-validation-results.md#full-size-staged-exports) establish synthetic references for two NAFE level workers and one respectively. Both reproduced the same image and alpha hashes. Single-worker NAFE now sets the cold staged minimum. Reproduce the Windows report with actual worker counts and live memory before changing its FFT policy.

## Proposed work

1. Compare isolated NAFE, guided WOW, RHEF, ACHF ISO 01 and the complete ten-filter batch using `scripts/benchmark_layers.py`. Include the reference master, a smaller crop and a larger validated case. Capture FFT padding, level count, wavelet scales, valid fraction, workers, CPU usage, peak allocations and hashes.
2. Trace the simultaneous FFT buffers in `core/ael_nafe.py` and the guide, per-scale and temporary planes in `core/ael_wow.py`. Compare serial and allowed parallel counts. Investigate reuse or earlier release before raising concurrency.
3. Change one variable at a time. Compare at least three paired cold runs on the same host when practical. Measure cache-only opacity edits separately with `--curve-edit nafe` and `--curve-edit wow`. Include an interactive cancellation scenario.
4. Keep algorithm definitions, normalization, masks, support, filter order and bundled AEL notices stable. Any upstream algorithm change needs a separate attribution and numerical review.

## Evidence for completion

Require deterministic parity against the current serial implementation and established oracles. Check odd sizes, padded edges, missing samples, nonfinite values, sparse coverage and muted layers. Run `test_nafe`, `test_wow`, `test_wow_noise`, `test_wow_threads`, `test_layer_scheduler` and `test_preview_cancellation`. Keep only repeatable benefits in memory, responsiveness or elapsed time. No fixed speed target.

Update the [session log](../README.md#session-log) with results, outstanding risks and the next decision. Send validated measurements to [L3](03-estimates.md).
