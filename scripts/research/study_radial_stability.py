"""Private EIP L7.20–21 experiments. Run from repository root with PYTHONPATH=."""
import argparse
from contextlib import nullcontext
import json
from threading import Lock
from unittest.mock import patch

import numpy as np
import tifffile
from scipy.ndimage import distance_transform_edt

from core import radial_continuous as ranks
from core.layer_engine import blend, LayerEngine
from core.filters import FilterWorker
from core.limb_protection import protected_alpha
from core.linear_export import split_source_channels
from core.memory import IMAGE_MEMORY
from core.statistics_support import statistics_support
from scripts.research.study_elliptical_limb import MASTERS, ROOT, real, path, rms, save, synthetic, table
from scripts.research.study_solar_onset import curve, edges

OUT = ROOT/'l720'
RANKS = dict(current={}, overlap={}, guarded={}, tail={}, robust={}, angular={}, adaptive={}, linear={}, curvature={},
             wide=dict(rhef_bin_px=4.), shoulder=dict(rhef_upsilon=50, rhef_upsilon_high=50))
FOURIER = dict(current={}, reference=dict(fnrgf_mode='legacy'), cubic=dict(normalization_mode='revised'),
               regular=dict(fnrgf_ridge=.1), dense=dict(fnrgf_seg=64),
               wider=dict(fnrgf_smooth=18.), robust=dict(fnrgf_width_func='mad'),
               supported=dict(fnrgf_min_pixels=6), fine=dict(fnrgf_ord=6, fnrgf_mean_tail=.25))
NORMAL = dict(current={}, local=dict(nrgf_smooth_bins=1.5), observed=dict(nrgf_partial_annuli='observed'),
              chain=dict(nrgf_partial_annuli='chain'), anchor=dict(nrgf_partial_annuli='chain_anchored'),
              narrow=dict(nrgf_bin_px=1.), mean=dict(nrgf_robust=False))
CONFIGS = dict(rhef=RANKS, fnrgf=FOURIER, nrgf=NORMAL)
RECIPES = dict(off='off', transition='soft', soft='preset', smooth='short')


