"""L7.26 offline EIP diagnostics. Uses the verified native crop archives, never edits a master."""
import argparse
import csv
import numpy as np

from core.cancellation import check_cancelled
from scripts.research import study_emission_confidence as c
from scripts.research.study_radial_stability import statistics_support

OUT = c.ROOT/'l726'


def ratio(value, mass):
    """No measurement when the normalizing weight is absent."""
    return np.divide(value, mass, out=np.full_like(value, np.nan, dtype='f4'), where=mass > 0)


def registration(key):
    """Split-sector displacement proxy in px. Unlinked exposures have no precision estimate."""
    links = {}
    with (c.ROOT/'l713-20261230'/key/'pooled.csv').open() as stream:
        for row in csv.DictReader(stream):
            if (row['band'] == 'broad' and row['split'] and float(row['ncc']) >= .45
                    and float(row['reverse']) <= .75 and float(row['margin']) >= .025):
                for endpoint in ('i', 'j'):
                    links.setdefault(int(row[endpoint]), []).append(float(row['split']))
    return {i: np.median(values) for i, values in links.items()}


def decompose(w, values):
    """Frame × two adjacent positions × rays. Split change into shared and exchanged mass."""
    if w.shape != values.shape or w.ndim != 3 or w.shape[1] != 2:
        raise ValueError('Expected paired weights and intensities')
    if not np.isfinite(w).all() or (w < 0).any() or not np.isfinite(values[w > 0]).all():
        raise ValueError('Invalid exposure observations')
    mass = w.sum(axis=0, dtype=float)
    if (mass <= 0).any():
        raise ValueError('Both members must be observed')
    shares = w/mass
    signal = np.where(w > 0, values, 0.).astype(float)
    common = shares.min(axis=1)
    retained = (common*(signal[:, 1]-signal[:, 0])).sum(axis=0)
    changed = (shares-common[:, None])*signal
    exchange = changed[:, 1].sum(axis=0)-changed[:, 0].sum(axis=0)
    return retained, exchange, 1-common.sum(axis=0)


def diagnostics(key):
    a, p, _, rgb = c.scene(key)
    target = OUT/key
    with np.load(target/'history.npz') as history:
        swept = history['swept']
        maps = dict(observed=np.isfinite(a), swept=swept, eligible=p['statistics_mask'])
        for field in ('counts', 'diversity'):
            data = np.full(a.shape, np.nan, 'f4')
            data[swept] = history[field]
            maps[field] = data
    if key not in ('A', 'J'):
        np.savez(target/'maps.npz', **maps)
        return
    folder = c.ROOT/'l714'/key
    with np.load(folder.parent/('Audit'+key)/'data.npz') as audit:
        np.testing.assert_array_equal(audit['rgb'], rgb)
        np.testing.assert_array_equal(audit['swept'], swept)
        for k in ('visible', 'saturated', 'low', 'defects', 'frames', 'diversity', 'peak', 'effective'):
            field = 'counts' if k == 'frames' else k
            if field in ('counts', 'diversity'):
                np.testing.assert_array_equal(maps[field][swept], audit[k][swept])
            maps[field] = audit[k]
    with np.load(c.ROOT/'l724'/key/'replay.npz') as replay:
        np.testing.assert_array_equal(replay['counts'], maps['counts'])
        np.testing.assert_allclose(replay['effective'], maps['effective'], rtol=2e-6)
        halves = replay['halves']
    reg = registration(key)
    records = c.frames(folder)
    maps['occulted'] = len(records)-maps.pop('visible')
    accum = np.zeros((*a.shape, 9), float)
    uv = c.path(a, p)
    mid = uv[0].shape[1]//2
    pair = tuple(t[[50, 49], mid+58:mid+230] for t in uv)
    weights, greens = [], []
    for index, row in records.items():
        check_cancelled()
        sample = c.sample(folder, index)
        weights.append(sample['w'][pair])
        greens.append(sample['rgb'][pair][..., 1])
        for start in range(0, len(a), 128):
            s = slice(start, start+128)
            z = accum[s]
            w = sample['w'][s].astype(float)
            assert not (sample['sat'][s] & (w > 0)).any()
            values = np.where((w > 0)[..., None], sample['rgb'][s], 0.)
            z[..., 0] += w
            z[..., 1:4] += w[..., None]*values
            if float(row['exposure']) <= .004:
                z[..., 4] += w
                z[..., 5+int(row['half'])] += w
            if index in reg:
                z[..., 7] += w
                z[..., 8] += w*reg[index]
    mass = accum[..., 0]
    valid = mass > 0
    np.testing.assert_array_equal(valid, maps['observed'])
    np.testing.assert_allclose(accum[..., 1:4][valid]/mass[valid, None], rgb[valid], atol=.005, rtol=2e-6)
    maps['short'] = ratio(accum[..., 4], mass)
    maps['linked'] = ratio(accum[..., 7], mass)
    maps['registration_px'] = ratio(accum[..., 8], accum[..., 7])
    left, right = halves[..., 1]
    for h in range(2):
        np.testing.assert_array_equal(accum[..., 5+h] > 0, np.isfinite(halves[h]).all(2))
    maps['disagreement'] = ratio(2*abs(left-right), abs(left)+abs(right))
    for k in ('peak', 'effective'):
        maps[k][~valid] = np.nan
    np.savez(target/'maps.npz', **maps)
    print(key, 'linked frames', len(reg), 'two short halves', np.isfinite(maps['disagreement']).sum())
    w, g = np.array(weights), np.array(greens)
    common, exchange, delta = decompose(w, g)
    actual = rgb[pair][..., 1].astype(float)
    np.testing.assert_allclose(common+exchange, actual[1]-actual[0], atol=.01+4e-6*abs(actual).max())
    c.table(target/'rays.csv', [dict(ray=i, common=u, exchange=v, turnover=t, changed=flag,
                                     green17=x, green18=y) for i,(u,v,t,flag,x,y) in enumerate(
        zip(common, exchange, delta, ((w[:, 0]>0) != (w[:, 1]>0)).any(0), *actual))])
    y, x = np.ogrid[:len(a), :a.shape[1]]
    r = np.hypot(x-p['sx'], y-p['sy'])
    use = statistics_support(a, p) & (r >= p['sr'])
    rows = []
    for start in range(int(p['sr']//2)*2, int(p['sr']+40), 2):
        ring = use & (r >= start) & (r < start+2)
        if not ring.any():
            continue
        top = np.percentile(a[ring], 99)
        high = ring & (a >= top)
        rows.append(dict(start=start, p99=top, n=high.sum(), ring_share=np.median(maps['short'][ring]),
                         **{k: np.median(maps[k][high]) for k in ('short','effective','peak','saturated','occulted')}))
    c.table(target/'tails.csv', rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=c.MASTERS)
    parser.add_argument('settings', help='CoronaHDR companion of the archived master')
    args = parser.parse_args()
    c.OUT = OUT
    (OUT/args.key).mkdir(parents=True, exist_ok=True)
    c.verify_source(args.key, args.settings)
    diagnostics(args.key)
