"""L7.18. Run with PYTHONPATH=. after the private L7.15–17 studies."""
import csv
from pathlib import Path
import sys

from scripts.research.study_lunar_limb import parameters, requests, LayerEngine, FilterWorker, variants
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter

from core.eclipse_geometry import fit_gap
from core.layer_engine import blend
from core.limb_protection import protected_alpha
from core.memory import IMAGE_MEMORY
from core.presentation_edges import black_edge_alpha, finish_presentation
from core.prominence_inspection import _ribbon
from core.prominences import prominence_settings, prominence_layer, composite_prominences

ROOT = Path('artifacts')
OUT = ROOT/'l718'
MASTERS = ('A','J','Sony','EcMov')
BANDS = (0, 2, 5, 10, 20, 50)


def save(path, values):
    pixels = np.rint(np.clip(values, 0, 1)*255).astype('u1')
    if not cv2.imwrite(str(path), pixels if pixels.ndim == 2 else pixels[..., ::-1]):
        raise OSError(path)


def table(file, rows):
    with file.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def real(key):
    with np.load(ROOT/'l715'/key/'source.npz') as data:
        a, b, axes, solar, support = (data[k] for k in ('a','b','axes','solar','stats'))
    np.testing.assert_array_equal(support, np.load(ROOT/'l717'/key/'coverage.npy'))
    rgb = np.load(ROOT/'l716'/key/'rgb.npy')
    p = parameters(solar, a.shape, 6)
    p.update(valid_mask=np.isfinite(a), statistics_mask=support, limb=dict(mode='contour', axes=axes.tolist()))
    return a, p, b, rgb


def operators(a, p, names=None):
    engine, worker = LayerEngine(), FilterWorker()
    if names is None:
        names = ('fnrgf', 'continuous', 'nrgf', 'rhef', 'legacy_rhef', 'nafe', 'limb_aware',
                 'wow', 'plain', 'bilateral', 'mgn', 'tangential', 'larson_sekanina', 'log_ls',
                 'adaptive', 'adaptive_67', 'ael_iso_01', 'ael_iso_04', 'ael_angular_4')
    for family, variant, settings, _ in requests(p):
        options = list(variants(family, variant, settings, True))
        if variant == 'adaptive':
            options.append(('adaptive_67', dict(settings, achf_kernel=67, achf_threshold=10,
                                                achf_threshold_mode='relative')))
        for label, params in options:
            if label not in names:
                continue
            result = engine.layer(worker, a, params, family, variant)
            mask = result['alpha']
            assert not mask[~np.isfinite(a)].any()
            soft = protected_alpha(a, dict(params, limb_width_px=2.5), family, mask, IMAGE_MEMORY)[:]
            yield label, result['image'], mask, soft, result['mode']


def path(a, p):
    _, contour = fit_gap(a)
    x, y = _ribbon(p, contour)
    if x.min()<0 or y.min()<0 or x.max()>=a.shape[1] or y.max()>=a.shape[0]:
        raise ValueError('Need a complete 68 px exterior for the research strip')
    return y, x


def rms(z):
    return float(np.mean(z**2)**.5) if z.size else np.nan


def pct(z, q=99):
    return float(np.percentile(z,q)) if z.size else np.nan


def metrics(values, valid, reference, alpha, base, **tag):
    """Normal differences only between adjacent observed ribbon rows (nearest pixel), distance in native px."""
    v = values-base
    error = values-reference
    pairs = valid[1:] & valid[:-1]
    normal = np.diff(v,axis=0)
    for lo,hi in zip(BANDS,BANDS[1:]):
        rows = slice(67-hi,67-lo)
        ok = valid[rows]
        use = pairs[rows]
        z = v[rows][ok]
        sectors = [np.mean(g[m]) for g,m in zip(np.array_split(v[rows],12,1),
                   np.array_split(ok,12,1)) if m.any()]
        profile = [np.mean(row[m]) for row,m in zip(v[rows],ok) if m.any()]
        yield dict(**tag, start=lo,stop=hi,n=z.size,active=(alpha[rows][ok]>0).sum(),
                   dark=pct(z,1),bright=pct(z),normal99=pct(abs(normal[rows][use])),
                   sector_sd=np.std(sectors) if sectors else np.nan,
                   band=np.ptp(profile) if profile else np.nan,
                   rms=rms(z),error=rms(error[rows][ok]),
                   clipping=((values[rows][ok]>=1)|(values[rows][ok]<=0)).sum())


