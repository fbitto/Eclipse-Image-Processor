"""Background I/O and display computations; these functions never touch widgets."""
import json
import cv2
from core.diagnostics import diagnostic_job, loaded, log
import numpy as np
import tifffile
from PySide6.QtCore import QThread, Signal, Qt
from core.linear_export import split_source_channels
from core.image_data import resize_observed, observed_bounds
from core.layer_engine import colour_display
from core.presentation import (normalized_base, composition_settings,
                               psb_presentation_settings, psb_base, u16_to_unit)
from core.presentation_edges import finish_presentation
from core.parallelism import map_in_threads
from core.presentation import row_strips


class UnsupportedTiffError(ValueError):
    """Recognized TIFF encoding whose pixels cannot be interpreted safely."""


class TaskThread(QThread):
    diagnostic = Signal(object, str, str)

    def __init__(self, function, *args, parent=None):
        super().__init__(parent)
        if hasattr(parent, 'status_log_window'):
            self.diagnostic.connect(parent.status_log_window.enqueue, Qt.ConnectionType.QueuedConnection)
        self.function, self.args = function, args
        self.result = None
        self.error = None

    def run(self):
        try:
            name = getattr(self.function, '__name__', 'Background task').replace('_', ' ').capitalize()
            with diagnostic_job(self.diagnostic.emit, name):
                self.result = self.function(*self.args)
        except Exception as error:
            self.error = str(error)


def load_source(file_path, geometry, detect_limb):
    original = decode_source(file_path)
    return prepare_source(original, original.canvas, geometry, detect_limb)


