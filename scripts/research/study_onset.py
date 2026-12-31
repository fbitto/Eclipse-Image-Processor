"""L7.15. Audit native filter onset without modifying any production layer."""
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.research.study_limb_witnesses import capture, experiment, master, geometry, classify, blend, table
from core.presentation import psb_base, psb_presentation_settings
from core.limb_protection import protected_alpha
from core.memory import MemoryBudget


def edges(mask):
    """Flat indices of right and down pairs with two valid endpoints."""
    ii = np.arange(mask.size).reshape(mask.shape)
    pairs = []
    for axis in (0,1):
        m = np.moveaxis(mask,axis,0)
        pairs.append(np.moveaxis(ii,axis,0)[:-1][m[1:] & m[:-1]])
    return np.concatenate(pairs),np.r_[pairs[0]+mask.shape[1],pairs[1]+1]


def decompose(base, response, alpha, i, j):
    """Symmetric product difference. Extend the active response over a missing endpoint."""
    b, r, a = (x.ravel() for x in (base,response,alpha))
    u,v = np.where(a[i]>0,r[i],r[j]),np.where(a[j]>0,r[j],r[i])
    return b[j]-b[i], (v-u)*(.5*(a[i]+a[j])), .5*(u+v)*(a[j]-a[i])


def ramp_distance(a,alpha,axes):
    # As in EIP, only the connected zero-response area on observed pixels seeds a fade.
    x,y = map(round,axes[:2])
    outside = (alpha==0).astype('u1')
    if not outside[y,x]:
        return np.full_like(a,np.inf)
    cv2.floodFill(outside,None,(x,y),2,flags=8)
    seeds = (outside==2)&np.isfinite(a)
    return cv2.distanceTransform((~seeds).astype('u1'),2,0)-.5 if seeds.any() else np.full_like(a,np.inf)


def p99(z):
    return float(np.percentile(abs(z),99)) if len(z) else None


def audit(settings,out,prior):
    out.mkdir()
    a,p,b,rgb,axes = experiment(master(settings))
    valid = np.isfinite(a)
    d,sector = geometry(a,axes)
    d[~valid] = -1
    limit,red = classify(rgb,p)
    display = psb_presentation_settings(a,valid,rgb=rgb,params=p)
    base,color = psb_base(a,p,display,rgb)
    print('reference circle to contour scale change',np.max(abs(b-base)))
    np.savez(out/'source.npz',a=a,d=d,sector=sector,b=base,color=color,red=red,
             axes=axes,solar=[p['sx'],p['sy'],p['sr']],stats=p['statistics_mask'])
    i,j = edges(valid & (d<64))
    records = []
    stack = base
    for name,code,mask,mode,raw in capture(a,p):
        layer,alpha = code/65535.,mask/65535.
        response = blend(base,layer,1.,mode,1.)-base
        result = blend(base,layer,alpha,mode,.4)
        parts = decompose(base,response,.4*alpha,i,j)
        delta = result.flat[j]-result.flat[i]
        np.testing.assert_allclose(sum(parts),delta,rtol=0,atol=2e-15)
        assert not mask[~valid].any()
        family = 'fnrgf' if name=='continuous' else name
        soft = protected_alpha(a,dict(p,limb_width_px=2.5),family,mask,MemoryBudget())[:]
        gate = limit.check(dict(image=code,alpha=mask))
        active = (alpha.flat[i]>0)&(alpha.flat[j]>0)
        crossing = (alpha.flat[i]>0)^(alpha.flat[j]>0)
        for tag,test in [('active',active),('cutoff',crossing),('all',np.ones(len(i),bool))]:
            idx = test & np.isfinite(raw.flat[i])&np.isfinite(raw.flat[j])
            records.append(dict(layer=name,mode=mode,region=tag,n=test.sum(),
                         raw=p99(raw.flat[i[idx]]-raw.flat[j[idx]]),encoded=p99(layer.flat[i[idx]]-layer.flat[j[idx]]),
                         base=p99(parts[0][test]),response=p99(parts[1][test]),onset=p99(parts[2][test]),
                         combined=p99(delta[test]),gate=gate['verdict'],changed=np.count_nonzero(mask!=soft)))
        if name in ('continuous','rhef'):
            stack = blend(stack,layer,alpha,mode,.4)
        np.savez(out/(name+'.npz'),code=code,mask=mask,soft=soft,mode=mode)
    from core.colour import set_luminosity
    if prior.is_file():
        np.testing.assert_array_equal(set_luminosity(color,stack).astype('f4'),np.load(prior))
    table(out/'layers.csv',records)
    print('verified',out,len(records))


