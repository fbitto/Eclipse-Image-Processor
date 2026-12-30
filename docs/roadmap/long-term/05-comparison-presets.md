# L5 — Improve A/B comparisons and portable presets

[Long-term plan](README.md) · [Session handoff](../README.md) · Proposed follow-up, no assigned release

## Starting point

The [editing guide](../../processing.md#editing-and-saved-settings) describes image-local A/B project states and portable filter-only presets. Review `gui/edit_session.py` and existing negative tests before expanding either feature.

## Proposed work

1. Verify A and B recall complete settings for one source. Preserve zoom and pan on a shared canvas. For different working crops, show the change and retain the established Fit behavior. Prevent stale preview jobs from replacing a newly selected state.
2. Exercise preset transfer between images of different disk radii, dimensions and coverage. Keep the target source, geometry, sample positions, crops and appearance intact. Reject invalid or unexpected controls before any partial apply.
3. Measure whether switching can reuse unchanged numerical layers. Ensure opacity-only edits and radial changes do not recompute the filters. Explain when manual calculation is required. Treat preset application as a single reversible action.
4. If a simultaneous comparison is needed, prototype a shared-view split or wipe only on identically registered canvases. Measure both buffer cost and interaction latency. Preserve the existing single-view switch for constrained systems.

## Evidence for completion

Run `test_edit_session`, `test_gui_export_cache`, `test_project_settings`, `test_radial_profile` and `test_source_crop`. Compare matched crops, different crops, large images, mask previews, cancelling a switch, rapid A/B changes and malformed presets. Verify exported settings and pixels belong to the selected state. Avoid putting source-specific data in a portable preset.

Update the [session log](../README.md#session-log) with results, outstanding risks and the next decision. Use repeatable paired comparisons for [L6](06-radial-curves.md).
