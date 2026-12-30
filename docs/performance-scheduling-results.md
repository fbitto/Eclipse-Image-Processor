# Native filter scheduling measurements

27 December 2026 · EIP 0.7.3 working tree · [Implementation handoff](performance-optimization-handoff.md)

## Reproduction

Use a fresh application process for each sample. Run from the repository root with the desktop dependencies installed.

```bash
python scripts/benchmark_layers.py /path/to/226FFT_EIP_aesthetic.fits
python scripts/benchmark_layers.py /path/to/226FFT_EIP_aesthetic.fits --layers nafe rhef
python scripts/benchmark_layers.py /path/to/226FFT_EIP_aesthetic.fits --layers nafe --curve-edit nafe
```

The benchmark prints the reconstructed recipe, timings, process RSS, CPU use and hashes. The timer excludes file loading, composition and export. Use the same input and companion in each process. Keep the FITS, downloaded settings and generated images outside the repository.

Use `--curve-edit nafe` or `--curve-edit wow` to time a second native composition with an opacity curve on that layer. The benchmark checks that all requested filter results came from cache. The separate curve timer includes the cache lookup and native monochrome composition. It excludes RGB presentation, screen refresh and output hashing.

The test machine was a 10-core Apple Silicon Mac with 24 GiB RAM. The baseline preserved the uncommitted application sources at revision `7b2eebef` before the scheduler changes. Measurements used a temporary driver equivalent to the supplied benchmark with 20 ms process RSS sampling. All runs used the 5810 × 4587 RGB FITS, 694,495 missing pixels, and reference circle (3167.488, 2486.850, 273.638).

The CoronaHDR companion supplied geometry and coverage. The interactive EIP session settings were unavailable. The reconstruction uses revised normalization, AEL NRGF partial annuli, continuous RHEF at 2 px, legacy order-3 FNRGF with 32 sectors, guided WOW at eight scales with noise reduction 3, two unbiased ISO presets and default NAFE noise estimation. The full runs produced 989 convolutions over 1028 levels. The original session recorded 722 over 723 levels. Compare the paired benchmark recipes directly. The original 166.744 s session is context only.

## Isolated filter profiles

Each process began at 1.71 GiB RSS. Growth includes preparation and retained output. The scheduler separately budgets six bytes per pixel for preparation and four for each pending image/alpha pair. It transfers these allowances to tracked arrays as layers publish. The scratch models allow for simultaneous buffers and a 25% margin. RSS growth during overlap belongs to the whole process.

| Filter | Seconds | Machine CPU % | Peak GiB | Growth B/px |
|---|---:|---:|---:|---:|
| NAFE, five levels in flight | 107.96 | 49.1 | 4.89 | 128.1 |
| Guided WOW | 50.71 | 83.6 | 3.71 | 80.8 |
| ACHF ISO 01 | 20.56 | 29.9 | 4.78 | 123.9 |
| NRGF | 9.90 | 11.5 | 5.52 | 153.7 |
| RHEF | 4.02 | 20.1 | 3.72 | 81.3 |
| ACHF ISO 04 | 7.24 | 25.0 | 4.96 | 131.1 |
| MGN | 6.00 | 46.3 | 4.36 | 106.9 |
| Tangential | 5.00 | 29.0 | 5.18 | 139.9 |
| FNRGF | 2.04 | 15.4 | 3.26 | 62.6 |
| ACHF Angular | 2.43 | 70.9 | 2.99 | 51.6 |

## Concurrency trials

These shorter tests used the same canvas with manual NAFE sigma set to the finite input range divided by 50. This produced 99 convolutions. Each worker count was forced for the experiment. The application chooses automatically. All ten short trials agreed on the NAFE layer and alpha hashes.

| NAFE levels in flight | Alone, s | With RHEF, s | Alone peak GiB | Pair peak GiB |
|---:|---:|---:|---:|---:|
| 4 | 15.07 | 17.48 | 4.74 | 6.30 |
| 5 | 13.68 | 16.43 | 5.23 | 6.61 |
| 6 | 12.88 | 15.14 | 5.37 | 7.00 |
| 8 | 11.97 | 14.62 | 6.03 | 7.85 |

Adding ACHF Angular to five-level NAFE and RHEF took 16.81 s with two filter slots at 6.86 GiB peak, versus 17.52 s with three at 8.00 GiB. Keep two slots. In the baseline with guided WOW and NAFE starting together, WOW took 97.00 s and NAFE took 147.12 s including overlap with later filters. Schedule these separately when large NAFE jobs have more than two levels available.

## Full batches

The original scheduler picked different partners depending on available memory. Baseline overlap is an approximation from the logged filter wall times minus batch time, with at most two filters active. Later runs use time spent waiting on two futures. The RSS peak covers filtering only. These are sequential runs on a shared workstation. Starting memory and system load varied, so small timing changes should be treated cautiously.

| Schedule | Run | Free GiB at start | Filter seconds | CPU % | Peak GiB | Overlap seconds |
|---|---:|---:|---:|---:|---:|---:|
| Original | 1 | 9.75 | 180.140 | 51.9 | 6.90 | 12.48 |
| Original | 2 | 12.68 | 175.700 | 59.0 | 7.86 | 84.80 |
| Original | 3 | 13.74 | 176.392 | 74.4 | 8.22 | 164.66 |
| ISO first | 1 | 11.62 | 180.259 | 71.8 | 7.71 | 131.75 |
| ISO first | 2 | 11.77 | 203.446 | 72.9 | 8.00 | 151.89 |
| ISO first | 3 | 11.71 | 205.004 | 72.7 | 7.96 | 153.78 |
| Radial first | 1 | 11.42 | 187.320 | 70.6 | 7.48 | 97.12 |
| Radial first | 2 | 12.57 | 208.882 | 72.2 | 7.81 | 111.90 |
| Radial first | 3 | 11.08 | 214.007 | 67.4 | 7.40 | 98.41 |