if __name__=='__main__' and sys.argv[1]=='audit':
    audit(*map(Path,sys.argv[2:]))


def curve(kind,t):
    from scipy.special import ndtr
    x = np.clip(t,0.,1.)
    if kind=='linear':
        return x
    if kind=='quintic':
        return x**3*(10+x*(6*x-15))
    if kind=='cosine':
        return .5-.5*np.cos(np.pi*x)
    if kind=='normal':
        return (ndtr(6*x-3)-ndtr(-3))/(ndtr(3)-ndtr(-3))
    return x*x*(3-2*x)


def normalized(z,mask,sigma):
    def blur(a):
        return cv2.GaussianBlur(a,(0,0),sigma)
    return blur(np.where(mask,z,0.))/np.maximum(1e-10,blur(mask.astype(float)))


def recipes():
    yield 'off',0
    for kind in ('linear','smooth','quintic','cosine','normal'):
        for width in (.5,1,1.5,2,2.5,3,4,6,8,12,16,24,32):
            yield kind,width
    for kind in ('support','geometry','emission','multiscale','brightness','neutral'):
        for width in (2.5,4,8):
            yield kind,width


def factors(kind,width,ramp,coverage,emission,angle):
    if not width:
        return np.ones_like(ramp)
    if kind=='geometry':
        width = width*(1+.35*np.sin(angle)**2)
    if kind=='support':
        width = width*(2-coverage)
    if kind=='emission':
        width = width*(1+np.exp(-emission/2))
    return curve(kind,ramp/width)


def sweep(folder):
    with np.load(folder/'source.npz') as data:
        z = dict(data)
    valid = z['d']>=0
    region = valid&(z['d']<66)
    y,x = np.where(region)
    d,sector,red,base = [z[k][y,x] for k in ('d','sector','red','b')]
    angles = np.arctan2(y-z['axes'][1],x-z['axes'][0])
    coverage = cv2.blur(z['stats'].astype('f4'),(11,11))[y,x]
    emission = cv2.distanceTransform((~z['red']).astype('u1'),2,0)[y,x]
    i,j = edges(region)
    index = np.full(region.shape,-1,int)
    index[y,x] = np.arange(len(y))
    i,j = index.flat[i],index.flat[j]
    layers = {}
    geometry_rows = []
    for name in ('nrgf','fnrgf','continuous','rhef'):
        f = np.load(folder/(name+'.npz'))
        alpha = f['mask']/65535.
        code = f['code']/65535.
        mode = str(f['mode'])
        ramp = ramp_distance(z['a'],alpha,z['axes'])[y,x]
        active = alpha>0
        low = normalized(code,active,2.5)[y,x]
        ref = f['soft'][y,x]/65535.
        layers[name] = code[y,x],alpha[y,x],mode,ramp,low,ref
        cross = (alpha[y,x][i]>0)^(alpha[y,x][j]>0)
        solar = np.hypot(x-z['solar'][0],y-z['solar'][1])-z['solar'][2]
        stat = cv2.distanceTransform((~z['stats']).astype('u1'),2,0)[y,x]
        for s in range(8):
            group = i[cross&(sector[i]==s)]
            if len(group):
                geometry_rows.append(dict(layer=name,sector=s,n=len(group),gap=np.median(d[group]),
                                    solar=np.median(solar[group]),stats=np.median(stat[group]),
                                    red=np.median(emission[group])))
    table(folder/'geometry.csv',geometry_rows)
    scores,profiles = [],[]
    for key in (*layers,'stack'):
        keys = ('continuous','rhef') if key=='stack' else (key,)
        affected = np.logical_or.reduce([layers[k][1]!=layers[k][-1] for k in keys])
        cross = (affected[i]^affected[j]) & (d[i]<32)&(d[j]<32)
        band = (d[i]<32)&(d[j]<32)
        outer = (d[i]>=32)&(d[j]>=32)
        for kind,width in recipes():
            result = base
            for k in keys:
                code,alpha,mode,ramp,low,ref = layers[k]
                amount = factors(kind,width,ramp,coverage,emission,angles)
                if kind=='smooth' and width==2.5:
                    np.testing.assert_allclose(alpha*amount,ref,atol=1/65535)
                    amount = np.divide(ref,alpha,out=np.ones_like(ref),where=alpha>0)
                if kind=='neutral':
                    neutral = 1 if mode=='Multiply' else .5
                    layer = neutral+amount*(code-neutral)
                    current = blend(result,layer,alpha,mode,.4)
                    np.testing.assert_allclose(current,blend(result,code,alpha*amount,mode,.4),atol=2e-7)
                elif kind in ('multiscale','brightness'):
                    low_amount = curve('smooth',ramp/(width*2))
                    # Split the local mean response from detail, without blurring the base.
                    coarse = blend(result,low,alpha,mode,.4)-result
                    detail = blend(result,code,alpha,mode,.4)-result-coarse
                    if kind=='brightness':
                        low_amount = amount*(1-.5*np.exp(-np.maximum(ramp,0)/width))
                    current = result+amount*detail+low_amount*coarse
                else:
                    current = blend(result,code,alpha*amount,mode,.4)
                result = current
            delta = result-base
            slope = result[j]-result[i]
            if kind=='off':
                baseline = slope
            def step(use):
                return 100*p99(slope[use]) if use.any() else None
            rings = np.bincount(d.astype(int),weights=delta)/np.maximum(1,np.bincount(d.astype(int)))
            near = rings[:16]-np.polyval(np.polyfit(np.arange(16,41),rings[16:41],1),np.arange(16))
            scores.append(dict(layer=key,kind=kind,width=width,cross=step(cross),band=step(band),
                         peak=100*np.max(abs(near)),bright=100*near.max(),dark=100*near.min(),
                         halo=(abs(near)>.01).sum(),outer=np.std(slope[outer])/np.std(baseline[outer]),
                         core=100*np.mean(abs(delta[red])) if red.any() else None,
                         clip=np.mean((result<0)|(result>1)),inner=100*np.mean(result[d<16])))
            if kind=='off' or width in (2.5,4,8):
                for s in range(8):
                    for left,right in zip((0,1,2,4,8,16,32),(1,2,4,8,16,32,64)):
                        use = (sector==s)&(d>=left)&(d<right)
                        if use.any():
                            profiles.append(dict(layer=key,kind=kind,width=width,sector=s,band=left,n=use.sum(),
                                         mean=100*delta[use].mean(),p99=step(use[i]&use[j])))
        print(key,len(scores),flush=True)
    table(folder/'onset.csv',scores)
    table(folder/'sector.csv',profiles)


