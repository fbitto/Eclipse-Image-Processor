# L7.19 · Natural prominence integration and emission fidelity

[Parent](07-lunar-limb-protection.md) · [Natural](../../prominence-rendering.md) · [Inspector](07-17-prominence-inspection.md) · [Filter onset](07-18-elliptical-limb.md)

## Criteria before trials

Compare identical source, geometry, display and selections. Keep Original and Natural as exact controls at 0 EV, contrast 1 and 3 px inward feather, with Natural at 65% and 85%. Check legacy +3 EV 43% as a historical comparator. Preserve the observed moving gap, including isolated holes, original RGB, radial filter geometry and all existing projects. Treat statistical coverage and a missing observation separately.

Evaluate independent luminance and chroma, highlight-dependent chroma, different feathers on the observed and missing sides and paired short exposures. Test the suspected mechanism with nulls and injected structures. Require a reproducible gain on both primary crops at both saturation settings. For tone, preserve median luma within 0.02 and improve internal separation without increasing paired disagreement or injected noise by more than 5%. For masks, reduce a measured border error on both cameras, retain genuine thin and core signal and reject extra halos, isolated dots, clipping, outside emission or invented detail. Check Sony and the EcMov null separately. Do not select by an average hiding a local failure. Obtain photographer review before adopting a significant change of appearance. Leave inconclusive candidates in research.

## Decision · 31 December 2026

