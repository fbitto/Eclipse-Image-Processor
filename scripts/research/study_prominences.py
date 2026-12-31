"""Private L7.16 study. Run from repository root with PYTHONPATH=. and retained L7.14/15 artifacts."""
from pathlib import Path
import sys
from contextlib import redirect_stdout

import cv2
import numpy as np
from scipy import ndimage as ndi
import tifffile

from core.prominences import prominence_settings, prominence_layer, composite_prominences
from core.warmth import blend_warmth, colour_layers
from scripts.research.study_hdr_appearance import save
from scripts.research.study_lunar_limb import master, experiment
from scripts.research.study_registration import table, sample, frames

ROOT = Path('artifacts')
Y = np.array([.2126, .7152, .0722])
POINTS = {'A': (238,519), 'J': (150,505)}


def source(k, settings, out):
    a,p,_,rgb,axes = experiment(master(settings))
    z = np.load(ROOT/'l715'/k/'source.npz')
    np.testing.assert_array_equal(a,z['a'])
    np.testing.assert_allclose(axes,z['axes'])
    np.save(out/'rgb.npy',rgb)
    if k not in POINTS:
        return
    folder = ROOT/'l714'/k
    archive = np.load(ROOT/'l714'/('Audit'+k)/'archive.npy')
    np.testing.assert_allclose(rgb,archive,atol=.005,rtol=2e-6)
    st = prominence_settings(rgb,p)
    _,m = prominence_layer(rgb,p,st)
    y,x = np.ogrid[:len(a),:a.shape[1]]
    cx,cy = POINTS[k]
    region = (abs(x-cx)<37)&(abs(y-cy)<39)&(m>0)
    np.save(out/'region.npy',region)
    print('source',k,region.sum(),st['reference'],np.percentile(rgb[region]/st['reference'],[10,50,90],axis=0))
    records = []
    groups = {}
    for i,row in frames(folder).items():
        f = sample(folder,i)
        t = float(row['exposure'])
        w = f['w'][region].astype(float)
        v = np.nan_to_num(f['rgb'][region]).astype(float)
        records.append(dict(index=i,seconds=t,half=row['half'],used=(w>0).sum(),saturated=f['sat'][region].sum(),
                            mass=w.sum(), **{c:v[:,j].max() for j,c in enumerate('RGB')}))
        for name in (str(t), 'short' if t<=.004 else 'long','all'):
            sw,sv = groups.setdefault((name,int(row['half'])),(np.zeros_like(w),np.zeros_like(v)))
            sw += w
            sv += w[:,None]*v
    table(out/'frames.csv',records)
    results = []
    for name in sorted(set(n for n,_ in groups)):
        pair = [groups.get((name,h)) for h in (0,1)]
        if any(entry is None for entry in pair):
            continue
        common = (pair[0][0]>0)&(pair[1][0]>0)
        if common.sum()<3:
            print(name,'common',common.sum())
            continue
        v,b = [sv[common]/sw[common,None] for sw,sv in pair]
        target = rgb[region][common]
        for j,c in enumerate('RGB'):
            results.append(dict(group=name,channel=c,n=len(v),repeat=np.corrcoef(v[:,j],b[:,j])[0,1],
                            master=np.corrcoef((v+b)[:,j],target[:,j])[0,1],
                            scatter=np.median(abs(v-b)[:,j])/np.median(target[:,j])))
    table(out/'repeats.csv',results)


def inputs(out):
    k = out.name
    rgb = np.load(out/'rgb.npy')
    z = np.load(ROOT/'l715'/k/'source.npz')
    sx,sy,sr = z['solar']
    p = dict(sx=sx,sy=sy,sr=sr,limb=dict(mode='contour',axes=z['axes'].tolist()))
    if k in POINTS:
        base = tifffile.imread(ROOT/'l715/preset'/('contour'+k)/'psb.tif')/65535.
    else:
        from core.colour import set_luminosity
        from scripts.research.study_onset import blend
        mono = z['b']
        for key in ('continuous','rhef'):
            layer = np.load(ROOT/'l715'/k/(key+'.npz'))
            mono = blend(mono,layer['code']/65535.,layer['soft']/65535.,str(layer['mode']),.4)
        base = set_luminosity(z['color'],mono)
    return rgb,p,base


