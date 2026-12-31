# L7.29 · FNRGF activation at a moving lunar boundary

[Input screening and first comparison](../README.md) · [Earlier criteria](07-15-optical-onset.md)

## Acceptance criteria before the contour experiment

Use the same observed pixels on each trial. Keep the solar center, statistical
support, Multiply at 20%, presentation and the separate Natural prominence
layer fixed. Compare Continuous FNRGF at 8 and 24 native pixels. Separate
the effect of changing the shape of the fade from following a contour.
Only the central connected hole may define the lunar edge. Keep detached
gaps missing and free of any extra fade caused by the gap itself.

- Require at least 10% lower p99 of the added absolute adjacent difference
  inside 32 px versus 24 px on both primary crops, and 15% versus 8 px.
  Check both sides of the motion track and transfer to the five other crops.
  Reject a worse side, a stronger coherent arc or a visibly broader collar.
- Keep the outer field unchanged beyond both transitions. Check synthetic
  rays with a paired feature-free sky and allow at most 2% loss of the
  injected response versus 24 px, and at most one percentage point more
  wrong signs. Inspect a smooth sky, a circular control, a displaced ellipse,
  motion, irregular edges, noise and missing pixels.
- Require identical foreground and selection on both sides. Inspect partial
  transparency, avoid new clipping and check the response at 100%.
  A successful research trial still needs a photographic decision and
  preview, export, resource and project checks before adoption.

## First contour trial

**Rejected the first trial.** Following the contour moved part of
the brightness change onto the outline of the missing observations.
The best compromise still made one side of the R6 II worse. The difference
is small and its visibility is uncertain. It fails the transfer criterion.

The native crops use Compatible, Continuous, order 6, 16 sectors, MAD, 4 px
log spacing, 8 px model smoothing and a solar range of 1–3 radii. Compare
the same horizontal and vertical pairs of observed pixel centers within 32 px
of the central hole. Each number is the 99th percentile of the absolute
adjacent difference in filtered minus base luminance, in display percentage
points. This includes genuine enhanced features. A lower value alone cannot
establish better image quality.

| Native views | Solar 8 | Solar 16 | Solar 24 | Contour 24 | Contour 28 | Split, capped 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Nikon](../../../artifacts/l729/review/A.png) | 1.477 | 1.002 | 0.714 | 0.707 | 0.593 | 0.596 |
| [Canon](../../../artifacts/l729/review/J.png) | 1.346 | 0.855 | 0.654 | 0.631 | 0.546 | 0.579 |
| [Sony](../../../artifacts/l729/review/Sony.png) | 1.329 | 0.751 | 0.520 | 0.505 | 0.427 | 0.429 |
| [EcMov](../../../artifacts/l729/review/EcMov.png) | 2.420 | 1.012 | 0.568 | 0.518 | 0.433 | 0.431 |
| [R6 II](../../../artifacts/l729/review/CanonR6.png) | 1.351 | 0.929 | 0.611 | 0.471 | 0.400 | 0.594 |
| [D5300 ISO 200](../../../artifacts/l729/review/NikonD.png) | 1.231 | 0.902 | 0.652 | 0.609 | 0.515 | 0.571 |
| [R5](../../../artifacts/l729/review/CanonR5.png) | 2.024 | 0.795 | 0.493 | 0.465 | 0.414 | 0.431 |

### What changed

For base B, encoded layer L and fade w, the added signal is
`−0.2 B (1−L) w`. Even a gray layer darkens the sky. A moving Moon can
expose a narrow strip where solar normalization has yet to start. The
[Nikon strip](../../../artifacts/l729/review/A-strip.png) shows this light
collar most clearly at 8 px. The [R6 II strip](../../../artifacts/l729/review/CanonR6-strip.png)
also shows dark gaps already present in the base. The strips use the L7.17
path. Measurements use the rectangular images to avoid repeated samples.

