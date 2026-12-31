# Long-term product and engineering plan

[Start here for v0.7.5 and new-chat instructions](../README.md)

The original five engineering packages and smooth radial opacity now have implementations in the development checkout. Keep them as the long-term direction. The briefs below propose the next work within each area. They are **candidates for future releases**. No release number, deadline or new feature approval is implied.

## Priorities after v0.7.5

| Order | Brief | Existing capability | Next evidence or decision |
| --- | --- | --- | --- |
| L1 | [Large layered exports](01-large-exports.md) | Disk-backed writing, staged filters and row masks for eligible PSBs | Measure snapshot-heavy exports and extend native compatibility evidence |
| L2 | [Filter performance](02-filter-performance.md) | Adaptive NAFE and threaded WOW | [Shorter NAFE input lifetimes and shared masks](02-memory-analysis.md#nafe-implementation-trial) tested on Mac. Repeat on Windows under pressure |
| L3 | [Export predictions](03-estimates.md) | Session timing history and estimates | Calibrate memory, temporary disk and duration against real outcomes |
| L4 | [Recovery and history](04-recovery-history.md) | Crash snapshots, Undo and Redo | Validate interruption, source relocation and history boundaries |
| L5 | [Comparison and presets](05-comparison-presets.md) | Per-image A/B and portable filter settings | Improve repeatable comparisons without leaking image-specific state |
| L6 | [Smooth radial controls](06-radial-curves.md) | Per-layer opacity and optional NRGF/FNRGF contrast | [L6.1–L6.4 verified in development on Mac](../../radial-quality.md#validation). Physical Windows and broader image coverage remain open |
| L7 | [Lunar limb protection](07-lunar-limb-protection.md) | Nested CoronaHDR contour recovery, optional 0–2.5 px transition and [Soft lunar limb preset](../../optical-onset.md#soft-lunar-limb-preset) | [L7.13 registration](07-13-registration.md), [L7.14 contributions](07-14-contributions.md) and [L7.15 optical footprint and filter onset](07-15-optical-onset.md) complete. Obtain independent pointing, blur and emission references before changing defaults |
| L7.16 | [Natural prominences](07-16-prominences.md) | Optional Natural curve, original RGB and editable mask | [Verified on Mac](../../prominence-rendering.md). Keep opt-in and review on further cameras |
| L7.17 | [Interactive prominence inspection](07-17-prominence-inspection.md) | [Live crops, elliptical sweep, comparisons and diagnostics](../../processing.md#inspect-prominences) | Review candidate selection on additional eclipses and verify native desktop behavior on Windows |
| L7.18 | [Elliptical limb and filter validation](07-18-elliptical-limb.md) | [Smooth start](../../processing.md#lunar-limb-protection) adds an optional solar opacity profile for Continuous FNRGF and RHEF | Retain defaults. Test independent emission and coronal detail before changing activation or coverage rules |
| L7.19 | [Natural prominence integration and emission fidelity](07-19-emission-fidelity.md) | [Fine tones](../../processing.md#natural-prominences) optionally increases separation in Natural with the same mask | Check noise and thin emission against independent observations from another eclipse before widening use |
| L7.20 | [RHEF bands](07-20-rhef.md) | Traced changes in upper ranks to bright emission entering solar annuli | Keep current ranks. Overlap biased genuine gradients |
| L7.21 | [FNRGF and NRGF](07-21-normalization.md) | Measured the minimum attainable onset step for fixed masks | Separate the base from filter-induced steps in future comparisons |
| L7.22 | [Photographic review](07-22-photography.md) | Four fields, 19 filter configurations and combination tests | Retain both presets. Revisit color grading with independent measurements |
| L7.23 | [Validation and release preparation](07-23-validation.md) | Mac regression, memory, crop and export checks | Confirm platform packaging and editor behavior before release |
| L7.24 | [Joint emission-aware support](07-24-emission-confidence.md) | Replayed 89 registered samples and tested separate reliability and emission maps | Keep the trial isolated. Confirm colored structures independently before changing statistical support |
| L7.25 | [Independent emission evidence](07-25-independent-emission.md) | Tested off-limb Hα against four cameras and synthetic line and continuum pairs | Keep the comparison offline. Require synchronized, independently registered pairs before excluding samples |
| L7.26 | [Exposure contributions and geometry](07-26-exposure-support.md) | Matched four contours, traced saturated gaps and added two read-only maps | Keep existing integration. Decide separately whether to make weight magnitudes portable |
| L7.27 | [Saturation at the detector](07-27-saturation-footprint.md) | Verified 89 RAW inputs. All five pixels in the prominent Canon gap lack clean RGB | Keep integration unchanged. Review the detached-gap display comparison separately |
| L7.28 | [Lunar radius and clipped prominences](07-28-lunar-radius.md) | Tested common radii and per-channel evidence on 152 exposures. Rejected both recovery approaches | Preserve measured support. Seek interleaved unclipped exposures and independent registration checks |
| L7.29 | [Continuous FNRGF onset](07-29-contour-onset.md) | Added optional Adaptive limb fade after testing seven crops and 28 synthetic pairs | Keep the solar fit and independent moving lunar contour. Check both sides at native scale |

## Sequence and decision points

1. **Capacity and compatibility.** Use v0.7.5 results to choose the largest remaining memory cost. Complete L1 and L2 measurements before adjusting L3 estimates. Recheck native Photoshop and Affinity behavior whenever the file structure changes.
2. **Editing reliability.** Preserve recovery and history semantics in L4 before extending comparison state in L5. Validate every new control across manual calculation, auto calculation, source edits, presets and reopened projects.
3. **Image quality.** Use L5 comparisons and L1 mask verification to evaluate L6. Keep the existing behavior unless a candidate can show a reproducible benefit without introducing halos, brightness bands or loss of editor control.

Reassess ordering after each release using reproducible failures, measured memory demand, image fidelity and user workflow impact. Keep experimental changes isolated. Record rejected approaches as well as successes. Do not reopen a completed package just because its historical plan still describes it as pending.

## Starting a future chat

> Read docs/roadmap/README.md and docs/roadmap/long-term/README.md. Review the current code and most recent validation evidence. Work on the selected long-term brief only. State which capabilities already exist, verify a baseline and preserve compatibility. Update the session log with the outcome and remaining decisions.

No hard runtime target. Keep the original data immutable, preserve scientific attribution and record editor and platform versions. Continue to exclude Affinity Photo 1.10.8. The maintained format is a layered PSB plus EIP companion files. Native editor file creation in compatibility tests is a user-workflow check.
