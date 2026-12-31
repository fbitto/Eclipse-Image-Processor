"""L7.14 · Counterfactuals in known linear light. Camera constants are synthetic."""
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_limb_truth import scene, RADIUS
from scripts.research.study_hdr_weights import candidates, curve, distance, estimate, mean, neighbors, table


def sequence(seed, case, sigma=.85, *, optics=None):
    crop = np.s_[160:480,160:480]
    x,y,light,detail,red = (v[crop] for v in scene(714))
    rng = np.random.default_rng(seed)
    red = red+.7*np.exp(-((x+110)**2+(y-4)**2)/2)
    sky = (light+detail)[...,None]+red[...,None]*np.array([1.,.08,.14],'f4')
    target = cv2.GaussianBlur(sky,(0,0),sigma) if optics is None else optics(sky)
    support = []
    times = np.array([1.,4.,16.]*3)
    if case == 'few':
        times = np.array([1.,4.])
    if case == 'extreme':
        times = np.array([.04,1.,4.,128.]*2)
    if case == 'single':
        times = np.array([1.])
    weights, values, distances, sat, reg = [],[],[],[],[]
    for i, t in enumerate(np.linspace(-1,1,len(times))):
        shutter = times[i]
        motion = 0 if case=='static' else 9
        r = np.hypot(x+3-t*motion,y-2-t*motion/3)
        visible = r>=113
        if case in ('both','extreme'):
            visible &= r>=113+1.4*np.sin(17*np.arctan2(y,x))
        if optics is None:
            sample = cv2.GaussianBlur(sky*visible[...,None],(0,0),sigma)
        else:
            sample, fraction = optics(sky,visible,shutter)
        if case in ('both','scatter'):
            sample += (.002*shutter*np.exp(-abs(r-113)/4))[...,None]
        # Integer camera translation with known inverse, plus residual alignment error.
        step = i%5-2
        residual = (-1)**i*(.25+.5*abs(t)) if case in ('shift','both') else 0
        camera = np.roll(sample,step,axis=1)
        signal = rng.poisson(camera*shutter*8000)+rng.normal(0,4,camera.shape)
        excess = np.maximum(0,signal-30000)
        signal += .1*(np.roll(excess,1,axis=0)+np.roll(excess,-1,axis=0))
        high = signal.max(axis=2)
        def aligned(a):
            return cv2.remap(a,(x+160+step+residual).astype('f4'),y+160,cv2.INTER_LINEAR)
        clipped = aligned((high>=30000).astype('f4'))>0
        if optics is not None:
            support.append(aligned(np.roll(fraction,step,axis=1)))
        moon = aligned(np.roll((~visible).astype('f4'),step,axis=1))>0
        sample = aligned(np.minimum(signal,30000))/(shutter*8000)
        if case in ('gain','both'):
            sample = sample*(1+.04*np.sin(5*i))+.002*t*x[...,None]/128
        if case=='null':
            sample = target
        dist = distance(moon)
        safe = distance(clipped)
        w = shutter*curve('smooth',(np.minimum(dist,safe)+.5)/192)*aligned(np.clip((30000-high)/5000,0,1))
        w[moon|clipped|((x==119)&(y==0))|(np.abs(x)>=150)] = 0
        weights.append(w)
        values.append(sample)
        distances.append(dist)
        sat.append(safe)
        reg.append(1/(1+residual**2))
    valid = np.sum(weights,axis=0)>0
    _,labels = cv2.connectedComponents((~valid).astype('u1'))
    d = distance(labels==labels[160,160])
    iy,ix = np.nonzero(valid&(d<16))
    def select(items):
        return np.stack(items)[:,iy,ix]
    pair = neighbors(dict(y=iy,x=ix,d=d))
    result = ((select(weights),select(distances),select(sat),select(values),times,np.array(reg),
               d[iy,ix]),target[iy,ix],pair,red[iy,ix],(iy,ix))
    return result if optics is None else (*result,select(support))


def rms(z):
    return np.sqrt(np.mean(z**2))


def trial(seed,case,shortlist=None,sigma=.85):
    data,target,(a,b),red,coords = sequence(seed,case,sigma)
    gradient = target[b,1]-target[a,1]
    fine = abs(gradient)>.005
    def boundary(mask):
        plane = np.ones((320,320),'u1')
        left = a[mask[a]!=mask[b]]
        right = b[mask[a]!=mask[b]]
        positive = np.where(mask[left],left,right)
        plane[coords[0][positive],coords[1][positive]] = 0
        return plane
    hit = target[:,0]-target[:,1]>.08
    edge = boundary(hit)
    ref = cv2.distanceTransform(edge,cv2.DIST_L2,5)
    for name,kind,width in candidates(RADIUS):
        if shortlist and name not in shortlist:
            continue
        p = estimate(kind,width,*data)
        assert np.isfinite(p).all() and p.min()>=0 and not p[data[0]==0].any()
        np.testing.assert_allclose(p.sum(0),1.,rtol=0,atol=1e-12)
        h = mean(p,data[3])
        if case=='null':
            np.testing.assert_allclose(h,target,rtol=1e-12)
        if case=='single':
            np.testing.assert_array_equal(h,data[3][0])
        delta = h-target
        observed = h[b,1]-h[a,1]
        chroma = h[:,0]-h[:,1]
        truth = target[:,0]-target[:,1]
        detected = boundary(chroma>.08)
        observed_dist = cv2.distanceTransform(detected,cv2.DIST_L2,5)
        edge90 = np.percentile(np.r_[ref[detected==0],observed_dist[edge==0]],90)
        yield dict(seed=seed,case=case,sigma=sigma,name=name,n=len(h),bias=delta.mean(),rmse=rms(delta),
                   relative=rms(delta/target),mae=np.median(abs(delta)),p99=np.percentile(abs(delta),99),
                   gradient=rms(observed-gradient),contrast=rms(observed)/rms(gradient),
                   polarity=np.mean(observed[fine]*gradient[fine]>0),
                   detail=np.dot(observed,gradient)/np.dot(gradient,gradient),
                   false_edges=np.mean((abs(observed)>.02)&~fine),
                   noise=rms(observed[~fine]-gradient[~fine]),color=rms(chroma-truth),
                   emission=rms(delta[red>.05,0]),edge90=edge90,edge_mismatch=np.mean((chroma>.08)!=hit),
                   eff=np.median(1/(p*p).sum(0)))


if __name__ == '__main__':
    records = []
    for case in ('null','clean','gain','shift','both','static','few','single','extreme','scatter'):
        for seed in range(3):
            records.extend(trial(seed,case))
        print(case,len(records),flush=True)
    table(Path(sys.argv[1]),records)
    if len(sys.argv)>2:
        controls = [r for sigma in (.25,.5,.85,1.25,1.75)
                    for case in ('clean','extreme','shift','both') for seed in range(3,8)
                    for r in trial(seed,case,{'archive','smooth4','bounded4','bounded8'},sigma)]
        table(Path(sys.argv[2]),controls)
