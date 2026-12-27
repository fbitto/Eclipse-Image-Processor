# Application architecture

This guide describes the current source tree, including changes since the v0.7.3 tag. See the [documentation index](README.md) for algorithm and export details.

## Entry point and responsibilities

| Module | Responsibility |
| --- | --- |
| `main.py`, `config.py` | CPU pool initialization before NumPy, application startup, styles and constants |
| `gui/app.py` | Window, source state, geometry, parameter snapshots and task coordination |
| `gui/filter_controls.py`, `gui/factories.py`, `gui/components.py` | Filter controls, units, resets and widget construction |
| `core/source_crop.py`, `gui/source_crop.py`, `gui/source_jobs.py` | Decoded original, reversible working area, projected geometry and filtered crop previews |
| `core/export_crop.py`, `gui/export_crop.py`, `gui/export_worker.py` | Output bounds, filter scope and export snapshots |
| `core/diagnostics.py`, `gui/status_log.py` | Job events, resource sampling and session log |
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
| `core/export.py`, `core/layer_package.py`, `core/psb_export.py` | Export orchestration, layer-package writing and PSB serialization |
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

The scheduler checks that every layer could run alone, then reserves shared preparation and output buffers once. As buffers become live arrays, their bytes move from the reservation to the cache accounting. Each dispatch selects a group under the same memory lock and charges only its scratch. Completed layers release their claims immediately. A waiting job can give another reservation up to two seconds to clear, with cancellation checks every 100 ms. If no layer can run, admission fails with the memory shortfall. In-flight calculations finish or stop before their claims are released.

Large batches use at most two simultaneous layers. When NAFE has more than two level options, guided WOW waits to avoid CPU contention. ISO 01 follows WOW in priority and can run alongside NAFE if the pair fits. See the [native scheduling measurements](performance-scheduling-results.md). Smaller compatible layers can fill an idle slot while a larger one waits. Scheduler events show the CPU allocation, unreserved budget, wait reasons and shortfalls. Periodic status summaries retain the 15-second interval. Sampled RSS covers the process and overlapping intervals are flagged.

For continuous RHEF, up to four workers interpolate disjoint blocks of 65,536 targets. Both quantile searches follow the same path until a tie, so only tied samples require the second search.

The layer engine pins the source throughout rendering and charges composition scratch only after filter preparation finishes. NAFE reserves each padded FFT workspace separately. The scheduler compares the feasible level counts with and without a companion. At four million pixels or more, NAFE can run up to eight levels concurrently when CPU and memory allow. Under pressure it can fall back to one. Operator failures are never retried. Guided WOW accounts for the padded guide, signal and mask at the largest requested scale, plus active 32-row blocks. The separate native WOW implementation retains its previous estimate.

Unbiased ACHF fits split independent 256-row bands between up to four workers per scale, sharing the layer's CPU budget. NRGF can fit the linear and logarithmic nodes concurrently while evaluating full residuals in order. Neutral grading uses up to four 64-row strips, keeping at most 256 rows in flight.

Export checks output capacity up front, releases that reservation during filter preparation, then accounts for retained layers when reserving output memory again. PSB assembly reuses tracked filter planes. Once the package exists, the budget tracks its live arrays and releases assembly scratch. Encoding reserves space for distinct channel buffers and a bounded number of plane workers. Prediction runs in row blocks. The writer streams the merged RGB16 planes through a reusable buffer of up to 4 MiB. After the writer releases the document, verification reserves memory based on the staged file size, including duplicate channels stored on disk. Both stages reduce worker counts to fit. Failure to admit verification discards the staged file before publication. See [PSB verification and publication](psb-export.md#verification-and-publication) for staging and recovery.

The [session log](processing.md#diagnosing-a-slow-or-failed-job) samples process RSS every 100 ms and reports CPU, memory, scheduling and export disk space every 15 seconds during long jobs.

## Numerical API

`apply_filter` accepts at most one active numerical operator. `execute_pipeline` always invokes the independent layer engine. Development tools and scientific fixtures are retained separately from runtime paths.

RHEF and FNRGF ring-width controls are in original-image pixels. FNRGF derives one native ring count and uses it at every resolution; RHEF scales the width into target pixels. Legacy callers supplying only FNRGF `nbins` retain their earlier count-adaptation convention. Unresolved fast-preview MGN/AEL isotropic bands are omitted and recorded in layer mapping metadata; native calculations retain their configured bands.
