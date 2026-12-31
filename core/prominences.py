"""Display-only prominence layer from the unprepared original RGB, in input units."""
import numpy as np
from scipy.ndimage import distance_transform_edt, maximum_filter
from .cancellation import check_cancelled
from .eclipse_geometry import limb_fraction, limb_reference


def _chroma_exponent(fine_tones):
    return 1.65 if fine_tones else 1.5


def _smooth(value):
    t = np.clip(value, 0., 1.)
    return t*t*(3.-2.*t)


def _red_excess(rgb):
    # Discount yellow/orange continuum as well as neutral/blue light.
    red, green, blue = (rgb[..., c] for c in range(3))
    return red-np.maximum(green, blue)-np.maximum(green-blue, 0.)


def prominence_settings(rgb, geometry, exposure_ev=-2., saturation=1., contrast=1., edge_softness=3.,
                        *, natural=False, fine_tones=False):
    """Native reference shared by preview/export; no corona filters or colour gains.

    The red-excess selection is a presentation heuristic, not an H-alpha measurement.
    EV is relative to P99.5 peak RGB in red candidates near the measured lunar limb.
    """
    if type(natural) is not bool or type(fine_tones) is not bool:
        raise ValueError("Invalid natural prominence mode")
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[-1] != 3 or not a.size:
        raise ValueError('Prominences require the original RGB image')
    cx, cy, radius = limb_reference(geometry)
    if not np.isfinite([cx, cy, radius, exposure_ev]).all() or radius <= 0 or not -3 <= exposure_ev <= 5:
        raise ValueError('Prominences need finite geometry, positive radius and exposure from -3 to +5 EV')
    if not np.isfinite(saturation) or not 0 <= saturation <= 1:
        raise ValueError('Prominence saturation must be between 0 and 1')
    if not np.isfinite(contrast) or not .5 <= contrast <= 2.:
        raise ValueError('Prominence contrast must be between 0.5 and 2.0')
    if not np.isfinite(edge_softness) or not 0 <= edge_softness <= 20:
        raise ValueError('Prominence edge softness must be between 0 and 20 native pixels')
    stride = max(1, int(np.ceil(max(a.shape[:2])/2048)))
    sample = np.asarray(a[::stride, ::stride], dtype=np.float64)
    y, x = np.ogrid[:sample.shape[0], :sample.shape[1]]
    r = limb_fraction(x*stride-cx, y*stride-cy, geometry)
    peak = np.max(sample, axis=-1)
    red = _red_excess(sample)
    good = np.isfinite(sample).all(axis=-1) & (peak > 0) & (r >= .9) & (r < 1.5)
    candidates = good & (red > .05*peak)
    values = peak[candidates] if candidates.any() else peak[good]
    reference = float(np.percentile(values, 99.5)) if values.size else 1.
    settings = dict(reference=reference, exposure_ev=float(exposure_ev), saturation=float(saturation), contrast=float(contrast),
                source='original loaded RGB; no background extraction, filters or colour neutralization',
                method='linear exposure then shared soft shoulder; inward red-mask edge blend; no lunar-disk exclusion',
                highlight_curve='peak**contrast / (1 + peak**contrast), common RGB gain after exposure and saturation',
                mask_edge_width_native_px=float(edge_softness),
                red_excess='R-max(G,B)-max(G-B,0)',
                red_fraction_range=[.05, .25], intensity_range=[.005, .03],
                outer_radii=[1.3, 1.5], review_required=True)
    if natural:
        check_cancelled()
        # Estimate only the blue deficit in the ungraded inner corona. Keep
        # the red selection and exposure reference independent of this gain.
        ring = good & (r >= 1.08) & (r < 1.20) & (sample.min(axis=-1) > 0)
        gain = 1.
        if np.count_nonzero(ring) >= 64:
            ratios = sample[..., 1][ring] / sample[..., 2][ring]
            gain = float(np.clip(np.median(ratios), 1., 3.2))
        method = 'Natural prominences v1'
        if fine_tones:
            settings['fine_tones'] = True
            method += ' with Fine tones'
        settings.update(natural=True, blue_gain=gain,
                        method=method+'; original red selection and inward feather',
                        highlight_curve='t = .4*(exposed peak/.4)**contrast; sqrt(t/(t+.05)); '
                                        f'chroma scaled by saturation/(1+(t/.55)**{_chroma_exponent(fine_tones)})')
    return settings


