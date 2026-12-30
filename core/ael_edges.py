"""Unbiased edge fits from AEL 1.6.1 (13d946a4), filters.py and filterbank.py.

Copyright (c) 2026 Pere Guerra Serra. MIT, see docs/third-party/AEL-MIT.txt.
EIP tiles the cut kernels, reuses separable passes and checks cancellation between solves.
"""
import cv2
import numpy as np

from .cancellation import check_cancelled
from .parallelism import map_in_threads, memory_bounded_workers
from .radial_continuous import sample_blocks


FIT_ROWS = 1024  # Four complete edge bands.
PRESET_HALO = 128  # Four sigma at the widest native preset.


def _edge_workspace(hx, hy):
    return (56 << 20) + 32 * (256 + 2*hy) * (512 + 2*hx)


def native_fit_bytes(shape, sigma, cores):
    """Unbiased native preset, one scale at a time. Ring encoding is budgeted separately."""
    height, width = shape
    pixels = height * width
    strip = min(height, FIT_ROWS + 2*PRESET_HALO) * width
    radius = int(np.ceil(4 * sigma))
    # Global masks, radii, residual and detail, plus the float64 strip
    # and concurrent edge solves. Encoding runs after fitting.
    fit = 24 * pixels + 48 * strip + min(4, cores) * _edge_workspace(radius, radius)
    return max(48 * pixels, fit) * 5 // 4


def gaussian_kernel(sigma: float) -> np.ndarray:
    """A normalised one-dimensional Gaussian of ``sigma`` px, out to 4 sigma (float64)."""
    h = max(1, int(np.ceil(4 * sigma)))
    u = np.arange(-h, h + 1, dtype=np.float64)
    k = np.exp(-.5 * (u / sigma) ** 2)
    return k / k.sum()


