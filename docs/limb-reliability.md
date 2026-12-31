# L7.11 · Reliability at a moving lunar limb

30 December 2026 · [Joint examination](coronahdr-eip-limb-audit.md) · [Inspector](processing.md#coronahdr-coverage-and-motion) · [Implementation brief](roadmap/long-term/07-lunar-limb-protection.md)

**Decision. Keep the existing statistical exclusion and solar controls.** Weight concentration helped identify more repeatable samples, but restoring them to the model changed the brightness of genuine structures and amplified disagreement around candidate emission. No automatic threshold, new master format or production filter change is justified by these data.

## Exposure evidence

The [study](../scripts/research/study_limb_reliability.py) used the three masters from L7.9. Only A had its matching retained CoronaHDR job. A and C are related reductions of a long sequence. B is a shorter sequence with different sampling. All three have a shared Sun and Moon estimate. The solar center stayed fixed throughout each comparison. An independently measured solar center remains unavailable.

For A, all 26 distinct NEF hashes matched the input report and retained prepared metadata. The job used a single camera and optical configuration at ISO 800, nine shutter times, full dark subtraction including bias and a corrected flat. Calibration, demosaicing, the signed stack margin, frame selection including the override, registration and empirical brightness matching stayed fixed. No RAW was developed again. The diagnostic used existing linear RGB samples from the defect-corrected preparation.

The replay checks the master digest, counts, summed weights, frame membership and order. It inverse-maps native pixel centers using the saved matrices and output origin, interpolates linearly, divides by exposure, then applies the archived gain and additive RGB planes. In the 1,024 × 1,024 native crop, all 820,807 observed positions agreed with the master. RGB absolute error was 0.00517 at p99 and 0.24705 maximum in relative camera units. Every channel met the tolerance of 0.005 plus 2 × 10⁻⁶ times the absolute master value. The archived weights have float32 precision. Empty positions remain missing.

Two complementary comparisons use **disjoint exposures within each pair**. The first alternates repeated shutter times into two groups of 13. The second compares 12 short exposures at or below 4 ms with the other 14. They share calibration, transforms, the matching reference and the full-stack eligibility maps. These are repeatability checks on one acquisition. They cannot establish true radiance or rule out common errors.

### Motion and registration

All 26 transformed fitted centers and reported radii matched the companion track. X spanned 17.20 px and Y spanned 5.81 px over 84 s. The median fitted radius was 273.61 px at up to 4 ms and 271.79 px at 125 ms and longer. The difference could include exposure-dependent spill and fit error. The stack gap had measured semiaxes 271.92 and 265.70 px. None of these measurements independently locates the Sun.

Twelve disjoint same-shutter pairs were checked on green coronal texture 45–170 px beyond the reference radius, excluding a six-pixel margin around missing or nonpositive samples. Log-intensity differences of Gaussians at σ1.2 and σ6 gave a median peak correlation of 0.128. Eight peaks reached the ±3 px search limit. A second check with support-normalized σ3 and σ12, clipped to ±0.04, gave 0.417 with two peaks at the wider ±6 px limit. The override pair 9/16 hit the limit in both searches. The synthetic displacement check recovered the imposed shift within 0.05 px. The real pairs do **not** verify subpixel registration. No shifts were applied and the override cannot be identified as the cause.

### Which samples repeat?

Compare green where both estimates are positive, using 200 × |a − b| / (a + b). In the swept region, the two halves could compare 16,515 of 19,004 pixels. Their median discrepancy was 5.42%, versus 1.60% at 16–32 px from the measured edge. The short/long comparison covered 16,750 swept pixels and gave 4.21%, versus 2.18% farther out. Missing comparisons never count as zero error.

| Swept samples accepted on A | Count or weight mass | Compared by halves | Mean discrepancy, halves | Mean discrepancy, short/long |
|---|---:|---:|---:|---:|
| Current exclusion | 0 | 0 | — | — |
| At least three frames | 16,057 | 15,865 | 12.69% | 13.18% |
| At least two shutter times | 17,282 | 16,091 | 13.62% | 14.33% |
| Effective count at least three | 12,798 | 12,798 | 6.36% | 6.59% |
| All covered | 19,004 | 16,515 | 16.31% | 14.33% |
| Continuous confidence | 13,007.9 | 12,721.7 | 8.43% | 8.60% |

The confidence row uses sums of confidence and weighted means. Effective count is (Σw)² / Σ(w²). It measures concentration rather than independent information. Within 20 combinations of 45° sector and 2 px distance band with at least 20 included and 20 excluded samples each, the median included-minus-excluded discrepancy for the effective-count rule was −12.77 percentage points for the halves. Selection can still favor quieter regions.

The unchanged AEL emission classifier identified 1,733 prominence candidate pixels on A. Of 1,700 with common positive green, 1,067 were classified as prominence in both halves. Of 1,276 available to short/long, 519 repeated. The largest common candidate was near working (224, 504) in the halves and (224, 507) in short/long. The widths and photometry remain uncertain. A and C had 2° and 4° respectively without a usable brightness trend for white-rim detection. Independent spectral confirmation is unavailable.

## Filter experiment

Use L7's revised settings, measured contour, 40% isolated layers, fixed grayscale base, no transition, radial profiles or emission protection. Geometric coverage remains mandatory. Compare the explicit 1 R start with the actual observed gap. NRGF and RHEF can use zero inner radius. FNRGF needs a positive inner radius, so extend its 100 linear bins from 1–6 R inward by whole 0.05 R bins below the innermost observed radius. This keeps the original bin edges and solar coordinates. A new arbitrary 0.9 R start with the same bin count would shift the model everywhere.

For the confidence trial, q = clip((N − 1) / 4, 0, 1) in the swept region, with q = 1 elsewhere inside coverage and zero outside. N is effective count on A and a **raw count proxy** on B and C. For a uniform threshold t, each pixel qualifies for a model fit when q ≥ t. Its expected inclusion is q. Approximate the integral with eight midpoint thresholds. Average premultiplied layer samples and alpha, leaving unsupported predictions transparent. This averages nonlinear fits. It does not implement a weighted median, change the original RGB or multiply the finished image by a confidence map. Doubling to 16 fits changed A's first 16 px by 0.22–0.27 pp RMS, so small differences should not determine a choice.

The following entries are p99 absolute jumps between adjacent horizontal or vertical samples of (composite − base), in percentage points, with both samples observed in the first 16 native px. The baseline uses the current statistical exclusion, NRGF at zero and the other layers at 1 R. All alternatives start at the gap.

| Layer on A | Baseline | Three frames | Two shutter times | Three effective | All covered | Confidence |
|---|---:|---:|---:|---:|---:|---:|
| NRGF | 20.32 | 4.69 | 2.95 | 5.42 | 2.61 | 3.45 |
| Reference FNRGF | 14.65 | 7.98 | 9.20 | 8.21 | 12.43 | 6.87 |
| Continuous FNRGF | 21.43 | 7.72 | 6.91 | 10.50 | 5.98 | 7.12 |
| RHEF | 13.68 | 5.37 | 4.96 | 9.96 | 4.22 | 4.42 |

On A, extending the solar domain alone left the four baseline readings unchanged. With three contributors and a 1 R start, NRGF still gave 14.38 pp. The measured boundary and the statistical support both matter.

| Layer | B baseline → confidence proxy | C baseline → confidence proxy | A mean brightness change, baseline → confidence |
|---|---:|---:|---:|
| NRGF | 2.00 → 1.68 | 16.40 → 5.24 | −8.08 → −10.90 |
| Reference FNRGF | 1.96 → 1.89 | 15.90 → 12.61 | −7.97 → −15.20 |
| Continuous FNRGF | 4.82 → 4.55 | 22.67 → 8.48 | −9.80 → −14.19 |
| RHEF | 3.82 → 2.94 | 13.17 → 6.74 | +2.17 → +0.13 |

No inner-band output clipped in these real trials. All four A baseline layers failed unchanged AEL Gate L with only the gap as the limit. The confidence trial passed for reference FNRGF and warned for the other three. The worst 45° sector still reached 15.21 pp for Continuous FNRGF. At native scale the reference Fourier layer still showed concentric steps in all three masters, including B. A and C lost much of the bright inner strip, with visibly altered structure near emission. Gate L alone cannot validate a correction.

### Filtered exposure halves

Hold the display base fixed to isolate filter response. Measure RMS composite disagreement in pp on common observed pixels. Separate matched active targets from those newly enhanced in both halves. The full-stack confidence is fixed during this test.

| Layer | Matched pixels | Baseline | Confidence | Added pixels | Added RMS | Added emission RMS | Added other RMS |
|---|---:|---:|---:|---:|---:|---:|---:|
| NRGF | 19,847 | 2.38 | 2.29 | 6,165 | 2.35 | 4.32 | 0.96 |
| Reference FNRGF | 20,146 | 2.68 | 1.60 | 5,866 | 4.50 | 8.27 | 1.59 |
| Continuous FNRGF | 20,146 | 3.88 | 3.04 | 5,866 | 7.13 | 12.94 | 2.77 |
| RHEF | 19,847 | 2.37 | 1.78 | 6,165 | 2.78 | 4.87 | 1.46 |

For Continuous FNRGF, 1,582 of the 5,866 added pixels were flagged as chromosphere or prominence by the full-stack classifier. They accounted for 89% of the squared disagreement in that strip. Across all 26,012 common pixels, including transparent ones, RMS rose from 3.41 to 4.31 pp. The large improvement in the edge metric therefore hides a repeatability cost.

## Controlled detail and noise

The deterministic 384² fixture uses nine moving masks, three shutter groups with unequal weights, an irregular gap, synthetic rays, a loop and a separate red injection. The independent noise draws use Poisson sampling at 4,000 counts per unit and Gaussian read σ4. A false hole enlarges the missing support by four square-kernel pixels on each side. Compare the first 8 px outside the relevant gap. Sign uses injections over 0.001 in absolute value. The table compares baseline → confidence.

| Layer | Correct signal sign | Noise gain | False-hole RMS pp | Red signal remains positive |
|---|---:|---:|---:|---:|
| NRGF | 72.8 → 63.6% | 1.34 → 1.43 | 0.60 → 0.14 | 100 → 100% |
| Reference FNRGF | 82.4 → 75.2% | 1.32 → 1.27 | 5.18 → 1.81 | 99.8 → 97.8% |
| Continuous FNRGF | 69.7 → 88.1% | 1.66 → 1.45 | 7.68 → 3.61 | 61.5 → 90.8% |
| RHEF | 97.6 → 95.6% | 2.04 → 2.17 | 1.21 → 0.44 | 100 → 99.6% |

All flat-field effects rounded to zero at 0.001 pp. The three-effective rule raised Continuous FNRGF noise gain to 4.64, and admitting every covered sample raised it to 6.43. Even the most promising confidence result for this filter left a 3.61 pp false-hole response. The synthetic noise model is a controlled sensitivity test, independent of the camera's unknown conversion gain.

## Reproduction and follow-up

Run from the EIP checkout with a new output directory. Supply the verified single-master companions. The optional result and lights arguments belong to the first companion and require its retained defect-corrected preparation. Omit both for companion-only tests. With no companions the command runs the synthetic controls.

```sh
.venv/bin/python scripts/research/study_limb_reliability.py NEW_OUTPUT A_SETTINGS B_SETTINGS C_SETTINGS --result RESULT_FOLDER --lights LIGHTS_FOLDER
```

The local gallery is in `artifacts/l711-verified-20261230/index.html`. It includes 76 native tiles and links to the scenario, sector, registration, witness, matched-target and synthetic CSVs. Master inputs and generated arrays remain private. The three real filter tables, native mosaics, exposure comparison and synthetic control table reproduced byte-for-byte in a second run.

**Next experiment.** Keep CoronaHDR responsible for recording weight sums, squared sums and frame provenance. Keep EIP responsible for selecting statistical samples independently from visible targets. Before changing the exchange format, test emission-aware support on the same held exposures, with independent solar geometry and a second acquisition with retained weights. Measure the newly enhanced strip separately. Require stable registration evidence, preserved detail polarity, noise and brightness, and review of all sector warnings before promoting a rule.

[L7.12 results](emission-support.md) now cover the additional acquisition, partial-phase solar geometry and separate tests of emission exclusion and target protection.
