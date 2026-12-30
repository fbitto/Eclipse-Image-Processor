# L1 — Scale layered exports and verify editor compatibility

[Long-term plan](README.md) · [Session handoff](../README.md) · Proposed follow-up, no assigned release

## Starting point

The writer already spools compressed channels to the destination volume and verifies layer records and pixels in bounded blocks. Peak memory can still include full masks, snapshots and retained layer planes. Start from the [large-image acceptance run](../04-large-image-validation.md) and [PSB contract](../../psb-export.md).

[Task 04](../04-validation-results.md#full-size-staged-exports) implemented the row provider in step 2 for eligible RGB16 PSBs under memory pressure. At 10,242 × 7,169, ten masks account for 1.37 GiB and ten staged filter pairs add 2.74 GiB of temporary disk. Use these results as the baseline for snapshot-heavy recipes and the remaining editor checks.

## Proposed work

1. Compare plain, graded and snapshot-heavy recipes. Attribute retained bytes to unique source buffers, radial masks, transparency, correction masks, merged RGB and codec workers. Measure temporary disk alongside RSS. Select the largest avoidable cost first.
2. For other recipes where masks dominate, evaluate the existing row provider in `core/radial_profile.py` with PSB encoding and verification. Generate identical mask values from immutable settings, native geometry and crop offsets. Preserve the editable mask channel independently of alpha. Keep an array-backed reference route.
3. Verify compressed and merged channels with `core/psb_stream.py`. Exercise repeated channels, incompressible data, disk exhaustion, interrupted writes, destination changes and cancellation. Preserve staged publication and cleanup.
4. Repeat native compatibility checks on suitable macOS and Windows systems. Keep Photoshop-specific adjustments in a separate matrix. Use the same PSB and matching TIFF across editors.

## Evidence for completion

Compare the composite, every decoded layer and the metadata. Require a measured reduction in peak memory on the targeted workload and account for changes in disk demand. Run `test_psb_speed`, `test_psb_export`, `test_export_safety`, `test_export_crop` and `test_radial_profile`. Add regression fixtures for any discovered importer limitation. Record unsupported cases explicitly.

Update the [session log](../README.md#session-log) with results, outstanding risks and the next decision. Feed measured workspace and disk results to [L3](03-estimates.md).
