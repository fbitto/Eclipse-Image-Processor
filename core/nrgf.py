"""AEL continuous NRGF. Copyright (c) 2026 Pere Guerra Serra.

Adapted from AEL radial.py 1.4.1 (17029c9) and 1.6.1 (13d946a4) (MIT; docs/third-party/AEL-MIT.txt).
Annular statistics are evaluated at each pixel's radius, without image blur.
Undefined/sparse/constant annuli remain NaN, so their layer alpha is zero.
"""
import numpy as np
from scipy.interpolate import CubicHermiteSpline, CubicSpline, PchipInterpolator
from scipy.ndimage import median_filter
from .cancellation import check_cancelled
from .parallelism import map_in_threads
from .ael_achf import display_detail
from .radial_continuous import radial_groups, sample_blocks


def _local_quadratic(y, sigma, x=None, *, degree=2):
    """Value at each node of a local polynomial (quadratic by default) fitted to its neighbours with Gaussian weights (σ in nodes).

    x: node positions in units of the node spacing (default 0, 1, 2…). The window holds the same number of nodes on
    each side, so near the ends it narrows (the end node itself is returned as it is): a window cut on one side would
    bias the value by the profile's third derivative. Constants, straight lines and parabolas come back unchanged;
    with equally spaced nodes, cubics too."""
    if degree not in (2,4):raise ValueError('Local radial polynomial degree must be 2 or 4')
    y = np.asarray(y, np.float64); n = len(y)
    if n < 2 or not sigma > 0:
        return y.copy()
    x = np.arange(n, dtype=np.float64) if x is None else np.asarray(x, np.float64)
    K = max(1, int(np.ceil(3*sigma))); out = np.empty(n)
    for i in range(n):
        check_cancelled()
        k = min(K, i, n-1-i)
        if k == 0:
            out[i] = y[i]; continue
        lo, hi = i-k, i+k+1
        t = x[lo:hi]-x[i]; w = np.sqrt(np.exp(-.5*(t/sigma)**2))
        out[i] = np.linalg.lstsq(np.vander(t, min(degree+1,hi-lo), increasing=True)*w[:, None], y[lo:hi]*w, rcond=None)[0][0]
    return out


