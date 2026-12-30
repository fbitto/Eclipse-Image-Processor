"""Observed-support angular Gaussian detail, with an untouched Cartesian base.

Independent implementation of angular unsharp masking. A bounded radial tile
keeps memory independent of the size of the complete polar canvas. Only detail
is resampled; missing or off-frame samples carry zero statistical weight.
"""
from .cancellation import check_cancelled
from .parallelism import map_in_threads, memory_bounded_workers
from .radial_continuous import radial_groups, sample_blocks
import numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter1d
from scipy.fft import rfft, irfft


FFT_MIN_RADIUS = 32


def _angular_samples(maximum):
    if not np.isfinite(maximum) or maximum > 131072 / (2*np.pi):
        raise ValueError('Tangential angular grid too large; reduce image dimensions')
    return max(128, 4*int(np.ceil(2*np.pi*maximum/4)))


def _tile_plan(na, pixels):
    # At most 131 radii including interpolation halos. Allow seventeen
    # float64 arrays per tile including periodic padding for excluded samples.
    size = 17 * 8 * na * 131
    workers = min(4, memory_bounded_workers(size))
    if pixels >= 4_000_000:
        # Bound simultaneous polar scratch relative to Cartesian storage.
        workers = min(workers, max(1, 12 * pixels // size))
    return size, workers


def scratch_bytes(shape, cx, cy, *, bounded=False):
    """Estimate Cartesian scratch plus the maximum concurrent polar tiles."""
    h, w = shape
    farthest = np.hypot(max(abs(cx), abs(w-1-cx)), max(abs(cy), abs(h-1-cy)))
    size, count = _tile_plan(_angular_samples(farthest), h*w)
    tiles = size * min(count, int(farthest // 128) + 1)
    if h*w >= 4_000_000:
        if bounded:
            # Input, signal, detail, masks and compact indices coexist with
            # polar tiles. Reserve a separate floor for revised normalization.
            return max(56*h*w, 44*h*w + tiles) * 5 // 4 + (32 << 20)
        return max(140*h*w, 80*h*w + tiles) * 5 // 4
    return 128*h*w + tiles


def tangential_detail(image, cx, cy, radius, arc_sigma_deg=3., gain=1.,
                      denoise=0., inner_radius=1., outer_radius=0., fade_px=8., valid=None, target_valid=None,
                      *, detail_only=False):
    """Return a float32 reconstruction or the signed increment in linear units.

    Detail is zero outside the radial domain and undefined at missing targets.
    Apply gain and the radial taper before rounding the increment to float32.
    """
    a = np.asarray(image, dtype=float)
    if a.ndim != 2 or not a.size:
        raise ValueError('Tangential detail needs a nonempty 2D image')
    values = [cx, cy, radius, arc_sigma_deg, gain, denoise, inner_radius, outer_radius, fade_px]
    if not np.isfinite(values).all() or radius <= 0 or not .1 <= arc_sigma_deg <= 30 or gain < 0 or denoise < 0 or inner_radius < 0 or outer_radius < 0 or fade_px < 0:
        raise ValueError('Invalid tangential geometry or parameters')
    if outer_radius and outer_radius <= inner_radius:
        raise ValueError('Tangential outer radius must exceed inner radius')
    mask = np.isfinite(a)
    if valid is not None:
        if np.shape(valid) != a.shape:
            raise ValueError('Tangential validity must match image')
        mask &= valid
    if not mask.any():
        raise ValueError('Tangential detail needs observed samples')
    na = _angular_samples(np.hypot(max(abs(cx), abs(a.shape[1]-1-cx)),
                                   max(abs(cy), abs(a.shape[0]-1-cy))))
    yy, xx = np.ogrid[:a.shape[0], :a.shape[1]]
    r = np.hypot(xx-cx, yy-cy)
    targets=mask
    if target_valid is not None:
        if np.shape(target_valid)!=a.shape:raise ValueError('Tangential target validity must match image')
        targets=np.asarray(target_valid,bool)&np.isfinite(a)
    domain = targets & (r >= inner_radius*radius)
    if outer_radius:
        domain &= r < outer_radius*radius
    if detail_only:
        # A nonzero floating-point residual on a flat field would be
        # amplified by the subsequent per-ring contrast normalization.
        observed = mask | targets
        if np.min(a, where=observed, initial=np.inf) == np.max(a, where=observed, initial=-np.inf):
            return np.where(targets, 0., np.nan).astype(np.float32)
        del observed
    counts, cuts, active_rows = radial_groups(r, domain, 128)
    del r
    detail = np.zeros(a.shape, dtype=float)
    phi = np.arange(na, dtype=float)*(2*np.pi/na)
    sine, cosine = np.sin(phi)[:, None], np.cos(phi)[:, None]
    signal = np.where(mask, a, 0)
    sigma = arc_sigma_deg/360*na
    # Preserve the finite truncate=3 kernel, rather than an ideal spectral Gaussian.
    kernel_radius = int(3*sigma+.5)
    spectrum = None
    if kernel_radius >= FFT_MIN_RADIUS:
        offsets = np.arange(-kernel_radius, kernel_radius+1)
        weights = np.exp(-.5*(offsets/sigma)**2)
        weights /= weights.sum()
        kernel = np.zeros(na)
        np.add.at(kernel, offsets % na, weights)
        spectrum = rfft(kernel, workers=1)[:, None]
    def angular_blur(values):
        check_cancelled()
        if spectrum is None:
            return gaussian_filter1d(values, sigma, axis=0, mode='wrap', truncate=3.)
        # Parallelism belongs to the tiles. Each spectrum is private.
        transformed = rfft(values, axis=0, workers=1)
        transformed *= spectrum
        return irfft(transformed, n=na, axis=0, workers=1)
    # Radial tiles write disjoint target pixels: they run on helper threads, each
    # with the same calls as one at a time, so the detail is the same bit for bit.
    def tile_detail(tile):
        check_cancelled()
        start, stop = cuts[tile:tile+2]
        first = max(0, tile*128-1)
        radii = np.arange(first, (tile+1)*128+2, dtype=float)[None, :]
        # Give both interpolations the same contiguous coordinate buffer.
        coordinates = np.empty((2, na, radii.size), dtype=float)
        Y, X = coordinates
        np.multiply(radii, sine, out=Y)
        np.multiply(radii, cosine, out=X)
        Y += cy
        X += cx
        inside = (Y >= -1e-7) & (Y <= a.shape[0]-1+1e-7) & (X >= -1e-7) & (X <= a.shape[1]-1+1e-7)
        np.clip(Y, 0, a.shape[0]-1, out=Y)
        np.clip(X, 0, a.shape[1]-1, out=X)
        w = map_coordinates(mask, coordinates, output=np.float64, order=1, mode='nearest', prefilter=False)
        v = map_coordinates(signal, coordinates, order=1, mode='nearest', prefilter=False)
        w *= inside
        v *= inside
        del coordinates, Y, X, inside
        sw = angular_blur(w)
        sv = angular_blur(v)
        mean = np.divide(sv, sw, out=np.zeros_like(v), where=sw > .05)
        # The unblurred samples are disposable after the FFT. Preserve zero
        # detail where support is incomplete, including the periodic seam.
        supported = (w >= 1-1e-6) & (sw > .05)
        np.divide(v, w, out=v, where=supported)
        np.subtract(v, mean, out=v, where=supported)
        v[~supported] = 0
        del supported, w, sv
        periodic = np.concatenate([v, v[:1]], axis=0)
        del v
        # Compute coordinates only for this strip. Signed indices keep
        # subtraction correct for pixels left of or above an integer centre.
        for sl in sample_blocks(stop-start):
            target = active_rows[start+sl.start:start+sl.stop]
            row, col = np.divmod(target.astype(np.intp), a.shape[1])
            dx, dy = col-cx, row-cy
            angle = np.arctan2(dy, dx) % (2*np.pi)
            coords = [angle*na/(2*np.pi), np.hypot(dx, dy)-first]
            detail.ravel()[target] = map_coordinates(periodic, coords, order=1, mode='nearest', prefilter=False)
            excluded = ~mask.ravel()[target]
            if excluded.any():
                coords = [axis[excluded] for axis in coords]
                background = map_coordinates(np.concatenate([mean, mean[:1]]), coords, order=1, mode='nearest', prefilter=False)
                mass = map_coordinates(np.concatenate([sw, sw[:1]]), coords, order=1, mode='nearest', prefilter=False)
                evaluate = target[excluded]
                detail.ravel()[evaluate] = np.where(mass > .05, a[row[excluded], col[excluded]]-background, np.nan)
    _, tile_workers = _tile_plan(na, a.size)
    map_in_threads(tile_detail, np.flatnonzero(counts), tile_workers)
    del active_rows
    if denoise:
        # Robust high-pass estimate on observed adjacent pairs; not detector SNR.
        differences = np.diff(signal, axis=1)
        pairs = mask[:, 1:] & mask[:, :-1]
        samples = differences[pairs]
        noise = (1.4826*np.median(np.abs(samples-np.median(samples)))/np.sqrt(2)) if samples.size else 0.
        del differences, pairs, samples
        detail = np.sign(detail)*np.maximum(np.abs(detail)-denoise*noise, 0)
    del signal
    detail *= gain
    if fade_px:
        for sl in sample_blocks(a.shape[0], 128):
            r = np.hypot(xx-cx, yy[sl]-cy)
            ramp = np.clip((r-inner_radius*radius)/fade_px, 0, 1)
            if outer_radius:
                ramp *= np.clip((outer_radius*radius-r)/fade_px, 0, 1)
            detail[sl] *= ramp*ramp*(3-2*ramp)
    if detail_only:
        detail[~targets] = np.nan
        return detail.astype(np.float32)
    result = a.copy()
    result[domain] += detail[domain]
    return result.astype(np.float32)
