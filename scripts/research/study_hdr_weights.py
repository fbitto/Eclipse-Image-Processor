"""L7.14 · Read-only registered crop study. No RAW, job or recipe writes."""
import csv
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from astropy.io import fits
from scipy.special import ndtr, entr

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_limb_causality import frames, sample, scene, table, classify, overlap, transfer
from core.cancellation import check_cancelled

BANDS = (0, 1, 2, 4, 8, 16, 32, 64, 128)
WIDTHS = (.5, 1, 2, 3, 4, 6, 8, 12, 16, 24, 32)


def distance(mask):
    return cv2.distanceTransform((~mask).astype('u1'), cv2.DIST_L2, 0) - .5


def normalize(w, fallback=None):
    if not np.isfinite(w).all() or np.any(w < 0):
        raise ValueError('Invalid mass')
    mass = w.sum(axis=0, dtype=float)
    out = np.zeros_like(w, dtype=float) if fallback is None else fallback.copy()
    return np.divide(w, mass, out=out, where=mass > 0)


def mean(p, rgb):
    if not np.isfinite(rgb).all():
        if not np.isfinite(rgb[p>0]).all():
            raise ValueError('Nonfinite contributing observation')
        rgb = np.where((p>0)[...,None],rgb,0.)
    h = np.einsum('ij,ijk->jk', p, rgb)
    h[~p.any(axis=0)] = np.nan
    return h


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def registration(prior, ids):
    # Independent outer broad band. Weak or missing links are neutral.
    scores = {i: [] for i in ids}
    for r in rows(prior/'pooled.csv'):
        if (r['band'] == 'broad' and r['split'] and float(r['ncc']) >= .45
                and float(r['reverse']) <= .75 and float(r['margin']) >= .025):
            for key in ('i', 'j'):
                scores[int(r[key])].append(float(r['split']))
    return np.array([1/(1+np.median(s)**2) if s else 1. for s in scores.values()])


