"""Solar-radius opacity masks and Multiply layer contrast. Independent of lunar support and filter caches."""
from functools import lru_cache
import math
import numpy as np
from scipy.interpolate import PchipInterpolator

from .cancellation import check_cancelled


CONTRAST_LAYERS = ('nrgf', 'fnrgf')


def validate_profiles(profiles, *, contrast=False):
    from .layer_engine import ORDER, VARIANTS
    allowed = CONTRAST_LAYERS if contrast else (*ORDER, *VARIANTS)
    if not isinstance(profiles, dict) or set(profiles).difference(allowed):
        raise ValueError('Unknown radial curve layer')
    for record in profiles.values():
        if (not isinstance(record, dict) or set(record) != {'enabled', 'points'}
                or type(record['enabled']) is not bool or not isinstance(record['points'], list)
                or not 2 <= len(record['points']) <= 16):
            raise ValueError('Invalid radial curve')
        last = -1
        for pair in record['points']:
            if (not isinstance(pair, list) or len(pair) != 2 or
                    any(type(v) not in (int, float) or not math.isfinite(v) for v in pair)
                    or not 0 <= pair[0] <= 1000 or pair[0] <= last or not 0 <= pair[1] <= 1):
                raise ValueError('Use increasing radii (0–1000 R) and weights between 0 and 100%')
            last = pair[0]


def active_profile(params, key, field='radial_profiles'):
    record = params.get(field, {}).get(key)
    if record and record['enabled'] and any(p[1] != 1 for p in record['points']):
        return record['points']
    return None


def mask_count(params):
    """Count masks that will be written, excluding inactive filters and bypasses."""
    from .layer_engine import requests
    return sum(active_profile(settings, variant or name) is not None
               for name, variant, settings, _ in requests(params))


def opacity_curve(points):
    """Shared read-only interpolator for the graph, mask preview and image strips."""
    return _spline(tuple(map(tuple, points)))


@lru_cache(maxsize=64)
def _spline(points):
    # PCHIP keeps a common nonzero slope through rising or falling points
    # and levels off at reversals. Constant guard intervals give both ends
    # zero slope and constant extrapolation, even for a two-point curve.
    x, y = np.asarray(points, dtype=float).T
    return PchipInterpolator(np.r_[x[0]-1, x, x[-1]+1], np.r_[y[0], y, y[-1]])


def mask_rows(params, points, width, start, stop, *, left=0):
    """Return uint16 weights for [start, stop) at native pixel centers."""
    sx, sy, radius = params['sx'], params['sy'], params['sr']
    if radius <= 0 or not all(map(math.isfinite, (sx, sy, radius))):
        raise ValueError('A radial curve requires a positive radius and finite center')
    ratio = params.get('radial_axis_ratio', 1.)
    x = (np.arange(left, left + width) - sx) / (radius * ratio)
    y = (np.arange(start, stop) - sy) * ratio / radius
    distance = np.hypot(y[:, None], x)
    weights = opacity_curve(points)(distance)
    np.clip(weights, 0., 1., out=weights)
    return np.rint(weights*65535).astype(np.uint16)


def layer_mask(params, key, shape, *, lazy=False):
    points = active_profile(params, key)
    if points is None:
        return None
    return _plane(params, points, shape, lazy)


def contrast_plane(params, key, image):
    """Read an encoded Multiply layer in strips, leaving the cached uint16 pixels intact."""
    points = active_profile(params, key, 'radial_contrast')
    if not points or key not in CONTRAST_LAYERS:
        return image
    # Global Multiply strength maps mid-gray toward white.
    pivot = 1 - float(params.get(key + '_str', 100))/200
    return _plane(params, points, image.shape, True, image, pivot)


def _plane(params, points, shape, lazy, image=None, pivot=None):
    from .psb_stream import RowPlane
    geometry = {k: params[k] for k in ('sx', 'sy', 'sr', 'radial_axis_ratio') if k in params}
    points = tuple(map(tuple, points))

    def read(first, last, left, width):
        result = np.empty((last - first, width), np.uint16)
        block = max(1, (65536 if lazy else 262144) // width)
        for start in range(first, last, block):
            check_cancelled()
            stop = min(start + block, last)
            values = mask_rows(geometry, points, width, start, stop, left=left)
            if image is not None:
                pixels = image[start:stop, left:left+width]
                if isinstance(pixels, RowPlane):
                    pixels = pixels[:]
                samples = pixels / 65535.
                samples -= pivot
                samples *= values / 65535.
                samples += pivot
                samples *= 65535.
                np.rint(samples, out=samples)
                result[start-first:stop-first] = samples
                del samples, pixels
            else:
                result[start-first:stop-first] = values
        return result

    return RowPlane(shape, read) if lazy else read(0, shape[0], 0, shape[1])
