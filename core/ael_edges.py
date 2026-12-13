"""Unbiased edge fits from AEL 1.6.1 (13d946a4), filters.py and filterbank.py.

Copyright (c) 2026 Pere Guerra Serra. MIT, see docs/third-party/AEL-MIT.txt.
EIP limits solve chunks and moment bands and checks cancellation between them.
"""
import cv2
import numpy as np

from .cancellation import check_cancelled


def gaussian_kernel(sigma: float) -> np.ndarray:
    """A normalised one-dimensional Gaussian of ``sigma`` px, out to 4 sigma (float64)."""
    h = max(1, int(np.ceil(4 * sigma)))
    u = np.arange(-h, h + 1, dtype=np.float64)
    k = np.exp(-.5 * (u / sigma) ** 2)
    return k / k.sum()


def local_fit(img: np.ndarray, valid: np.ndarray, kernel, order: int = 2, *, kernel_y=None, ridge: float = 1e-4,
              chunk: int = 1 << 15):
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
    s00 = cv2.sepFilter2D(mf, cv2.CV_64F, kx[0], ky[0], borderType=cv2.BORDER_CONSTANT)
    out = cv2.sepFilter2D(iz, cv2.CV_64F, kx[0], ky[0], borderType=cv2.BORDER_CONSTANT) / np.maximum(s00, 1e-12)
    if order == 0:
        return out, s00
    exps = [(0, 0), (1, 0), (0, 1)] + ([(2, 0), (1, 1), (0, 2)] if order == 2 else [])
    n = len(exps)
    # Where the kernel is whole the answer is the plain mean, exactly (see above): the polynomial is solved only where
    # an edge cuts the kernel, band by band, so the moments never fill the memory of a whole large canvas.
    for sel, mom_m, mom_i in _cut_bands(mf, iz, s00, kx, ky, m):
        t = [mom_i(*e) for e in exps]; cache = {}
        for i in range(n):
            for j in range(n):
                e = (exps[i][0] + exps[j][0], exps[i][1] + exps[j][1])
                if e not in cache:
                    cache[e] = mom_m(*e)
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
    return out, s00


def _kernel_powers(kernel, top: int):
    """The kernels ``k(u)·(u/s)ᵖ`` for p = 0…top, ``s`` the kernel's own spread: moments without large differences."""
    k = np.asarray(kernel, np.float64); h = len(k) // 2; u = np.arange(-h, h + 1, dtype=np.float64)
    sd = float(np.sqrt((k * u * u).sum())) or 1.0
    return [k * (u / sd) ** p for p in range(top + 1)]


def _cut_bands(mf, iz, s00, kx, ky, observed, rows: int = 512):
    """Bands of rows that hold observed pixels whose kernel an edge cuts (observed share below 1). Yields, for each,
    the index of those pixels and two functions that give a moment of the mask and of the image at them."""
    H, W = mf.shape; hx, hy = len(kx[0]) // 2, len(ky[0]) // 2
    cut = (s00 < 1 - 1e-7) & (s00 > 1e-9) & observed
    rows = min(rows, max(1, 131072 // W))
    for y0 in range(0, H, rows):
        check_cancelled()
        y1 = min(H, y0 + rows); c = cut[y0:y1]
        if not c.any():
            continue
        cols = np.flatnonzero(c.any(0)); xa, xb = int(cols[0]), int(cols[-1]) + 1
        Y0, Y1, X0, X1 = max(0, y0 - hy), min(H, y1 + hy), max(0, xa - hx), min(W, xb + hx)
        sub_m = np.ascontiguousarray(mf[Y0:Y1, X0:X1]); sub_i = np.ascontiguousarray(iz[Y0:Y1, X0:X1])
        pick = c[:, xa:xb]; inner = (slice(y0 - Y0, y1 - Y0), slice(xa - X0, xb - X0))
        ys, xs = np.nonzero(pick)
        def at(src, i, j):
            check_cancelled()
            moment = cv2.sepFilter2D(src, cv2.CV_64F, kx[i], ky[j], borderType=cv2.BORDER_CONSTANT)
            return moment[inner][pick]
        yield (ys + y0, xs + xa), (lambda i, j, src=sub_m: at(src, i, j)), (lambda i, j, src=sub_i: at(src, i, j))


def normalized_gaussian_fit(img: np.ndarray, valid: np.ndarray | None, sigma: float, min_support: float = 0.25,
                            order: int = 2) -> np.ndarray:
    """:func:`normalized_gaussian` with the mean taken by :func:`local_fit` of degree ``order``: the exact Gaussian
    mean where the kernel is whole (:func:`normalized_gaussian` approximates it from 12 px up), and no lean towards the
    data side where an edge cuts it. ``NaN`` where the pixel has no data or the observed share of the kernel is below
    ``min_support``."""
    check_cancelled()
    a = np.asarray(img, np.float32)
    m = np.isfinite(a) if valid is None else (valid.astype(bool) & np.isfinite(a))
    b, s0 = local_fit(np.where(m, a, 0), m, gaussian_kernel(float(sigma)), order)
    return np.where(m & (s0 >= min_support), b, np.nan).astype(np.float32)


def chain_profile(a, m, geometry, ri, cnt, bins, med, lr, whole_share=.90, cells=180):
    """Bridge cut inner rings using shared angular cells up to the first whole ring."""
    check_cancelled()
    cov=cnt/(2*np.pi*(np.arange(len(cnt))+.5)); whole=np.flatnonzero((cov>=whole_share)&(cnt>=12))
    if not len(whole):
        chain=dict(chained_annuli=0,note=f'no annulus holds {whole_share:.0%} of its pixels: medians as observed')
    else:
        first=int(whole[0]); lv=np.log(a[m]); yy,xx=np.nonzero(m); inner=ri<=first+1
        cells=int(np.clip(2*np.pi*first/8,24,cells))     # at least eight pixels per cell on the first whole annulus
        ci=((np.arctan2(yy[inner]-geometry.sun_xy[1],xx[inner]-geometry.sun_xy[0])+np.pi)/(2*np.pi)*cells).astype(int)%cells
        k0=int(ri[inner].min()); nk=first+2-k0; key=(ri[inner]-k0)*cells+ci
        o=np.lexsort((lv[inner],key)); n=np.bincount(key,minlength=nk*cells); ini=np.r_[0,np.cumsum(n)][:-1]
        vs=lv[inner][o]; cmed=np.full(nk*cells,np.nan); good=n>=4; cmed[good]=vs[(ini+n//2)[good]]; cmed=cmed.reshape(nk,cells)
        cad=np.full(nk,np.nan); cad[first-k0]=med[bins==first][0]; chained=0
        for k in range(first-1,k0-1,-1):
            check_cancelled()
            com=np.isfinite(cmed[k-k0])&np.isfinite(cmed[k+1-k0])
            if com.sum()<5: break
            cad[k-k0]=cad[k+1-k0]-np.median(cmed[k+1-k0][com]-cmed[k-k0][com]); chained+=1
        use=np.ones(len(bins),bool)
        for i,b in enumerate(bins):
            if b<first:
                if b>=k0 and np.isfinite(cad[b-k0]): med[i]=cad[b-k0]
                else: use[i]=False
        bins,med,lr=bins[use],med[use],lr[use]
        if len(bins)<8: raise ValueError('radial spline needs at least eight populated annuli')
        chain=dict(first_whole_annulus_px=first,chained_annuli=chained,first_annulus_px=int(bins[0]))
    return bins, med, lr, dict(partial_annuli='chain', **chain)
