"""Native TIFF/JPEG and optional packages from an immutable GUI snapshot."""
from dataclasses import asdict
import time
import tempfile
from contextlib import ExitStack, nullcontext
from pathlib import Path
import numpy as np
import tifffile
from PIL import Image
from .export_crop import assembly_bytes, compact_psb, prepared_rgb_bytes
from .radial_profile import mask_count
from .limb_protection import protection_bytes
from .filters import NumericalFilters, CPU_CORES
from .presentation import psb_presentation_settings
from .colour import neutralize_tse, set_luminosity
from .warmth import colour_layers, blend_warmth
from .image_data import recipe_parameters
from .layer_export import export_layer_package
from .export_paths import export_paths, protect_source, available_export_path, publish_export
from .linear_export import export_linear_sources
from .cancellation import check_cancelled
from .progress import stage_progress
from .parallelism import filter_budget, filter_cpu_budget
from .diagnostics import disk_usage, log, published, size, stage_snapshot


def _track_package(memory, package):
    memory.track(package.combined, package.valid, package.corona_combined)
    for layer in package.layers:
        memory.track(*layer.rgb, layer.alpha, layer.mask)


def _prepare_rgb(engine, worker, source, parameters, display, rgb, *, strips=False):
    """Finish edge detection and mono composition before allocating PSB masks."""
    from .layer_package import PreparedRGB
    from .presentation import psb_base_u16, u16_to_unit

    memory = engine.memory
    engine.edge_alpha(source, parameters)
    with memory.reserve('PSB presentation base', source.size * (48 if strips else 96)):
        base, colour = psb_base_u16(source, parameters, display, rgb)
        unit = u16_to_unit(base)
        memory.track(base, colour, unit)
    luminance = engine.render(worker, source, parameters, display, base=unit)
    return PreparedRGB(base, colour, luminance)


