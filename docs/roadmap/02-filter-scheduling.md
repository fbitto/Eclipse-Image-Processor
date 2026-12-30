# 02 — Safe progress with limited filter memory

[Roadmap and baseline](README.md) · v0.7.5 · Use 01’s accounting evidence

**Goal.** Finish workloads that fit sequentially even when a parallel batch cannot fit. Admit additional work only when its CPU and memory requirements fit. Keep output deterministic.

## Starting point

After [01](../performance-scheduling-results.md#memory-admission-under-pressure), `LayerEngine.batch_storage` waives the six preparation bytes per pixel for matching held observations. The formula below describes a cold batch. Use `test_reference_pressure_refusals` as the pre-change replay. Keep the output refusal and update the filter expectation only when the serial plan is proven feasible.

`core/layer_engine.py` already orders NAFE, WOW and ACHF ISO 01 early. Shared preflight currently reserves `(6 + 4 × pending layers) × pixels` bytes plus a check against the largest minimum scratch requirement. `core/layer_scheduler.py` scans for compatible work, supports variable NAFE levels and avoids overlapping guided WOW with native NAFE. `LayerReservation.claim` selects and charges work atomically. Preserve these foundations.

## Implementation sequence

1. Build a deterministic replay of the failed batch in 01. Split the fixed term into actually shared preparation and each pending pair of encoded image and alpha planes. Calculate the serial peak for a proposed order using accumulated retained outputs, current scratch and new output storage. Include output assembly after filters. Reject impossible retained footprints early.
2. When reserving all pending outputs up front is the sole blocker, reserve shared storage once and claim each job’s output with its scratch before submission. Convert its output claim into tracked storage as buffers publish. Keep enough room for the largest remaining job by checking the feasibility of the remaining serial order. Put memory-heavy jobs first when necessary. Do not double-charge cache hits.
3. Prefer existing priority and stable tie-breaking when feasible. Reduce NAFE level count to fit, down to one when necessary. Keep the current CPU-dependent upper bound of eight. Permit compatible partners when their combined claims fit. Preserve the existing exclusion for guided WOW and native NAFE. Never assume a submitted FFT pool can shrink immediately.
4. Re-evaluate the pending queue after completions and changes in available headroom. Wait only when another running job can release resources. Preserve cancellation and bounded waiting. If an idle queue cannot progress, return a precise diagnostic. Avoid busy loops, starvation and partially submitted batches.
5. Share the planning logic with the estimate simulator. Record selected worker counts, active and waiting filters, reason for waiting, required bytes, shortfall and release. Keep summaries readable by logging transitions and the existing periodic updates.

## Reproduction

Run `python scripts/benchmark_layers.py "$MASTER"` with the local master path in `MASTER`. Repeat with `--layers nafe rhef`, `--layers nafe wow` and `--layers nafe ael_iso_01`. Use a fresh process for cold runs and one engine for cache reuse. Record CPU, RSS, peak claims, starts, overlaps, output hashes and elapsed times. Compare identical recipes.

## Verification and handoff

- Run `PYTHONPATH=tests python -B -m unittest test_layer_scheduler test_layer_scheduling test_parallel_layers test_layer_engine test_cpu_memory test_export_estimate test_preview_cancellation`.
- Cover serial-only, valid pair, blocked first task, expensive late task, changing free RAM, cache hits, identical-cost jobs and single-core execution. Inject worker failure, submission failure and mid-filter cancellation. Ensure all futures have stopped before their storage is released.
- For every replay, verify the admitted claims never exceed the budget at dispatch. Require equivalent layer hashes and final pixels against serial processing. Measure throughput without a pass/fail time threshold.

Record the result, limitations and next action in the [session log](README.md#session-log). Continue with [03](03-compact-psb.md).
