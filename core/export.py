"""Native TIFF/JPEG and optional packages from an immutable GUI snapshot."""
import os
import time
import tempfile
from contextlib import ExitStack
from pathlib import Path
import numpy as np
import tifffile
from PIL import Image
from .filters import FilterWorker, CPU_CORES
from .presentation import psb_presentation_settings
from .colour import neutralize_tse, set_luminosity
from .warmth import colour_layers, blend_warmth
from .image_data import recipe_parameters
from .layer_export import export_layer_package
from .export_paths import export_paths, protect_source, available_export_path
from .linear_export import export_linear_sources
from .cancellation import check_cancelled


def export_images(source, parameters, display, file_path, original_path,
                  scale_factor=1., source_rgb=None, calibrate_colour=False, white=1.,
                  export_layers=False, export_linear=False, input_state='unknown', processed=None,
                  layers_format='tiff', layer_cache=None, project_settings=None, progress=None,
                  color_correction=False, psb_exposure_ev=0., psb_preview_jpeg=False,
                  original_rgb=None, export_prominences=False, prominence_exposure_ev=-2.,
                  prominence_saturation=1., warmth=0., prominence_contrast=1., prominence_edge_softness=3.,
                  warmth_background=None, general_warmth=0., reduce_green_sky=False, green_reduction=.75):
    """Compute/write in the caller's worker; source and cached output stay untouched."""
    grade = display.get('neutral_grade')
    if grade is not None and (source_rgb is None or not warmth_background or not warmth_background.get('points')):
        raise ValueError('Neutral color grade requires RGB and Background Gradient sky samples')
    export_linear=bool(export_linear or export_layers)
    products = dict(include_settings=project_settings is not None,
                    layers_format=layers_format if export_layers else None,
                    linear=export_linear, prominences=export_prominences)
    destinations = export_paths(file_path, **products)
    protect_source(destinations, original_path)
    if export_layers or export_linear or export_prominences:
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
    if export_prominences:
        from .prominences import prominence_settings, prominence_layer
        if original_rgb is None or np.shape(original_rgb) != (*source.shape, 3):
            raise ValueError('Prominences require the original loaded RGB on the same canvas')
        settings=prominence_settings(original_rgb,parameters,prominence_exposure_ev,prominence_saturation,prominence_contrast,prominence_edge_softness)
        image,mask=prominence_layer(original_rgb,parameters,settings)
        prominences=(image,mask,settings)
    stages=['Preparing export','Calculating filters']
    if layers_requested:
        stages.append('Writing layer package')
        if layers_format=='psb':stages.append('Writing and verifying PSB')
    if export_linear:stages.append('Writing source images')
    stages.extend(['Composing final image','Writing TIFF','Writing JPEG'])
    if project_settings is not None:stages.append('Writing settings JSON')
    stages.append('Publishing export')
    def stage(label):
        check_cancelled()
        if progress is not None:progress(round(100*stages.index(label)/len(stages)),label)
    stage('Preparing export')
    export_start = time.time()
    worker = FilterWorker()
    if layer_cache is not None:
        from .layer_engine import LayerEngine
        if not isinstance(layer_cache,LayerEngine):
            raise ValueError("Invalid layer cache")
        worker.layer_engine=layer_cache
    colour_rgb, colour_report = source_rgb, dict(method='none') if source_rgb is not None else None
    if source_rgb is not None and calibrate_colour:
        colour_rgb, colour_report = neutralize_tse(source_rgb, white)
    if colour_rgb is not None:
        colour_report['warmth'] = warmth
        if general_warmth or reduce_green_sky:
            colour_report.update(general_warmth=general_warmth, reduce_green_sky=reduce_green_sky, green_reduction=green_reduction)
        colour_report['warmth_stage'] = 'enhanced presentation; sky-noise mask'
    stage('Calculating filters')
    from .layer_engine import engine_for
    engine = engine_for(worker)
    engine.prepare(worker,source,parameters)
    layers_path = None
    package_display = psb_presentation_settings(source, parameters.get('valid_mask'),
        rgb=colour_rgb, params=parameters, exposure_ev=psb_exposure_ev)
    if grade is not None:
        package_display['neutral_grade'] = grade
    package_display['dark_structure'] = display.get('dark_structure', {})
    presentation = None
    if layers_requested:
        # The layer package and the final image share one 16-bit presentation base (same inputs).
        from .presentation import psb_base_u16
        presentation = psb_base_u16(source, parameters, package_display, colour_rgb)
    def presentation_base():
        from .presentation import psb_base, u16_to_unit
        if presentation is None:
            return psb_base(source, parameters, package_display, colour_rgb)
        return tuple(u16_to_unit(a) for a in presentation)
    if layers_requested:
        stage('Writing layer package')
        stem = Path(file_path).with_suffix("").with_name(Path(file_path).stem + "_PS_layers")
        candidate = stem.with_name(stem.name + '.psb') if layers_format == 'psb' else stem
        base_colour = presentation_base() if presentation is not None else None
        if layers_format == 'psb':
            # Layers stay in memory: no TIFF is written, read back and hashed per layer.
            from .layer_package import build_layer_package
            from .psb_export import export_psb_layers
            package = build_layer_package(worker, source, parameters, package_display,
                original_path, rgb=colour_rgb, colour_report=colour_report,
                prominences=prominences, base_colour=base_colour, warmth=warmth, warmth_background=warmth_background,
                general_warmth=general_warmth, reduce_green_sky=reduce_green_sky, green_reduction=green_reduction)
            del base_colour
            stage('Writing and verifying PSB')
            export_psb_layers(package,candidate,color_correction=color_correction)
            del package
            layers_path = candidate
        else:
            layers_path = export_layer_package(worker, source, parameters, package_display,
                original_path, candidate, rgb=colour_rgb, colour_report=colour_report,
                prominences=prominences, base_colour=base_colour, warmth=warmth, warmth_background=warmth_background,
                general_warmth=general_warmth, reduce_green_sky=reduce_green_sky, green_reduction=green_reduction)
            del base_colour

    linear_path = None
    if export_linear:
        stage('Writing source images')
        candidate = Path(file_path).with_suffix("").with_name(Path(file_path).stem + "_sources")
        linear_path = export_linear_sources(source, source_rgb, original_path, candidate, input_state,
                                            preprocessing=parameters.get('background_extraction'))

    stage('Composing final image')
    print(f"[EXPORT] Full-resolution layer composition; {CPU_CORES} CPUs available")
    from .presentation_edges import finish_presentation
    base,colour=presentation_base()
    presentation = None
    img_norm=engine.render(worker,source,parameters,package_display,base=base)
    if colour is not None:img_norm=set_luminosity(colour,img_norm)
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
    jpeg_image=img_norm
    from .color_correction import srgb_profile
    profile=srgb_profile()
    from .layer_export import to_u16
    img_16bit=to_u16(img_norm)
    settings_path=None
    with ExitStack() as cleanup:
        temporary_paths = []
        for destination in destinations[:2]:
            fd, name = tempfile.mkstemp(dir=destination.parent,
                prefix='.' + destination.stem + '-', suffix=destination.suffix)
            os.close(fd)
            temporary = Path(name)
            cleanup.callback(temporary.unlink, missing_ok=True)
            temporary_paths.append(name)
        tiff_temporary, jpeg_temporary = temporary_paths
        t0 = time.time()
        stage('Writing TIFF')
        tifffile.imwrite(tiff_temporary, img_16bit, photometric="rgb",iccprofile=profile,
                         compression="zlib", maxworkers=CPU_CORES,
                         metadata={"scale_factor": scale_factor, "source": original_path,
                                   "parameters": recipe_parameters({k:v for k,v in parameters.items() if k != "layer_display"}),
                                   "presentation": package_display, "visual_stretch_applied": True,
                                   "colour_profile": "sRGB display",
                                   "colour_calibration": colour_report, "missing_samples": "opaque zero; 2-native-pixel observed-side edge antialias",
                                   "role": "Presented RGB16 composition; working float32 sources are a separate product"})
        if prominences is not None:
            from .prominences import composite_prominences
            image,mask,settings=prominences
            # Publish both products together without replacing an earlier prominence export.
            folder=Path(file_path).with_suffix('').with_name(Path(file_path).stem+'_prominences')
            with tempfile.TemporaryDirectory(prefix='.prominences-',dir=folder.parent) as temporary:
                target=Path(temporary)/'products';target.mkdir()
                tifffile.imwrite(target/'PROMINENCES.tif',to_u16(composite_prominences(np.zeros(source.shape),image,mask)),
                                 photometric='rgb',compression='zlib',metadata=settings)
                tifffile.imwrite(target/'PROMINENCES_MASK.tif',mask,compression='zlib',metadata=None)
                target.rename(folder)
        print(f"[EXPORT: DISK WRITE] Done in {time.time() - t0:.3f}s")

        stage('Writing JPEG')
        t0 = time.time()
        jpeg_pixels=np.clip(jpeg_image*255.,0,255).astype(np.uint8)
        Image.fromarray(jpeg_pixels).save(jpeg_temporary,format='JPEG',quality=95,icc_profile=profile)
        print(f"[EXPORT: JPEG PREVIEW] Done in {time.time() - t0:.3f}s")

        if project_settings is not None:
            stage('Writing settings JSON')
            from .project_settings import write_settings
            settings_temporary=write_settings(tiff_temporary,original_path,project_settings,parameters,display)
            cleanup.callback(settings_temporary.unlink,missing_ok=True)
            temporary_paths.append(str(settings_temporary))
            settings_path=destinations[2]
        stage('Publishing export')
        check_cancelled()
        # shortcut: publication is atomic per file; use a transaction if bundles must commit together.
        # Cancellation ends before publication so an existing image/recipe is never removed by cleanup.
        for temporary, destination in zip(temporary_paths, destinations[:len(temporary_paths)]):
            protect_source([destination], original_path)
            os.replace(temporary, destination)

    print(f"[EXPORT] Finished successfully in {time.time() - export_start:.3f}s\n{'='*80}\n")

    if progress is not None:progress(100,'Export complete')
    return (f"Status: Exported {os.path.basename(file_path)} + preview"
            + (f" + {settings_path.name}" if settings_path else "")
            + (f" + {layers_path.name}" if layers_path else "")
            + (f" + {folder.name}" if prominences is not None else "")
            + (f" + {linear_path.name}" if linear_path else ""))
