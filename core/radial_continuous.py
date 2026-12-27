"""Global continuous radial ranks, using measured positive samples only.

Quantile distributions are interpolated, not image pixels. Inspired by AEL's
continuous radial statistics (Pere Guerra Serra, MIT); the reference-precision
path adapts ael/radial.py through AEL 1.4.1 (17029c9), with attribution in
docs/third-party/AEL-MIT.txt. The numerical API keeps its float64 default.
Output units are ranks [0, 1]; undefined pixels are NaN.
"""
from .cancellation import check_cancelled
from .parallelism import filter_cpu_budget, map_in_threads
import numpy as np


BLOCK_SIZE = 65536
MAX_WORKERS = 4


def scratch_bytes(pixels, *, table_bytes=None):
    """Allow for sample sorting and bounded per-worker interpolation, including ties."""
    blocks = 256 * min(pixels, BLOCK_SIZE * MAX_WORKERS)
    if table_bytes is not None:
        # Sort keys, order, sample and target vectors coexist with the
        # quantile table. Interpolation begins after sorting storage is freed.
        return (96 * pixels + table_bytes + blocks) * 5 // 4
    return 128 * pixels + blocks


def rhef_continuous_normalize(image, radii, bin_px=2., application_radius=0.,
                              valid=None, min_count=12, quantile_count=257, target_valid=None,
                              reference_precision=False, position_angles=None):
    """Ranks on observed positive samples; reference_precision selects AEL float32 arithmetic."""
    dtype = np.float32 if reference_precision else np.float64
    a = np.asarray(image, dtype=dtype)
    r = np.asarray(radii, dtype=dtype)
    if a.ndim != 2 or a.shape != r.shape or not a.size:
        raise ValueError("Image and radii must be matching nonempty 2D arrays")
    if target_valid is not None and np.shape(target_valid) != a.shape:
        raise ValueError("RHEF target validity must match image")
    if not np.isfinite([bin_px, application_radius]).all() or bin_px <= 0 or application_radius < 0:
        raise ValueError("Invalid radial bounds")
    if not isinstance(min_count, (int, np.integer)) or min_count < 2:
        raise ValueError("Minimum population must be an integer >= 2")
    if not isinstance(quantile_count, (int, np.integer)) or quantile_count < 3:
        raise ValueError("At least three quantiles are required")
    mask = np.isfinite(a) & (a > 0) & np.isfinite(r) & (r >= application_radius)
    if valid is not None:
        if np.shape(valid) != a.shape:
            raise ValueError("Valid mask must match image")
        mask &= np.asarray(valid, dtype=bool)
    if position_angles is not None and np.shape(position_angles) != a.shape:
        raise ValueError("RHEF position angles must match image")
    out = np.full(a.shape, np.nan, dtype=dtype)
    ids = np.flatnonzero(mask)
    if not ids.size:
        return out
    rr = r.ravel()[ids]
    bins = np.floor(rr / bin_px).astype(np.int64)
    first = bins.min()
    bins -= first
    del rr
    counts = np.bincount(bins)
    table = np.full((len(counts), quantile_count), np.nan, dtype=dtype)
    order = np.argsort(bins, kind="stable")
    cuts = np.r_[0, np.cumsum(counts)]
    values = np.log(a.ravel()[ids])
    probabilities = np.linspace(0, 1, quantile_count)
    for k in np.flatnonzero(counts >= min_count):
        check_cancelled()
        table[k] = np.quantile(values[order[cuts[k]:cuts[k + 1]]], probabilities)
    del values, order, bins, mask
    if target_valid is not None:
        targets = np.asarray(target_valid, bool) & np.isfinite(a) & (a > 0) & np.isfinite(r) & (r >= application_radius)
        ids = np.flatnonzero(targets)
        del targets
    # Sparse rings never validate adjacent cells. Cache the support before
    # replacing undefined quantiles with zero for the weighted sums.
    populated = np.isfinite(table[:, 0])
    np.nan_to_num(table, copy=False)
    angles = None if position_angles is None else np.asarray(position_angles, np.float32).ravel()
    flat_a, flat_r = a.ravel(), r.ravel()

    def interpolate(start):
        check_cancelled()
        use = ids[start:start + BLOCK_SIZE]
        radii_block = flat_r[use]
        bins = np.floor(radii_block / bin_px).astype(np.int64) - first
        eligible = (bins >= 0) & (bins < len(counts))
        eligible &= populated[np.clip(bins, 0, len(counts)-1)]
        if not eligible.any():
            return
        use = use[eligible]
        position = np.clip(radii_block[eligible] / bin_px - .5 - first, 0, len(counts) - 1)
        left = np.floor(position).astype(int)
        right = np.minimum(left + 1, len(counts) - 1)
        weight = position - left
        wl = (1 - weight) * populated[left]
        wr = weight * populated[right]
        mass = wl + wr
        # At exact node positions the current cell is always populated.
        good = mass > 0
        use, left, right, wl, wr, mass = (v[good] for v in (use, left, right, wl, wr, mass))
        values = np.log(flat_a[use])
        if reference_precision:
            # Preserve AEL's four angular terms even globally: float32 accumulation changes rounding.
            wa = (np.zeros(len(use), dtype=np.float32) if position_angles is None else
                  (angles[use] % 360)/360)
            weights = ((1-weight[good])*(1-wa), (1-weight[good])*wa,
                       weight[good]*(1-wa), weight[good]*wa)
            nodes = (left, left, right, right)
            mass = np.zeros(len(use),np.float32)
            weights = tuple(w*populated[node] for node,w in zip(nodes,weights))
            for w in weights:
                mass += w
            np.maximum(mass, 1e-12, out=mass)
            out.ravel()[use] = _reference_ranks(table, values, left, right, weights, mass)
            return

        def threshold(index):
            return (table[left, index] * wl + table[right, index] * wr) / mass

        def insertion(side):
            lo = np.zeros(len(use), dtype=int)
            hi = np.full(len(use), quantile_count, dtype=int)
            for _ in range(int(quantile_count).bit_length()):
                check_cancelled()
                mid = (lo + hi) // 2
                value = threshold(np.minimum(mid, quantile_count - 1))
                active = lo < hi
                advance = value <= values if side == "right" else value < values
                lo = np.where(active & advance, mid + 1, lo)
                hi = np.where(active & ~advance, mid, hi)
            return lo

        lower, upper = insertion("left"), insertion("right")
        k = np.clip(lower - 1, 0, quantile_count - 2)
        lo, hi = threshold(k), threshold(k + 1)
        fraction = np.divide(values - lo, hi - lo,
                             out=np.zeros(len(use)), where=hi > lo)
        ranks = (k + np.clip(fraction, 0, 1)) / (quantile_count - 1)
        # Exact ties take the midpoint of their quantile interval. In particular
        # a constant distribution maps to .5, independently of its population.
        ties = upper > lower
        ranks[ties] = (lower[ties] + upper[ties] - 1) / (2 * (quantile_count - 1))
        out.ravel()[use] = ranks
    map_in_threads(interpolate, range(0, ids.size, BLOCK_SIZE), workers=min(MAX_WORKERS, filter_cpu_budget()))
    return out


