# L7.16 · Natural prominence rendering

[Parent](07-lunar-limb-protection.md) · [Study and reproduction](../../prominence-rendering.md)

Work on presentation from original linear RGB. Hold geometry, coverage, filter results, registration, attribution, scheduling and earlier recipes fixed. Keep all private imagery in ignored local artifacts. Compare both cameras independently. Keep the existing default pending photographer review.

## Stage log

1. Inspected published Mongolia, Svalbard and unwrapped images at delivered resolution. Judge luminous cores, legible gaps, thinner wisps, quiet sectors and continuity into warm or neutral corona separately. No reference pixels enter EIP.
   Added the three Spain 2026 files supplied during research, with native comparisons on both limbs.
2. Verified four masters and replayed all 89 registered samples. Short groups retain much of the large red structure. No justified upstream change.
3. Reproduced all eight brightness values. Compared EV, saturation, contrast, edge width, disabled and warm baselines. EcMov has no selected pixels.

## Before selecting a candidate

Require higher median and no lower core P90−P10 than the +3/43% legacy comparison on both main masters, smaller absolute core deficit against the original base, and inspection of the brightest knots. Require no new clipped channels, no new mask support or changed pixels outside it, no new extrema in fixed-chromaticity ramps, no added response on neutral or warm nulls. Reject added high-frequency gain if it worsens split disagreement or noise against the same tone without sharpening. Preserve single-pixel line support and missing samples exactly. These are engineering comparisons on fixed regions, not a physical brightness target.

## Candidate review

4. Compared a global peak curve, scale separation, local context and individual channel compression. The local context ties output to a frozen background. The independent layer avoids this dependency.
5. Compared source color and a bounded blue correction estimated on the original corona. Selected a soft highlight saturation rolloff. Natural and Rose share the same formula.
6. Rejected extra detail gain. The 95th percentile of split disagreement increased on both cameras.
7. Rejected the additional intensity fade. Weak chromospheric coverage is valuable. Keep the existing inward feather.
8. Evaluated archived native single layers, mixtures, radial treatments and warm presentation. Keep original RGB last.
9. Inspected full fields, native crops, unwrapped limbs and shuffled samples. Shared the private gallery and requested photographer review. No change of default.
10. Implemented the optional Natural checkbox in Appearance. The photographer requested both looks on the existing saturation slider, with no preferred preset. History and project snapshots preserve the choice. Active Natural controls can travel with filter presets.
11. Verified both native crop modes and both layered export paths for Nikon and Canon. Enabled grading, channel offsets and atmospheric correction. Also checked prepared RGB, standalone products, original RGB, JPEG dimensions and native preview. No format or upstream changes.
12. Completed on 30 December 2026. All 887 eligible tests passed with six requested RAM exclusions. Confirmed legacy parity, cache reuse, byte-level exports, cancellation, recovery and 73 MP Crop first on a 24 GiB Mac. [Results and remaining limits](../../prominence-rendering.md#validation-and-memory). The Sony example loses some core separation. EcMov has no selected emission. Keep the existing default.
