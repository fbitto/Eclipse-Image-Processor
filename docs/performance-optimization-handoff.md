# Performance optimization handoff

> Historical plan. For new work, use the [current roadmap](roadmap/README.md). The earlier runtime target below has been retired.

**Planned work · 25 December 2026 · EIP 0.7.3**

Start with **memory estimates and filter scheduling**. Aim to bring the median time for ten full-resolution filters down to 120 seconds on the reference Mac. The logged run took 166.744 seconds, so the gap is 46.744 seconds. Preserve image quality, resolution, numerical behavior and memory safety even if the target remains out of reach.

## Reproduce the baseline first

Use the 10-core Apple Silicon Mac with 24 GiB RAM. The reference session used Python 3.14.11, NumPy 2.5.5 and SciPy 1.18.1. Keep the master and its companion together in your local CoronaHDR output folder.

- Load `226FFT_EIP_aesthetic.fits` at 5810 × 4587, three float32 channels, with `226FFT_EIP_settings.json`. Check the 97.394% valid coverage and disk geometry near (3167.49, 2486.85), radius 273.64 px.
- The CoronaHDR companion provides geometry and coverage. It does not establish all interactive EIP filter settings. Recover the ten layers below, record unknown values and save a separate EIP settings snapshot for repeatable comparisons. Keep source files, snapshots and generated images out of version control.
- Use the application loading and parameter preparation paths. [The existing CPU benchmark](../scripts/benchmark_cpu.py) provides a fresh-process pattern. Verify its input handling before using it with RGB FITS and companion metadata.
- Before editing the scheduler, capture three cold-cache runs in fresh processes. Record the working tree revision and local changes, settings, CPU load and available memory. Use the same setup for three runs after implementation. Avoid overlapping benchmarks or test runs.

### Reference measurements

The session beginning at 19:52:27 recorded full-resolution **Preview #29** followed by **Render snapshot #30**. The target measures the filter batch alone. Preview #29 took 167.694 s including composition. The subsequent presentation took 5.510 s. This session did not time file export.

| Filter in observed start order | Elapsed seconds | Estimated scratch, GiB |
|---|---:|---:|
| NAFE | 66.142 | 6.28 |
| WOW | 49.804 | 3.73 |
| RHEF | 9.024 | 3.24 |
| ACHF Angular | 4.825 | 2.78 |
| ACHF ISO 04 | 7.446 | 4.82 |
| Tangential | 5.452 | 4.86 |
| MGN | 6.067 | 3.97 |
| FNRGF | 4.900 | 5.16 |
| NRGF | 10.095 | 4.77 |
| ACHF ISO 01 | 16.837 | 4.82 |

EIP averaged 52.4% of machine CPU. Sampled process RSS peaked at 7.59 GiB during Preview #29 and 7.86 GiB during presentation. The batch reserved 8.60 GiB including a 7.46 GiB scratch pool. NAFE left 1.18 GiB in that pool, below the smallest pending estimate of 2.78 GiB. Only RHEF and ACHF Angular overlapped WOW, one after the other.

NAFE ran 722 convolutions across 723 intensity levels with five level workers and a 6000 × 4800 padded FFT. Process RSS rose from 3.21 to 6.13 GiB during NAFE. The 2.92 GiB increase is a profiling clue. Allocator reuse, shared buffers and short-lived peaks make it unsafe to use this number alone as the reservation.

## Implementation order

### 1. Calibrate reservations

- Profile each filter separately in a fresh process. Sample RSS every 20 ms during benchmarks and record the starting RSS, peak, incremental peak, elapsed time and CPU use. Keep the existing application sampling cadence and 15-second user-facing updates.
- Analyze which allocations coexist at each stage. Include masks, sorting and interpolation arrays, FFT padding and native workspaces, guide buffers, tile halos, concurrent worker temporaries and retained outputs. Separate shared costs from per-filter scratch and count each allocation once.
- For each validated configuration use 1.25 times the larger of modeled peak scratch and measured incremental peak on the same accounting basis. Scale estimates with dimensions, padding, settings and worker count. Retain conservative estimates for unvalidated cases. Never lower a reservation based on a concurrent process RSS sample alone.
- Preserve the adaptive limit in [MemoryBudget](../core/memory.py), including the 80% installed RAM ceiling, available-memory check, cache eviction and fallback when system metrics are unavailable.