def _reference_ranks(table, values, left, right, weights, mass):
    """Preserve the AEL float32 addition order, including exact quantile ties."""
    last = table.shape[1] - 1

    def threshold(index, left, right, weights, mass):
        result = np.zeros(len(left), np.float32)
        for node, (w1, w2) in ((left, weights[:2]), (right, weights[2:])):
            quantiles = table[node, index]
            result += quantiles * w1
            result += quantiles * w2
        return result / mass

    def inverse(values, left, right, weights, mass, inclusive):
        lo = np.zeros(len(values), dtype=int)
        hi = np.full(len(values), last, dtype=int)
        tied = np.zeros(len(values), bool)
        for _ in range((last - 1).bit_length()):
            check_cancelled()
            mid = (lo + hi) // 2
            pivot = threshold(mid, left, right, weights, mass)
            if not inclusive:
                tied |= values == pivot
            above = values >= pivot if inclusive else values > pivot
            lo = np.where(above, mid, lo)
            hi = np.where(above, hi, mid)
        vl = threshold(lo, left, right, weights, mass)
        vh = threshold(hi, left, right, weights, mass)
        fraction = np.clip((values - vl) / np.maximum(vh - vl, 1e-12), 0, 1)
        rank = (lo + fraction * (hi - lo)) / last
        tied |= vh == vl
        return np.where(vh == vl, (hi if inclusive else lo) / last, rank), tied

    # Strict and inclusive searches diverge only at equal thresholds.
    ranks, tied = inverse(values, left, right, weights, mass, False)
    if tied.any():
        upper, _ = inverse(values[tied], left[tied], right[tied],
                           tuple(w[tied] for w in weights), mass[tied], True)
        ranks[tied] = (ranks[tied] + upper) / 2
    flat = threshold(last, left, right, weights, mass) == threshold(0, left, right, weights, mass)
    return np.where(flat, .5, ranks)
