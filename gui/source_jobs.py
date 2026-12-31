"""Source crop geometry, worker preparation and reduced rendering."""
from dataclasses import asdict

import cv2
import numpy as np

from core.background import default_sky_grid, equalize_background, minimum_sky_samples, sample_allowed, sample_grid
from core.cancellation import cancellation_scope, check_cancelled
from core.colour import set_luminosity
from core.diagnostics import log
from core.eclipse_geometry import scaled_boundary
from core.filters import NumericalFilters
from core.layer_engine import LayerEngine
from core.memory import IMAGE_MEMORY
from core.pipeline import prepare_parameters
from .background_tasks import prepare_source, render_snapshot


def projected_geometry(job, crop):
    """Check both centers in native crop pixels without sampling the image."""
    old = job['previous']
    center = crop.shift(old, job['background'][0])
    boundary = dict(job['boundary'], axes=crop.shift(old, job['boundary']['axes']))
    for x, y, *_ in (center, boundary['axes']):
        if not (0 <= round(x) < crop.width and 0 <= round(y) < crop.height):
            raise ValueError('Include both solar and lunar centers. Try Center on Sun or enlarge the crop. '
                             'For off-center details, use Crop for export.')
    return center, boundary


def source_samples(job):
    """Reassemble ordered manual positions on the original canvas once per edit."""
    if 'source_samples' in job:
        return job['source_samples']
    old = job['previous']
    geometry, radius, grid, points, _, _ = job['background']
    hidden = job.get('project', {}).get('hidden_background_samples', ())
    if not hidden and (points is None or (len(points) <= grid**2 and
                       list(map(tuple, points)) == sample_grid(old.shape, geometry, radius, grid))):
        return None
    positions = [(x + old.x, y + old.y) for x, y in points
                 if 0 <= x < old.width and 0 <= y < old.height]
    for index, x, y in hidden:
        positions.insert(index, (x, y))
    return np.asarray(list(dict.fromkeys(positions)), dtype=np.int64).reshape(-1, 2)


def projected_layout(job, crop):
    """Project native sample positions for the editor and workers without reading pixels."""
    center, boundary = projected_geometry(job, crop)
    _, radius, grid, _, enabled, degree = job['background']
    samples = source_samples(job)
    removed = 0
    if samples is None:
        if grid == default_sky_grid(not job['previous'].entire):
            grid = default_sky_grid(not crop.entire)
        points = sample_grid(crop.shape, center, radius, grid)
    else:
        # Up to 5,000 edited points can move on every drag event.
        shifted = samples - (crop.x, crop.y)
        keep = sample_allowed(shifted.T, crop.shape, center, radius)
        points = list(map(tuple, shifted[keep].tolist()))
        removed = len(shifted)-len(points)
    return center, boundary, (center, radius, grid, points, enabled, degree), removed


def validate_sample_fit(job, fit, removed):
    """Keep the proposed positions available for inspection when too few fit."""
    _, _, _, points, enabled, degree = fit
    if enabled and not job['linear']:
        raise ValueError('Background equalization requires linear input')
    # Neutral grading fits a plane and can retry a sparse automatic grid at
    # higher density. Only enforce its manual minimum when the crop drops points.
    if enabled or (removed and job['display'].get('neutral_grade') is not None):
        minimum = minimum_sky_samples(degree if enabled else 1)
        if len(points) < minimum:
            kind = 'grid' if source_samples(job) is None else 'manual'
            raise ValueError(f'Only {len(points)} {kind} sky samples fit. At least {minimum} required. '
                             'Enlarge the crop or adjust Background Gradient samples.')


def projected_inputs(job, crop):
    layout = projected_layout(job, crop)
    validate_sample_fit(job, layout[2], layout[3])
    return layout


def prepare_edit(original, crop, detect, job, cancel):
    """Prepare a replacement without mutating the current GUI or its arrays."""
    with cancellation_scope(cancel):
        if 'source_samples' not in job:
            job = dict(job, source_samples=source_samples(job))
        center, boundary, fit, removed = projected_inputs(job, crop)
        project = job['project']
        base = prepare_source(original, crop, center, detect)
        model = base['model']
        limb = project['limb']
        if boundary['mode'] in ('ellipse', 'contour') and not model['fit']:
            raise ValueError('Include the complete measured lunar boundary or choose a circular boundary.')
        if limb['mode'] in ('auto', 'ellipse', 'contour', 'circle'):
            if limb['mode'] != 'circle' and model['fit']:
                axes = model['fit']['ellipse']
                mode = 'ellipse' if limb['mode'] == 'ellipse' else 'contour'
            else:
                x, y, r = model['reference']
                axes, mode = [x, y, r, r, 0.], 'circle'
            boundary = dict(boundary, axes=axes, mode=mode)
        check_cancelled()
        with IMAGE_MEMORY.reserve('Source crop preparation', crop.width*crop.height*(32 if fit[4] else 1)):
            prepared = equalize_background(base, *fit)
        IMAGE_MEMORY.track(prepared['full'], prepared['rgb'], prepared['preview'])
        if job['nxt']:
            from core.inner_limit import InnerLimit
            from core.nxt import prepare
            protection = InnerLimit(base['rgb'], boundary, center[2]) if limb.get('protect') else None
            prepared = prepare(prepared, *job['nxt'], boundary, protection, cancel)
            IMAGE_MEMORY.track(prepared['full'], prepared['rgb'], prepared['preview'])
        old = job['previous']
        project['geometry'] = {k: str(v) for k, v in zip('xyr', center)}
        project['controls']['sl_background_grid']['value'] = fit[2]
        project['limb'] = dict(limb, axes=crop.shift(old, limb['axes']), model=model)
        project['background_samples'] = [list(p) for p in prepared['points']]
        project['source_crop'] = asdict(crop)
        notes = []
        project.pop('hidden_background_samples', None)
        if removed:
            # Keep only positions excluded by framing. A pixel rejected by
            # the background fit is not a hidden sample.
            active = set(fit[3])
            project['hidden_background_samples'] = [
                [i, x, y] for i, (x, y) in enumerate(job['source_samples'].tolist())
                if (x-crop.x, y-crop.y) not in active
            ]
            notes.append(f'{removed} manual sky samples retained outside the active sample set')
        frame = old.export_frame(project)
        if frame:
            project.pop('export_crop', None)
            project.pop('paused_export_crop', None)
            export = crop.local_export(frame)
            if export:
                project['export_crop'] = asdict(export)
            else:
                project['paused_export_crop'] = asdict(frame)
                notes.append('Export crop paused. Export uses the full working image.')
        log('IMAGE', 'Source crop prepared. Invalidating previous filter and presentation caches.')
        return dict(base, prepared=prepared, crop_notes=notes)