def prepare(folder, settings, job, prior, out):
    out.mkdir()
    a, p, base, rgb, d, sector, maps = scene(folder, settings)
    ids = frames(folder)
    transfer(folder, rgb, d, maps, out)
    assert rows(out/'transfer.csv') == rows(prior.parent/('held'+prior.name)/'transfer.csv')
    report = json.loads((job/'report.json').read_text())
    matches = json.loads((job/'matching.json').read_text())
    planes = {r['input_index']: np.array(r['parameters']) for r in matches['records']}
    oy, ox = report['output']['origin_reference_yx']
    height, width = matches['domain_yx']
    first = report['inputs'][next(iter(ids))]['metadata']['lunar_disk']
    mat = sample(folder, next(iter(ids)))['matrix']
    cy, cx, _ = mat @ [first[1], first[0], 1]
    y0 = round(cy-oy-float(next(iter(ids.values()))['y']))
    x0 = round(cx-ox-float(next(iter(ids.values()))['x']))
    y, x = np.nonzero((d >= 0) & (d < 66))
    u, v = (x+x0+ox-(width-1)/2)/width, (y+y0+oy-(height-1)/2)/height
    shape = len(ids), len(y)
    w, dist, sat = (np.empty(shape, 'f4') for _ in range(3))
    flags = np.zeros(shape, 'u1')
    rgb_i = np.zeros((*shape, 3), 'f4')
    pre = np.zeros_like(rgb_i)
    full = {k: np.zeros(d.shape, float) for k in ('visible','saturated','low','defects','frames','mass','squares','peak','diversity','entropy','footprint')}
    times = np.array([float(r['exposure']) for r in ids.values()])
    half = np.array([int(r['half']) for r in ids.values()])
    reg = registration(prior, ids)
    groups = {t: np.zeros(d.shape, bool) for t in set(times)}
    valid = d >= 0
    profiles = []
    for n, i in enumerate(ids):
        check_cancelled()
        f = sample(folder, i)
        weights = f['w']
        def mask(key):
            m = fits.getdata(job/f'frame_{n:03d}'/(key+'.fits'), memmap=True)
            return m[y0:y0+len(d), x0:x0+d.shape[1]].astype(bool)
        moon, high, low, bad = map(mask, ('lunar','saturation','low_signal','defective'))
        inv = np.linalg.inv(f['matrix'])
        yy, xx = np.ogrid[y0+oy:y0+oy+len(d), x0+ox:x0+ox+d.shape[1]]
        h, b = np.load(job.parent/'defect-profile'/f'prepared_{i:03d}/data.npy', mmap_mode='r').shape[:2]
        for (dy, dx, c), size in zip(inv[:2], (h, b)):
            coord = dy*yy+dx*xx+c
            assert coord.min() >= 0 and coord.max() <= size-1
        used = weights > 0
        assert not (used & (moon | high | low | bad | f['sat'])).any()
        groups[times[n]] |= used
        for key, arr in zip(('visible','saturated','low','defects','frames','mass','squares','entropy','footprint'),
                            (~moon, high, low, bad, used, weights, weights.astype(float)**2, entr(weights), f['sat'])):
            full[key] += arr
        np.maximum(full['peak'], weights, out=full['peak'])
        flags[n] = (moon[y,x].astype('u1') + 2*high[y,x] + 4*low[y,x] + 8*bad[y,x] + 16*f['sat'][y,x])
        dist[n] = np.where(moon, -distance(~moon), distance(moon))[y,x]
        sat[n] = np.minimum(distance(high)[y,x], 192)
        w[n] = weights[y,x]
        rgb_i[n] = np.where((w[n]>0)[:,None], f['rgb'][y,x], 0.)
        gain, intercept, dx, dy = planes[i].T
        pre[n] = (rgb_i[n]-intercept-u[:,None]*dx-v[:,None]*dy)/gain
        pre[n,w[n]==0] = 0
        good = w[n]>0
        np.testing.assert_allclose(pre[n,good,1], f['green'][y,x][good], rtol=2e-6, atol=.005)
        for start in BANDS:
            use = used & (d>=start) & (d<next((e for e in BANDS if e>start),np.inf))
            profiles.append(dict(frame=i, shutter=times[n], band=start, n=use.sum(), mass=weights[use].sum(),
                                 confidence=reg[n], gain=gain[1], offset=intercept[1], dx=dx[1], dy=dy[1]))
    full['diversity'] = sum(groups.values())
    mass = full['mass'][valid]
    full['peak'][valid] /= mass
    full['entropy'][valid] = full['entropy'][valid]/mass+np.log(mass)
    full['effective'] = np.divide(full['mass']**2, full['squares'], out=np.zeros_like(d), where=valid)
    for k, key in [('counts','frames'), ('diversity','diversity')]:
        np.testing.assert_array_equal(full[key][maps['swept']], maps[k][maps['swept']])
    np.testing.assert_allclose(mean(normalize(w),rgb_i), rgb[y,x], rtol=2e-6, atol=.005)
    _, emission = classify(rgb,p)
    table(out/'frames.csv',profiles)
    np.savez(out/'data.npz', y=y,x=x,d=d,sector=sector,swept=maps['swept'],rgb=rgb,emission=emission,
             radius=p['sr'],times=times,half=half,reg=reg,w=w,dist=dist,sat=sat,flags=flags,
             values=rgb_i,pre=pre,**{k:z.astype('f4') for k,z in full.items()})
    print('verified', len(ids), w.shape, reg, flush=True)


def curve(kind, x):
    x = np.clip(x, 0., 1.)
    if kind == 'cos':
        return .5-.5*np.cos(np.pi*x)
    if kind == 'cdf':
        return (ndtr(6*x-3)-ndtr(-3))/(ndtr(3)-ndtr(-3))
    if kind == 'quintic':
        return x**3*(10+x*(6*x-15))
    return x*x*(3-2*x)


def candidates(radius):
    yield 'archive', 'archive', 0.
    for scale, suffix in [(1.,''), (radius/355.,'R')]:
        for kind in ('smooth','quintic','cos','cdf'):
            for width in WIDTHS:
                yield f'{kind}{width}{suffix}', kind, width*scale
    for kind in ('levels','temper','adaptive','quality','huber','median','reg','joint','undo','precision'):
        for width in (4,12,24):
            yield f'{kind}{width}', kind, width
    for width in (2,4,8,12,16,24):
        yield f'bounded{width}', 'bounded', width


def level_shares(w, entry):
    # AEL interval handover, applied to archived mass as prior reliability.
    order = np.argsort(entry, axis=0)
    levels = np.take_along_axis(entry, order, axis=0)
    weights = np.take_along_axis(w, order, axis=0)
    tail = np.cumsum(weights[::-1],axis=0,dtype=float)[::-1]
    steps = np.diff(levels,axis=0,prepend=0.)
    factors = np.cumsum(np.divide(steps,tail,out=np.zeros_like(steps),where=tail>0),axis=0)
    result = np.empty_like(factors)
    np.put_along_axis(result,order,factors*weights,axis=0)
    return result