def regions(k,m,rgb):
    dist = ndi.distance_transform_edt(m>0)
    y,x = np.ogrid[:len(m),:m.shape[1]]
    if k in POINTS:
        cx,cy = POINTS[k]
        roi = (x>=cx-36)&(x<cx+21)&(abs(y-cy)<=38)
    else:
        cy,cx = np.unravel_index(dist.argmax(),dist.shape)
        roi = (abs(x-cx)<55)&(abs(y-cy)<55)
    core = roi & (dist>=min(6,dist.max()))
    edge = roi & (dist>0)&(dist<=2)
    surround = roi & (m==0)&np.isfinite(rgb).all(2)&(ndi.distance_transform_edt(m==0)<6)
    return core,edge,surround


def measure(image,m,areas):
    core,edge,outer = areas
    lum = image @ Y
    low,median,high = np.percentile(lum[core],[10,50,90])
    h,s,_ = np.median(cv2.cvtColor(image[core].astype('f4')[:,None],cv2.COLOR_RGB2HSV)[:,0],axis=0)
    grad = np.hypot(*np.gradient(lum))
    return dict(core=median,low=low,high=high,span=high-low,edge=np.median(lum[edge]),
                outside=np.median(lum[outer]),dark=np.percentile(lum[edge],5),bright=np.percentile(lum[edge],95),
                step=np.percentile(grad[edge],95),detail=np.std((lum-ndi.gaussian_filter(lum,1.5))[core]),
                hue=h,saturation=s,coverage=(m>0).sum(),mass=m.sum()/65535,
                **{c:(image[...,j][m>0]>=1).sum() for j,c in enumerate('RGB')})


def baseline(out):
    rgb,p,base = inputs(out)
    st = prominence_settings(rgb,p,0,.65)
    a,m = prominence_layer(rgb,p,st)
    if not m.any():
        return
    areas = regions(out.name,m,rgb)
    print(out.name, m.max(),[v.sum() for v in areas])
    warm = blend_warmth(base,colour_layers(base,general_warmth=.7)[0][1])
    rows = []
    for ev,sat,c,w in [(0,0,1,3),*((e,s,1,3) for e in (0,2,3) for s in (.43,.65,1)),
                       (3,.43,.65,3),(3,.43,1.4,3),(3,.43,1,0),(3,.43,1,7),(5,.43,1,3)]:
        a,m = prominence_layer(rgb,p,dict(st,exposure_ev=ev,saturation=sat,contrast=c,mask_edge_width_native_px=w))
        for grade,b in [('base',base),('warm',warm)]:
            v = composite_prominences(b,a,m) if sat else b
            rows.append(dict(grade=grade,ev=ev,sat=sat,contrast=c,width=w,**measure(v,m,areas)))
    table(out/'baseline.csv',rows)


def balance(rgb,p):
    from core.eclipse_geometry import limb_fraction
    cx,cy = p['limb']['axes'][:2]
    y,x = np.ogrid[:len(rgb),:rgb.shape[1]]
    r = limb_fraction(x-cx,y-cy,p)
    v = rgb[(r>=1.08)&(r<1.20)&np.isfinite(rgb).all(2)&(rgb>0).all(2)]
    return np.clip(np.median(v[:,1]/v[:,2]),1.,3.2) if len(v)>=64 else 1.


def trial(rgb,ref,blue,kind,ev=0,sat=.65,contrast=1):
    """Research only. RGB samples Nx3, common reference in source units."""
    v = np.maximum(0,rgb.astype(float))
    peak = np.maximum(v.max(axis=-1,keepdims=True),1e-20)
    v /= peak
    if kind!='B':
        v[:,2] = np.minimum(1,v[:,2]*blue)
    t = peak/ref * 2.**ev
    t = .4*(t/.4)**contrast
    if kind=='F':
        w = (1-sat)+sat*v
        return t*w/(.04+t*w)
    q = np.sqrt(t/(t+.05))
    return q*(1-sat*(1-v)/(1+t/.55))