PREVIEW_LIMIT = 1500
DRAFT_LIMIT = 640


def preview_size(crop, limit):
    scale = min(1., limit/max(crop.shape))
    return max(1, int(crop.width*scale)), max(1, int(crop.height*scale))


def render_proposal(original, crop, job, cancel):
    """Never invoke external NXT or allocate native filter canvases while dragging."""
    with cancellation_scope(cancel):
        geometry, boundary, fit, _ = projected_inputs(job, crop)
        mono, rgb, coverage = original.inputs(crop)
        reference_size = preview_size(crop, PREVIEW_LIMIT)
        size = preview_size(crop, job.get('preview_limit', PREVIEW_LIMIT))
        log('IMAGE', f'Filtered crop preview {size[0]} × {size[1]} | Native area {crop.rect.bounds}')
        shape = size[::-1]
        sy, sx = shape[0]/crop.height, shape[1]/crop.width

        def local(point):
            return [(point[0]+.5)*sx-.5, (point[1]+.5)*sy-.5]

        with IMAGE_MEMORY.reserve('Source crop preview preparation', size[0]*size[1]*72):
            # Area interpolation propagates missing observations, including
            # fractional coverage. Inputs are strided views of the original.
            source = cv2.resize(mono, size, interpolation=cv2.INTER_AREA)
            raw_rgb = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA) if rgb is not None else None
            if not np.isfinite(source).any():
                raise ValueError('The selected area has no usable pixels.')
            center = (*local(geometry), geometry[2]*np.sqrt(sx*sy))
            points = [tuple(round(x) for x in local(p)) for p in fit[3]]
            background = dict(geometry=center, radius=fit[1], grid=fit[2], points=points)
            base = dict(full=source, rgb=raw_rgb, preview=source)
            prepared = equalize_background(base, center, fit[1], fit[2], points, fit[4], fit[5])
            source, rgb = prepared['full'], prepared['rgb']
            display = dict(job['display'], normalization_range=list(prepared['display_bounds']))
            display.pop('nxt_post', None)
            if 'neutral_grade' in display and 'rgb_offsets' in display['neutral_grade']:
                grade = display['neutral_grade']
                display['neutral_grade'] = dict(grade, rgb_offsets=[
                    value*(sx if i%2 == 0 else sy) for i, value in enumerate(grade['rgb_offsets'])])
            raw = dict(job['params'], sx=geometry[0], sy=geometry[1], sr=geometry[2],
                       background_extraction=prepared['report'])
            params = prepare_parameters(raw, crop.shape, reference_size[::-1], shape)
            params['limb'] = scaled_boundary(boundary, crop.shape, shape)
            if coverage is not None and boundary.get('coverage'):
                params['statistics_mask'] = cv2.resize(coverage.view(np.uint8), size,
                                                      interpolation=cv2.INTER_AREA).view(bool)
            params['valid_mask'] = np.isfinite(source)
            if job['project']['limb'].get('protect') and job['linear']:
                from core.inner_limit import InnerLimit
                protection = InnerLimit(raw_rgb if raw_rgb is not None else base['full'],
                                        params['limb'], center[2])
                params.update(_inner_limit=protection, inner_limit=protection.signature)
            IMAGE_MEMORY.track(source, rgb, raw_rgb, params['valid_mask'], params.get('statistics_mask'))
        check_cancelled()
        engine = LayerEngine(IMAGE_MEMORY)
        worker = NumericalFilters()
        worker.layer_engine = engine
        engine.prepare(worker, source, params)
        check_cancelled()
        request = dict(job['presentation'], source=source, source_identity=source, rgb=rgb,
                       original_rgb=raw_rgb, params=params, psb_params=params, worker=worker,
                       engine=engine, display=display, native=False, has_layers=True,
                       fallback=source, colour_cache=None, preview_cache=None,
                       set_luminosity=set_luminosity, warmth_background=background)
        result = render_snapshot(request)
        if result[-1]:
            log('WARNING', f'Crop preview without neutral grade: {result[-1]}')
        return result[1]
