"""Sampled display RGB split into sky and coronal excess for separate grades."""

import numpy as np

from .background import fit_background, sample_grid
from .cancellation import check_cancelled
from .parallelism import map_in_threads, memory_bounded_workers
from .presentation import quantize_u16, row_strips

_LUMA = np.array([.2126, .7152, .0722], np.float32)


def _gain(reference, temperature, *, golden_sky=False):
    reference = np.asarray(reference, np.float32)
    if np.min(reference) <= max(0., float(np.max(reference))*1e-4):
        raise ValueError('The sampled color is too dark to balance reliably')
    # Keep the cool end of the slider and give warm sky a stronger yellow component.
    direction = (.31, .09, -.74) if golden_sky and temperature > 0 else (.35, 0., -.45)
    return (reference[1] / reference) * np.exp(np.float32(temperature) * np.array(direction, np.float32))


def _tint(rgb, gain):
    shifted = rgb * gain
    luminance = shifted @ _LUMA
    scale = np.divide(rgb @ _LUMA, luminance, out=np.ones_like(luminance), where=luminance > 0)
    return shifted * scale[..., None]


def _limit_highlights(block, sky_delta, corona_delta):
    """Compress only out-of-gamut highlights toward grey at the intended luminance.

    The sky is composited first. Store the residual in the corona layer so that
    clipping an individual channel cannot darken an aligned red prominence.
    """
    target = block + sky_delta + corona_delta
    peak = np.maximum.reduce(target, axis=-1)
    bright = peak > 1
    if not bright.any():
        return
    values = target[bright]
    grey = np.clip(values @ _LUMA, 0, 1)
    saturation = (1-grey)/(peak[bright]-grey)
    bounded = grey[:, None] + saturation[:, None]*(values-grey[:, None])
    corona_delta[bright] = bounded - np.clip(block[bright]+sky_delta[bright], 0, 1)


