"""One-sided fade at an inner layer cutoff. Never alter validity or statistics."""
import math

import cv2
import numpy as np

from .cancellation import check_cancelled
from .psb_stream import RowPlane


def _window(shape, params):
    width = params.get('limb_width_px', 0)
    # A second fade outside the protected emission core fails AEL Gate L.
    if not width or not params.get('limb') or params.get('inner_limit'):
        return None
    if not 0 < width <= 2.5:
        raise ValueError('Lunar transition must be between 0 and 2.5 native pixels')
    if width <= .5:  # First supported centre is at least half a pixel away.
        return None
    width *= params.get('nrgf_scale', 1.)
    cx, cy, a, b, _ = params['limb']['axes']
    x, y = round(cx), round(cy)
    h, w = shape
    if not (0 <= x < w and 0 <= y < h):
        return None
    pad = math.ceil(max(a, b)*1.2 + width) + 3
    return (slice(max(0, y-pad), min(h, y+pad+1)),
            slice(max(0, x-pad), min(w, x+pad+1)), width)


def _applies(name, params):
    return name in ('nrgf', 'fnrgf', 'mgn', 'rhef') or (
        name == 'wow' and params.get('wow_mode') == 'ael_bilateral')


def _adaptive_window(shape, p):
    width = p.get('fnrgf_fade', 0.)
    if not (p.get('fnrgf_adaptive_fade') and p.get('fnrgf_enabled')
            and p.get('fnrgf_mode') == 'continuous' and width > 0 and p.get('limb')):
        return None
    cx, cy, a, b, _ = p['limb']['axes']
    # Include both the complete gap search and the wider solar onset.
    gap = 1.2*max(a, b) + 4
    outer = p['fnrgf_rad']/10*p['sr'] + math.sqrt(2)*width
    def span(n, moon, sun):
        return slice(max(0, math.floor(min(moon-gap, sun-outer))),
                     min(n, math.ceil(max(moon+gap, sun+outer))+1))
    return span(shape[0], cy, p['sy']), span(shape[1], cx, p['sx'])


def protection_bytes(shape, params):
    window = _window(shape, params)
    size = 0
    if window:
        rows, cols, _ = window
        # Distance transform, staged reads, arithmetic and up to five alpha patches.
        size = (rows.stop-rows.start)*(cols.stop-cols.start)*48
    adaptive = _adaptive_window(shape, params)
    if adaptive:
        h, w = (s.stop-s.start for s in adaptive)
        size += h*w*48 + min(h, 64)*w*128
    return size


def fnrgf_limb_mask(radii, params):
    r = radii/params['sr']
    return 1-float(params['fnrgf_apply_mask'])/100*np.clip(1-np.abs(r-1)/.05,0,1)


def _smoothstep(t):
    np.clip(t, 0, 1, out=t)
    return t*t*(3-2*t)


