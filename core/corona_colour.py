"""Optional corrections to the private linear RGB guide used by Neutral color grade."""
import numpy as np
from scipy.ndimage import shift

from .cancellation import check_cancelled


def align_channels(guide, offsets, sx, sy, *, protect_edge=False):
    """Apply native (red x, red y, blue x, blue y) shifts, positive right/down.

    The H×W×3 guide already contains NaN at missing samples. Don't extrapolate
    across a gap or move the mask. Keep the original value at incomplete footprints.
    """
    moves = np.asarray(offsets, dtype=float)
    if moves.shape != (4,) or not np.isfinite(moves).all() or np.max(np.abs(moves)) > 5:
        raise ValueError('RGB alignment needs four offsets within ±5 native pixels')
    if not moves.any():
        return
    # A finite black disk has no chromatic information. Keep both its zero
    # coverage in the grade and the original colours of footprints crossing it.
    black = (guide[..., 0] == 0) & (guide[..., 1] == 0) & (guide[..., 2] == 0)
    fade = None
    if protect_edge:
        import cv2
        # The true missing edge can differ from a circle or a fitted ellipse.
        support = np.isfinite(guide).all(axis=-1) & ~black
        if not support.all():
            fade = cv2.distanceTransform(support.view(np.uint8), cv2.DIST_L2, 5)
            fade /= np.sqrt(sx*sy)
            np.clip((fade-2.)/2., 0., 1., out=fade)
            fade *= fade*(3.-2.*fade)
    for channel, (dx, dy) in zip((0, 2), moves.reshape(2, 2)):
        if dx == dy == 0:
            continue
        check_cancelled()
        plane = guide[..., channel]
        plane[black] = np.nan
        moved = shift(plane, (dy*sy, dx*sx), order=1, mode='constant', cval=np.nan, prefilter=False)
        good = np.isfinite(moved) & np.isfinite(plane)
        if fade is not None:
            np.subtract(moved, plane, out=moved, where=good)
            moved *= fade
            np.add(moved, plane, out=moved, where=good)
        np.copyto(plane, moved, where=good)
        plane[black] = 0
        del moved


def gradient_slopes(excess, dx, dy):
    """Fit log R/G and B/G per solar radius from equal-weight sector medians.

    dx and dy are broadcastable solar coordinates in radii. Use five annuli
    split into 36 sectors to limit the influence of bright, localized emission.
    """
    rho = np.hypot(dx, dy)
    use = (rho >= 1.15) & (rho < 1.65) & np.isfinite(excess).all(-1) & (excess > 0).all(-1)
    y, x = np.nonzero(use)
    xx, yy = np.broadcast_to(dx, rho.shape)[y, x], np.broadcast_to(dy, rho.shape)[y, x]
    sector = (np.arctan2(yy, xx) * (18 / np.pi) % 36).astype(int)
    bins = sector + 36 * np.floor((rho[y, x] - 1.15) * 10).astype(int)
    logs = np.log(excess[y, x].astype(float))
    data = np.column_stack((xx, yy, logs[:, 0]-logs[:, 1], logs[:, 2]-logs[:, 1]))
    order = np.argsort(bins)
    groups = np.split(data[order], np.flatnonzero(np.diff(bins[order]))+1)
    samples = np.array([np.median(group, axis=0) for group in groups if len(group) >= 3])
    if len(samples) < 12:
        raise ValueError('Atmospheric color gradient needs more inner corona samples')
    design = np.column_stack((np.ones(len(samples)), samples[:, :2]))
    if np.linalg.cond(design) > 10:
        raise ValueError('Atmospheric color gradient needs samples around the Sun')
    return np.linalg.lstsq(design, samples[:, 2:], rcond=None)[0][1:]


