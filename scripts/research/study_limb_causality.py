"""L7.13 · Held-out emission and support experiments on verified CoronaHDR samples."""
import argparse
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_registration import frames, pairs, sample, table, missing_control
from scripts.research.study_emission_support import (
    classify, confidence, experiment, geometry, lunar_grid, master, pp, LAYERS, blend, predictor, jumps,
)
from scripts.research.study_limb_reliability import sha
from core.ael_inner import inner_zones, EclipseGeometry
from core.eclipse_geometry import companion_image


def folds(rows):
    """Allocate consecutive repeats to three folds with balanced shutter counts."""
    ordered = sorted(rows, key=lambda i: (float(rows[i]['exposure']), i))
    return [ordered[offset::3] for offset in range(3)]


def emission(classes):
    return (classes == 3) | (classes == 4)


def overlap(a, b, common):
    left, right = a & common, b & common
    union = np.count_nonzero(left | right)
    core = cv2.erode(common.astype('u1'), np.ones((3, 3), 'u1')).astype(bool)
    def edge(z):
        return z & core & ~cv2.erode(z.astype('u1'), np.ones((3, 3), 'u1')).astype(bool)
    u, v = edge(left), edge(right)
    distance = None
    if u.any() and v.any():
        def directed(x, y):
            return cv2.distanceTransform((~x).astype('u1'), cv2.DIST_L2, 5)[y]
        distance = np.percentile(np.r_[directed(u,v), directed(v,u)], 90)
    return dict(observed=common.sum(), first=left.sum(), second=right.sum(),
                iou=(left & right).sum()/union if union else None, edge90=distance)


def votes(detections, weights):
    """A missing or unusable observation contributes neither a positive nor a negative vote."""
    yes, total = None, None
    for hit, w in zip(detections, weights, strict=True):
        if not np.isfinite(w).all() or (w < 0).any() or w.shape != hit.shape:
            raise ValueError('Invalid vote weights')
        if yes is None:
            yes, total = np.zeros_like(w, float), np.zeros_like(w, float)
        yes += w*hit
        total += w
    if yes is None:
        raise ValueError('Empty training fold')
    return np.divide(yes, total, out=np.full_like(yes, np.nan), where=total > 0)


def stack(folder, indices, *, equal=False, perturb=False):
    """Accumulate RGB in camera units. Translate weighted signal and support together."""
    acc = mass = None
    for pos, index in enumerate(indices):
        f = sample(folder, index)
        w = np.where(f['sat'], 0., f['w']).astype(float)
        if equal:
            w = (w > 0).astype(float)
        rgb = np.where((w > 0)[...,None], f['rgb'], 0.)*w[...,None]
        if perturb:
            matrix = np.array([[1., 0., .75*(-1)**pos], [0., 1., 0.]])
            rgb = cv2.warpAffine(rgb, matrix, w.shape[::-1])
            w = cv2.warpAffine(w, matrix, w.shape[::-1])
        if acc is None:
            acc, mass = rgb, w
        else:
            acc += rgb
            mass += w
    return np.divide(acc, mass[...,None], out=np.full_like(acc,np.nan),
                     where=mass[...,None] > 0).astype('f4')


def scene(folder, settings):
    with np.load(folder/'maps.npz') as data:
        maps = dict(data)
    if sha(Path(companion_image(settings))) != maps['digest']:
        raise ValueError('Replay and companion do not match')
    a, p, base, rgb, axes = experiment(master(settings))
    np.testing.assert_array_equal(p['statistics_mask'], maps['coverage'] & ~maps['swept'])
    d, sector = geometry(a, axes)
    d[~np.isfinite(a)] = -1
    return a, p, base, rgb, d, sector, maps