def grade_layers(rgb, guide_rgb, grade, background, *, native_shape=None, valid=None, colour16=None):
    """Return two signed RGB16 deltas and their shared uint16 observed mask.

    Sample coordinates are native pixels. The fit and neutral reference use the
    ungraded RGB guide, before the presentation curve distorts channel ratios.
    Component luminances are then scaled to the enhanced display luminance.
    Grade level multiplies the sky component only. With colour16, rgb holds
    the composed mono luminance and Color blending is deferred to each strip.
    """
    if background is None or background.get('points') is None:
        raise ValueError('Generate or restore Background Gradient sky samples first')
    corona_temperature, sky_temperature, sky_level = (
        float(grade[key]) for key in ('corona_temperature', 'sky_temperature', 'sky_level'))
    if not (-1 <= corona_temperature <= 1 and -1 <= sky_temperature <= 1 and .6 <= sky_level <= 1.4):
        raise ValueError('Neutral grade values are outside the slider ranges')
    display = np.asarray(rgb)
    a = np.array(guide_rgb, dtype=np.float32, copy=True)
    if colour16 is None:
        if a.shape != display.shape:
            raise ValueError('Neutral grade requires matching source and display RGB')
        observed = np.isfinite(display).all(axis=-1)
    elif a.shape == colour16.shape and a.shape[:2] == display.shape:
        observed = np.isfinite(display)
    else:
        raise ValueError('Neutral grade requires matching source and display RGB')
    observed &= np.isfinite(a).all(axis=-1)
    if valid is not None:
        observed &= valid
    np.maximum(a, 0., out=a)
    a[~observed] = np.nan
    h, w = a.shape[:2]
    nh, nw = native_shape if native_shape is not None else (h, w)
    sx, sy = w / nw, h / nh
    if 'rgb_offsets' in grade:
        from .corona_colour import align_channels
        align_channels(a, grade['rgb_offsets'], sx, sy, protect_edge=grade.get('rgb_protect_edge', False))
    native_geometry = background['geometry']
    exclusion = background['radius']
    grid = background['grid']
    cx, cy, radius = native_geometry
    cx, cy = (cx + .5) * sx - .5, (cy + .5) * sy - .5
    radius *= np.sqrt(sx * sy)
    patch_half = max(1, round(max(2, min(32, min(nh,nw)//200))*min(sx,sy)))

    def fit_samples(native_points):
        if not native_points:
            raise ValueError('No sky samples fit outside the exclusion radius. Reduce it in Background Gradient.')
        points = list(dict.fromkeys((round((x+.5)*sx-.5), round((y+.5)*sy-.5))
                                    for x,y in native_points))
        return fit_background(a, (cx, cy, radius), exclusion, grid, points,
                              patch_half=patch_half)[1]

    native_points = [tuple(point) for point in background['points']]
    try:
        fit = fit_samples(native_points)
    except ValueError:
        if grid >= 25 or native_points != sample_grid((nh,nw), native_geometry, exclusion, grid):
            raise
        # A sparse regular grid can lose most of its patches to robust rejection.
        fit = fit_samples(sample_grid((nh,nw), native_geometry, exclusion, 25))
    coefficients = np.asarray(fit['coefficients'], dtype=np.float32)
    sky_gain = _gain(np.asarray(fit['reference_basis']) @ coefficients, sky_temperature, golden_sky=True)
    xx = np.arange(w, dtype=np.float32)
    x_term = coefficients[0] + (2*(xx+.5)/w-1)[:, None] * coefficients[1]

    def sky_rows(first, last, columns=slice(None)):
        y = np.arange(first, last, dtype=np.float32)
        plane = x_term[None, columns, :] + (2*(y+.5)/h-1)[:, None, None] * coefficients[2]
        return np.minimum(np.maximum(plane, 0.), np.maximum(a[first:last, columns], 0.))

    if 'atmospheric_gradient' in grade:
        from .corona_colour import balance_corona
        balance_corona(a, sky_rows, cx, cy, radius, grade['atmospheric_gradient'])

    first = max(0, int(np.floor(cy - 1.6*radius)))
    last = min(h, int(np.ceil(cy + 1.6*radius)) + 1)
    if last <= first:
        raise ValueError('The corona reference annulus is outside the image')
    # Keep only observed annulus samples. A native display can be many times
    # wider than the reference ring, especially with a wide-field telescope.
    columns = slice(max(0, int(np.floor(cx - 1.6*radius))),
                    max(0, min(w, int(np.ceil(cx + 1.6*radius)) + 1)))
    samples = []
    for start in range(first, last, 64):
        check_cancelled()
        end = min(start + 64, last)
        rr = np.hypot(xx[None, columns]-cx, np.arange(start, end)[:, None]-cy)
        ring = observed[start:end, columns] & (rr >= 1.05*radius) & (rr < 1.6*radius)
        if ring.any():
            samples.append((a[start:end, columns] - sky_rows(start, end, columns))[ring])
    if sum(map(len, samples)) < 32:
        raise ValueError('The corona reference annulus needs at least 32 observed samples')
    selected = np.concatenate(samples)
    del samples, rr, ring
    reference = np.median(selected, axis=0, overwrite_input=True)
    del selected
    corona_gain = _gain(reference, corona_temperature)

    corrected = any(grade.get('rgb_offsets', ())) or grade.get('atmospheric_gradient', {}).get('strength', 0)
    sky_layer = np.empty(a.shape, np.uint16)
    corona_layer = np.empty_like(sky_layer)
    alpha = np.empty((h, w), np.uint16)
    def grade_strip(bounds):
        first, last = bounds
        check_cancelled()
        sky = sky_rows(first,last)
        corona = a[first:last]-sky
        block = display[first:last]
        if colour16 is not None:
            from .colour import set_luminosity
            block = set_luminosity(colour16[first:last], block, rgb16=True)
        block = np.asarray(block, dtype=np.float32)
        source_luma = a[first:last] @ _LUMA
        factor = np.divide(block @ _LUMA, source_luma, out=np.zeros_like(source_luma), where=source_luma > 0)
        sky_fraction = np.divide(sky @ _LUMA, source_luma,
                                 out=np.zeros_like(source_luma), where=source_luma > 0)
        sky_delta = (_tint(sky, sky_gain)*sky_level)*factor[...,None] - block*sky_fraction[...,None]
        corona_delta = _tint(corona, corona_gain)*factor[...,None] - block*(1-sky_fraction[...,None])
        if corrected:
            _limit_highlights(block, sky_delta, corona_delta)
        # Solar annuli estimate the reference colour only. Grade all observed
        # light, including pixels recovered inside the solar reference circle.
        mask = observed[first:last] & (source_luma > 0)
        sky_layer[first:last] = quantize_u16(.5 + .5*np.where(mask[...,None], sky_delta, 0.))
        corona_layer[first:last] = quantize_u16(.5 + .5*np.where(mask[...,None], corona_delta, 0.))
        alpha[first:last] = mask.astype(np.uint16)*65535
    # Keep the original 256-row working set across all simultaneous strips.
    rows = 64 if colour16 is None else min(64, max(1, h // 64))
    workers = min(4, memory_bounded_workers(192 * rows * w))
    map_in_threads(grade_strip, row_strips(h, rows), workers)
    return [('grade_sky', (sky_layer, alpha)), ('grade_corona', (corona_layer, alpha))]