def balance_corona(guide, sky_rows, cx, cy, radius, settings):
    """Correct only positive coronal excess. Fade between 2 and 3 solar radii."""
    strength, angle = float(settings['strength']), float(settings['angle'])
    if not (0 <= strength <= 1 and -90 <= angle <= 90):
        raise ValueError('Gradient strength must be 0–100% and angle within ±90 degrees')
    if not strength:
        return
    h, w = guide.shape[:2]
    # Limit temporary RGB and distance arrays to the corrected part of the frame.
    columns = slice(max(0, int(cx-3*radius)), min(w, int(cx+3*radius)+1))
    dx = (np.arange(columns.start, columns.stop)[None, :]-cx)/radius
    dy = (np.arange(h)[:, None]-cy)/radius
    first, last = max(0, int(cy-1.65*radius)), min(h, int(cy+1.65*radius)+1)
    if first >= last or columns.start >= columns.stop:
        raise ValueError('Atmospheric color gradient needs a visible inner corona')
    check_cancelled()
    excess = guide[first:last, columns] - sky_rows(first, last, columns)
    slopes = gradient_slopes(excess, dx, dy[first:last])
    del excess
    # Zero is vertical. Positive angles turn the axis toward image right.
    axis = np.array([np.sin(np.deg2rad(angle)), np.cos(np.deg2rad(angle))])
    rates = np.clip(axis @ slopes, -.15, .15) * strength
    stop = min(h, int(cy+3*radius)+1)
    for start in range(max(0, int(cy-3*radius)), stop, 128):
        check_cancelled()
        end = min(start+128, stop)
        block = guide[start:end, columns]
        sky = sky_rows(start, end, columns)
        y = dy[start:end]
        fade = np.clip(3-np.hypot(dx, y), 0., 1.)
        height = (axis[0]*dx + axis[1]*y) * fade**2 * (3-2*fade)
        for channel, rate in zip((0, 2), rates):
            plane = block[..., channel]
            plane += (plane-sky[..., channel])*np.expm1(-rate*height)


def estimate_offsets(rgb, axes):
    """Estimate applied R/B shifts in native pixels from linear H×W×3 RGB.

    Sample a bounded number of 9×9 patches outside the lunar ellipse. Fit
    log(channel/green) to the log-green gradient with a constant and angular
    terms for broad colour changes. The common missing edge carries no signal.
    """
    cx, cy, a, b, angle = axes
    phi = np.deg2rad(angle)
    c, s = np.cos(phi), np.sin(phi)
    t = np.arange(512)[:, None] * (2*np.pi/512)
    u, v = np.cos(t), np.sin(t)
    gap = np.arange(7, 26, 2)
    x = np.rint(cx + c*(a+gap)*u - s*(b+gap)*v).astype(int)
    y = np.rint(cy + s*(a+gap)*u + c*(b+gap)*v).astype(int)
    h, w = rgb.shape[:2]
    i, j = np.nonzero((x >= 4) & (x < w-4) & (y >= 4) & (y < h-4))
    k = np.arange(-4, 5)
    patches = rgb[y[i, j, None, None]+k[:, None], x[i, j, None, None]+k]
    valid = (np.isfinite(patches) & (patches > 0)).all((1, 2, 3))
    i = i[valid]
    if len(i) < 500 or len(np.unique(i//32)) < 12:
        raise ValueError('Insufficient RGB coverage around the lunar limb')
    kernel = np.exp(-.5*k*k)
    kernel /= kernel.sum()
    weights = kernel[:, None]*kernel
    patches = patches[valid]
    means = np.einsum('nhwc,hw->nc', patches, weights)
    green = patches[..., 1]
    dx = np.einsum('nhw,hw->n', green, weights*k)/means[:, 1]
    dy = np.einsum('nhw,hw->n', green, weights*k[:, None])/means[:, 1]
    design = np.column_stack((dx, dy, np.ones(len(i)), u[i], v[i]))
    ratios = np.log(means[:, ::2]/means[:, 1:2])

    def fit(mask):
        matrix = design[mask]
        if np.linalg.cond(matrix) > 1000:
            raise ValueError('Too little independent detail near the limb')
        result = []
        for z in ratios[mask].T:
            weight = np.ones(len(z))
            for _ in range(10):
                coeff = np.linalg.lstsq(matrix*weight[:, None], z*weight, rcond=None)[0]
                error = np.abs(z-matrix@coeff)
                weight = np.minimum(1, max(np.median(error), 1e-7)/np.maximum(error, 1e-7))
            if np.median(error) > .04:
                raise ValueError('RGB detail differs too much near the limb')
            result.extend(coeff[:2])
        return np.array(result)

    even = (i//32)%2 == 0
    offsets = fit(slice(None))
    if np.max(np.abs(offsets)) > 2 or np.max(np.abs(fit(even)-fit(~even))) > .3:
        raise ValueError('Large or inconsistent RGB shifts near the limb')
    return offsets