def synthetic(case, seed):
    """The Sun, radial law and signal stay fixed as the lunar silhouette changes."""
    y,x = np.indices((352,352),dtype=float)
    radius = 73.
    cx,cy = 175.5,175.5
    dx,dy = x-cx,y-cy
    theta,r = np.arctan2(dy,dx),np.hypot(dx,dy)
    radial = .64*(np.maximum(r/radius,.85))**-2.7
    signal = radial*(1+.1*np.sin(theta*13)+.03*np.cos(theta*87)+.015*np.cos(1.7*dx+.3*dy))
    signal += .28*np.exp(-((dx+76)**2+(dy-4)**2)/20)
    if case=='flat':
        signal = np.full_like(r,.4)
    if case=='radial':
        signal = radial
    if seed:
        signal += np.random.default_rng(seed).standard_normal(r.shape)*.003
    major,minor,angle,offset = dict(circle=(73,73,0,0),tilted=(76,68,37,0),shift=(74,72,108,14),
        moving=(73,64,117,6),irregular=(76,69,55,7)).get(case,(75,72,107,3))
    u,v = dx+offset,dy-offset*.25
    rot = np.deg2rad(angle)
    c,s = np.cos(rot),np.sin(rot)
    ellipse = np.hypot((u*c+v*s)/major,(v*c-u*s)/minor)
    hole = ellipse <= (1+.024*np.sin(17*np.arctan2(v,u)) if case=='irregular' else 1.)
    if case=='moving':
        hole = np.maximum(np.hypot(u-9,v-4),np.hypot(u+9,v+4))<=radius
    p = parameters((cx,cy,radius),signal.shape,4)
    p.update(limb=dict(mode='contour',axes=[cx-offset,cy+offset*.25,major,minor,angle]))
    return signal.astype('f4'), p, hole


def truth():
    out = OUT/'truth'
    out.mkdir(exist_ok=True)
    records, noise = [], []
    for case in ('flat','radial','circle','tilted','shift','moving','irregular'):
        previous = {}
        for seed in ((0,) if case=='flat' else (0,101,102)):
            print(case,seed,flush=True)
            a,p,hole = synthetic(case, seed)
            cut = np.where(hole, np.nan, a)
            uv = path(cut,p)
            valid = ~hole[uv]
            base = a[uv].astype(float)
            for original, masked in zip(operators(a,p), operators(cut,p),strict=True):
                key, raw, full, _, mode = original
                label, code, alpha, soft, _ = masked
                assert label==key
                reference = blend(base,raw[uv]/65535.,full[uv]/65535.,mode,.4)
                for method, weights in [('off',alpha),('soft',soft)]:
                    z = blend(base,code[uv]/65535.,weights[uv]/65535.,mode,.4)
                    tag = dict(case=case,seed=seed,layer=key,method=method)
                    records.extend(metrics(z,valid,reference,weights[uv],base,**tag))
                    active = valid & (np.arange(len(valid))[:,None]>=51) & (np.arange(len(valid))[:,None]<67)
                    if seed==0:
                        previous[key, method] = z,base
                    else:
                        clean,clean_base = previous[key,method]
                        noise.append(dict(**tag,amplification=rms((z-clean)[active])/rms((base-clean_base)[active])))
        table(out/'normal.csv',records)
        if noise:
            table(out/'noise.csv',noise)


def first_index(mask):
    return np.where(mask.any(axis=0),mask.argmax(axis=0),len(mask))