def export_images(source, parameters, display, file_path, original_path,
                  scale_factor=1., source_rgb=None, calibrate_colour=False, white=1.,
                  export_layers=False, export_linear=False, input_state='unknown', processed=None,
                  layers_format='tiff', layer_cache=None, project_settings=None, progress=None,
                  color_correction=False, psb_exposure_ev=0., psb_preview_jpeg=False,
                  original_rgb=None, export_prominences=False, prominence_exposure_ev=-2.,
                  prominence_saturation=1., warmth=0., prominence_contrast=1., prominence_edge_softness=3.,
                  warmth_background=None, general_warmth=0., reduce_green_sky=False, green_reduction=.75,
                  linear_baseline=None, crop=None, natural_prominences=False, prominence_fine_tones=False):
    """Compute/write in the caller's worker; source and cached output stay untouched."""
    from .layer_engine import LayerEngine, engine_for
    from .result_cache import mask_revisions

    worker = NumericalFilters()
    if layer_cache is not None:
        if not isinstance(layer_cache, LayerEngine):
            raise ValueError("Invalid layer cache")
        worker.layer_engine = layer_cache
    engine = engine_for(worker)
    memory = engine.memory
    original_parameters = parameters
    final_crop = crop if crop and crop.mode == 'full' else None
    if crop:
        crop.validate(source.shape)
        log('EXPORT', f'Crop {crop.bounds} | Mode {crop.mode} | '
            f'{100*crop.width*crop.height/source.size:.1f}% retained')
        if project_settings is not None:
            project_settings = dict(project_settings, export_crop=asdict(crop))
            project_settings.pop('paused_export_crop', None)
        if crop.mode == 'first':
            # Snapshot only selected pixels. The isolated cache shares the RAM
            # budget, never full-canvas filter results or their cache keys.
            original_shape = source.shape
            source = engine.copy_for_export(crop.cut(source))
            parameters = crop.prepare(parameters, source)
            engine = worker.layer_engine = LayerEngine(memory, history=engine.history)
            source_rgb, original_rgb = crop.cut(source_rgb), crop.cut(original_rgb)
            processed = None
            if linear_baseline is not None:
                linear_baseline = tuple(crop.cut(a) for a in linear_baseline)
            warmth_background = crop.export_background(
                warmth_background, original_shape, neutral_grade=display.get('neutral_grade') is not None)
    def output_area(array):
        return final_crop.cut(array) if final_crop else array

    output_params = final_crop.parameters(parameters) if final_crop else parameters
    output_pixels = crop.width * crop.height if crop else source.size
    post = display.get('nxt_post')
    if post and (post['intensity'] or post['colour']):
        if source_rgb is None:
            raise ValueError('NXT postprocessing requires RGB')
    else:
        post = None
    # Filter planes are already charged to the layer cache. Allow for the
    # extra presentation layers until we can account for their actual arrays.
    grade = display.get('neutral_grade')
    grades = 2 if grade is not None else sum(map(bool, (warmth, general_warmth, reduce_green_sky)))
    masks = mask_count(parameters) if export_layers else 0
    dark = bool(display.get('dark_structure', {}).get('amount'))
    compact = compact_psb(source.shape, source_rgb is not None, layers_format if export_layers else None,
                          post=post, dark=dark,
                          correction=color_correction, calibrate=calibrate_colour)
    grade_radius = (warmth_background['geometry'][2] if grade is not None
                    and (warmth_background or {}).get('geometry') is not None else None)

    protection = protection_bytes(source.shape, parameters)

    def assembly(room=0):
        return protection + assembly_bytes(source.size, source_rgb is not None,
                              export_layers and layers_format == 'psb', bool(post), compact=compact,
                              masks=masks, grades=grades, prominences=export_prominences, dark=dark, room=room-protection,
                              calibrate=calibrate_colour, correction=color_correction, grade_radius=grade_radius)

    output_bytes = assembly()
    from .export_estimate import export_plan

    log('EXPORT', f'{source.shape[1]} × {source.shape[0]} | TIFF + JPEG | '
        f'Layers: {layers_format if export_layers else "off"} | Minimum output workspace '
        f'{size(output_bytes)}')
    disk_usage(Path(file_path).parent)
    with memory.pin(source, source_rgb, original_rgb, processed,
                    parameters.get('valid_mask'), parameters.get('statistics_mask')), \
         mask_revisions(parameters), ExitStack() as staging, ExitStack() as output:
        staged = 0
        shortage = ''
        try:
            estimate, staged, shortage = export_plan(engine, source, parameters, source_rgb is not None,
                                layers_format if export_layers else None, Path(file_path).parent,
                                final_crop, bool(post), correction=color_correction, snapshot=False,
                                linear=export_linear, prominences=export_prominences, grades=grades,
                                dark=dark, calibrate=calibrate_colour, grade_radius=grade_radius)
            for line in estimate.splitlines():
                log('WARNING' if line.startswith('Warning') else 'EXPORT', line)
        except (ValueError, KeyError, TypeError, ArithmeticError, MemoryError) as error:
            log('WARNING', f'Export estimate unavailable — {error}')
        try:
            with memory.reserve('Export', output_bytes):
                pass
        except MemoryError as error:
            if shortage:
                raise MemoryError(f'Whole export forecast — {shortage}.\nOutput alone — {error}') from error
            raise
        if grade is not None and (source_rgb is None or not warmth_background or not warmth_background.get('points')):
            raise ValueError('Neutral color grade requires RGB and Background Gradient sky samples')
        export_linear=bool(export_linear or export_layers)
        products = dict(include_settings=project_settings is not None,
                        layers_format=layers_format if export_layers else None,
                        linear=export_linear, prominences=export_prominences)
        destinations = export_paths(file_path, **products)
        protect_source(destinations, original_path)
        unique = export_layers or export_linear or export_prominences
        if unique:
            file_path = str(available_export_path(file_path, **products))
        destinations = export_paths(file_path, **products)
        protect_source(destinations, original_path)
        if processed is not None and np.shape(processed) != np.shape(source):
            raise ValueError('Cached composition must match the source canvas')
        if layers_format not in ('psb','tiff'):
            raise ValueError('Photoshop layers format must be psb or tiff')
        layers_requested = export_layers
        if color_correction and (not layers_requested or layers_format!='psb'):
            raise ValueError('Color Correction requires Photoshop PSB layer export')
        prominences = None
        stages=['Preparing export','Calculating filters']
        if layers_requested:
            stages.append('Writing layer package')
            if layers_format=='psb':stages.append('Writing and verifying PSB')
        if export_linear:stages.append('Writing source images')
        if not layers_requested:stages.append('Composing final image')
        stages.extend(['Writing TIFF','Writing JPEG'])
        if project_settings is not None:stages.append('Writing settings JSON')
        stages.append('Publishing export')
        previous_stage = None
        stage_start = None

        def stage(label):
            nonlocal previous_stage, stage_start
            now = time.perf_counter()
            if previous_stage:
                log('TIMING', f'{previous_stage} took {now-stage_start:.3f} s')
            previous_stage, stage_start = label, now
            log('EXPORT', label)
            stage_snapshot(label)
            check_cancelled()
            if progress is not None:progress(round(100*stages.index(label)/len(stages)),label)

        def stage_details(label, *, filters=False):
            if progress is None:
                return nullcontext()
            index = stages.index(label)
            start = round(100 * index / len(stages))
            end = round(100 * (index + 1) / len(stages))
            return stage_progress(progress, start, end - 1, filters=filters)

        stage('Preparing export')
        export_start = time.time()
        if staged:
            # Keep all file-backed entries private to this export. The GUI
            # retains its existing in-memory layers after cleanup.
            engine = worker.layer_engine = engine.snapshot(source, source)
            engine.staging = staging.enter_context(tempfile.TemporaryDirectory(
                prefix='.eclipse-planes-', dir=destinations[0].parent))
        stage('Calculating filters')
        with stage_details('Calculating filters', filters=True):
            engine.prepare(worker, source, parameters, assembly=output_bytes)
        strips = False
        if compact:
            regular = assembly(float('inf'))
            with memory.lock:
                strips = bool(staged) or (output_bytes < regular and regular > memory._current_limit() - memory.used)
            if not strips:
                output_bytes = regular
            else:
                log('MEMORY', f'PSB row strips | Assembly {size(output_bytes)} | Regular {size(regular)}')
            # At most one quarter of the rows can be in 256-row helpers at once.
            strip_workers = 1 if strips else min(filter_cpu_budget(), source.shape[0] // 1024)
            label = 'PSB prominences and exposure' if export_prominences else 'PSB exposure'
            exposure = source.size * (108 if calibrate_colour else 96)
            if strips:
                exposure = 64 * source.size if export_prominences else 96 * min(source.size, 1024**2)
            output.enter_context(memory.reserve(label, exposure))
        else:
            output.enter_context(memory.reserve('Export', output_bytes))
        if export_prominences:
            from .prominences import prominence_settings, prominence_layer
            if original_rgb is None or np.shape(original_rgb) != (*source.shape, 3):
                raise ValueError('Prominences require the original loaded RGB on the same canvas')
            settings = prominence_settings(
                original_rgb, parameters, prominence_exposure_ev, prominence_saturation,
                prominence_contrast, prominence_edge_softness, natural=natural_prominences,
                fine_tones=prominence_fine_tones)
            image,mask=prominence_layer(original_rgb,parameters,settings)
            prominences=(image,mask,settings)
        colour_rgb, colour_report = source_rgb, dict(method='none') if source_rgb is not None else None
        if source_rgb is not None and calibrate_colour:
            with filter_budget(strip_workers) if compact else nullcontext():
                colour_rgb, colour_report = neutralize_tse(source_rgb, white)
        if colour_rgb is not None:
            colour_report['warmth'] = warmth
            if general_warmth or reduce_green_sky:
                colour_report.update(general_warmth=general_warmth, reduce_green_sky=reduce_green_sky, green_reduction=green_reduction)
            colour_report['warmth_stage'] = 'enhanced presentation; sky-noise mask'
        layers_path = None
        reference, reference_rgb = linear_baseline or (source, colour_rgb)
        package_display = psb_presentation_settings(reference, parameters.get('valid_mask'),
            rgb=reference_rgb, params=parameters, exposure_ev=psb_exposure_ev)
        del reference_rgb
        if grade is not None:
            package_display['neutral_grade'] = grade
        if post:
            package_display['nxt_post'] = post
        package_display['dark_structure'] = display.get('dark_structure', {})
        from .presentation import psb_base
        from .layer_export import to_u16
        img_16bit = jpeg_pixels = None

        def prepare_base():
            from .layer_package import PreparedBase

            base, colour = psb_base(source, parameters, package_display, colour_rgb)
            # Edge detection and mono blending each claim their own scratch.
            # Transfer live planes before returning the general workspace.
            retained = memory.track(base, colour, colour_rgb)
            if prominences is not None:
                retained += memory.track(*prominences[:2])
            output.close()
            edge = engine.edge_alpha(source, parameters)
            luminance = engine.render(worker, source, parameters, package_display, base=base)
            retained += luminance.nbytes + (edge.nbytes if edge is not None else 0)
            output.enter_context(memory.reserve('Export assembly', output_bytes - retained))
            return PreparedBase(base, colour, luminance)

        def composite_ready(combined, combined_u16):
            nonlocal img_16bit, jpeg_pixels
            img_16bit = combined_u16
            jpeg_pixels = np.empty(combined.shape, np.uint8)
            for start in range(0, len(combined), 128):
                check_cancelled()
                rows = slice(start, start + 128)
                block = combined[rows] * 255.
                np.clip(block, 0, 255, out=block)
                jpeg_pixels[rows] = block

        if export_linear and (not layers_requested or layers_format == 'tiff'):
            destinations[0].parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.eclipse-export-', dir=destinations[0].parent) as temporary:
            staged_paths = [Path(temporary) / destination.name for destination in destinations]
            staged_output = staged_paths[0]
            if layers_requested:
                stage('Writing layer package')
                stem = staged_output.with_suffix("").with_name(staged_output.stem + "_PS_layers")
                candidate = stem.with_name(stem.name + '.psb') if layers_format == 'psb' else stem
                if compact:
                    if prominences is not None:
                        memory.track(*prominences[:2])
                    memory.track(colour_rgb)
                    output.close()
                    output.enter_context(filter_budget(strip_workers))
                    base_colour = _prepare_rgb(engine, worker, source, parameters, package_display, colour_rgb,
                                               strips=strips)
                    remaining = output_bytes - prepared_rgb_bytes(source.size, prominences is not None,
                                                                   calibrate_colour)
                    output.enter_context(memory.reserve('PSB assembly', remaining))
                else:
                    base_colour = prepare_base()
                if layers_format == 'psb':
                    # Layers stay in memory: no TIFF is written, read back and hashed per layer.
                    from .layer_package import build_layer_package
                    from .psb_export import export_psb_layers
                    if strips:
                        jpeg_pixels = np.empty(colour_rgb.shape, np.uint8)
                    package = build_layer_package(worker, source, parameters, package_display,
                        original_path, rgb=colour_rgb, colour_report=colour_report,
                        prominences=prominences, base_colour=base_colour, warmth=warmth, warmth_background=warmth_background,
                        general_warmth=general_warmth, reduce_green_sky=reduce_green_sky, green_reduction=green_reduction,
                        composite_ready=None if strips else composite_ready, strip_preview=jpeg_pixels,
                        crop=crop, color_correction=color_correction)
                    del base_colour
                    if strips:
                        img_16bit = package.combined
                        jpeg_pixels = output_area(jpeg_pixels)
                    if package.correction:
                        memory.track(*package.correction[0])
                    # Transfer the live arrays before releasing the assembly
                    # workspace. Views and shared cache planes count only once.
                    _track_package(memory, package)
                    memory.track(jpeg_pixels)
                    del colour_rgb
                    output.close()
                    stage('Writing and verifying PSB')
                    with stage_details('Writing and verifying PSB'):
                        export_psb_layers(package, candidate, color_correction=color_correction,
                                          memory=memory)
                    del package
                    staging.close()
                    # Linear RGB float copies, validity, TIFF/JPEG codecs and preview.
                    output.enter_context(memory.reserve('Writing companion images', output_pixels * (36 if strips else 96)))
                    layers_path = candidate
                else:
                    layers_path = export_layer_package(worker, source, parameters, package_display,
                        original_path, candidate, rgb=colour_rgb, colour_report=colour_report,
                        prominences=prominences, base_colour=base_colour, warmth=warmth, warmth_background=warmth_background,
                        general_warmth=general_warmth, reduce_green_sky=reduce_green_sky, green_reduction=green_reduction,
                        composite_ready=composite_ready, crop=crop)
                    del base_colour

            linear_path = None
            if export_linear:
                stage('Writing source images')
                candidate = staged_output.with_suffix("").with_name(staged_output.stem + "_sources")
                linear_mono, linear_rgb = linear_baseline if linear_baseline is not None else (source, source_rgb)
                linear_path = export_linear_sources(output_area(linear_mono), output_area(linear_rgb), original_path, candidate, input_state,
                                                    preprocessing=parameters.get('background_extraction'),
                                                    source_crop=original_parameters.get('source_crop'),
                                                    export_crop=asdict(crop) if crop else None)

            if not layers_requested:
                stage('Composing final image')
                print(f"[EXPORT] Full-resolution layer composition; {CPU_CORES} CPUs available")
                from .presentation_edges import finish_presentation
                prepared = prepare_base()
                img_norm, colour = prepared.luminance, prepared.colour
                del prepared
                if colour is not None:img_norm=set_luminosity(colour,img_norm)
                if post:
                    from .nxt import postprocess
                    img_norm = postprocess(img_norm, source, parameters, post)[0]
                if colour is not None:
                    for name, layer in colour_layers(img_norm, warmth=warmth, general_warmth=general_warmth,
                            reduce_green_sky=reduce_green_sky, green_reduction=green_reduction, background=warmth_background,
                            valid=np.isfinite(source) & parameters.get('valid_mask',True), neutral_grade=grade, grade_rgb=colour_rgb):
                        img_norm=blend_warmth(img_norm,layer,name)
                if package_display['dark_structure'].get('amount', 0.):
                    from .dark_structure import presentation_dark_structure
                    img_norm, _ = presentation_dark_structure(img_norm,
                        np.isfinite(source) & parameters.get('valid_mask', True), package_display)
                edge=engine.edge_alpha(source,parameters)
                img_norm=finish_presentation(img_norm,edge)
                if prominences is not None:
                    from .prominences import composite_prominences
                    img_norm=composite_prominences(img_norm,*prominences[:2])
                if img_norm.ndim==2:img_norm=np.repeat(img_norm[...,None],3,axis=-1)
                img_norm = output_area(img_norm)
                composite_ready(img_norm, to_u16(img_norm))
                del img_norm
            from .color_correction import srgb_profile
            profile=srgb_profile()
            settings_path=None
            t0 = time.time()
            stage('Writing TIFF')
            tifffile.imwrite(staged_output, img_16bit, photometric="rgb",iccprofile=profile,
                             compression="zlib", maxworkers=CPU_CORES,
                             metadata={"scale_factor": scale_factor, "source": original_path,
                                       "parameters": recipe_parameters({k:v for k,v in output_params.items() if k != "layer_display"}),
                                       **({"export_crop": asdict(crop)} if crop else {}),
                                       "presentation": package_display, "visual_stretch_applied": True,
                                       "colour_profile": "sRGB display",
                                       "colour_calibration": colour_report, "missing_samples": "opaque zero; 2-native-pixel observed-side edge antialias",
                                       "role": "Presented RGB16 composition; working float32 sources are a separate product"})
            if prominences is not None:
                from .prominences import prominence_tiff
                image,mask,settings=prominences
                image,mask=output_area(image),output_area(mask)
                folder = staged_output.with_name(staged_output.stem + '_prominences')
                folder.mkdir()
                tifffile.imwrite(folder/'PROMINENCES.tif',prominence_tiff(image, mask),
                                 photometric='rgb',compression='zlib',metadata=settings)
                tifffile.imwrite(folder/'PROMINENCES_MASK.tif',mask,compression='zlib',metadata=None)
            print(f"[EXPORT: DISK WRITE] Done in {time.time() - t0:.3f}s")

            stage('Writing JPEG')
            t0 = time.time()
            Image.fromarray(jpeg_pixels).save(staged_paths[1],format='JPEG',quality=95,subsampling=0,icc_profile=profile)
            print(f"[EXPORT: JPEG PREVIEW] Done in {time.time() - t0:.3f}s")

            if project_settings is not None:
                stage('Writing settings JSON')
                from .project_settings import write_settings
                settings_path = write_settings(staged_output, original_path, project_settings,
                                               original_parameters, display, relative_to=destinations[0].parent)
            stage('Publishing export')
            check_cancelled()
            publish_export(staged_paths, destinations, original_path, replace_existing=not unique)

        log('TIMING', f'Publishing export took {time.perf_counter()-stage_start:.3f} s')
        published(destinations)
        print(f"[EXPORT] Finished successfully in {time.time() - export_start:.3f}s\n{'='*80}\n")

        if progress is not None:progress(100,'Export complete')
        return (f"Status: Exported {Path(file_path).name} + preview"
                + (f" + {settings_path.name}" if settings_path else "")
                + (f" + {layers_path.name}" if layers_path else "")
                + (f" + {folder.name}" if prominences is not None else "")
                + (f" + {linear_path.name}" if linear_path else ""))
