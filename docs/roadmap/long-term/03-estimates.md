# L3 — Calibrate memory, disk and duration estimates

[Long-term plan](README.md) · [Session handoff](../README.md) · Proposed follow-up, no assigned release

## Starting point

The Estimate dialog already predicts both crop modes without calculating filters or writing files. The engine uses recent session samples and reference fallbacks. Read the [estimate assumptions](../../performance-scheduling-results.md#estimate-assumptions) and the results from L1 and L2.

The [04 cold runs](../04-validation-results.md#full-size-staged-exports) pair the disk allowance with sampled use and report peak claims separately from process RSS. Estimates now include staged filter pairs when sufficient disk is available. Compare partially cached, snapshot-heavy and cropped jobs separately before changing the allowances.

The [L2 filter measurements](02-memory-analysis.md) give isolated cold peaks for two crop sizes on a synthetic 73 MP source and a real FITS reference. Keep NAFE sorting separate from the simultaneous inverse transforms. For guided WOW include the Gaussian workspace even after the row workers finish. Match the retained master, padding, worker count, noise setting and live headroom before comparing estimates. These runs exclude presentation, disk staging and encoding the export files.

For the [revised NAFE implementation](02-memory-analysis.md#nafe-implementation-trial) compare the serial sorting peak with the parallel inverse-transform peak. Use the actual worker count after admission. The difference in live allocation peaks cannot be subtracted directly from a whole-process forecast.

## Proposed work

1. Pair the prediction shown immediately before a job with its outcome. Separate cold, fully cached and partially cached filter runs. Include both crop modes, grading, prominence masks, source copies, PSB spooling and TIFF packages.
2. In `core/export_estimate.py` account separately for already tracked data, additional live workspace, codec buffers, destination products and temporary disk peaks. Avoid adding stages that cannot coexist. Reuse scheduler choices and workspace functions.
3. In `core/filter_history.py` distinguish measured durations from sparse reference data. Measure residuals for preparation, presentation, mask generation, encoding, verification and I/O before changing fallback rates. Label exclusions such as external plug-in latency and unavailable space readings.
4. Present uncertainty in plain language. Keep history local to the session. Avoid storing filenames or pixels in timing records. Preserve the difference between an advisory warning and runtime admission.

## Evidence for completion

Run `test_export_estimate`, `test_diagnostics`, `test_gui_export_cache` and `test_export_crop`. Test identical cache keys, different variants, stale estimates, external disks, zero free space and unavailable disk metrics. Report predicted versus actual memory and disk on the same accounting basis, duration range coverage and false alarms. Confirm estimating leaves files, memory claims and filter caches unchanged.

Update the [session log](../README.md#session-log) with results, outstanding risks and the next decision. Document revised assumptions and identify any remaining blind spots before changing defaults.
