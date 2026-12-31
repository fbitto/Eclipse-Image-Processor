"""L7.15. Private native comparisons and numerical measurements for the local viewer."""
from pathlib import Path
import random
import sys

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_onset import (table, capture, master, experiment, classify, blend,
                                          ramp_distance, normalized, curve, edges, p99)
from scripts.research.study_hdr_appearance import save, set_luminosity
from scripts.research.study_lunar_limb import load_source, recipe, prepare_parameters, LayerEngine, FilterWorker
from core.presentation import psb_base_u16, psb_presentation_settings
from core.radial_profile import contrast_plane, mask_rows


def full(settings, folder):
    src = load_source(str(settings), None, None)
    a, rgb = src['full'], src['rgb']
    control = recipe(src, ['fnrgf', 'rhef'])
    control.update(fnrgf_mode='continuous', fnrgf_opacity=40, rhef_opacity=40, larson_sekanina_enabled=False)
    p = prepare_parameters(control, a.shape, src['preview'].shape, a.shape)
    p.update(valid_mask=np.isfinite(a), statistics_mask=src['coverage'],
             limb=dict(mode='contour', axes=src['model']['fit']['ellipse']))
    display = psb_presentation_settings(a, p['valid_mask'], rgb=rgb, params=p)
    base, color = psb_base_u16(a, p, display, rgb)
    engine, worker = LayerEngine(), FilterWorker()
    base = base.astype('f4')/65535.
    result = np.empty(color.shape, 'u1')
    for key, width in [('field', 0), ('protected', 2.5), ('taper', 2.5)]:
        if key=='taper':
            points = [[1.,.30],[1.2,1.],[3.,1.],[5.9,0.]]
            p['radial_profiles'] = {'fnrgf':dict(enabled=True,points=points),
                                    'rhef':dict(enabled=True,points=points[:3])}
        mono = engine.render(worker, a, dict(p, limb_width_px=width), {}, base=base, calculate=not width)
        assert not engine.memory.reserved and not engine.memory.pins and mono is not None
        for start in range(0, len(a), 128):
            s = slice(start, start+128)
            result[s] = np.rint(set_luminosity(color[s], mono[s], rgb16=True)*255).astype('u1')
        path = folder/(key+'.png')
        if path.exists():
            with Image.open(path) as old:
                np.testing.assert_array_equal(result,np.asarray(old))
        else:
            Image.fromarray(result).save(path)
        # Compare actual adjacent observations crossing the outer FNRGF cutoff.
        steps = []
        for start in range(0,len(a)-1,128):
            s = slice(start,min(start+129,len(a)))
            y,x = np.ogrid[s, :a.shape[1]]
            inside = np.hypot(x-p['sx'],y-p['sy'])<6*p['sr']
            for axis in (0,1):
                good = np.isfinite(a[s])
                cross = np.diff(inside,axis=axis)&~np.diff(good,axis=axis)
                use = np.take(good,range(cross.shape[axis]),axis=axis)
                if axis==1 and s.stop<len(a):
                    cross[-1] = False
                steps.extend(abs(np.diff(mono[s],axis=axis)[cross&use]))
        print(key,len(steps),np.percentile(steps,[50,99])*100)
        if key=='taper':
            # Separate artistic print proof. Desaturate the sky, retain red excess.
            for start in range(0,len(a),128):
                s = slice(start,start+128)
                c = set_luminosity(color[s],mono[s],rgb16=True)
                m = mono[s,...,None]
                sat = .14+.86*np.clip((c[...,0:1]-c[...,1:2])*6,0,1)
                result[s] = np.rint(255*np.clip(m**1.42+sat*(c-m),0.,1.)).astype('u1')
            Image.fromarray(result).save(folder/'print.png')
        del mono
    print(result.shape)


if __name__ == '__main__' and sys.argv[1]=='full':
    full(*map(Path,sys.argv[2:]))


def cutoff_sweep(a,p,folder,layers,solar,sector,d,angle):
    ci,cj = edges((d>=0)&(d<96))
    boundary = []
    for key in p:
        if key.endswith('_enabled') and key[:-8] not in ('fnrgf','rhef'):
            p[key] = False
    for radius in (9,10,11):
        for name,code,mask,mode,_ in capture(a,dict(p,fnrgf_rad=radius,rhef_rad=radius)):
            if radius==10:
                np.testing.assert_array_equal(mask,layers[name][1])
            active = mask>0
            k = ci[active.flat[ci]^active.flat[cj]]
            for s in range(8):
                use = k[sector.flat[k]==s]
                if len(use):
                    boundary.append(dict(radius=radius/10,layer=name,sector=s,n=len(use),
                                         gap=np.median(d.flat[use]),solar=np.median(solar.flat[use]),
                                         normal=np.median(angle.flat[use])))
    table(folder/'cutoff96.csv',boundary)