def decode_source(file_path):
    """Decode and verify the original without running disk detection or filters."""
    from core.eclipse_geometry import companion_image, coronahdr_context
    from core.memory import IMAGE_MEMORY
    from core.source_crop import Original
    companion = file_path.lower().endswith('.json')
    if companion:
        file_path = str(companion_image(file_path))
        log('IMAGE', f'Opening CoronaHDR master {file_path}')
    header = {}
    img = None
    lower_path = file_path.lower()

    if lower_path.endswith(".xisf"):
        try:
            import xisf
            xisf_file = xisf.XISF(file_path)
            img = xisf_file.read_image(0)
        except Exception as e:
            log('WARNING', f'XISF reader: {e}')
            print(f"XISF reader warning: {e}")

    if img is None and lower_path.endswith((".fits", ".fit", ".fts")):
        try:
            from astropy.io import fits
            with fits.open(file_path) as hdul:
                for hdu in hdul:
                    if hdu.data is not None and isinstance(hdu.data, np.ndarray) and hdu.data.ndim >= 2:
                        img = np.squeeze(hdu.data)
                        try:
                            meta = json.loads(hdu.header.get("CHDRMETA", "{}"))
                            if isinstance(meta, dict):
                                header = {k: meta[k] for k in ('state', 'canvas', 'origin_reference_yx',
                                          'shape_yx', 'method', 'channel_order', 'stretch') if k in meta}
                        except (TypeError, ValueError):
                            pass
                        break
        except Exception as e:
            log('WARNING', f'FITS reader: {e}')
            print(f"FITS reader warning: {e}")

    if img is None:
        try:
            with tifffile.TiffFile(file_path) as tif:
                if len(tif.pages) != 1:
                    raise UnsupportedTiffError('Multi-page TIFF is not supported; open a single mono or RGB(A) image')
                page = tif.pages[0]
                if page.photometric not in (tifffile.PHOTOMETRIC.MINISBLACK, tifffile.PHOTOMETRIC.RGB):
                    raise UnsupportedTiffError(f'Unsupported TIFF photometric interpretation: {page.photometric.name}')
                if page.axes not in ('YX','YXS','SYX'):
                    raise UnsupportedTiffError(f'Unsupported TIFF image layout: {page.axes}')
                try:
                    img = page.asarray()
                    if page.axes == 'SYX':
                        img = np.moveaxis(img,0,-1)
                except Exception as error:
                    raise UnsupportedTiffError(f'Cannot decode TIFF pixels: {error}') from error
        except UnsupportedTiffError:
            raise
        except Exception as error:
            if lower_path.endswith(('.tif','.tiff')):
                raise UnsupportedTiffError(f'Cannot read TIFF: {error}') from error

    if img is None:
        img = cv2.imread(file_path, cv2.IMREAD_UNCHANGED)
        if img is not None and img.ndim == 3 and img.shape[-1] in (3, 4):
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2RGBA if img.shape[-1] == 4 else cv2.COLOR_BGR2RGB)

    if img is None:
        from PIL import Image
        with Image.open(file_path) as pil_img:
            img = np.array(pil_img)

    if img is None:
        raise ValueError("Could not decode image with any available decoder.")

    white = float(np.iinfo(img.dtype).max) if np.issubdtype(img.dtype, np.integer) else None
    mono, source_rgb = split_source_channels(img)
    full = np.ascontiguousarray(mono, dtype=np.float32)
    h, w = full.shape
    if min(h,w) < 4:
        raise ValueError('Image must be at least 4 × 4 pixels')
    metadata, coverage = coronahdr_context(file_path, full.shape)
    if companion and 'coverage_sha256' not in metadata:
        raise ValueError(metadata.get('warning', 'Cannot verify CoronaHDR companion'))
    if 'warning' in metadata:
        log('WARNING', metadata['warning'])
    stride = max(1, (max(h, w)+1499)//1500)
    thumbnail = full[::stride, ::stride].copy()
    for array in (full, source_rgb, coverage, thumbnail):
        if array is not None:
            array.flags.writeable = False
    IMAGE_MEMORY.track(full, source_rgb, coverage, thumbnail)
    retained = sum(a.nbytes for a in (full, source_rgb, coverage, thumbnail) if a is not None)
    log('IMAGE', f'Original {w} × {h} | Retained {retained/2**20:.1f} MiB')
    return Original(file_path, full, source_rgb, white, header, metadata, coverage, thumbnail, img.dtype,
                    1 if img.ndim == 2 else min(img.shape[0], img.shape[-1]), thumbnail_stride=stride)


def prepare_source(original, crop, geometry, detect_limb):
    """Derive a working canvas directly from immutable original pixels."""
    from core.eclipse_geometry import measure
    from core.memory import IMAGE_MEMORY
    full, source_rgb, coverage = original.inputs(crop)
    h, w = full.shape
    scale = min(1., 1500 / max(h, w))
    metadata = dict(original.metadata)
    for key in ('moon', 'sun'):
        if metadata.get(key):
            metadata[key] = crop.shift(original.canvas, metadata[key])
    if not crop.entire:
        for key in ('moon', 'sun'):
            if metadata.get(key):
                x, y = metadata[key][:2]
                if not (0 <= round(x) < w and 0 <= round(y) < h):
                    raise ValueError('Source crop excludes a CoronaHDR center. Include the Sun and Moon or use export cropping.')
    if coverage is not None:
        metadata['covered'] = int(coverage.sum())
    log('IMAGE', f'Source crop {crop.rect.bounds} | {100*full.size/original.mono.size:.1f}% retained')
    bounds = observed_bounds(full)
    preview = resize_observed(full, (max(1,int(w*scale)), max(1,int(h*scale)))) if scale < 1 else full.copy()
    IMAGE_MEMORY.track(preview)
    model, contour, coverage = measure(full, original.path, detect_limb if geometry is None else geometry,
                                       original.header, context=(metadata, coverage))
    circle = model['solar_reference'] if geometry is None else geometry
    missing = np.count_nonzero(~np.isfinite(full))
    loaded(original.path, original.dtype, original.channels, full, source_rgb, missing, circle)
    return dict(full=full, rgb=source_rgb, white=original.white, preview=preview,
                model=model, contour=contour, coverage=coverage, source_path=original.path,
                scale=scale, circle=circle, display_bounds=bounds, missing=missing)


def half_resolution(source, memory):
    """Prepare the 50% canvas on a task thread from one stable source."""
    h, w = source.shape
    with memory.pin(source), memory.reserve('Half-resolution preview', source.size * 20):
        reduced = resize_observed(source, (max(1, w // 2), max(1, h // 2)))
        memory.track(reduced)
        return reduced


def display_pixels(image):
    """Convert in row tiles: avoid full-size float RGB temporaries for native views."""
    result=np.empty(image.shape,np.uint8)
    def convert(bounds):
        first, stop = bounds
        scaled=image[first:stop]*255.
        np.clip(scaled,0,255,out=scaled)
        result[first:stop]=scaled
    map_in_threads(convert, row_strips(image.shape[0]))
    return result


def render_snapshot(job):
    source = job['source']
    memory = job['engine'].memory
    rgb = job['rgb']
    # Reserve display conversion and retained colour buffers independently
    # of the engine's filter, composition and presentation-base reservations.
    scratch = source.size * (72 if rgb is not None else 24)
    if rgb is not None and job.get('calibrate') and job['colour_cache'] is None:
        scratch += rgb.size * 12
    if job.get('prominences_enabled') and job.get('original_rgb') is not None:
        scratch += job['original_rgb'].size * 16
        if job.get('inspection') is not None:
            scratch += 32*1024**2 + job['original_rgb'].shape[0]*job['original_rgb'].shape[1]*2
    with memory.pin(source, job.get('source_identity'), rgb, job.get('original_rgb'),
                    job.get('fallback')), memory.reserve('Preview', scratch):
        from core.result_cache import mask_revisions
        params = dict(job['params'], valid_mask=np.isfinite(source))
        with mask_revisions(params):
            result = _render_snapshot(job, params)
        final, pixels, colour_cache, preview_cache, _, native_pixels, _, _ = result
        memory.track(final, pixels, native_pixels)
        for cache in (colour_cache, preview_cache):
            if cache is not None:
                memory.track(*cache)
        return result


def _render_snapshot(job, params):
    source = job['source']
    display = job['display']
    engine = job['engine']
    colour_cache, preview_cache = job['colour_cache'], job['preview_cache']
    rgb = job['rgb']
    colour_error = None
    psb_settings = None
    if rgb is not None:
        if colour_cache is None:
            report = dict(method='none')
            if job.get('calibrate', False):
                try:
                    rgb, report = job['neutralize'](rgb, job['white'])
                except ValueError as error:
                    colour_error = str(error)
            colour_cache = (rgb, None, report)
        rgb = colour_cache[0]
        if job.get('psb_preview'):
            reference, reference_rgb = job.get('linear_baseline') or (job['source_identity'], rgb)
            psb_settings=psb_presentation_settings(reference, rgb=reference_rgb,
                params=job['psb_params'], exposure_ev=job['psb_exposure_ev'])
        if source.shape != rgb.shape[:2]:
            if preview_cache is None or preview_cache[0] is not rgb or preview_cache[1] != source.shape:
                reduced = np.stack([resize_observed(rgb[...,c], (source.shape[1],source.shape[0])) for c in range(3)],axis=-1)
                preview_cache = (rgb,source.shape,reduced)
            rgb = preview_cache[2]
    pending = False
    if job.get('psb_preview'):
        if psb_settings is None:
            psb_settings=psb_presentation_settings(job['source_identity'],
                params=job['psb_params'], exposure_ev=job['psb_exposure_ev'])
        cache=job.get('presentation_cache')
        if cache is not None:
            # The same 16-bit base serves later views and the export.
            base,colour=(u16_to_unit(a) for a in cache.base_u16(source,params,psb_settings,rgb))
        else:
            base,colour=psb_base(source,params,psb_settings,rgb)
        settings=dict(psb_settings,blend=display.get('blend',1.))
        final=engine.render(job['worker'],source,params,settings,calculate=False,base=base)
        if final is None:
            final=base
            pending = True
            psb_settings['pending_filters']=True
        if colour is not None:
            final=job['set_luminosity'](colour,final)
    else:
        final=engine.render(job['worker'],source,params,display,calculate=False)
        if final is None:
            pending = True
            final=job['fallback'] if job['has_layers'] else normalized_base(source,display)
            if final.shape != source.shape:
                final=resize_observed(final,(source.shape[1],source.shape[0]))
        if rgb is not None:
            final=job['set_luminosity'](colour_display(rgb,source,composition_settings(display)),final)
    job['filters_pending'] = pending
    if not pending and display.get('nxt_post') and not job.get('show_original'):
        from core.nxt import postprocess
        final, job['nxt_result'] = postprocess(final, source, params, display['nxt_post'],
                                                job.get('nxt_cancel'), job.get('nxt_cache'))
        if job['nxt_result'] is not None:
            engine.memory.track(*job['nxt_result'][1:4])
    grade_error = None
    grade = display.get('neutral_grade')
    if rgb is not None and not (job.get('show_original') and grade is not None):
        from core.warmth import colour_layers, blend_warmth
        try:
            layers = colour_layers(final, warmth=job.get('warmth',0.),
                general_warmth=job.get('general_warmth',0.), reduce_green_sky=job.get('reduce_green_sky',False),
                green_reduction=job.get('green_reduction',.75),
                background=job.get('warmth_background'), native_shape=job['rgb'].shape[:2], valid=np.isfinite(source),
                neutral_grade=grade, grade_rgb=rgb)
        except ValueError as error:
            if grade is None:
                raise
            grade_error = str(error)
            layers = []
        for name, layer in layers:
            final = blend_warmth(final, layer, name)
    if display.get('dark_structure', {}).get('amount', 0.) and not job.get('show_original', False):
        from core.dark_structure import presentation_dark_structure
        final, _ = presentation_dark_structure(final, params['valid_mask'], display)
    final = finish_presentation(final, engine.edge_alpha(source, params))
    if job.get('prominences_enabled') and job.get('original_rgb') is not None:
        from core.prominences import prominence_settings, prominence_layer
        from core.prominence_inspection import inspect, saturation_colours
        original=job['original_rgb']
        inspection = job.get('inspection')
        natural = job.get('natural_prominences', False)
        settings = prominence_settings(
            original, job['psb_params'], job['prominence_exposure_ev'], job.get('prominence_saturation', 1.),
            job.get('prominence_contrast', 1.), job.get('prominence_edge_softness', 3.),
            natural=natural or inspection is not None, fine_tones=job.get('prominence_fine_tones', False))
        settings['natural'] = natural
        # Select before reduction: averaging RGB first can erase thin red structures.
        layers = prominence_layer(original, job['psb_params'], settings, masked_only=True,
                                  both_masks=inspection is not None)
        image, mask = layers[:2]
        job['prominence_colours'] = saturation_colours(original, mask, settings)
        if inspection is not None:
            proof = inspect(original, final, job['psb_params'], settings, image, layers[1:], *inspection)
            job['prominence_proof'] = proof
            engine.memory.track(*proof['coordinates'], *(a for a in proof['views'] if a is not None))
        del layers
        coverage=mask.astype(np.float32)/65535.
        reduced=source.shape != original.shape[:2]
        size=(source.shape[1],source.shape[0])
        view=job.get('prominence_view','composition')
        if view=='mask':
            final=resize_observed(coverage,size) if reduced else coverage
        else:
            if reduced:
                black = np.empty((*source.shape, 3), np.float32)
                for c in range(3):
                    channel = image[..., c].astype(np.float32) / 65535. * coverage
                    black[..., c] = resize_observed(channel, size)
            else:
                black = image.astype(np.float32)
                black /= 65535.
                black *= coverage[..., None]
            if view=='image':
                final=black
            else:
                alpha=resize_observed(coverage,size) if reduced else coverage
                base=final[...,None] if final.ndim==2 else final
                final=base*(1.-alpha[...,None])+black
    native_pixels=display_pixels(final) if job['native'] else None
    if job['native']:
        size = job['preview_size']
        final = (np.stack([resize_observed(final[...,c],size) for c in range(3)],axis=-1)
                 if final.ndim == 3 else resize_observed(final,size))
    pixels = display_pixels(final)
    return final, pixels, colour_cache, preview_cache, colour_error, native_pixels, psb_settings, grade_error