def _natural_rgb(block, peak, reference, ev, saturation, contrast, blue_gain, fine_tones=False):
    """Map a private linear RGB strip to display RGB in place, without spatial filtering."""
    np.divide(block, peak[..., None], out=block, where=peak[..., None] > 0)
    red, green, blue = block[..., 0], block[..., 1], block[..., 2]
    # A warm cast can hide blue. Bound the lift by the observed red-green
    # separation and never lower a naturally higher blue channel.
    np.maximum(blue, np.minimum(blue * blue_gain, (red + green) * .5), out=blue)
    t = peak / reference * 2.**ev
    if contrast != 1.:
        t = .4 * (t / .4)**contrast
    block -= 1.
    # Fine tones preserves the peak and the 0.55 pivot, with a steeper chroma roll-off.
    block *= (saturation / (1. + (t / .55)**_chroma_exponent(fine_tones)))[..., None]
    block += 1.
    block *= np.sqrt(t / (t + .05))[..., None]
    return block


def _render_rgb(block, peak, reference, ev, saturation, contrast, natural, blue_gain, fine_tones=False):
    """Render a private nonnegative float64 RGB strip using the native reference."""
    if natural:
        exposed = _natural_rgb(block, peak, reference, ev, saturation, contrast, blue_gain, fine_tones)
        return np.rint(exposed * 65535).astype(np.uint16)
    exposed = block/reference*2.**ev
    luminance = exposed @ np.array([.299, .587, .114])
    exposed = luminance[..., None] + saturation*(exposed-luminance[..., None])
    peak_exposed = np.max(exposed, axis=-1)
    if contrast == 1.:
        exposed /= (1. + peak_exposed)[..., None]
    else:
        power = peak_exposed**contrast
        mapped = power/(1.+power)
        factor = np.divide(mapped,peak_exposed,out=np.zeros_like(peak_exposed),where=peak_exposed>0)
        exposed *= factor[..., None]
    return np.rint(np.clip(exposed, 0., 1.)*65535).astype(np.uint16)


def prominence_layer(rgb, geometry, settings, *, masked_only=False, both_masks=False):
    """Return unmasked RGB16 and mask16 on the same canvas; never modify source.

    With both_masks, also return the other rendering’s mask (usually the same array).
    Preview callers can skip RGB outside the mask support. Exports retain all RGB.
    Mask is independent of EV/contrast. Contrast 1 retains the original soft curve.
    No geometric lunar-disk exclusion is applied.
    Negative/missing samples cannot contribute. Saturation is a display adjustment; the selection uses original RGB.
    """
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[-1] != 3 or not a.size:
        raise ValueError('Prominences require the original RGB image')
    cx, cy, radius = limb_reference(geometry)
    reference, ev = float(settings['reference']), float(settings['exposure_ev'])
    if not np.isfinite([cx, cy, radius, reference, ev]).all() or min(radius, reference) <= 0 or not -3 <= ev <= 5:
        raise ValueError('Invalid prominence geometry, reference scale or exposure')
    saturation = settings.get('saturation', 1.)
    if not np.isfinite(saturation) or not 0 <= saturation <= 1:
        raise ValueError('Prominence saturation must be between 0 and 1')
    contrast = float(settings.get('contrast', 1.))
    if not np.isfinite(contrast) or not .5 <= contrast <= 2.:
        raise ValueError('Prominence contrast must be between 0.5 and 2.0')
    edge_softness = float(settings.get('mask_edge_width_native_px', 3.))
    natural = settings.get('natural', False)
    fine_tones = settings.get('fine_tones', False)
    blue_gain = float(settings.get('blue_gain', 1.))
    if type(natural) is not bool or type(fine_tones) is not bool or not 1. <= blue_gain <= 3.2:
        raise ValueError('Invalid natural prominence settings')
    if not np.isfinite(edge_softness) or not 0 <= edge_softness <= 20:
        raise ValueError('Prominence edge softness must be between 0 and 20 native pixels')
    # Work only near the existing selection; no image blur or expansion of mask support.
    if geometry.get('limb'):
        radius = max(geometry['limb']['axes'][2:4])
    y0, y1 = max(0,int(np.floor(cy-1.5*radius))-1), min(a.shape[0],int(np.ceil(cy+1.5*radius))+2)
    x0, x1 = max(0,int(np.floor(cx-1.5*radius))-1), min(a.shape[1],int(np.ceil(cx+1.5*radius))+2)
    if masked_only:
        # The mask vanishes beyond 1.5 radii, even for a rotated ellipse.
        image = np.zeros(a.shape, np.uint16)
        mask = np.zeros(a.shape[:2], np.uint16)
        if x1 <= x0 or y1 <= y0:
            return (image, mask, mask) if both_masks else (image, mask)
        top, bottom, columns = y0, y1, slice(x0, x1)
    else:
        image = np.empty(a.shape, np.uint16)
        mask = np.empty(a.shape[:2], np.uint16)
        top, bottom, columns = 0, a.shape[0], slice(None)
    x = np.arange(a.shape[1], dtype=float)[None, columns]-cx

    alternate = None

    def paint(first, stop):
        nonlocal alternate
        check_cancelled()
        rows = slice(first, stop)
        block = np.asarray(a[rows, columns], dtype=np.float64)
        valid = np.isfinite(block).all(axis=-1)
        negative = (block < 0.).any(axis=-1) if both_masks else None
        if natural and not both_masks:
            valid &= (block >= 0.).all(axis=-1)
        block = np.where(valid[..., None], np.maximum(block, 0.), 0.)
        peak = np.max(block, axis=-1)
        red = _red_excess(block)
        fraction = np.divide(red, peak, out=np.zeros_like(peak), where=peak > 0)
        y = np.arange(first, first+len(block), dtype=float)[:, None]-cy
        r = limb_fraction(x, y, geometry)
        # shortcut: exclude beyond 1.5 lunar radii; widen only if real prominences require it.
        coverage = 1.-_smooth((r-1.3)/.2)
        coverage *= _smooth((fraction-.05)/.20)*_smooth((peak/reference-.005)/.025)*valid
        mask[rows, columns] = np.rint(coverage*65535).astype(np.uint16)
        if both_masks:
            # Original clamps negative channels. Natural rejects the whole pixel.
            if alternate is None and (negative & (mask[rows, columns] > 0)).any():
                alternate = mask.copy()
            if alternate is not None:
                other = alternate[rows, columns]
                other[:] = mask[rows, columns]
                (mask[rows, columns] if natural else other)[negative] = 0
            if natural:
                block[negative] = 0
                peak[negative] = 0
        image[rows, columns] = _render_rgb(block, peak, reference, ev, saturation, contrast,
                                           natural, blue_gain, fine_tones)

    # Drop each strip's RGB intermediates before allocating the next strip
    # or the distance transform used to feather the final mask.
    for first in range(top, bottom, 64):
        paint(first, min(first + 64, bottom))
    if y1 > y0 and x1 > x0:
        mask[y0:y1,x0:x1] = _soften_mask(mask[y0:y1,x0:x1], edge_softness)
    if both_masks:
        if alternate is None:
            return image, mask, mask
        alternate[y0:y1, x0:x1] = _soften_mask(alternate[y0:y1, x0:x1], edge_softness)
        return image, mask, alternate
    return image, mask