def crops(settings, folder):
    a,p,_,rgb,axes = experiment(master(settings))
    limit,red = classify(rgb,p)
    with np.load(folder/'source.npz') as data:
        base,color,d,sector = (data[k] for k in ('b','color','d','sector'))
        np.testing.assert_array_equal(a,data['a'])
    valid = d>=0
    peak = np.percentile(rgb[valid],99.99)
    save(folder/'master.png',np.arcsinh(30*rgb/peak)/np.arcsinh(30))
    save(folder/'base.png',color)
    y,x = np.ogrid[:len(a),:a.shape[1]]
    solar = np.hypot(x-p['sx'],y-p['sy'])-p['sr']
    # Signed distance to the central connected gap, excluding isolated defects.
    _,labels = cv2.connectedComponents((~valid).astype('u1'))
    gap = labels==labels[round(axes[1]),round(axes[0])]
    signed = np.where(gap,.5-cv2.distanceTransform(gap.astype('u1'),2,0),d)
    dy,dx = np.gradient(cv2.GaussianBlur(signed,(0,0),1.))
    angle = np.arctan2(dy,dx)
    save(folder/'normal.png',np.where(abs(signed)<32,.5+angle/(2*np.pi),0))
    i,j = edges(valid & (d<32))
    outer = (d>=32)&(d<128)
    u,v = edges(outer)
    layers,cutoff,results,radial = {},[],[],[]
    for file in sorted(folder.glob('*.npz')):
        if file.stem=='source':
            continue
        with np.load(file) as data:
            code,mask,soft,mode = (data[k] for k in ('code','mask','soft','mode'))
        name = file.stem
        layer,alpha = code/65535.,mask/65535.
        ramp = ramp_distance(a,mask,axes)
        response = blend(base,layer,1.,str(mode),1.)-base
        save(folder/(name+'Alpha.png'),alpha)
        save(folder/(name+'Response.png'),np.where(alpha>0,.5+response,.5))
        for kind,modified in [('original',mask),('soft',soft),('linear',np.rint(mask*curve('linear',ramp/6)))]:
            check = limit.check(dict(image=code,alpha=modified))
            cutoff.append(dict(layer=name,method=kind,gate=check['verdict'],
                               error=check['measure']['d50_error_median_px']))
        layers[name] = code,mask,soft,str(mode),ramp
    table(folder/'gates.csv',cutoff)
    cutoff_sweep(a,p,folder,layers,solar,sector,d,angle)
    stack = ('continuous','rhef')
    points = [[1.,.3],[1.2,1.],[3.,1.]]
    weights = mask_rows(p,points,a.shape[1],0,len(a))/65535.
    p['radial_contrast'] = dict(fnrgf=dict(enabled=True,points=points))

    def compose(keys,kind,strength):
        result = base
        for key in keys:
            code,mask,soft,mode,ramp = layers[key]
            if kind=='contrast' and key=='continuous':
                code = contrast_plane(p,'fnrgf',code)[:]
            layer = code/65535.
            alpha = (mask if kind=='off' else soft)/65535.
            if kind in ('linear','wide','split','direction'):
                width = 6 if kind=='linear' else 8
                if kind=='direction':
                    width = 4*(1+.35*np.sin(angle)**2)
                alpha = mask/65535.*curve('linear' if kind=='linear' else 'smooth',ramp/width)
            if kind=='radial':
                alpha *= weights
            if kind=='split':
                lo = normalized(layer,mask>0,2.5)
                coarse = blend(result,lo,mask/65535.,mode,strength)-result
                result = blend(result,layer,alpha,mode,strength)+coarse*(curve('smooth',ramp/16)-curve('smooth',ramp/8))
            else:
                result = blend(result,layer,alpha,mode,strength)
        return result

    def fine(z):
        return np.std(z.flat[u]-z.flat[v])
    ref = compose(stack,'off',.4)
    for name in ['off','soft','light','linear','wide','split','direction','radial','contrast',
                 'nafeMix','wowMix','achfMix',*layers]:
        extra = {'nafeMix':'nafe','wowMix':'wow','achfMix':'adaptive'}.get(name)
        keys = (name,) if name in layers else stack+((extra,) if extra else ())
        strength = .2 if name=='light' else .4
        stage = compose(keys,name,strength)
        if extra:
            # Outer gradient RMS matching is a proxy for perceived detail.
            lo,hi = 0.,1.
            for _ in range(12):
                strength = (lo+hi)/2
                stage = compose(keys,name,strength)
                if fine(stage)<fine(ref):
                    lo = strength
                else:
                    hi = strength
        image = set_luminosity(color,stage)
        save(folder/(name+'.png'),image)
        delta = stage-ref
        if name in ('soft','linear','wide','split','contrast','radial','off'):
            save(folder/(name+'Delta.png'),.5+delta)
            save(folder/(name+'Gain.png'),.5+5*delta)
            save(folder/(name+'Detail.png'),np.where(valid,.5+6*(stage-normalized(stage,valid,3)),.5))
            save(folder/(name+'Grain.png'),np.where(valid,20*abs(stage-normalized(stage,valid,.8)),0))
        results.append(dict(name=name,amount=strength,outer=fine(stage)/fine(ref),
                       jump=100*p99(stage.flat[j]-stage.flat[i]),rgb=100*p99(image.reshape(-1,3)[j]-image.reshape(-1,3)[i]),
                       red=100*np.mean(abs(stage[red]-base[red])) if red.any() else None,
                       peak=100*np.max(abs(delta[valid])),clipped=np.mean((stage[valid]<0)|(stage[valid]>1))))
        for s in range(8):
            idx = (sector==s)&valid
            bins = np.searchsorted([1,2,4,8,16,32,64,128],d[idx],side='right')
            data = [z[idx] for z in (stage,base,a,red,p['statistics_mask'])]
            for k,left in enumerate((0,1,2,4,8,16,32,64,128)):
                keep = bins==k
                if keep.any():
                    radial.append(dict(name=name,sector=s,band=left,n=keep.sum(),
                                       **{field:np.mean(z[keep]) for field,z in zip(('display','base','linear','red','support'),data)}))
    table(folder/'appearance.csv',results)
    table(folder/'profiles.csv',radial)
    order = ['off','soft','linear','wide','split','light']
    random.SystemRandom().shuffle(order)
    worst = i[np.argmax(abs(ref.flat[j]-ref.flat[i]))]
    emission = np.argmax(np.where(red,rgb[...,0]-rgb[...,1],-np.inf))
    centers = [np.unravel_index(k,d.shape) for k in (worst,emission)]
    centers += [(round(axes[1]), round(axes[0]+side*axes[2])) for side in (-1,1)]
    centers.append((round(axes[1]+axes[2]), round(axes[0])))
    strips = []
    for name in order:
        with Image.open(folder/(name+'.png')) as frame:
            strips.append(np.hstack([np.asarray(frame.crop((x-92,y-60,x+92,y+60))) for y,x in centers]))
    Image.fromarray(np.vstack(strips)).save(folder/'blind.png')
    (folder/'reveal.txt').write_text(' '.join(order)+'\n'+str(centers))


