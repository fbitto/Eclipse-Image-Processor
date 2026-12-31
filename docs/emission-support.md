# L7.12 · Emission, statistical support and the solar reference

30 December 2026 · [Brief](roadmap/long-term/07-lunar-limb-protection.md) · [L7.11 baseline](limb-reliability.md) · [Reproduction](#reproduction)

**Keep the current defaults.** Excluding candidate chromosphere and prominence pixels only from the model fit left visible enhancement inside the emission core. It increased disagreement between exposure halves in 10 of 12 comparisons. Existing Protect emission preserved the detected core but left a visible outline in some sectors. Neither result supports automatically changing the statistics, the lunar contour or the solar reference. These are isolated research runs. The application, projects, filters, exports and CoronaHDR files are unchanged.

## Two acquisitions with retained weights

The [study](../scripts/research/study_emission_support.py) uses the verified [L7.11 replay](../scripts/research/study_limb_reliability.py). Both cameras recorded the same eclipse at 250 mm, f/8, ISO 800. Each source hash, calibrated preparation, exposure time, registered lunar track and weight map was checked against its own job. Both jobs use empirical matching. The two acquisitions share the scene and processing method.

| Measurement | A · Nikon Z50 II | J · Canon EOS 90D |
|---|---:|---:|
| Master SHA-256 prefix | 528857ff | 5c5e97eb |
| Distinct inputs / shutter times | 26 / 9 | 63 / 7 |
| Alternating repeats | 13 + 13 | 32 + 31 |
| At most 4 ms / longer | 12 / 14 | 9 / 54 |
| Native crop / observed pixels | 1024² / 820,807 | 1030² / 677,059 |
| Replay absolute RGB p99 / maximum | 0.00517 / 0.24705 | 0.00664 / 0.12433 |
| Measured gap semiaxes, px | 271.92 / 265.70 | 353.13 / 345.31 |
| Same-shutter pairs at ±3 px search limit | 8 / 12 | 14 / 28 |
| Pairs at broader ±6 px limit | 2 / 12 | 0 / 28 |

Every observed channel agreed within 0.005 + 0.000002 × absolute master value in camera units. No prediction was allowed at a missing observation. J's median correlation was 0.842 on the narrow registration check and 0.685 on the broad one. Reaching the search boundary makes a shift estimate unreliable. Neither acquisition establishes subpixel registration. No shifts were applied. Within each split, the intensities come from disjoint exposures. The calibration, registration, matching reference, full-stack confidence, base and coordinate grid are shared. These comparisons measure repeatability and cannot establish the true brightness of a prominence.

## Independent partial-phase evidence on A

Both companions give a shared Sun and Moon. The [partial-phase measurement](../scripts/research/measure_partial_phase.py) uses six earlier and five later NEFs from the Nikon sequence. It averages the two black-subtracted green sites per Bayer cell, smooths at σ1 cell, and interpolates the left and right threshold crossings in native coordinates. Robust circle fits to the central 74% of the crescent height yield a Sun-minus-Moon vector with the pointing offset cancelled. The two edges exchange roles after totality. This method assumes the observed horizontal crescent orientation.

The primary estimate uses the seven partial phases within 600 s of the first frame, half the 99.95th percentile for each threshold and linear interpolation by least squares over camera time. Add the predicted offsets to the 26 registered lunar centers and take the coordinate medians. Use the median fitted solar radius. Applying the archived frame rotations to the predicted offsets as a separate check moved the median by 0.04 px and any individual prediction by at most 0.102 px.

| A crop geometry in native px | X | Y | Radius |
|---|---:|---:|---:|
| Shared companion reference | 512.49 | 511.85 | 273.64 |
| Partial-phase estimate | 507.30 | 504.74 | 258.67 |
| Measured gap ellipse | 506.38 | 510.22 | 271.92 × 265.70 |

The offset fit had 2.30 px RMS residual and the transferred positions had 1.17 px RMS scatter. With 30%, 50% and 70% thresholds and linear or quadratic fits, the near-window estimates spanned X 505.33–507.44, Y 503.35–505.58 and radius 255.34–259.48. Including distant exposures pushed the 70% estimate down to 248.51 px with an 11.46 px linear residual. Limb darkening, low altitude, optical changes, camera orientation, timestamps and the fitted lunar track limit accuracy. This is a sensitivity test with independently measured relative positions. It is not an absolute solar calibration. J uses only its own companion. The observed moving gap remains the lunar boundary throughout.

## What was compared

Each layer uses the same fixed grayscale base at 40% strength, no extra transition or radial curve. The five columns in each native mosaic are pairs of **left and right** 160 × 200 px tiles. Rows run from NRGF through reference FNRGF, continuous FNRGF and RHEF. Inspect at 100%.

1. **Current** uses coverage excluding the swept region, NRGF from zero and the other layers from 1 solar radius.
2. **Soft** uses the L7.11 gap grid and eight nested confidence fits. Inside the swept region the inclusion probability is clip((effective count − 1) / 4, 0, 1), with effective count (Σw)² / Σ(w²). Other covered samples have unit confidence. Unsupported predictions remain transparent.
3. **Stats** uses Soft with zero statistical weight on AEL classes 3 and 4. Those pixels remain eligible targets when a model exists.
4. **Protect** uses Current with EIP's existing Protect emission. It excludes the full AEL core from observations and fits and subtracts detected haze on private filter data.
5. **Protect + Soft** uses that same protection with the Soft grid and confidence.

Each subset runs the existing AEL 1.6.1 classifier independently. Only the evaluation labels come from the full stack. For example, on A with the shared reference, the short subset found 3,623 of 4,465 available full-stack emission candidates in the first 16 px. The long subset found 1,931 of 2,461. White-rim trend estimation missed 4° on A and 2° on J in the full-stack maps. These classifications are uncertain, with no spectral ground truth.

## Native results

Values below are percentage points of display range. The first pair in each cell is Soft → Stats. Jumps use the 99th percentile of absolute adjacent differences of the enhancement alone in the first 16 px outside the measured gap. The next columns measure RMS disagreement on every commonly observed pixel there, including targets active on only one side. The two A rows per layer share the same source data.

| Reference | Layer | Jump | Halves | Short vs long |
|---|---|---:|---:|---:|
| A shared | NRGF | 3.45 → 3.79 | 2.31 → 2.41 | 2.64 → 2.82 |
| | Reference | 6.87 → 6.60 | 2.56 → 3.33 | 4.55 → 4.92 |
| | Continuous | 7.12 → 8.30 | 4.31 → 4.51 | 5.07 → 4.99 |
| | RHEF | 4.42 → 5.15 | 2.06 → 2.37 | 2.40 → 2.82 |
| A partial | NRGF | 5.56 → 5.57 | 3.27 → 3.38 | 3.33 → 3.43 |
| | Reference | 5.39 → 4.86 | 1.92 → 2.36 | 4.05 → 4.32 |
| | Continuous | 4.46 → 4.45 | 3.85 → 3.73 | 4.10 → 4.18 |
| | RHEF | 5.47 → 5.88 | 2.91 → 3.17 | 2.76 → 3.04 |
| J shared | NRGF | 3.57 → 3.78 | 1.86 → 2.53 | 2.35 → 2.90 |
| | Reference | 5.53 → 6.36 | 2.41 → 3.14 | 5.04 → 3.72 |
| | Continuous | 8.26 → 9.20 | 5.37 → 4.94 | 7.38 → 6.57 |
| | RHEF | 4.73 → 6.45 | 2.52 → 3.43 | 2.87 → 3.81 |

Changing the solar reference alone moved A's Current NRGF jump from 20.32 to 9.34 pp and the reference FNRGF jump from 14.65 to 16.22 pp. The cause cannot be assigned solely to emission. On J, Continuous FNRGF went from 16.65 pp Current to 9.20 pp Stats, yet the worst 45° sector went from 21.84 to 24.19 pp. Mean change from the base became −11.89 instead of −8.25 pp. None of the 60 full-stack layer trials clipped in the band.

### Newly enhanced strip

Fix the added sample set to targets active in both Soft halves but absent in at least one Current half. Split by the full-stack emission label. The table shows Continuous FNRGF. The short/long comparison constructs its own fixed set. RMS includes any asymmetric dropout. The CSV also records active-only RMS and separate counts.

| Reference | Added emission / other, halves | Emission RMS Soft → Stats | Other RMS Soft → Stats | Emission RMS short vs long |
|---|---:|---:|---:|---:|
| A shared | 1,582 / 4,284 | 12.94 → 13.88 | 2.77 → 2.79 | 14.42 → 15.24 |
| A partial | 1,346 / 2,381 | 13.28 → 13.12 | 4.24 → 4.06 | 10.05 → 10.96 |
| J shared | 3,627 / 8,408 | 12.07 → 11.51 | 4.98 → 3.77 | 12.23 → 12.26 |

Protect + Soft left only 4, 0 and 11 of those added emission targets active in both halves respectively. On A partial, 836 of the 2,381 other targets were active on only one side. Counting suppression as repeatable detail would give a misleading advantage. The full-stack protected layers changed detected emission by zero, but their boundary often traced a sharp outline around the left prominence. In the native mosaics, Soft reduces the bright right strip and reference FNRGF retains concentric steps in all three views.

All 36 unprotected layers failed the unchanged AEL L1 detail test against the full core. L7.11 used the gap alone for that check. Protect produced 11 streak warnings and one failure on J reference FNRGF with only 9 of 12 sectors starting within 4 px. Protect + Soft passed five individual checks and warned on seven. No layer family passed across all geometries. These are single-layer checks, with no cross-layer certification.

## Controlled injection

The L7.11 moving fixture now carries the same red injection on both sides of each ray/loop, noise and false-hole comparison. Only 528 of 1,393 samples with injected luminance over 0.01 in the first 8 px were classified as chromosphere or prominence. The fixture tests sensitivity and does not model a calibrated sensor. Each entry compares Soft → Stats.

| Layer | Correct ray/loop sign | Noise gain | Enlarged hole RMS pp | Positive red response |
|---|---:|---:|---:|---:|
| NRGF | 71.9 → 69.1% | 1.41 → 1.43 | 0.19 → 0.18 | 100 → 100% |
| Reference | 75.5 → 76.3% | 1.20 → 1.27 | 1.43 → 1.41 | 97.8 → 96.5% |
| Continuous | 75.2 → 73.2% | 1.32 → 1.31 | 4.31 → 3.62 | 90.8 → 96.8% |
| RHEF | 91.9 → 90.1% | 2.13 → 2.18 | 0.49 → 0.55 | 99.6 → 100% |

Flat effects stayed below 0.001 pp. For Continuous FNRGF, Protect + Soft recovered 81.6% correct sign but the worst sector reached only 64.7%, noise gain was 1.40 and the enlarged-hole response remained 3.61 pp. Small differences near the L7.11 integration uncertainty should carry little weight.

## Reproduction

Use fresh output paths. Run the [L7.11 replay command](limb-reliability.md#reproduction-and-follow-up) separately for each acquisition with its own single companion, result and lights. Each first companion creates an A subfolder regardless of camera. The optional Nikon extractor uses the acquisition environment with rawpy and the native unflipped 5600 × 3728 RGGB files. Supply the six before and five after paths in chronological order. The first Nikon totality frame was at 20:29:46 local camera time, or 73,786 s after midnight.

```sh
"$ACQUISITION_PYTHON" -B scripts/research/measure_partial_phase.py partial.csv --before "${before[@]}" --after "${after[@]}"
study=scripts/research/study_emission_support.py
.venv/bin/python "$study" synthetic
.venv/bin/python "$study" shared A_SETTINGS A_RUN/A
.venv/bin/python "$study" partial A_SETTINGS A_RUN/A --partial partial.csv --origin 73786
.venv/bin/python "$study" second J_SETTINGS J_RUN/A
```

Local outputs are under `artifacts/l712-20261230/`. The directories shared, partial and second each contain native.png, filters.csv with eight sectors and gate messages, repeats.csv and detection.csv. Partial also has solar.csv. The partial-phase measurements, solar fits and synthetic controls reproduced byte-for-byte. Private images, complete frame hashes and replay arrays stay outside version control. The [four new tests](../tests/test_emission_support.py) cover crescent orientation, bracketing, support versus target eligibility and dropout accounting. All 864 tests passed on the 24 GiB Mac.

**Next experiment.** First resolve the registration discrepancies on matched shutter pairs using independently located coronal features. Then test a fixed independently measured emission boundary across held exposures to separate classifier instability from model error. Require stable onset, genuine detail, brightness and sector results before changing the product.

[L7.13 registration and boundary experiments](registration-stability.md) followed up with three disjoint folds, support-normalized alignment checks and a native FNRGF grid experiment.
