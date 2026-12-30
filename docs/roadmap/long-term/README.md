# Long-term product and engineering plan

[Start here for v0.7.5 and new-chat instructions](../README.md)

The original five engineering packages and smooth radial opacity now have implementations in the development checkout. Keep them as the long-term direction. The briefs below propose the next work within each area. They are **candidates for future releases**. No release number, deadline or new feature approval is implied.

## Priorities after v0.7.5

| Order | Brief | Existing capability | Next evidence or decision |
| --- | --- | --- | --- |
| L1 | [Large layered exports](01-large-exports.md) | Disk-backed writing, staged filters and row masks for eligible PSBs | Measure snapshot-heavy exports and extend native compatibility evidence |
| L2 | [Filter performance](02-filter-performance.md) | Adaptive NAFE and threaded WOW | Establish reproducible peak and quality baselines across machines |
| L3 | [Export predictions](03-estimates.md) | Session timing history and estimates | Calibrate memory, temporary disk and duration against real outcomes |
| L4 | [Recovery and history](04-recovery-history.md) | Crash snapshots, Undo and Redo | Validate interruption, source relocation and history boundaries |
| L5 | [Comparison and presets](05-comparison-presets.md) | Per-image A/B and portable filter settings | Improve repeatable comparisons without leaking image-specific state |
| L6 | [Smooth radial controls](06-radial-curves.md) | Editable per-layer PCHIP curves | Assess brightness effects and evaluate optional contrast behavior |

## Sequence and decision points

1. **Capacity and compatibility.** Use v0.7.5 results to choose the largest remaining memory cost. Complete L1 and L2 measurements before adjusting L3 estimates. Recheck native Photoshop and Affinity behavior whenever the file structure changes.
2. **Editing reliability.** Preserve recovery and history semantics in L4 before extending comparison state in L5. Validate every new control across manual calculation, auto calculation, source edits, presets and reopened projects.
3. **Image quality.** Use L5 comparisons and L1 mask verification to evaluate L6. Keep the existing behavior unless a candidate can show a reproducible benefit without introducing halos, brightness bands or loss of editor control.

Reassess ordering after each release using reproducible failures, measured memory demand, image fidelity and user workflow impact. Keep experimental changes isolated. Record rejected approaches as well as successes. Do not reopen a completed package just because its historical plan still describes it as pending.

## Starting a future chat

> Read docs/roadmap/README.md and docs/roadmap/long-term/README.md. Review the current code and most recent validation evidence. Work on the selected long-term brief only. State which capabilities already exist, verify a baseline and preserve compatibility. Update the session log with the outcome and remaining decisions.

No hard runtime target. Keep the original data immutable, preserve scientific attribution and record editor and platform versions. Continue to exclude Affinity Photo 1.10.8. The maintained format is a layered PSB plus EIP companion files. Native editor file creation in compatibility tests is a user-workflow check.
