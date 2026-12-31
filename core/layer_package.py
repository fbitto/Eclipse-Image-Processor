"""Write cached filter layers with an independent Photoshop presentation recipe.

The layers are produced once, in Photoshop order, and handed to a sink. The
TIFF route writes each one to the package folder as it comes, exactly as
before. The PSB route keeps them in memory (build_layer_package), so
core.psb_export encodes them without writing, re-reading and hashing a TIFF
file per layer. Pixels, order, names, modes and opacities are the same on
both routes.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time
import zlib
import numpy as np
import tifffile

from .cancellation import check_cancelled
from .colour import set_luminosity
from .warmth import colour_layer_mode, colour_layers, blend_warmth
from .image_data import recipe_parameters, zero_missing
from .layer_engine import engine_for, requests, opacity, LABELS

# The in-memory route has no layer file to hash: each recipe row gets this digest instead.
LAYER_SHA256 = ('sha256 of each layer as uint16 pixels in C order, little-endian, interleaved '
                'R, G, B and A (R, G, B for a layer without transparency), computed in memory: '
                'the PSB route writes no layer TIFF files')


class PackageLayer:
    """One recipe row and its uint16 (H, W) planes; a grey layer shares one plane for R, G and B."""

    def __init__(self, record, rgb, alpha=None, mask=None):
        self.record = record
        self.rgb = tuple(rgb)
        self.alpha = alpha
        self.mask = mask

    def sha256(self):
        """Digest of the pixels (see LAYER_SHA256), by blocks of rows."""
        planes = self.rgb if self.alpha is None else (*self.rgb, self.alpha)
        digest = hashlib.sha256()
        rows = max(1, (4 << 20) // (planes[0].shape[1]*len(planes)*2))
        for first in range(0, planes[0].shape[0], rows):
            check_cancelled()
            block = np.dstack([plane[first:first+rows] for plane in planes])
            digest.update(np.ascontiguousarray(block, dtype='<u2'))
        return digest.hexdigest()


class LayerPackage:
    """Layers, merged RGB, colour-correction input and recipe of one export, in memory.

    ``combined`` is the merged uint16 RGB of the PSB. ``corona_combined`` (only
    with prominences) and ``valid`` feed the optional Color Correction, as the
    CORONA_COMBINED and VALID files of a TIFF package do.
    """

    def __init__(self, shape, layers, combined, recipe, *, corona_combined=None, valid=None):
        self.shape = tuple(shape)
        self.layers = layers
        self.combined = combined
        self.corona_combined = corona_combined
        self.valid = valid
        self.recipe = recipe
        self.correction = None


def _inputs(source, params, rgb):
    source = np.asarray(source)
    if source.ndim != 2 or not source.size:
        raise ValueError('Layer export requires a nonempty monochrome canvas')
    valid = np.isfinite(source)
    mask = params.get('valid_mask')
    if mask is not None:
        mask = np.asarray(mask, dtype=bool)
        if mask.shape != source.shape:
            raise ValueError('Layer validity must match the source canvas')
        valid &= mask
    if rgb is not None:
        rgb = np.asarray(rgb)
        if rgb.shape != (*source.shape, 3):
            raise ValueError('RGB must match luminance and its observed-data mask')
        for first in range(0, len(rgb), 128):
            check_cancelled()
            rows = slice(first, first + 128)
            if not np.isfinite(rgb[rows][valid[rows]]).all():
                raise ValueError('RGB must match luminance and its observed-data mask')
    return source, valid, rgb


@dataclass(frozen=True)
class PreparedBase:
    """Composed float32 luminance and the original presentation planes."""
    base: np.ndarray           # (H, W) unit float64
    colour: np.ndarray | None  # (H, W, 3) unit float64 for RGB input
    luminance: np.ndarray      # (H, W)


class PreparedRGB(PreparedBase):
    """Compact PSB variant with both presentation planes still in uint16."""


def _strip_composite(colour, luminance, edge, preview, tints, prominences):
    """Derive both outputs from the same unrounded float64 pixels."""
    from .layer_export import to_u16
    from .presentation_edges import finish_presentation
    from .prominences import composite_prominences

    merged = np.empty_like(colour)
    corona = None if prominences is None else np.empty_like(colour)
    height = len(colour)
    step = min(128, max(1, height // 64))
    for first in range(0, height, step):
        check_cancelled()
        rows = slice(first, first + step)
        rgb = set_luminosity(colour[rows], luminance[rows], rgb16=True)
        for name, (image, mask) in tints:
            blend_warmth(rgb, (image[rows], mask[rows]), name, in_place=True)
        rgb = finish_presentation(rgb, None if edge is None else edge[rows])
        if prominences is not None:
            corona[rows] = to_u16(rgb)
            rgb = composite_prominences(rgb, prominences[0][rows], prominences[1][rows])
        merged[rows] = to_u16(rgb)
        preview[rows] = np.clip(rgb * 255., 0, 255)
    return merged, corona


def _produce_layers(worker, source, valid, params, display, rgb, colour_report, prominences, emit,
                    base_colour=None, warmth=0., warmth_background=None, general_warmth=0., reduce_green_sky=False, green_reduction=.75,
                    strip_preview=None):
    """Compute every layer in Photoshop order and pass it to ``emit``.

    ``source``, ``valid`` and ``rgb`` come from _inputs. ``emit(name,
    rgb_planes, alpha, record_fields, mask=None)`` stores one layer.
    ``base_colour`` may carry the (base, colour) pair of presentation.psb_base
    for the same source, parameters and display, so a caller that needs it too
    computes it once. Returns the final display settings and parameters, the
    merged composite (uint16 when writing strip_preview, otherwise float)
    and, with prominences, the corona composite before them.
    """
    from .presentation import quantize_u16
    from .presentation import psb_presentation_settings, psb_base
    if display.get('mode') != 'ael_presentation':
        display = dict(psb_presentation_settings(source, params.get('valid_mask'), rgb=rgb, params=params),
                       nxt_post=display.get('nxt_post'), dark_structure=display.get('dark_structure', {}), **({'neutral_grade': display['neutral_grade']} if 'neutral_grade' in display else {}))
        base_colour = None
    engine=engine_for(worker)
    from .radial_profile import contrast_plane, layer_mask
    from .limb_protection import protected_alpha
    def write(label,image,alpha,mode,amount,mask=None,**metadata):
        if mask is not None:
            metadata['mask_file'] = label + '_RADIAL_MASK.tif'
        name=f'{label}_{mode.replace(" ","")}'
        emit(name,(image,image,image),alpha,dict(mode=mode,opacity=amount,
             opacity_255=round(amount*255),visible=amount>0,**metadata),mask=mask)
    reference = source if rgb is None else rgb
    # _inputs checked every observed RGB sample. Share coverage with the base.
    finite = valid if reference.ndim == 2 else valid[..., None]
    reference_scale = float(np.max(reference, where=finite, initial=0.)) / .98 or 1.
    reference_u16 = np.empty(reference.shape, np.uint16)
    for first in range(0, len(source), 128):
        check_cancelled()
        rows = slice(first, first + 128)
        reference_u16[rows] = quantize_u16(np.where(finite[rows], reference[rows] / reference_scale, 0.))
    reference_planes = ((reference_u16,)*3 if reference_u16.ndim == 2
                        else tuple(reference_u16[..., c] for c in range(3)))
    observed_alpha = valid.astype(np.uint16)*65535
    emit('LINEAR_REFERENCE_Normal', reference_planes, observed_alpha,
         dict(name='Scaled input preview (16-bit)',
              filter='linear_reference', mode='Normal', opacity=1., opacity_255=255,
              visible=False, reference_scale=reference_scale,
              role='Quantized viewing reference only; use separate working float32 sources for linear data',
              negative_values='clipped in 16-bit reference; float source retains signed values',
              colour_calibration=colour_report))
    prepared = isinstance(base_colour, PreparedRGB)
    if isinstance(base_colour, PreparedBase):
        base, color = base_colour.base, base_colour.colour
    else:
        base, color = base_colour if base_colour is not None else psb_base(source,params,display,rgb)
    base_u16 = base if prepared else quantize_u16(base)
    write('BASE',base_u16,observed_alpha,
          'Normal',1.,filter='base',name='Display base')
    engine.prepare(worker,source,params)
    for name,variant,p,enabled in requests(params):
        layer=engine.layer(worker,source,p,name,variant)
        amount=round(opacity(name,p,enabled)*float(display.get('blend',1))*255)/255
        image = contrast_plane(p, variant or name, layer['image'])
        alpha = protected_alpha(source, p, name, layer['alpha'], engine.memory, layer['image'])
        write(LABELS.get(variant,name.upper()),image,alpha,layer['mode'],amount,
              mask=layer_mask(p, variant or name, source.shape, lazy=strip_preview is not None),
              filter=name,variant=variant,normalization=layer['mapping'],
              operator_strength=p.get(name+'_str',100))
    timer=time.perf_counter()
    combined = (base_colour.luminance if isinstance(base_colour, PreparedBase) else
                engine.render(worker,source,params,display,base=base))
    if rgb is not None:
        color_u16 = color if prepared else quantize_u16(color)
        emit('RGB_Color',tuple(color_u16[..., c] for c in range(3)),observed_alpha,
             dict(filter='colour',mode='Color',opacity=1.,opacity_255=255,visible=True))
        if strip_preview is None:
            combined = set_luminosity(color, combined, rgb16=prepared)
        post = display.get('nxt_post')
        if post and (post['intensity'] or post['colour']):
            from .nxt import postprocess
            combined, snapshot = postprocess(combined, source, params, post, workspace_reserved=prepared)
            image = quantize_u16(combined)
            emit('NXT_POST_Normal', tuple(image[..., c] for c in range(3)), observed_alpha,
                 dict(name='NXT Postprocessing', filter='nxt_post', mode='Normal',
                      opacity=1., opacity_255=255, visible=True, normalization=snapshot.report,
                      role='Enhanced RGB snapshot; hide to restore underlying layers'))
            del snapshot
        if strip_preview is not None and display.get('neutral_grade') is not None:
            from .neutral_grade import grade_layers
            tints = grade_layers(combined, rgb, display['neutral_grade'], warmth_background,
                                 valid=valid, colour16=color)
        else:
            tints = colour_layers(combined,warmth=warmth,general_warmth=general_warmth,
                reduce_green_sky=reduce_green_sky,green_reduction=green_reduction,background=warmth_background,valid=valid, neutral_grade=display.get('neutral_grade'), grade_rgb=rgb)
        for name,tint in tints:
            image,mask = tint
            mode = colour_layer_mode(name)
            if mode == 'Linear Light':
                fields = dict(name='Sky grade' if name == 'grade_sky' else 'Corona grade',
                    filter=name,mode=mode,opacity=1.,opacity_255=255,visible=True,
                    mask_file=name.upper()+'_MASK.tif',normalization=display['neutral_grade'])
            elif name == 'warmth':
                fields = dict(name='Warmth - enhanced corona',filter='warmth',mode='Normal',opacity=1.,
                      opacity_255=255,visible=True,mask_file='WARMTH_MASK.tif',amount=warmth,
                      normalization=dict(method='robust sampled sky plane; enhanced contrast and neutral-colour support',
                                         coverage_sigma=[2.5,6.],neutral_sigma=[1.5,3.],native_shape=list(source.shape),
                                         sampling=warmth_background))
            else:
                fields = dict(name='General warmth' if name=='general_warmth' else 'Reduce green sky',
                    filter=name,mode='Normal',opacity=1.,opacity_255=255,visible=True,
                    mask_file=name.upper()+'_MASK.tif',
                    amount=general_warmth if name=='general_warmth' else green_reduction,
                    normalization=dict(method='global RGB warmth' if name=='general_warmth' else
                        'adjustable positive green excess above mean red/blue; supported sky only',
                        sampling=warmth_background if name=='reduce_green_sky' else None))
            emit(name.upper()+'_'+mode.replace(' ', ''),tuple(image[...,c] for c in range(3)),None,fields,mask=mask)
            # set_luminosity allocated this private float64 canvas. All tint
            # planes have already been calculated from its ungraded pixels.
            if strip_preview is None:
                combined = blend_warmth(combined, tint, name, in_place=prepared)
    if display.get('dark_structure', {}).get('amount', 0.):
        from .dark_structure import presentation_dark_structure
        combined = presentation_dark_structure(combined, valid, display)[0]
        dse = quantize_u16(combined)
        planes = (dse,)*3 if dse.ndim == 2 else tuple(dse[..., c] for c in range(3))
        emit('DARK_STRUCTURE_Normal', planes, observed_alpha,
             dict(name='Dark structures (DSE)', filter='dark_structure', mode='Normal',
                  opacity=1., opacity_255=255, visible=True,
                  normalization=display['dark_structure'],
                  role='Enhanced presentation snapshot; hide to restore underlying layers'))
    from .presentation_edges import finish_presentation, EDGE_WIDTH_NATIVE_PX
    edge=engine.edge_alpha(source,params)
    if edge is not None:
        zeros=np.broadcast_to(np.uint16(0), edge.shape)
        emit('EDGE_ANTIALIAS_Normal',(zeros,)*3,edge,
             dict(name='Edge Antialias',filter='edge_antialias',mode='Normal',opacity=1.,opacity_255=255,
                  visible=True,width_native_px=EDGE_WIDTH_NATIVE_PX,
                  role='Display-only lunar/missing boundary fade to opaque black'))
    if prominences is not None:
        from .prominences import composite_prominences
        image, mask, settings = prominences
        if image.shape != (*source.shape, 3) or mask.shape != source.shape:
            raise ValueError('Prominences must match the original canvas')
        emit('PROMINENCES_Normal',tuple(image[..., c] for c in range(3)),None,
             dict(name='Prominences and chromosphere',filter='prominences',mode='Normal',opacity=1.,
                  opacity_255=255,visible=True,mask_file='PROMINENCES_MASK.tif',normalization=settings),
             mask=mask)
    if strip_preview is not None:
        combined, corona = _strip_composite(color, combined, edge, strip_preview, tints, prominences)
    else:
        combined=finish_presentation(combined,edge)
        if combined.ndim==2:
            combined=np.repeat(combined[...,None],3,axis=-1)
        corona=None
        if prominences is not None:
            corona=combined
            combined=composite_prominences(combined,image,mask)
    print(f'[LAYERS: COMPOSITE] Done in {time.perf_counter()-timer:.3f}s')
    return display, params, combined, corona


def _recipe(source, records, params, display, original_path, colour_report, prominences):
    recipe=dict(shape=list(source.shape),layers=records,combined='REFERENCE_COMBINED.tif',
                parameters=recipe_parameters({key: value for key, value in params.items()
                                              if key != 'layer_display'}),
                display=display,source=original_path,
                colour_calibration=colour_report,role='Independent linear-input layers; display composition',
                alpha='Original validity retained separately; editable Edge Antialias adds display-only black fade',
                missing_samples='Numerical files store zero; VALID marks unobserved samples')
    if prominences is not None:
        recipe['corona_combined']='CORONA_COMBINED.tif'
    return recipe


def build_layer_package(worker, source, params, display, original_path, rgb=None, colour_report=None,
                        prominences=None, base_colour=None, warmth=0., warmth_background=None, general_warmth=0., reduce_green_sky=False, green_reduction=.75, *, composite_ready=None, crop=None, color_correction=False,
                        strip_preview=None):
    """Every layer of the export in memory, in Photoshop order, with the recipe of the TIFF route.

    For core.psb_export.export_psb_layers. The rows name the files a TIFF
    package would have; their sha256 is added by the PSB writer (LAYER_SHA256).
    When requested, composite_ready receives the float and RGB16 composites
    before the float canvas is released. For prepared RGB, strip_preview
    instead receives uint8 pixels as the merged RGB16 image is built.
    """
    from .presentation import quantize_u16
    started=time.perf_counter()
    source,valid,rgb=_inputs(source,params,rgb)
    if strip_preview is not None:
        if (not isinstance(base_colour, PreparedRGB) or display.get('mode') != 'ael_presentation'
                or rgb is None or strip_preview.shape != rgb.shape or strip_preview.dtype != np.uint8
                or composite_ready is not None or color_correction or display.get('nxt_post')
                or display.get('dark_structure', {}).get('amount')
                or (display.get('neutral_grade') is None and (warmth or general_warmth or reduce_green_sky))):
            raise ValueError('Strip assembly requires prepared RGB with optional neutral grades and prominences')
    layers=[]
    def keep(name,planes,alpha,fields,mask=None):
        check_cancelled()
        row=dict(order=len(layers)+1,file=f'{len(layers)+1:02d}_{name}.tif',**fields)
        layers.append(PackageLayer(row,planes,alpha,mask))
    display,params,combined,corona=_produce_layers(worker,source,valid,params,display,rgb,colour_report,
                                                   prominences,keep,base_colour,warmth,warmth_background,general_warmth,reduce_green_sky,green_reduction,
                                                   strip_preview)
    recipe=_recipe(source,[layer.record for layer in layers],params,display,original_path,
                   colour_report,prominences)
    merged = combined if strip_preview is not None else quantize_u16(combined)
    if corona is not None and strip_preview is None:
        corona = quantize_u16(corona)
    package=LayerPackage(source.shape,layers,merged,recipe,corona_combined=corona,valid=valid)
    trim = crop and crop.mode == 'full'
    if composite_ready is not None:
        if trim:
            composite_ready(crop.cut(combined), crop.cut(package.combined))
        else:
            composite_ready(combined, package.combined)
    del combined, corona
    if color_correction and (trim or isinstance(base_colour, PreparedRGB)):
        from .color_correction import correction_masks
        # Fit on the whole pre-prominence canvas, before shifting crop geometry.
        guide = package.corona_combined if package.corona_combined is not None else package.combined
        package.correction = correction_masks(guide, package.valid, package.recipe['parameters'])
    if trim:
        _crop_package(package, crop)
    elif crop:
        recipe['export_crop'] = asdict(crop)
    print(f'[LAYERS PACKAGE: IN MEMORY] Done in {time.perf_counter()-started:.3f}s; {len(layers)} layers')
    return package


def _crop_package(package, crop):
    """Slice after presentation, retaining shared grayscale planes and alphas."""
    if package.correction:
        masks, info = package.correction
        package.correction = tuple(crop.cut(m).copy() for m in masks), info
    views = {}
    def plane(a):
        if a is None:
            return None
        if id(a) not in views:
            views[id(a)] = crop.cut(a)
        return views[id(a)]
    for layer in package.layers:
        layer.rgb = tuple(plane(a) for a in layer.rgb)
        layer.alpha = plane(layer.alpha)
        layer.mask = plane(layer.mask)
    package.combined = crop.cut(package.combined)
    package.corona_combined = crop.cut(package.corona_combined)
    package.valid = crop.cut(package.valid)
    package.shape = (crop.height, crop.width)
    crop.recipe(package.recipe)


def _write_layer_tiff(path, planes, alpha, icc):
    """Interleave and deflate bounded RGB(A) strips, in top-to-bottom order."""
    from .parallelism import filter_cpu_budget, map_in_threads
    channels = tuple(planes) if alpha is None else (*planes, alpha)
    height, width = channels[0].shape
    rows = max(1, min(height, 262144 // (width * len(channels) * 2)))
    workers = min(8, filter_cpu_budget())

    def compress(first):
        check_cancelled()
        strip = np.dstack([plane[first:first+rows] for plane in channels])
        return zlib.compress(strip, level=1)

    def strips():
        for start in range(0, height, rows * workers):
            yield from map_in_threads(compress, range(start, min(height, start + rows * workers), rows),
                                      workers=workers)

    tifffile.imwrite(path, strips(), shape=(height, width, len(channels)), dtype=np.uint16,
                     photometric='rgb', extrasamples=None if alpha is None else ['unassalpha'],
                     rowsperstrip=rows, compression='zlib', metadata=None, iccprofile=icc)


def export_layered_package(worker, source, params, display, original_path, destination,
                           rgb=None, colour_report=None, prominences=None, base_colour=None,
                           warmth=0., warmth_background=None, general_warmth=0., reduce_green_sky=False, green_reduction=.75, *, composite_ready=None, crop=None):
    from .layer_export import to_u16, photoshop_loader
    from .color_correction import srgb_profile
    profile=srgb_profile()
    source,valid,rgb=_inputs(source,params,rgb)
    if display.get('mode') != 'ael_presentation':
        # Before the destination checks, as always: a failure here creates no folder.
        from .presentation import psb_presentation_settings
        display = dict(psb_presentation_settings(source, params.get('valid_mask'), rgb=rgb, params=params),
                       nxt_post=display.get('nxt_post'), dark_structure=display.get('dark_structure', {}), **({'neutral_grade': display['neutral_grade']} if 'neutral_grade' in display else {}))
        base_colour = None
    destination=Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.layers-',dir=destination.parent))
    records=[]
    started=time.perf_counter()
    final_crop = crop if crop and crop.mode == 'full' else None
    def write(name,planes,alpha,fields,mask=None):
        check_cancelled()
        timer=time.perf_counter()
        order=len(records)+1
        filename=f'{order:02d}_{name}.tif'
        # Every display layer carries the sRGB profile; the scaled input preview does not.
        icc=None if fields.get('filter')=='linear_reference' else profile
        if final_crop:
            planes = tuple(crop.cut(a) for a in planes)
            alpha, mask = crop.cut(alpha), crop.cut(mask)
        _write_layer_tiff(stage/filename, planes, alpha, icc)
        if mask is not None:
            tifffile.imwrite(stage/fields['mask_file'],mask,compression='zlib',metadata=None)
        records.append(dict(order=order,file=filename,**fields))
        print(f'[LAYER {name}: TIFF WRITE] Done in {time.perf_counter()-timer:.3f}s')
    try:
        display,params,combined,corona=_produce_layers(worker,source,valid,params,display,rgb,colour_report,
                                                       prominences,write,base_colour,warmth,warmth_background,general_warmth,reduce_green_sky,green_reduction)
        timer=time.perf_counter()
        from .statistics_support import statistics_support
        support = statistics_support(source, params, valid)
        if final_crop:
            combined, corona = crop.cut(combined), crop.cut(corona)
            source, valid, support = crop.cut(source), crop.cut(valid), crop.cut(support)
        if corona is not None:
            tifffile.imwrite(stage/'CORONA_COMBINED.tif',to_u16(corona),photometric='rgb',compression='zlib',metadata=None,
                             iccprofile=profile)
        recipe=_recipe(source,records,params,display,original_path,colour_report,prominences)
        if final_crop:
            crop.recipe(recipe)
        elif crop:
            recipe['export_crop'] = asdict(crop)
        combined_file=recipe['combined']
        combined_u16 = to_u16(combined)
        tifffile.imwrite(stage/combined_file,combined_u16,photometric='rgb',compression='zlib',metadata=None,
                         iccprofile=profile)
        if composite_ready is not None:
            composite_ready(combined, combined_u16)
        del combined_u16
        tifffile.imwrite(stage/'SOURCE_float32.tif',zero_missing(source,valid).astype(np.float32),compression='zlib')
        tifffile.imwrite(stage/'VALID.tif',valid.astype(np.uint8)*255,compression='zlib')
        tifffile.imwrite(stage/'STATISTICS_SUPPORT.tif',support.astype(np.uint8)*255,compression='zlib')
        print(f'[LAYERS: COMPOSITE/SOURCE WRITE] Done in {time.perf_counter()-timer:.3f}s')
        for row in records:
            with (stage/row['file']).open('rb') as stream:
                row['sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
        (stage/'recipe.json').write_text(json.dumps(recipe,indent=2),encoding='utf-8')
        background_file='00_BACKGROUND_Normal.tif'
        tifffile.imwrite(stage/background_file,np.zeros((*source.shape,3),np.uint16),
                         photometric='rgb',compression='zlib',metadata=None,iccprofile=profile)
        loader_records=[dict(file=background_file,mode='Normal',opacity_255=255,visible=True),*records]
        (stage/'Load_layers_Photoshop.jsx').write_text(photoshop_loader(loader_records),encoding='utf-8')
        (stage/'Layers.md').write_text('# Independent filter layers\n\nLoad with File > Scripts > Browse > Load_layers_Photoshop.jsx.\n'
            'All filters start from the shared linear working input (including optional background equalization; see recipe parameters). Larson–Sekanina exposes Gain (0–200%); adaptive ACHF and tangential detail have operator-specific gains. Other filters have no Strength control. Opacity controls blending.\n'
            'The base uses the PSB Asinh-10 presentation with automatic scale plus manual EV exposure, regardless of the preview toggle. Main TIFF/JPEG share this presented composition and carry sRGB profiles. The hidden scaled input preview is quantized, not a linear master; use the companion float32 working sources for numerical data.\n'
            'Edge Antialias is an editable display-only black overlay at lunar/missing boundaries.\n'
            'Numerical source files store missing samples as zero; VALID preserves their identity.\n',encoding='utf-8')
        check_cancelled()
        stage.rename(destination)
        print(f'[LAYERS PACKAGE: TOTAL] Done in {time.perf_counter()-started:.3f}s; {len(records)} layers')
        return destination
    except Exception:
        shutil.rmtree(stage)
        raise
