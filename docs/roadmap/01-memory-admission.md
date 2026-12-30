# 01 — Memory admission under system pressure

[Roadmap and baseline](README.md) · v0.7.5 · Start here

**Goal.** Distinguish conservative accounting from genuinely insufficient memory. Preserve headroom for the OS, other jobs and an interactive preview. Do not solve an admission failure by disabling automatic limits.

## Evidence to reproduce

During the Affinity checks on the 24 GiB Mac, a 5810 × 4587 ten-filter export passed the initial 5.26 GiB output check, then failed at batch admission. The label said NAFE. A later attempt with some filters cached failed at output admission.

| Decision | Requested | Available for that claim |
| --- | ---: | ---: |
| Filter batch in the first attempt | 6061.7 MiB | 5423.4 MiB |
| Output after cache preparation | 5388.2 MiB | 4673.1 MiB |

A separate fixture generator with a fixed 7 GiB budget completed at a sampled 4474 MiB process peak. An earlier automatic run peaked at 5755 MiB. Different loads, concurrency and allocator histories matter. RSS, net allocations and reserved workspace measure different things. Neither run justifies a blanket reduction.

## Investigation and implementation

1. Reproduce the [reference recipe](04-large-image-validation.md) in a fresh process. Capture preflight, actual filter submission, preparation, PSB assembly, encoding, verification and companion writing separately. Repeat with cached filters and a competing preview. Record installed and available memory, tracked unique buffers, outstanding reservations, temporary estimates, effective ceiling, actual RSS and the failed claim.
2. Trace `MemoryBudget` in `core/memory.py`. Automatic admission normally uses the lower of 80% of installed RAM and tracked storage plus 90% of OS-reported available RAM. Deduct tracked and reserved bytes exactly once. Preserve explicit limits for deterministic tests, unavailable-metrics fallbacks, pinned sources and inactive-cache eviction. Treat pressure as a reason to reduce work. Avoid assuming that compressed or cached memory is immediately reclaimable.
3. In `LayerEngine.prepare`, distinguish the first queue label from the task setting the largest serial minimum. Log the actual limiting filter, shared preparation, pending outputs and scratch separately. Include the shortfall after eviction. Inspect publication of array views and transfers from fixed reservations to tracked arrays.
4. Identify non-overlapping allocations, including the snapshot, edge coverage, cached planes, grade data and companion outputs. Use fresh-process 10–20 ms benchmark sampling and an allocation lifetime model. Retain the existing safety margins for unknown cases. Tighten only terms supported by both measurements and allocation analysis.
5. Keep the forecast advisory and side-effect free. Use the same size functions in `core/export_estimate.py`, export preflight and runtime claims. Recheck live availability under the budget lock. If no safe schedule fits, report the limiting stage, deficit and useful options. Keep scheduling changes in 02.

## Constraints

Keep 100 ms internal application sampling and 15-second log updates. No fixed 7 GiB production default, forced swap, artificial machine-wide memory exhaustion, silent cropping or automatic loss of layers. Simulate low headroom through test doubles.

## Verification and handoff

- Run `PYTHONPATH=tests python -B -m unittest test_cpu_memory test_diagnostics test_export_estimate test_layer_scheduling test_export_worker`.
- Test exact fit and a one-byte shortfall, missing telemetry, falling and recovering headroom, multiple views of one allocation, cache eviction, competing jobs, failures and cancellation. Assert reservations return to the starting level and pinned data remains intact.
- Demonstrate a formerly overcounted safe job and an unsafe job with a clear refusal. If the measured case cannot safely fit, retain the refusal and identify the specific allocation to reduce. Compare baseline and revised layer hashes and RGB16 pixels. Record results in the performance guide.

Record the result, limitations and next action in the [session log](README.md#session-log). Continue with [02](02-filter-scheduling.md).
