# L7.17 · Interactive prominence inspection

[Parent](07-lunar-limb-protection.md) · [L7.16 evidence](../../prominence-rendering.md)

Keep the saved recipe, original RGB, filter cache, automatic admission and export pipeline intact. Only the photographic adjustments belong in history. Open the inspector on demand. Compare the underlying corona with both existing curves at the same settings. Use a native selection, distinguish geometric estimates from measured gaps, and label limited support separately from missing observations.

Before adding a new control, compare it with existing adjustments on the same core masks. Require a reproducible benefit on Nikon and Canon at comparable luminosity without new clipping, lost internal separation or visibly flattened knots. Check Sony and the empty EcMov selection. Inspect native and enlarged crops alongside the previously studied photographic references.

## Implementation and photographic review

30 December 2026. [User workflow](../../processing.md#inspect-prominences) · [L7.16 regions, images and references](../../prominence-rendering.md)

1. Moved the existing controls into a collapsible Prominences section. Active bypasses the layer. The two rendering buttons share the old boolean. Reset keeps the layer active. Basic and Standard still retain negative Expert exposure. Projects keep their existing keys. Active Original and Natural both travel in new presets, which explicitly distinguish Original from a preset with no prominence edits.
2. Added an on-demand modeless inspector with three native 224 × 192 crops, a synchronously zoomed strip and a clickable overview. Route all array work through the existing presentation worker and revision checks. During a drag, let one pending presentation finish before requesting the latest values. Holding a comparison swaps small cached RGB8 views. Pinning changes the sample coordinates at the next presentation. Reuse the numerical engine and keep interactive state out of recipes.
3. Derive the saturation gradient from up to about 1,024 samples of the original RGB with alpha at least 0.5 on a sparse grid. Fall back to the most selected pixel when needed. Use five evenly spaced saturation values and the actual curve, reference, EV, contrast and blue correction. Take the median per channel. An empty selection gets no color hint.
4. Inspected full sweeps, both primary limbs, shoulder candidates and all three Spain reference pairs again. The bright fork and intervening gaps in the 800 mm images and smaller, subtler accents in the 530 mm field favor comparing several regions together. Nikon and Canon show the large left feature, smaller right group and a narrow rim. At 400% the small gaps remain plainly visible. Sony has a pale core and no separate small candidate. EcMov correctly leaves all slots empty. There is no reference-image transfer, sharpening, painting into missing pixels or compulsory saturation choice.

## Elliptical limb and support

For semiaxes a and b, rotate (a cos t, b sin t) by the fitted position angle about the lunar center. Begin at image right. Invert accumulated chord length over 8,192 parameter intervals to choose uniformly spaced fitted arc positions. Step along the rotated unit normal proportional to (b cos t, a sin t). For measured gaps, intersect each center ray with the angularly interpolated contour first. Keep the smooth normals so pixel-level notches do not turn the strip sideways. A fitted ellipse or observed gap can be inspected separately from a legacy circle. The solar center, filter geometry, red mask and exports stay fixed.

Sample the nearest native pixel from 12 px inside to 67 px outside. Use 360–3,072 columns. Rank neighborhoods by integrated red alpha, then search separated arcs for a smaller feature and thin near-boundary support. Centers use the weighted median depth. This is a navigation aid. A thick arc can dominate the large slot. A noisy rim can look like a small prominence. Tall, detached or very faint features can be missed. Re-entrant contours need more than one intersection per ray and very large images can lose tangential samples. Inspect rectangular crops for pixel comparisons. A reduced corona is explicitly labelled until the main view supplies native data.

Verified each matching CoronaHDR companion against the archived crop before passing its actual statistics mask into inspection. Amber covers exclusions caused by insufficient coverage or the supplied moving-limb exclusion. Violet marks nonfinite or off-canvas samples. These definitions are independent of the statistical sampling toggle. No per-frame saturation, motion or physical emission can be inferred from the overlay alone.

| Master | Large, small, thin centers in working pixels | Selected outside statistical support / selected |
| --- | --- | ---: |
| Nikon | (226,497) · (779,510) · (760,417) | 3,002 / 3,324 |
| Canon | (143,502) · (863,502) · (801,320) | 5,730 / 6,307 |
| Sony | (152,573) · absent · (1055,641) | 70 / 952 |
| EcMov | absent in all slots | 0 / 0 |

An opaque warning hid most of both main prominences. Switched to amber hatching over selected emission. All three photographic views remained byte-identical with and without the supplied support mask. The red overlay means a display channel reached 1.0, including in the underlying corona. It does not diagnose a saturated detector.

## Further tone controls

Reproduce with `PYTHONPATH=. python scripts/research/study_prominence_controls.py` after the private L7.16 study. Use the same native regions and contour base. Start at Natural, 0 EV, contrast 1, 65%. For display peak x, map RGB by the common factor f(x)/x. Try powers 0.72 and 1.4 for independent brightness at fixed color ratios. For highlight softness subtract 0.12 times the square of max(0, (x−0.75)/0.25). For a hand-shaped curve use monotone PCHIP through (0,0), (.4,.38), (.75,.72), (.9,.92), (1,1). Fit the three existing sliders to each candidate by least squares over selected, alpha-weighted RGB and round to actual UI ticks.

Each pair is median display luma / core P90−P10. The last column gives the RMS difference from the fitted sliders in 8-bit levels for Nikon and Canon.

| Edit | Nikon | Canon | Sony | RGB RMS |
| --- | --- | --- | --- | --- |
| Natural | .763 / .141 | .790 / .154 | .887 / .046 | — |
| Lift | .773 / .134 | .799 / .148 | .895 / .043 | .79 / .99 |
| Darken | .747 / .152 | .777 / .162 | .876 / .049 | .98 / 1.14 |
| Softer highlights | .700 / .106 | .720 / .121 | .803 / .034 | 3.57 / 4.62 |
| Custom curve | .774 / .137 | .800 / .150 | .896 / .043 | 1.68 / 1.92 |

There were no newly clipped channels. Lifting cost separation and darkening largely duplicated slider edits. The softer shoulder was visibly distinct and preserved more separation than its closest slider approximation, but dimmed and flattened both luminous knots relative to Natural. The custom curve looked very close to the fitted sliders, which retained larger spans (.151 and .159) on both primaries. These experiments do not establish an advantage for another slider or a free curve editor. Keep the current controls. Other curve families, low-support images and different optics remain open to further study.

## Memory and validation

Physical 24 GiB Apple Silicon Mac. Three consecutive worker proof builds per case, with source, existing base, RGB16 layer and mask already live. Peak is incremental Python/NumPy allocation traced with tracemalloc. Retained includes RGB8 views plus two int32 coordinate planes. These are isolated worker measurements and exclude GUI surfaces and the existing composition. The 73 MP synthetic TIFF was memory-mapped and cropped first to 4,096 × 3,072 at (3380,1977) with a constant grayscale comparison background.

| Input | Retained MiB | Peak MiB | Gradient peak MiB |
| --- | ---: | ---: | ---: |
| Nikon | 4.05 | 8.26 | .27 |
| Canon | 4.83 | 10.73 | .13 |
| Sony | 5.28 | 13.74 | .17 |
| EcMov | 4.69 | 15.01 | .23 |
| Synthetic Crop first | 5.94 | 12.76 | .21 |

The previous proof can coexist during replacement. All measured arrays released between runs by weak-reference check. Admission includes 32 MiB for inspection plus two bytes per source pixel for a possible alternate mask. Original clamps negative channels while Natural rejects them. Allocate that extra mask only if this changes selection, before feathering. The five measured cases shared one mask. There is no second full-resolution foreground or cached comparison canvas.

- Compared Original with the earlier checked-in implementation at four recipes per master. All 16 RGB16 and mask pairs matched exactly. Covered the negative-channel exception, nonfinite samples, cancellation, reduced backgrounds, empty selections and rotated and irregular geometry with deterministic tests. For a 95 × 38 semiaxis ellipse at 37°, the 436 successive fitted chord lengths ranged from 1.00268 to 1.00287 px before nearest-pixel sampling. Verified perpendicularity against the gradient of the implicit ellipse and independence from the solar center.
- Ran the real PySide6 window offscreen using the application theme and four native RGB crops. Exercised 100/200/400%, manual and automatic centers, overview navigation, path changes, hold/release, overlay, rapid slider changes and close. A guard rejected numerical filter reruns during cached inspection. Verified the zoom anchor on the strip after an early 400% view scrolled beyond the limb.
- At 65% and 85%, every available native Natural crop matched the main preview byte for byte. On Nikon and Canon, full TIFF pixels matched the four archived L7.16 exports exactly. Native preview versus TIFF converted to 8 bits differed by at most one code, with zero at P99. Verified 16-bit 1,024² and 1,030² TIFFs, JPEG dimensions and standalone images and masks. Read back the top layer in each eight-layer PSB with psd-tools. Unmasked RGB and editable mask channels matched exactly.
- Local evidence stays under ignored `artifacts/l717/`. See `index.html`, `curves.png`, `curves.txt`, `measured.log`, `support.log`, `export_check.log` and the per-camera captures. The private gallery is for local review only.
- Final discovery on macOS with offscreen Qt passed 895 tests, zero failures, errors or skips among eligible tests. The local discovery runner excluded the same six simulated memory fixtures as L7.16. No Affinity or simulated RAM runs. Native desktop input and DPI behavior on Windows and macOS remain unverified. Local documentation file links and `git diff --check` passed.