def estimate(kind, width, w, dist, sat, values, times, reg, d):
    """Frame × selected pixel arrays, distances in native pixels. One share for all RGB."""
    check_cancelled()
    p = normalize(w)
    if not width:
        return p
    if kind in ('smooth','quintic','cos','cdf','levels','undo','bounded'):
        f = curve(kind, dist/width).astype(float)
        if kind == 'levels':
            return normalize(level_shares(w, f),p)
        if kind == 'bounded':
            # Furthest convex step towards the taper with >=96% original effective N.
            diff = normalize(p*f,p)-p
            a = (diff*diff).sum(0)
            b = (diff*p).sum(0)
            c = (p*p).sum(0)*(1/.96-1)
            step = np.divide(np.sqrt(b*b+a*c)-b,a,out=np.ones_like(a),where=a>0)
            return p+np.clip(step,0,1)*diff
        if kind == 'undo':
            # Registered distance is only a proxy for the pre-resampling feather.
            f /= np.maximum(1e-6, curve('smooth',(np.minimum(dist,sat)+.5)/192))
            f = 1+curve('smooth',1-d/width)*(f-1)
        return normalize(p*f,p)
    mix = curve('smooth',1-d/width)
    if kind == 'temper':
        q = p**.6
    elif kind == 'reg':
        q = p*reg[:,None]
    elif kind == 'precision':
        q = (w>0)*times[:,None]*curve('smooth',np.minimum(sat,dist)/4)
    elif kind == 'median':
        order = np.argsort(values[...,1],axis=0)
        cum = np.cumsum(np.take_along_axis(p,order,axis=0),axis=0)
        hit = np.take_along_axis(order,(cum>=.5).argmax(axis=0)[None],axis=0)
        q = np.zeros_like(p)
        np.put_along_axis(q,hit,1.,axis=0)
        q[w==0] = 0
    else:
        g = values[...,1]
        h = (p*g).sum(axis=0)
        residual = np.abs(g-h)/np.maximum(np.abs(h),1e-12)
        robust = np.minimum(1.,.05/np.maximum(residual,1e-12))
        if kind == 'huber':
            q = p*robust
        elif kind == 'adaptive':
            alternatives = 1-(p*p).sum(axis=0)
            scale = (.5+alternatives)*(.75+.25*np.clip(times[:,None]/.004,0,2))
            q = p*curve('smooth',dist/(width*scale*(2-robust)))
        elif kind in ('quality','joint'):
            q = p*robust*curve('smooth',sat/4)*curve('smooth',dist/4)
            if kind == 'joint':
                q *= reg[:,None]
        else:
            raise ValueError(kind)
    return p+(normalize(q,p)-p)*mix


def neighbors(z):
    ids = np.full(z['d'].shape,-1,int)
    ids[z['y'],z['x']] = np.arange(len(z['x']))
    left, right = [], []
    for axis in (0,1):
        a,b = np.moveaxis(ids,axis,0)[:-1], np.moveaxis(ids,axis,0)[1:]
        ok = (a>=0)&(b>=0)
        left.append(a[ok])
        right.append(b[ok])
    return np.concatenate(left), np.concatenate(right)


def exchange(p, g, h, left, right):
    common = np.zeros(len(left))
    fixed = np.zeros(len(left))
    for pi,gi in zip(p,g):
        mass = np.minimum(pi[left],pi[right])
        common += mass
        fixed += mass*(gi[right]-gi[left])
    scale = 200/(h[left]+h[right])
    change = (h[right]-h[left])*scale
    return 100*(1-common), change, change-fixed*scale