def experiment(a, p, method):
    """Substitute only the measured log-quantile table in the private research process."""
    if method not in ('overlap', 'guarded', 'tail', 'robust', 'angular', 'adaptive', 'linear', 'curvature'):
        return nullcontext()
    y, x = np.ogrid[:len(a), :a.shape[1]]
    r = np.hypot(x-p['sx'], y-p['sy']).astype('f4')
    use = statistics_support(a, p) & (r >= p['sr']) & (a > 0)
    ring = (r[use]//2).astype(int)
    ring -= ring.min()
    order = np.argsort(ring)
    log = np.log(a[use].astype('f4')[order])
    angle = np.arctan2(y-p['sy'], x-p['sx'])[use][order]
    sector = (np.degrees(angle) % 360//5).astype(int)
    cuts = np.r_[0, np.cumsum(np.bincount(ring))]
    original = ranks._reference_ranks
    lock = Lock()
    result = None

    def adjust(q):
        out = q.copy()
        good = np.flatnonzero(np.diff(cuts) >= 12)
        assert len(q) == len(cuts)-1
        for run in np.split(good, np.flatnonzero(np.diff(good) != 1)+1):
            if len(run) < 2:
                continue
            for k in run:
                s = slice(cuts[k], cuts[k+1])
                count = np.bincount(sector[s], minlength=72)
                support = np.count_nonzero(count)/72
                if method == 'angular':
                    idx = np.argsort(log[s])
                    w = 1/count[sector[s][idx]]
                    out[k] = np.interp(np.linspace(0, 1, q.shape[1]),
                                       (w.cumsum()-.5*w)/w.sum(), log[s][idx])
                    continue
                # Offset in 2 px annuli. Never bridge a missing or sparse cell.
                width = 1+2*(1-support) if method == 'adaptive' else 1.5
                nodes = run[abs(run-k) <= np.ceil(3*width)]
                offsets = nodes-k
                w = np.exp(-.5*(offsets/width)**2)
                if method in ('linear', 'curvature'):
                    degree = min(len(nodes)-1, 2 if method == 'curvature' else 1)
                    design = np.vander(offsets, degree+1, increasing=True)
                    w = np.linalg.pinv(design*np.sqrt(w[:, None]))[0]*np.sqrt(w)
                estimate = np.average(q[nodes], axis=0, weights=w)
                if method=='guarded':
                    # Weight distribution overlap by variation of upper-tail contrast.
                    spread = q[nodes,-4]-q[nodes,128]
                    strength = np.clip(np.ptp(spread)/np.log(1.5)-1, 0, 1)
                    estimate = q[k]+(estimate-q[k])*strength
                if method=='tail':
                    # Use adjacent distributions only for the upper five percent.
                    t = np.clip((np.linspace(0, 1, len(estimate))-.95)/.04, 0, 1)
                    estimate = q[k]+(estimate-q[k])*t*t*(3-2*t)
                if method=='robust':
                    # Limit influence of extreme bright structures on empirical upper ranks.
                    low, high = q[k,64], q[k,192]
                    estimate = np.minimum(q[k], high+1.5*(high-low))
                out[k] = np.maximum.accumulate(estimate)
        return out

    def evaluate(q, *args):
        nonlocal result
        with lock:
            if result is None:
                result = adjust(q)
        return original(result, *args)
    return patch.object(ranks, '_reference_ranks', evaluate)


def layer(a, p, name, method='current', **kwargs):
    params = dict(p, **kwargs)
    with experiment(a, params, method):
        record = LayerEngine().layer(FilterWorker(), a, params, name)
    alpha = record['alpha']
    assert not alpha[~np.isfinite(a)].any()
    soft = protected_alpha(a, dict(params, limb_width_px=2.5), name, alpha, IMAGE_MEMORY)[:]
    return record['image'], alpha, soft, record['mode']


def render(base, layers, weights, method):
    result = base
    for name, (code, alpha, soft, mode) in layers:
        mask = alpha if method == 'off' else soft
        weight = np.rint(mask*weights[method, name])/65535.
        result = blend(result, code/65535., weight, mode, .4)
    return result


def masks(p, shape):
    return {(key, name): curve(p, shape, recipe, 'continuous' if name == 'fnrgf' else name)
            for key, recipe in RECIPES.items() for name in ('fnrgf', 'rhef')}


def scene(k):
    a, p, b, rgb = real(k)
    params = json.loads((ROOT/'l718/verify'/('J' if k=='J' else 'A')/
                         'wholetiff_PS_layers/recipe.json').read_text())['parameters']
    for key in ('sx','sy','sr','limb','statistics_mask','valid_mask'):
        params[key] = p[key]
    if k in ('Sony','EcMov'):
        params['fnrgf_nbins'] = round(5*p['sr']/14)
    return a, params, b, rgb


def origin(k):
    """Trace the entry of red observations. Exclusion is diagnostic only."""
    from core.prominences import prominence_settings, prominence_layer
    a,p,b,rgb = scene(k)
    y,x = np.ogrid[:len(a), :a.shape[1]]
    r = np.hypot(x-p['sx'], y-p['sy'])
    valid = statistics_support(a,p) & (r>=p['sr'])
    uv = path(a,p)
    start = uv[0].shape[1]//2+58
    _, mask = prominence_layer(rgb,p,prominence_settings(rgb,p,natural=True))
    theta = np.degrees(np.arctan2(y-p['sy'], x-p['sx']))+180
    records = []
    for i in range(int(p['sr']//2)*2, int(p['sr']+40), 2):
        m = valid & (r>=i) & (r<i+2)
        if not m.any():
            continue
        median, top = np.percentile(a[m], [50,99])
        bright = m & (a>=top)
        records.append(dict(radius=i, count=m.sum(), sectors=np.unique(theta[m]//5).size,
                            median=median, p99=top, high=bright.sum(), red=(bright & (mask>0)).sum()))
    table(OUT/k/'origin.csv', records)
    f = layer(a,p,'fnrgf')
    for mode,stat in [('all',valid),('noRed',valid & (mask==0))]:
        mod = layer(a,dict(p,statistics_mask=stat),'rhef')
        z = render(b,[('fnrgf',f),('rhef',mod)],masks(p,a.shape),'smooth')
        profile = z[uv][67-28:67-8+1, start:start+172][::-1].mean(axis=1)
        print(k, mode, '17-18', np.diff(profile)[9]*100, 'peak', abs(np.diff(profile)).max()*100)


def bounds(k):
    """Lower bound on variable layer codes with fixed opacity and switch coordinates."""
    a,p,b,_ = scene(k)
    stack = [(name, layer(a,p,name)) for name in ('fnrgf','rhef')]
    affected = np.logical_or.reduce([z[1]!=z[2] for _,z in stack])
    d = distance_transform_edt(np.isfinite(a))
    i,j = edges((d>0)&(d<32))
    use = affected.flat[i] ^ affected.flat[j]
    i,j = i[use],j[use]
    weights = masks(p, a.shape)
    rows = []
    for key in RECIPES:
        z = render(b, stack, weights, key)
        # Both blends are monotone in base and code on [0,1].
        lo,hi = [render(b, [(name,(np.full_like(code,value),m,soft,mode))
                            for name,(code,m,soft,mode) in stack], weights, key)
                 for value in (0,65535)]
        assert np.all((lo<=z)&(z<=hi))
        gap = np.maximum(0, np.maximum(lo.flat[i]-hi.flat[j],lo.flat[j]-hi.flat[i]))
        actual = abs(z.flat[i]-z.flat[j])
        assert np.all(gap<=actual+1e-10)
        rows.append(dict(recipe=key, n=len(i), base=np.percentile(abs(b.flat[i]-b.flat[j]),99),
                         lower=np.percentile(gap,99), actual=np.percentile(actual,99)))
    table(OUT/k/'bounds.csv', rows)


def onset(k):
    """Fixed switch pairs for alternative starting opacities, including a partial-coverage fit."""
    from core.radial_profile import mask_rows
    a,p,b,_ = scene(k)
    f,r = [layer(a,p,name) for name in ('fnrgf','rhef')]
    d = distance_transform_edt(np.isfinite(a))
    i,j = edges((d>0)&(d<32))
    affected = (f[1]!=f[2]) | (r[1]!=r[2])
    cross = affected.flat[i] ^ affected.flat[j]
    y,x = np.ogrid[:len(a),:a.shape[1]]
    cutoff = abs(np.hypot(x-p['sx'],y-p['sy'])-p['sr'])<4
    near = cutoff.flat[i] & cutoff.flat[j]
    weights = masks(p,a.shape)
    rows = []
    for mode, stack in [('default',[('fnrgf',f),('rhef',r)]),
                        ('regular',[('fnrgf',layer(a,p,'fnrgf',fnrgf_ridge=.1)),('rhef',r)]),
                        ('early',[('fnrgf',layer(a,p,'fnrgf',fnrgf_rad=9)),
                                  ('rhef',layer(a,p,'rhef',rhef_rad=9))])]:
        for start in (0.,.1,.2,.3):
            for name in ('fnrgf','rhef'):
                pts = [[1.,start],[1.05,.4],[1.2,1.],[3.,1.]]
                if name=='fnrgf':
                    pts.append([5.9,0.])
                weights['sweep',name] = mask_rows(p,pts,a.shape[1],0,len(a))/65535.
            for recipe in (('off','transition','soft','smooth','sweep') if start==0 else ('sweep',)):
                z = render(b, stack, weights, recipe)
                change = z-b
                rows.append(dict(mode=mode, start=start, recipe=recipe,
                                 onset=np.percentile(abs(z.flat[i]-z.flat[j])[cross],99),
                                 added=np.percentile(abs(change.flat[i]-change.flat[j])[near],99),
                                 inner=np.percentile(abs(z.flat[i]-z.flat[j]),99)))
    table(OUT/k/'onset.csv',rows)


def run(k, family, choices):
    a, p, base, rgb = scene(k)
    uv = path(a, p)
    mid = uv[0].shape[1]//2
    distance = distance_transform_edt(np.isfinite(a))
    i, j = edges((distance > 0) & (distance < 32))
    u, v = edges((distance >= 32) & (distance < 128))
    weights = masks(p, a.shape)
    fixed = 'fnrgf' if family=='rhef' else 'rhef'
    other = layer(a, p, fixed)
    # Freeze switches against the original FNRGF/RHEF combination, including NRGF substitutions.
    control = layer(a, p, 'fnrgf') if family=='nrgf' else None
    rows, strips = [], []
    folder = OUT/k
    for method, params in choices.items():
        active = layer(a, p, family, method, **params)
        name = 'fnrgf' if family == 'nrgf' else family
        layers = [(name, active), (fixed, other)]
        if fixed == 'fnrgf':
            layers.reverse()
        if method == 'current':
            original = active[1]
            baseline = control or active
            affected = (baseline[1] != baseline[2]) | (other[1] != other[2])
            cross = affected.flat[i] ^ affected.flat[j]
            if k in ('A','J') and family != 'nrgf':
                for label, item in layers:
                    file = '04_RHEF_Overlay' if label == 'rhef' else '03_FNRGF_Multiply'
                    img = tifffile.imread(ROOT/'l718/verify'/k/'wholetiff_PS_layers'/(file+'.tif'))
                    np.testing.assert_array_equal(item[0], img[...,0])
                    np.testing.assert_array_equal(item[2], img[...,3])
        for recipe in RECIPES:
            z = render(base, layers, weights, recipe)
            ribbon = z[uv][67-32:67][::-1]
            region = ribbon[7:28, mid+58:mid+230]
            steps = np.diff(region.mean(1))
            sectors = np.stack([s.mean(1) for s in np.array_split(ribbon[4:],12,axis=1)])
            grad = abs(z.flat[i]-z.flat[j])
            change = z-base
            rows.append(dict(field=k, layer=family, method=method, recipe=recipe,
                             canon=steps[9], peak=abs(steps).max(), worst=abs(np.diff(sectors)).max(),
                             angular=sectors.mean(1).std(), inner=np.percentile(grad,99),
                             onset=np.percentile(grad[cross],99) if cross.any() else np.nan,
                             outer=rms(change.flat[u]-change.flat[v]),
                             clip=((z.flat[i]>=1)|(z.flat[i]<=0)).sum(),
                             changed=(active[1]!=original).sum()))
            if recipe=='smooth':
                if method=='current':
                    initial = ribbon.copy()
                strips.append(np.vstack([ribbon, .5+6*(ribbon-initial)])[:,mid-50:mid+390])
    table(folder/(family+'.csv'), rows)
    save(folder/(family+'.png'), np.vstack(strips))


def paired(k, family, choices):
    """Exposure halves use distinct samples, shared transforms and fixed base presentation."""
    a,p,b,_ = scene(k)
    inputs = [split_source_channels(np.load(ROOT/'l714'/k/(label+'.npy')))[0]
              for label in ('left','right')]
    d = distance_transform_edt(np.isfinite(a))
    common = np.isfinite(inputs).all(0) & (d>0) & (d<32)
    i,j = edges(common)
    weights = masks(p, a.shape)
    rows = []
    for method, params in choices.items():
        halves = [layer(v, dict(p, valid_mask=np.isfinite(v)), family, method, **params) for v in inputs]
        for recipe in RECIPES:
            name = 'fnrgf' if family=='nrgf' else family
            x,y = [render(b, [(name,z)], weights, recipe) for z in halves]
            delta = x-y
            rows.append(dict(method=method, recipe=recipe, n=common.sum(), rms=rms(delta[common]),
                             gradient=rms(delta.flat[j]-delta.flat[i]),
                             tail=np.percentile(abs(delta[common]),99)))
    table(OUT/k/(family+'_pairs.csv'), rows)


def truth(family, choices):
    rows = []
    for case in ('flat','radial','circle','tilted','shift','moving','irregular','knot'):
        for seed in (0, 720, 721):
            a,p,hole = synthetic(case, seed)
            if case=='knot':
                y,x = np.ogrid[:len(a),:a.shape[1]]
                a += 2*np.exp(-((x-96)**2+(y-175)**2)/35)
            cut = np.where(hole, np.nan, a)
            d = distance_transform_edt(~hole)
            y,x = np.ogrid[:len(a),:a.shape[1]]
            # Known conservative coverage with a moving partial arc.
            safe = d > 5+4*np.sin(3*np.arctan2(y-175.5,x-175.5))
            q = dict(p, statistics_mask=safe)
            p.update(fnrgf_mode='continuous', fnrgf_nbins=26, normalization_mode='compatible')
            q.update(p)
            weight = masks(p, a.shape)
            i,j = edges((d>0)&(d<32))
            name = 'fnrgf' if family=='nrgf' else family
            for method, params in choices.items():
                full = layer(a, p, family, method, **params)
                partial = layer(cut, q, family, method, **params)
                for recipe in RECIPES:
                    ref = render(a, [(name,full)], weight, recipe)
                    z = render(a, [(name,partial)], weight, recipe)
                    expected = ref.flat[j]-ref.flat[i]
                    actual = z.flat[j]-z.flat[i]
                    strong = abs(expected)>.005
                    rows.append(dict(case=case, seed=seed, method=method, recipe=recipe,
                                     error=rms((z-ref).flat[i]), gradient=rms(actual-expected),
                                     polarity=np.mean(expected[strong]*actual[strong]>0) if strong.any() else 1.,
                                     clip=(z.flat[i]>=1).sum(), halo=np.percentile(abs((z-ref).flat[i]),99)))
    table(OUT/(family+'_truth.csv'), rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['real','truth','pairs','origin','bounds','onset'])
    parser.add_argument('--family', choices=CONFIGS, default='rhef')
    args = parser.parse_args()
    family = args.family
    choices = CONFIGS[family]
    if args.stage == 'truth':
        OUT.mkdir(exist_ok=True, parents=True)
    else:
        for key in MASTERS:
            (OUT/key).mkdir(exist_ok=True, parents=True)
    if args.stage=='onset':
        for k in MASTERS:
            onset(k)
    elif args.stage=='bounds':
        for k in MASTERS:
            bounds(k)
    elif args.stage=='origin':
        for k in ('A','J'):
            origin(k)
    elif args.stage=='pairs':
        for k in ('A','J'):
            paired(k, family, choices)
    elif args.stage=='real':
        for k in MASTERS:
            run(k, family, choices)
    else:
        truth(family, choices)
