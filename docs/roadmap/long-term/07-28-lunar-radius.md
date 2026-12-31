# L7.28 · Lunar radius and clipped prominence measurements

[Parent](07-lunar-limb-protection.md) · [Detector footprints](07-27-saturation-footprint.md)

## Decision criteria before replay

Use the retained Canon R5, Nikon and Canon jobs. Hold the solar reference,
measured lunar centers, registration, margin, exposure matching, detector
levels and defect exclusions fixed. Compare each original radius with the
median of the shortest accepted exposure group in reference pixels. Convert
back to detector pixels with the registration scale. Check even and odd
shortest-exposure fits and the next shutter group. These are repeatability
checks. They cannot establish the true optical edge.

- Reproduce the registered masks, positive support, unresolved saturation and
  prepared footprint checks before interpreting differences.
- Reject a common-radius treatment that sacrifices measured support, exposes
  unverified signal inside the original lunar exclusion or fails to improve
  the target gaps. Test the mask separately from a change to the blend.
- At each saturation gap count clean channels and complete simultaneous RGB.
  Exclude repaired footprints and require two independent frames with zero
  clipped coefficient in every channel before considering a candidate for
  further photometric validation. Require reproducibility on both halves of
  the sequence split by alternating accepted frames. Never substitute color
  ratios or infer missing RGB from different times.
- Inspect native views and magnified gaps. Check Sony and EcMov for observable
  support only where the matching exposures are unavailable. Keep all
  production defaults and masters intact during the study.

## Follow-up screen after counting complete views

The R5 has 48 positions with complete footprints on both halves. Before
looking at their RGB values, require agreement across distinct shutter times
as well. Compare per-channel medians after the recorded matching transform.
For positive signals use twice the absolute difference divided by the sum.
Screen on the worst of the three channels. Require a median ≤5% and p95 ≤10%
before considering a separate recovery experiment. These are exploratory
repeatability limits, not a sensor error model. Measurements from repeated
frames share optics and calibration.

## Result · 31 December 2026

**Keep the per-frame exclusions.** A constant radius fits the short R5
burst well, but removes real support on every sequence. No R5 detached gap
has a single eligible frame with complete unclipped RGB. Retain the original
masters. Changing a solar filter radius cannot restore missing color.

[400% detector comparison](../../../../CoronaHDR/artifacts/l728/comparison.png) ·
[Five study fields](../../../../CoronaHDR/artifacts/l728/fields.png) ·
[Native R5 limb](../../../../CoronaHDR/artifacts/CanonR5_2024_04_08/limb.png)

### Inputs and scope

The [R5 EIP pair](../../../../CoronaHDR/artifacts/CanonR5_2024_04_08/EIP/)
contains a linear 8,201 × 5,496 float32 RGB aesthetic master. CoronaHDR
used 63 lights at 20–1,000 ms and 24 flats, applied selective detector
repair and retained translation-only solutions for 62 frames relative to
the reference. No validated extra rotation, thermal dark, dark-flat or
highlight reconstruction. The fitted center motion includes registration
error. The short and long exposures were taken at different times. Neither
the trend in fitted radius nor the disagreement between shutter groups can
be attributed to exposure alone.

EIP verified the RGB, support, crop geometry and retained weights. The R5
gap fit has semiaxes 547.48 and 544.87 px with 3.33 px RMS. This describes
the missing area in the stack. The actual outline has irregular extensions.
The R5 inspector's ≤4 ms share is zero because the sequence starts at 20 ms.

### Geometry replay

The [audit](../../../../CoronaHDR/scripts/audit_saturation_footprint.py)
verified 152 RAW digests, including 26 Nikon and 63 earlier Canon frames.
For each similarity transform from detector to reference, multiply the
unpadded fitted radius by the square root of the linear determinant. Take
the shortest-group median and divide by each scale. All three archives had
unit scale to numerical precision and zero user margin. For each of the
four bilinear taps, compare the squared distance to the nearest of the nine
detector sites with the squared radius. Combine the flags with the actual
registration weights and the production threshold of 1e-9. This reproduces
the native square dilation even for fractional centers. The sampled band
covers both radii, all center offsets and the interpolation footprint.

| Master | Shortest group | Common radius, px | Difference between split medians, px | Next group median, px | Longest median, px |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nikon | 2 × 0.5 ms | 273.385 | 0.511 | 273.683 | 270.923 |
| Canon | 9 × 4 ms | 355.060 | 0.309 | 355.093 | 350.301 |
| R5 | 10 × 20 ms | 546.539 | 0.029 | 546.594 | 542.423 |