if __name__=='__main__' and sys.argv[1]=='sweep':
    sweep(Path(sys.argv[2]))


def references(out):
    """Compare masked and unobscured input at identical settings and coordinates."""
    from scripts.research.study_limb_truth import scene
    from scripts.research.study_lunar_limb import parameters
    x,y,light,detail,red = (v[160:480,160:480] for v in scene(715))
    sky = (light+detail+.35*red).astype('f4')
    p = parameters((160.,160.,104.),x.shape,4)
    for k in p:
        if k.endswith('_enabled') and k[:-8] not in ('nrgf','fnrgf','rhef'):
            p[k] = False
    axes = [157.,162.,113.,105.,15.]
    p.update(limb=dict(mode='contour',axes=axes),nrgf_rad=10)
    r = np.hypot(x,y)
    stats = []
    for shape in ('offset','irregular','static'):
        gap = np.maximum(np.hypot(x-6,y-5),np.hypot(x+12,y+1))<113
        if shape=='irregular':
            gap = np.maximum(np.hypot(x-6,y-5),np.hypot(x+12,y+1))<113+2*np.sin(21*np.arctan2(y,x))
        if shape=='static':
            gap = np.hypot(x+6,y-1)<108
        for sigma in (.25,.85,1.75):
            for seed in (15,101,102):
                rng = np.random.default_rng(seed)
                truth = cv2.GaussianBlur(sky,(0,0),sigma)
                noise = (rng.poisson(truth*10000)-truth*10000)/10000
                observed = cv2.GaussianBlur(np.where(gap,0.,sky),(0,0),sigma)
                image = np.where(gap,np.nan,observed+noise).astype('f4')
                complete = (truth+noise).astype('f4')
                use = np.isfinite(image)
                d = cv2.distanceTransform(use.astype('u1'),2,0)-.5
                band = use&(d<16)
                i,j = edges(band)
                reference = dict(p,valid_mask=np.ones_like(use),statistics_mask=np.ones_like(use))
                comparison = dict(p,valid_mask=use,statistics_mask=use)
                for first,second in zip(capture(complete,reference),capture(image,comparison),strict=True):
                    name,layer,alpha,mode,_ = first
                    code,mask = second[1:3]
                    target = blend(truth,layer/65535.,alpha/65535.,mode,.4)
                    ramp = ramp_distance(image,mask,axes)
                    expected = target.flat[j]-target.flat[i]
                    fine = abs(expected)>.005
                    for kind,width in [('off',0),('smooth',2.5),('linear',6),('smooth',8),('smooth',16)]:
                        fade = 1 if not width else curve(kind,ramp/width)
                        out_image = blend(truth,code/65535.,fade*(mask/65535.),mode,.4)
                        grad = out_image.flat[j]-out_image.flat[i]
                        delta = out_image-target
                        stats.append(dict(shape=shape,sigma=sigma,seed=seed,layer=name,kind=kind,width=width,
                                     rmse=np.sqrt(np.mean(delta[band]**2)),bias=delta[band].mean(),
                                     gradient=np.sqrt(np.mean((grad-expected)**2)),polarity=np.mean(expected[fine]*grad[fine]>0),
                                     emit=np.mean(abs(delta[(red>.05)&band])),jump=p99(grad)))
    table(out/'references.csv',stats)


