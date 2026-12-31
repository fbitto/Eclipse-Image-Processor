"""L7.15. Compare exposure confidence to known visibility, isolated from production."""
from pathlib import Path
import sys
import cv2
import numpy as np
from scipy.special import ndtr

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.research.study_hdr_truth import sequence, rms
from scripts.research.study_hdr_weights import (estimate, normalize, mean, level_shares, neighbors,
                                                exchange, table, rows)


def reliability(p,visibility,rule,confidence=1.):
    """Visibility is an optical support fraction. Intensities are never divided by it."""
    if not np.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError("Invalid confidence")
    if not np.isfinite(visibility).all() or visibility.min()<0 or visibility.max()>1:
        raise ValueError('Invalid visible fraction')
    levels = visibility**4
    if rule=='interval':
        return normalize(level_shares(p,levels),p)
    q = normalize(p*levels,p)
    if rule=='direct':
        return q
    if rule!='limited':
        raise ValueError(rule)
    diff = q-p
    a = (diff*diff).sum(0)
    b = (diff*p).sum(0)
    c = (p*p).sum(0)*(1/.96-1)
    step = np.divide(np.sqrt(b*b+a*c)-b,a,out=np.ones_like(a),where=a>0)
    return p+np.clip(step,0,1)*confidence*diff


def optics(sigma,pattern):
    def blur(scene,visible=None,shutter=1.):
        # Keep the unobscured target at nominal resolution in the variable-blur test.
        width = sigma*np.hypot(1,shutter/64) if pattern=='variable' and visible is not None else sigma
        def kernel(a):
            ratio = 2 if pattern=='elliptical' else 1
            return cv2.GaussianBlur(a,(0,0),width,sigmaY=width*ratio)
        if visible is None:
            return kernel(scene)
        frac = visible.astype('f4')
        if pattern=='drift':
            # Fractional horizontal motion during an exposure, five time samples.
            steps = np.linspace(-1,1,5)*shutter/16
            frac = sum(cv2.warpAffine(frac,np.array([[1.,0.,v],[0.,1.,.25*v]]),
                                      frac.shape[::-1],borderMode=cv2.BORDER_REPLICATE) for v in steps)/5
        sample = kernel(scene*frac[...,None])
        if pattern=='variable':
            # An additive white rim and diffuse veil do not follow the occultation model.
            rim = cv2.GaussianBlur(frac,(0,0),1.25)
            sample += (.06*rim*(1-rim)+.012*cv2.GaussianBlur(frac,(0,0),12.))[...,None]
        return sample,kernel(frac)
    return blur


def alternatives(data,fraction,sigma):
    p = normalize(data[0])
    yield 'archive',p
    for width in (4,8):
        yield f'bounded{width}',estimate('bounded',width,*data)
    for name in ('direct','limited','interval'):
        yield name,reliability(p,fraction,name)
    yield 'planar',reliability(p,ndtr(data[1]/sigma),'limited')
    yield 'reg',reliability(p,fraction*data[-2][:,None]**.25,'limited')
    yield 'fallback',reliability(p,fraction,'limited',float(sigma>=.5))


def synthetic(out, sigmas=(.25,.5,.85,1.25,1.75), filename="optical-truth.csv", variable=False):
    stats = []
    for case in ('clean','both','extreme','null','few','single','static','scatter'):
        patterns = ('round','elliptical','drift') if case in ('clean','extreme') else ('round',)
        for pattern in (('variable',) if variable else patterns):
            for sigma in sigmas:
                for seed in (15,16,101,102,103):
                    data,target,(i,j),red,coords,fraction = sequence(seed,case,sigma,optics=optics(sigma,pattern))
                    truth = target[j,1]-target[i,1]
                    fine = abs(truth)>.005
                    for name,p in alternatives(data,np.clip(fraction,0,1),sigma):
                        assert p.min()>=0 and not p[data[0]==0].any()
                        np.testing.assert_allclose(p.sum(0),1.,atol=1e-12,rtol=0)
                        h = mean(p,data[3])
                        if case=='null':
                            np.testing.assert_allclose(h,target,rtol=1e-12)
                        if case=='single':
                            np.testing.assert_array_equal(h,data[3][0])
                        delta = h-target
                        grad = h[j,1]-h[i,1]
                        stats.append(dict(case=case,pattern=pattern,sigma=sigma,seed=seed,name=name,
                                     error=rms(delta),bias=delta.mean(),gradient=rms(grad-truth),
                                     color=rms(delta[:,0]-delta[:,1]),red=rms(delta[red>.05,0]),
                                     false=np.mean((abs(grad)>.02)&~fine),noise=rms((grad-truth)[~fine]),
                                     polarity=np.mean(grad[fine]*truth[fine]>0),eff=np.median(1/(p*p).sum(0))))
        print(case,len(stats),flush=True)
    table(out/filename,stats)