def analyze(folder, settings, output):
    a, p, base, rgb, d, sector, maps = scene(folder, settings)
    output.mkdir()
    rows = frames(folder)
    train, left, right = folds(rows)
    band = (d >= 0) & (d < 32)
    measurements, diagnostics = [], []
    def compare(name, first, second, i='', j=''):
        common = band & (first > 0) & (second > 0) & (first != 6) & (second != 6)
        for label in (1, 2, 3, 4, 5, 7, 'red'):
            def selected(cls):
                return emission(cls) if label == 'red' else cls == label
            measurements.append(dict(source=name, i=i, j=j, label=label,
                                     **overlap(selected(first), selected(second), common)))
    def detect(image):
        limit, _ = classify(image, p)
        classes = np.zeros(a.shape, 'u1')
        classes[limit.crop] = limit.zones.classes
        return classes
    reference = detect(rgb)
    individual = {}
    for i, row in rows.items():
        f = sample(folder, i)
        valid = (f['w'] > 0) & ~f['sat']
        x,y,r = [float(row[k]) for k in ('x','y','radius')]
        yy,xx = np.ogrid[:a.shape[0], :a.shape[1]]
        # Only the per-exposure disk is circular. The registered stack retains its contour.
        geo = EclipseGeometry(a.shape, (x,y), r, p['sr'], np.hypot(xx-x, yy-y)-r)
        try:
            zones = inner_zones(f['rgb'], valid, geo, return_clean=False)
        except ValueError as exc:
            if 'not enough corona' not in str(exc) and 'fewer than 1000' not in str(exc):
                raise
            classes = np.zeros_like(reference)
            warning = str(exc)
        else:
            classes = np.where(zones.seen & (f['rgb'] > 0).all(axis=2), zones.classes, 0)
            warning = ' | '.join(zones.info['warnings'])
        individual[i] = classes
        compare('frame', classes, reference, i)
        diagnostics.append(dict(i=i, fold=('train' if i in train else 'left' if i in left else 'right'),
                                shutter=row['exposure'], seen=(band & (classes > 0)).sum(),
                                saturated=(band & f['sat']).sum(), warning=warning))
    for i,j in pairs(rows):
        compare('same', individual[i], individual[j], i,j)
    table(output/'frames.csv', diagnostics)
    for first, second in [('short','long'), ('left','right')]:
        compare(first, detect(np.load(folder/(first+'.npy'))), detect(np.load(folder/(second+'.npy'))))
    fixed = detect(stack(folder, train))
    def vote(weighted):
        hits = (emission(individual[i]) for i in train)
        weights = ((individual[i] > 0)*(sample(folder,i)['w'] if weighted else 1.) for i in train)
        return votes(hits, weights).astype('f4')
    prob, weighted = vote(False), vote(True)
    np.savez(output/'training.npz', fixed=emission(fixed), prob=prob, weighted=weighted, train=train)
    for tag, indices in [('a',left), ('b',right)]:
        source = stack(folder, indices)
        cls = detect(source)
        compare('fixed', fixed, cls, tag)
        for name, score in [('votes',prob), ('weighted',weighted)]:
            use = band & np.isfinite(score) & (cls > 0) & (cls != 6)
            measurements.append(dict(source=name, i=tag, j='', label='red',
                                     **overlap(score >= .5, emission(cls), use)))
        compare('color', cls, detect(source*np.array([1.2, 1., .8], 'f4')), tag)
        for name, kw in [('native',{}), ('equal',dict(equal=True)), ('shift',dict(perturb=True)),
                         ('both',dict(equal=True,perturb=True))]:
            image = stack(folder, indices, **kw) if kw else source
            if kw:
                compare(name, cls, detect(image), tag)
            image[d < 0] = np.nan
            np.save(output/f'{name}_{tag}.npy', image)
    table(output/'overlap.csv', measurements)


def transfer(folder, rgb, d, maps, output):
    """Split adjacent green differences into common-share texture and exchanged light."""
    valid = (d >= 0) & (rgb[...,1] > 0)
    pairs = []
    for axis in (0,1):
        keep = valid & np.roll(valid,-1,axis)
        if axis:
            keep[:,-1] = False
        else:
            keep[-1] = False
        y,x = np.nonzero(keep & (d < 64))
        pairs.append((y,x,y+(axis==0),x+(axis==1)))
    y,x,v,u = (np.concatenate(part) for part in zip(*pairs))
    g,h = rgb[y,x,1],rgb[v,u,1]
    total = np.zeros_like(d, float)
    ids = frames(folder)
    for i in ids:
        with np.load(folder/f'sample_{i}.npz') as f:
            total += f['w']
    if (total[valid] <= 0).any():
        raise ValueError('Missing weights on valid samples')
    fixed = np.zeros(len(x))
    shared = np.zeros(len(x))
    for i in ids:
        sample_i = sample(folder,i)
        w,z = sample_i['w'],sample_i['rgb'][...,1]
        share = np.minimum(w[y,x]/total[y,x], w[v,u]/total[v,u])
        shared += share
        fixed += np.where(share > 0, share*(z[v,u]-z[y,x]), 0.)
    delta = (h-g).astype(float)
    scale = 200/(h+g)
    swept = maps['swept'][y,x] | maps['swept'][v,u]
    rows = []
    for label, region in [('swept',swept),('other',~swept & (d[y,x]<16)),
                          ('control',~swept & (d[y,x]>=32))]:
        for name, value in [('change',delta*scale), ('common',fixed*scale),
                            ('transfer',(delta-fixed)*scale), ('share',100*(1-shared))]:
            if region.any():
                med,p95,p99 = np.percentile(np.abs(value[region]),[50,95,99])
                rows.append(dict(region=label, metric=name, n=region.sum(), median=med,p95=p95,p99=p99))
    table(output/'transfer.csv',rows)