def local_fit(img: np.ndarray, valid: np.ndarray, kernel, order: int = 2, *, kernel_y=None, ridge: float = 1e-4,
              chunk: int = 1 << 15, fit_rows=None):
    """A local mean that leans less on an edge of the data (since 1.5.0). Returns ``(mean, support)``.

    Every detail filter compares a pixel with a local reference: ``I − B``, with ``B`` the weighted mean of the pixels
    around. Next to a hole (the Moon, a protected core, the frame) the kernel is cut, ``B`` is the mean of what is left,
    and what is left is not a symmetric sample: on a brightness that falls away from the hole, the pixel at the edge is
    the brightest it sees and ``I − B`` comes out positive — a halo, or a band along the edge.

    Here ``B`` is the mean that the **whole** kernel would see if the data followed, inside the hole, the polynomial of
    degree ``order`` (0, 1 or 2) fitted by weighted least squares to the observed pixels under the same kernel:
    ``q(u) = a + b·u + ½·uᵀC·u`` and ``B = a + ½·tr(C·Σ)``, Σ the variance of the kernel.

    * With the kernel whole, the residuals of the fit are orthogonal to the constant, so the mean of ``q`` is the mean
      of ``I``: ``B`` is exactly the usual mean and the filter does not change away from every edge.
    * At an edge, ``B`` has the gradient (order 1) and the curvature (order 2) that the cut sample does not balance
      taken out. On raw luminance, which falls steeply, order 1 still leaves a thin halo; order 2 does not.
    * It is not a fill: no pixel takes its value from the polynomial. Only the level each observed pixel is compared
      with changes.

    ``kernel`` is a normalised 1-D kernel along x (and along y unless ``kernel_y`` is given). The moments are computed
    with the kernels ``k(u)·uᵃ`` (no difference of large numbers). ``ridge`` is a small weight on the terms of degree
    above zero, relative to the observed weight: it makes the fall towards the plain mean continuous where the support
    does not determine the polynomial, and does not touch the equation of the constant. ``support`` is the observed
    share of the kernel (0…1); decide with it where the result is to be trusted.

    The polynomial is solved only at observed pixels whose kernel an edge cuts, ``chunk`` pixels at a time; elsewhere
    (and at pixels without data) the result is the plain mean of the observed neighbours. The means are exact
    convolutions: :func:`normalized_gaussian` approximates Gaussians of 12 px or more on a decimated grid, so away
    from every edge the two differ by that approximation (a few per cent of the spread of a residual at 64 px). With
    masked pixels scattered all over the image every kernel is cut, and the fit costs as much as it can.
    """
    if order not in (0, 1, 2):
        raise ValueError("order must be 0, 1 or 2")
    kx = _kernel_powers(kernel, 2 * order); ky = kx if kernel_y is None else _kernel_powers(kernel_y, 2 * order)
    m = np.asarray(valid, bool) & np.isfinite(img)
    mf = m.astype(np.float64); iz = np.where(m, img, 0).astype(np.float64)
    # Each worker owns one halo and one solve. Small frames stay serial.
    workspace = _edge_workspace(len(kx[0]) // 2, len(ky[0]) // 2)
    workers = min(4, memory_bounded_workers(workspace), 1 + (32 * m.size) // workspace)

    def convolve(source):
        return cv2.sepFilter2D(source, cv2.CV_64F, kx[0], ky[0], borderType=cv2.BORDER_CONSTANT)

    s00, raw = map_in_threads(convolve, (mf, iz), workers)
    out = np.maximum(s00, 1e-12)
    np.divide(raw, out, out=out)
    if order == 0:
        return out, s00
    exps = [(0, 0), (1, 0), (0, 1)] + ([(2, 0), (1, 1), (0, 2)] if order == 2 else [])
    n = len(exps)
    # Where the kernel is whole the answer is the plain mean, exactly (see above): the polynomial is solved only where
    # an edge cuts the kernel, tile by tile, so the moments never fill the memory of a whole large canvas.
    powers = {(x+i, y+j) for x, y in exps for i, j in exps}
    def solve(sel, bounds):
        cache = _moments(mf, s00, powers, kx, ky, sel, bounds)
        signal = _moments(iz, raw, exps, kx, ky, sel, bounds)
        t = [signal[e] for e in exps]
        step = max(int(chunk), 1)
        for c0 in range(0, len(sel[0]), step):
            check_cancelled()
            c1 = min(len(sel[0]), c0 + step)
            A = np.empty((c1 - c0, n, n)); b = np.stack([v[c0:c1] for v in t], 1)
            for i in range(n):
                for j in range(n):
                    A[:, i, j] = cache[(exps[i][0] + exps[j][0], exps[i][1] + exps[j][1])][c0:c1]
            w0 = np.maximum(A[:, 0, 0], 1e-12)
            for i in range(1, n):
                A[:, i, i] += ridge * w0
            x = np.linalg.solve(A, b[..., None])[..., 0]
            # mean of the polynomial over the whole kernel: a + c20·E[ux²] + c02·E[uy²] (both 1 in units of the
            # kernel's own spread; the odd and the cross terms average to zero)
            out[sel[0][c0:c1], sel[1][c0:c1]] = x[:, 0] + ((x[:, 3] + x[:, 5]) if order == 2 else 0)

    # Disjoint destination bands share read-only halo pixels. Generate tile
    # indices inside each worker so queued tasks retain only row offsets.
    def band(top):
        for sel, bounds in _cut_tiles(s00, m, kx, ky, top):
            solve(sel, bounds)

    # Halo rows supply convolution samples but belong to another strip.
    rows = fit_rows if fit_rows is not None else slice(0, m.shape[0])
    map_in_threads(band, range(rows.start, rows.stop, 256), workers)
    return out, s00


def _kernel_powers(kernel, top: int):
    """The kernels ``k(u)·(u/s)ᵖ`` for p = 0…top, ``s`` the kernel's own spread: moments without large differences."""
    k = np.asarray(kernel, np.float64); h = len(k) // 2; u = np.arange(-h, h + 1, dtype=np.float64)
    sd = float(np.sqrt((k * u * u).sum())) or 1.0
    return [k * (u / sd) ** p for p in range(top + 1)]


def _cut_tiles(support, observed, kx, ky, top):
    """Select at most 131072 edge samples, retaining the full kernel halo."""
    h, w = observed.shape
    hx, hy = len(kx[0]) // 2, len(ky[0]) // 2
    check_cancelled()
    band = support[top:top+256]
    cut = (band < 1 - 1e-7) & (band > 1e-9) & observed[top:top+256]
    for left in range(0, w, 512):
        y, x = np.nonzero(cut[:, left:left+512])
        if not y.size:
            continue
        y += top
        x += left
        rows = slice(max(0, y.min()-hy), min(h, y.max()+hy+1))
        cols = slice(max(0, x.min()-hx), min(w, x.max()+hx+1))
        yield (y, x), (rows, cols)


def _moments(source, zeroth, powers, kx, ky, sel, bounds):
    """Reuse the full-frame zeroth moment and one horizontal pass per x power."""
    rows, cols = bounds
    local = sel[0] - rows.start, sel[1] - cols.start
    tile = np.ascontiguousarray(source[bounds])
    unit = np.ones(1, np.float64)
    result = {(0, 0): zeroth[sel]}
    previous = None
    for i, j in sorted(powers):
        if (i, j) == (0, 0):
            continue
        check_cancelled()
        if i != previous:
            horizontal = cv2.sepFilter2D(tile, cv2.CV_64F, kx[i], unit, borderType=cv2.BORDER_CONSTANT)
            previous = i
        moment = cv2.sepFilter2D(horizontal, cv2.CV_64F, unit, ky[j], borderType=cv2.BORDER_CONSTANT)
        result[i, j] = moment[local]
    return result


def normalized_gaussian_fit(img: np.ndarray, valid: np.ndarray | None, sigma: float, min_support: float = 0.25,
                            order: int = 2) -> np.ndarray:
    """:func:`normalized_gaussian` with the mean taken by :func:`local_fit` of degree ``order``: the exact Gaussian
    mean where the kernel is whole (:func:`normalized_gaussian` approximates it from 12 px up), and no lean towards the
    data side where an edge cuts it. ``NaN`` where the pixel has no data or the observed share of the kernel is below
    ``min_support``."""
    check_cancelled()
    a = np.asarray(img, np.float32)
    m = np.isfinite(a) if valid is None else (valid.astype(bool) & np.isfinite(a))
    kernel = gaussian_kernel(float(sigma))
    # A common strip size lets the allocator reuse planes across scales.
    halo = max(PRESET_HALO, len(kernel) // 2)
    height = min(len(a), FIT_ROWS + 2*halo)
    out = np.empty(a.shape, np.float32)
    for sl in sample_blocks(len(a), FIT_ROWS):
        start = min(max(0, sl.start - halo), len(a) - height)
        strip = slice(start, start + height)
        core = slice(sl.start - start, sl.stop - start)
        mean, support = local_fit(a[strip], m[strip], kernel, order, fit_rows=core)
        out[sl] = np.where(m[sl] & (support[core] >= min_support), mean[core], np.nan)
        del mean, support
    return out


def chain_profile(values, pos, width, geometry, cuts, bins, med, lr, whole_share=.90, cells=180):
    """Bridge cut inner rings using shared angular cells up to the first whole ring."""
    check_cancelled()
    cnt = np.diff(cuts)
    cov=cnt/(2*np.pi*(np.arange(len(cnt))+.5)); whole=np.flatnonzero((cov>=whole_share)&(cnt>=12))
    if not len(whole):
        chain=dict(chained_annuli=0,note=f'no annulus holds {whole_share:.0%} of its pixels: medians as observed')
    else:
        first = int(whole[0])
        cells = int(np.clip(2*np.pi*first/8, 24, cells))
        k0 = int(np.flatnonzero(cnt)[0])
        cad = np.full(first+1-k0, np.nan)
        cad[first-k0] = med[bins == first][0]
        chained = 0

        def cell_medians(i):
            check_cancelled()
            sl = slice(cuts[i], cuts[i+1])
            yy, xx = np.divmod(pos[sl].astype(np.intp), width)
            angle = np.arctan2(yy-geometry.sun_xy[1], xx-geometry.sun_xy[0])
            ci = ((angle+np.pi)/(2*np.pi)*cells).astype(int) % cells
            lv = values[sl]
            order = np.lexsort((lv, ci))
            n = np.bincount(ci, minlength=cells)
            # AEL takes the upper middle sample for even populations.
            middle = np.cumsum(n) - n + n//2
            result = np.full(cells, np.nan)
            good = n >= 4
            result[good] = lv[order[middle[good]]]
            return result

        outer = cell_medians(first)
        for k in range(first-1, k0-1, -1):
            inner = cell_medians(k)
            com = np.isfinite(inner) & np.isfinite(outer)
            if com.sum()<5: break
            cad[k-k0] = cad[k+1-k0] - np.median(outer[com]-inner[com])
            outer = inner
            chained += 1
        use=np.ones(len(bins),bool)
        for i,b in enumerate(bins):
            if b<first:
                if b>=k0 and np.isfinite(cad[b-k0]): med[i]=cad[b-k0]
                else: use[i]=False
        bins,med,lr=bins[use],med[use],lr[use]
        if len(bins)<8: raise ValueError('radial spline needs at least eight populated annuli')
        chain=dict(first_whole_annulus_px=first,chained_annuli=chained,first_annulus_px=int(bins[0]))
    return bins, med, lr, dict(partial_annuli='chain', **chain)