Completed on macOS. After reviewing the comparisons the photographer chose **Fine tones** as a separate, initially unchecked option in [Natural](../../processing.md#natural-prominences). Keep the continuous saturation slider, the existing Original and Natural curves and all defaults. Only the color roll-off passed the study criteria. Keep the existing selection, inward feather, filter support and CoronaHDR weights.

[Local comparison at 200%](../../../artifacts/l719/comparison.png) · [Study gallery](../../../artifacts/l719/index.html) · [Panel](../../../artifacts/l719/verify/A/controls.png) · [Inspector at 100%](../../../artifacts/l719/verify/A/zoom1_65.png) · [200%](../../../artifacts/l719/verify/J/zoom2_85.png) · [400%](../../../artifacts/l719/verify/A/zoom4_85.png). Private evidence stays outside version control. The sheet pairs 65% and 85% for Nikon, Canon and Sony, in that order. The gallery links to the complete native study crops.

## Photographic results

The [Druckmüller team’s three Spanish fields](../../prominence-rendering.md#the-three-spain-references) guided the visual checks. Look for pale centers, darker spaces between branches, delicate colored rims and quiet sectors. No color samples or detail were taken from those images. In the 100%, 200% and 400% inspections, the change is easiest to see in the pink midtones below the bright Canon knot and the shading across the Nikon fork. The small dark opening in Canon survives. Thin features remain separate. The change is subtle in the whole field. No new bright outline was apparent. Some abrupt edges and existing coronal bands remain.

Use the [Natural equation](../../prominence-rendering.md#rendering-equation). For normalized, blue-compensated RGB u, exposed and contrast-adjusted peak t, and slider fraction S, render each channel as

```
q = sqrt(t / (t + 0.05))
s = S / (1 + (t / 0.55)^p)
channel = q × (1 − s × (1 − u))
```

Increase p from 1.50 to 1.65. This keeps the peak q and direction of color relative to gray fixed, increases color below t = 0.55 and reduces it above. The curves coincide at the pivot and at zero saturation. No spatial operation, sharpening, grade transfer, mask expansion or new buffer is involved. At full selection the layer still covers the corona.

Measured on fixed L7.16 regions with 0 EV, contrast 1 and 3 px inward feather. Nikon and Canon use the RGB16 Soft lunar limb study backgrounds. Sony uses its retained two-filter study background. Y′ = 0.2126 R + 0.7152 G + 0.0722 B on display values in [0,1]. Separation is the P90 minus P10 of Y′ inside each core after composition. It measures visible tonal range. It cannot establish physical radiance, spatial resolution or the authenticity of individual features.

| Source · core pixels | Saturation | Median Y′ Natural → Fine | Separation Natural → Fine | Gain |
| --- | ---: | ---: | ---: | ---: |
| Nikon · 316 | 65% | .76259 → .76072 | .14143 → .15099 | 6.76% |
| Nikon | 85% | .70415 → .70216 | .17183 → .18432 | 7.27% |
| Canon · 878 | 65% | .78998 → .79104 | .15416 → .16532 | 7.24% |
| Canon | 85% | .73751 → .73895 | .19101 → .20493 | 7.29% |
| Sony · 198 | 65% | .88710 → .88983 | .04580 → .04823 | 5.32% |
| Sony | 85% | .86159 → .86533 | .05539 → .05868 | 5.94% |

Original at 0 EV and 65% gave median/separation .152/.095 on Nikon and .169/.100 on Canon. The historical +3 EV and 43% example gave .470/.110 and .479/.123. Sony remains comparatively pale and fragmented. Its Original separation was .081 at 0 EV and 65%, and .065 in the historical example. EcMov selected no emission and remained unchanged.

At 65%, median core HSV saturation changed from .258 to .261 on Nikon and .229 to .228 on Canon. At 85% the changes were .337 to .341 and .299 to .298. Median Y′ moved by at most .002 on the two primary examples. With independent Gaussian noise per channel (σ = .005 times the highlight reference, seed 719, fixed selection and reference), unmasked core Y′ RMS response increased 2.30–2.34% on Nikon and 1.88–1.95% on Canon. The largest increase in split-exposure Y′ RMS disagreement was 4.52% on Canon at 85%. Check noise at 100% before using Fine tones.

## Alternatives and edge checks

- **Independent luminosity and color.** Move one quarter of display luma toward the underlying corona while preserving hue and reducing chroma only as needed for gamut. At 65% this flattened Nikon/Canon separation to .116/.131 and lowered median thin-feature luma from .448/.414 to .373/.346. It also ties the foreground to the current grade. Rejected.
- **Stronger roll-off.** Power 2 increased injected noise response by up to 7.55% and paired disagreement by 14.05%. Power 1.70 exceeded the paired limit on Canon at both settings, reaching 5.96%. The 1.65 follow-up is exploratory and was selected on these same examples. The existing Contrast 1.05 slider gave 4.13–4.98% more separation on the primary crops and changes the peak mapping.
- **Emission confidence.** Multiply the feathered mask by (1 + raw selection)/2. This reduced thin-feature median luma at 65% to .386/.340. Taking the geometric mean of the raw and feathered masks instead improved the median sky-facing step on Nikon but increased it on Canon from .01104 to .01121. No consistent improvement.
- **Moon-facing feather.** Compute separate distances to missing observations and unselected observed sky. Only relax the first 3 px where the gap is closer. Compare against a diagnostic reference where the original unfeathered foreground receives one two-pixel display transition. This reference is a test of possible double attenuation, with no claim to physical truth. For strong raw masks (≥60000/65535), within 2 px of missing data and over 3 px from unselected sky, there were 456/689 samples. With Smooth start at 65%, existing RMS error .084/.079 rose to .098/.098 after matching the display transition and .385/.406 after removing the inner feather. Opening the edge produced an obvious bright rim. Retain the thickness-limited inward feather.

## Observations, filters and ground truth

Reopened all four full CoronaHDR masters. Archived native RGB crops and statistical support matched their source arrays exactly. The full-field Natural and Fine masks agreed at every pixel with 3,324, 6,307, 952 and 0 selected pixels respectively. No selected channel hit the display ceiling at 65%. In the study crops 3,002 Nikon and 5,730 Canon selected pixels fall outside conservative HDR support. Such pixels can have real RGB. Positive contributions, the moving lunar gap and solar-centered filter statistics have distinct roles.

Replayed the retained weighted samples from 26 Nikon and 63 Canon frames, checked the reconstructed ROI against the master and compared disjoint frame halves. Transforms and calibration are shared. Short exposures (≤4 ms) had red correlations .798/.793 versus .197/.478 for longer ones on different supports. Restricting the comparison to exactly the same 867/1,447 paired pixels changed the interpretation.

| Exposure set | Nikon red correlation | Canon red correlation | Nikon Natural Y′ RMS difference | Canon Natural Y′ RMS difference |
| --- | ---: | ---: | ---: | ---: |
| Short only | .79756 | .79322 | .09415 | .07134 |
| All, same pixels | .80138 | .80953 | .08220 | .06199 |

The complete stack was more repeatable. Keep the producer weights. No short-frame detail injection or extrapolation across gaps. Independent registration, optical calibration, held-out eclipse data and comparable split archives for Sony and EcMov remain unavailable.

[Filter comparisons on Nikon](../../../artifacts/l719/A/filters.png) and [Canon](../../../artifacts/l719/J/filters.png) show Natural above Fine tones at 85%. Columns are the background, reference FNRGF, continuous FNRGF, RHEF, the continuous/RHEF combination without the soft transition, Soft lunar limb and Smooth start. Across four masters, two tones and two saturations, all 112 comparisons left pixels outside the selection untouched, with no lit gaps or selected-channel clipping. On Smooth start at 65%, the 99th percentile absolute Y′ step between adjacent observed pixels across the mask boundary changed from .45226 to .44889 on Nikon, .46158 to .45947 on Canon and .45856 to .45859 on Sony. This measures all selected edges including genuine abrupt transitions. Fine tones cannot fix [filter activation arcs or missing observations](07-18-elliptical-limb.md).

Synthetic scenes used a displaced rotated ellipse, two overlapping moving disks and an irregular moving boundary, with additional missing samples. For each shape, test a clean neutral background and independent channel noise of σ = .001 with seeds 719 and 1019. Both curves selected all 256/255/253 one-pixel arc samples respectively. All injected blob gradients above .02 kept their sign in unmasked display luma. No missing pixels were selected and no channel clipped. Existing selection produced zero false positives on clean backgrounds and one or two on each noisy field. Fine tones added none. Fragile red detections and undetected faint emission remain limits.

## Validation and reproduction

- Compared with the pre-change renderer on four real crops, two modes and five settings per mode including the slider extremes. With Fine tones off, metadata, RGB16 and masks were identical. With it on, 65% and 85% selected pixels matched the trial rescaling of the original Natural curve. The saturation gradient and held Natural comparison follow the checkbox. Original ignores it. The option participates in history, A/B, project settings, presets and recovery. [Compatibility notes](../../settings.md).
- Used the themed PySide6 application offscreen with measured contour, CoronaHDR support, Smooth start and no grade. Inspected at 100%, 200% and 400%, exercised the comparison buttons and checked diagnostics. Native inspector rectangles matched the main preview exactly. With recalculation forbidden, rendering reused cached numerical results. Cancellation during layer rendering and radial composition released memory reservations and pins. Worker arrays were releasable after discarding the proof.
- Exported all four native study crops at 65% plus both crop modes on Nikon and Canon. Sixteen RGB16 TIFFs had the expected dimensions and all JPEG companions decoded at those dimensions. The two layer formats gave identical flattened TIFFs. Against the native preview, 99% of channel differences were zero and the maximum was one 8-bit level. Full image matched the corresponding rectangle. Crop first used its own reference and geometry. Standalone emission TIFFs and masks matched direct calculations. Independent decoding of eight PSBs matched the corresponding TIFF layer RGB and editable masks for FNRGF, RHEF and prominences. All 16 source packages preserved observed float32 RGB and validity exactly. No native editor checks in this stage.
- Measured traced peak allocations on a physical 24 GiB Apple Silicon Mac with inputs and background already resident. Layer peaks in MiB were 64.02, 64.80, 90.31 and 122.40 for Nikon, Canon, Sony and EcMov with either setting. A 4096 × 3072 Crop first region at (3380, 1977) from the memory-mapped 10242 × 7169 synthetic master peaked at 201.04 MiB in both runs. The following inspector phase peaked at 108.76 MiB including live output arrays. These are isolated allocation measurements, excluding total process RSS and untraced native allocations. No changes to memory admission, scheduling or filter caching.
- Python 3.14 on macOS passed **900 eligible tests** using unittest discovery with the six existing simulated-memory cases excluded. [Local log and exact exclusions](../../../artifacts/l719/tests.log). No simulated RAM scenarios or Affinity checks. Native Windows behavior and independent imaging sessions remain unverified.

Run the deterministic synthetic check from the repository root. The remaining three steps require the private L7.14 registered frames and L7.15–16 study arrays. They write CSVs, PNGs, split samples and the comparison gallery to the ignored `artifacts/l719` directory. The GUI captures and export checks above were separate local runs.

```sh
export PYTHONPATH=.
python scripts/research/study_emission_fidelity.py truth
python scripts/research/study_emission_fidelity.py pairs
python scripts/research/study_emission_fidelity.py trials
python scripts/research/study_emission_fidelity.py transfer
```
