# L7.14 · HDR contributions and appearance

[Parent](07-lunar-limb-protection.md) · [Baseline](../../registration-stability.md) · [Study](../../hdr-contributions.md)

Start with the retained CoronaHDR jobs. Reconstruct the observed coordinates without modifying inputs or transforms. Test weighting upstream of unchanged EIP filters. Preserve all bypass pixels, calibration, AEL gates and metadata. No RAM scenarios, Affinity tests or time targets.

## Decision rules fixed before candidate runs

These are conservative engineering tolerances for this study, not camera calibration or statistical significance. Keep the two acquisitions separate. Use the same candidate and parameters on both. Evaluate the swept region and the nearest 16 native pixels, with eight sectors for sensitivity. Real gradients have no truth labels.

- Require unchanged support, finite nonnegative unit shares on observed pixels only, exact singleton and constant signal within numerical precision and no change to ideal null data.
- Require at least 10% lower swept median absolute exchanged green component **and** no higher 95th percentile on each camera. Verify against paired sectors, adjacent widths and repeat splits. This is a screening condition. A smaller exchange alone cannot demonstrate accuracy.
- Require no more than 0.5% absolute median signed green or relative RGB drift, 5% median effective count loss, 5% increase in split disagreement or noise proxy, or one percentage point loss in held emission overlap. Examine worst sectors and support tails separately.
- Require synthetic RGB and gradient RMSE within 2% of baseline by scenario, polarity retention within one percentage point and real evidence of improvement against truth. Reject new outlines, bands, loss of genuine structure, clipping or scientific gate regressions. Unresolved attribution precludes deployment.
- Judge aesthetics independently on fixed-scale native RGB and EIP composites. Inspect both sides, emission, smoothness, color fringes, highlights, texture and apparent sharpness before consulting amplified differences. Prefer the reference on a tie. Record observer limitations. Appearance alone cannot override fidelity.

## Stage log

1. Replay started on both archived jobs. Check sample and split equality against L7.13.
   Completed both native crop replays. All 89 sample files, split reconstructions, masks, receipts, frame tables and transfer tables matched L7.13. Verified per-frame exclusions, full crop detector bounds and positive support.
2. Implemented the signed adjacent-pixel common and exchanged terms. Retained per-exposure distances, shutter support, flags and inverse empirical planes for attribution.
3. Inverted the empirical planes and checked green against sampled preparations. Fitted additional gains on opposite sectors 32–66 px out and evaluated on disjoint shutter observations within 16 px.
4. Tested four curve families, native and radius-scaled, interval shares, tempering, robust, adaptive and reliability alternatives. Added a 96% per-pixel effective-count constraint after seeing the support loss. This follow-up is exploratory.
5. Compared the registration proxy alone and with robust weights. Kept all transforms. Reused the independent L7.13 closure, scale and channel tests.
6. Balanced training coadds outperformed short-only and individual votes in held emission overlap. No expansion of protection.
7. Ran known-truth motion, PSF, saturation, noise, registration and radiometric controls. The empty-subset test exposed a weighted median fallback error. It now masks unsupported picks before normalization.
8. Compared 125 configurations on both crops. Only the constrained 4 and 8 px settings survived both the initial exchange and effective-count screens. Repeated the median split reductions after fixing empty support.
9. Evaluated 16 frozen native layers plus two four-layer emission policies per master. The existing 2.5 px EIP transition had a larger visual effect than the upstream candidates.
10. Both finalists failed sharp-PSF controls on independent noise seeds and worsened a Canon split tail. Shuffled visual plates showed no repeatable HDR preference.
11. Retained the original estimators, UI, transforms, recipes and exports. The new rules remain in research scripts only.
12. Measured sparse storage. Float16 lost small squared masses. No new fields justified.
13. Checked bounded reduction, worker reproducibility, cancellation and 73 MP Crop first export on physical hardware.
14. EIP 872 passed with six hardware cases excluded. CoronaHDR 674 passed with four skips and two excluded. Inspected Photoshop masks and recomposition. No Affinity testing.
15. Completed the [technical report and reproduction commands](../../hdr-contributions.md), native gallery, processing guide, roadmap and CoronaHDR handoff notes. The scientific decision is to retain current production behavior.