def _adaptive_alpha(source, p, alpha, image, memory, window):
    """Adapt Multiply alpha16 to encoded FNRGF brightness and lunar distance in pixels."""
    from .eclipse_geometry import lunar_region
    from .layer_export import to_u16

    check_cancelled()
    rows, cols = window
    valid = np.isfinite(source[window])
    if p.get('valid_mask') is not None:
        valid &= p['valid_mask'][window]
    cx, cy, *axes = p['limb']['axes']
    limb = dict(p['limb'], axes=[cx-cols.start, cy-rows.start, *axes])
    region = lunar_region(valid, dict(limb=limb))
    if region is None:
        return alpha
    sl, inside = region
    valid.fill(True)
    valid[sl] = ~inside
    check_cancelled()
    distance = cv2.distanceTransform(valid.view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    width = p['fnrgf_fade']
    inner = p['fnrgf_rad']/10*p['sr']
    outer = p.get('fnrgf_rmax', 30)/10*p['sr']
    patch = np.empty(valid.shape, np.uint16)
    for first in range(rows.start, rows.stop, 64):
        check_cancelled()
        last = min(first+64, rows.stop)
        strip = slice(first-rows.start, last-rows.start)
        y, x = np.ogrid[first:last, cols]
        r = np.hypot(x-p['sx'], y-p['sy'])
        old = alpha[first:last, cols][:]
        code = image[first:last, cols][:]/65535.
        narrow = _smoothstep((r-inner)/width)
        broad = _smoothstep((r-inner)/(width*math.sqrt(2)))
        recovery = _smoothstep((distance[strip].astype(float)-.5)/(width/3))
        weight = broad + np.minimum(.5, 1-2*code)*(narrow-broad)*recovery
        np.minimum(weight, _smoothstep((outer-r)/width), out=weight)
        if p.get('fnrgf_apply_mask'):
            weight *= fnrgf_limb_mask(r, p)
        # Keep the original support even when the first samples round to zero.
        patch[strip] = np.where(old, np.maximum(1, to_u16(weight)), 0)
    return _patched(alpha, patch, rows, cols, memory)


def protected_alpha(source, params, name, alpha, memory, image=None):
    """Wrap immutable alpha16 with a native local patch, also for staged PSBs."""
    if not _applies(name, params):
        return alpha
    if name == 'fnrgf' and (adaptive := _adaptive_window(source.shape, params)):
        alpha = _adaptive_alpha(source, params, alpha, image, memory, adaptive)
    window = _window(source.shape, params)
    if not window:
        return alpha
    check_cancelled()
    rows, cols, width = window
    x, y = map(round, params['limb']['axes'][:2])
    seed = x-cols.start, y-rows.start
    local = alpha[rows, cols][:]
    if local[seed[1], seed[0]]:
        return alpha
    # Only observed pixels in the lunar-connected zero response seed a ramp.
    # No attenuation for a supported pixel just because its neighbour is missing.
    excluded = (local == 0).astype(np.uint8)
    cv2.floodFill(excluded, None, seed, 2, flags=8)
    seeds = (excluded == 2) & np.isfinite(source[rows, cols])
    if params.get('valid_mask') is not None:
        seeds &= params['valid_mask'][rows, cols]
    if not seeds.any():
        return alpha
    # Never truncate a distant solar cutoff or introduce a rectangular seam.
    margin = math.ceil(width)+1
    if ((rows.start and seeds[:margin].any()) or
            (cols.start and seeds[:, :margin].any()) or
            (rows.stop < len(source) and seeds[-margin:].any()) or
            (cols.stop < source.shape[1] and seeds[:, -margin:].any())):
        return alpha
    check_cancelled()
    t = cv2.distanceTransform((~seeds).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    if params.get('nrgf_scale', 1.) < 1:
        # Average over a preview pixel so a subpixel transition stays visible.
        def loss(d):
            u = np.clip(d/width, 0, 1)
            return u - u**3*(1-.5*u)
        weight = 1 - width*(loss(t)-loss(t-1))
    else:
        t -= .5
        t /= width
        np.clip(t, 0, 1, out=t)
        weight = t*t*(3-2*t)
    patch = np.rint(local*weight).astype(np.uint16)
    return _patched(alpha, patch, rows, cols, memory)


def _patched(alpha, patch, rows, cols, memory):
    check_cancelled()
    memory.track(patch)

    def read(first, last, left, count):
        check_cancelled()
        result = alpha[first:last, left:left+count][:]
        top, bottom = max(first, rows.start), min(last, rows.stop)
        x0, x1 = max(left, cols.start), min(left+count, cols.stop)
        if top < bottom and x0 < x1:
            if not isinstance(alpha, RowPlane):
                result = result.copy()
            result[top-first:bottom-first, x0-left:x1-left] = patch[
                top-rows.start:bottom-rows.start, x0-cols.start:x1-cols.start]
        return result

    return RowPlane(alpha.shape, read)
