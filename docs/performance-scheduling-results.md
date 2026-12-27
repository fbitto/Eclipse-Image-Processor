# Native filter scheduling measurements

27 December 2026 · EIP 0.7.3 working tree · [Implementation handoff](performance-optimization-handoff.md)

## Reproduction

Use a fresh application process for each sample. Run from the repository root with the desktop dependencies installed.

```bash
python scripts/benchmark_layers.py /path/to/226FFT_EIP_aesthetic.fits
python scripts/benchmark_layers.py /path/to/226FFT_EIP_aesthetic.fits --layers nafe rhef
```

The benchmark prints the reconstructed recipe, timings, process RSS, CPU use and hashes. The timer excludes file loading, composition and export. Use the same input and companion in each process. Keep the FITS, downloaded settings and generated images outside the repository.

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

Reservations apply at different times. Encoding retained 524.63 MiB of compressed data for 29 distinct planes. The writer reopened the PSB and verified all 60 channels across 14 editable layers and the black background, plus the merged RGB. The TIFF had three uint16 channels and the JPEG decoded at native size. The budget reported zero outstanding reservations after publication. This run used the default export options with PSB layers enabled. Photoshop and the full ten-filter stack at 10242 × 7169 remain untested.

### Streaming the merged RGB

The writer now uses a single buffer of up to 4 MiB to convert rows to big-endian planar RGB16. At 10242 × 7169 the former pair of full-size conversion buffers required about 840 MiB. The writer also skips the initial blank RGB image and shares scalar values across the black and opaque planes.

The following comparisons ran in separate processes with four plane workers, identical ICC bytes and 5 ms RSS sampling. Each row covers one write and reopen of a prepared layer package. Timings exclude filtering, package assembly and layer hashes. The writing peak includes channel compression. The last column covers both writing and verification.

| Input | Writer | Write time | Starting RSS | Peak RSS while writing | Overall peak RSS |
| --- | --- | ---: | ---: | ---: | ---: |
| 10242 × 7169 synthetic RGB ramp, one grey layer | Previous | 0.62 s | 629 MiB | 1905 MiB | 2156 MiB |
| Same ramp | Streaming | 0.52 s | 629 MiB | 641 MiB | 1198 MiB |
| 5810 × 4587 RGB FITS, NRGF | Previous | 4.88 s | 3431 MiB | 3816 MiB | 4020 MiB |
| Same FITS | Streaming | 4.86 s | 3342 MiB | 3542 MiB | 3714 MiB |

Both pairs produced identical whole-file SHA-256 hashes. Verification checked eight channels on the ramp and 24 on the FITS, plus the merged RGB in both cases. The ramp compressed to just 0.46 MiB of distinct layer data versus 226.41 MiB for the FITS. The starting RSS varied between FITS runs, so the change in overall peak includes differences in memory retained before writing. The verifier still loads the stored RGB through psd-tools.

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
