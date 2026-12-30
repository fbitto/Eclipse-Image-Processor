# Application architecture

This guide describes the [v0.7.5 development candidate](release-notes-0.7.5.md). See the [documentation index](README.md) for algorithm and export details.

## Entry point and responsibilities

| Module | Responsibility |
| --- | --- |
| `main.py`, `config.py` | CPU pool initialization before NumPy, application startup, styles and constants |
| `gui/app.py` | Window, source state, geometry, parameter snapshots and task coordination |
| `gui/filter_controls.py`, `gui/factories.py`, `gui/components.py` | Filter controls, units, resets and widget construction |
| `core/source_crop.py`, `gui/source_crop.py`, `gui/source_jobs.py` | Decoded original, reversible working area, projected geometry and filtered crop previews |
| `core/export_crop.py`, `gui/export_crop.py`, `gui/export_worker.py` | Output bounds, filter scope and export snapshots |
| `core/diagnostics.py`, `gui/status_log.py`, `gui/job_progress.py` | Job events, resource sampling, session log and progress display |
| `core/filter_history.py`, `core/export_estimate.py` | Per-session filter timings and export forecasts |
| `gui/edit_session.py` | Per-image history, A/B slots, presets and local recovery |
| `gui/radial_editor.py`, `core/radial_profile.py` | Curve editing, solar-radius interpolation and 16-bit opacity masks |
| `core/nxt.py`, `gui/nxt_controls.py` | Optional external denoising and removed-signal inspection |
| `gui/image_view.py` | ROI painting, zoom, panning and overlays |
| `gui/ui_levels.py` | Basic/Standard/Expert visibility, Basic AEL selection and independent ACHF cards |
| `gui/background_controls.py`, `gui/background_tasks.py` | Sample editing and asynchronous preparation/presentation jobs |
| `core/image_data.py` | Observed support, native normalization bounds and support-aware resizing |
| `core/background.py`, `core/colour.py` | Working-data gradient correction and optional RGB gain calibration |
| `core/neutral_grade.py`, `core/corona_colour.py`, `core/warmth.py` | Sky and corona grading, RGB offsets, gradient correction and presentation layers |
| `core/pipeline.py`, `core/layer_engine.py` | Resolution adaptation, independent numerical branches and composition |
| `core/filters.py`, `core/masked_filters.py` | Qt-independent `NumericalFilters` and support-aware operators |
| `core/filter_worker.py` | Persistent Qt worker, cancellation token and completion signals |
| `core/filter_settings.py` | Immutable MGN settings, preview band scaling and layer opacity defaults |
| `core/nrgf.py`, `core/ael_nafe.py`, `core/ael_wow.py`, `core/ael_achf.py` | Bundled AEL-derived filters |
| `core/presentation.py` | PSB tone mapping, un-stretched base and display edge treatment |
| `core/prominences.py` | Independent exposure and editable red-limb mask from original loaded RGB |
| `core/export.py`, `core/layer_package.py`, `core/psb_export.py`, `core/psb_stream.py` | Export orchestration, layer assembly, PSB serialization and bounded verification |
| `core/layer_export.py` | Quantization, blend/encoding helpers, JSX and package-entry alias |
| `core/eclipse_geometry.py`, `gui/limb_controls.py` | Verified CoronaHDR references, native contour and ellipse fitting, lunar support and independent solar coordinates |
| `core/project_settings.py`, `gui/project_settings.py` | Version 5 JSON envelope, widget validation and restoration |
| `core/cancellation.py`, `core/parallelism.py`, `core/memory.py` | Cooperative cancellation and bounded numerical concurrency |
| `core/layer_scheduler.py` | Incremental filter admission, CPU shares and scheduling diagnostics |

## Data flow