def variants(rgb,p,base,st,m):
    ok = m>0
    ref = st['reference']
    blue = balance(rgb,p)
    v = rgb[ok]
    values = np.zeros(m.shape)
    values[ok] = np.log(np.maximum(v.max(1)/ref,1e-9))
    def smooth(radius):
        return ndi.gaussian_filter(values,radius)[ok]/ndi.gaussian_filter(ok.astype(float),radius)[ok]
    fine,coarse = smooth(1.5),smooth(5)
    local = np.exp(.5*(coarse-np.median(coarse)))
    neutral = base @ Y
    clean = (~ok)&np.isfinite(rgb).all(2)
    ctx = ndi.gaussian_filter(clean*neutral,12)[ok]/np.maximum(1e-9,ndi.gaussian_filter(clean.astype(float),12)[ok])
    classic,m0 = prominence_layer(rgb,p,dict(st,exposure_ev=3.,saturation=.43))
    yield 'A',classic[ok]/65535.,m0
    yield 'B',trial(v,ref,blue,'B'),m
    c = trial(v,ref,blue,'C')
    yield 'C',c,m
    boost = np.exp(.4*np.clip(fine-coarse,-.5,.5))
    d = trial(v*boost[:,None],ref,blue,'C')
    yield 'D',d,m
    fade = np.clip(v.max(1)/ref/.18,0,1)
    fade = fade*fade*(3.-2.*fade)
    softer = m.copy()
    softer[ok] = np.maximum(1,np.rint(m[ok]*fade))
    yield 'E',d,softer
    yield 'F',trial(v,ref,blue,'F'),m
    yield 'local',trial(v,ref*local[:,None],blue,'C'),m
    yield 'context',trial(v,ref*np.exp(3*(.6-ctx[:,None])),blue,'C'),m
    yield 'soft',c,softer
    yield 'pale',trial(v,ref,blue,'C',.75,.65),m
    yield 'rose',trial(v,ref,blue,'C',.75,.85),m
    yield 'light',trial(v,ref,blue,'C',1.5,.85),m


def study(out):
    rgb,p,base = inputs(out)
    st = prominence_settings(rgb,p,0,.65)
    a,m = prominence_layer(rgb,p,st)
    if not m.any():
        assert np.array_equal(composite_prominences(base,a,m),base)
        print(out.name,'empty mask')
        return
    areas = regions(out.name,m,rgb)
    y,x = np.argwhere(areas[0]).mean(0).astype(int)
    ok = m>0
    records,panels = [],[]
    print(out.name,'gain',balance(rgb,p))
    for label,v,mask in variants(rgb,p,base,st,m):
        a[ok] = np.rint(v*65535).astype('u2')
        result = composite_prominences(base,a,mask)
        records.append(dict(name=label,**measure(result,mask,areas)))
        panels.append(result[y-52:y+52,x-48:x+48])
        print(label,*[round(records[-1][f],3) for f in ('core','span','edge','step','detail','saturation')])
    save(out/'study.png',np.vstack([np.hstack(panels[i:i+4]) for i in range(0,len(panels),4)]))
    table(out/'study.csv',records)


def candidate(v,ref,gain,sat=.65,power=1.5):
    u = v.astype(float)
    peak = np.maximum(1e-20,u.max(axis=-1,keepdims=True))
    u /= peak
    u[:,2] = np.maximum(u[:,2],np.minimum((u[:,0]+u[:,1])/2,u[:,2]*gain))
    t = peak/ref
    return np.sqrt(t/(t+.05))*(1-sat*(1-u)/(1+(t/.55)**power))


def full(settings,out):
    from scripts.research.study_lunar_limb import load_source, recipe, prepare_parameters, LayerEngine, FilterWorker
    from core.presentation import psb_base_u16, psb_presentation_settings
    from core.colour import set_luminosity
    from PIL import Image
    src = load_source(str(settings),None,None)
    a,rgb = src['full'],src['rgb']
    control = recipe(src,['fnrgf','rhef'])
    control.update(fnrgf_mode='continuous',fnrgf_opacity=40,rhef_opacity=40,larson_sekanina_enabled=False)
    p = prepare_parameters(control,a.shape,src['preview'].shape,a.shape)
    points = [[1.,.30],[1.2,1.],[3.,1.],[5.9,0.]]
    p.update(valid_mask=np.isfinite(a),statistics_mask=src['coverage'],limb_width_px=2.5,
             limb=dict(mode='contour',axes=src['model']['fit']['ellipse']),
             radial_profiles={'fnrgf':dict(enabled=True,points=points),'rhef':dict(enabled=True,points=points[:3])})
    path = ROOT/'l715'/out.name/'taper.png'
    if path.exists():
        field = np.array(Image.open(path))
    else:
        display = psb_presentation_settings(a,p['valid_mask'],rgb=rgb,params=p)
        base,color = psb_base_u16(a,p,display,rgb)
        mono = LayerEngine().render(FilterWorker(),a,p,{},base=base.astype('f4')/65535.)
        assert mono is not None
        field = np.empty(rgb.shape,'u1')
        for start in range(0,len(a),128):
            s = slice(start,start+128)
            field[s] = np.rint(set_luminosity(color[s],mono[s],rgb16=True)*255).astype('u1')
    assert field.shape==rgb.shape
    st = prominence_settings(rgb,p,3,.43)
    im,m = prominence_layer(rgb,p,st,masked_only=True)
    mask = m>0
    v = rgb[mask]
    old = field[mask]/255.
    u = m[mask,None]/65535.
    stride = max(1,int(np.ceil(max(a.shape)/2048)))
    gain = balance(rgb[::stride,::stride],dict(limb=dict(axes=[x/stride if i<4 else x for i,x in enumerate(p['limb']['axes'])])))
    print(out.name,gain,st['reference'],len(v))
    for label,layer in [('Legacy',im[mask]/65535.),('Natural',candidate(v,st['reference'],gain)),('Rose',candidate(v,st['reference'],gain,.85))]:
        field[mask] = np.rint(255*((1-u)*old+u*layer))
        Image.fromarray(field).save(out/('field'+label+'.png'),compress_level=2)


