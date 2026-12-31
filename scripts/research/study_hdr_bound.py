"""L7.14 · Follow-up of the effective-support constraint on native registered masks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import resource
import sys
import time
from threading import Event

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.research.study_hdr_weights import estimate, mean, exchange, neighbors, table
from core.cancellation import cancellation_scope, ProcessingCancelled


def run(out):
    with np.load(out/'data.npz') as data:
        z = {k:data[k] for k in ('w','values','dist','d','sector','swept','x','y','rgb','frames')}
    y,x = z['y'],z['x']
    d = z['d'][y,x]
    a,b = neighbors(z)
    swept = z['swept'][y,x]
    keep = swept[a]|swept[b]
    a,b = a[keep],b[keep]
    sectors = z['sector'][y[a],x[a]]
    w = z['w']
    def block(sl,width):
        return estimate('bounded',width,w[:,sl],z['dist'][:,sl],None,None,None,None,d[sl])
    chunks = [slice(i,i+4096) for i in range(0,len(d),4096)]
    print('resident initial peak',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    cancel = Event()
    try:
        with cancellation_scope(cancel):
            for sl in chunks:
                block(sl,4)
                start = time.monotonic()
                cancel.set()
    except ProcessingCancelled:
        print('cancel ms',1000*(time.monotonic()-start))
    else:
        raise AssertionError('Cancellation ignored')
    with ThreadPoolExecutor(2) as pool:
        for i,q in enumerate(pool.map(lambda sl:block(sl,4),chunks)):
            np.testing.assert_array_equal(q,block(chunks[i],4))
    print('two workers peak',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    stats = []
    for width in (0,3,3.5,4,4.5,5,6,7):
        p = np.empty_like(w,float)
        for sl in chunks:
            p[:,sl] = block(sl,width)
        h = mean(p,z['values'])
        g = z['rgb'][y,x]
        unchanged = (z['frames'][y,x]==1)|~((z['dist']<width)&(w>0)).any(0)
        h[unchanged] = g[unchanged]
        share,delta,exc = exchange(p,z['values'][...,1],h[:,1],a,b)
        if not width:
            reference = abs(exc)
        if width==4:
            image = z['rgb'].copy()
            image[y,x] = h
            with (out/'bounded4.npy').open('xb') as stream:
                np.save(stream,image)
            rng = np.random.default_rng(714)
            indices = [np.flatnonzero(sectors==s) for s in range(8)]
            changes = []
            for pick in rng.integers(8,size=(500,8)):
                idx = np.concatenate([indices[k] for k in pick])
                changes.append(100*(1-np.median(abs(exc[idx]))/np.median(reference[idx])))
            print('sector resampling',np.percentile(changes,[2.5,50,97.5]))
        stats.append(dict(width=width,ex50=np.median(abs(exc)),ex95=np.percentile(abs(exc),95),
                          ex99=np.percentile(abs(exc),99),reduction=100*(1-np.median(abs(exc))/np.median(reference)),
                          share=np.median(share),gradient=np.median(abs(delta)),
                          blue=np.median(100*(h[swept,2]/g[swept,2]-1))))
    table(out/'sensitivity.csv',stats)
    print('whole study peak',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def split_checks(out,folder,settings):
    from scripts.research.study_hdr_weights import scene, classify, overlap
    _,params,_,_,_,_,_ = scene(folder,settings)
    with np.load(out/'data.npz') as data:
        z = {k:data[k] for k in ('w','times','half','reg','values','dist','d','sector','swept','x','y','rgb','frames')}
    y,x = z['y'],z['x']
    d = z['d'][y,x]
    a,b = neighbors(z)
    swept = z['swept'][y,x]
    keep = (swept[a]|swept[b]) & (d[a]<32) & (d[b]<32)
    a,b = a[keep],b[keep]
    stats = []
    for group in ('half','short'):
        masks = []
        for j in (0,1):
            use = (z['half'] if group=='half' else z['times']>.004)==j
            original = np.load(folder/(('left','right','short','long')[j+2*(group=='short')]+'.npy'))
            w,values,dist = (z[k][use] for k in ('w','values','dist'))
            valid = w.any(0)
            good = valid[a]&valid[b]
            left,right = a[good],b[good]
            np.testing.assert_array_equal(valid,np.isfinite(original[y,x,1]))
            masks.append({})
            for width in (0,3.5,4,4.5,5,6,8):
                p = estimate('bounded',width,w,dist,None,None,None,None,d)
                h = mean(p,values)
                use = ((dist<width)&(w>0)).any(0)&((w>0).sum(0)>1)
                image = original.copy()
                image[y[use],x[use]] = h[use]
                limit,hit = classify(image,params)
                seen = np.zeros_like(hit)
                seen[limit.crop] = limit.zones.seen & (limit.zones.classes!=6)
                masks[j][width] = hit,seen
                _,delta,exc = exchange(p,values[...,1],image[y,x,1].astype(float),left,right)
                stats.append(dict(group=group,side=j,width=width,n=len(left),median=np.median(abs(exc)),
                                  p95=np.percentile(abs(exc),95),gradient=np.median(abs(delta)),iou=None))
                if j:
                    mask,ok = masks[0][width]
                    common = ok & seen & (z['d']>=0)&(z['d']<16)
                    stats[-1]['iou'] = overlap(mask,hit,common)['iou']
    table(out/'splits.csv',stats)


if __name__ == '__main__':
    out = Path(sys.argv[1])
    if len(sys.argv)==2:
        run(out)
    else:
        split_checks(out,*map(Path,sys.argv[2:]))
