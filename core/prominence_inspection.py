"""Small display proofs from a single presentation job. Coordinates are native pixel centres."""
import numpy as np
from scipy.ndimage import minimum_filter, uniform_filter1d

from .cancellation import check_cancelled
from .eclipse_geometry import limb_reference
from .prominences import _render_rgb, composite_prominences


def _render(sample, settings, natural, saturation):
    block = np.maximum(sample, 0., dtype=np.float64)
    block[~np.isfinite(block).all(axis=-1)] = 0.
    return _render_rgb(block, block.max(axis=-1), settings['reference'], settings['exposure_ev'],
                       saturation, settings['contrast'], natural, settings.get('blue_gain', 1.),
                       settings.get('fine_tones', False))


def saturation_colours(rgb, mask, settings):
    """Median of selected source colours at five slider positions, before blending."""
    stride = max(1, int(np.ceil(max(mask.shape)/512)))
    small = mask[::stride, ::stride]
    values = rgb[::stride, ::stride][small >= 32768]
    if not values.size:
        y, x = np.unravel_index(mask.argmax(), mask.shape)
        if not mask[y, x]:
            return []
        values = rgb[y:y+1, x]
    values = values[::max(1, len(values)//512)]
    return [np.rint(np.median(_render(values, settings, settings.get('natural', False), s),
                              axis=0)/257).astype(int).tolist() for s in np.linspace(0, 1, 5)]


def _limb_path(params, contour):
    """Equal fitted arc steps clockwise from image right, with outward unit normals."""
    cx, cy, radius = limb_reference(params)
    limb = params.get('limb') or {}
    a, b, angle = limb.get('axes', (cx, cy, radius, radius, 0.))[2:]
    c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    start = np.arctan2(-a*s, b*c)
    # Integrate the fitted ellipse, so a noisy contour cannot stretch one sector.
    t = np.linspace(start, start+2*np.pi, 8193)
    arc = np.r_[0., np.cumsum(np.hypot(a*np.diff(np.cos(t)), b*np.diff(np.sin(t))))]
    width = int(np.clip(4*round(arc[-1]/4), 360, 3072))
    t = np.interp(np.arange(width)*(arc[-1]/width), arc, t)
    u, v = np.cos(t), np.sin(t)
    x, y = a*u*c-b*v*s, a*u*s+b*v*c
    nx, ny = b*u*c-a*v*s, b*u*s+a*v*c
    norm = np.hypot(nx, ny)
    if limb.get('mode') == 'contour' and contour is not None and len(contour):
        dx, dy = np.asarray(contour).T - np.array([[cx], [cy]])
        r = np.interp(np.arctan2(y, x), np.arctan2(dy, dx), np.hypot(dx, dy), period=2*np.pi)
        scale = r/np.hypot(x, y)
        x, y = x*scale, y*scale
    return cx+x, cy+y, nx/norm, ny/norm


def _ribbon(params, contour):
    x, y, nx, ny = _limb_path(params, contour)
    # Sky above, lunar side below. Keep one native pixel per normal step.
    distance = np.arange(67, -13, -1)[:, None]
    return np.rint(x+distance*nx).astype('i4'), np.rint(y+distance*ny).astype('i4')


def _candidates(selection):
    """Rank angular neighbourhoods by red support. Do not reuse the same arc."""
    weight = selection.astype(float)/65535.
    depth = weight.sum(axis=0)
    width = len(depth)
    mass = uniform_filter1d(depth, max(3, width//75), mode='wrap')
    available = depth > .25
    result = []
    for role in range(3):
        if role == 0:
            score = mass
        elif role == 1:
            score = np.where((depth >= 3) & (depth < largest), mass, 0.)
        else:
            score = np.where((depth <= 3) & (weight[59:75].max(axis=0) > .25), mass, 0.)
        score = np.where(available, score, 0.)
        column = int(score.argmax())
        if role == 0:
            largest = depth[column]
        if score[column] <= 0:
            result.append(None)
            continue
        cumulative = weight[:, column].cumsum()
        row = np.searchsorted(cumulative, cumulative[-1]/2)
        result.append((row, column))
        delta = abs(np.arange(width)-column)
        available &= np.minimum(delta, width-delta) > width//18
    return result


def inspect(rgb, base, params, settings, layer, masks, pins, contour=None, support=None, path=None):
    """Build RGB8 corona, Original, Natural and diagnostic views without a second RGB canvas."""
    h, w = rgb.shape[:2]
    natural = settings.get('natural', False)
    active, alternate = masks

    def sample(x, y):
        inside = (x >= 0) & (x < w) & (y >= 0) & (y < h)
        ix, iy = np.clip(x, 0, w-1), np.clip(y, 0, h-1)
        alpha = np.where(inside, active[iy, ix], np.uint16(0))
        views = np.empty((4, *x.shape, 3), np.uint8)
        border = (alpha > 0) & (minimum_filter(alpha, 3) == 0)
        for start in range(0, len(x), 12):
            check_cancelled()
            rows = slice(start, start+12)
            u, v = ix[rows], iy[rows]
            source = rgb[v, u]
            valid = inside[rows] & np.isfinite(source).all(axis=-1)
            background = base[((v+.5)*len(base)/h).astype(int),
                              ((u+.5)*base.shape[1]/w).astype(int)]
            if background.ndim == 2:
                background = np.broadcast_to(background[..., None], source.shape)
            other = _render(source, settings, not natural, settings['saturation'])
            current = composite_prominences(background, layer[v, u], alpha[rows])
            opposite = composite_prominences(background, other, alternate[v, u])
            for index, values in ((0, background), (1+natural, current), (2-natural, opposite)):
                views[index, rows] = np.clip(values*255., 0, 255).astype('u1')
                views[index, rows][~valid] = 0
            diag = views[3, rows]
            diag[:] = views[1+natural, rows]//2
            diag[..., 1] += (alpha[rows]//512).astype('u1')
            diag[border[rows]] = (0, 240, 255)
            if support is not None:
                # The moving-limb exclusion often spans most of the selected emission.
                limited = ~support[v, u]
                hatch = (u+v) % 5 == 0
                diag[limited & ((alpha[rows] == 0) | hatch)] = (241, 161, 41)
            diag[(current >= 1.).any(axis=-1)] = (255, 40, 35)
            diag[~valid] = (87, 62, 125)
        return views, alpha

    # Older nested-gap projects can retain circular processing. Only move the strip.
    fit = params.get('geometry_native', {}).get('fit')
    if path and fit:
        params = dict(params, limb=dict(mode=path, axes=fit['ellipse']))
    x, y = _ribbon(params, contour)
    strip, alpha = sample(x, y)
    centres, crops = [], []
    for pin, candidate in zip(pins, _candidates(alpha)):
        if pin is None and candidate is not None:
            pin = (int(x[candidate]), int(y[candidate]))
        centres.append(pin)
        crop = None
        if pin is not None:
            dy, dx = np.mgrid[-96:96, -112:112]
            crop, _ = sample(dx+pin[0], dy+pin[1])
        crops.append(crop)
    return dict(views=[*crops, strip], centres=centres, coordinates=(x, y), natural=natural,
                fine_tones=settings.get('fine_tones', False),
                native=base.shape[:2] == (h, w), shape=(h, w), support=support is not None)
