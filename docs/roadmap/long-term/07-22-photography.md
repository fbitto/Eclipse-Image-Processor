# L7.22 · Integrated photographic review

[Parent](07-lunar-limb-protection.md) · [Prominence controls](07-19-emission-fidelity.md)

## Criteria fixed before trials

Keep the L7.18–21 gates on each filter proposal. Compare four cameras across the full observed field, native rectangular crops, signed differences and limb strips. Check every operator and variant separately. Require no lost thin emission, lit gaps, new clipping or adverse color shifts on the same display. Test looks at fixed exposure, hue settings and underlying data. Keep preferences reversible. Any new photographic treatment needs photographer review.

### Additional check defined after finding grade clipping

At the same exposure and grade, require zero final display-ceiling hits on both primary crops, unchanged ungraded pixels when bypassed, no new overshoot or loss of fine features, ≥95% retention of contrast outside the rim and no worsening of p99 observed-pair steps or color fringes. Check near-white compression against source luma and synthetic neutral ramps. A clipped channel can be hidden simply by desaturating it. Reject a treatment that increases an apparent bright collar or worsens local brightness continuity even if ceiling counts improve.

### Outer-field check before changing opacity

Both wide fields show textured sky and abrupt detector borders. Compare an existing editable RHEF curve with an end point at 5.9 R matching the FNRGF fade, only where the master extends beyond that radius. Require identical pixels through 3 R and outside 5.9 R compared to Smooth start and the unfiltered base respectively. Check the transition for a new ring, preserve at least 95% of 3–5.9 R adjacent-pixel contrast, and report any lost ray enhancement. A smoother outer sky alone is insufficient to recommend a universal cutoff.

## Outcome · 31 December 2026