1. Decode and retain the original arrays. Verify any CoronaHDR companion against the original canvas. Apply the saved or selected source rectangle before geometry detection and filter preparation.
2. Optionally fit/subtract background slopes on native working data. Optional NXT preprocessing runs on corrected linear RGB. Recompute mono from the working RGB.
3. Establish normalization bounds from the native working image. Filters use float32 mono, with RGB luminance `0.299 R + 0.587 G + 0.114 B`.
4. Calculate each enabled filter independently from that shared mono input. Numerical branches never receive a preceding filter's output or a presentation curve.
5. Encode and compose cached layers. Use the PSB presentation base for TIFF/JPEG/layer export; retain the linearly normalized base for optional un-stretched viewport inspection.
6. Reconstruct RGB. Optional NXT postprocessing runs before neutral grading. Apply the sky and corona grade, dark structure enhancement and edge antialiasing in that order. Layered exports preserve the grade masks and optional NXT and DSE snapshots.
7. Optionally composite original prominences above the PSB presentation. `original_source_rgb` is retained on load and never replaced by background preparation; this branch bypasses working-source filters and colour gains. Export its black-backed RGB16 and mask separately and keep unmasked RGB with an editable mask in Photoshop. Presented TIFF/JPEG also include the selected prominence composition.

The linear input declaration is an assumption. It does not invert a transfer curve in an already stretched file. Enhanced composites are not photometric linear masters.

Appearance includes an optional experimental **Dark structures (DSE)** effect, off at amount zero. `core/dark_structure.py` builds a positive B3 residual-minus-image mask and applies repeated masked midtones darkening after colour appearance and before edge antialias and original prominences. Layers use native pixels; fast preview selects the nearest dyadic scale. Missing pixels are excluded from normalized smoothing and retain zero mask. TIFF/JPEG and Photoshop merged images share the preview operation; Photoshop includes a Normal presentation snapshot layer that can be hidden to restore the underlying composition. This approximates the PixInsight DSE approach, including simplified mask cleanup rather than its proprietary deringing/noise reduction. It is a display effect; inspect dark limb response and noise at native resolution.

Observed support and statistical support are distinct: missing samples cannot be reconstructed by excluding the Moon from statistics. Float export stores missing samples as zero with a separate validity mask. Native source units remain available in working float products; they are not the original file if background correction is enabled.

## Source and export coordinates

