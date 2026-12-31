# L7.27 · Saturation at the detector

[Parent](07-lunar-limb-protection.md) · [Exposure support](07-26-exposure-support.md)

## Criteria before tracing the RAW files

Determine whether CoronaHDR rejected clean RGB at the L7.26 gaps. Hold the
recorded white levels, geometry, registration, lunar exclusions, defects and
low-signal decisions fixed. Verify the SHA-256 of every accepted input.
Reproduce the prepared and registered saturation flags, including observed
controls, and the unresolved mask. Match a binary Bayer impulse test through
the production demosaic and interpolation to floating-point precision.

Count a candidate only if at least one eligible exposure passes the low-signal
test and every clipped photosite has zero coefficient in every output channel.
Report the 40 Canon pixels in nine detached gaps separately. Check whether a
nearest-site rule admits contamination. Reject any rule that accepts clipped
contributions. A clean footprint alone cannot guarantee usable weight, and a
small coefficient cannot bound the missing radiance. Keep the study read-only.

## Result · 31 December 2026

**Keep the integration rules.** The current square mask rejects some unused
green samples. The main Canon prominence interruption persists even with the
exact footprint. It needs a cleaner observation at that lunar position.

[Canon at 400%](../../../../CoronaHDR/artifacts/l727/diagnosis.png) ·
[Detector evidence](../../../../CoronaHDR/artifacts/l727/evidence.log) ·
[Display trials](../../../artifacts/l727/widths.png)

### From the RAW mosaic to a missing pixel

The [CoronaHDR audit](../../../../CoronaHDR/scripts/audit_saturation_footprint.py)
checks each accepted light against its recorded digest, active area, Bayer
pattern and white levels. The values were 15,311 for Nikon and 13,660 for
Canon on every phase. This tests the recorded thresholds. Independent sensor
linearity or blooming measurements were unavailable.

For each registered point, invert the frame transform including the canvas
origin. At each of the four surrounding detector coordinates, trace the native
channel and the mean of the same-color neighbors for each missing channel.
At red and blue sites all nine positions contribute. At green sites the
central sample replaces the green estimate, leaving five positions. Sum the
coefficients of samples at or above white per channel through bilinear
registration. For each pixel take the smallest maximum channel coefficient
among eligible frames that pass the low-signal check. Zero means no clipped
photosite contributed to that sample under this operator.

| Study crop | Nikon | Canon |
| --- | ---: | ---: |
| Verified accepted RAW frames | 26 | 63 |
| Observed controls on an 11 px grid | 6,953 | 5,661 |
| Unresolved saturation pixels | 2,213 | 8,658 |
| Eligible views at those pixels | 2,262 | 24,551 |
| Pixels with any clean footprint | 1 | 57 |
| Pixels with two clean views | 0 | 1 |
| Clean views at ≤4 ms | 0 | 0 |
| Contaminated views admitted by checking only the nearest photosite | 798 | 5,219 |

All sampled prepared and registered saturation flags matched. The unresolved
coordinates matched L7.26 exactly. No positive retained weight contained a
clipped coefficient at the sampled positions. One Nikon candidate was at
250 ms. Canon had 58 candidate observations at 167–1,000 ms. All had positive
interpolated preparation weight and zero recorded repair footprint. Their
actual final weights were zero. No alternative feathering, exposure matching
or integration was applied. A single long exposure near the moving Moon is
weak evidence for a high-detail replacement.

**Canon detached gaps.** Across nine islands, 137 eligible views covered 40
missing pixels. Six pixels had a clean 400 ms view and one of those also had a
clean 1 s view. Checking only the nearest photosite would pass 88 contaminated
views at 39 locations. The five-pixel vertical interruption at native x = 1879,
y = 1958–1962 had no clean view. At y = 1960 all 13 eligible frames were
affected. The best was 4 ms with 12.44% of the red interpolation coefficient
on clipped sites. The magnitude of the underlying signal loss is unknown.
Across the other 35 detached pixels the shortest eligible exposure was 400 ms.

### Why the black mark looks larger

EIP's [black edge](../../../core/presentation_edges.py) attenuates observed
neighbors of every missing region over two native pixels. Compare L7.26
Smooth start with a one-pixel edge and no attenuation around detached holes.
Preserve the original taper around the central eight-connected lunar gap,
keep every missing pixel black and compare after prominence composition.

| Crop | Detached missing pixels | Observed neighbors darkened by detached holes, current | 1 px trial | No taper |
| --- | ---: | ---: | ---: | ---: |
| Canon | 40 | 214 | 118 | 0 |
| EcMov | 262 | 423 | 221 | 0 |
| Nikon and Sony | 0 | 0 | 0 | 0 |

At 400% the main Canon interruption narrows visibly. The current edge affects
36 observed neighbors around those five samples, with a peak difference of
122 out of 255 in display luma. Removing the extra taper exposes stepped
black shapes on EcMov. The 1 px trial retains some antialiasing. Neither
restores missing signal. Both baselines matched the archived 8-bit crops
exactly, and the trials preserved pixels outside the affected area.
Sony and EcMov had no matching RAW archive in this replay.

### Reproduction and limits

In CoronaHDR use the project's external artifacts link and its uv environment.
Run the following with the matching retained result directory and lights
folder for each camera. Use crop arguments `2655 1975 1024` for Nikon and
`1723 1477 1030` for Canon, in zero-based master x, y and side length.

```sh
uv run --offline --frozen --no-sync python -B scripts/audit_saturation_footprint.py \
  "$RESULT" "$LIGHTS" 1723 1477 1030 artifacts/l727/J
```

[Nikon log](../../../../CoronaHDR/artifacts/l727/A/results.log) ·
[Canon log](../../../../CoronaHDR/artifacts/l727/J/results.log) ·
[All detached views](../../../../CoronaHDR/artifacts/l727/J/islands.csv) ·
[Candidate weights](../../../../CoronaHDR/artifacts/l727/J/clean.csv) ·
[Local plot](../../../../CoronaHDR/artifacts/l727/evidence.py) ·
[Display calculation](../../../artifacts/l727/widths.py) ·
[Measurements](../../../artifacts/l727/widths.log)

The audit streams one RAW at a time and samples sparse neighborhoods. The
five [new tests](../../../../CoronaHDR/tests/test_saturation_footprint.py)
compare all four Bayer layouts, shifted origins, per-phase thresholds, a green
diagonal, a tiny nonzero contribution and an out-of-bounds stencil against
the production operators or known answers. CoronaHDR
[passed 669 tests](../../../../CoronaHDR/artifacts/l727/recheck.log) with
four existing platform or mode skips and thirteen memory fixtures excluded.
The links to local inputs, scripts under artifacts and measurements require
the study workspace and Astro volume.