def origins(mask,valid,stats,solar):
    # First observed ray sample is the reference. Never call an inactive alpha missing RGB.
    active = mask>0
    start = first_index(valid)
    begin = first_index(active)
    gap = (begin-start)[begin<len(mask)]
    switch = active[1:] ^ active[:-1]
    observed = valid[1:] & valid[:-1]
    near_sun = (solar[1:]>=0) ^ (solar[:-1]>=0)
    coverage = stats[1:] ^ stats[:-1]
    cross = switch & observed
    return dict(observed_edges=int(cross.sum()), solar_edges=int((cross & near_sun).sum()),
                support_edges=int((cross & coverage).sum()),gap50=pct(gap,50),gap99=pct(gap),
                no_response=int((begin==len(mask)).sum()), lost=int((active[:-1]&~active[1:]&observed).sum()))


def audit(key):
    a,p,b,rgb = real(key)
    out = OUT/key
    out.mkdir(exist_ok=True)
    uv = path(a,p)
    y,x = uv
    v = np.isfinite(a[uv])
    sup = p['statistics_mask'][uv]
    solar = np.hypot(x-p['sx'],y-p['sy'])-p['sr']
    base = b[uv]
    edge = black_edge_alpha(a,geometry=p)[uv]
    selection = prominence_settings(rgb,p,0,.65,natural=True)
    image, red = prominence_layer(rgb,p,selection,masked_only=True)
    blend_red = composite_prominences(finish_presentation(base,edge),image[uv],red[uv])
    curves = [v, sup, solar>=0, base,finish_presentation(base,edge),red[uv]/65535.]
    save(out/'source.png',np.vstack([np.repeat(item[...,None],3,axis=-1) for item in curves]+[blend_red]))
    # Record disconnected missing islands in the original input separately from the main gap.
    _, comp, boxes, _ = cv2.connectedComponentsWithStats((~np.isfinite(a)).astype('u1'))
    lunar = comp[round(p['limb']['axes'][1]),round(p['limb']['axes'][0])]
    print(key,'missing components',len(boxes)-1,'lunar',boxes[lunar],
          'others',np.delete(boxes,[0,lunar],axis=0)[:6], 'zero pixels',np.sum(a==0),flush=True)
    rows, onsets = [], []
    for label, code, alpha, soft, mode in operators(a,p):
        if label not in ('legacy_rhef', 'log_ls', 'adaptive_67'):
            with np.load(ROOT/'l715'/key/(label+'.npz')) as file:
                for k,plane in zip(('code','mask','soft'),(code,alpha,soft)):
                    np.testing.assert_array_equal(file[k],plane)
        img = code[uv]/65535.
        bands = []
        for method, weights in [('off',alpha),('soft',soft)]:
            m = weights[uv]
            z = blend(base,img,m/65535.,mode,.4)
            onsets.append(dict(layer=label,method=method,**origins(m[::-1],v[::-1],sup[::-1],solar[::-1])))
            rows.extend(metrics(z,v,base,m,base,layer=label,method=method))
            bands += [m/65535.,finish_presentation(z,edge),np.where(v,.5+2*(z-base),0)]
        save(out/(label+'.png'),np.vstack(bands))
    table(out/'normal.csv',rows)
    table(out/'edges.csv',onsets)