The original median was **176.392 s**. The first incremental policy started ISO 01 alongside NAFE and ran in **203.446 s** at the median. Starting RHEF alongside NAFE instead gave **208.882 s**. The retained ISO-first policy was the faster of the two incremental policies, but took 27.054 s longer than the initial baseline median and **83.446 s longer than the target**. Its median CPU utilization rose from 59.0% to 72.7%. Median peak RSS moved from 7.86 to 7.96 GiB.

A single later control run of the frozen original took 236.150 s at 57.0% CPU and 7.73 GiB peak with 12.59 GiB available at startup. The change in control time exceeds the difference between policies. These results establish neither a reliable speedup nor a stable regression. Before making a release performance claim, alternate original and candidate runs with consistent cooling intervals and comparable available RAM.

All ten full runs agreed on the ten image hashes, ten alpha hashes and the final composite SHA-256 `c8107b167bcb69348e341f0b1b8f185f2373f62c1329615fcd9017cde60e6421`. The source array hash was unchanged. macOS swap checks before, during and after reported zero bytes in use. These were spot checks because sandboxed swap queries failed. They cannot rule out transient activity.

## Export verification

Before the export changes, the 10-filter PSB preflight requested 12,911.3 MiB with 10,195.9 MiB available. A two-filter retry reached PSB encoding and requested 2,134.9 MiB with 2,129.0 MiB available.

In a fresh process, a full-resolution RHEF export completed in 12.26 s. EIP verified all 24 channels in a six-layer PSB. The RGB TIFF contained 16-bit samples and the JPEG passed decoding checks, both at 5810 × 4587.

### Staged PSB reservations

With the same native 5810 × 4587 RGB source and ten-filter reconstruction, the full export completed on the 24 GiB machine. Filter preparation took 168.87 s and reproduced the composite hash above. Export from the populated cache took another 20.43 s. A separate 20 ms process sampler recorded 3.07 GiB RSS at export start and a 7.29 GiB peak. These are whole-process readings from one run. The old preflight prevented a comparable peak measurement.

| Stage | Reservation | Elapsed |
| --- | ---: | ---: |
| Layer assembly | 6.16 GiB | 4.62 s |
| Channel encoding | 4.62 GiB | 7.39 s |
| Reopen and verify | 5.52 GiB | 2.28 s |

