# CPU delivery B · 12 December 2026

## Scope and policy

The application shares one image memory budget across layer engines,
presentation caches, preview jobs and exports. The default is half of
installed physical RAM (12 GiB on the test Mac), with a 2 GiB fallback
if RAM is unknown. This is an engineering choice that leaves space for
the OS, Qt, native libraries and other applications. It estimates image
memory and does not impose a hard limit on process RSS.

- `core/memory.py` counts live NumPy allocations by their backing array.
  Views, cached layers shared with export and other aliases count once.
  A weak reference continues to charge evicted data held by a consumer.
  The two-source and two-base cache limits still apply. Under byte pressure,
  caches discard oldest entries until the minimum job fits. Active layer
  sources are pinned. A renderer can continue using an evicted base.
- `LayerEngine.prepare` reserves shared samples, output pairs and scratch
  before submitting work. The CPU and physical RAM worker limits still
  apply. The largest estimated filter in a batch sets the cost per worker.
  A batch that fits at lower concurrency runs with fewer workers. Direct
  layer calls have their own reservations. Cleanup runs on success, failure
  and cancellation, after outstanding helpers have stopped.
- The initial scratch estimates in bytes per pixel are 208 for FNRGF and
  RHEF, 256 for MGN, 320 for WOW, 384 for NAFE and 192 otherwise. Fixed
  batch allowances cover 6 bytes per pixel for preparation and 4 for each
  pending image/alpha pair. These are conservative estimates. Reservations
  can temporarily overlap completed outputs until the batch finishes.
  FFT padding, allocator behavior and extreme aspect ratios can change RSS.
- GUI display, export snapshot, composition, edge coverage and export jobs
  reserve their own workspaces. The PSB estimate includes extra space per
  editable layer. The numerical worker and export thread surface errors
  through their existing error paths. A job that cannot fit even one
  worker stops with required and available MiB. No approximate tiling,
  resolution change or recipe modification is applied automatically.
- The budget covers the application processing and export paths. It cannot
  prevent allocations in a file decoder or in standalone low-level numerical
  calls outside those jobs. Export still snapshots the source on the GUI
  thread. Scheduling that copy elsewhere remains part of delivery C.

## Data reuse

FNRGF and RHEF use broadcast float64 coordinates. The two former dense
grids occupied 16 bytes per pixel. Radius, angular conventions and radial
edge calculations are unchanged. The layer engine caches an immutable
float32 canvas with validity and statistics support per source and revision.
Filter transport buffers remain private. Area reduction uses a private
float32 buffer with zeros at missing positions and separate support weights.

In-process signatures now hash contiguous buffer views directly. A strided
mask needs one contiguous temporary. A request shares the mask digest with
helper threads and nested calls. The next request recomputes it, so in-place
edits between requests invalidate the cache. As before, sources and job
parameters must remain stable during processing. No saved recipe schema
changed.

## Benchmark

Compared with the local [delivery A](cpu-delivery-a.md) snapshot on the same
24 GiB arm64 Mac, Python 3.14.10 and Accelerate. Both trees ran the same
`scripts/benchmark_cpu.py` in fresh processes, one cold call followed by five
warm calls. Rows use 2 MP unless labeled otherwise. For RHEF run
`python scripts/benchmark_cpu.py rhef --mp 2`. RSS includes preparation.
Equality uses the last rendered output digest or decoded final TIFF digest.
| Workload | A median (range), ms | B median (range), ms | A / B peak MiB | Equal output |
|---|---:|---:|---:|---|
| FNRGF | 288.8 (288.5–289.0) | 283.1 (280.8–302.1) | 609 / 561 | True |
| RHEF | 913.9 (912.0–916.7) | 917.5 (915.8–951.6) | 588 / 519 | True |
| FNRGF + MGN | 343.2 (337.3–348.9) | 332.1 (327.7–352.5) | 909 / 821 | True |
| Opacity edit | 24.0 (23.3–24.7) | 22.5 (21.6–23.3) | 860 / 820 | True |
| Layered TIFF | 659.6 (656.5–664.1) | 644.3 (637.9–647.5) | 1089 / 1044 | True |
| Layered PSB | 640.7 (636.4–662.3) | 628.6 (622.7–640.2) | 1165 / 1124 | True |
| FNRGF real 5.73 MP | 847.2 (837.0–856.1) | 806.6 (801.8–813.1) | 1352 / 1216 | True |
| FNRGF 24 MP | 2713.0 (2694.9–2726.8) | 2573.5 (2564.2–2618.2) | 4331 / 3909 | True |

Peak RSS fell in every measured case. FNRGF at 24 MP saved 422 MiB, about
9.7%. The RHEF median increased by 3.6 ms and its timing ranges overlapped.
These measurements establish memory savings on this machine. They do not
predict timing improvements on other hosts. The 80 MP test used a scalar
broadcast to check admission with a 12 GiB budget. FNRGF was rejected
before dispatch without allocating an 80 MP image or a filter workspace.

## Verification

A separate 400 × 320 RGB fixture contained a masked disk and missing
quadrant, with continuous FNRGF and RHEF. Both versions wrote TIFF and PSB
packages. The 19 decoded TIFF arrays and all 31 decoded PSB planes including
the merged channels matched by SHA-256. Layer order and names agreed.

The complete suite passed 579 tests, including 11 new memory, geometry and
mask tests. On the local 2750 × 2084 eclipse TIFF, all 20 preview and native
compositions from `scripts/validate_real_image.py` matched delivery A pixel
for pixel. The decoded GUI RGB16 TIFF and RGB8 companion JPEG also matched
their previous versions exactly. JPEG mean absolute error against the GUI
preview was 1.014 on the 0–255 scale. Validation used offscreen Qt on macOS.
Windows and a second RAM configuration were not benchmarked.