def _node_derivatives(y, x):
    """First and second derivative at each node: from the quartic through it and its two neighbours on each side,
    and at the two nodes next to each end of a run from the cubic through the four nearest (a quartic cut on one side
    extrapolates badly). x are the node positions; at least four nodes. Exact for cubics."""
    y = np.asarray(y, np.float64); x = np.asarray(x, np.float64); n = len(y)
    d1, d2 = np.empty(n), np.empty(n)
    for i in range(n):
        check_cancelled()
        w = 5 if (2 <= i <= n-3 and n >= 5) else min(4, n)       # centred quartic inside, cubic near the ends
        lo = min(max(i-w//2, 0), n-w); t = x[lo:lo+w]-x[i]
        c = np.linalg.solve(np.vander(t, w, increasing=True), y[lo:lo+w])
        d1[i], d2[i] = c[1], 2*c[2]
    return d1, d2


# Bound work on full-frame vectors. Never split a reduction across chunks.
_BLOCK = 262144


def _radial_fit(rr, z, step, least=24, distinct=4):
    """Fit one spline across the run. Keep sparse bands and radius ties across block boundaries."""
    size = int(np.floor((rr[-1] - rr[0]) / step)) + 1
    cnt = np.zeros(size, np.int64)
    new = np.zeros(size, np.int64)
    for sl in sample_blocks(len(rr), _BLOCK):
        radii = rr[sl]
        band = np.floor((radii - rr[0]) / step).astype(np.int64)
        first = sl.start == 0 or radii[0] - rr[sl.start - 1] > 1e-3*step
        different = np.r_[first, np.diff(radii) > 1e-3*step]
        cnt += np.bincount(band, minlength=size)
        new += np.bincount(band[different], minlength=size)
    gid, acc, nd, g = np.empty(len(cnt), np.int64), 0, 0, 0
    for i, c in enumerate(cnt):                                  # merge sparse bands into the next
        check_cancelled()
        gid[i] = g; acc += c; nd += new[i]
        if acc >= least and nd >= distinct:
            g += 1; acc = nd = 0
    if acc and g:                                                # a short last group joins the one before
        gid[gid == g] = g-1
    # Accumulate whole groups in their original order so bincount rounds
    # exactly as in the full-array fit, including at the last merged band.
    w = np.bincount(gid, cnt).astype(np.int64)
    n = len(w)
    cuts = np.r_[0, np.cumsum(w)]
    centre = np.empty(n)
    S = np.empty((5, n))
    T = np.empty((3, n))
    i = 0
    while i < n:
        check_cancelled()
        j = np.searchsorted(cuts, cuts[i] + _BLOCK, side='right') - 1
        j = max(i + 1, j)
        sl = slice(cuts[i], cuts[j])
        grp = np.repeat(np.arange(j-i), w[i:j])
        centre[i:j] = np.bincount(grp, rr[sl]) / w[i:j]
        u = (rr[sl] - centre[i:j][grp]) / step
        for k in range(5):
            power = u**k
            S[k, i:j] = np.bincount(grp, power)
            if k < 3:
                T[k, i:j] = np.bincount(grp, z[sl] * power)
        i = j
    A = np.stack([np.stack([S[0], S[1], S[2]], -1), np.stack([S[1], S[2], S[3]], -1), np.stack([S[2], S[3], S[4]], -1)], -2)
    level = T[0]/w
    ok = np.abs(np.linalg.det(A)) > 1e-12*np.maximum(S[0], 1)**3
    if ok.any():
        level[ok] = np.linalg.solve(A[ok], np.stack([T[0], T[1], T[2]], -1)[ok][..., None])[..., 0, 0]
    if n < 4 or np.any(np.diff(centre) <= 0):
        return None
    return CubicSpline(centre, level, bc_type='not-a-knot')


def _covered_cells(r, cx, cy, m, bin_px, nb=360):
    """Count cells with observations or no pixels, excluding cells cut by the frame."""
    h, w = r.shape
    x = (np.arange(w, dtype=np.float64) - cx)[None, :]
    n = int(r.max() / bin_px) + 1
    inside = np.zeros((n, nb), bool)
    seen = np.zeros_like(inside)
    cell = np.empty(r.shape, np.uint16)
    rows = max(1, _BLOCK // w)
    for start in range(0, h, rows):
        check_cancelled()
        sl = slice(start, min(h, start + rows))
        y = (np.arange(sl.start, sl.stop, dtype=np.float64) - cy)[:, None]
        cell[sl] = np.floor((np.arctan2(y, x) + np.pi) / (2 * np.pi) * nb).astype(np.int64) % nb
        ring = np.floor(r[sl] / bin_px).astype(np.int64)
        inside[ring, cell[sl]] = True
        seen[ring[m[sl]], cell[sl][m[sl]]] = True
    edges = -np.pi + 2 * np.pi * np.arange(nb + 1) / nb
    whole = np.ones((n, nb), bool)
    check_cancelled()
    for radius in (np.arange(n) * bin_px, (np.arange(n) + 1) * bin_px):
        ex = cx + radius[:, None] * np.cos(edges)[None, :]
        ey = cy + radius[:, None] * np.sin(edges)[None, :]
        ok = (ex >= -.5) & (ex <= w - .5) & (ey >= -.5) & (ey <= h - .5)
        whole &= ok[:, :-1] & ok[:, 1:]
    sparse = np.pi * bin_px ** 2 * (2 * np.arange(n) + 1) / nb < 6
    return (whole & (seen | ~inside)) | sparse[:, None], cell


# AEL radial.py 1.6.1 (13d946a4), same MIT attribution as above.
def _anchored_chain(terms, whole):
    """The chain terms summed along a run, **anchored on its whole annuli** (since 1.5.0).

    A plain cumulative sum starts at the first annulus of the run. When that end is the cut one — the annuli next to
    an off-centre Moon — whatever the bridging adds there is carried to every annulus beyond, the whole ones
    included: on the author's 2026 canvas (Moon 14 px off the Sun, data up to the limb) the profile drifted until the
    layer read −18 spreads from 1.5 R☉ outwards. Whole annuli need no bridging, so they are the reference: zero on
    them, the sum counted from the nearest whole annulus on either side of a cut stretch (blended linearly across a
    stretch that has whole annuli on both sides). A run with no whole annulus keeps the plain sum."""
    c = np.cumsum(terms)
    idx = np.flatnonzero(whole)
    if not len(idx):
        return c
    out = np.zeros_like(c)
    first, last = idx[0], idx[-1]
    out[:first] = c[:first] - c[first]
    out[last + 1:] = c[last + 1:] - c[last]
    for g in np.flatnonzero(np.diff(idx) > 1):
        a, b = idx[g], idx[g + 1]
        w = (np.arange(a + 1, b) - a) / (b - a)
        out[a + 1:b] = (1 - w) * (c[a + 1:b] - c[a]) + w * (c[a + 1:b] - c[b])
    return out


def _chain_anchor(sets, covered):
    """First genuinely sampled whole annulus; sparse coverage flags alone are insufficient."""
    for i, (_, cells) in enumerate(sets):
        check_cancelled()
        if covered[i].all() and np.unique(cells).size == covered.shape[1]:
            return i
    return None


def _chain_terms(sets, covered, statistic, anchor=None):
    """For each annulus after the first of a run: how much the step of ``statistic`` (in logarithm) from the annulus
    before changes when it is measured on the position-angle cells both annuli cover, instead of on all their pixels.
    Zero where the covered cells do not change, so a run of whole annuli is left exactly as it is; ``None`` if a
    statistic is not positive. Optional anchor fixes the cumulative constant at that node."""
    terms = np.zeros(len(sets))
    for i in range(1, len(sets)):
        check_cancelled()
        if np.array_equal(covered[i - 1], covered[i]):
            continue
        both = covered[i - 1] & covered[i]
        (z0, c0), (z1, c1) = sets[i - 1], sets[i]
        a, b = z1[both[c1]], z0[both[c0]]
        if len(a) < 12 or len(b) < 12:
            continue                                            # nothing shared to bridge the step on
        s = [statistic(v) for v in (a, b, z1, z0)]
        if not all(np.isfinite(s)) or min(s) <= 0:
            return None
        terms[i] = (np.log(s[0]) - np.log(s[1])) - (np.log(s[2]) - np.log(s[3]))
    if anchor is not None:
        terms[0] -= np.cumsum(terms)[anchor]
    return terms



def _continuous_nrgf(img, valid, cx, cy, cutoff, *, bin_px=2., robust=True, min_count=12, smooth_bins=0., partial_annuli='observed', targets=None, diagnostics=None):
    """Evaluate annular mean/spread at the actual radius, without image smoothing.

    Statistical nodes are measured annulus by annulus and interpolated separately across each contiguous run of
    populated annuli. Sparse annuli stay undefined. A zero spread (also one that is zero to rounding, as for a
    constant input) is undefined.

    Each annulus gives a node at the mean radius of its pixels,
    with the profile's slope and curvature removed inside it (both from the neighbouring median nodes). A cubic
    Hermite curve through the nodes gives the mean at every pixel's radius, also inside the end annuli of a run; one
    node moves only the two intervals beside it. The spread,
    measured about it, is interpolated without overshoot and held at the end nodes. Each run is also modelled on its
    logarithm (or on asinh when the profile goes through zero) and keeps the model that fits its pixels better.
    Undefined: a run of fewer than four annuli; an annulus where half the pixels share one value (zeros,
    clipping, integers coarser than the noise); an annulus whose residuals vary with radius only (no angular spread
    above a float32 step of its own values). Nodes are smoothed only if ``smooth_bins`` > 0.
    """
    if partial_annuli not in ('observed', 'chain', 'chain_anchored', 'ael_161'):
        raise ValueError("partial_annuli must be 'observed', 'chain', 'chain_anchored' or 'ael_161'")
    if diagnostics is not None:
        diagnostics['anchor_runs'] = []
    a = np.asarray(img, np.float32)
    y, x = np.ogrid[:a.shape[0], :a.shape[1]]
    r = np.hypot(x-cx, y-cy)
    m = valid
    if cutoff > 0:
        outside = r > cutoff
        m &= outside
        if targets is not None:
            targets &= outside
        del outside
    out = np.full(a.shape, np.nan, np.float32)
    if not m.any():
        return out

    def runs_of(ok):
        populated = np.flatnonzero(ok)
        return [run for run in np.split(populated, np.flatnonzero(np.diff(populated) != 1)+1) if len(run)]

    count, cuts, pos = radial_groups(r, m, bin_px, sort_by_radius=True, block_size=_BLOCK)
    covered = cellof = None
    if partial_annuli != 'observed':
        covered, cell = _covered_cells(r, cx, cy, m, bin_px)
        cellof = cell.ravel()[pos]
        del cell
    # Float32 radii can turn a purely radial ripple into angular signal.
    values, radii = a.ravel()[pos], r.ravel()[pos]
    extra = np.flatnonzero(targets & ~m) if targets is not None else np.empty(0, np.intp)
    extra_r = r.ravel()[extra]
    del r
    extra_bins = np.floor(extra_r / bin_px).astype(np.int64)
    extra_residual = np.full(len(extra), np.nan)
    # 1.3.2. Each annulus gives a node at the mean radius of its own pixels (a node placed at the annulus' centre would
    # be extrapolated from its data where an edge cuts the annulus), with the profile's local slope and curvature
    # removed inside the annulus. Both come from the quartic through the five nearest nodes (the cubic through four
    # next to the ends of a run), refined up to four times. Without the curvature, the node keeps
    # ~I''·<Δr²>/2 (5·10⁻⁴ of the brightness just above the limb of a 60-pixel Sun on r⁻³), which a very clean stack
    # turns into a broad offset of several sigma; a slope measured from the two halves of the annulus itself is
    # thrown off by angular structure, because the halves see different angles. The slope and curvature always come
    # from median nodes, so that with the mean statistic one bright pixel moves only its own node. A run of fewer than
    # four annuli gives no output. A cubic Hermite curve through the nodes, with those slopes, gives the profile at
    # every pixel's radius and moves only the two intervals beside a node (a global spline carried one bright pixel's
    # node to five annuli away); the spread is interpolated without overshoot (PCHIP on its logarithm) and held at
    # the end nodes, so it never dips towards zero. The nodes are not smoothed by default: each averages hundreds of pixels, and a smoothing window bends a
    # profile whose power-law index changes (2.5 sigma on a Baumbach corona, 10 sigma on a 15-pixel Sun at 6 px).
    anchors = np.full(len(count), np.nan); mag = np.full(len(count), np.nan); usable = count >= min_count
    for k in np.flatnonzero(usable):
        check_cancelled()
        seg = slice(cuts[k], cuts[k+1]); z = values[seg].astype(np.float64)
        anchors[k] = float(np.mean(radii[seg], dtype=np.float64))
        mag[k] = float(np.median(np.abs(z)))
        # Ties (zeros, clipping, integers coarser than the noise): with half the pixels on one value the robust
        # spread (MAD) is zero and the node is that value, not the corona.
        med = np.median(z)
        if max(np.mean(z == z.min()), np.mean(z == z.max()), np.mean(z == med)) >= .5:
            usable[k] = False

    def segment(k):
        seg = slice(cuts[k], cuts[k+1])
        return radii[seg].astype(np.float64)-anchors[k], values[seg].astype(np.float64)

    def fwd(tr, x):
        return x if tr[0] == 'lin' else np.log(x) if tr[0] == 'log' else np.arcsinh(x/tr[1])

    def inv(tr, y):
        return y if tr[0] == 'lin' else np.exp(y) if tr[0] == 'log' else tr[1]*np.sinh(y)

    def fit(run, tr):
        """Nodes of one run in the transform tr, their slopes and curvatures; None if a node has no logarithm."""
        n = len(run); s1, s2 = np.zeros(n), np.zeros(n)

        def nodes(stat):
            nd = np.empty(n)
            for i, k in enumerate(run):
                check_cancelled()
                dr, z = segment(k); t = s1[i]*dr+.5*s2[i]*dr**2
                x = z-t if tr[0] == 'lin' else z*np.exp(-t) if tr[0] == 'log' else inv(tr, fwd(tr, z)-t)
                c = stat(x)
                if tr[0] == 'log' and not c > 0:
                    return None
                nd[i] = fwd(tr, c)
            return nd
        # The shape of the profile (slope and curvature) always comes from median nodes, so that with the mean
        # statistic one bright pixel moves only its own node and not the shape of its neighbours'.
        nd = nodes(np.median)
        for _ in range(4):                                      # slope and curvature from the neighbouring nodes
            if nd is None:
                return None
            s1, s2 = _node_derivatives(nd, anchors[run])
            prev, nd = nd, nodes(np.median)
            if nd is not None and np.max(np.abs(nd-prev)) <= 1e-9*np.max(np.abs(nd)):
                break
        if nd is not None and not robust:
            nd = nodes(np.mean)
        return None if nd is None else (nd, s1, s2)

    def smooth(y, run):
        # Only when asked (smooth_bins > 0). A local parabola instead of a plain Gaussian blur: blurring a steep,
        # curved profile biases it (by ~σ²·I''/2: about 1 % of the brightness, half a ring sigma with 2 % structure,
        # 0.2 R☉ above the limb of a 120-pixel Sun with σ = 6 px), which leaves a broad false ring.
        return _local_quadratic(y, smooth_bins, anchors[run]/bin_px) if smooth_bins > 0 else y

    def profile(run, nd, slope):
        y = smooth(nd, run)
        if smooth_bins:
            slope = _node_derivatives(y, anchors[run])[0]
        return CubicHermiteSpline(anchors[run], y, slope)

    def residuals(run, tr, nd, slope, dest):
        curve = profile(run, nd, slope)
        for sl in sample_blocks(len(ru), _BLOCK):
            dest[sl] = au[sl] - inv(tr, curve(ru[sl]))

    def extra_indices(run):
        for sl in sample_blocks(len(extra), _BLOCK):
            bins = extra_bins[sl]
            indices = np.flatnonzero((bins >= run[0]) & (bins <= run[-1]))
            if indices.size:
                yield indices + sl.start

    def spread(res, run):
        """Per annulus: the spread of the residuals about their centre, and their mean square about the profile
        (clipped at five spreads from the centre), which grows with any misfit of the profile."""
        sp, mse = np.full(len(run), np.nan), np.full(len(run), np.nan)
        for i, k in enumerate(run):
            z = res[cuts[k]-cuts[run[0]]:cuts[k+1]-cuts[run[0]]]
            c = np.median(z) if robust else np.mean(z)
            sp[i] = 1.4826*np.median(np.abs(z-c)) if robust else np.std(z)
            mse[i] = np.mean(np.clip(z, c-5*sp[i], c+5*sp[i])**2)
        return sp, mse

    def angular_spread(res, run, au):
        """Per annulus: the spread left once a smooth function of radius is removed: what radius alone cannot explain.
        Two functions are tried and the smaller spread is kept: one through the residuals, in radial bands a tenth of a
        pixel wide, and one through the values (residual plus profile: no kinks where the profile's pieces meet), in
        bands half as wide. Each band holds at least 24 samples at four or more different radii, and gives the value at
        its centre of a parabola fitted inside it; a cubic spline joins them (residuals clipped at five spreads, annulus
        by annulus, when robust). Too coarse to follow angular structure even where pixels at one radius are mirror
        images of each other (a centre on the pixel grid); fine enough to follow, to rounding, the profile's own shape
        and a ripple, a step or a kink a few pixels wide (limits in docs/VALIDATION_1.3.2.md)."""
        lo = cuts[run[0]]
        rr = radii[lo:lo+len(res)]
        z = res.copy()
        if robust:
            for k in run:
                check_cancelled()
                sl = slice(cuts[k]-lo, cuts[k+1]-lo)
                c = np.median(z[sl])
                w = 1.4826*np.median(np.abs(z[sl]-c))
                z[sl] = np.clip(z[sl], c-5*w, c+5*w)
        ang = np.full(len(run), np.inf)
        for step in (.1, .05):
            if step == .05:
                for sl in sample_blocks(len(z), _BLOCK):
                    z[sl] += au[sl] - res[sl]
            curve = _radial_fit(rr, z, step)
            if curve is None:
                fallback = median_filter(z, size=9, mode='nearest')
            for i, k in enumerate(run):
                check_cancelled()
                sl = slice(cuts[k]-lo, cuts[k+1]-lo)
                ez = z[sl] - (fallback[sl] if curve is None else curve(rr[sl]))
                ang[i] = min(ang[i], 1.4826*np.median(np.abs(ez-np.median(ez))) if robust else np.std(ez))
        return ang

    # The profile at every pixel's radius and the spread of each annulus about it. Every run is modelled on its values
    # and on their logarithm (or, when a node is not positive, on asinh(I/s) with s the median size of the nodes:
    # logarithmic where the corona is bright, linear where a subtracted sky takes it through zero), and keeps the
    # model with the smaller mean square misfit, annulus by annulus. An annulus whose residuals, once any function of
    # radius is removed, spread less than one float32 step of its own operands (the median size of its values, and
    # its slope times the radius, the rounding of an input made on a float32 radius map; at least the smallest subnormal) has no angular signal, only
    # rounding or the profile's own shape: no output there.
    eps, tiny = np.finfo(np.float32).eps, float(np.finfo(np.float32).smallest_subnormal)
    resid = np.full(len(values), np.nan); sd2 = np.full(len(count), np.nan); floor = np.full(len(count), np.inf)
    angular = np.full(len(count), np.nan)
    for run in runs_of(usable):
        check_cancelled()
        if len(run) < 4:                                        # the end nodes need four nodes: no output
            continue
        lo, hi = cuts[run[0]], cuts[run[-1]+1]
        au, ru = values[lo:hi].astype(np.float64), radii[lo:hi]
        # Fit only the compact node vectors concurrently. Evaluate full
        # residual images serially, retaining the linear tie break.
        transforms = [('lin', None), ('log', None)]
        fits = map_in_threads(lambda tr: fit(run, tr), transforms,
                              workers=1 if hi-lo < 500_000 else None)
        if fits[1] is None and fits[0] is not None:
            scale = float(np.median(np.abs(fits[0][0])))
            if scale > 0:
                transforms[1] = ('asinh', scale)
                fits[1] = fit(run, transforms[1])
        # Keep the winner directly in the final residual vector, reusing
        # one candidate buffer across transforms. Linear still wins ties.
        res = resid[lo:hi]
        candidate = np.empty_like(res)
        best = None
        for tr, f in zip(transforms, fits):
            if f is None:
                continue
            nd, s1, s2 = f
            residuals(run, tr, nd, s1, candidate)
            sp, mse = spread(candidate, run)
            score = float(np.nansum(np.log(mse+(eps*mag[run])**2+tiny**2)))
            if best is None or score < best[0]:
                best = (score, tr, nd, s1, sp)
                res[:] = candidate
        del candidate
        _, tr, nd, s1, sp = best
        if covered is not None:
            here = cellof[lo:hi]
            pieces = [slice(cuts[k]-lo, cuts[k+1]-lo) for k in run]
            def correction(steps):
                if partial_annuli == 'ael_161':
                    return _anchored_chain(steps, covered[run].all(axis=1))
                return np.cumsum(steps)

            sets = [(au[s], here[s]) for s in pieces]
            anchor = _chain_anchor(sets, covered[run]) if partial_annuli == 'chain_anchored' else None
            terms = _chain_terms(sets, covered[run], np.median if robust else np.mean, anchor)
            profile_defined = terms is not None
            if terms is not None and terms.any():
                nd = fwd(tr, inv(tr, nd)*np.exp(correction(terms)))
                s1 = _node_derivatives(nd, anchors[run])[0]
                residuals(run, tr, nd, s1, res)
                sp, _ = spread(res, run)
            spread_of = ((lambda z: 1.4826*np.median(np.abs(z-np.median(z)))) if robust else np.std)
            terms = _chain_terms([(res[s], here[s]) for s in pieces], covered[run], spread_of, anchor)
            if diagnostics is not None and partial_annuli == 'chain_anchored':
                diagnostics['anchor_runs'].append(dict(first_bin=int(run[0]), last_bin=int(run[-1]),
                    anchor_bin=None if anchor is None else int(run[anchor]),
                    profile_defined=profile_defined, spread_defined=terms is not None))
            if terms is not None and terms.any():
                sp = sp*np.exp(correction(terms))
            del sets
        if extra.size:
            curve = profile(run, nd, s1)
            for evaluate in extra_indices(run):
                extra_residual[evaluate] = a.ravel()[extra[evaluate]] - inv(tr, curve(extra_r[evaluate]))
        sd2[run] = sp
        angular[run] = angular_spread(res, run, au)
        del au
        dIdy = 1. if tr[0] == 'lin' else np.exp(nd) if tr[0] == 'log' else tr[1]*np.cosh(nd)
        floor[run] = eps*(mag[run]+np.abs(s1*dIdy)*anchors[run])+4*tiny
    real = np.isfinite(sd2) & (sd2 > 0) & (angular > floor)
    flat = out.reshape(-1)
    for run in [run for run in runs_of(real) if len(run) >= 4]:
        check_cancelled()
        lo, hi = cuts[run[0]], cuts[run[-1]+1]
        y = smooth(np.log(sd2[run]), run)                       # the spread: shape-preserving, held at the end nodes
        curve = PchipInterpolator(anchors[run], y)
        def write(indices, rr, residual):
            at = np.clip(rr, anchors[run[0]], anchors[run[-1]])
            qq = residual / np.exp(curve(at))
            flat[indices] = np.where(np.isfinite(qq) & (np.abs(qq) < 1e30), qq, np.nan)
        for block in sample_blocks(hi-lo, _BLOCK):
            sl = slice(lo + block.start, lo + block.stop)
            write(pos[sl], radii[sl], resid[sl])
        for evaluate in extra_indices(run):
            write(extra[evaluate], extra_r[evaluate], extra_residual[evaluate])
    return out

def nrgf_normalize(image, cx, cy, radius, valid=None, *, bin_px=2., min_count=12,
                   robust=True, smooth_bins=0., inner_radius=1., partial_annuli='observed', target_valid=None, diagnostics=None):
    """Return signed dimensionless NRGF on a 2D linear image; widths are target px.

    Uses finite observed samples outside inner_radius solar radii.
    Negative/zero sky-subtracted radiance is allowed. No missing data is filled.
    The numerical API retains observed-annulus statistics by default; GUI layers
    use AEL 1.4.1 shared-angle chaining to stabilize partial annuli.
    Mode ael_161 anchors every whole annulus and interpolates across gaps.
    Opt-in chain_anchored references each run to its first genuinely complete
    annulus, falling back to chain when absent. Optional diagnostics receives
    per-run anchor bins (target-pixel radius divided by bin_px) and term validity.
    """
    a = np.asarray(image, dtype=np.float32)
    if a.ndim != 2 or not a.size:
        raise ValueError('NRGF requires a nonempty 2D image')
    if not np.isfinite([cx, cy, radius, bin_px, smooth_bins, inner_radius]).all():
        raise ValueError('NRGF geometry and parameters must be finite')
    if radius <= 0 or bin_px <= 0 or smooth_bins < 0 or inner_radius < 0:
        raise ValueError('NRGF needs positive radius/width and nonnegative smoothing/inner radius')
    if isinstance(min_count, (bool, np.bool_)) or not isinstance(min_count, (int, np.integer)) or min_count < 2:
        raise ValueError('NRGF minimum samples must be an integer >= 2')
    if target_valid is not None and np.shape(target_valid) != a.shape:
        raise ValueError("NRGF target validity must match image")
    mask = np.isfinite(a)
    if valid is not None:
        if np.shape(valid) != a.shape:
            raise ValueError('NRGF validity must match image')
        mask &= np.asarray(valid, bool)
    targets = None if target_valid is None else np.asarray(target_valid, bool) & np.isfinite(a)
    check_cancelled()
    return _continuous_nrgf(a, mask, cx, cy, inner_radius*radius, bin_px=bin_px, min_count=min_count,
                            robust=robust, smooth_bins=smooth_bins, partial_annuli=partial_annuli,
                            targets=targets,
                            diagnostics=diagnostics)


def solar_cutoff(params):
    """Optional solar cutoff in R. With a lunar boundary, default to its support alone."""
    return float(params.get('nrgf_rad', 0 if params.get('limb') else 10)) / 10


def nrgf_layer(image, params, valid=None, targets=None):
    """AEL MAD/tanh display layer for Multiply, using native-pixel ring widths."""
    scale = float(params.get('nrgf_scale', 1.))
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError('NRGF scale must be finite and positive')
    mode = params.get('nrgf_partial_annuli', 'chain')
    diagnostics = {}
    q = nrgf_normalize(image, params['sx'], params['sy'], params['sr'], valid,
                       bin_px=params.get('nrgf_bin_px', 2.)*scale,
                       min_count=params.get('nrgf_min_count', 12),
                       robust=params.get('nrgf_robust', True),
                       smooth_bins=params.get('nrgf_smooth_bins', 0.),
                       inner_radius=solar_cutoff(params), partial_annuli=mode,target_valid=targets,
                       diagnostics=diagnostics)
    good = np.isfinite(q)
    info = dict(input='linear luminance', inner_radius=solar_cutoff(params), partial_annuli=mode, upstream_version='1.4.1',
                upstream_commit='17029c9284748c087adcd0d40241f7e3faf8d778',
                bin_px=params.get('nrgf_bin_px', 2.), target_scale=scale,
                min_count=params.get('nrgf_min_count', 12), robust=params.get('nrgf_robust', True),
                smooth_bins=params.get('nrgf_smooth_bins', 0.),
                profile_evaluation='local cubic Hermite; spread about continuous profile')
    if mode == 'ael_161':
        info.update(operator_revision='ael-multi-anchor', upstream_version='1.6.1',
                    upstream_commit='13d946a4bdc28e4944c6a3ed5fc36fefcc5f7153')
    if mode == 'chain_anchored':
        info.update(operator_revision='eip-chain-anchor-1', anchor_fallback='legacy chain', **diagnostics)
    if not good.any():
        return q, dict(info, undefined=True)
    layer, mapping = display_detail(q, good, statistics=valid if targets is not None else None)
    return layer, dict(info, **mapping)