**Completed. Keep both existing photographic recipes.** [Private full-field gallery and native proofs](../../../artifacts/l722/index.html) · [Nikon combinations](../../../artifacts/l722/A/combined.png) · [Canon individual layers](../../../artifacts/l722/J/single.png) · [Sony](../../../artifacts/l722/Sony/combined.png) · [EcMov](../../../artifacts/l722/EcMov/single.png). The [three Spanish reference images](../../prominence-rendering.md#the-three-spain-references) show coherent tapering streamers, a restrained sky and small pink structures separated by dark intervals. Use these as visual checks only. The EIP masters have different optics, framing, cadence and missing samples.

Reviewed the original full 5810 × 4587, 7293 × 4966, 7033 × 4694 and 8201 × 5470 fields, with the measured lunar contour, solar models and matching CoronaHDR statistics. Compared base, Soft lunar limb, Smooth start, neutral grade and two outer-opacity trials. The four native study crops each have 36 renders including 19 single operators and nine additions to the two-layer combination. For the 16 archived operators per field, numerical codes, alpha and protected alpha matched L7.15 exactly. Each diagnostic pair shows the rendered image above the change in mono response amplified three times on middle gray. Grades and restored original RGB appear in the upper image. Full-field views and crop views have independent auto scales.

### Visual and numerical review

- The hard concentric steps in reference FNRGF follow solar bin edges. Continuous blending reduces those steps. The fainter rank band is localized in [L7.20](07-20-rhef.md). Across the 32–128 px band, Soft → Smooth changed display gradient RMS from .357 → .356 points on Nikon and .304 → .305 on Canon. Nikon's peak sector step fell from 1.70 to 1.58 points while Canon's rose from 8.44 to 10.12. This latter strip metric includes the actual opening and display edge. The Canon base alone reached 10.57.
- The [Canon opening](../../../artifacts/l722/verify/J/zoom4_65.png) survives the base, grade and every filter. The [L7.18 replay](07-18-elliptical-limb.md) found zero positive contributions in 40 disconnected missing pixels. EcMov's uneven edge is present in the input and absent samples remain dark. Sony's large feature stays fragmented and the automatic small region is empty. Inspection at 100%, 200% and 400% confirms that repeated staircase pixels in the nearest-sample strip must be checked in Cartesian crops.
- Plain and bilateral WOW show a distinct support boundary. Guided WOW and MGN bring out grain along with texture. Adding them at 20% increased Nikon outer-band gradient RMS from .356 to 1.406 and 1.864 points respectively. NAFE produced a broad light shoulder, weaker with the limb-aware variant. Tangential left a fine dotted solar edge. Larson–Sekanina showed displaced dark responses beside emission, stronger in log mode.
- Adaptive ACHF had almost no effect at the small tested scale. At 6.7 px it emphasized edges around bright knots. ISO 01 and ISO 04 added wider structures and changed the contour-facing response. Angular 4 was gentler on the primary test strips at 20%, yet more than doubled the change in Sony emission zones vs the Smooth start base. These increments are measured before RGB restoration. The AEL inner-limit check with emission protection off returned FAIL for 18 individual layers and WARN for the small Adaptive setting on each field. These are diagnostic exposures of risk, with no clean inner-limit endorsement. None was promoted into a preset.
- With Natural, Fine tones and 65% saturation all fully selected core pixels matched their original rendered foreground across the 144 comparisons. No missing sample lit up. Neutral made the corona less green but a bright colored outline remains outside the selection. The amber grade made this more conspicuous in some regions.

### Is the additional texture repeatable?

Recomputed the entire two-filter stack for each of the L7.14 exposure halves, then added one protected layer at 20%. The table shows RMS disagreement in mono display points on common observed pixels, with fixed base, geometry and statistics mask. The halves share registration. These numbers include motion and exposure differences as well as amplified noise.

| Range | Smooth start | + Angular 4 | + MGN | + guided WOW |
| --- | ---: | ---: | ---: | ---: |
| Nikon 0–32 px | .258 | .324 | 1.361 | 2.155 |
| Canon 0–32 px | .215 | .239 | 1.260 | 1.860 |
| Nikon 32–128 px | .478 | .530 | 2.640 | 2.137 |
| Canon 32–128 px | .302 | .326 | 2.776 | 2.037 |

The additional grain in both MGN and WOW is much less repeatable than the Smooth start signal. A higher gradient RMS alone cannot establish extra coronal detail. [Local replay](../../../artifacts/l723/repeat.py) · [Measurements](../../../artifacts/l723/repeat.log)

### Where the colored rim clips

Counts are channel values at the display ceiling on the native study crops. The ungraded Smooth start and the sky-only grade had zero. The corona grade introduced saturation before the black overlay and foreground restoration. All final hits were within 32 px of missing data and outside selected prominence pixels.

| Crop | Neutral before overlay | Final at 0 EV | Final at −1 EV | Final at −3 EV |
| --- | ---: | ---: | ---: | ---: |
| Nikon | 3763 | 318 | 102 | 12 |
| Canon | 5446 | 351 | 207 | 8 |
| Sony | 1578 | 542 | 470 | 169 |
| EcMov | 677 | 237 | 118 | 4 |

Lowering main exposure three stops reduced the median luma at 32–128 px from .377 to .111 and .400 to .131 on the primary images. Prominence exposure stayed at 0 EV. Two private display experiments compressed the brightest chroma toward gray or limited the grade increment toward the ungraded RGB. Both removed ceiling hits but brightened the [Sony outline](../../../artifacts/l722/Sony/grade-test.png) by up to .114 and increased adjacent observed-pair p99 on all four crops. On a 65,536-level neutral ramp both preserved neutrality. With 2% gain, limiting the increment introduced one downward step of about .005 at the clipping threshold. Chroma compression left the neutral ramp unchanged relative to ordinary clipping. Both failed the real-image screen. No new automatic gamut adjustment or exposure change.

### Outer field

RHEF remains active past the FNRGF fade. A rectangular brightness pattern near Canon's frame edge becomes conspicuous in the radial stack. Beyond 5.9 R, tapering RHEF to zero restores the unfiltered base exactly, including missing corners. On Nikon/Canon horizontal adjacent luma RMS fell from 7.01/2.56 to 2.29/.95 levels on the 8-bit proofs. But over 3–5.9 R it also fell by 28/28%, and by 32/20% on Sony/EcMov. This statistic includes both noise and genuine rays. The later 5.9–9 R taper preserved every displayed pixel through 5.9 R but reduced 5.9–9 R contrast by 36/28% on Nikon/Canon and left a broad circular change in texture. No fixed cutoff can be justified without independent outer-corona observations.

### Reproduce

Run [study_integrated_limb.py](../../../scripts/research/study_integrated_limb.py) with `PYTHONPATH=.` and one of `A J Sony EcMov`. Repeat with `--exposure` for the neutral-grade sweep. For full fields supply the corresponding private CoronaHDR settings path after the key, first alone and then with `--grade`, `--outer` and `--late` separately. The [private trial](../../../artifacts/l722/gamut.py), [outer check](../../../artifacts/l722/outer.py) and [gallery builder](../../../artifacts/l722/gallery.py) use the local evidence directory. Use the actual matching image and settings. The native crops and the full-field plates are diagnostic products. Do not edit the registered masters.