def _soften_mask(mask, edge_softness=3.):
    """Inward native-pixel blend; retain ridges of thin chromosphere features."""
    if edge_softness == 0 or not mask.any():
        return mask
    check_cancelled()
    distance = distance_transform_edt(np.pad(mask > 0, 1))[1:-1,1:-1]
    # Limit feather width by local thickness so isolated one-pixel detail stays visible.
    width = np.minimum(edge_softness, maximum_filter(distance, size=7, mode='constant'))
    coverage = _smooth((distance-.5)/np.maximum(width-.5,.5))
    check_cancelled()
    return np.rint(mask*coverage).astype(np.uint16)


def _prominence_rows(rgb16, mask16):
    """Keep the original float32 arithmetic for mask and premultiplied color."""
    if mask16.ndim != 2 or rgb16.shape != (*mask16.shape, 3):
        raise ValueError('Prominence RGB and mask must share a canvas')
    for first in range(0, len(mask16), 64):
        check_cancelled()
        rows = slice(first, first + 64)
        alpha = mask16[rows, :, None].astype(np.float32) / 65535.
        foreground = rgb16[rows].astype(np.float32)
        foreground /= 65535.
        foreground *= alpha
        yield rows, alpha, foreground


def prominence_tiff(rgb16, mask16):
    """RGB16 over black, without a float64 black canvas or full-size blend."""
    from .layer_export import to_u16
    result = np.empty_like(rgb16)
    for rows, _, foreground in _prominence_rows(rgb16, mask16):
        # The former float64 black background promoted the sum before rounding.
        result[rows] = to_u16(foreground.astype(np.float64))
    return result


def composite_prominences(base, rgb16, mask16):
    """Normal blend in display numbers, with exactly the exported 16-bit mask."""
    base = np.asarray(base)
    if base.ndim == 2:
        base = np.broadcast_to(base[..., None], (*base.shape, 3))
    if base.shape != rgb16.shape:
        raise ValueError('Prominence layer and composition must share a canvas')
    result = np.empty(base.shape, np.result_type(base.dtype, np.float32))
    for rows, alpha, foreground in _prominence_rows(rgb16, mask16):
        np.multiply(base[rows], 1. - alpha, out=result[rows])
        result[rows] += foreground
    return result
