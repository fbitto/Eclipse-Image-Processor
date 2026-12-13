# CPU delivery C · 13 December 2026

Compared with the local [delivery B](cpu-delivery-b.md) snapshot on the
same 24 GiB Apple Silicon Mac, Python 3.14.10 and Accelerate.

## Tangential detail

The layer path now receives the signed linear increment directly. The
standalone worker still returns a reconstructed float32 image by default.
The radial taper is applied once to the increment, with operator gain one
for layers. Each display encoder then applies the requested gain once.
Uniform fields return zero detail so ring normalization cannot amplify
floating-point noise. Missing targets stay outside layer coverage.

The regression fixture adds an angular harmonic of amplitude 1e-8 to a
unit background, masks the limb, and compares samples at the angular seam
against a direct float64 Gaussian weighted sum. The reconstruction rounds
to one while the signed path preserves the increment. A separate check
covers both flat-field display modes and exact one/four-worker parity.

Parallel tiles use one worker per FFT, at most four concurrent tiles and
the existing CPU and physical memory limits. Batch admission includes
the polar workspace based on the farthest corner and 131 radial samples
including halos. Interpolations reuse a tile-local coordinate array.
Tangential and NAFE multiply disposable spectra in place. Shared frequency
kernels remain read-only during convolution.

## Interaction

The 50% view prepares the resized source in a task thread. Repeated requests
share the same resize. Completion checks the source identity, current zoom
and closing state before dispatching the current recipe or a display refresh.
The export worker creates the luminance copy, mask and isolated layer cache.
The GUI holds the source identity and captures widget values before handing
off work. This relies on the existing application contract that source arrays
remain immutable and edits create replacement arrays. Controls are
disabled during export. Export cache merging still checks source identity.

Tests deliberately block resizing or snapshot copying while a Qt timer
runs. Zooming away during preparation must leave only the newer request.
The existing export test also verifies that edits after the copy cannot
alter the worker's pixels. Tests ran with Qt offscreen on macOS.

## Workspace measurements

The operator fixture used a 1000 × 2000 float32 array with values
`1 + .1*sin(x*.025) + .1*cos(y*.014)` and valid radii greater than 150 px
around (980, 490). Four CPU workers, one cold call and five warm calls
per process. NAFE used sigma .08, window 129 and level step .5 for a
short, repeatable FFT workload. The table shows warm medians and process
high-water marks. Tangential timings use the reconstructed API.

| Case | Delivery B | Delivery C | Peak MiB B / C |
|---|---:|---:|---:|
| Tangential | 257.8 ms | 251.6 ms | 802 / 594 |
| NAFE | 148.8 ms | 145.8 ms | 442 / 421 |
| Layered TIFF | 644.0 ms | 596.9 ms | 1043 / 1047 |
| Layered PSB | 627.5 ms | 626.6 ms | 1130 / 1122 |

The isolated scheduling comparison on the original implementation gave
239 ms for parallel tiles with one FFT worker versus 485 ms for serial
tiles with four FFT workers. The two strategies had identical reconstructed
output hashes. Their respective peak RSS was 797 and 505 MiB. The final
implementation reduces this memory tradeoff. The small timing changes
between deliveries are machine-specific.

Export cases used `scripts/benchmark_cpu.py tiff` and `psb` at 2 MP.
The TIFF writer interleaves RGB or RGBA in strips targeting 256 KiB and
compresses up to eight strips concurrently. A separate single-write probe
of a 4000 × 6000 uint16 ramp with shared RGB and opaque alpha used 364 MiB
before and 180 MiB after. Other processing stages still determine the peak
of the entire 2 MP export. The PSB writer reports unique compressed bytes.
The measured stack held 2.78 MiB across ten distinct compressed planes
for 24 channels, so the existing deduplicating writer was retained.
No whole-document PSB streaming or 80 MP stress run was attempted.

## Image checks

The full unittest suite passed all 586 tests, including seven new cases.

- The reconstructed Tangential and NAFE fixtures retained exact hashes.
  The RGB export fixture without Tangential matched delivery B for all
  19 decoded TIFF arrays and 31 PSB planes including merged RGB. Tests
  cover odd final strips, unassociated alpha, interrupted TIFF staging and
  PSB publication failure.
- On the 2750 × 2084 real eclipse source, all 16 preview/native compositions
  without Tangential were identical. The four affected compositions were
  Tangential alone and the combined stack at both resolutions. Maximum
  absolute native differences were 1.055e-5 and 1.550e-6 respectively.
  The final tile-buffer refinement preserved both recipes' layer pixels
  and alpha exactly at each resolution.
- The GUI RGB16 TIFF matched the current PSB presentation exactly. Compared
  with delivery B, 2,346 pixels changed by one code. The RGB8 JPEG changed
  at 247 pixels by at most four codes. Its mean absolute error against the
  current GUI preview was 1.014 codes. The inspected limb difference crop
  showed scattered changes. Local difference maps and radial profiles are
  retained under the ignored `.cache/cpu-delivery-c/` directory.