def witness(folder, settings, output):
    """Held-out target-only comparison at identical fit, blend, scale and coverage."""
    from PIL import Image
    from core.presentation import quantize_u16
    a,p,base,rgb,d,sector,maps = scene(folder,settings)
    transfer(folder,rgb,d,maps,output)
    missing_control(folder,(p['sx'],p['sy']),p['sr'],output)
    with np.load(output/'training.npz') as data:
        training = dict(data)
    image = np.load(output/'native_a.npy')
    detected = classify(image,p)[1]
    source = (image @ [.299,.587,.114]).astype('f4')
    grid = dict(lunar_grid(p,a), valid_mask=np.isfinite(source))
    x,y,r,s = p['limb']['axes'][:4]
    roi = np.s_[round(y)-90:round(y)+90,round(x-s)-100:round(x-s)+60]
    panels = []
    for layer in LAYERS:
        z, alpha, mode = predictor(source,grid,layer,maps['coverage'])
        cols = [blend(base[roi],z[roi],(alpha*w)[roi],mode,.4) for _,w in targets(training,detected)]
        panels.append(np.hstack([*cols,.5+2*(cols[2]-cols[1])]))
    Image.fromarray(quantize_u16(np.vstack(panels))).save(output/'held.png')


def series(folder, p):
    yield 'shared', p
    if (folder/'geometry.csv').exists():
        fits = np.genfromtxt(folder/'geometry.csv', names=True, delimiter=',')
        for label, selected in [('partial', (fits['level']==.5) & (fits['degree']==1)
                                 & (fits['omitted']==-1) & (fits['seconds']==0)),
                                ('stress', fits['sx']==fits['sx'].min())]:
            row = fits[selected][0]
            yield label, dict(p, **{k:float(row[k]) for k in ('sx','sy','sr')})


def targets(training, detected):
    yield 'none', 1.
    yield 'independent', ~detected
    yield 'fixed', ~training['fixed']
    yield 'vote', ~(training['prob'] >= .5)
    yield 'weighted', 1.-np.nan_to_num(training['weighted'])


def factorial(folder, settings, output):
    """Reuse the fitted layer for five target policies. Record losses on fixed cohorts."""
    a, p, base, rgb, d, sector, maps = scene(folder, settings)
    with np.load(output/'training.npz') as data:
        training = dict(data)
    if set(training['train']) != set(folds(frames(folder))[0]):
        raise ValueError('Mismatched training fold')
    band = (d >= 0) & (d < 16)
    common = band.copy()
    for source in ('native','shift','equal','both'):
        for side in ('a','b'):
            common &= np.isfinite(np.load(output/f'{source}_{side}.npy', mmap_mode='r')).all(axis=2)
    q = confidence(maps)
    rows = []
    for ref, params in series(folder, p):
        grid = lunar_grid(params, a)
        for source in ('native','shift','equal','both'):
            inputs = []
            for side in ('a','b'):
                image = np.load(output/f'{source}_{side}.npy')
                mono = (image @ [.299,.587,.114]).astype('f4')
                detected = classify(image, params)[1]
                inputs.append((mono, detected))
            for layer in LAYERS:
                # The complete cross uses binary support. Nested fits are a separate native control.
                rules = ['strict','all']
                if source == 'native' and ref != 'stress':
                    rules += ['soft','stats']
                for rule in rules:
                    results = []
                    for mono, detected in inputs:
                        valid = np.isfinite(mono)
                        support = {'strict':p['statistics_mask'], 'all':maps['coverage'], 'soft':q,
                                   'stats':np.where(detected, 0., q)}[rule]
                        z, alpha, mode = predictor(mono, dict(grid, valid_mask=valid), layer, support)
                        if alpha[~valid].any():
                            raise ValueError('Enhanced a missing sample')
                        results.append((z,alpha,mode,dict(targets(training,detected))))
                    for policy in results[0][3]:
                        active, images = [], []
                        for z,alpha,mode,options in results:
                            weight = alpha*options[policy]
                            active.append(weight > 0)
                            images.append(blend(base,z,weight,mode,.4))
                        u,v = images
                        mask = common & active[0] & active[1]
                        if rule == 'strict' and policy == 'none':
                            original = mask
                        if rule == 'all' and policy == 'none':
                            added = mask & ~original
                        diff = u-v
                        effect = u-base
                        row = dict(reference=ref, source=source, layer=layer, support=rule, target=policy,
                                   common=common.sum(), missing=(band & ~common).sum(), active=mask.sum(),
                                   asymmetric=(common & (active[0] != active[1])).sum(),
                                   rms=pp(diff[common]), active_rms=pp(diff[mask]),
                                   p99=jumps(effect,common), mean=100*effect[common].mean(),
                                   red_pp=pp(effect[training['fixed'] & common]))
                        for name, group in [('existing',original), ('added',added if rule!='strict' else None)]:
                            row[name] = group.sum() if group is not None else None
                            row[name+'_kept'] = (mask & group).sum() if group is not None else None
                            row[name+'_pp'] = pp(diff[group & mask]) if group is not None else None
                        rows.append(row)
                print(ref,source,layer,len(rows),flush=True)
    table(output/'factorial.csv', rows)
    witness(folder, settings, output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('settings', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--factorial', action='store_true')
    args = parser.parse_args()
    (factorial if args.factorial else analyze)(args.folder, args.settings, args.output)