- **Contour** uses the smaller of distance beyond the solar cutoff and
  distance outside the observed central hole. A separate trial used the
  connected unsupported portion of the layer. Neither starts a fade at a
  detached hole. At 24 px, contour alone improved the primary results
  by 1.0% and 3.6%. At 28 px the reductions reached 16.9% and 16.4%,
  but injected ray response fell by up to 11.0%. Limiting the slope with
  quadratic ends and a linear middle raised the EcMov step.
- **Split** uses the smoothstep weights n at 24 px and w at 28 or 32 px.
  The effective opacity factor is `n − 2 L (n−w)`. At L = 0.5 this gives
  the broad fade's darkening and the narrow fade's contrast derivative.
  The mapping is monotone over these widths. Full contour following at
  32 px still lost up to 5.2% of injected response.
- **Split, capped 32** limits the contour displacement to one pixel
  relative to the solar start. This reduced the added step by 16.5% and
  11.5% on the primaries. It retained 99.58–100.59% of the 24 px synthetic
  response. On the R6 II, the negative half of the motion axis rose from
  0.7407 to 0.7445 points. The peak mean outward change along the
  contour rose from 0.1449 to 0.1488 points (+2.65%). The overall R6 II
  reduction of 2.8% hides this local regression. No new option qualified.

The motion axis is the first principal direction of the registered lunar
centers, oriented toward positive image x. Sony and EcMov use left and
right image halves through the fitted center. For the coherent arc check,
group adjacent pairs with outward distance change ≥0.7 px by midpoint
in 1 px bins, require 100 pairs and take the largest absolute signed mean.
Check both the solar and contour distances.

The diagnostic composites use the same Natural foreground and selection
(0 EV, 65%) over a monochrome corona. Opaque samples stayed identical.
The underlying corona changed the partially transparent edge by at most
1.56 and 1.71 channel percentage points on the two primary crops with the
capped split. The R6 II, ISO 200 Nikon and R5 yielded no red selection at
these settings. The trials added no zero-valued luminance on positive
observations and never filled missing samples. Some very small alpha values
rounded to zero in an early trial. Final candidates preserve the 24 px
positive alpha footprint at 16 bits, with a minimum code of one where needed.

### Reproduction

Run the [research script](../../../scripts/research/study_contour_onset.py)
from the EIP root after the private L7.14–17 studies, with Astro attached
and a fresh output directory.

```sh
PYTHONPATH=. .venv/bin/python -B scripts/research/study_contour_onset.py artifacts/l729/replay ../CoronaHDR/artifacts
```

The script checks its 24 px alpha and layer codes against the production
engine. It fixes the outer fade at 24 px to isolate the inner transition.
The [real measurements](../../../artifacts/l729/review/measured.csv) and
[synthetic measurements](../../../artifacts/l729/review/truth.csv) repeated
byte for byte. The 12 synthetic cases pair an injected angular pattern
with its absence on the same sky under four silhouettes and three noise
conditions. Gain is the projection of their output difference onto the
injection divided by its squared norm. Sign checks exclude amplitudes
≤0.003. These are sensitivity tests, not independent exposure verification.
81 focused EIP tests passed. No filter, export, project or CoronaHDR
production code changed.

## Follow-up · limit the contrast correction at the moving edge

The [R6 II diagnostic](../../../artifacts/l729/diagnosis/peak.log) separated two
effects. The 841 largest differences on the negative side of the motion axis
fell within five pixels of the observed edge. Every pair had two active
endpoints. The peak coherent contour change moved from the 10 px bin to the
13 px bin under the capped split. Removing the displacement reduced the
peak again, but made the first five pixels worse.

The new experiment leaves both solar fades in place. The measured lunar
outline controls only how soon to restore contrast. Let S be smoothstep
clamped to [0,1], x the distance past the inner solar cutoff, d the distance
from the connected lunar gap and L the unmodified FNRGF code in [0,1].
For W = 24 native pixels, use

