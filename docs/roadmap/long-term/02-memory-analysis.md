# L2 — Memory during NAFE and guided WOW

30 December 2026 · [L2 brief](02-filter-performance.md) · [Large export baseline](../04-validation-results.md#crop-first-on-the-73-megapixel-master)

On the 4096 × 3072 crop, the original [NAFE](#inverse-fft-overlap) reached **2063 MiB** in native allocations with eight inverse transforms in flight. [Guided WOW](#what-overlaps) reached **699 MiB** during Gaussian smoothing. The [NAFE implementation trial](#nafe-implementation-trial) measures the effect of shorter input lifetimes and shared masks. The [pressure model](#windows-and-macos-admission-model) explains why fewer levels may run when available memory is low.

## Measurement boundary

The numerical reference is v0.7.5 (`23c7217`). The initial measurements below precede the implementation trial. The probes run only in the developer benchmark. Timings are observations. There is no processing-time target.

The host was a 10-core M4 Mac with 24 GiB, Python 3.14.11, NumPy 2.5.4, SciPy 1.18.1, OpenCV 5.0.0 and psutil 7.2.2. Memray 1.21.1 ran in a separate environment using the same numerical packages. The [package build](../06-release-readiness.md#verified-github-packages) used its own dependency resolution. Measurements here describe source runs on this host.

Each cold run loaded the source in a fresh process. The interval covers `LayerEngine.prepare` with automatic memory checks, from a cold cache through encoding image and alpha. Rendering, cached curve edits and export are separate. The original RGB, luminance and preview remain loaded. A crop is a view in native coordinates. Processing statistics and coverage follow that crop. This benchmark excludes GUI snapshot copies and PSB staging.

| Workload | Selection (x, y, width, height) | Purpose |
| --- | --- | --- |
| Real CoronaHDR FITS | 2144, 1718, 2048, 1536 | Smaller native crop below the four-million-pixel threshold |
| Synthetic RGB, 10242 × 7169 | 3380, 1977, 4096, 3072 | Primary crop-first comparison, 94.58% valid |
| Same synthetic RGB | 2703, 1513, 5450, 4000 | Larger crop |
| Real CoronaHDR FITS | Entire 5810 × 4587 | Reference master, 97.39% valid |

### Reading the numbers

- **Named storage** counts live ndarray roots at Python line boundaries. Each ID is assigned once per backing array. Views, mirrored taps and reused planes add aliases. A weak reference reports the last release. Times are first observation and observed release, with the first observing thread, shape, dtype and line. Queued results remain visible even after their worker returns. Arrays already live before preparation are subtracted in the phase tables.
- **Native peak** is Memray's high-water mark for allocations made inside the interval. Its native stacks include NumPy, FFT and OpenCV allocations that Memray can intercept. It overlaps named storage. Never add the two. The line probe misses temporaries within expressions and library-private storage. It can change thread overlap, so the two probes run in separate processes.
- **RSS** is the whole process sampled every 20 ms. Growth is sampled peak minus starting RSS. Sampling can miss short spikes. Reclaimed pages, library caches, allocator reuse and pre-existing storage prevent a direct reconciliation with live bytes. A job can end below its starting RSS while still retaining the source and completed layers.
- **Claim** covers scratch plus the cold preparation and output allowances of six and four bytes per pixel respectively. It excludes previously loaded images. A worker cap can only reduce the scheduler's normal choices. The installed RAM ceiling and live headroom remain active.

## NAFE

The default AEL recipe used automatic residual MAD noise estimation, a native 129-pixel window and a 0.005 intensity step. The 4096 × 3072 selection produced 616 levels and 615 intensity convolutions on a 4320 × 3200 grid. The initial normalization convolution is separate.

### Worker comparison on the primary crop

All sizes below are MiB. CPU is the share of the ten-core machine. Each capped row is a cold observation. The optional cap restricts levels in flight, leaving the FFT thread budget to the existing scheduler.

| Level workers | Claim | Peak RSS | RSS growth | End RSS | CPU |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1169.6 | 3972.4 | 718.1 | 2764.0 | 10.1% |
| 2 | 1433.3 | 4183.5 | 928.2 | 2958.5 | 19.6% |
| 4 | 1960.6 | 4791.2 | 1537.4 | 3174.4 | 38.3% |
| 6 | 2487.9 | 5129.6 | 1875.5 | 3510.5 | 56.2% |
| 8 | 3015.3 | 5512.5 | 2258.7 | 3501.9 | 73.8% |
| Automatic (8) | 3015.3 | 5503.0 | 2249.1 | 3430.0 | 73.5% |

### Inverse FFT overlap

At the eight-worker native peak of **2063.42 MiB**, Memray attributed the following simultaneous allocations to the level computation. Each row describes distinct storage. Only the last row aggregates several sites.

| Allocation | One level, MiB | Eight levels, MiB |
| --- | ---: | ---: |
| Weighted float32 input, 4096 × 3072 | 48.00 | 384.00 |
| Complex64 spectrum, 2161 × 3200 | 52.76 | 422.07 |
| Native DUCC complex workspace in the inverse transform | 52.76 | 422.07 |
| Inverse float32 output, 4320 × 3200 | 52.73 | 421.88 |
| Shared storage and other live allocations | | 413.40 |

The four overlapping planes require **206.25 MiB per active level** at this peak. The reservation increases by 263.67 MiB per level. On this host the installed SciPy DUCC backend allocates complex workspace during `irfft2` even with `overwrite_x=True`. The real output slice holds its padded backing array through the gather. The queued return value contains only the contributing samples. Copying that slice would briefly add another 48 MiB and would leave the earlier inverse peak intact.

The corresponding one-worker native peak was **623.47 MiB**. Going from one to eight added 1439.95 MiB, close to seven more sets of the four planes (1443.76 MiB). Each of the 615 level convolutions used a thread budget of ten in the serial run and one in the eight-worker run. The initial convolution kept all ten in both runs. These are FFT thread allowances. Actual CPU use is in the table above.

### Array lifetimes

The initial named roots occupy 1208.40 MiB, including 840.28 MiB of RGB, 280.09 MiB of full luminance, 70.02 MiB of full validity, 6.00 MiB of preview and 12.00 MiB of cropped validity. The table shows additional live MiB. A full crop plane costs 12 MiB for bool, 48 MiB for float32 or 96 MiB for float64.

| Phase | One worker | Eight workers | What coexists at the named peak |
| --- | ---: | ---: | --- |
| Preparation | 96.00 | 96.00 | Observed image, validity and support masks |
| Noise estimate | 372.06 | 372.06 | Float64 radius, region, normalized image, masked Gaussian input and result |
| Normalization | 374.38 | 374.38 | Normalized data, float support, kernel spectrum, first spectrum and inverse |
| Stable sorting | 543.88 | 543.88 | Two 90.80 MiB integer vectors for bin and order, 45.40 MiB int32 target indices, normalization and masks |
| Levels | 570.28 | 1274.86 | Shared planes and indices, worker inputs, spectra, returned inverse planes and gathered samples |
| Encoding | 324.00 | 324.00 | Prepared input, output, domain, mapped image, float64 alpha and quantization scratch |
| Retained at return | 108.00 | 108.00 | 48 + 12 for preparation, 24 + 24 for the uint16 image and alpha |

In one eight-worker trace, bin and order storage disappeared at 1.050 s. The output appeared at 1.051 s. At 1.659 s the line probe saw eight inputs and spectra, **one** returned inverse, 5.15 MiB in gathered samples and 0.61 MiB in interpolation weights. Native allocation tracking captures the inverse outputs before Python can name them. Across the run the largest simultaneous collection of gathered samples was 16.16 MiB across six results, including those being interpolated. The last worker input disappeared at 24.990 s and the encoded pair was ready by 25.082 s.

```text
                          noise    norm    sort    levels    encode    retained
source and preparation    ─────────────────────────────────────────────────────
radius and Gaussian       ─────
kernel spectrum, support           ──────────────────────
bin and order                              ────
sorted indices                             ──────────────
input → FFT → gather                               × 615
output                                             ────────────────
encoded image and alpha                                      ──────────────────
```

### Changes with frame size

| Width × height | Valid | Levels / convolutions | Padded FFT | Workers | Claim MiB | Peak RSS MiB | Growth MiB | CPU |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 2048 × 1536 | 92.76% | 1054 / 1016 | 2187 × 1728 | 2 | 875.3 | 1686.1 | 331.0 | 19.7% |
| 4096 × 3072 | 94.58% | 616 / 615 | 4320 × 3200 | 8 | 3015.3 | 5503.0 | 2249.1 | 73.5% |
| 5450 × 4000 | 96.84% | 616 / 615 | 5625 × 4320 | 8 | 5279.1 | 6972.3 | 3709.8 | 74.8% |
| 5810 × 4587 | 97.39% | 1028 / 989 | 6000 × 4800 | 8 | 6311.0 | 5988.1 | 4632.8 | 72.7% |

The real master started near 1355 MiB. The larger synthetic source remained loaded behind its crops, starting near 3254–3263 MiB. This accounts for the higher total RSS of the larger crop even though its working area was smaller. On the real master the additional named peaks were 228.74 MiB during preparation, 813.39 during noise estimation, 812.69 during normalization, 1110.71 during sorting, 2681.88 during levels and 711.64 during encoding. The retained increment was 254.16 MiB.

## Guided WOW

The same native crop used eight scales with guided range weights. Noise strength 3 uses an unsuppressed reference for display scaling. Strength 0 bypasses suppression. These are different recipes and must each be compared with their own serial reference.

### What overlaps

With strength 3, the largest native overlap occurred at **scale eight**, while OpenCV was computing the denominator of the local mean at sigma 150. The peak was **698.96 MiB**. It occurred after the paired strips and median samples had been released.

| Live allocation at that instant | MiB |
| --- | ---: |
| Prepared image, prepared validity, layer support | 72 |
| Positive mask, outer noise region, display region, operator validity, noise samples | 60 |
| Unsuppressed reference and accumulated output | 96 |
| Next scale, pair flag and wavelet | 108 |
| Power reused as whitened detail, completeness reused as weight, current scale reused as weighted support | 144 |
| Gaussian numerator and denominator | 96 |
| OpenCV native allocations attributed to the denominator call | 55.38 |
| Other live OpenCV native allocations without a Python caller | 66.38 |
| Other allocations including Python arenas | 1.19 |

The first six rows total 576 MiB. The numerator input (`weighted`) is released before the denominator allocation. The latter still needs `wp`. The two smoothing calls therefore overlap in their **outputs**. A change to the number of row workers alone cannot remove those planes.

```text
guide            current + guide output and temporary support
range            current + guide + next + completeness + pair + row blocks
wavelet          current becomes square, guide is gone, wavelet is live
local power      square + masked square + power + row convolutions
noise estimate   population + gathered values, both released before smoothing
whiten           power → g, completeness → w, square → wp
smooth           weighted + num, then num + den, both with wp
accumulate       num + den + g + w + pair + wavelet + row-local gain
next scale       next becomes current, reference and output persist
```

The guide and range passes process 32 rows per block. Four workers at scale eight held 25.31 MiB of padded taps during the range pass, 26 MiB for 13 distinct kernel weights per worker and 6 MiB for 12 additional pair masks per worker. The center aliases validity. Opposite taps share weights and masks. The 25 directions are views into five sampled rows per output row for each of data, guide and support.

Power, whitening and accumulation use 128-row blocks. The gathered float32 noise sample shrank from 2,588,936 values (9.88 MiB) to 545,351 (2.08 MiB). Both medians reuse this array. The named peak of 584.05 MiB included 528.05 MiB in common storage plus 8 MiB of local levels and 16 MiB each of ratios, gains and scaled residuals in four simultaneous blocks. The scale-eight native peak falls between Python observations.

### Scale-by-scale measurements

Pairs show **strength 3 / strength 0**, in additional MiB. Guide, range and whitening are named peaks between the corresponding progress events. Whitening includes local power, optional noise estimation, both Gaussians and accumulation. Native columns give the peak in each scale from the first guide allocation until the next guide begins. To identify scale boundaries, replay allocations and frees in order, counting the first full-plane allocation of each guide at `ael_wow.py:215`. Both replays reproduced Memray's overall high-water mark to the byte.

| Scale | Step / sigma, px | Guide | Range | Whitening | Native |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 / 32 | 432.57 / 384.57 | 518.58 / 470.58 | 584.05 / 512.05 | 593.40 / 519.27 |
| 2 | 2 / 32 | 432.58 / 384.58 | 518.60 / 470.60 | 584.05 / 512.05 | 593.53 / 521.27 |
| 3 | 4 / 32 | 432.60 / 384.60 | 518.64 / 470.64 | 584.05 / 512.05 | 593.46 / 536.69 |
| 4 | 8 / 32 | 432.65 / 384.65 | 518.73 / 470.73 | 584.05 / 512.05 | 632.69 / 536.69 |
| 5 | 16 / 64 | 432.75 / 384.75 | 518.91 / 470.91 | 582.05 / 512.05 | 595.94 / 547.94 |
| 6 | 32 / 128 | 432.95 / 384.95 | 519.26 / 471.26 | 584.05 / 512.05 | 633.44 / 585.44 |
| 7 | 64 / 150 | 433.34 / 385.34 | 519.96 / 471.96 | 584.05 / 512.05 | 650.96 / 554.95 |
| 8 | 128 / 150 | 434.12 / 386.12 | 521.37 / 473.37 | 578.05 / 512.05 | 698.96 / 602.95 |

At strength 0 the named peak moved to local power, with the masked square, power output and 32 MiB of row buffers. The native peak remained at scale eight, this time in the numerator blur. The reference aliases the output and the wavelet dies before smoothing, removing two 48 MiB planes at the blur. Enabling suppression changes the pixels. Disabling it is a diagnostic control only. At both strengths, named storage rose by 324 MiB during encoding and settled at 108 MiB over the source at return.

### WOW worker comparison

The scheduler offered ten CPU threads to the isolated filter. Four strip workers were visible in both automatic traces. The worker cap applies to row passes. OpenCV executes Gaussian smoothing separately. The primary crop claim was 1208.0 MiB for all six capped cases.

With one block worker the scale-eight range pass fell from 526.92 to 455.52 MiB at strength 3. The **overall native peak fell only 1.08 MiB**, from 698.96 to 697.88 MiB. At strength 0 it fell from 602.95 to 601.88 MiB. The same full-frame planes and OpenCV allocations still coincided at the Gaussian blur. The two single-worker native probes ran alongside regression tests in a separate process. Only their allocation records and hashes are used in this comparison.

| Strength | Block cap | Peak RSS MiB | Growth MiB | End RSS MiB | CPU |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 1 | 3937.9 | 683.5 | 2446.5 | 42.3% |
| 3 | 2 | 4036.9 | 782.4 | 3031.6 | 51.8% |
| 3 | 4 | 4093.2 | 838.7 | 2610.5 | 68.1% |
| 0 | 1 | 3835.9 | 581.4 | 2394.6 | 38.2% |
| 0 | 2 | 3947.4 | 692.9 | 2744.9 | 53.9% |
| 0 | 4 | 4055.3 | 800.4 | 2511.1 | 48.0% |

| Automatic, strength 3 | Claim MiB | Peak RSS MiB | Growth MiB | CPU |
| --- | ---: | ---: | ---: | ---: |
| 2048 × 1536 | 510.6 | 1688.5 | 333.6 | 52.4% |
| 4096 × 3072 | 1208.0 | 4099.8 | 845.2 | 68.6% |
| 5450 × 4000 | 1999.1 | 4565.5 | 1303.0 | 62.1% |
| 5810 × 4587 | 2415.4 | 2735.4 | 1380.5 | 60.4% |

## Cold runs, cache and scheduling

Three fresh processes used the same effective worker count for each row. Primary repeats consist of two automatic choices and a cap equal to the automatic count. The real master used automatic settings. Elapsed times exclude the cached edit. The edit reuses existing image and alpha pairs and renders the new radial opacity at native size.

| Frame / recipe | Workers | Peak RSS range, MiB | Cold range, s | Cached edit range, s |
| --- | ---: | ---: | ---: | ---: |
| 4096, NAFE | 8 | 5139–5513 | 18.38–21.54 | 0.21–0.24 |
| 4096, WOW 3 | 4 | 4093–4134 | 21.73–26.01 | 0.23–0.26 |
| 4096, WOW 0 | 4 | 4039–4055 | 21.95–34.48 | 0.23–0.31 |
| 5810, NAFE | 8 | 5938–6060 | 52.43–65.33 | 0.38–0.41 |
| 5810, WOW 3 | 4 | 2687–2735 | 52.41–55.84 | 0.43–0.54 |

### Primary crop with other filters

With 9.32 GiB available after loading, the ten-filter scheduler initially dispatched six NAFE level workers alongside four CPU threads for ACHF ISO 01. The first reservation reached 3.45 GiB. WOW waited for NAFE to finish. RHEF, ACHF ISO 01, NAFE and WOW image and alpha hashes each matched their isolated controls. The batch composite SHA-256 begins with `c3c25e5c434f5215`.

| Cold run | Peak RSS MiB | Growth MiB | CPU | Seconds |
| --- | ---: | ---: | ---: | ---: |
| RHEF | 3966.4 | 712.8 | 19.0% | 1.90 |
| ACHF ISO 01 | 3958.2 | 704.7 | 18.7% | 18.69 |
| Ten layers | 5595.6 | 2342.0 | 64.0% | 79.64 |

Two first runs exposed a sampling gap. RHEF ended at 3989.7 MiB after a periodic maximum of 3913.5 MiB. The small NAFE crop ended at 1678.1 MiB after a periodic maximum of 1677.8 MiB. The benchmark now always includes a final reading immediately after preparation. The tables use the reruns for both cases. Both reproduced the original hashes.

### Probe overhead and parity

The profilers run independently. These cold observations illustrate the change in RSS and elapsed time. The baseline uses the same worker limit or automatic selection. Different system loads and other development checks occurred on this shared host. Use the uninstrumented runs for process comparisons.

| Primary crop | Plain MiB / s | Named MiB / s | Native MiB / s |
| --- | ---: | ---: | ---: |
| NAFE, 1 level | 3972 / 61.69 | 3970 / 72.84 | 3976 / 78.01 |
| NAFE, 8 levels | 5503 / 18.38 | 5506 / 25.08 | 5518 / 18.53 |
| WOW, strength 3 | 4100 / 21.73 | 4030 / 29.72 | 4149 / 28.74 |
| WOW, strength 0 | 4039 / 21.95 | 3956 / 29.12 | 4054 / 23.25 |

On the primary crop every cap and probe matched the single-worker image, alpha, composite and cached radial edit for its recipe. Full SHA-256 values were compared. These are the first 16 hexadecimal digits.

| Filter | Image | Alpha | Composite | Cached edit |
| --- | --- | --- | --- | --- |
| NAFE | `6875bc96a14f5437` | `d821c885b12dd9f5` | `8edcc5a7631e1e1c` | `a0df2a7d9d500008` |
| WOW 3 | `327b5aff6a5f952b` | `d821c885b12dd9f5` | `7896d645bf28d1f0` | `6cb1f1a2d83509aa` |
| WOW 0 | `e7aeac3bc79b3def` | `d821c885b12dd9f5` | `d277e398d801dd84` | `c49a2211896651fa` |

**Startup sensitivity.** In an in-process test, evaluating a float32 SciPy FFT before importing `main` exposed a small difference when changing the FFT thread budget on an 89 × 81 crop padded to 225 × 216. The same inputs gave different forward spectra with five and ten FFT threads. The maximum absolute NAFE difference was 1.19 × 10⁻⁷ and the encoded hash changed. Twenty alternating runs reproduced the dependence on worker count with tracing both enabled and disabled. Twenty runs in a process with the application's initialization order agreed. The CLI regression launches fresh processes to preserve that order. Keep the CPU initialization before numerical imports. Do not generalize bit identity to other FFT backends or initialization orders.

**Cancellation.** On the real 2048 × 1536 crop an offscreen Qt button connected to `FilterWorker.cancel` fired through queued preview progress at NAFE level 2/1053 and WOW scale 1/8 range weights. Both jobs emitted only the cancelled terminal signal. No partial layer was retrievable. Source digests were unchanged, reservations and pins returned to zero and clearing the cache left the tracked source live. The first WOW attempt completed before the requested progress label was delivered. Retrying with either range or whitening as a trigger caught the range pass. This exercises the worker through Qt, excluding a manual window interaction.

## Windows and macOS admission model

The same scheduler and admission code ran against simulated Windows physical-memory queries and macOS page counts. There were 256 isolated dispatch cases covering both systems, 16, 24, 32 and 64 GiB installed, 10 and 16 CPU threads, both synthetic crops, both filters, and four readings of available RAM after loading. The fourth reading was installed RAM minus 2 GiB. The model charged 17 bytes per master pixel for RGB, luminance and validity. It excludes GUI history and snapshot copies.

All installed sizes gave the same decisions at a given available-memory reading in this matrix. EIP limits tracked memory to 80% of installed RAM and additional work to 90% of OS-reported available RAM. At 2 GiB available only 1843.2 MiB of additional work fits. Each cell gives the selected workers and cold claim in MiB, or the minimum needed if refused.

| Crop | OS available | Isolated NAFE | Isolated guided WOW |
| --- | ---: | ---: | ---: |
| 4096 × 3072 | 2 GiB | 3 / 1696.93 | 4 / 1208.00 |
| 4096 × 3072 | 4, 9 or installed minus 2 GiB | 8 / 3015.29 | 4 / 1208.00 |
| 5450 × 4000 | 2 GiB | Refuse, needs 2034.66 | Refuse, needs 1999.11 |
| 5450 × 4000 | 4 GiB | 4 / 3425.12 | 4 / 1999.11 |
| 5450 × 4000 | 9 or installed minus 2 GiB | 8 / 5279.06 | 4 / 1999.11 |

This distinction matters even on a 64 GiB PC running other applications. A smaller crop can fit with little free memory and still retain the original master. The [04 pressure run](../04-validation-results.md#pressure-and-platform-checks-for-the-crop) imposed a fixed **additional budget**. That is different from the system reporting the same number of available bytes. The table covers individual cold filters. A batch or export may retain prior outputs, change concurrency or require a larger assembly allowance.

Only the 24 GiB Mac was measured on hardware. Windows allocators and FFT libraries, paging behavior on 16 GiB systems and any simultaneous editor workload need native replay. Swap readings were unavailable on this host. A successful dispatch alone cannot establish that an export fits.

## Next experiments

These were the hypotheses from the initial trace. The [trial below](#nafe-implementation-trial) covers the first two.

1. **NAFE weighted input.** Test ending both the caller's and the convolution's references after the forward FFT. Keep the kernel and normalization path immutable. Replaying all 615 input lifetimes with each 48 MiB input removed at the first inverse allocation lowered the eight-worker peak from 2063.42 to 1679.42 MiB. With one worker it fell from 623.47 to 589.40 MiB, where `np.searchsorted` and its converted index storage became the limit. These are models with the same allocation order. A real trial may change scheduling and allocator reuse. Forward padding still costs 52.73 MiB per active forward transform.
2. **NAFE mask ownership.** In this recipe `LayerEngine._calculate` creates an unused `ael_support` and independently passes `valid & statistics` to NAFE. Avoiding only the unused allocation could remove 12 MiB across phases, or 25.42 MiB on the real master. Preserve separate statistics and query semantics. A further 48 MiB float32 support plane (`mf`) remains live across levels. Test whether the boolean support can supply exactly the same products after normalization.
3. **WOW Gaussian inputs.** Check whether a dead private plane can hold the numerator input. A single full-plane reuse is worth at most 48 MiB on this crop and would leave the denominator peak untouched. Verify ownership and rounding with suppression both on and off. The reference and wavelet are still required at strength 3. Row padding, sample selection and mirror weights have already been bounded. Avoid trading an exact Gaussian for a different operator.

Keep the existing claims, concurrency and algorithms until measured trials pass. The [earlier NAFE padded-reuse experiment](../../performance-scheduling-results.md#full-resolution-nafe-and-wow) increased RSS. Start with one change, alternate at least three cold controls and candidates, and compare the raw operator with its oracle, encoded pair, final composition and cached edit. Recheck cancellation, real Windows pressure and [L3 accounting](03-estimates.md) before considering any decrease in the scheduler allowance.

## NAFE implementation trial

The original implementation kept the level input in two places, the worker and the convolution. The worker now passes the temporary result of `level_input(index)` directly to `conv`. The latter drops its last reference immediately after the forward FFT. A weak-reference test checks each input at entry to the inverse FFT, including the normalization pass.

The float32 support conversion now lives only through the normalization transform. In-place multiplication uses the existing boolean mask for all levels. The layer engine also reuses its read-only statistics mask, which already excludes invalid observations. NAFE still uses the full valid mask for query targets. Guided WOW and ACHF still use the full valid mask when statistics separation is enabled. No changes were made to kernel definitions, FFT precision, padding, worker limits, admission, cache keys or export formats.

### Cold comparisons

The comparison used fresh processes and the primary crop from the commands below. The control was an isolated copy of the original `core` at `399abe8` with the same benchmark. The first three pairs alternated the original and the input-release change. The next three pairs alternated the additional boolean mask change and the final version with shared engine masks. Each process used Memray and `--workers 8 --curve-edit nafe`. Some runs overlapped independent tests or export checks. Elapsed time and process residency are sensitive to system load. Use the live allocation records for attribution.

| Cumulative changes, 4096 × 3072 | Native peaks in three runs, MiB | Median native MiB | Median peak RSS MiB |
| --- | --- | ---: | ---: |
| Original | 2068.38, 2068.22, 2067.43 | 2068.22 | 5517.27 |
| Release weighted level inputs | 1678.78, 1684.71, 1684.71 | 1684.71 | 5516.88 |
| Keep only boolean support after normalization | 1636.38, 1635.27, 1636.22 | 1636.22 | 5419.94 |
| Reuse the engine's immutable masks | 1606.78, 1606.16, 1612.55 | 1606.78 | 5389.95 |

The median native peak fell **461.44 MiB (22.3%)**. At the eight-way inverse overlap, the eliminated planes account for 456 MiB, comprising eight weighted inputs of 48 MiB each, a shared 48 MiB float conversion and two 12 MiB mask copies. Other live allocations varied between runs. The median whole-process peak fell **127.31 MiB**. Ending a buffer's lifetime permits reuse while the allocator can keep its pages resident. The first change alone showed essentially unchanged median RSS. Keep the existing safety margins.

With **one worker**, a separate cold pair measured 623.47 → 517.40 MiB of native allocations and 3978.30 → 3808.08 MiB peak RSS. The new peak occurred during sorting, with the bin and stable order arrays both live. This case is particularly relevant to staged exports under pressure. Repeat it with the Windows build before revising the serial minimum.

Two independent line traces confirmed that all 615 level inputs were gone before their respective inverse outputs appeared. The named peak during level computation was 921.43 MiB with early release alone and 844.64 MiB with all changes. The original trace reached 1274.86 MiB. The weak-reference regression separately verifies release before the inverse is called.

### Verification

All 24 raw comparisons against the original serial operator matched byte for byte. They covered odd sizes, padded edges, sparse and empty support, query-only targets, constant images, large values and nonfinite pixels. The encoded image, alpha, composite and cached radial edit matched the [baseline hashes](#probe-overhead-and-parity) in the primary crop trials.

On the real 2048 × 1536 crop, a before-and-after layered export enabled NAFE, guided WOW at strength 3 and ACHF ISO 01. Both produced identical RGB16 TIFF pixels, decoded JPEG pixels and all 32 compressed channels across eight PSB layers. Each merged RGB image matched its TIFF. The source digests were unchanged. A Qt cancellation at NAFE level 2/1053 emitted only the cancelled terminal signal and left no partial layer, reservations or pins.

## Reproduce the analysis

From the repository root with the Python 3.14 environment active, use a fresh destination outside the checkout. The following macOS example generates the same seeded TIFF with the [04 generator](../../../scripts/validate_large_export.py). Keep the input and raw profiler captures local. Native traces can contain private paths.

```bash
run=$(mktemp -d)
python -B -c 'from scripts.validate_large_export import synthetic_master; from pathlib import Path; import sys; print(synthetic_master(Path(sys.argv[1])))' "$run/master.tif"

profile_crop() {
    python -X utf8 -B scripts/benchmark_layers.py "$run/master.tif" \
        --circle 5428.26 3512.81 465.985 --crop-first 3380 1977 4096 3072 "$@"
}
profile_crop --layers nafe --curve-edit nafe
profile_crop --layers nafe --curve-edit nafe --workers 1
profile_crop --layers nafe --curve-edit nafe --trace-arrays "$run/nafe.jsonl"
python -B -m scripts.research.filter_buffers "$run/nafe.jsonl"
profile_crop --layers wow --curve-edit wow --wow-noise 3
profile_crop --layers wow --curve-edit wow --wow-noise 0 --workers 1
profile_crop --layers wow --curve-edit wow --trace-arrays "$run/wow.jsonl"
python -B -m scripts.research.filter_buffers "$run/wow.jsonl"
profile_crop --layers rhef
profile_crop --layers ael_iso_01
profile_crop
```

Use one fresh process per sample. Repeat with the worker caps in the tables and unique trace filenames. Replace the crop coordinates with the larger selection for that replay. For the real reference use the [local companion](../README.md#reference-runs-and-operating-rules) as the positional source and omit `--circle`. Omit `--crop-first` to process the full frame. Windows can use the same Python commands with PowerShell paths. The line probe uses CPython's monitoring profiler slot and needs it free.

`INPUT` reports dimensions, valid fraction, cap and available bytes. `RESULT` reports RSS, CPU share, time, final tracked bytes, reservations and pin count. The SHA-256 lines cover the image, alpha, composition and edited composition. Compare like recipes on the same host. The benchmark checks the whole source before and after each run. A curve edit that recalculates a filter raises an error.

`--trace-arrays` writes JSON Lines for one isolated NAFE or WOW run. For each phase, the summary returns elapsed nanoseconds, live bytes, additional bytes, storage grouped by the first observed name and the exact IDs present at that point. Join those IDs to `add`, `alias` and `free` events. An array with no free event at the end is still referenced at the measurement boundary. The first observing line may follow the allocating expression. Phase names rely on v0.7.5 local variables and progress labels. Review them when the operator changes.

For native profiling use a separate development environment with the same numerical dependencies and Memray 1.21.1 on a supported host. It is optional and excluded from application requirements. Repeat the commands with `--native-trace "$run/nafe.bin"` or a unique equivalent in place of `--trace-arrays`. Inspect the peak with `python -m memray tree "$run/nafe.bin"`. For an allocation breakdown use `memray.FileReader(path).get_high_watermark_allocation_records(merge_threads=False)`, grouping `size` by source site in `stack_trace()` and allocator in `native_stack_trace()`. Check that the sum equals `metadata.peak_memory`. Keep records without a Python caller. Use `get_allocation_records()` for the event replay and verify the same peak before inferring any lifetime change.