def real(source,out):
    with np.load(source/'data.npz') as data:
        z = {k:data[k] for k in ('x','y','w','dist','times','values','reg','sector','d','swept','rgb')}
    y,x = z['y'],z['x']
    near = z['d'][y,x]<32
    z['y'],z['x'] = y[near],x[near]
    y,x = z['y'],z['x']
    w,dist,values = [z[k][:,near] for k in ('w','dist','values')]
    swept = z['swept'][y,x]
    a,b = neighbors(z)
    use = swept[a]|swept[b]
    a,b = a[use],b[use]
    p = normalize(w)
    reference = mean(p,values)
    measurements = rows(out/'edge.csv')
    estimates = [r for r in measurements if r['model']=='gaussian' and r['channel']=='1' and int(r['usable'])]
    sigma = np.median([float(r['sigma']) for r in estimates])
    stats = []
    for mode in ('archive','direct','interval','limited','direction','shutter','reg','fallback'):
        # Train angular widths on opposite half of frames and nonadjacent sectors.
        width = sigma
        if mode in ('direction','shutter'):
            width = np.zeros_like(w)
            for i,t in enumerate(z['times']):
                for sector in range(8):
                    selected = [float(r['sigma']) for r in estimates
                                if int(r['frame'])%2!=i%2 and int(r['sector'])==(sector+4)%8
                                and (mode=='direction' or float(r['exposure'])==t)]
                    if len(selected)>=2:
                        width[i,z['sector'][y,x]==sector] = np.median(selected)
            width[width==0] = 1e-5
        v = ndtr(dist/width)
        if mode=='reg':
            v = v*z['reg'][:,None]**.25
        if mode=='archive':
            q = p
        else:
            q = reliability(p,v,mode if mode in ('direct','interval') else 'limited',float(mode!='fallback'))
        h = mean(q,values)
        np.testing.assert_allclose(q.sum(0),1.,rtol=0,atol=1e-12)
        assert not q[w==0].any() and q.min()>=0
        if mode=='fallback':
            np.testing.assert_array_equal(h,reference)
        _,delta,e = exchange(q,values[...,1],h[:,1],a,b)
        stats.append(dict(name=mode,sigma=sigma,median=np.median(abs(e)),p95=np.percentile(abs(e),95),
                          gradient=np.median(abs(delta)),neff=np.median(1/(q[:,swept]**2).sum(0)),
                          green=np.median(100*(h[swept,1]/reference[swept,1]-1)),
                          red95=np.percentile(abs(100*(h[swept,0]/reference[swept,0]-1)),95)))
    table(out/'optical-real.csv',stats)


if __name__=='__main__':
    dest,prior = map(Path,sys.argv[1:])
    for k in 'AJ':
        real(prior/('Audit'+k),dest/('opt'+k))
    synthetic(dest)
    synthetic(dest,(2.5,3.),'wide-truth.csv')
    synthetic(dest,filename='variable-truth.csv',variable=True)


def held(source, split, settings, out):
    from scripts.research.study_hdr_weights import scene, classify, overlap
    from scripts.research.study_hdr_appearance import save
    _,params,*_ = scene(split, settings)
    with np.load(source/'data.npz') as data:
        z = {k:data[k] for k in ('w','times','half','values','dist','d','sector','swept','x','y')}
    y,x = z['y'],z['x']
    near = z['d'][y,x]<32
    z['y'],z['x'] = y[near],x[near]
    y,x = z['y'],z['x']
    w,v,d = (z[k][:,near] for k in ('w','values','dist'))
    a,b = neighbors(z)
    swept = z['swept'][y,x]
    sel = swept[a]|swept[b]
    a,b = a[sel],b[sel]
    fits = [r for r in rows(out/'edge.csv') if r['model']=='gaussian' and r['channel']=='1' and int(r['usable'])]
    stats = []
    for group,labels in [('half',z['half']),('speed',z['times']>.004)]:
        results = {}
        for j in (0,1):
            use = labels==j
            sigmas = [float(r['sigma']) for r in fits if not use[int(r['frame'])]]
            width = np.median(sigmas) if sigmas else None
            p = normalize(w[use])
            vis = ndtr(d[use]/width) if width else np.ones_like(p)
            if group=='half':
                reliability_map = np.zeros_like(z['d'])
                reliability_map[y,x] = (p*(1-vis)).sum(0)
                save(out/f'deficit{j}.png',reliability_map*5)
            good = p.any(0)
            ok = good[a]&good[b]
            original = np.load(split/(('left','right','short','long')[j+2*(group=='speed')]+'.npy'))
            np.testing.assert_array_equal(good,np.isfinite(original[y,x,1]))
            for name,q in [('archive',p),('limited',reliability(p,vis,'limited'))]:
                h = mean(q,v[use])
                image = original.copy()
                image[y,x] = h
                limit,hit = classify(image,params)
                seen = np.zeros_like(hit)
                seen[limit.crop] = limit.zones.seen & (limit.zones.classes!=6)
                _,_,ex = exchange(q,v[use,...,1],h[:,1],a[ok],b[ok])
                stats.append(dict(group=group,side=j,width=width,name=name,n=len(ex),
                                  median=np.median(abs(ex)),p95=np.percentile(abs(ex),95),iou=None,repeat=None))
                if j:
                    mask,valid,prev = results[name]
                    common = valid & seen & (z['d']>=0)&(z['d']<16)
                    stats[-1]['iou'] = overlap(mask,hit,common)['iou']
                    m = common[y,x]
                    stats[-1]['repeat'] = np.median(abs(prev[m]-h[m,1]))
                else:
                    results[name] = hit,seen,h[:,1]
    table(out/'held.csv',stats)
