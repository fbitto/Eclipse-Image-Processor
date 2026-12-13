# CPU delivery A · 12 December 2026

Compared with `18cfa8fcf661` on Mac16,12, 24 GiB RAM, macOS 27.3 arm64,
low power mode off, Python 3.14.10, NumPy 2.5.4 with Accelerate, SciPy 1.18.1,
OpenCV 5.0.0.93, PySide6 6.12.0, tifffile 2026.10.15, Pillow 12.3.0 and
psd-tools 1.26.0. CPU budget 10. OpenCV reported 10 threads after requesting
the application's limit of two. Native BLAS and OpenMP limits were set to one.

## Correctness

The original suite passed 563 tests. The two new regression cases failed
against the original implementation, including both mono and RGB subtests.
The final suite passed 568 tests with `python -m unittest discover -s tests -v`.

- Continuous FNRGF leaves a gap when every measured sector has zero spread.
  This prevents smoothing across that annulus. Layer targets receive NaN,
  which the existing domain logic converts to zero alpha. Standalone constant
  frames retain their previous zero-contrast output. Repeated identical
  samples get exactly zero standard deviation even if their computed mean
  rounds slightly. Positive widths retain the existing floor and attenuation.
- The presentation cache includes mask shape, dtype and SHA-256 digest in
  the key shared by lookup and insertion. Explicit mutable masks cost one
  scan per request. Unmasked requests skip hashing. As with source pixels,
  callers must keep the mask stable while a job is rendering.

## Reproduction

Use the same script and environment in both checkout directories. Launch a
fresh process per case. The first call is cold for that workload, followed
by five warm calls. Imports and synthetic scene construction precede timing.
Process peak RSS includes them. Temporary export directories are discarded.

```sh
for job in fnrgf mgn stack opacity mono rgb cancel heartbeat tiff psb
do
    python scripts/benchmark_cpu.py "$job" --mp 2 > "$job.json"
done
python scripts/benchmark_cpu.py fnrgf --mp 24 > fnrgf24.json
python scripts/benchmark_cpu.py fnrgf --source "$MASTER" --geometry 1366 1042 279 > real.json
```

The synthetic scene contains a masked disk, a missing quadrant and a faint
streamer. The stack uses revised continuous FNRGF and MGN. Opacity edits
reuse prepared layers. Mono and RGB exercise a supplied mask. Cancellation
measures time from a timer's request to worker termination. Heartbeat measures
the maximum lateness of a 10 ms Qt timer during each background stack render,
a proxy for responsiveness. Export timings include the layered package.
The hash for each export covers the decoded final TIFF. PSB channel checks
also run inside the exporter.

## Real-image checks

The offscreen GUI validation script processed a local 2750 × 2084 mono
float32 eclipse TIFF at preview and native resolutions, including all nine
filter families and the combined view. The 16-bit RGB GUI TIFF matched the
expected presentation exactly. JPEG mean absolute error against the displayed
preview was 1.014 on the 0–255 scale. The source digest was unchanged.

A strong display stretch exposed concentric outer bands in the default legacy
FNRGF rendering. Repeating the same GUI recipe on the original code gave
zero changed pixels at both resolutions. The continuous revised benchmark
uses a separate fixed recipe.

## Upstream review

The [AEL comparison](https://github.com/PeterWar/Agentic-Eclipse-Library/compare/9ea4844...d8dea6a6)
covers 29 commits since the revision in the previous update notes. It includes
[AEL 1.6.0](https://github.com/PeterWar/Agentic-Eclipse-Library/commit/bc384dbd),
RAW alignment and cancellation work, and seam diagnostics.
[Experimental coverage NRGF](https://github.com/PeterWar/Agentic-Eclipse-Library/blob/d8dea6a6/ael/radial.py)
requires a positive sky-noise measurement in input units. It is separate from
the continuous Fourier operator fixed here.

[The upstream spline fix](https://github.com/PeterWar/Agentic-Eclipse-Library/commit/53e917e8)
centers log-luminance before spline fitting. On a 256 × 256 uniform field
of 0.3 with a masked radius of 32 px, the local radial helper produced a
maximum absolute residual of 1.11e-15. The local four-scale AEL WOW layer
uses linear luminance directly and returned 0.5 throughout observed pixels.
Evaluate spline centering separately for isotropic ACHF and NAFE before
changing those ports. No upstream code or dependencies were updated.

## Measurements

Times in milliseconds. Each cell gives the cold call, then the warm median
and warm range. Peak RSS is in MiB, original followed by candidate. Cases
use 2 MP unless labeled otherwise.

| Workload | Original | Delivery A | Peak RSS |
|---|---:|---:|---:|
| FNRGF | 297.5 / 279.1 (277.8–281.3) | 299.3 / 284.0 (280.9–285.2) | 606 / 607 |
| MGN | 156.4 / 160.8 (147.1–169.7) | 156.7 / 160.1 (150.8–188.4) | 688 / 702 |
| Stack | 339.6 / 326.6 (324.1–330.7) | 348.5 / 329.5 (326.6–331.7) | 905 / 907 |
| Opacity edit | 29.8 / 23.7 (23.2–24.0) | 29.3 / 23.1 (22.9–23.7) | 896 / 899 |
| Mono base | 10.9 / 0.002 (0.001–0.012) | 11.5 / 0.660 (0.647–0.695) | 252 / 250 |
| RGB base | 55.4 / 0.002 (0.001–0.005) | 54.2 / 0.654 (0.645–0.659) | 488 / 478 |
| Cancellation | 51.3 / 35.0 (34.6–37.5) | 47.1 / 35.2 (34.9–36.9) | 424 / 424 |
| Qt lateness | 6.3 / 6.3 (6.3–6.3) | 13.2 / 6.3 (6.3–7.5) | 906 / 909 |
| Layered TIFF | 682.4 / 658.1 (655.2–669.2) | 682.5 / 661.4 (657.3–685.5) | 1086 / 1089 |
| Layered PSB | 737.0 / 644.3 (643.3–656.9) | 757.2 / 650.8 (645.6–665.8) | 1164 / 1163 |
| FNRGF real 5.73 MP | 856.7 / 836.0 (832.9–854.5) | 868.4 / 838.9 (836.1–847.9) | 1350 / 1346 |
| FNRGF 24 MP | 2821.5 / 2709.4 (2692.1–2712.3) | 2723.1 / 2708.9 (2689.4–2762.9) | 4276 / 4334 |

The final output hashes agreed for every rendering workload. The mono and
RGB benchmarks each returned five warm cache hits. Explicit mask verification
adds about 0.65 ms per hit at 2 MP. System swap usage stayed at 984.19 MiB
at the sampled boundaries. These results establish a correctness baseline.
They do not demonstrate a speedup.

Only FNRGF was benchmarked at 24 MP. The 80 MP stress run was deferred on
this shared 24 GiB machine given the 4.23 GiB peak already seen at 24 MP,
existing swap use and absence of a process memory budget. No Instruments
trace or second-machine comparison was collected.