```
n = S(x/W)
b = S(x/(sqrt(2) W))
alpha = b + min(0.5, 1 − 2L) (n − b) S(3d/W)
```

The width ratio makes b at least n/2, so the opacity stays bounded even
at L = 1. Gray codes follow the broader fade. The last factor restores
contrast progressively over eight pixels. The cap limits extra opacity
below quarter gray. The original solar grid, angular statistics, outer
fade, foreground and mask stay fixed. Preserve the reference positive
alpha footprint after quantization. No pixel interpolation is involved.

### Measurements against the existing 24 px fade

| Native views | Added step before | Proposed | Reduction |
| --- | ---: | ---: | ---: |
| [Nikon](../../../artifacts/l729/bounded/A.png) | 0.714 | 0.567 | 20.6% |
| [Canon](../../../artifacts/l729/bounded/J.png) | 0.654 | 0.561 | 14.2% |
| [Sony](../../../artifacts/l729/bounded/Sony.png) | 0.520 | 0.438 | 15.9% |
| [EcMov](../../../artifacts/l729/bounded/EcMov.png) | 0.568 | 0.412 | 27.6% |
| [R6 II](../../../artifacts/l729/bounded/CanonR6.png) | 0.611 | 0.503 | 17.7% |
| [D5300 ISO 200](../../../artifacts/l729/bounded/NikonD.png) | 0.652 | 0.558 | 14.4% |
| [R5](../../../artifacts/l729/bounded/CanonR5.png) | 0.493 | 0.414 | 16.2% |

Both halves and both coherent peaks decreased on all seven crops. The R6 II
contour peak fell from 0.14495 to 0.14265. The total image p99 still rose
slightly on Canon and Sony. The change addresses the contribution of the
filter. Source structure, saturation gaps and the brightness of the immediate
limb remain visible. In the [comparison gallery](../../../artifacts/l729/bounded/index.html)
the last column and strip are labeled **bounded**. Check both prominences
and the wider brightness transition at native scale. The diagnostic views
use a monochrome corona and fixed Natural foreground. On translucent Nikon
and Canon edges the largest channel changes were 1.85 and 1.79 percentage
points. The complete foreground and mask arrays were reused unchanged.

- [Disjoint exposure groups](../../../artifacts/l729/bounded/paired.csv)
  share registration, reference presentation and contour. Without the
  shadow limit and with a 12 px recovery, the Nikon p99 disagreement rose
  13.7%. With the limit and 8 px recovery it fell 4.2% on Nikon and 10.4%
  on Canon. RMS fell 9.1% and 18.2%. This checks repeatability only.
- Compare [12 original cases](../../../artifacts/l729/bounded/truth.csv),
  [eight additional cases](../../../artifacts/l729/bounded/held.csv) used
  during refinement, and [eight fresh cases](../../../artifacts/l729/repeat/fresh.csv)
  after freezing the formula. Minimum relative injected gain was 99.55%,
  98.18% and 99.27%, respectively. Wrong-sign fractions did not rise.
  These aggregate measures do not guarantee retention of every real ray.
- [Real measurements](../../../artifacts/l729/bounded/measured.csv) and
  [83 focused tests](../../../artifacts/l729/bounded/tests.log) cover the
  research implementation and adjacent application behavior.

## Approved implementation · Adaptive limb fade

