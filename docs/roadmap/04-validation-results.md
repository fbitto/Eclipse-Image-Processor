# Large-image export validation

29 December 2026 · [Roadmap 04](04-large-image-validation.md) · [Release checklist](06-release-readiness.md)

**Both complete synthetic exports passed at 10,242 × 7,169 on the 24 GiB Mac.** See [full-size staged exports](#full-size-staged-exports) and the [updated memory estimates](#assembly-under-pressure). Earlier refusals below document the preceding implementations. All ten real-master exports at 5810 × 4587 or smaller passed.

The test host was a 10-core Apple M4 Mac with 24 GiB RAM and macOS 27.3.1. The existing Python 3.14.11 environment used NumPy 2.5.4, SciPy 1.18.1, psd-tools 1.26.0, tifffile 2026.10.15, Pillow 12.3.0, Astropy 8.0.2, PySide6 6.12.0 and psutil 7.2.2. The development tree was based on `8c933a5` with local changes. All full-size exports used automatic memory admission. Durations describe this session only.

## Large writer fixture

`python -B scripts/benchmark_psb.py --large --workers 10` started with 117.5 GiB free on the local volume. It wrote a 4,113,506,168-byte 10,242 × 7,169 PSB and verified all 29 channels and the merged image. The prepared fixture had five random masked layers plus black. Automatic disk spooling used ten codec workers. The directory peaked at 5,695,668 KiB allocated, sampled about every 100 ms. The writer reported 2482.4 MiB process RSS, 432.0 MiB above the prepared fixture, 8.881 s elapsed and zero outstanding reservations. It removed its temporary files. This test begins with a completed package and excludes image loading, filtering and assembly.

## Synthetic ten-filter replay

The search of two local astronomy image collections did not identify a readable RGB master with the required dimensions and metadata. A second pass inspected 14,731 image headers through the format readers and four more PSD headers directly. None matched 10,242 × 7,169 in either orientation. The 212 unreadable candidates were one empty JPEG and 211 files with FITS or TIFF extensions of at most 16 bytes each. None of the ten CoronaHDR EIP companion files contained both dimensions. This check covered FITS, TIFF, XISF, PSD and common rendered image formats. A real master at the requested size remains untested.

Run the [replay script](../../scripts/validate_large_export.py) in a fresh process for each case. Each destination must be new. Leave at least 35 GiB free per run and keep the system memory checks active. The default is Revised normalization to reproduce the original benchmark. For the [GUI default](#compatible-normalization-under-pressure), append `--normalization compatible` and use separate destinations. Compare hashes within the same normalization mode.

For the intended [cropped workflow](#crop-first-on-the-73-megapixel-master), start with the following command on macOS or Windows. Choose a new output directory. Coordinates are native pixels in x, y, width, height order. The full-frame commands below remain stress tests.

```bash
python -X utf8 -B scripts/validate_large_export.py cropped --graded --normalization compatible --crop-first 3380 1977 4096 3072
```

```bash
python -B scripts/validate_large_export.py /path/to/new/plain
python -B scripts/validate_large_export.py /path/to/new/graded --graded
```

For Windows PowerShell, run from the project root in the activated Python 3.14 environment. These commands create a fresh parent directory in the temporary folder. Use a volume with enough space for both retained bundles. Review any failure before proceeding to the next case.

```powershell
$run = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
python -X utf8 -B scripts/validate_large_export.py "$run/plain" 2>&1 | Tee-Object "$run/plain.log"
python -X utf8 -B scripts/validate_large_export.py "$run/graded" --graded 2>&1 | Tee-Object "$run/graded.log"
```

Check the exit code and final `Verified` line separately for each run. Keep logs outside the output folders. The script now prints the OS, processor, CPU counts, Python, NumPy, SciPy, RAM and image budget, then flushes scheduler decisions as work starts. Retain the NAFE worker count, concurrent layers, FFT shape, intensity levels, convolutions, claimed bytes and OS availability. If there is a failure, keep the full exception and last completed stage. Review paths in tracebacks before sharing. A preflight refusal does not establish a failure inside NAFE.

`SAMPLED_PEAK_BYTES` reports independent maxima during the export call, excluding input generation, loading and the later independent checks. Sampling every 50 ms can miss brief peaks. The destination measurement sums logical file lengths, including temporary files and finished outputs but excluding the synthetic input. Compare it with the total disk allowance. The ordinary application diagnostics remain unchanged. The final reservation and pin counts should both be zero. See [pressure replays](#reproducible-pressure-checks).

The script generates a native float32 RGB TIFF with seed 42, solar center at 53% of width and 49% of height, radius 6.5% of height, radial streamers, a red limb, sky gradient, noise, missing margins, a masked disk and two nonfinite holes. It loads the TIFF through the application, uses finite samples for validity and statistics, preserves the decoded source and calls `export_images` with the [ten-filter recipe](04-large-image-validation.md#reconstruct-the-reference). It keeps the synthetic input for inspection. Use the same settings on a higher-memory host and record the forecast, admission, worker counts, peak claims, RSS, staging, final artifacts and editor checks. A smaller 754 × 1025 exercise of the generator and both paths verified 70 and 85 channels respectively.

The following measurements describe the initial refusals. The [staged replays](#full-size-staged-exports) supersede them. The generated inputs were byte-identical, with 97.9839% observed pixels, center (5428.26, 3512.81) and radius 465.985 pixels. Each process started with zero cached filters.

| Case | Forecast additional GiB | Assembly requested MiB | Available MiB | Disk allowance / free GiB | Peak RSS MiB | Elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Plain | 14.36 | 11,483.8 | 6,153.2 | 23.47 / 106.43 | 4,443.2 | 11.01 |
| Graded with prominences | 17.64 | 14,845.0 | 5,933.5 | 28.59 / 105.67 | 3,980.7 | 11.58 |

RSS and elapsed time include generation and decoding. The export calls took 0.064 and 0.069 seconds to refuse. Neither reached filtering, NAFE or the codec. Both had zero peak and final reservations, released source pins and kept the decoded source unchanged. The only file in each new directory was the 881,115,160-byte input TIFF. No output or staging files appeared.

The initial check covered assembly only. For this 73,424,898-pixel cold run the forecast included 6 more bytes per pixel for preparation and 40 for ten retained planes, on top of the 164 or 212 for assembly. At admission the engine already tracked 1.17 GiB. With 90% of OS-available memory usable and the total capped at 80% of installed RAM, regular assembly needed about 16 or 19.6 GiB **available after loading** respectively. Live pressure, GUI snapshots and worker choices can change the requirement. Leave the automatic checks enabled. These refusals do not reproduce the historical Windows NAFE failure.

## Real master and crop matrix

The 5810 × 4587 CoronaHDR FITS and automatic companion gave 97.3941% finite observations and a separate 78.3513% coverage mask for statistics. The solar center was (3167.488, 2486.850) with radius 273.638 native pixels. The [reference settings](04-large-image-validation.md#reconstruct-the-reference) reconstruct all ten layers with `recipe(source, [])` at native scale and one radial profile each. Graded runs add both grade layers and original prominences. Both options use 0 EV presentation. The four optional stages from 03 remain off.

The rows follow execution order in one process. Small is (2144, 1718, 2048, 1536) and large is (1119, 950, 4096, 3072) in x, y, width, height order. Trim means process the full image and then crop. First means crop before processing with an isolated cache.

| Output | Cached / 10 | Export s | RSS MiB | Accounted MiB | Reserved MiB | Disk MiB | Bundle bytes | PSB bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full, plain | 0 | 293.35 | 6,930.1 | 8,912.1 | 7,761.6 | 1,994.7 | 2,033,089,465 | 1,520,259,164 |
| Full, graded | 10 | 42.58 | 7,312.0 | 6,996.1 | 4,778.2 | 2,510.2 | 2,300,998,607 | 1,790,690,150 |
| Small trim, plain | 10 | 10.88 | 6,230.9 | 5,776.2 | 3,761.5 | 248.5 | 260,537,434 | 201,024,702 |
| Small trim, graded | 10 | 18.29 | 6,037.5 | 6,996.1 | 4,778.2 | 278.1 | 291,598,023 | 232,202,700 |
| Large trim, plain | 10 | 18.46 | 5,592.3 | 5,776.2 | 3,761.5 | 1,002.2 | 1,050,862,674 | 805,910,992 |
| Large trim, graded | 10 | 27.56 | 6,515.3 | 6,996.1 | 4,778.2 | 1,286.8 | 1,177,541,389 | 933,897,924 |
| Small first, plain | 0 | 48.07 | 5,748.4 | 5,010.6 | 3,220.0 | 247.0 | 258,948,557 | 200,499,346 |
| Small first, graded | 0 | 51.35 | 3,903.7 | 5,010.6 | 3,220.0 | 273.4 | 286,721,438 | 228,486,518 |
| Large first, plain | 0 | 214.24 | 5,282.0 | 6,665.6 | 4,895.9 | 1,057.0 | 1,047,923,326 | 805,057,196 |
| Large first, graded | 0 | 217.45 | 4,323.4 | 6,665.6 | 4,895.9 | 1,287.1 | 1,169,099,378 | 927,881,148 |

Export time spans the API call, including verification and publication. Peaks are independent samples at approximately 50 ms intervals. Accounted includes tracked arrays and reservations. Disk measures logical file sizes in the new output directory, including staging, spooling and final files. Brief peaks can be missed. Other work on this Mac included a smaller generator check and native editor tests during parts of the matrix.

The first run started NAFE and RHEF with five CPU threads each and finished ISO 01, NRGF and Tangential Detail individually with ten each. Filter wall time was 262.706 s. The next five exports reused all ten layers. Small crop-first runs used up to four filters with two threads each (42.248 and 43.850 s). Large crop-first runs used two, starting with six threads for NAFE and four for ISO 01 (195.590 and 188.800 s). All runs used ten codec threads for encoding and verification. The full and large outputs spooled compressed planes to disk. The small outputs retained them in memory.

### Artifact checks

- Every RGB16 TIFF matched its stored PSB composite exactly. All four trimmed TIFFs matched the corresponding rectangle of the full TIFF. Crop-first results differed from those rectangles at 2,917,959 small and 12,355,143 large pixels in each treatment, consistent with the changed statistics.
- The graded full TIFF pixel SHA-256 was `cf9b48524fb3fd6cbb0d92d9a578702129b0fe1fa2bf095881e04bb9152faadd`, matching 01. The 62-byte increase over the earlier 1,790,690,088-byte PSB corresponds to the longer source path in padded XMP metadata.
- All JPEGs decoded at output size in RGB. The TIFF, PSB and JPEG sRGB profiles matched after excluding creation timestamps. Float32 luminance and RGB matched the source or its crop with zeros at missing samples. Validity matched finite observations. Recomputing prominences from the original RGB reproduced both sidecars and the PSB mask.
- The writer verified all 70 channels in each plain document and all 85 in each graded one. Rereading found 15 layers and 10 enabled masks or 18 layers and 13 enabled masks respectively. Each mask covered the output canvas from (0, 0). All ten radial channels matched the requested profiles after geometry adjustment.
- The stack started with black, hidden scaled input and display base. NRGF and FNRGF used Multiply at 102 and 128 of 255. RHEF, MGN, ISO 01, ISO 04, Angular, WOW, NAFE and Tangential Detail used Overlay at 128. RGB used Color, optional sky and corona grades used Linear Light, and edge and optional prominences used Normal. These final layers were fully opaque.
- Each call ended with unchanged source hashes, zero reservations, no pins and no staging directory. A separate offscreen Expert-mode export used the small crop-first rectangle, ten profiles, grading and prominences. Its 18-layer document had 13 masks and an exact composite. Opening its saved project in a new window restored the crop, settings, filter parameter signature and original source hashes.

### Native editor checks on macOS

The [native checks](../validation.md) used the graded PSBs. Errors are absolute channel differences from the corresponding EIP RGB16 TIFF, in levels out of 65,535. The last column compares the editor's own renders before and after disabling the prominence mask.

| Editor | Canvas | Mean | p99 | Maximum | Pixels changed by mask toggle |
| --- | --- | ---: | ---: | ---: | ---: |
| Photoshop 2027 (28.1.0) | 5810 × 4587 | 1.789 | 6 | 28 | 25,955,776 |
| Photoshop 2027 (28.1.0) | 2048 × 1536 trim | 1.858 | 6 | 15 | 2,917,760 |
| Affinity 3.3.4 | 2048 × 1536 trim | 0.708 | 3 | 6 | Unverified |

Photoshop matched layer names, order, blend modes, opacity, visibility and all 13 masks on both imports. The JSX probe toggled and restored the prominence mask before the final render. Affinity imported 18 layers with the scaled input hidden. Saving a native copy, closing it, reopening and exporting RGB16 again preserved all 18 layers and changed **zero** rendered pixels. Accessibility controls could not expand the parent to repeat the individual mask toggle. Earlier Affinity evidence remains separate.

## Memory plan for Windows and macOS

29 December 2026 · Initial proposal following [06](06-release-readiness.md#reference-exports), before the [radial filter changes](#native-radial-filter-results). Automatic limits have stayed the same. The [updated capacity estimates](#assembly-under-pressure) supersede the following table.

### Capacity for the full export

The same admission policy applies to both systems. With no competing reservations, additional room is the smaller of 90% of OS-reported available RAM and 80% of installed RAM minus tracked storage. The table uses the synthetic replay's 1.17 GiB tracked after loading. The figures come from the scheduler with simulated installed and available memory, ten CPU cores and the native reference geometry. Only the 24 GiB Mac has actual full-size replay results.

| Installed GiB | Maximum additional GiB | Plain and graded outlook on either OS |
| ---: | ---: | --- |
| 16 | 11.63 | Neither cold job fits even with an otherwise idle machine. |
| 24 | 18.03 | Both fit the installed cap in principle. Graded has only 0.39 GiB of margin there. Both failed under the observed load. |
| 32 | 24.43 | Both fit the installed cap. Check available RAM after loading and again at each stage. |
| 64 | 50.03 | Preferred reference host. Test serial and automatic scheduling separately, especially NAFE. |

For regular assembly the cold recipe needs at least 16.0 GiB available after loading for plain and 19.7 GiB for graded, rounded up to tenths. These are admission estimates. Extra snapshots, changing pressure and worker choices can raise demand. On the 64 GiB model, NAFE scratch ranges from 5.99 GiB for one level worker to 16.55 GiB for eight. Record the level count, FFT shape, concurrent work, requested bytes, available RAM and actual exception on Windows before attributing the historical failure to insufficient RAM.

### Where to reduce memory

Before the radial filter changes, with assembly set to zero in the model, `plan_tasks` and `serial_peak` required 13.85 GiB including shared preparation. NRGF alone requested 13.16 GiB of scratch. Even the smallest scratch claim, single-worker NAFE, needed 5.99 GiB before preparation and output. The ten retained image/alpha pairs cost 2.74 GiB and their radial masks another 1.37 GiB. Exposure and companion writing each have a separate 6.56 GiB allowance. Streaming masks alone cannot make this workload fit the observed 5.79–6.01 GiB of additional room.

1. **Keep a reference route.** Run the unchanged [synthetic cases](#synthetic-ten-filter-replay) on a machine with ample headroom. Collect per-stage RSS, workspace and temporary disk peaks, layer and mask hashes, merged pixels and sidecars. Keep the existing route on machines where it fits.
2. **Bound filter scratch first.** Start with NRGF. Preserve float64 radii, stable ordering, whole-annulus statistics, cross-annulus fits and partial-coverage corrections. Store sorted samples and residuals on disk and revisit them in passes. Check the entire filter against the reference before reducing its estimate. Profile each remaining filter independently. For NAFE preserve the FFT grid and interpolation order while investigating which full-frame buffers can be released or backed by disk. Independent image tiles can change global statistics and FFT rounding.
3. **Separate retained layers from working RAM.** For a constrained export, compute one layer at a time and stage lossless uint16 image and alpha planes outside the interactive cache. Blend in the original stack order by reading bounded strips. Generate editable masks with `mask_rows` using native coordinates. Compute global grade references before rendering strips. Stream exposure, merged RGB and companions as well as PSB channels. Keep the original and user-visible cache intact.
4. **Admit by live headroom.** Choose the regular or bounded route from measured costs, including scratch disk and final publication space. Recheck each stage. Keep automatic refusal when neither fits. Close handles before cleanup on Windows. Test cancellation, disk exhaustion and previous-output preservation on both systems. Verify whole-image parity and compare actual peak RAM and disk use on 16, 32 and 64 GiB hosts on each OS, plus the 24 GiB Mac. Keep editor validation separate.

### Full-size NRGF ordering experiment

Two fresh Python processes on the 24 GiB Mac used the synthetic geometry and missing-sample mask. The reference selected valid radii outside the disk and used the existing stable NumPy sort. The experiment scanned 64 rows at a time, appending uint32 row-major pixel indices to temporary files by 128-pixel radial band (64 complete two-pixel annuli). It recomputed float64 radii and stably sorted each band in increasing band order. Appending in row order preserves ties.

| Ordering only | Peak process RSS MiB | Temporary index files MiB |
| --- | ---: | ---: |
| Full sort | 2939.91 | 0 |
| Banded sort | 935.31 | 274.45 |

The largest band held 2,744,828 indices. Both sequences of 71,944,584 little-endian uint32 indices had SHA-256 `7cf87a6eecd820a27b4d010b9f4f4cb4f01339ddf360b259fa1c2ecbce96f53b`. RSS used the process high-water mark. This isolated experiment excluded source decoding, profile fitting, residuals and export. Its disk and RAM figures apply only to ordering. The next section records the complete filter check.

## Native radial filter results

29 December 2026 · Follow-up on the same M4 Mac after [06](06-release-readiness.md#local-candidate-checks). NRGF and Tangential Detail now share a compact row-major index. At this size the index takes at most 280.1 MiB. It stays in RAM because the later fit and projection steps set the peak. Neither filter writes scratch files.

- NRGF stably sorts bands of 64 whole annuli, keeps float64 radii and computes coverage in strips. It reuses one candidate buffer and accumulates the quadratic fits in complete groups. Each run still has one global spline.
- Tangential Detail keeps the same 128-pixel radial tiles, interpolation halo and angular kernel. It computes projection coordinates in blocks and limits simultaneous polar buffers on large frames.
- Forecast and runtime use the same scratch estimates. Reduced estimates apply to on-canvas centers, at least four million pixels within uint32 indexing and aspect ratios up to 2:1. NRGF requires AEL 1.6.1 and two-pixel rings. Tangential Detail requires revised normalization with denoising off. Other configurations retain conservative estimates.

### Isolated measurements

Each cell is peak process RSS in MiB from a fresh process, including the loaded source. The test used the native recipe with only the named filter enabled, a cold cache, the original statistics mask for the real master and finite support for synthetic data. Automatic admission remained enabled. RSS uses the macOS process high-water mark. The harness also sampled every 15 ms.

| Input | NRGF before | NRGF after | Tangential before | Tangential after |
| --- | ---: | ---: | ---: | ---: |
| Synthetic 2591 × 1581 | 1132.5 | 671.0 | 1264.7 | 731.1 |
| Real 5810 × 4587 | 5736.1 | 3055.9 | 5444.4 | 3016.9 |
| Synthetic 8192 × 5735 | 10385.2 | 5101.3 | 8425.1 | 4886.6 |
| Synthetic 10242 × 7169 | Refused | 6265.6 | Refused | 6908.6 |

At the first three sizes both filters matched the previous implementation exactly on raw float32 output, encoded uint16 image, alpha and mapping scale. Another 96 NRGF and 24 Tangential comparisons with small blocks agreed on missing samples, exclusions and varied geometry and settings. Automated checks cover ordering ties, sparse groups, projection seams, cancellation, exact fit and a one-byte shortfall.

At 10242 × 7169 the old individual requests were 14179.7 and 12954.3 MiB. The new requests including preparation and output were 5805.9 and 5633.9 MiB. NRGF took 32.72 s from a 4379.7 MiB baseline. Tangential Detail took 23.35 s from 4379.3 MiB with one polar tile at a time. Both preserved the input digest and released all reservations and pins. The old code could not run at this size, so the following SHA-256 values are replay references only. Hash C-order array bytes with the benchmark's `digest` function.

| Product | NRGF | Tangential Detail |
| --- | --- | --- |
| Raw float32 | `a5b93eb1a992b13e920ebde6205100f47afe6ca2dedbb74081caef90544fcf3a` | `b4dabac822109cce477438821bdabe8ea1215e20416c754db5a3dcf763acb485` |
| Image | `14ce88974a40cda54626ffc472b429c34011a44ef155454b222108cc9afc4476` | `cd622bf8f1bb4dfd3d2bfca82d86a42977a79459b31eb7fe84bfbb38b6869d6f` |
| Alpha | `df608bf10f3087b897ec64da557da8dc9f0f4488c7c39d030f2359b1d966ed9e` | `8e379778dd1ebb701c0474985aa3415b6e3c9519c4f2ee575a4a30d51eb2b52c` |

### Graded real master after the changes

The same 5810 × 4587 reference passed with a cold cache, ten filters, ten profiles, both grades and original prominences. Automatic admission selected six NAFE level workers. Filtering took 159.85 s and export including filtering took 198.23 s. At roughly 50 ms intervals, process RSS peaked at 7582 MiB, reservations at 9400 MiB and logical output including temporary files at 2510 MiB. The decoded sources stayed unchanged. Final reservations and pins were zero and no staging directory remained.

The 1,790,690,150-byte PSB contained 18 layers and 13 enabled full-size masks. Ten codec workers verified all 85 channels. Its stored composite matched the RGB16 TIFF exactly. The TIFF pixel SHA-256 matched the [previous graded result](#artifact-checks). The native JPEG decoded at the expected dimensions. Color profiles agreed apart from timestamps. Float sources, validity and the prominence mask matched the expected data.

Sampling the shared ACHF profile and Gaussian fits showed ISO 01 overlapping NAFE. Its 4- and 8-pixel fits ran together at the highest sampled process RSS. ISO 04 overlapped WOW, reaching about 6159 MiB during the 8- and 16-pixel fits. These samples include other live work. Measure each preset separately before changing its allowance.

### Memory after the first two filters

Simulating 16, 24, 32 and 64 GiB with ten cores gives the same minimum for all four. With assembly excluded, the cold ten-filter peak including preparation falls from 13.85 to **11.97 GiB**. ACHF ISO 04 now sets that peak. On 16 GiB even this exceeds the 11.63 GiB installed allowance after loading. The full export still needs **14.36 GiB plain or 17.64 GiB graded**. The [capacity table](#capacity-for-the-full-export) still applies on both platforms. Only the 24 GiB Mac was measured.

Both [synthetic commands](#synthetic-ten-filter-replay) ran again with fresh destinations. Plain requested 11483.8 MiB for assembly with 8872.5 MiB available. Graded requested 14845.0 MiB with 8695.6 MiB available. Both stopped before filtering, left only their generated input, preserved source hashes and released every reservation and pin.

## Native ACHF ISO results

29 December 2026 · Same 24 GiB M4 Mac and development environment. The two unbiased ACHF presets now calculate one Gaussian scale at a time in the original order. Each strip produces 1024 rows and includes a full convolution halo. The four 256-row edge bands keep their original coordinates. The log profile uses stable annulus grouping and evaluates only the angular cells needed to bridge the inner rings.

A first version sized each strip to the current kernel. On the smallest synthetic ISO 04 case this raised process peak RSS from 1075 to 1312 MiB. A common strip height across preset scales lets the allocator reuse the large buffers. The final version peaked at 756 MiB on that case. The filter can take longer. On the real master ISO 04 went from 7.23 to 11.93 s and ISO 01 from 20.15 to 36.21 s.

### Before and after

Each run used a fresh process, one cold layer from the [ten-filter recipe](04-large-image-validation.md#reconstruct-the-reference), the same masks as the radial measurements above and automatic admission. Values include the loaded source and use the macOS process high-water mark in MiB.

| Input | ISO 04 before | ISO 04 after | ISO 01 before | ISO 01 after |
| --- | ---: | ---: | ---: | ---: |
| Synthetic 2591 × 1581 | 1074.7 | 755.7 | 1082.7 | 792.9 |
| Real 5810 × 4587 | 4886.0 | 3154.9 | 4695.6 | 2905.6 |
| Synthetic 8192 × 5735 | 8830.4 | 5086.0 | 8107.4 | 5084.9 |
| Synthetic 10242 × 7169 | Refused | 7484.7 | Refused | 7479.7 |

For both presets, the first three sizes matched the previous radial residual and fit metadata, raw detail, encoded image and alpha exactly. Another 90 radial comparisons covered classic and unbiased fits, partial coverage, missing pixels, separate statistics and revised normalization. Regression tests compare the strip projection against a full-frame solve across holes and a strip boundary. Other tests check the upper median in each angular cell, stopping at an empty ring, exact admission and a one-byte deficit.

For the largest input, ISO 04 previously requested 12254.1 MiB with 9479.3 MiB available. ISO 01 requested 11553.9 MiB with 9269.5 MiB available. Each new request totaled **4901.6 MiB** including preparation and output. ISO 04 took 29.05 s from a 4377.4 MiB baseline. ISO 01 took 73.27 s from 4377.5 MiB. Both preserved the input digest, used no disk scratch and finished with zero reservations and pins. Only the preset scales at native resolution with unbiased edges, revised normalization and the [measured geometry limits](#native-radial-filter-results) receive the reduced estimates.

These SHA-256 values are full-size replay references. Automatic admission prevented an old-version comparison at this size.

| Product | ISO 04 | ISO 01 |
| --- | --- | --- |
| Raw float32 | `89a82df960ef36bcf054c1f3f20801dd3016a1efc9250da6f353f5ca9641e9a0` | `c264e2b4196a6e6edc4e96c412749327205e6b71c36caa2f136a7e931e7e541e` |
| Image | `ba9525da389f0ef3e2feb3f9db84ac310aa7a7db1f192f28b4a20591825b3e8a` | `1f5090b421e746c7e2f8703dfb5bca1a0479972bd6eb74bcc9afef5b8bdda5ef` |
| Alpha | `8e379778dd1ebb701c0474985aa3415b6e3c9519c4f2ee575a4a30d51eb2b52c` | Same as ISO 04 |

### Graded real master with both ISO changes

A fresh process used the same 5810 × 4587 master, ten profiles, both grades and original prominences. Automatic admission selected six NAFE level workers. All ten filters completed in 213.92 s. The export took 251.72 s. With 50 ms sampling, peak reservations fell from 9400 to 7126 MiB and the output directory including staging peaked at 2510 MiB. Process RSS peaked at 6.82 GiB during filtering and reached **7.55 GiB after filtering**. Overall peak RSS increased slightly from the earlier 7582 MiB to 7727 MiB even though both isolated filters used less memory.

Ten codec workers verified all 85 channels in the 1,790,690,150-byte PSB. The document had 18 layers and 13 enabled full-size masks. Its merged image matched the RGB16 TIFF exactly and that TIFF matched the [previous graded pixel hash](#artifact-checks). JPEG dimensions and profile, float sources, validity and prominence mask passed. Input digests stayed unchanged. No pins, reservations or staging directory remained.

### Memory after the ISO changes

The cold ten-filter estimate before assembly fell from 11.97 to **10.53 GiB**. Legacy FNRGF requests 10505.2 MiB alone including preparation and output. MGN needs 10503.5 MiB alone and sets the serial peak once the FNRGF output is retained. The next step is to measure both individually. For FNRGF preserve sector order and independent targets. For masked MGN preserve both Gaussian passes, support and the order of scale accumulation.

With 1.17 GiB tracked and ten CPU cores, the filter stage fits the installed cap at 16, 24, 32 and 64 GiB. It still requires about 11.71 GiB of OS-available RAM **after loading**. The [full export requirements](#capacity-for-the-full-export) remain 14.36 GiB plain and 17.64 GiB graded before allowing for system headroom. Neither full export fits the 16 GiB cap. Assembly and retained layers remain separate obstacles.

The shared Windows and macOS policy passed 36 simulated admission checks. For each installed size and each of the three stages, the checks used 9 GiB available, the minimum available byte count and one byte less. The installed cap remained in force. Only macOS with 24 GiB has hardware results.

### Full-size export retry after ACHF

Two fresh processes called the [synthetic replay](#synthetic-ten-filter-replay) with zero cached layers. Automatic admission stopped both at assembly before any filtering. Peak process RSS and elapsed time include generation and loading.

| Case | Assembly requested MiB | Available MiB | Disk allowance / free GiB | Peak RSS MiB | Elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain | 11483.8 | 8090.9 | 23.47 / 118.64 | 4457.8 | 5.93 |
| Graded with prominences | 14845.0 | 7973.9 | 28.59 / 117.49 | 4456.9 | 5.91 |

Both calls preserved the decoded source and left only the generated input TIFF in each fresh destination. Neither retained any reservations, pins or staging files.

## Legacy FNRGF and masked MGN results

29 December 2026 · Same 24 GiB M4 Mac and development environment. The two filters now pass automatic admission individually at 10242 × 7169. Both use RAM only for scratch.

- Legacy FNRGF groups pixels by explicit radial edges, then sorts samples stably by sector within each annulus. It evaluates independent targets in row order. The largest annulus limits the number of simultaneous harmonic fits.
- Masked MGN accumulates scales in order in strips of 512 output rows. Each side includes twice the largest active kernel radius, 240 rows for the native recipe, to cover both the mean and squared-residual convolutions. Common strip dimensions reduced allocator churn. A first version peaked at 1345 MiB on the smallest image, above the old 1148 MiB.
- Strength blending measures extrema globally and maps 128 rows at a time. Neutral layer encoding reuses a private copy for median and absolute deviation. The smaller scratch claims apply only within the [native geometry limits](#native-radial-filter-results). FNRGF also requires legacy order 3, 32 sectors, at least 100 linear bins and a 6 R outer radius no larger than half the shorter dimension. MGN requires serial scale execution with the default sigmas and truncation.

Each cell below is the peak process RSS in MiB, including the loaded source. Each process used one cold layer, the same masks and native settings as the previous comparisons and the macOS high-water mark.

| Input | FNRGF before | FNRGF after | MGN before | MGN after |
| --- | ---: | ---: | ---: | ---: |
| Synthetic 2591 × 1581 | 703.1 | 628.8 | 1147.6 | 968.5 |
| Real 5810 × 4587 | 3375.8 | 2770.6 | 4540.1 | 3082.0 |
| Synthetic 8192 × 5735 | 5785.2 | 4500.0 | 7679.9 | 5130.9 |
| Synthetic 10242 × 7169 | Refused | 6660.8 | Refused | 6877.5 |

Both filters matched the previous raw values, filter results, encoded images and alpha at all three smaller sizes. Another 252 comparisons covered FNRGF, masked MGN, blending and neutral encoding with varied masks, missing values and settings. Regression tests cover irregular edges, empty bins, distinct statistics and targets, strip boundaries, missing support, exact admission and a one-byte deficit. On the real master the MGN run increased from 6.19 to 10.39 s.

At 10242 × 7169 the old FNRGF request was 10505.2 MiB with 9224.8 MiB available. MGN requested 10503.5 MiB with 9235.6 MiB available. The new requests including preparation and output were **5807.6 MiB** and **5633.9 MiB** respectively. Both started near 4377 MiB RSS, preserved the source and released all reservations and pins. FNRGF took 4.37 s and MGN took 33.28 s. These full-size SHA-256 values are replay references only. The previous implementations could not run at this size.

| Product | Legacy FNRGF | Masked MGN |
| --- | --- | --- |
| Raw float64 before blending | `3984be58e86cebb9c69f35135470d8de04fc91c9b1d82e1f02db0b9165e88734` | `9464aa109bb601ac158a74728a2449b09219c7014674a51e817c894b4d391e1b` |
| Image | `b7448fc86bda89daae2d1260eb8f03cb27c8a167aab9328f14f07648e1ddff7b` | `feb8cf1b93509bf62b631389a9bd1e963652e982ca4c56e46a5a7fec482faec2` |
| Alpha | `fb2d41357e2e89cc1fe57d3f2242bc2330abb5c18a1d5c7e5e5dca2a60a901b6` | `8e379778dd1ebb701c0474985aa3415b6e3c9519c4f2ee575a4a30d51eb2b52c` |

### Graded real master after FNRGF and MGN

The cold 5810 × 4587 reference used ten filters and profiles, both grades, original prominences and six NAFE level workers. Filtering took 177.83 s and the export took 211.76 s. Sampling every 50 ms showed independent peaks of 7165 MiB RSS, 8300 MiB reserved and 2510 MiB of output including staging. The reservation peak rose from 7126 MiB in the preceding run even as peak RSS fell.

Ten codec workers verified all 85 channels in the 1,790,690,150-byte PSB. It contained 18 layers and 13 enabled full-size masks. The stored composite matched the RGB16 TIFF exactly. The TIFF reproduced the [graded pixel hash](#artifact-checks). JPEG dimensions, profiles apart from timestamps, float sources, validity and prominence mask passed. Input digests stayed unchanged. No pins, reservations or staging directory remained.

### Memory after FNRGF and MGN

The cold ten-filter estimate before assembly fell from 10.53 to **9.24 GiB**, requiring at least 10.27 GiB of OS-available RAM after loading, rounded up. On this Mac a fresh filter-only run with 8.82 GiB OS-available requested 9458.0 MiB with 8130.2 MiB available under the automatic limit. It stopped before submission, preserved the source and released all pins and reservations. Continuous RHEF requested 9198.4 MiB alone. Guided WOW requested 9177.9 MiB alone and set the peak with the RHEF result retained.

Even eliminating all scratch for RHEF and WOW in a planning calculation leaves **8542.9 MiB** for the Angular step including preparation and output, 412.7 MiB over the measured budget. Setting Angular scratch to zero as well leaves a lower bound of 6832.8 MiB at single-worker NAFE. This calculation used `serial_peak` with all ten output charges intact. No job ran with these hypothetical zero-scratch estimates.

The [Windows and macOS model](#capacity-for-the-full-export) passed all 36 admission checks again at 16, 24, 32 and 64 GiB. With ten cores and 1.17 GiB tracked, the filter stage fits each installed cap. Complete jobs still require **14.36 GiB plain or 17.64 GiB graded**. Neither fits the 16 GiB cap. At 32 and 64 GiB both depend on available RAM. Only the 24 GiB Mac was measured.

Both [synthetic replays](#synthetic-ten-filter-replay) stopped at the assembly check before filtering. The elapsed times and process peaks include generation and loading. Each fresh destination held only its synthetic input afterward. Decoded source hashes were unchanged and no reservations, pins or staging files remained.

| Case | Assembly requested MiB | Available MiB | Disk allowance / free GiB | Peak RSS MiB | Elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain | 11483.8 | 8629.9 | 23.47 / 118.64 | 4456.6 | 5.99 |
| Graded with prominences | 14845.0 | 8216.2 | 28.59 / 117.87 | 4456.7 | 5.96 |

## Continuous RHEF, guided WOW and Angular ACHF

29 December 2026 · Same 24 GiB M4 Mac and development environment. The previous implementations ran individually at all four sizes, including 10242 × 7169 with 10.09–10.40 GiB of OS-available memory after loading. The checks kept automatic limits and the original source, statistics and target masks.

- Continuous RHEF measures only observed rings, keeps a stable compact index and builds one log-quantile distribution at a time. It releases that index before selecting targets by block. The reduced estimate requires native geometry, two-pixel rings, 257 quantiles and no confidence weighting.
- Guided WOW reuses private buffers after their last read within each block. It retains the whole-image Gaussians, the order of the symmetric taps, the unsuppressed reference and the noise statistics. Up to four blocks run together. The first change reduced RSS on three smaller cases but raised the largest from 7858 to 8014 MiB during the paired step. The revised step gathers five vertically offset strips per block and shares their horizontal padding across taps. The eight-scale estimate includes those strips, the active block workspace and 128 MiB of fixed headroom.
- Angular ACHF writes the polar residual into its padded grid, wraps the seam and releases forward buffers before preparing inverse weights. Up to four strips run together. The lower estimate accounts for both padded float32 planes and the larger of the forward and inverse strip workspaces. It applies to the native revised preset with one-degree angular and four-pixel outer sigmas. An initial run at 8192 × 5735 raised peak RSS from 4719 to 4846 MiB. Reusing the private Gaussian result and signed display buffer brought it down to 4522 MiB.

The [native geometry limits](#native-radial-filter-results) apply to the lower RHEF and Angular claims. The 7.46 GiB scratch replay now admits seven NAFE level workers alongside RHEF. Those two filters need 7.20 GiB together. Eight workers would need 7.74 GiB.

### Isolated RHEF, Angular and WOW measurements

Each cell is peak process RSS in MiB from a fresh process with one cold filter. Values include input loading. The measurements use the macOS high-water mark with an additional 15 ms sampler for the filter stages. OS memory pressure varied across runs. RSS includes allocator and residency effects, so the admission model retains headroom above the observed incremental peaks.

| Input | RHEF before | RHEF after | Angular before | Angular after | WOW before | WOW after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Synthetic 2591 × 1581 | 844.3 | 683.3 | 919.9 | 661.8 | 1123.7 | 828.2 |
| Real 5810 × 4587 | 3864.6 | 2833.9 | 3108.0 | 2707.6 | 3806.4 | 3129.2 |
| Synthetic 8192 × 5735 | 5862.2 | 4642.9 | 4718.7 | 4521.8 | 6297.8 | 5228.3 |
| Synthetic 10242 × 7169 | 9326.2 | 6755.4 | 7351.0 | 5923.6 | 7858.3 | 5504.5 |

| At 10242 × 7169 | Request before MiB | Request after MiB | Time before s | Time after s |
| --- | ---: | ---: | ---: | ---: |
| RHEF | 9198.4 | 5697.2 | 15.27 | 15.12 |
| Angular | 8542.9 | 5665.9 | 13.25 | 20.43 |
| WOW | 9177.9 | 6430.1 | 173.42 | 183.05 |

Requests include shared preparation and the output pair. All 12 comparisons matched exactly for raw filter values, encoded image and alpha. Each preserved the source and left zero pins and reservations. None used disk scratch. In each of two Python environments 154 further comparisons matched the earlier implementations across masks, nonfinite samples, independent targets, quantile ties, Gaussian support, signed contrast and WOW noise reduction. Regression tests also covered one byte below the required memory, exact fit, empty rings, disconnected targets and polar seams.

### Full-size ten-filter batch

**Verified on macOS with 24 GiB.** The first full batch used the initial WOW change before the padded strips. In a fresh process the scheduler admitted all ten layers on the synthetic 10242 × 7169 master. It requested 7.42 GiB with 8.72 GiB available under the automatic limit and 9.69 GiB OS-available. The previous 9.24 GiB estimate would have refused at this reading. Filtering took 675.59 s. Process RSS peaked at 9662.2 MiB including the loaded source. This test stopped at the cached image and alpha pairs. It used no scratch files and excluded composition, masks for radial opacity, grading and output files.

Automatic scheduling ran one layer at a time with ten CPU threads available. NAFE chose two of three eligible level workers for 616 intensity levels and 615 convolutions on a 10800 × 7500 padded FFT grid. Its claim of 7.77 GiB included its output. Shared preparation reserved another 420.14 MiB before transferring live arrays into tracked storage. The final tracked total was 4.25 GiB with all ten layer pairs cached, zero reservations, no pins and the source digest unchanged.

The final run with padded WOW strips admitted the same 7.42 GiB minimum with 8.27 GiB available under the automatic limit and 9.19 GiB OS-available. The initial NAFE dispatch reserved 8.18 GiB overall with 95.34 MiB free. Both runs used the same worker counts and dispatch order. Filtering took 710.72 s with **8645.7 MiB peak process RSS** on the second run. All ten encoded image and alpha pairs were byte-identical between runs. Both runs retained the source digest and ended with no reservations or pins.

| Layer in dispatch order | Claim including output GiB | First run s | Final run s |
| --- | ---: | ---: | ---: |
| NAFE | 7.77 | 269.59 | 276.91 |
| Guided WOW | 5.87 | 173.62 | 186.88 |
| ACHF ISO 01 | 4.38 | 72.78 | 83.89 |
| NRGF | 5.26 | 32.86 | 32.91 |
| Continuous RHEF | 5.15 | 12.14 | 12.69 |
| ACHF ISO 04 | 4.38 | 23.32 | 23.49 |
| Masked MGN | 5.09 | 43.15 | 43.76 |
| Tangential Detail | 5.09 | 23.78 | 25.03 |
| Legacy FNRGF | 5.26 | 4.39 | 4.66 |
| ACHF Angular | 5.12 | 19.94 | 20.48 |

All six earlier image and alpha pairs matched the recorded hashes. RHEF, Angular and WOW matched the preceding revision on raw values, encoded images and alpha, including WOW's unsuppressed reference. NAFE has its first replay reference at this size. The historical Windows failure remains open. SHA-256 values below are over the C-order uint16 arrays.

| Filter | Image | Alpha |
| --- | --- | --- |
| RHEF | `6111d24f10f5ff154f2d72c59c3bf45c03227b2877e4257adda2f04bc921ae19` | `df608bf10f3087b897ec64da557da8dc9f0f4488c7c39d030f2359b1d966ed9e` |
| Angular | `a3add56a09ac93fe493f24b2c3c1e796a9e978a71a25573581ebe9c227a8aec3` | `6492d29ed7eee8c5df0957e202b7b4da6e155d53b65da59420815014c60eda0b` |
| WOW | `ed6aedec33a90de6c591518ea3df0b7c497953b43a7329e46c9ae5db20b9c2f2` | `8e379778dd1ebb701c0474985aa3415b6e3c9519c4f2ee575a4a30d51eb2b52c` |
| NAFE | `10f17d4aecef187181e58da12e4eeb2079be20b0cbc2b4a60830144c5e0c4b59` | Same as WOW |

To repeat with the input retained by the [synthetic replay](#synthetic-ten-filter-replay), run this in a fresh Python process from the repository root, supplying the path to `synthetic.tif` as the first argument.

```python
from scripts.benchmark_layers import (FilterWorker, LayerEngine, digest, load_source,
                                      prepare_parameters, recipe, requests)
import sys
import numpy as np

source = load_source(sys.argv[1], (.53 * 10242, .49 * 7169, .065 * 7169), None)
image = source['full']
original = digest(image)
valid = np.isfinite(image)
params = recipe(source, [])
params.update(valid_mask=valid, statistics_mask=valid)
params = prepare_parameters(params, image.shape, source['preview'].shape, image.shape)
engine = LayerEngine()
completed = engine.prepare(FilterWorker(), image, params)
assert completed == 10
for name, variant, settings, _ in requests(params):
    layer = engine.layer(None, image, settings, name, variant, calculate=False)
    print(variant or name, digest(layer['image']), digest(layer['alpha']))
assert digest(image) == original and not engine.memory.reserved and not engine.memory.pins
```

### Remaining memory demand

With ten cores and 1.17 GiB tracked, the cold ten-filter estimate including preparation fell from 9.24 to **7.42 GiB**. This requires at least 8.25 GiB of OS-available RAM after loading, rounded up. Single-worker NAFE is the largest individual request at 6832.8 MiB. The peak in descending scratch order comes at Tangential Detail with seven earlier outputs still resident. The final ten uint16 image and alpha pairs occupy 2.74 GiB.

All 36 modeled admission checks passed for 16, 24, 32 and 64 GiB under the shared Windows and macOS policy. The tests covered 9 GiB available, exact fit and a one-byte deficit for filters alone, plain export and graded export. The [full export requirements](#capacity-for-the-full-export) remain **14.36 GiB plain and 17.64 GiB graded**. Neither fits the 16 GiB cap. Larger systems need sufficient live headroom throughout processing. Only the 24 GiB Mac was measured.

### Graded real master after RHEF, Angular and WOW

The same 5810 × 4587 RGB master ran with a cold cache, ten profiles, both grades and original prominences. Automatic admission selected six NAFE level workers. Each peak below was sampled independently every 50 ms. Disk includes staging. The first run overlapped a separate focused test process. The second ran alone.

| WOW implementation | Filtering s | Export s | Peak RSS MiB | Reserved MiB | Output MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full padded planes with reused buffers | 249.34 | 287.24 | 7372 | 7055 | 2510 |
| Padded strips with reused buffers | 224.20 | 261.92 | 7876 | 7055 | 2479 |

The second run reached 6.61 GiB during filtering and **7.69 GiB during PSB encoding**. Lower individual filter peaks did not carry over to the overall export peak. Both runs reproduced the [graded TIFF pixel digest](#artifact-checks). Ten codec workers verified all 85 channels in each 1,790,690,150-byte PSB. Both had 18 layers, 13 enabled full-size masks and an exact merged composite. JPEG dimensions, profiles apart from timestamps, float sources, validity and the prominence mask passed. Input digests were unchanged. Final reservations and pins were zero and no staging directory remained.

### Full-size export retries after the three filters

Both [automatic replays](#synthetic-ten-filter-replay) ran in fresh processes before and after the last WOW change. All four stopped at assembly preflight with zero cached filters. Each retained only the generated input, preserved the decoded source and released every reservation and pin. The times and process peaks include generation and loading.

| Case | Assembly requested MiB | Available MiB | Disk allowance / free GiB | Peak RSS MiB | Elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: |
| First plain | 11483.8 | 9811.6 | 23.47 / 119.02 | 4456.8 | 6.26 |
| First graded | 14845.0 | 9655.1 | 28.59 / 118.26 | 4456.7 | 6.26 |
| Final plain | 11483.8 | 8445.3 | 23.47 / 115.20 | 4456.7 | 6.26 |
| Final graded | 14845.0 | 8148.0 | 28.59 / 114.44 | 4456.5 | 6.37 |

### Next memory constraint

The batch started with 8.72 GiB of additional room. At that headroom, keeping 6 bytes per pixel of preparation and 40 bytes per pixel of filter outputs leaves about **81 bytes per pixel** for assembly. At the previous 7.94 GiB reading it leaves 70. Even the 16 GiB model's installed ceiling leaves only 124. Regular assembly used 164 bytes per pixel plain and 212 graded. The separate 96-byte exposure and presentation-base stages plus the same preparation and outputs already total 9.71 GiB. Live headroom can change between stages.

Staging the ten pairs alone saves at most 40 bytes per pixel. The [stage measurements](#real-master-strip-comparison) led to separate changes for exposure, base, composition, grading and companion writing. EIP still uses regular assembly when it fits.

### Assembly under pressure

The [new assembly path](../architecture.md#memory-and-scheduling) preserves the interactive cache. Generating masks during hashing, compression and verification avoids retaining 1.37 GiB. The presentation worker keeps the full native sky fit and corona reference, computes the two grade layers and repeats the same Color blend in strips to apply them. The TIFF, pre-prominence merge and JPEG each use the original floating-point pixels at their respective stages.

The plain assembly estimate fell from 164 to 58 bytes per pixel and the graded estimate from 212 to 68. With in-memory filter storage the forecast includes 6 bytes per pixel of shared preparation and 40 for ten output pairs. Tangential Detail sets the minimum plain peak. The graded peak comes at assembly. With cold filters staged on disk both peaks come at single-worker NAFE. The following figures are GiB, with OS availability rounded **up** to hundredths and no competing reservations or extra GUI snapshots.

| Cold export | Assembly | Minimum extra workspace | OS available after loading |
| --- | ---: | ---: | ---: |
| Plain, in-memory filters | 3.97 | 7.42 | 8.25 |
| Neutral grades and original prominences, in-memory filters | 4.65 | 7.80 | 8.67 |
| Plain, staged filters | 3.97 | 6.67 | 7.42 |
| Neutral grades and original prominences, staged filters | 4.65 | 6.67 | 7.42 |

The common Windows and macOS policy passed 32 modeled admission checks with in-memory filters and another 32 with staging available. For each of 16, 24, 32 and 64 GiB installed, both recipes passed at exact fit, at 9 GiB available and at installed RAM minus 2 GiB available. They refused one byte short before dispatch. The model used ten cores and approximately 1.17 GiB tracked. All four installed ceilings can now admit both recipes. On the 16 GiB model both need strips even under light load. On the other three, EIP can choose regular assembly when enough headroom remains after filtering. Actual OS pressure can still stop a job between stages. Only the 24 GiB Mac was measured.

The first plain trial used an intermediate 66-byte estimate and retained radial masks. It started with 7.90 GiB additional room, ran NAFE with one level worker, WOW and ISO 01, then stopped at the next serial check after 619.94 s. Tangential Detail needed 6614.2 MiB with 6483.8 MiB available. Process RSS peaked at 7476 MiB. A fresh run with row masks refused before filtering at 7162.7 MiB available against 7594.5 MiB required. Both left only the generated input, preserved source hashes and released every reservation and pin. The next revision removed redundant copies during RGB loading and shares immutable filter alpha planes after comparing every pixel. Admission continues to charge each new pair in full.

### Real-master strip comparison

The 5810 × 4587 reference was exported before and after the assembly change. A diagnostic 4 GiB image ceiling forced strips before introducing filter staging. The in-memory filter cache was cold for the plain export, then warm for both graded exports. The graded reference restored the automatic ceiling. Each pair matched in layer names, modes, opacity, visibility, all compressed channels, merged RGB16 bytes, TIFF pixels, decoded JPEG and numerical companions, including both prominence TIFFs. The plain pair had 70 channels and 1,520,259,164-byte PSBs. The graded pair had 85 channels and 1,790,690,150-byte PSBs. Both reproduced the earlier pixel hashes.

| Stage reservation, MiB | Plain regular | Plain strips | Graded regular | Graded strips |
| --- | ---: | ---: | ---: | ---: |
| Exposure and optional prominences | 2440 | 96 | 2440 | 1627 |
| Presentation base | 2440 | 1220 | 2440 | 1220 |
| Mono composition | 1017 | 1017 | 1017 | 1017 |
| Assembly after accounting for prepared planes | 3762 | 1067 | 4778 | 1118 |
| Companion writing | 2440 | 915 | 2440 | 915 |

The image budget accounts for live arrays and reserved work. It does not bound process RSS. For example, the graded strip run reached 5515 MiB RSS during assembly. The regular graded run reached 5967 MiB there and 6154 MiB during encoding. These samples include earlier allocations in the same process.

### Cold graded FITS with staged filters

An additional run forced all ten cold pairs to disk with a diagnostic 4 GiB ceiling and live system checks. The first comparison matched every filter but found a difference in the sky grade. A loading optimization had interleaved the planar FITS channels. This changed float32 rounding during grading and affected 224,266 output pixels, with a maximum absolute difference of 4 RGB16 levels. The loader now preserves the original channel layout in its single private copy. A regression test checks both strides and ownership.

Repeating the graded export after the fix reproduced all 85 compressed channels and the original [TIFF pixel digest](#artifact-checks). Layer names, modes, opacity, visibility, mask presence, merged RGB16 bytes, decoded JPEG and every numerical TIFF matched the regular reference. The 1,790,690,150-byte PSB contained 18 layers and 13 masks. The two synthetic TIFF inputs also retained identical channel layouts and float32 bits after the loader fix, checked in 96-row blocks. The full-size results below were measured before that FITS fix.

The 5810 × 4587 run used three NAFE level workers on a 6000 × 4800 FFT grid and ten codec threads. The forecast was 3.48 GiB extra with 3.57 GiB available. Filtering took 264.90 s and the full export took 308.64 s. Peak RSS was 3704 MiB. Reservations peaked at 3412 MiB and tracked plus reserved at 4054 MiB. Temporary filter files used 1017 MiB. The destination peaked at 3504 MiB sampled against an allowance of 11.37 GiB. Input hashes were unchanged. All reservations, pins and staging directories were released.

### Full-size staged exports

After reducing RGB copies, a further plain attempt peaked at 3360 MiB including loading, down from 4458 MiB. It still stopped at preflight with 6894.3 MiB available against 7594.5 MiB requested. The next revision stages uncached filters only when there is room on the destination volume for the output and both sets of temporary files. With ten cold filters the extra 2.74 GiB holds exact uint16 image and alpha pairs. Each worker releases the corresponding reservation after writing. A private export cache reads the staged planes by row and closes each handle before returning. If the disk allowance cannot be confirmed, the in-memory estimate applies.

The following replays used the validation script with 50 ms sampling of RSS, reservations, tracked plus reserved storage and logical disk use. Disk peaks include staging and publication, excluding the input. Brief spikes can be missed. Each run started in a fresh process with zero cached filters, used one layer worker with ten CPU threads, and allowed one NAFE level worker on a 10800 × 7500 FFT grid. The writer and verifier each used ten threads.

| Case | Additional room GiB | Disk allowance / free GiB | Filter / total s | Peak RSS MiB | Reserved MiB | Accounted MiB | Disk MiB | PSB bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Plain | 6.82 | 26.21 / 105.29 | 762.67 / 843.26 | 6961 | 6833 | 8029 | 8824 | 4,568,472,610 |
| Neutral grades and original prominences | 7.14 | 31.32 / 98.80 | 819.83 / 938.37 | 8577 | 6833 | 8029 | 10098 | 5,236,687,220 |

The plain PSB passed verification of 70 channels across 15 layers, including ten enabled native masks. The stored RGB16 composite exactly matched the TIFF. Its pixel SHA-256 was `f07e4d48d48d48a0434233b61fc365a078829cbf5f1e7cfd84c29c168fafa16a`. The peak during filtering was 5964 MiB RSS. The largest sampled RSS was during presentation base preparation.

The graded PSB passed verification of 85 channels across 18 layers with 13 enabled masks. The stored composite exactly matched the RGB16 TIFF with pixel SHA-256 `3d974b4c8680760621e234f19d1006468819960109f47860ee94c08d5bed82e3`. Filtering peaked at 7289 MiB RSS, assembly at 8417 MiB and encoding at 8566 MiB in 50 ms samples. The prominence mask matched its PSB channel. The presentation stage retained the original unmasked RGB16 prominence layer.

The complete bundles occupied 5,919,614,919 and 6,592,237,043 bytes. Both JPEGs decoded at native dimensions. All three profiles in each export agreed. Float32 sources preserved the original units with zeros at missing samples and exact validity. The ten radial masks matched separately generated native planes. Reopening both PSBs and decoding one grayscale channel plus the alpha of each filter reproduced all 20 SHA-256 hashes from the earlier [filter-only batch](#full-size-ten-filter-batch) in each file. Each run ended with unchanged input hashes, zero reservations, no pins and no staging directories.

An independent offscreen Expert-mode check used the generated source, ten filter requests, ten curves, neutral grading, alignment, atmospheric correction, original prominences and a 4096 × 3072 export selection. The crop dialog reported minimum assembly estimates of 4.65 GiB for full processing and 2.48 GiB for crop first. Saving a version 5 project and reopening it in a fresh window restored identical settings, source hashes and filter parameter signature.

Photoshop 2027 (28.1.0) opened both full-size PSBs. The [native probe](../validation.md#repeat-the-check-on-macos) matched names, blend modes, opacity, visibility, layer order and enabled masks. The mask toggle changed 70,140,189 pixels for Tangential Detail on the plain stack and 71,943,918 for Prominences on the graded stack. After restoring the masks the mean, 99th percentile and maximum differences from EIP were 1.545, 5 and 14 for plain and 1.819, 6 and 14 for graded, in RGB16 levels.

### Reproducible pressure checks

Run `python -B -m unittest discover -s tests -p test_large_export.py -v` for the [128 admission cases and diagnostics](../../tests/test_large_export.py), 64 per normalization mode. These use the actual ten-filter settings and scheduler, with a broadcast canvas, simulated RAM and disk readings and no numerical layer allocations. With 25 GiB free for plain or 30 GiB for graded, the product and codec spool fit but ten extra pairs do not. With 64 GiB free the scheduler can use either route. For each installed size, recipe and disk condition, check exact fit, a one-byte deficit, 9 GiB available and installed RAM minus 2 GiB available. Each accepted case dispatched all ten jobs with claims within budget. The one-byte deficits stopped before dispatch. All released their pins and reservations.

A separate 32-case check supplied simulated values through the Windows `GlobalMemoryStatusEx` and macOS `sysconf` branches, with the same available RAM through psutil. Both produced the following first dispatch for a cold graded job with sufficient disk. The table assumes installed RAM minus 2 GiB available **after loading**. The claim includes preparation, outputs and all concurrent scratch. It excludes previously tracked buffers.

| Installed GiB | NAFE workers with 10 / 16 CPU threads | Concurrent filter | Initial claim GiB with 10 / 16 threads |
| ---: | ---: | --- | ---: |
| 16 | 2 / 2 | None | 8.18 / 8.18 |
| 24 | 3 / 3 | None | 9.69 / 9.69 |
| 32 | 5 / 5 | None | 12.71 / 12.71 |
| 64 | 6 / 8 | ACHF ISO 01 | 18.59 / 21.61 |

At 9 GiB available, all models selected one NAFE worker alone and a 6.67 GiB initial claim. The 64 GiB result explains why an actual Windows report needs the CPU count and simultaneous jobs. These are scheduling decisions only. They do not measure FFT allocations on Windows.

Under heavier load on the 24 GiB Mac, a new full-size graded run forecast a 2.71 GiB deficit but the early error reported only the 707.40 MiB missing for output assembly. The revised error preserves the live check and includes the whole-job forecast. A repeat with 4.35 GiB OS-available and 3.91 GiB of extra budget correctly identified NAFE as the limiting stage at 6.67 GiB, with a 2.76 GiB forecast deficit and a separate 755.75 MiB shortfall for assembly. Both refusals left only the input. No filter ran and final reservations and pins were zero.

Before and after the message change, the 1025 × 754 plain and graded checks used Unicode paths and redirected CP1252 output on macOS. Their respective 70 and 85 compressed channels, merged RGB and decoded TIFFs matched across revisions. The graded PSB size differed by two bytes with a different source path in padded XMP. The final destination samples were 60,964,737 and 67,761,283 bytes. The harness rejected Python optimization mode before creating files because it disables verification assertions. The [full-size successful exports](#full-size-staged-exports) predate this diagnostic revision.

## Compatible normalization under pressure

29 December 2026 · The reference runs used Revised normalization. The GUI defaults to Compatible. On the same 24 GiB Mac a cold 5810 × 4587 preparation of MGN and unbiased ISO 04 in Compatible mode requested 4447.8 MiB with 3836.8 MiB available. The safety check stopped before either filter started.

With the same 3836.8 MiB additional ceiling and live OS checks, both filters subsequently completed. Shared preparation reserved 152.50 MiB. ISO 04 ran first with a 2.08 GiB claim. MGN waited for its scratch, then used 1.87 GiB. Both used ten CPU threads. The replay took 22.66 s and sampled 3.05 GiB peak process RSS. Both layers were cached with no outstanding reservations or pins.

The ring display now uses compact row-major indices, one ring of float64 detail at a time and 256-row interpolation. Sequential float64 radius sums preserve the weighted histogram result. Angular ACHF delays radius allocation until after polar processing. No normalization selection, filter, coverage or opacity changes automatically.

The native ISO and Angular presets retain their previous geometry, scale, edge, sigma and encoding guards. Tangential Detail requires native two-pixel display rings, normalization encoding and no denoising for the new path. With Compatible normalization these filters now reserve the larger of their numerical workspace and 80 bytes per pixel for display. The latter allows 64 bytes plus 25% margin. Live storage includes detail, radii, masks, the four-byte index, bounded grouping scratch and strip intermediates. Filtering and display run in sequence. Shared preparation and output claims remain separate. The [earlier restrictions](#native-radial-filter-results) applied before this revision.

### Paired FITS measurements

Each process used `scripts.benchmark_layers.recipe(source, [name])` with `normalization_mode='compatible'`, native parameters, finite validity and CoronaHDR coverage. The smaller input used `ExportCrop(1119, 950, 4096, 3072, 'first')`. A 10 ms sampler recorded process RSS during cold `LayerEngine.prepare`. The table shows the full master. Scratch excludes shared preparation and output. Traced peaks include new allocations during preparation. The RSS samples include earlier allocations and depend on allocator reuse and system load. Some processes overlapped other checks.

| Filter | Scratch MiB before → after | Peak traced B/px before → after | Sampled RSS MiB before → after |
| --- | ---: | ---: | ---: |
| Unbiased ISO 01 | 4238 → 2033 | 43.2 → 40.6 | 2883 → 1705 |
| Unbiased ISO 04 | 4194 → 2033 | 43.2 → 39.1 | 2993 → 1699 |
| Angular | 2847 → 2033 | 43.2 → 39.2 | 2500 → 1760 |
| Tangential Detail | 4448 → 2033 | 52.2 → 52.2 | 2972 → 2187 |

Both sizes matched the previous image, alpha and composition SHA-256 digests for every filter, 24 matches in all. All final reservations were zero. Crop traced peaks stayed at or below 54.1 B/px. On the crop, ISO 04 sampled RSS rose from 1588 to 1592 MiB. Tangential stayed near 1720 MiB. These results do not imply a reduction in every process peak. A separate 2049 × 3073 ring display check reduced traced allocations from 28.95 to 8.01 B/px with either float32 or float64 radii. All 256 additional pairs matched, including narrow support, missing data, strided input, sparse spread and the global fallback.

### GUI export with a partially populated cache

The offscreen PySide6 window opened the CoronaHDR companion, prepared only MGN at native resolution, then enabled unbiased ISO 04 and Tangential Detail. The three radial profiles followed the reference fractions in request order. The neutral grade and original prominences used the [04 settings](04-large-image-validation.md#reconstruct-the-reference) with the GUI default five samples per axis and 3 R exclusion. Both jobs exported the 2048 × 1536 rectangle at (2144, 1718) through the crop dialog and export thread. Automatic admission remained enabled.

| Compatible mode | Full processing then crop | Crop first |
| --- | ---: | ---: |
| OS available at output check | 5.17 GiB | 5.14 GiB |
| Assembly claim | 1.69 GiB | 594 MiB |
| Sampled process peak | 4168 MiB | 3776 MiB |
| Sampled temporary files | 457 MiB | 179 MiB |
| PSB bytes | 133,217,956 | 130,173,182 |
| Export interval | 27.63 s | 6.67 s |

Full processing reused MGN, ran two filters with five CPU threads each and staged 203.33 MiB of filter planes. The two workers reserved 4.17 GiB together. Crop first recalculated all three. Both restored controls and left the full-size MGN cache intact, with no transient planes, pins or reservations. Reopening both projects restored the complete settings and crop modes. The same workflow had also passed with Revised normalization before this change.

Each PSB had 11 layers, 50 channels and six enabled masks. The stored composite matched the RGB16 TIFF exactly. The JPEG decoded at the requested dimensions and all three ICC profiles agreed. Float luminance, RGB and validity matched the loaded input rectangle with missing pixels zeroed. The prominence mask matched its PSB channel. The three-filter check is separate from the ten-filter benchmark and from native editor testing.

### Compatible capacity model

At 10,242 × 7,169 the ten-filter model needs **7.42 GiB OS-available after loading** with destination space for staging. Single-worker NAFE still sets the minimum. Without staging, Compatible needs 8.85 GiB for either recipe in the ten-core model. These are minimum admission estimates with the benchmark's tracked inputs. A GUI snapshot, competing jobs or a later decline in available memory can change the outcome.

The [platform replay](#reproducible-pressure-checks) now covers 64 simulated cases across both modes, Windows and macOS, 10 and 16 threads, four RAM sizes and two pressure levels. Both platform branches agreed. At 9 GiB available all selected one NAFE worker. With installed memory minus 2 GiB available, the 16, 24 and 32 GiB cases retained the earlier worker counts and claims. At 64 GiB, Compatible started ISO 01 alongside six or eight NAFE workers, claiming 19.96 or 22.98 GiB respectively. The 5810 × 4587 scheduler test with 7.46 GiB for scratch now pairs ISO 01 with six NAFE workers, leaving four threads for edge fitting.

## Crop first on the 73-megapixel master

The working assumption is a crop selected by the photographer. The [replay](#synthetic-ten-filter-replay) loads the complete 10,242 × 7,169 synthetic master and keeps it available. **Crop first** uses the selected pixels for all ten filters. Processing the full frame and trimming at the end preserves different statistics and still needs full-frame filter memory. EIP never selects a crop automatically.

The first test rectangle was (3380, 1977, 4096, 3072), retaining 17.1% of the pixels and the 465.985 px solar radius. The script used Compatible normalization, ten radial profiles, neutral grading, alignment, atmospheric correction and original prominences. The automatic reference ran with 4.76 GiB OS-available after loading. NAFE used six workers, 616 levels and 615 convolutions on a 4320 × 3200 FFT grid alongside ISO 01. The stored RGB16 composite matched the TIFF. All 18 layers and 13 enabled masks passed verification.

### Why crop size matters

The previous strip test rejected a neutral grade if the fit rectangle exceeded about a tenth of the working area. A crop can cross that threshold because the 6 R × 3.3 R atmospheric fit keeps its original size. The [new estimate](../architecture.md#memory-and-scheduling) includes the additional rectangle at 256 bytes per excess pixel, then chooses the smaller eligible assembly. Here the fit spans at most 2797 × 1539 pixels. Assembly drops from 2.48 to 1.52 GiB. The larger regular route still runs when sufficient memory is available.

Legacy order-3 FNRGF with 32 sectors and at least 100 linear bins previously required the 6 R outer radius to fit within half the shorter side. The native bound now covers a radius up to the shorter side. With shorter side S and outer radius at most S, a ring has width at most S/100. Expanding its edges by half a pixel diagonal bounds the count of pixel centers by the enlarged annular area. Even at S = 1414 this occupies under 7% of S². The existing worker limit uses the measured largest count to keep simultaneous fits within one eighth of the canvas. Clipping a ring at a boundary can only reduce its count. The other [native geometry constraints](#native-radial-filter-results) remain in force.

Four isolated checks used luminance from 4096 × 3072, 2796 × 2796, 5500 × 2850 and 5450 × 4000 rectangles of the synthetic input, including offset centers. All image, alpha and composition hashes matched across the FNRGF admission change. Traced peaks stayed below 50.0 B/px in these runs. With the 4096 × 3072 export, the FNRGF scratch estimate fell from 2496 MiB to about 930 MiB. Only the admission calculation changed.

Two additional runs set the prepared count to exactly 100 linear bins. A centered 2796 × 2796 crop with a 2795.91 px outer radius had a largest ring of 202,927 samples. The worker cap selected four fits. An offset 5500 × 2850 crop selected ten. Their traced peaks including preparation were 52.6 and 52.0 B/px. Sampled process growth reached 82.5 and 73.6 B/px respectively, within the claims including preparation, the fixed 64 MiB allowance and output.

### Pressure and platform checks for the crop

The replay used the 24 GiB Mac. Diagnostic ceilings limited additional tracked bytes after the source and validity mask were charged, with the live system check still active. The source, interpreter, native libraries and other resident pages remain outside that additional allowance. The automatic run used regular assembly. Under pressure, staged filter pairs took 480 MiB and the forecast included up to 5.37 GiB of destination space.

The previous code refused a 2.90 GiB ceiling before dispatch. Assembly and retained results needed 3096.0 MiB with 2909.6 MiB remaining after the crop snapshot. The revised fit allowance passed that boundary even before the FNRGF change. It ran four NAFE workers alongside MGN. During package construction peak traced allocations were 496.1 MiB against a 1.24 GiB assembly reservation after prepared planes.

After both changes, the export completed with **2.00 GiB of additional image budget**. NAFE ran first with four level workers and no concurrent filter. All 85 compressed channel payloads, layer names, blend modes, opacity, visibility, mask bounds and enabled states matched the automatic reference in both diagnostic runs. The TIFF, decoded JPEG, float luminance and RGB, validity, prominence pixels and prominence mask also matched. The RGB16 pixel SHA-256 was `27a8c1174d9dfd4d31b5ae7f307dfad155d55dbcf608e435d96eb278615dfebc`. Both staged files were 947,289,270 bytes compared with 947,289,280 for the reference. The source paths differed.

| 4096 × 3072 graded | Process RSS MiB | Reserved MiB | Tracked plus reserved MiB | Destination MiB | Export seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Automatic reference | 4138 | 3638 | 5170 | 1322 | 80.46 |
| 2.90 GiB additional, fit change | 3889 | 2821 | 4137 | 1750 | 148.04 |
| 2.00 GiB additional, both changes | 3429 | 1908 | 3224 | 1749 | 142.83 |

These are independent peaks sampled every 50 ms during export. Destination excludes the synthetic input. Some filter measurements ran concurrently with the diagnostic exports. Durations are observations only. Every run preserved the source, removed temporary files and finished with zero pins and reservations.

Another 96 simulated first-dispatch cases used the same crop, both normalization choices, Windows and macOS memory APIs, 16/24/32/64 GiB installed, 10/16 threads and three available-memory levels. In Compatible mode, with either 9 GiB or installed minus 2 GiB available after loading, all four sizes paired ISO 01 with six or eight NAFE workers. Initial claims including snapshot and preparation were 3.51 or 4.03 GiB respectively. With 2 GiB OS-available, the 90% policy left 1.8 GiB. All four models staged filter outputs and started NAFE alone with three level workers and a 1.72 GiB claim. These are scheduling predictions. Actual Windows allocations remain unmeasured.

### Larger crop with automatic admission

30 December 2026 · On the same 24 GiB M4 Mac, the 5450 × 4000 rectangle retained 29.7% of the 10,242 × 7,169 synthetic master at native scale. The previous run was interrupted during filtering. It released every pin and reservation and left only the input. The repeat used a fresh destination and the unchanged candidate.

```bash
python -X utf8 -B scripts/validate_large_export.py cropped22 --graded --normalization compatible --crop-first 2703 1513 5450 4000
```

With 4.74 GiB available after loading and a cold cache, the automatic check admitted all ten filters. NAFE ran alone with six level workers, 616 intensity levels and 615 convolutions on a 5625 × 4320 FFT grid. WOW and ISO 01 followed with five threads each. Temporary filter pairs took 831.60 MiB. Strip assembly needed a 1.89 GiB reservation compared with 4.30 GiB for regular assembly.

The export interval was 129.90 seconds. Independent 50 ms samples peaked at 4159 MiB process RSS, 4352 MiB reserved, 5652 MiB tracked plus reserved and 3197 MiB on the destination excluding the input. The 1,698,325,806-byte PSB contained 18 layers and 13 enabled masks. Verification covered 85 channels in 53 groups. The stored composite matched the RGB16 TIFF exactly, with TIFF pixel SHA-256 `b72ce056c3a5926d5200889290127d7c943e19626185596a6f05541936937f35`. The ICC profiles, decoded JPEG, radial masks, float sources, validity and prominence checks passed. The source hashes were unchanged. No staged files, pins or reservations remained.

## Remaining work for release review

The desktop automation connection failed before Affinity 3.3.4 could open the large test document. Repeat the [native import, mask and save/reopen checks](../validation.md#repeat-the-affinity-check) using the graded synthetic PSB. The earlier real-master Affinity result covers 5810 × 4587. Use a native 10,242 × 7,169 RGB master with valid metadata when available. Repeat both recipes on Windows, record live memory and NAFE worker counts, and check the same files in native editors. The historical Windows NAFE failure remains unresolved. The 16, 32 and 64 GiB models need hardware validation. See [release readiness](06-release-readiness.md#staged-export-revision).