if __name__=='__main__' and sys.argv[1]=='truth':
    references(Path(sys.argv[2]))


def adaptive(folder, prior):
    """Compare local normal, exposure count and confidence on the same pair population."""
    from scripts.research.study_hdr_weights import rows
    with np.load(folder/'source.npz') as data:
        z = dict(data)
    valid = z['d']>=0
    d = z['d']
    _,labels = cv2.connectedComponents((~valid).astype('u1'))
    gap = labels==labels[round(z['axes'][1]),round(z['axes'][0])]
    signed = np.where(gap,.5-cv2.distanceTransform(gap.astype('u1'),2,0),d)
    dy,dx = np.gradient(cv2.GaussianBlur(signed,(0,0),1.))
    normal = np.arctan2(dy,dx)
    y,x = np.where(valid&(d<66))
    i,j = edges(valid&(d<32))
    key = np.full(d.shape,-1,int)
    key[y,x] = np.arange(len(y))
    i,j = key.flat[i],key.flat[j]
    layers = []
    touched = np.zeros_like(y,bool)
    for name in ('continuous','rhef'):
        with np.load(folder/(name+'.npz')) as file:
            alpha = file['mask']
            ramp = ramp_distance(z['a'],alpha,z['axes'])[y,x]
            touched |= alpha[y,x]!=file['soft'][y,x]
            layers.append((file['code'][y,x]/65535.,alpha[y,x]/65535.,str(file['mode']),ramp))
    cross = touched[i]^touched[j]
    base = z['b'][y,x]
    width = np.full(len(x),4.)
    options = dict(contour=np.maximum(.5,d[y,x]),normal=width*(1+.35*np.sin(normal[y,x])**2))
    if prior.is_dir():
        with np.load(prior/'data.npz') as data:
            w = data['w']
            counts = w.sum(0)**2/np.maximum((w*w).sum(0),1.e-30)
            quality = np.average(data['reg'][:,None]*w,axis=0)*len(w)/np.maximum(w.sum(0),1.e-30)
            for name,v in [('count',1/np.sqrt(np.maximum(counts,1))),('registration',1-quality)]:
                field = np.zeros_like(d)
                field[data['y'],data['x']] = v
                options[name] = width*(1+field[y,x])
        fits = rows(folder.parent/('opt'+folder.name)/'edge.csv')
        widths = []
        for s in range(8):
            group = [float(r['sigma']) for r in fits if r['model']=='gaussian' and r['channel']=='1'
                     and int(r['usable']) and int(r['sector'])==(s+4)%8]
            widths.append(np.median(group) if group else 1.25)
        # Interpolate sector centers across the seam.
        theta = np.arctan2(y-z['axes'][1],x-z['axes'][0])
        options['optical'] = 2*np.interp(theta*4/np.pi,np.arange(8)+.5,widths,period=8)
    results = []
    for kind in [*options, 'independent']:
        pairs = [(None,None)] if kind!='independent' else [(a,b) for a in (0,2.5,4,6,8) for b in (0,2.5,4,6,8)]
        for widths in pairs:
            out = base
            for (layer,alpha,mode,ramp),w in zip(layers,widths):
                if kind=='contour':
                    amount = curve('smooth',options[kind]/4)
                elif kind=='independent':
                    amount = curve('smooth',ramp/w) if w else 1
                else:
                    amount = curve('smooth',ramp/options[kind])
                out = blend(out,layer,alpha*amount,mode,.4)
            delta = out-base
            rings = d[y,x].astype(int)
            means = np.bincount(rings,weights=delta)/np.maximum(1,np.bincount(rings))
            near = means[:16]-np.polyval(np.polyfit(np.arange(16,41),means[16:41],1),np.arange(16))
            results.append(dict(kind=kind,continuous=widths[0],rhef=widths[1],
                                cross=100*p99((out[j]-out[i])[cross]),peak=100*np.max(abs(near))))
    table(folder/'adaptive.csv',results)


if __name__=='__main__' and sys.argv[1]=='adaptive':
    adaptive(*map(Path,sys.argv[2:]))