The [source rectangle](settings.md#crop-and-sky-sample-coordinates) locates the working image within the decoded original. Changing it shifts solar and lunar coordinates, updates sky samples and invalidates calculated layers. Hidden manual samples and paused export rectangles retain original coordinates. An unchanged selection preserves the working image and its cache.

The crop editor anchors the previous filtered composition to the rectangle that produced it. A single worker handles a draft and a refined preview, with a cancellation token and revision check for each request. Up to three recent selections are cached while the editor is open. An earlier filtered frame can supply context around the edges. These reduced display buffers never become numerical inputs. See [filtered crop behavior](processing.md#revise-a-filtered-crop).

An active export rectangle uses working coordinates. Full-image processing can reuse native layers and slices the final output. Crop-first export translates geometry and masks to the selection, runs a separate layer engine against the shared memory budget and keeps its results out of the full-frame cache. Both modes retain native pixel scale.

## Resolutions and viewing

Fast editing reduces the longest side to at most 1500 pixels using observed-support area reduction. `prepare_parameters` maps pixel centres as `(x + 0.5) * scale - 0.5`, with separate axis factors; circular widths use their geometric mean. Native-unit controls are scaled down for preview; controls explicitly labelled preview pixels scale up for native processing. Angles remain degrees. Resampling changes filter statistics, so fast preview is approximate.

Fit selects the reduced view unless full-resolution verification is checked. 50% requests half the working width and height even with verification enabled. 100%/200% request native results asynchronously, then reuse the rendered pixels for zoom/pan. Zoom denotes physical screen pixels, accounting for display pixel ratio. The painter crops the visible ROI; 200% does not allocate an enlarged full image and shows pixel blocks.

**View Original** uses the prepared source. It bypasses detail layers, NXT postprocessing, neutral grading, DSE and the original-prominence overlay. The solar reference is yellow, the lunar reference blue, the observed contour white and the ellipse cyan. Geometry, sky sample and crop guides are display-only.

Each main window or inspection dialog with `InWindowTooltips` owns its overlay. The filter observes application events while the host is visible and routes hover events by top-level window. Tooltips wrap inside the host and disappear on interaction or deactivation.

## Threads and stale results

The persistent `FilterWorker` runs numerical processing in a QThread. Task threads handle source loading, geometry, background preparation and presentation; `ExportThread` owns export snapshots. Workers operate on arrays and scalar settings, not widgets or QPixmaps. GUI callbacks validate source identities and revisions before accepting results. Load invalidation also occurs with Auto Calculate off.

Numerical completion starts the asynchronous presentation stage; it does not mean the new preview is on screen. The status remains **Preparing preview** until the current presentation installs its display pixels. Only that accepted result can publish **preview ready**; obsolete results cannot clear a pending-settings status. Console status includes running or queued presentation work when reporting whether processing is idle.

Auto Calculate waits 650 ms after numerical edits. Layer-mix edits wait 250 ms after the last edit; PSB presentation edits use a 100 ms timer. Disabled auto mode requires a manual calculation for numerical edits. Closing cancels jobs and waits asynchronously rather than blocking the event loop.

## Memory and scheduling

The scheduler prioritizes expensive cache misses using `COSTS` in `core/layer_engine.py`. These weights guide dispatch. Composition and file numbering always follow the layer stack. Each threaded step asks for its current CPU share so a running layer can use cores released by another. See [layer cache and concurrency](layer-composition.md#cache-concurrency-and-cancellation).

`core.parallelism.map_in_threads` divides work into strips, tiles or chunks. The launcher limits BLAS/OpenMP pools to one thread and OpenCV to at most two. Direct numerical callers configure native pools themselves. Long operators use `core.progress.report` to send updates through the export worker’s `progress_scope` listener.

The default image budget caps tracked buffers and reservations at 80% of installed RAM. At each admission, outstanding and new reservations together can use up to 90% of currently available RAM reported by psutil. Tracked arrays already occupy memory and count only toward the installed-RAM ceiling. Cache eviction triggers another availability check. If available RAM cannot be queried, the ceiling falls back to 50% of installed RAM. Unknown installed RAM uses 2 GiB.

Before starting a batch, the scheduler checks the minimum serial peak, including the final composition or export workspace. It reserves shared preparation only on a cache miss. Each dispatch selects a group under the same memory lock and charges its scratch and new uint16 image/alpha pairs. As arrays become live, storage moves to the cache accounting. Workers release scratch after stopping. The scheduler rechecks headroom on completion and while work is running. An idle batch can give a competing reservation up to two seconds to clear, with cancellation checks every 100 ms.

For the feasibility check, filters in descending order of minimum scratch give the smallest serial peak. Each step includes outputs retained so far, the new output and the current scratch. The final step includes all outputs plus assembly. The scheduler keeps the usual priority whenever a serial completion still fits after a proposed start. It can reuse running scratch for future work while keeping the corresponding outputs charged. A change in live headroom can still cause a later refusal.

Large batches use at most two simultaneous layers. Native NAFE and guided WOW run separately. The selected NAFE level count sets a CPU floor even if a slot opens. ISO 01 follows WOW in priority and can run alongside NAFE if the pair fits. See the [native scheduling measurements](performance-scheduling-results.md). Smaller compatible layers can fill an idle slot while a larger one waits. Scheduler events show the CPU allocation, unreserved budget, wait reasons and shortfalls. Periodic status summaries retain the 15-second interval. Sampled RSS covers the process and overlapping intervals are flagged.

Continuous RHEF uses a compact stable index for the observed rings and builds log quantiles one ring at a time. It releases the index before up to four workers interpolate disjoint blocks of 65,536 pixels. Each block selects its own targets. Position angles and the Upsilon curve use 128-row strips. Both quantile searches follow the same path until a tie, so only tied samples require the second search.

The layer engine pins the source throughout rendering and charges composition scratch only after filter preparation finishes. NAFE reserves each padded FFT workspace separately. The scheduler compares the feasible level counts with and without a companion. At four million pixels or more, NAFE can run up to eight levels concurrently when CPU and memory allow. Under pressure it can fall back to one. Operator failures are never retried. Guided WOW keeps up to four active 32-row blocks. Each block gathers just the five vertical tap offsets with horizontal padding for the signal, guide and mask. All 25 two-dimensional taps read views of these strips. After forming the wavelet it reuses the current scale for squared values. Whitening reuses the power, completeness and square buffers after the last read in each block. Noise statistics and level Gaussians still span the whole image. The separate native WOW implementation retains its previous estimate.

Unbiased ACHF processes one Gaussian scale at a time in full-width strips of 1024 output rows. Each strip includes the full kernel halo. Up to four workers solve independent 256-row bands, keeping the global tile boundaries. The two ISO presets share the radial residual within a batch when their settings match. Angular ACHF writes 64-radius strips directly into a padded polar plane and wraps its seam in place. It releases the forward signal and support before preparing inverse weights. Up to four workers project 128 image rows each. Neutral grading uses up to four 64-row strips, keeping at most 256 rows in flight.

NRGF, legacy FNRGF, Tangential Detail and the ACHF log profile group pixel indices by radius in two passes. Legacy FNRGF preserves explicit bin edges and groups sectors within each annulus. Its worker count limits the number of simultaneous harmonic fits. NRGF sorts bands of complete annuli stably, fits the linear and logarithmic nodes concurrently and evaluates competing residuals in blocks. Tangential Detail computes projection coordinates only for the current block. The [native measurements](roadmap/04-validation-results.md#native-radial-filter-results) describe the settings eligible for lower scratch estimates.

Compatible normalization uses the same grouping for ACHF and Tangential Detail. It sums radii in row order, measures one ring at a time and interpolates global levels and spreads over 256 rows at a time. Angular ACHF creates the display radii after releasing its polar grids. For [measured native presets](roadmap/04-validation-results.md#compatible-normalization-under-pressure), the forecast and scheduler use the larger of filter scratch and 80 bytes per pixel for ring encoding. Shared preparation and each output pair have separate claims.

Masked MGN processes 512 output rows per strip. The halo covers both Gaussian passes at the widest active scale. Support and residuals use the same observed pixels, and scales accumulate in their original order. Strength blending uses global sample extrema with 128-row blocks. The [FNRGF and MGN measurements](roadmap/04-validation-results.md#legacy-fnrgf-and-masked-mgn-results) cover the native recipe.

Export checks output capacity up front and releases that reservation. A batch with cache misses also checks the combined retained and output footprint before submitting filters. Output admission uses fresh readings after filtering. PSB assembly reuses tracked filter planes. Once the package exists, the budget tracks its live arrays and releases assembly scratch. Encoding reserves space for distinct channel buffers and a bounded number of plane workers. RGB, alpha and editable layer masks share the same compression pool. Prediction runs in row blocks. The writer streams the merged RGB16 planes through a reusable buffer of up to 4 MiB. Large exports spool ZIP channels to the destination volume. After the writer releases the document, `core/psb_stream.py` reads layer metadata and records file offsets. Verification budgets bounded blocks per worker and a capped metadata allowance. For repeated channels sharing the same expected array, it computes a digest while checking the first stream against the pixels. It compares each additional stream with that digest and falls back to pixel comparison on a difference. Both stages reduce worker counts to fit. Failure to admit verification discards the staged file before publication. See [PSB verification and publication](psb-export.md#verification-and-publication) for staging and recovery.

Standalone exports, TIFF layer folders and general PSB assembly use a float64 base and optional float64 Color plane. EIP tracks those planes, any new calibrated guide and the prominence planes before releasing the initial workspace. Edge detection and monochrome blending then reserve their own scratch in sequence. EIP rechecks live headroom for the [remaining assembly workspace](performance-scheduling-results.md#general-export-assembly), accounting for the retained planes, edge coverage and composed luminance. Layer packages reuse that luminance.

The compact path for RGB PSB exports requires a working height of at least 1024 rows. The base and Color layer stay in their original 16-bit representation. Conversion to unit float64 for Color blending happens in 128-row strips. Simultaneous 256-row tasks cover at most a quarter of the canvas height during base preparation and assembly. The codec has its own worker budget. The compact path supports one additional option at a time from DSE, NXT postprocessing, TSE calibration and Photoshop Color Correction. Combinations of these options use general assembly.

The compact path blends grades into its private float64 composite in 64-row strips. Neutral grading collects observed samples from the reference annulus in strips and computes the exact median on those samples. The prominence layer keeps its original RGB16 and a separate mask. Its companion TIFF is blended over black in strips so it needs no full-size floating-point black image.

Regular compact assembly starts at 144 bytes per working pixel, including 16 for prepared planes and edge coverage. Add two bytes per active radial mask, 24 for grading workspace when grading is enabled, eight per grade layer and eight for original prominences when enabled. The two neutral grades can share a mask in memory, but the estimate allows for both masks. See [measurements with grading and prominences](performance-scheduling-results.md#color-grading-and-prominences).

For large RGB16 PSBs, preflight checks the minimum assembly workspace. The forecast deducts pending filter pairs and preparation before choosing a path. After filtering, export checks live headroom again and prefers regular assembly when it fits. The [row-based alternative](roadmap/04-validation-results.md#assembly-under-pressure) requires at least 4,194,304 working pixels, or twice that with prominences, to bound the exposure sample relative to the canvas. Legacy warmth, DSE, NXT postprocessing, TSE calibration and Color Correction retain their previous estimates.

Cropping leaves the solar radius R unchanged. The neutral grade allowance includes a gradient fit covering a tenth of the working area. For [larger relative fits](roadmap/04-validation-results.md#crop-first-on-the-73-megapixel-master), the budget adds 256 bytes per excess pixel of the 6 R × 3.3 R fit rectangle, rounding each side up and allowing an extra boundary pixel. This covers RGB excess, coordinates, sector indices, log ratios, sorting and both copies of the fit data. If strips would cost as much as regular assembly, EIP keeps regular assembly.

The alternative uses one presentation worker. It keeps global fits, quantizes RGB16 and truncates JPEG samples independently from the same float64 strip, and generates editable radial masks on demand at native coordinates. The codec rereads those rows for verification. The budget covers the larger of monochrome composition (58 bytes per pixel plus eight with prominences) and assembly (40 plus 14 for the pair of neutral grades and 14 for original prominences with the separate corona merge). Linear companions zero missing samples on private arrays. All filter pairs are charged before dispatch. The cache can release a redundant read-only alpha plane after a pixel-exact comparison with a retained plane for the same source.

When regular assembly plus pending results would exceed headroom, EIP checks the export volume for the full bundle, the PSB spool and four additional bytes per working pixel per uncached filter. With that space it uses a private snapshot of the cache and writes each new uint16 image and alpha to temporary files. Each pair remains charged to its worker until the write finishes. The composer, PSB writer and verifier read consecutive rows, including native-coordinate trims. Neither the file handles nor the staged entries enter the interactive cache. The temporary directory is removed after verification or on failure. If space cannot be confirmed, the in-memory scheduler continues to charge retained outputs and may refuse the job.

Add eight bytes per pixel for the DSE or NXT snapshot, 12 for the TSE float32 RGB guide or 48 for correction mask work. DSE smooths each channel over the full canvas. NXT uses the existing assembly reservation for its local arrays. Its external process and temporary files are separate. The budget tracks calibrated RGB and original prominence planes before releasing exposure scratch, then subtracts prepared storage from the remaining assembly claim. Correction masks are fitted on the pre-prominence corona before trimming and tracked with the package through verification. See [individual option measurements](performance-scheduling-results.md#compact-psb-options).

The [session log](processing.md#diagnosing-a-slow-or-failed-job) samples process RSS every 100 ms and reports CPU, memory, scheduling and export disk space every 15 seconds during long jobs.

## Numerical API

`apply_filter` accepts at most one active numerical operator. `execute_pipeline` always invokes the independent layer engine. Development tools and scientific fixtures are retained separately from runtime paths.

RHEF and FNRGF ring-width controls are in original-image pixels. FNRGF derives one native ring count and uses it at every resolution; RHEF scales the width into target pixels. Legacy callers supplying only FNRGF `nbins` retain their earlier count-adaptation convention. Unresolved fast-preview MGN/AEL isotropic bands are omitted and recorded in layer mapping metadata; native calculations retain their configured bands.