def controls(out):
    rgb,p,b = inputs(out)
    st = prominence_settings(rgb,p,0,.65)
    a,m = prominence_layer(rgb,p,st)
    if not m.any():
        return
    gain = balance(rgb,p)
    ref = st['reference']
    roi = regions(out.name,m,rgb)
    ok = m>0
    results = []
    for label,sat,power in [('Natural',.65,1.5),('Rose',.85,1.5),('Strong',.85,2.)]:
        a[ok] = np.rint(65535*candidate(rgb[ok],ref,gain,sat,power))
        v = composite_prominences(b,a,m)
        results.append(dict(label=label,**measure(v,m,roi)))
        print(label,*[round(x,4) for x in list(results[-1].values())[1:13]])
    table(out/'choices.csv',results)
    if out.name in POINTS:
        left,right = [np.load(ROOT/'l714'/out.name/(h+'.npy')) for h in ('left','right')]
        common = np.isfinite(left+right).all(2)&(left>0).all(2)&(right>0).all(2)&ok
        def detail(u):
            x = np.where(common,np.log(np.maximum(1e-10,u.max(2)/ref)),0.)
            def avg(r):
                return ndi.gaussian_filter(x,r)[common]/ndi.gaussian_filter(common.astype(float),r)[common]
            return np.exp(.4*np.clip(avg(1.5)-avg(5),-.5,.5))
        core = roi[0][common]
        for boost in (False,True):
            def render(x):
                signal = x[common]
                if boost:
                    signal = signal*detail(x)[:,None]
                return candidate(signal,ref,gain)@Y
            error = np.abs(render(left)-render(right))[core]
            print('split',boost,len(error),np.percentile(error,[50,95]))


def unwrap_grid(rgb,p):
    """First observed sample on each ray. Do not interpolate across the gap."""
    x,y,a,b,_ = p['limb']['axes']
    theta = np.arange(2400)*2*np.pi/2400
    def grid(radius):
        return (np.rint(y+radius*np.sin(theta)).astype(int).clip(0,len(rgb)-1),
                np.rint(x+radius*np.cos(theta)).astype(int).clip(0,rgb.shape[1]-1))
    r = np.arange(int(min(a,b)*.75),int(max(a,b)*1.25))
    finite = np.isfinite(rgb[grid(r[:,None])]).all(2)
    if not finite.any(0).all():
        raise ValueError('A ray has no observations')
    return grid(r[finite.argmax(0)]+np.arange(72,-8,-1)[:,None])