def score(folder, settings, out, *, extra=False):
    with np.load(out/'data.npz') as data:
        z = dict(data)
    a, params, _, rgb, _, _, _ = scene(folder,settings)
    y,x = z['y'],z['x']
    d,sector,swept,red = (z[k][y,x] for k in ('d','sector','swept','emission'))
    w,t,half = z['w'],z['times'],z['half']
    values = z['values']
    left,right = neighbors(z)
    use = swept[left] | swept[right]
    left,right = left[use],right[use]
    base = rgb[y,x].astype(float)
    ref = normalize(w)
    near = d<16
    sets = [half, t>.004, np.unique(t,return_inverse=True)[1]%2]
    control = [np.load(folder/(label+'.npy')) for label in ('left','right')]
    summary, sectors, curves = [],[],[]
    for name,kind,width in candidates(z['radius']):
        if (kind=='bounded') != extra:
            continue
        active = (d < width) if kind not in ('smooth','quintic','cos','cdf','levels','bounded') else ((z['dist'] < width)&(w>0)).any(0)
        assert not active[d>=64].any()
        p = ref.copy()
        def run(group, select):
            idx = np.ix_(group,select)
            return estimate(kind,width,w[idx],z['dist'][idx],z['sat'][idx],values[idx],t[group],z['reg'][group],d[select])
        if active.any():
            p[:,active] = run(t>0,active)
        assert np.isfinite(p).all() and p.min()>=0 and not p[w==0].any()
        np.testing.assert_allclose(p.sum(0),1.,atol=1e-12,rtol=0)
        hdr = mean(p,values)
        hdr[~active] = base[~active]
        one = z['frames'][y,x] == 1
        np.testing.assert_allclose(hdr[one],base[one],rtol=2e-6,atol=.005)
        hdr[one] = base[one]
        image = rgb.copy()
        image[y,x] = hdr
        _, em = classify(image,params)
        share,delta,ex = exchange(p,values[...,1],hdr[:,1],left,right)
        abs_ex = np.abs(ex)
        neff = 1/(p*p).sum(0)
        diff = 100*(hdr/base-1)
        row = dict(name=name,width=width,ex50=np.median(abs_ex),ex95=np.percentile(abs_ex,95),
                   ex99=np.percentile(abs_ex,99),share=np.median(share),gradient=np.median(abs(delta)),
                   changed=(image[y,x]!=base).any(1).sum(), flips=(em!=z['emission']).sum())
        for label,region in [('sweep',swept),('inner',near)]:
            for k,arr in [('eff',neff),('dom',p.max(0)),('entropy',entr(p).sum(0)),('R',diff[:,0]),
                          ('G',diff[:,1]),('B',diff[:,2]),('absG',abs(diff[:,1])),('span',abs(diff[:,0]-diff[:,2]))]:
                row[label+k] = np.median(arr[region])
        row['red95'] = np.percentile(abs(diff[red&near,0]),95) if (red&near).any() else None
        for s in range(8):
            test = sector[left]==s
            region = near & (sector==s)
            sectors.append(dict(name=name,sector=s,n=test.sum(),ex50=np.median(abs_ex[test]),
                                ex95=np.percentile(abs_ex[test],95),bias=np.median(diff[region,1]),
                                eff=np.median(neff[region])))
        for lo,hi in zip(BANDS,BANDS[1:]+(np.inf,)):
            full = (z['d']>=lo)&(z['d']<hi)
            region = (d>=lo)&(d<hi)
            curves.append(dict(name=name,band=lo,n=full.sum(),diversity=np.median(z['diversity'][full]),
                               eff=np.median(neff[region]) if hi<=64 else np.median(z['effective'][full]),
                               green=np.median(image[full,1]),bias=np.median(diff[region,1]) if hi<=64 else 0))
        for j,group in enumerate(sets):
            sub = []
            for side in range(2):
                keep = group==side
                # Independent reductions, including re-estimation of data-dependent weights.
                mask = near | swept
                q = run(keep,mask)
                h = mean(q,values[np.ix_(keep,mask)])
                np.testing.assert_array_equal(np.isfinite(h[:,1]),w[np.ix_(keep,mask)].any(0))
                sub.append(h)
            u,v = sub
            joint = np.isfinite(u[:,1]+v[:,1])
            err = np.abs(200*(u[joint,1]-v[joint,1])/(u[joint,1]+v[joint,1]))
            label = ('half','short','shutter')[j]
            row[label+'n'] = len(err)
            row[label+'50'],row[label+'95'] = np.percentile(err,[50,95]) if len(err) else (None,None)
            if j == 0:
                c = []
                for src,h in zip(control,sub):
                    copy = src.copy()
                    copy[y[mask],x[mask]] = h
                    c.append(classify(copy,params)[1])
                eligible = np.zeros(a.shape,bool)
                eligible[y[mask],x[mask]] = joint
                r = overlap(*c,eligible)
                row.update(iou=r['iou'],edge90=r['edge90'])
        if name in ('archive','smooth4','smooth12','levels12','temper12','quality12','reg12','joint12','undo12','huber12','precision12','median12','adaptive12','bounded8','bounded12'):
            with (out/(name+'.npy')).open('xb') as stream:
                np.save(stream,image)
        summary.append(row)
        print(name,*[round(row[k],4) for k in ('ex50','ex95','sweepeff','half50')],flush=True)
    for key,records in [('scores',summary),('sectors',sectors),('curves',curves)]:
        table(out/(('bounded-' if extra else '')+key+'.csv'),records)


if __name__ == '__main__':
    action = sys.argv[1]
    if action == 'prepare':
        prepare(*map(Path,sys.argv[2:]))
    elif action in ('score','bounded'):
        score(*map(Path,sys.argv[2:]),extra=action=='bounded')
    else:
        raise SystemExit('Expected prepare, score or bounded')