### 2. Admit compatible filters dynamically

- In [LayerEngine](../core/layer_engine.py), replace the fixed batch scratch pool with incremental admission. Reserve shared preparation and output storage once. Atomically claim each filter's scratch before submission and release it after completion, cancellation or failure. Avoid charging direct-layer reservations again inside a batch.
- Reevaluate the queue after each completion. Check available memory again when blocked by another job. Wait only while a reservation can be released, keep waits cancellable and report an actionable memory error if no eligible job can progress. Never retry a failed numerical operator.
- Evaluate alternative NAFE worker counts alongside pending layers. Compare measured combined wall times and CPU use. Prefer a faster compatible pair over maximizing NAFE workers. Keep two simultaneous full-resolution filters as the default. Test three separately and enable only with a repeatable improvement and safe memory use.
- Use this initial priority order, highest first — NAFE, WOW, ACHF ISO 01, NRGF, RHEF, ACHF ISO 04, MGN, Tangential, FNRGF, ACHF Angular. Skip blocked filters and reconsider deferred work first when resources return. Keep composition and export order independent of completion order.
- Preserve cancellation propagation, worker cleanup, cache identity and the shared ACHF profile. Check that the CPU budget inherited by nested workers reflects active layers.

### 3. Expand NAFE concurrency

Raise the large-image limit in [NAFE](../core/ael_nafe.py) from five to eight level workers. Keep the two-level default below four million pixels. Respect available cores, padded workspace estimates and the existing physical-memory guard. Benchmark four, five, six and eight workers alone and alongside compatible filters. Retain fallback down to one worker. Let FFTs use released CPU capacity within the admitted workspace. Preserve bounded submission, ordered interpolation, masks and convolution count.

### 4. Explain scheduling decisions

Add a distinct, colored `[SCHEDULER]` category through [diagnostics](../core/diagnostics.py) and the [session log](../gui/status_log.py). Log transitions immediately and summarize ongoing work every 15 seconds. Keep Copy All and Save Log… available without automatic persistence.

- Record admission, completion, CPU shares, NAFE worker reductions and released reservations.
- For waiting layers show the reason, requested scratch, available scratch, additional bytes required and elapsed wait. Distinguish CPU limits from memory limits. Suppress duplicate messages while nothing changes.
- Compare estimates with sampled process growth and flag overlapping measurements. Summarize time with multiple filters active, average CPU use and longest filters. Distinguish unreserved budget from system RAM available.

## Verification and release decision

- Run `QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v` from the repository root. The previous suite passed 672 tests. Add regression cases for the new behavior.
- Simulate 8, 16, 24, 32 and 64 GiB machines, changing available memory, constrained admission, single-worker fallback, simultaneous jobs, cancellation, submission failures and operator exceptions. Confirm reservations and pins are released and partial layers never enter the cache.
- Reproduce the logged queue under a constrained budget. Verify overlap when a pair fits, accurate shortfall reporting when it cannot fit, earlier ISO 01 scheduling, and eventual completion of deferred filters.
- Compare per-layer image and alpha hashes, final composition and source immutability. Require exact masks and deterministic outputs. Use existing numerical tolerances for FFT rounding and report maximum differences. Verify full-resolution preview and a separate layered PSB export, including TIFF dimensions, bit depth and companion JPEG.
- Report all three before and after runs, median filter time, peak RSS, CPU use, overlap, swap activity and any deviations from the reference settings. Treat 70–85% average CPU as a diagnostic goal. Select the fastest safe configuration with no numerical regressions or new memory failures. Report the measured gap if the median exceeds 120 seconds.

Keep filter mathematics, user settings, file formats and dependencies unchanged. No new manual performance controls are planned. Update the [architecture guide](architecture.md) and [NAFE notes](nafe-ael.md) when implementation and measurements are complete.