def plates(out):
    from PIL import Image,ImageDraw
    from random import SystemRandom
    rgb,p,b = inputs(out)
    st = prominence_settings(rgb,p,0,.65)
    a,m = prominence_layer(rgb,p,st)
    ok = m>0
    grid = unwrap_grid(rgb,p)
    gain = balance(rgb,p)
    warm = blend_warmth(b,colour_layers(b,general_warmth=.7)[0][1])
    save(out/'Mask.png',m/65535.)
    cases = [('Off',a[ok]/65535.,m*0),('Default',a[ok]/65535.,m)]
    if ok.any():
        cases.extend(variants(rgb,p,b,st,m))
    else:
        cases.extend((n,a[ok]/65535.,m) for n in 'ABCDEF')
    for label,sat in [('Natural',.65),('Rose',.85)]:
        cases.append((label,candidate(rgb[ok],st['reference'],gain,sat),m))
    areas = regions(out.name,m,rgb) if ok.any() else None
    positions = [POINTS[out.name]] if out.name in POINTS else []
    if not positions:
        positions = [tuple(np.argwhere(areas[0]).mean(0).astype(int)[::-1]) if areas else (160,len(m)//2)]
    if out.name in POINTS:
        positions += [(778,510),(308,330)] if out.name=='A' else [(854,510),(226,300)]
    else:
        positions += [(m.shape[1]-positions[0][0],len(m)//2),(m.shape[1]//2,160)]
    metrics = []
    panels = {}
    plot = Image.new('RGB',(480,220),'#1e2228')
    pen = ImageDraw.Draw(plot)
    x,y = positions[0]
    for name,v,mask in cases:
        if name not in ('Default','Off','Natural','Rose','context','local','soft','A','B','C','D','E','F'):
            continue
        a[ok] = np.rint(v*65535)
        im = composite_prominences(b,a,mask)
        if name=='A':
            before = im
        if name in ('Natural','Rose'):
            save(out/(name+'Delta.png'),.5+(im-before))
        if name in ('A','Natural','Rose','Off'):
            color = dict(A='#ff9944',Natural='#ffb7ea',Rose='#ff497e',Off='#bbbbbb')[name]
            pen.text((10+105*len(panels),6),name,fill=color)
            pen.line([(10+i*4,200-float(z)*170) for i,z in enumerate(im[y,x-60:x+55]@Y)],fill=color)
            panels[name] = np.hstack([im[j-60:j+60,i-56:i+56] for i,j in positions])
        for prefix,image in [('',im),('warm',composite_prominences(warm,a,mask))]:
            save(out/(prefix+name+'.png'),image)
            if areas:
                metrics.append(dict(name=prefix+name,**measure(image,m,areas)))
        save(out/('rim'+name+'.png'),im[grid])
    plot.save(out/'profile.png')
    order = list(panels)
    SystemRandom().shuffle(order)
    save(out/'blind.png',np.vstack([panels[k] for k in order]))
    (out/'key.txt').write_text(' '.join(order))
    if metrics:
        table(out/'plates.csv',metrics)
    assert not m[~np.isfinite(rgb).all(2)].any()


def interactions(out):
    from PIL import Image
    rgb,p,b = inputs(out)
    st = prominence_settings(rgb,p,0,.65)
    a,m = prominence_layer(rgb,p,st)
    ok = m>0
    if not ok.any():
        return
    a[ok] = np.rint(candidate(rgb[ok],st['reference'],balance(rgb,p))*65535)
    areas = regions(out.name,m,rgb)
    rows = []
    folder = ROOT/'l715'/out.name
    keys = [f.stem for f in folder.glob('*.npz') if f.stem!='source']
    for key in sorted(keys)+['achfMix','nafeMix','wowMix','radial','contrast','off','soft']:
        base = np.array(Image.open(folder/(key+'.png')).convert('RGB'))/255.
        im = composite_prominences(base,a,m)
        np.testing.assert_array_equal(im[~ok],base[~ok])
        rows.append(dict(layer=key,**measure(im,m,areas)))
    table(out/'layers.csv',rows)


def graded(out):
    from PIL import Image
    from core.background import sample_grid
    r,p,b = inputs(out)
    circle=(p['sx'],p['sy'],p['sr'])
    bg=dict(geometry=circle,radius=1.2,grid=15,points=sample_grid(r.shape[:2],circle,1.2,15))
    for style,temp,sky in [('neutral',0.,0.),('amber',.2,.7)]:
        grade=dict(corona_temperature=temp,sky_temperature=sky,sky_level=1.)
        u=b
        for name,layer in colour_layers(b,neutral_grade=grade,background=bg,grade_rgb=r,valid=np.isfinite(r).all(2)):
            u=blend_warmth(u,layer,name)
        for label,sat in [('A',.43),('Natural',.65),('Rose',.85),('Off',0)]:
            st=prominence_settings(r,p,3 if label=='A' else 0,sat,natural=label!='A')
            a,m=prominence_layer(r,p,st)
            im=composite_prominences(u,a,m) if sat else u
            save(out/(style+label+'.png'),im)
            if label in ('Natural','Rose'):
                expected=np.asarray(Image.open(out/(label+'.png'))).astype(float)
                v=composite_prominences(b,a,m)
                np.testing.assert_array_equal(np.rint(v*255),expected)
            if sat and m.any():
                q=regions(out.name,m,r)
                edge=q[1]
                near=np.isfinite(r).all(2)
                pairs=[]
                for axis in (0,1):
                    valid=np.diff((m>0).astype(int),axis)!=0
                    valid &= ~np.diff(near,axis)&np.take(near,range(valid.shape[axis]),axis=axis)
                    pairs.extend(np.abs(np.diff(im@Y,axis)[valid]))
                print(out.name,style,label,'outer-cross',len(pairs),np.percentile(pairs,[50,95,99]),'edge',np.median(im[edge]@Y))

def matched(out):
    """Match legacy core display luminance and HSV saturation, then challenge both with identical noise."""
    from scipy.optimize import least_squares
    if out.name not in POINTS:
        return
    rgb,p,_ = inputs(out)
    st = prominence_settings(rgb,p,0,.65,natural=True)
    _,m = prominence_layer(rgb,p,st)
    core = regions(out.name,m,rgb)[0]
    v = rgb[core].astype(float)/st['reference']
    noise = np.random.default_rng(216).normal(0,.005,v.shape)

    def center(a):
        return np.array([np.median(a@Y),np.median(np.ptp(a,axis=1)/a.max(1))])

    def original(x,ev,sat):
        x = x*2.**ev
        lum = x @ [.299,.587,.114]
        scaled = lum[:,None]+sat*(x-lum[:,None])
        return scaled/(1+scaled.max(1)[:,None])

    rows = []
    for sat in (.65,.85):
        def natural(x):
            return candidate(x,1,st['blue_gain'],sat)
        target = center(natural(v))
        for limit in (5,12):
            fit = least_squares(lambda args:center(original(v,*args))-target,[4.,.25],bounds=([-3,0],[limit,1]))
            for name,fn in [('Natural',natural),('Legacy',lambda x:original(x,*fit.x))]:
                clean = fn(v)
                span = np.ptp(np.percentile(clean@Y,[10,90]))
                sigma = np.std((clean-fn(v+noise))@Y)
                rows.append(dict(saturation=sat,limit=limit,method=name,legacy_ev=fit.x[0],legacy_sat=fit.x[1],
                                 median=center(clean)[0],color=center(clean)[1],span=span,noise=sigma,relative=sigma/span))
    table(out/'matched.csv',rows)


def waves(destination):
    """Fixed-chromaticity sine gratings on a bright uniform emission patch."""
    x = np.arange(256)
    y = np.arange(128)
    p = dict(sx=128.,sy=60.,sr=85.)
    rows = []
    for period in (4,8,16,32):
        wave = np.cos(2*np.pi*x/period)
        clean = np.full((len(y),1,1),.4)*(1+.1*wave[None,:,None])*[1.,.28,.12]
        for natural in (False,True):
            st = dict(natural=natural,blue_gain=3.,reference=1.,exposure_ev=0. if natural else 3.,
                      saturation=.65 if natural else .43)
            image,_ = prominence_layer(clean,p,st)
            line = image[0]/65535.@Y
            amplitude = np.dot(line,wave)*2/len(line)
            extrema = np.sum((line>np.roll(line,1))&(line>np.roll(line,-1)))
            assert extrema==len(x)//period
            rows.append(dict(period=period,natural=natural,amplitude=amplitude,peaks=extrema))
    table(destination/'waves.csv',rows)


if __name__ == '__main__':
    import shutil
    if len(sys.argv)!=6:
        raise SystemExit('Expected fresh output directory and Nikon, Canon, Sony, EcMov companions')
    destination = Path(sys.argv[1])
    destination.mkdir()
    waves(destination)
    for k,path in zip(('A','J','Sony','EcMov'),sys.argv[2:],strict=True):
        folder = destination/k
        folder.mkdir()
        with (folder/'source.log').open('x') as stream, redirect_stdout(stream):
            source(k,Path(path),folder)
        for stage in (baseline,study,controls,plates,interactions,graded,matched):
            stage(folder)
        full(Path(path),folder)
    shutil.copyfile(Path(__file__).with_name('prominence_gallery.html'),destination/'index.html')