Reservations apply at different times. Encoding retained 524.63 MiB of compressed data for 29 distinct planes. The writer reopened the PSB and verified all 60 channels across 14 editable layers and the black background, plus the merged RGB. The TIFF had three uint16 channels and the JPEG decoded at native size. The budget reported zero outstanding reservations after publication. This run used the default export options with PSB layers enabled. Later [full-size tests](roadmap/04-validation-results.md#full-size-staged-exports) covered Photoshop and the ten-filter stack at 10242 × 7169.

### Streaming the merged RGB

The writer now uses a single buffer of up to 4 MiB to convert rows to big-endian planar RGB16. At 10242 × 7169 the former pair of full-size conversion buffers required about 840 MiB. The writer also skips the initial blank RGB image and shares scalar values across the black and opaque planes.

The following comparisons ran in separate processes with four plane workers, identical ICC bytes and 5 ms RSS sampling. Each row covers one write and reopen of a prepared layer package. Timings exclude filtering, package assembly and layer hashes. The writing peak includes channel compression. The last column covers both writing and verification.

| Input | Writer | Write time | Starting RSS | Peak RSS while writing | Overall peak RSS |
| --- | --- | ---: | ---: | ---: | ---: |
| 10242 × 7169 synthetic RGB ramp, one grey layer | Previous | 0.62 s | 629 MiB | 1905 MiB | 2156 MiB |
| Same ramp | Streaming | 0.52 s | 629 MiB | 641 MiB | 1198 MiB |
| 5810 × 4587 RGB FITS, NRGF | Previous | 4.88 s | 3431 MiB | 3816 MiB | 4020 MiB |
| Same FITS | Streaming | 4.86 s | 3342 MiB | 3542 MiB | 3714 MiB |

Both pairs produced identical whole-file SHA-256 hashes. Verification checked eight channels on the ramp and 24 on the FITS, plus the merged RGB in both cases. The ramp compressed to just 0.46 MiB of distinct layer data versus 226.41 MiB for the FITS. The starting RSS varied between FITS runs, so the change in overall peak includes differences in memory retained before writing. The verifier used for these earlier measurements loaded the stored RGB through psd-tools.

A separate large-file test used four identical layers of random uint16 RGB at 10242 × 7169 and a black background. With four workers, EIP wrote, verified and published a 2,204,516,086-byte PSB. The 10 ms sampler recorded a 4.61 GiB process peak. Verification checked all 20 channels and the merged image. The budget released all reservations. Repeated layers share compressed data in memory during writing, so this case tests the file size boundary with only five distinct planes.

On the real FITS input, a 2048 × 1536 source crop followed by a 1751 × 1323 export crop passed in both processing modes with NRGF. Each six-layer PSB matched its corresponding RGB16 TIFF pixel for pixel. Both JPEG previews decoded at the requested dimensions.

## Export cropping

On the same 24 GiB machine, a 2048 × 1536 crop at (2048, 1640) retained 11.8% of the 5810 × 4587 RGB source. Both modes exported a PSB with 15 layers, verified all 60 channels and wrote matching dimensions for the TIFF, JPEG and numerical source copies. These single-run timings have different cache conditions.

| Processing mode | Filter work included | Export time | Process RSS at start | Sampled peak RSS |
| --- | --- | ---: | ---: | ---: |
| Full image, then crop | Reused all ten layers | 6.75 s | 3.19 GiB | 7.52 GiB |
| Crop first | Recalculated all ten layers | 32.25 s | 3.68 GiB | 4.82 GiB |

The initial full-frame calculation took 181.23 s and peaked at 7.88 GiB. Sampling ran every 20 ms. The two exports ran in that order in one process, with the original full-frame cache still present. Filter statistics and boundary pixels can change in crop-first mode.

A second test used a synthetic 10242 × 7169 monochrome canvas, NRGF only, and a 2800 × 2200 rectangle starting at (3560, 2380). The full-frame filter required an estimated 13.81 GiB with 11.70 GiB available, so admission failed before calculation. Crop-first completed in 3.24 s with a 1.76 GiB sampled peak and verified 16 PSB channels. This exercise used synthetic pixels. The original photograph at that size remains untested.

## Source cropping

A separate run retained the decoded original, reduced the proposed area for the interactive filter preview and then processed the selected area at native resolution. Times exclude the 400 ms editor delay. RSS is the highest process reading sampled every 20 ms across these steps. These single runs include other work on the machine.

| Original and recipe | Source selection | Decode | Proposed preview | Working canvas preparation | Native filters | Cached PSB export | Peak RSS |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5810 × 4587 RGB FITS, ten filters | 2048 × 1536 at (2048, 1640) | 0.51 s | 11.94 s | 0.02 s | 23.72 s | 2.19 s | 2.63 GiB |
| 10242 × 7169 synthetic mono, NRGF | 2800 × 2200 at (3560, 2380) | 0.13 s | 0.86 s | 0.03 s | 2.32 s | 0.86 s | 2.67 GiB |

Both runs used a circular reference and no external denoising. PSB verification checked 60 and 16 channels respectively. A separate offscreen GUI run on the FITS source showed the previous NRGF composition, expanded the selection to 3000 × 2240, refreshed the filtered preview and restored the full 5810 × 4587 original.

### Time to the first filtered crop preview

Using the same ten-filter 2048 × 1536 selection on the RGB FITS source, the crop editor now renders a 640 × 480 draft before its 1500 × 1125 preview. In one process the four measured worker calls took 1.73 s, 10.93 s, 10.92 s and 1.75 s in draft, detailed, detailed, draft order. These figures exclude the initial 400 ms delay, the 400 ms pause before refinement and GUI painting. The draft reduces time to first feedback. Allowing both passes to complete adds the draft time and the second pause to the detailed calculation. Native processing and export still use the selected source pixels.

In a separate offscreen Qt run with NRGF only, expanding the selection to 3000 × 2240 on the same FITS image showed a draft after 3.92 s and a refined preview after 13.46 s, including the editor delays. Returning to that exact selection took about 4 ms through an offscreen widget capture. The editor reused the same pixel array and started no worker. This single measurement covers a cache hit within one open dialog.

## Development build measurements

28 December 2026 · Compared with v0.7.4 on the 10-core Mac with 24 GiB RAM.

The isolated runs used the benchmark recipe above and a native 2048 × 1536 crop at (2144, 1718) from the same 5810 × 4587 RGB FITS. Each timing starts with a fresh layer engine. SHA-256 digests of the encoded image and alpha matched the baseline in both runs for each filter.

| Filter | Before (s) | After (s) | Mean time reduction |
| --- | --- | --- | --- |
| NAFE | 16.726, 16.189 | 11.520, 11.409 | 30% |
| Guided WOW | 5.000, 5.050 | 4.347, 4.357 | 13% |

NAFE gathers the two contributing intensity bins from each convolution before normalization. It skips cumulative distribution evaluations where the float32 result rounds to one. WOW reuses guide and wavelet buffers and the kernel support sum. It skips redundant masks when input magnitudes permit safe arithmetic. Existing conservative scheduler reservations remain in place. These tests cover a single crop and recipe. They do not establish full-image speed or a two-minute total.

For a separate PSB check, two fresh processes each wrote a 3072 × 2048 synthetic RGB16 package with five independent random grayscale planes, shared alpha, five independent random user masks and a random merged reference. Four workers wrote and verified a 352,474,598-byte file in each run. RSS sampled every 20 ms grew by 238 MiB for in-memory encoding and 195 MiB for disk-backed encoding above the already allocated package. Both used the streaming verifier. One run per mode cannot establish a typical memory saving.

The real FITS crop also passed disk-backed export with NAFE and WOW radial masks. The PSB merged RGB matched every sample of the 16-bit RGB TIFF. The companion JPEG measured 2048 × 1536. See the later [native editor checks](validation.md#large-synthetic-exports) for the complete 10242 × 7169 stack.

### Full-resolution NAFE and WOW

The next comparison used the entire 5810 × 4587 FITS and the reconstructed recipe above. The baseline already included the development changes measured on the 2048 × 1536 crop. Each row represents one fresh process on the same Mac. Machine load and available memory varied.

| Isolated calculation | Seconds | Machine CPU | Peak process RSS |
| --- | ---: | ---: | ---: |
| NAFE baseline | 51.336 | 75.8% | 6.19 GiB |
| NAFE with reusable padded inputs and sparse CDF updates | 46.803 | 74.1% | 6.32 GiB |
| Guided WOW baseline | 38.910 | 84.8% | 3.70 GiB |
| Guided WOW with additional temporary buffer reuse, discarded | 41.232 | 81.1% | 3.61 GiB |

Both NAFE runs used eight workers, 1028 levels and 989 convolutions. In the trial, each worker reused its padded FFT input. Once the float32 CDF rounded to one for at least 99% of observed samples, the worker updated only the remaining bright samples. The isolated time dropped by 4.53 s with a 0.13 GiB increase in peak RSS. The WOW experiment saved about 0.09 GiB but took 2.32 s longer. Both matched the original isolated image, alpha and composite hashes.

| Ten-filter batch | NAFE workers | Free GiB at start | Seconds | Machine CPU | Peak RSS, GiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development baseline, retained | 4 | 10.51 | 130.308 | 64.2% | 8.34 |
| Both experiments | 6 | 11.36 | 126.634 | 76.4% | 8.51 |
| NAFE experiment alone with existing WOW | 6 | 12.01 | 151.180 | 69.4% | 8.00 |

The three batches matched all ten layer hashes, all ten alpha hashes and the historical composite hash. The input stayed unchanged. The scheduler admitted four NAFE workers alongside ISO 01 in the baseline and six in both trials. In the last run, no other pending filter fit when ISO 01 finished at 57.92 s. The next filter began when NAFE finished at 76.06 s. WOW took 48.18 s in the baseline and 67.57 s in the last run despite using the same implementation.

Neither experiment demonstrated a repeatable overall benefit, so both were set aside. The scheduler and its memory margins are unchanged. These times cover filter processing only. Available memory and concurrent work can change the schedule. Swap readings were unavailable.

Cached opacity edits took 0.491 s in the isolated NAFE trial, 0.456 s in the isolated WOW trial and 1.251 s for a NAFE curve in the last ten-layer run. None of the edits reran a filter.

### Verification of repeated channels

The development writer now checks the first copy of a shared channel as it computes the compressed digest. Ordinary exports avoid a separate read of the compressed data and a separate digest pass over the expected pixels. The worker cap uses the same scratch estimate as the memory reservation. For large planes, the current allowances are 24 MiB per disk-backed encoding worker and 64 MiB per verification worker. In-memory encoding still budgets whole planes.

Two fresh processes per version wrote identical-size 352,474,598-byte synthetic documents. Each used four workers, five random grayscale layers, a shared alpha, five independent masks and a separate RGB16 reference. The 20 ms sampler started after package creation.

| Measurement | Previous verifier | Streaming digest | Streaming digest and parallel masks |
| --- | --- | --- | --- |
| Verification, seconds | 0.330, 0.333 | 0.126, 0.128 | 0.149, 0.147 |
| Whole PSB export, seconds | 1.738, 1.748 | 1.517, 1.561 | 1.124, 1.076 |
| Sampled RSS growth, MiB | 207.09, 195.16 | 166.55, 168.05 | 157.02, 169.84 |

These short runs measure one synthetic package on the 10-core Mac. The verification timer includes the full check. The channel timer alone omits the previous digest pass, so it cannot be compared across versions.

To repeat the workload with the application memory budget enabled, run `python scripts/benchmark_psb.py --mode disk`. The optional `--large --workers 10` run needs roughly 6 GB of temporary space. Each run removes its output.

### Parallel mask encoding

The large case used the same five-layer recipe at 10242 × 7169. EIP automatically spooled compressed channels to disk. Both runs used the streaming digest and ten workers. The first compressed the five masks sequentially after encoding RGB and alpha. The second included them in the same pool, retaining separate editable channels. Both verified all 29 channels and the merged RGB, wrote 4,113,506,168 bytes and released all reservations.

| Mask processing | PSB time | Peak process RSS | Growth after package creation |
| --- | ---: | ---: | ---: |
| Sequential | 16.530 s | 2536.0 MiB | 486.4 MiB |
| Parallel | 9.084 s | 2486.8 MiB | 437.5 MiB |

These are single runs with synthetic random pixels. They test the writer and verifier at the target dimensions. They exclude source loading, filter calculations and layer assembly. The parallel encoder now includes masks in its plane counts and encoding time.

The uncropped 5810 × 4587 RGB FITS passed an end-to-end export using NRGF, ACHF ISO 04 and Tangential Detail with three radial masks. Verification checked 35 channels across eight layers including the black background. The PSB measured 767,136,598 bytes. Its merged image matched every RGB16 TIFF sample and the JPEG measured 5810 × 4587. The 34.429 s export included 5.106 s for the PSB, of which 0.439 s was verification.

### Ten-mask export

On 29 December 2026 the full 5810 × 4587 RGB master with ten independent radial profiles failed after filter calculation. The export requested 6811.5 MiB for assembly with 5724.9 MiB available. The [staged RGB16 path](architecture.md) now separates edge detection, base preparation and monochrome blending from layer assembly. On this recipe the preflight figure fell from 268 to 164 bytes per pixel including all ten masks, a 39% reduction in the reservation. The RAM ceiling stayed unchanged.

The retry on the 24 GiB Mac alongside Photoshop completed in 237.32 s with a sampled process peak of 5.80 GiB. Filters took 211.40 s with 7.01 GiB available at the start. Layer preparation took 8.20 s, the PSB writer and verifier took 11.81 s, and the 1,520,259,100-byte PSB passed [native Photoshop comparison](validation.md#photoshop-2027-and-radial-masks). The assembly stage reserved 3.67 GiB after tracking prepared planes. Reusing all ten filters for a full-processing 2048 × 1536 crop took 9.08 s for the complete export.

The original cached forecast of 4–8 s missed that crop because it omitted the work of materializing full-size radial masks. Ten separate mask timings on the master had a median of 0.396 s per mask. Including that cost gives an adjusted estimate of 7–14 s for this case. This is a calibration on the measured run.

A separate synthetic 10242 × 7169 five-layer test (`python scripts/benchmark_psb.py --large --workers 10`) automatically spooled the channels and verified the 4,113,506,168-byte PSB in 13.91 s including writing. Process RSS grew 441.8 MiB beyond the prepared package. A second run cancelled during compression after about 172 MB had been staged. The temporary directory was empty and all reservations were released. This tests the writer at the larger size, excluding filter work and layer preparation.

### Color grading and prominences

On the same Mac, two fresh processes exported the same 4096 × 3072 crop starting at (1119, 950) with **Crop first**. Both used NRGF, ACHF ISO 04 and Tangential Detail with radial masks, sky and corona grades, RGB alignment, atmospheric gradient correction and original prominences. The table shows the assembly allowance and the process resident memory sampled every 10 ms during each stage. Both runs had allocation tracing enabled.

| Measurement | Previous | Compact |
| --- | ---: | ---: |
| Assembly preflight | 2.98 GiB | 2.32 GiB |
| Layer preparation and assembly peak | 3965 MiB | 3503 MiB |
| Writing TIFFs peak | 3215 MiB | 2391 MiB |
| Whole export peak, during filters | 3998 MiB | 3943 MiB |

These are individual runs. The 462 MiB saving during layer assembly and 824 MiB saving during TIFF writing occurred at different times. Filters determined the overall peak in both runs. All 50 compressed channels across 11 PSB layers matched byte for byte. All six TIFFs and the decoded JPEG had identical pixels.

With all ten filters and the same grading and prominence settings, the uncropped 5810 × 4587 master produced a 1,790,690,088-byte PSB. Preflight allowed 212 bytes per pixel including ten radial masks. Assembly reserved 4.67 GiB after accounting for tracked planes. The 10 ms sampler recorded a peak of 5755 MiB during assembly with allocation tracing off. No reservations remained at completion. See the [Photoshop mask and pixel checks](validation.md#graded-export-with-prominences).

### Estimate assumptions

**Estimate…** checks the destination without writing files or calculating filters. **Process full image** keeps the working canvas for filtering and presentation, then trims the output. **Crop first** uses the smaller canvas with a separate filter cache. The dialog explains when a selection cannot be processed on its own.

**Time.** Cached layers cost no filter time. For each pending filter, EIP selects the five most recent comparable timings from a rolling history of 128 successful calculations in memory. Matching uses the filter variant, selected computational settings and an area between half and twice the requested pixel count. EIP scales the available timings by area and takes their median. No filenames or image pixels enter the timing history. Closing the window clears it.

Where measurements are missing, EIP scales the earlier isolated timings by pixel count or uses 8 seconds per 26.65 MP for an unmeasured method. The lower estimate simulates the scheduler's priorities, memory limits, worker count and NAFE contention rules. The upper estimate runs pending filters sequentially. Both include 3 seconds for presentation and 0.4 seconds per exported radial mask per 26.65 MP of working area. Writing adds 1, 9 or 17 seconds per 26.65 MP of output for ordinary, layered TIFF or PSB export. Factors of 0.8 and 1.5 widen the range. Background preparation and external processing are excluded. CPU load, NAFE level count and storage speed can change these times.

**Memory and disk.** Peak additional workspace includes the source snapshot when needed and any uncached preparation. The simulator tracks retained output pairs as filters start, adds simultaneous scratch, and compares that peak with the final retained layers plus assembly, including radial masks. Available budget already accounts for tracked images and current reservations. Cache eviction, changes in available RAM and later PSB codec reservations can affect actual demand. The disk allowance includes uncompressed output planes and companions, plus space for PSB channels that may coexist with the staged document. It includes a 10% margin and 2 MiB for metadata. For eligible PSBs with enough free space, each pending filter pair adds four bytes per working pixel to disk and releases its RAM charge after writing. A [whole-job memory warning](roadmap/04-validation-results.md#reproducible-pressure-checks) identifies the limiting stage when filters are pending. It is advisory. Admission still checks live memory independently.

In one end-to-end check with the 5810 × 4587 FITS and three masked filters described above, the initial forecast was 34–63 seconds. Export took 35.2 seconds. The finished files occupied 1.19 GiB. The 4.70 GiB allowance included 1.91 GiB for temporary channels. The next estimate recognized all three cached filters. This single run checks the workflow and does not establish accuracy on other machines.

## Memory admission under pressure

On 29 December 2026 the [graded ten-filter recipe](roadmap/04-large-image-validation.md) was replayed on the 24 GiB, ten-core Mac. The 5810 × 4587 master had 97.394% observed pixels, center (3167.49, 2486.85) and radius 273.64 pixels. The two historical headroom readings were simulated separately in `test_reference_pressure_refusals`. No machine-wide pressure was induced.

| Admission | Minimum MiB | Room MiB | Shortfall MiB |
| --- | ---: | ---: | ---: |
| Cold batch | 6061.7 | 5423.4 | 638.3 |
| Graded PSB output | 5388.2 | 4673.1 | 715.1 |

NAFE was first in the queue. NRGF with AEL partial annuli set the largest serial minimum at 4892.6 MiB (192.5 bytes/pixel). Shared observations cost up to 152.5 MiB and ten image/alpha pairs cost 1016.6 MiB. The first reading admits the output preflight, which releases its claim before filters. The second fails even without any pending filter work. Both refusals stand. Deferring some output pairs until dispatch is the [next scheduling experiment](roadmap/02-filter-scheduling.md).

### Allocation lifetimes

- Automatic admission caps the total at 80% of installed RAM and additional work at 90% of OS-reported available memory less outstanding reservations. Tracked roots count once against the total. Eviction triggers a fresh reading. An already running claim can outlive a fall in the ceiling.
- A GUI snapshot keeps the original live and adds the source copy and validity mask. The worker forecast excludes that copy. The direct export measurements below start with loaded inputs. A matching float32 observation canvas and up to two boolean masks remain held throughout a batch, even if a concurrent edit replaces the cache entry. A changed support signature still needs fresh preparation. Each published uint16 image/alpha pair transfers from reserved to tracked storage.
- The compact graded preflight allows 212 bytes/pixel. The 24-byte prepared allowance includes base, color, luminance, edge coverage and prominence planes with margin. The temporary float64 unit base drops after composition. The remaining 188 cover 128 for assembly, 20 for ten radial masks and 40 for grading. The two neutral layers share one mask, but guide fitting and strip temporaries vary. Keep the existing allowance.
- Encoding and verification claim workspace separately against the tracked package. After unloading the package, companion writing claims 96 bytes/output pixel alongside surviving buffers including RGB16, JPEG pixels and prominences. RSS includes allocator retention and untracked native workspace. Peaks from these stages cannot be added.

### Reference export checks

Fresh Python 3.14.11 processes called `load_source`, `scripts.benchmark_layers.recipe(source, [])`, `prepare_parameters` and `core.export.export_images` with automatic limits. An external 10 ms sampler recorded process RSS by stage. The application kept its 100 ms sampler and 15-second diagnostics. The baseline peaked at 7380 MiB during packaging. The revised cold run had 11.12 GiB OS availability at preflight versus 9.04 GiB previously. It paired five NAFE levels with ISO 01 instead of four levels with RHEF. Regression tests also ran concurrently. These observations measure feasibility under different loads.

| Sampled peak RSS in MiB | Revised cold | Ten cached filters with MGN preview |
| --- | ---: | ---: |
| Filters including concurrent preview | 7672 | 5268 |
| Prominences and exposure | 5418 | 5232 |
| Edge coverage | 5907 | reused |
| Presentation base | 6019 | 3440 |
| PSB assembly | 5664 | 6608 |
| Encoding | 5986 | 6592 |
| Verification | 4149 | 5549 |
| Companion writing | 5349 | 5887 |

Cold preflight tracked 489.68 MiB, reserved zero and had a 10.48 GiB effective ceiling. Assembly tracked 2.17 GiB before claiming 4.67 GiB. Encoding and verification each began with 3.61 GiB tracked and reserved 259.97 and 672 MiB respectively. During cached preflight a 1500 × 1184 preview held 442.06 MiB of reservations. The 7.40 GiB ceiling left 5.29 GiB after tracked buffers and reservations, enough for the 5.26 GiB check.

All three exports wrote 1,790,690,088-byte PSBs with 18 layers and 13 masks. Each merged RGB16 image matched its TIFF exactly. SHA-256 matched across runs for all ten image/alpha pairs, all six decoded TIFFs and the decoded JPEG. The main TIFF pixel digest was `cf9b48524fb3fd6cbb0d92d9a578702129b0fe1fa2bf095881e04bb9152faadd`. All reservations returned to zero.

Changing MGN gamma from 320 to 319 and back required zero new preparation bytes, 101.66 MiB for one output pair and 3.47 GiB of scratch each time. Restoring gamma reproduced the original image hash. The 152.5 MiB reduction is in admission requirements, not measured RSS. On a 32 × 32 fixture, the same reuse now fits exactly at 260 additional bytes/pixel where 266 were previously required. One byte less is refused. No cold filter scratch or output safety margin was reduced.

## Incremental output admission

On 29 December 2026 the scheduler began charging each pending uint16 image and alpha pair when dispatching that filter. Preparation still costs up to six bytes per working pixel. Each new pair adds four bytes per pixel and stays charged through composition. At every dispatch, the budget lock protects selection and reservation together. Publishing arrays converts those claims to tracked storage. A waiting filter can use active scratch only after its owner finishes.

For a proposed start, the scheduler checks both the immediate combined claim and the smallest serial peak for the remaining work. Sorting by descending minimum scratch gives that bound. Inverting two adjacent jobs to put the larger scratch first cannot raise the peak, since the original second step already held both outputs alongside the larger scratch. The scheduler uses this test to preserve the normal priority order whenever possible. Assembly contributes a separate final step with all retained outputs. The forecast uses the same selection and peak functions.

### Replaying the 5423.4 MiB limit

For the 5810 × 4587 reference, preflight previously combined the largest serial scratch with all ten output pairs. Scheduling one output at a time reduces the minimum from 6061.7 to **5146.7 MiB**, including shared preparation. The revised minimum corresponds to NRGF running first. At 5423.4 MiB, the simulator can preserve NAFE and WOW at the front and move NRGF ahead of ISO 01. It predicts 5352.1 MiB peak additional workspace, with six NAFE levels.

The graded PSB still requires 5388.2 MiB of output workspace after retaining 1169.1 MiB of preparation and layers. Its combined minimum is **6557.3 MiB**. At the historical reading, the job is short by 1133.9 MiB and stops before submitting any filters. The separate 4673.1 MiB reading still fails the output check alone. These decisions preserve the automatic limits and the requested document structure.

A separate synthetic check enumerated all permutations of four jobs for 256 combinations of scratch and retained sizes. For each combination it tested three final assembly costs, seven budgets from one byte below the optimum through five bytes above it, and one, two or four cores. All 16,128 replays agreed with the exhaustive serial minimum and stayed within budget on each admitted start.

### Native scheduler checks

Fresh processes ran `python -B scripts/benchmark_layers.py "$MASTER"` with `--curve-edit nafe` for the ten-filter run, then `--layers nafe rhef`, `--layers nafe wow` and `--layers nafe ael_iso_01`. The reference used the same recipe on the pre-02 engine with one concurrent layer, reusing that cache to render each pair. The ten-core, 24 GiB Apple Silicon Mac ran Python 3.14.11. The script sampled process RSS every 20 ms. CPU is the process share of the whole machine. Overlap counts time waiting on multiple futures. Peak reserved includes shared and pending claims still held at dispatch and excludes tracked arrays. The serial reference value is reconstructed from its initial fixed and NAFE claims. Other work, including regression tests, ran concurrently during parts of these measurements. Elapsed times describe these runs only.

| Filters | NAFE levels | Seconds | CPU % | Peak RSS MiB | Peak reserved GiB | Overlap s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ten, serial reference | 8 | 233.83 | 51.3 | 7522 | 7.06 | 0.00 |
| Ten, automatic | 5 | 248.72 | 62.8 | 7903 | 8.79 | 210.71 |
| NAFE + RHEF | 8 | 136.08 | 60.3 | 7760 | 9.33 | 25.14 |
| NAFE + guided WOW | 8 | 209.82 | 62.2 | 6346 | 6.16 | 0.00 |
| NAFE + ISO 01 | 5 | 150.43 | 55.5 | 6188 | 8.79 | 88.77 |
| Ten, additional test ceiling of 5423.4 MiB | 6 | 253.46 | 55.0 | 6949 | 5.09 | 0.00 |

The automatic batch started NAFE and ISO 01 together, then RHEF, Angular, MGN, WOW, FNRGF, ISO 04, NRGF and Tangential Detail. In the pair runs RHEF and ISO 01 each started with NAFE. Guided WOW started after NAFE completed. The automatic ten-filter run used the cache for a radial NAFE edit without recalculation.

For the pressure replay a temporary harness lowered the total limit to the smaller of its normal value and tracked usage plus 5423.4 MiB immediately after pinning the inputs. The live OS check stayed active. All ten starts were within budget. The sequence was NAFE, WOW, NRGF, ISO 01, Tangential Detail, RHEF, ISO 04, MGN, FNRGF and Angular. NRGF left 73.36 MiB free and Tangential Detail left 71.34 MiB, the tightest dispatch. Peak additional tracked plus reserved bytes matched the 5352.1 MiB forecast. Final reservations were zero. RSS includes inputs, allocator retention and native storage outside these claims. The ceiling applies to image accounting, not total process RSS.

All ten image and alpha SHA-256 pairs and the final composition matched the serial reference in both full runs. Each two-filter run matched its corresponding cached serial layers and composition. The full composition digest was `c8107b167bcb69348e341f0b1b8f185f2373f62c1329615fcd9017cde60e6421`. These are filter benchmarks. The graded PSB remains outside the historical pressure budget.

## Compact PSB options

29 December 2026, 10-core Apple Silicon, 24 GiB, Python 3.14.11. Each pair used fresh processes and automatic admission. The general reference used a copy of the working core before task 03. The candidate selected compact RGB16 assembly. Each export used one extra option, NRGF with the first [reference radial profile](roadmap/04-large-image-validation.md), both neutral grades, RGB alignment, atmospheric gradient and original prominences at +3 EV. DSE used amount 0.4, four scales and two iterations. NXT used intensity 0.4 and color 0.2. The deterministic substitute multiplied the normalized input by 0.95. TSE used automatic white.

The 4096 × 3072 crop-first case began at (1119, 950) on the 5810 × 4587 master. Each cell gives general → compact. Workspace is the output preflight in bytes per working pixel. Other columns are MiB sampled every 10 ms in the Python process. Preparation and assembly include exposure, edge coverage, base, composition and package construction. The traced column uses live allocations reported by `tracemalloc` during that interval. RSS includes the loaded master, native libraries and allocator retention. The whole-export peak includes filters and companion writing.

| Option | Workspace | Preparation and assembly RSS | Traced during assembly | Encoding RSS | Verification RSS | Whole export RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DSE | 250 → 202 | 5699 → 3794 | 3476 → 1711 | 3594 → 3813 | 3712 → 3865 | 5699 → 4017 |
| NXT substitute | 258 → 202 | 4153 → 4128 | 2311 → 1729 | 3617 → 3645 | 3706 → 3619 | 4153 → 4128 |
| TSE | 250 → 206 | 4172 → 3795 | 2380 → 1801 | 3703 → 3676 | 3761 → 3815 | 4172 → 4004 |
| Color Correction | 250 → 242 | 4080 → 4427 | 2230 → 1789 | 4621 → 4358 | 4650 → 4444 | 4650 → 4444 |

- The compact assembly claim after prepared storage was 178 bytes/pixel for DSE and NXT, 170 for TSE and 218 for Color Correction. Exposure reserved 96 bytes/pixel, or 108 with TSE. The float32 calibrated RGB guide was tracked before releasing that stage and released before encoding. The 124,003 selected TSE samples, shared white, percentiles, gains and highlight scale matched.
- DSE keeps full spatial support while calculating one B3 residual plane at a time. Validation and midtone arithmetic operate on 128 rows. NXT runs on the luminosity blend before grading. Its local 88 bytes/pixel fit within the compact assembly claim. Its two temporary RGB32F files need about 288 MiB on this crop before any final trim. The estimate checks the temporary directory separately. Subprocess and GPU memory are outside these numbers.
- Color Correction fits its two masks once from the pre-prominence RGB16 corona after releasing the float composites. Its preparation RSS rose in this run even though traced allocations and whole-export RSS fell. The writer and verifier retain separate 128-byte/pixel correction allowances and verify the snapshot, adjustments, profile and mask streams. The stored reference stays uncorrected.

On a 2059 × 1547 crop at (2101, 1718), the installed rc-astro 2.6.7 GPU model 3.1 produced identical NXT outputs in both processes. Traced assembly fell from 608 to 417 MiB. Whole-export RSS **increased** on that smaller crop for all four pairs, from 2575 to 2634 MiB for native NXT, 2582 to 2640 for DSE, 2655 to 2667 for TSE and 2571 to 2631 for correction. The lower claims reflect smaller live workspaces. They do not predict a fixed change in RSS.

A separate licensed probe on a synthetic 2059 × 1547 radial gradient sampled the CLI every 10 ms. Child RSS peaked at 610.81 MiB and the two temporary TIFFs reached 76,447,125 bytes. Cancelling a second run while the CLI was active reaped the process. Both runs left the temporary directory empty, the RGB input unchanged and zero reservations. Device memory was not measured.

The 2059 × 1547 master region also served as an independent working canvas with shifted geometry and an extra missing patch. Each option matched on that canvas and after full processing followed by a trim to (113, 109, 1801, 1331). Each trimmed main TIFF matched the corresponding uncropped rectangle. These runs used the NXT substitute. Partial final strips, missing samples, off-center geometry and distinct original prominence colors also have synthetic regression coverage.

Eight additional pairs used a synthetic 701 × 1123 canvas with a missing disk and off-center hole. Each option ran without grades or prominences, then with general warmth, enhanced corona warmth, green sky reduction and prominences. TSE used declared white 2.0. All matched.

All 24 pairs matched recipe metadata, ordered layers, visibility, modes, opacity, bounds, channel IDs and compressed channel bytes, including masks. The writer reopened and verified the channels. With both neutral grades and prominences, DSE and NXT had 44 channels each, TSE 40 and Color Correction 54 including group records. The stored composite matched the main TIFF. Decoded JPEG, RGB16, float source, validity and prominence pixels, TIFF descriptions and source manifests matched across routes. ICC comparisons excluded creation time. Input digests stayed unchanged and reservations returned to zero. See [native editor checks](validation.md#compact-psb-option-checks) for recomposition.

Use general assembly for multiple extra options together, mono, working heights below 1024 and TIFF layer packages. The licensed NXT check covered one macOS GPU crop. Larger native NXT inputs, other devices and Windows remain unverified.

## General export assembly

The [06 regression run](roadmap/06-release-readiness.md#local-candidate-checks) on 29 December 2026 exposed a second admission problem. After the two full PSBs and the small trim, all ten filters were cached. Full processing with a 2048 × 1536 output selection still used the entire 5810 × 4587 working canvas. Both TIFF paths passed preflight, then requested another 40 bytes per working pixel for monochrome composition while holding the entire assembly allowance.

| Output | Reserved GiB | Extra request MiB | Room MiB | Shortfall MiB |
| --- | ---: | ---: | ---: | ---: |
| TIFF layer folder with radial masks | 5.21 | 1016.63 | 973.83 | 42.80 |
| Standalone TIFF and JPEG | 5.16 | 1016.63 | 604.97 | 411.67 |

Both refusals cleaned up the staged files, pins and reservations. The same issue reproduced with a fixed budget on a 128 × 96 RGB canvas, including a general PSB. The larger assembly allowance already covers composition. Edge detection can also request 48 bytes per pixel when its cache is cold.

The revised exporter tracks the float64 base and optional RGB planes before releasing the preparation claim. It also tracks any new calibrated guide and prominence planes. Edge detection and composition run separately with their normal live checks. For this RGB recipe the retained planes use 38 bytes per working pixel (8 base, 24 color, 4 blended luminance and 2 edge coverage). The final assembly request covers the remaining 172 of 210 bytes per pixel for the TIFF folder or 170 of 208 for standalone output. Preflight, the forecast, compact PSB costs and system headroom policy are unchanged.

The regression tests cover an exact fit and a one-byte preflight deficit for all three general paths. A drop in OS headroom after composition leaves the final claim one byte short in a separate test. The export refuses, preserves a concurrent preview claim and removes the staged float sources.

Separate processes using the same sRGB profile compared 18 before-and-after pairs on the synthetic 128 × 96 MGN fixture with missing pixels and a radial mask. Each of mono and RGB used standalone output, a TIFF folder and a general PSB at native size, with a 91 × 73 trim and with the crop processed first. RGB included warmth and prominences. All 159 TIFFs, 18 JPEGs and six PSBs matched byte for byte. Of the 255 files compared, only the 18 project JSON files differed. Their absolute and relative source paths reflected the two test directories.

The [full working canvas replay](roadmap/06-release-readiness.md#reference-exports) passed both previously refused cases. The folder and standalone calls had 6.13 and 6.09 GiB available for the 1016.63 MiB composition claim. Final assembly requested 4.27 and 4.22 GiB with 6.09 and 6.55 GiB available respectively. Peak new allocations traced during the calls were 3367.7 and 2613.0 MiB. The retained cache predates tracing. Process RSS also includes the source and native libraries. The live readings differed between runs, so the fixed-budget tests isolate the accounting change.
