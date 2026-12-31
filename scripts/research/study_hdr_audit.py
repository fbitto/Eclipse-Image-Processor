"""L7.14 · Attribution on observed pairs and held-out shutter comparisons."""
from pathlib import Path
import sys
import zlib

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.research.study_hdr_weights import (normalize, mean, exchange, neighbors,
                                                table, BANDS, scene, classify, overlap, frames)
from scripts.research.study_limb_causality import stack, folds


def events(z,out):
    y,x = z['y'],z['x']
    p = normalize(z['w'])
    left,right = neighbors(z)
    swept = z['swept'][y,x]
    sel = swept[left]|swept[right]
    a,b = left[sel],right[sel]
    times = z['times']
    lo = np.where(p>0,times[:,None],np.inf).min(0)
    hi = np.where(p>0,times[:,None],0).max(0)
    eff = z['effective'][y,x]
    dom = p.argmax(0)
    tests = dict(all=np.ones(len(a),bool),entry=np.zeros(len(a),bool),exit=np.zeros(len(a),bool),
                 switch=dom[a]!=dom[b],jump=abs(eff[a]-eff[b])>=1,
                 range=(lo[a]!=lo[b])|(hi[a]!=hi[b]),dominant=np.maximum(p.max(0)[a],p.max(0)[b])>.8)
    flags = np.zeros(len(a),'u1')
    for pi,fi in zip(p,z['flags']):
        enter = (pi[a]==0)&(pi[b]>0)
        leave = (pi[a]>0)&(pi[b]==0)
        tests['entry'] |= enter
        tests['exit'] |= leave
        flags[enter] |= fi[a[enter]]
        flags[leave] |= fi[b[leave]]
    for bit,label in enumerate(('moon','sat','low','defect','footprint')):
        tests[label] = (flags & (1<<bit))>0
    tests['mixed'] = tests['moon']&(tests['sat']|tests['low'])
    tests['continuous'] = ~(tests['entry']|tests['exit'])
    summary = []
    for mode in ('pre','values'):
        h = mean(p,z[mode])
        for c in range(3):
            g = z[mode][...,c]
            share,delta,exc = exchange(p,g,h[:,c],a,b)
            for label,idx in tests.items():
                if idx.any():
                    med,tail = np.percentile(abs(exc[idx]),[50,95])
                    summary.append(dict(stage=mode,channel='RGB'[c],event=label,n=idx.sum(),median=med,
                                p95=tail,share=np.median(share[idx]),common=np.median(abs((delta-exc)[idx])),
                                top=((abs(exc)>np.percentile(abs(exc),99))&idx).sum()))
            if c==1 and mode=='values':
                heat = np.zeros_like(z['d'])
                np.maximum.at(heat,(y[a],x[a]),abs(exc))
                np.save(out/'transfer.npy',heat)
    table(out/'events.csv',summary)
    for k in ('effective','peak','mass','squares','diversity'):
        v = z[k][z['swept']]
        for dtype in ('f2','f4'):
            with np.errstate(over='ignore'):
                encoded = zlib.compress(v.astype(dtype).tobytes())
            decoded = np.frombuffer(zlib.decompress(encoded),dtype)
            print(k,dtype,len(encoded),np.max(abs(v-decoded)),np.count_nonzero((v>0)&(decoded==0)))


def radiometry(z,out):
    t,side = z['times'],z['half']
    y,x = z['y'],z['x']
    d,sector = z['d'][y,x],z['sector'][y,x]
    result = []
    def coadd(group,values):
        return mean(normalize(z['w'][group]),values[group])
    for mode in ('pre','values'):
        values = z[mode]
        pairs = {}
        shutters = np.unique(t)
        for i,s in enumerate(shutters):
            for j in (i,i+1):
                if j>=len(shutters):
                    continue
                groups = [(t==s)&(side==0),(t==shutters[j])&(side==1)]
                if all(v.any() for v in groups):
                    pairs['repeat' if i==j else 'adjacent',i] = [coadd(g,values) for g in groups]
        pairs['short',0] = [coadd(t<=.004,values),coadd(t>.004,values)]
        pairs['halves',0] = [coadd(side==0,values),coadd(side==1,values)]
        for (label,i),(a,b) in pairs.items():
            shared = np.isfinite(a+b).all(1)&(a>0).all(1)&(b>0).all(1)
            for split in (0,1):
                train = shared&(d>=32)&(sector%2==split)
                test = shared&(d<16)&(sector%2!=split)
                if not test.any():
                    continue
                gain = np.median(a[train,1]/b[train,1]) if train.sum()>=100 else np.nan
                for region in [-1,*range(8)]:
                    use = test if region<0 else test&(sector==region)
                    if not use.any():
                        continue
                    u,v = a[use],b[use]
                    raw = 200*(v-u)/(u+v)
                    corrected = 200*(gain*v-u)/(gain*v+u)
                    result.append(dict(stage=mode,label=label,i=i,train=split,sector=region,n=len(u),
                        gain=gain,red=np.median(abs(raw[:,0])),green=np.median(abs(raw[:,1])),
                        blue=np.median(abs(raw[:,2])),bias=np.median(raw[:,1]),corrected=np.median(abs(corrected[:,1]))))
    table(out/'radiometry.csv',result)


def emission(folder,settings,prior,out):
    _,p,_,rgb,d,sector,_ = scene(folder,settings)
    ids = frames(folder)
    train,first,second = folds(ids)
    data = np.load(prior/'training.npz')
    np.testing.assert_array_equal(train,data['train'])
    allrows = []
    def detect(group):
        image = stack(folder,group)
        limit,mask = classify(image,p)
        seen = np.zeros_like(mask)
        seen[limit.crop] = limit.zones.seen & (limit.zones.classes!=6)
        return mask,seen & (d>=0)&(d<32)
    short,observed = detect([i for i in train if float(ids[i]['exposure'])<=.004])
    full,seen = detect(train)
    refs = dict(fixed=(full,seen),short=(short,observed),consensus=(full&short,seen&observed))
    for k in ('prob','weighted'):
        refs[k] = (data[k]>=.5,np.isfinite(data[k]))
    for j,group in enumerate((first,second)):
        mask,visible = detect(group)
        for key,(target,support) in refs.items():
            common = support & visible
            r = overlap(target,mask,common)
            v = data[key] if key in data.files else target
            allrows.append(dict(reference=key,fold=j,brier=np.mean((v[common].astype(float)-mask[common])**2),**r))
    table(out/'emission.csv',allrows)


if __name__ == '__main__':
    folder,settings,prior,out = map(Path,sys.argv[1:])
    with np.load(out/'data.npz') as data:
        z = dict(data)
    events(z,out)
    radiometry(z,out)
    emission(folder,settings,prior,out)