| Master | Positive frame samples blocked | Pixels losing every eligible view | Previously missing pixels newly eligible | Of these, previously flagged saturated |
| --- | ---: | ---: | ---: | ---: |
| Nikon | 9,996 | 1,046 | 32 | 0 |
| Canon | 27,227 | 1,669 | 23 | 23 |
| R5 | 1,873 | 53 | 60 | 43 |

These are mask comparisons with the production saturation rule. A newly
eligible view might still have zero integration weight. Checked the losses
against all frames including those with zero original weight. No updated
master was rendered. Red in the comparison shows loss of the last eligible
view. Turquoise shows a possible observation. The Nikon example shows
the risk of eroding a previously continuous limb.

### Channel replay and photographic evidence

Apply the [L7.27](07-27-saturation-footprint.md) exact detector coefficients
to the original unresolved pixels. Exclude repaired neighborhoods. In the
middle panel, individual colors mark channel availability across frames.
Gold requires complete RGB in one view. The different stretches are for
locating defects only. Sony and EcMov had 3,031 and 14,730 unresolved
positions in the archived crops, including zero and 262 detached pixels.
Neither had a matching exposure archive for this experiment.

| Original mask | Unresolved | Clean R | Clean G | Clean B | Complete in one view | In two or more | Both alternating groups |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nikon | 2,213 | 1 | 77 | 1,304 | 1 | 0 | 0 |
| Canon | 8,658 | 133 | 745 | 4,512 | 57 | 1 | 1 |
| R5 | 19,811 | 5,915 | 290 | 6,814 | 182 | 77 | 48 |

- **R5 detached gaps.** All three islands are visible in the upper-right
  prominence. Of 155 pixels, 81 had blue alone, 67 green and blue, three
  red and blue and four had all channels at different times. None had
  simultaneous clean RGB under either geometry. Even the shortest exposures
  clip there. Color substitution would require assumptions about the scene.
- **R5 elsewhere.** The 48 sites with complete views in both splits had
  median worst-channel disagreement 1.64% and p95 17.29%. Only six also
  had distinct shutters. At those sites, comparing 22.22 and 25 ms yielded
  39.70% median and 43.99% p95. All six missed the 5% screen. The shutters
  come from separate bursts. These numbers cannot predict error across the
  entire image. [Measurements](../../../../CoronaHDR/artifacts/l728/split.log)
- **Earlier Canon.** L7.27 correctly found no complete eligible observation
  at x = 1879, y = 1958–1962 under the production masks. A common radius
  admits two previously occultation-masked frames at 4 and 10 ms, with radii
  reduced by 0.65 and 0.63 px. Neither has a saturation flag at those five
  sites, but their matched values differ by 16.8–38.2% in the worst
  channel. The single two-view candidate elsewhere under the original
  geometry disagrees by 59.0%. [Measurements](../../../../CoronaHDR/artifacts/l728/canon.log)

The comparison uses the recorded gain and background plane after dividing
by the frame scale. It does not interpret camera channels as absolute
emission. The next useful evidence is a time-interleaved bracket with shorter
unclipped exposures at the same lunar position and independent registration
checks. Preserve the solar reference, unmodified RGB and missing-data flags.

## Reproduction

In CoronaHDR, point `RESULT` to the retained job's result directory and
`LIGHTS` to the original light folder. Use a separate output directory
for each run. The crop is a zero-based x, y and square side in master pixels.

```sh
uv run --offline --frozen --no-sync python -B scripts/audit_saturation_footprint.py \
  "$RESULT" "$LIGHTS" 2645 2360 1600 artifacts/l728/replay/R5 --radius-study
```

Use `2655 1975 1024` for Nikon and `1723 1477 1030` for the other Canon.
The optional audit requires an interior crop enclosing the Moon and the
changed area, retained masks and a defect profile. It iterates over one
exposure at a time. Arrays for the channel and split checks index the
original unresolved positions in row-major order. Local secondary scripts
use the original study folders on Astro.

[R5](../../../../CoronaHDR/artifacts/l728/verified/R5/results.log) ·
[Nikon](../../../../CoronaHDR/artifacts/l728/verified/A/results.log) ·
[Canon](../../../../CoronaHDR/artifacts/l728/verified/J/results.log) ·
[Independent mask check](../../../../CoronaHDR/artifacts/l728/checkmask.log) ·
[Split comparison](../../../../CoronaHDR/artifacts/l728/split.py) ·
[Canon comparison](../../../../CoronaHDR/artifacts/l728/canon.py) ·
[Panels](../../../../CoronaHDR/artifacts/l728/panels.py)

The [CoronaHDR suite](../../../../CoronaHDR/artifacts/l728/verified/suite.log)
passed 673 tests including fractional lunar centers, signed margins and
reference-scale conversion. Four platform or mode checks skipped and 13
simulated memory checks were excluded. EIP changed only in documentation.
No new EIP export, native editor or hardware comparison in this study.