if __name__ == '__main__' and sys.argv[1]=='crops':
    crops(*map(Path,sys.argv[2:]))


def gallery(root):
    import json
    from scripts.research.study_hdr_weights import rows
    data = {}
    for camera in ('A','J','Sony','EcMov'):
        folder = root/camera
        labels = (folder/'reveal.txt').read_text().splitlines()[0].split()
        profiles = rows(folder/'profiles.csv')
        metrics = {}
        for record in rows(folder/'appearance.csv'):
            name = record['name']
            assert (folder/(name+'.png')).is_file()
            group = [r for r in profiles if r['name']==name]
            def values(field,keys):
                result = []
                for key in keys:
                    region = [r for r in group if int(r[field])==key and
                              (field=='band' or int(r['band'])<16)]
                    result.append(round(100*np.average([float(r['display']) for r in region],
                                  weights=[int(r['n']) for r in region]),2) if region else None)
                return result
            metrics[name] = dict(jump=round(float(record['jump']),2),outer=round(100*float(record['outer']),1),
                                 sectors=values('sector',range(8)),bands=values('band',(0,1,2,4,8,16,32,64,128)))
        data[camera] = dict(labels=labels,metrics=metrics)
    html = Path(__file__).with_name('onset_gallery.html').read_text()
    (root/'index.html').write_text(html.replace('/*DATA*/',json.dumps(data,allow_nan=False)))


if __name__ == '__main__' and sys.argv[1]=='gallery':
    gallery(Path(sys.argv[2]))