def sensitivity(key):
    """Move the statistical boundary alone, then change only the occultation geometry."""
    from core.eclipse_geometry import signed_distance

    a, p, base, _ = real(key)
    valid = np.isfinite(a)
    cx, cy, major, minor, _ = p['limb']['axes']
    _, connected = cv2.connectedComponents((~valid).astype('u1'))
    lunar = connected == connected[round(cy), round(cx)]
    distance = signed_distance(lunar)
    # Differentiate a local distance estimate, never the RGB, to follow irregular edges.
    gy, gx = np.gradient(gaussian_filter(distance, 1.5))
    y, x = np.nonzero(lunar & (distance == 0))
    length = np.maximum(1e-8, np.hypot(gy[y, x], gx[y, x]))
    step = np.arange(16, 0, -1)[:, None]/length
    uv = (np.rint(y+step*gy[y, x]).astype(int), np.rint(x+step*gx[y, x]).astype(int))
    ok = valid[uv]
    pairs = ok[1:] & ok[:-1]
    radius = np.sqrt(major*minor)
    circle = dict(mode='circle', axes=[cx, cy, radius, radius, 0.])
    ellipse = dict(p['limb'], mode='ellipse')
    rows = []
    for case, params in [('contour', p), ('no_coverage', dict(p, statistics_mask=None)),
                         ('ellipse', dict(p, limb=ellipse)), ('circle', dict(p, limb=circle))]:
        _, targets, support = LayerEngine.prepare_observations(a, params)
        assert not targets[~valid].any() and not support[~targets].any()
        for name, code, alpha, soft, mode in operators(a, params, ['nrgf', 'continuous', 'rhef']):
            for method, weights in [('off', alpha), ('soft', soft)]:
                result = blend(base[uv], code[uv]/65535., weights[uv]/65535., mode, .4)
                delta = result-base[uv]
                rows.append(dict(case=case, layer=name, method=method, excluded=int((valid & ~targets).sum()),
                                 count=int(support.sum()), normal99=pct(abs(np.diff(delta, axis=0)[pairs])),
                                 active=np.mean(weights[uv][ok] > 0), bias=np.mean(delta[ok])))
    # In new Basic sessions the AEL output can extend beyond statistical support.
    for separate in (False, True):
        controls = dict(p, statistics_separate_ael=separate)
        names = ['wow', 'ael_iso_01', 'ael_iso_04', 'ael_angular_4', 'adaptive_low']
        for name, code, alpha, _, mode in operators(a, controls, names):
            result = blend(base[uv], code[uv]/65535., alpha[uv]/65535., mode, .4)
            delta = result-base[uv]
            rows.append(dict(case='separate' if separate else 'shared', layer=name, method='off',
                             excluded=0, count=int((valid & p['statistics_mask']).sum()),
                             normal99=pct(abs(np.diff(delta, axis=0)[pairs])),
                             active=np.mean(alpha[uv][ok] > 0), bias=np.mean(delta[ok])))
    table(OUT/key/'sensitivity.csv', rows)


def replay(key, job):
    """Trace disconnected holes to the matching registered CoronaHDR camera masks."""
    import json
    from astropy.io import fits
    from scripts.research.study_registration import frames, sample

    a, p, _, _ = real(key)
    folder = ROOT/'l714'/key
    ids = frames(folder)
    report = json.loads((job/'report.json').read_text())
    oy, ox = report['output']['origin_reference_yx']
    index = next(iter(ids))
    first = report['inputs'][index]['metadata']['lunar_disk']
    cy, cx, _ = sample(folder, index)['matrix'] @ [first[1], first[0], 1]
    y0 = round(cy-oy-float(ids[index]['y']))
    x0 = round(cx-ox-float(ids[index]['x']))
    _, comp, boxes, _ = cv2.connectedComponentsWithStats((~np.isfinite(a)).astype('u1'))
    x, y = map(round, p['limb']['axes'][:2])
    lunar = comp[y, x]
    y, x = np.nonzero((comp != 0) & (comp != lunar))
    counts = np.zeros(a.shape, int)
    flags = []
    for n, index in enumerate(ids):
        frame = sample(folder, index)
        counts += frame['w'] > 0
        if not len(x):
            continue

        def mask(name):
            plane = fits.getdata(job/f'frame_{n:03d}'/(name+'.fits'), memmap=True)
            return plane[y+y0, x+x0].astype(bool)

        moon, high, low, bad = map(mask, ('lunar', 'saturation', 'low_signal', 'defective'))
        flags.append(np.select([moon, high, frame['sat'][y, x], low, bad], [1, 2, 3, 4, 5], default=0))
    np.testing.assert_array_equal(counts > 0, np.isfinite(a))
    print(key, len(ids), 'frames. Box, then other / lunar / saturation / footprint / low / defect')
    for label in np.unique(comp[y, x]):
        print(boxes[label], np.bincount(np.array(flags)[:, comp[y, x] == label].ravel(), minlength=6))


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1]=='truth':
        truth()
    elif sys.argv[1]=='replay':
        replay(sys.argv[2], Path(sys.argv[3]))
    elif sys.argv[1]=='real':
        for key in sys.argv[2:] or MASTERS:
            audit(key)
            sensitivity(key)
    else:
        sys.exit("Specify truth, real or replay")