The photographer chose an optional checkbox in [Expert → FNRGF](../../processing.md#lunar-limb-protection).
It starts off and uses the existing Boundary fade width W. The research
numbers above refer to W = 24 native pixels. The wider inner transition
ends at √2 W. The outer limit still caps opacity with its original width.
The lunar distance is the Euclidean distance to the closest interior pixel
center minus 0.5 px. Observed contour uses the central connected gap in
the working observations. Other modes use the selected geometry. Neither
the statistics mask nor a detached gap defines a second lunar edge. A
missing contour leaves the original fade intact.

Preview and export use the same local alpha16 patch, computed from the
cached code before radial contrast. The existing Limb protection percentage
still applies. The separate lunar transition and solar opacity curve apply
afterward. The option never enables a sample with zero FNRGF support.
Turning it off restores the original result. No CoronaHDR output, source
RGB, angular fit, solar coordinates or prominence data changed.

### Application checks

- Production alpha matched the independent formula exactly on all seven
  crops and 28 synthetic pairs. The real, synthetic and fixed-contour split
  measurements reproduced byte for byte. Initially the production comparison
  on split exposures disagreed because the research control deliberately
  shared the master contour. With [each split's own contour](../../../artifacts/l729/product/independent.csv)
  the masks again matched the formula. Near-limb p99 disagreement fell
  4.2% on Nikon and 10.5% on Canon versus the 24 px standard fade.
- [Native RGB previews](../../../artifacts/l729/verified/index.html)
  and the [Expert panel](../../../artifacts/l729/verified/A/panel.png)
  were captured in the offscreen macOS app with Natural, Fine tones and 65%
  saturation. The edge brightens subtly. Prominences remain visible on
  both sides. The [source check](../../../artifacts/l729/observed.log)
  confirmed all 40 detached black Canon pixels coincide with CoronaHDR
  unresolved saturation. Neither master gained new black pixels.
- [Nikon](../../../artifacts/l729/verified/A.log) and
  [Canon](../../../artifacts/l729/verified/J.log) toggled on, off and back
  without refitting. Each restored its earlier preview exactly. The native
  preview differed from RGB16 TIFF by at most one 8-bit code. Whole, Process
  full image and Crop first exports passed. Independently decoded PSB
  FNRGF pixels, transparency and merged RGB matched their layered TIFF
  counterparts exactly. Checked companion JPEG dimensions, foreground and
  selection, original RGB and the full-mode slice. Crop first refits on
  the smaller field.
- On the 1,024² and 1,030² crops, the patch retained 0.85 and 1.41 MiB.
  Traced construction peaks were 6.59 and 9.82 MiB. The automatic admission
  estimates were 25.26 and 40.36 MiB. Tracing excludes some native scratch.
  Arithmetic runs in 64-row strips inside the local window.
- [Numerical tests](../../../tests/test_contour_onset.py) cover 2, 8, 24
  and 48 px widths, overlapping fades, staging, cancellation and cache
  reuse. [Edit tests](../../../tests/test_edit_session.py) cover history,
  A/B, recovery, old settings and portable presets. Other widths, revised
  normalization and combinations with other filters have no equivalent
  photographic guarantee.
- [Width sweep](../../../artifacts/l729/product/widths.csv) compared the
  application render against the independent formula at 8, 16, 24 and 32
  native pixels across all seven crops. All 56 on/off float32 renders
  matched. The added p99 step decreased in each pair, yet at 8 px the
  coherent contour peak rose 10.63% on Nikon and 8.23% on Canon. At 16 px
  it rose 0.46% on the R6 II. Recommend 24 native pixels for these settings.
  At 32 px the added p99 step fell 11.9–22.3%, with no equivalent synthetic
  detail qualification. The checkbox preserves the current width.
- The [physical 24 GiB Mac run](../../../artifacts/l729/large.log) used the
  existing 73 MP synthetic RGB source, Crop first at (3380, 1977) to
  4096 × 3072, ten filters, grade, radial contrast, the 2.5 px lunar
  transition and Adaptive limb fade at 24 native pixels. Automatic admission
  stayed active. Sampled process RSS peaked at 5.01 GiB and reservations at
  3.39 GiB. Final pins and reservations were zero. Verified unchanged input,
  linear sources, RGB16 TIFF, JPEG, PSB composite and profile, 18 layers
  and 13 masks. This run checks resources and output integrity on a
  circular synthetic gap.
- [918 eligible tests passed](../../../artifacts/l729/suite.log). Excluded
  six RAM simulations. No Windows, native editor or Affinity checks.
