# Application architecture

This guide describes the active 0.7.3 implementation. See the [documentation index](README.md) for algorithm and export details.

## Entry point and responsibilities

| Module | Responsibility |
| --- | --- |
| `main.py`, `config.py` | CPU pool initialization before NumPy, application startup, styles and constants |
| `gui/app.py` | Window, source state, geometry, parameter snapshots and task coordination |
| `gui/filter_controls.py`, `gui/factories.py`, `gui/components.py` | Filter controls, units, resets and widget construction |
| `gui/image_view.py` | ROI painting, zoom, panning and overlays |
| `gui/ui_levels.py` | Basic/Standard/Expert visibility, Basic AEL selection and independent ACHF cards |
| `gui/background_controls.py`, `gui/background_tasks.py` | Sample editing and asynchronous preparation/presentation jobs |
| `core/image_data.py` | Observed support, native normalization bounds and support-aware resizing |
| `core/background.py`, `core/colour.py` | Working-data gradient correction and optional RGB gain calibration |
| `core/warmth.py` | Enhanced-streamer sky/noise mask and editable presentation warmth layer |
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

## Data flow

1. Load source pixels and observed support. Retain immutable source arrays.
2. Optionally fit/subtract background slopes on native working data. Optional NXT preprocessing runs on corrected linear RGB. Recompute mono from the working RGB.
3. Establish normalization bounds from the native working image. Filters use float32 mono, with RGB luminance `0.299 R + 0.587 G + 0.114 B`.
4. Calculate each enabled filter independently from that shared mono input. Numerical branches never receive a preceding filter's output or a presentation curve.
5. Encode and compose cached layers. Use the PSB presentation base for TIFF/JPEG/layer export; retain the linearly normalized base for optional un-stretched viewport inspection.
6. Apply RGB presentation using the native calibrated RGB when calibration is enabled. Optional NXT postprocessing runs on reconstructed RGB before colour grading and writes a hideable Normal snapshot in layered exports. Warmth then operates on the enhanced presentation, using Background Gradient sample positions (or a generated grid), even when gradient equalization is off. A robust sky plane and residual-noise estimate from at least six usable patches distinguish visible streamer contrast from sky noise. Features whiter than the sampled sky receive additional support at lower contrast; whiteness is never a required gate, and the cue is disabled when the sky is already neutral. The softly feathered mask has no outer-radius cutoff. Warm only the enhanced luminance excess above that plane, retaining the sky contribution to each RGB pixel and the calibrated baseline at zero warmth. This provides colour independently of faint linear RGB signal; the slider scales its coverage. Original RGB, calibration and automatic exposure remain independent of warmth. PSB/TIFF packages include a separate editable Warmth layer and mask below edge antialias and original prominences. Unsupported samples bypass warmth. This is an artistic heuristic; samples and residual sky gradients still need review. Apply display-only edge antialias over black afterward.
7. Optionally composite original prominences above the PSB presentation. `original_source_rgb` is retained on load and never replaced by background preparation; this branch bypasses working-source filters and colour gains. Export its black-backed RGB16 and mask separately and keep unmasked RGB with an editable mask in Photoshop. Presented TIFF/JPEG also include the selected prominence composition.

The linear input declaration is an assumption. It does not invert a transfer curve in an already stretched file. Enhanced composites are not photometric linear masters.

Appearance includes an optional experimental **Dark structures (DSE)** effect, off at amount zero. `core/dark_structure.py` builds a positive B3 residual-minus-image mask and applies repeated masked midtones darkening after colour appearance and before edge antialias and original prominences. Layers use native pixels; fast preview selects the nearest dyadic scale. Missing pixels are excluded from normalized smoothing and retain zero mask. TIFF/JPEG and Photoshop merged images share the preview operation; Photoshop includes a Normal presentation snapshot layer that can be hidden to restore the underlying composition. This approximates the PixInsight DSE approach, including simplified mask cleanup rather than its proprietary deringing/noise reduction. It is a display effect; inspect dark limb response and noise at native resolution.

Observed support and statistical support are distinct: missing samples cannot be reconstructed by excluding the Moon from statistics. Float export stores missing samples as zero with a separate validity mask. Native source units remain available in working float products; they are not the original file if background correction is enabled.

## Resolutions and viewing

Fast editing reduces the longest side to at most 1500 pixels using observed-support area reduction. `prepare_parameters` maps pixel centres as `(x + 0.5) * scale - 0.5`, with separate axis factors; circular widths use their geometric mean. Native-unit controls are scaled down for preview; controls explicitly labelled preview pixels scale up for native processing. Angles remain degrees. Resampling changes filter statistics, so fast preview is approximate.

Fit selects the reduced view unless full-resolution verification is checked. 100%/200% request native results asynchronously, then reuse the rendered pixels for zoom/pan. Zoom denotes physical screen pixels, accounting for display pixel ratio. The painter crops the visible ROI; 200% does not allocate an enlarged full image and shows pixel blocks.

View Original uses the prepared source and bypasses detail layers, Neutral color grade, and the original-prominence overlay. Disk overlay toggles only red geometry painting; it never changes pixels, statistics or filter signatures. It resets visible on each load. Sky-sample overlays have separate controls. All overlays are absent from export.

## Threads and stale results

The persistent `FilterWorker` runs numerical processing in a QThread. Task threads handle source loading, geometry, background preparation and presentation; `ExportThread` owns export snapshots. Workers operate on arrays and scalar settings, not widgets or QPixmaps. GUI callbacks validate source identities and revisions before accepting results. Load invalidation also occurs with Auto Calculate off.

Numerical completion starts the asynchronous presentation stage; it does not mean the new preview is on screen. The status remains **Preparing preview** until the current presentation installs its display pixels. Only that accepted result can publish **preview ready**; obsolete results cannot clear a pending-settings status. Console status includes running or queued presentation work when reporting whether processing is idle.

Auto Calculate waits 650 ms after numerical edits. Layer-mix edits wait 250 ms after the last edit; PSB presentation edits use a 100 ms timer. Disabled auto mode requires a manual calculation for numerical edits. Closing cancels jobs and waits asynchronously rather than blocking the event loop.

Independent filter cache misses run concurrently within CPU and memory budgets; composition and file numbering remain ordered. A batch starts its longest layers first (`COSTS` in `core/layer_engine.py`, an ordering hint only), and the cores are shared by the layers still running: the budget is asked again at every threaded step, so a layer that is still running takes the cores of those that have finished. Inside a layer, `core.parallelism.map_in_threads` runs fixed row strips, tiles or chunks on helper threads; every strip performs the same operations as the whole-frame code, so results never depend on the thread count. Main initializes BLAS/OpenMP pools to one thread and OpenCV to at most two (on macOS, with GCD, two OpenCV threads already use every core). Long operators report their steps through `core.progress.report`; the export worker displays those steps through a listener installed with `progress_scope`. Direct numerical callers must configure native pools themselves. See [layer cache and concurrency](layer-composition.md).

There is no sequential filter pipeline, Display Stretch/GHS route, Reveal slider or old settings migration. `apply_filter` accepts at most one active numerical operator; `execute_pipeline` always invokes the independent layer engine. Development tools and scientific fixtures are retained separately from runtime paths.

RHEF and FNRGF ring-width controls are in original-image pixels. FNRGF derives one native ring count and uses it at every resolution; RHEF scales the width into target pixels. Legacy callers supplying only FNRGF `nbins` retain their earlier count-adaptation convention. Unresolved fast-preview MGN/AEL isotropic bands are omitted and recorded in layer mapping metadata; native calculations retain their configured bands.
