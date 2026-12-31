"""L7.14 · Frozen EIP renders and native comparison plates for private local use."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.research.study_hdr_weights import scene, table, classify, rows
from scripts.research.study_limb_witnesses import capture, jumps, blend, measure, profile, bin_steps, LAYERS
from core.presentation import psb_base, psb_presentation_settings
from core.colour import set_luminosity
from core.linear_export import split_source_channels


def save(path, image):
    Image.fromarray(np.rint(255*np.nan_to_num(image).clip(0,1)).astype('u1')).save(path)


def render(folder,settings,out,names):
    original,p,_,rgb,d,sector,maps = scene(folder,settings)
    valid = d>=0
    ref,red = classify(rgb,p)
    display = psb_presentation_settings(original,valid,rgb=rgb,params=p)
    band = valid & (d<16)
    y,x = np.ogrid[:len(d),:d.shape[1]]
    radius = np.hypot(x-p['sx'],y-p['sy'])-p['sr']
    peak = np.percentile(rgb[valid],99.99)
    for name in names:
        print(name,flush=True)
        dst = out/name
        dst.mkdir()
        image = np.load(out/(name+'.npy'))
        a,_ = split_source_channels(image)
        np.testing.assert_array_equal(np.isfinite(a),valid)
        if name=='archive':
            np.testing.assert_array_equal(image,rgb)
            np.testing.assert_array_equal(a,original)
        limit,em = classify(image,p)
        base,colour = psb_base(a,p,display,image)
        save(dst/'master.png',np.arcsinh(30*image/peak)/np.arcsinh(30))
        save(dst/'base.png',colour)
        stack = base
        records,stats = [],[]
        for policy in ('frozen','fixed_core','recomputed'):
            params = p.copy()
            if policy!='frozen':
                for key in params:
                    if key.endswith('_enabled') and key[:-8] not in ('nrgf','fnrgf','rhef'):
                        params[key] = False
                target,exclude = (ref,red) if policy=='fixed_core' else (limit,em)
                params.update(statistics_mask=p['statistics_mask']&~exclude,
                              inner_limit=target.signature,_inner_limit=target)
            for key,code,mask,mode,raw in capture(a,params):
                assert not mask[~valid].any()
                alpha,encoded = mask/65535.,code/65535.
                gate = limit.check(dict(image=code,alpha=mask))
                active = band & (alpha>0) & np.isfinite(raw)
                far = (d>=32)&(d<128)&(alpha>0)
                final = blend(base,encoded,alpha,mode,.4)
                effect = final-base
                radial = profile(effect,d,valid)
                line = np.polyfit(np.arange(16,41),radial[16:41],1)
                excess = radial[:16]-np.polyval(line,np.arange(16))
                if key in ('fnrgf','continuous'):
                    edge,offset = bin_steps(effect,radius,far,5*p['sr']/params['fnrgf_nbins'])
                else:
                    edge,offset = None,None
                if policy=='frozen':
                    stats.extend(dict(layer=key,**row) for row in measure(final,base,d,sector))
                    if key in LAYERS:
                        save(dst/(key+'.png'),set_luminosity(colour,final))
                    if key in ('continuous','rhef'):
                        stack = blend(stack,encoded,alpha,mode,.4)
                records.append(dict(layer=key,policy=policy,mode=mode,active=active.sum(),
                    raw=jumps(raw,active) if active.sum()>5 else None,
                    encoded=jumps(encoded,active) if active.sum()>5 else None,
                    alpha=jumps(alpha,band),effect=jumps(effect,band),final=jumps(final,band),
                    core=100*np.abs(effect[band&red]).mean(),bright=100*excess.max(),
                    dark=100*excess.min(),width=(abs(excess)>.01).sum(),edge=edge,offset=offset,
                    gate=gate['verdict'],flags=' | '.join(gate['failures']+gate['warnings'])))
        result = set_luminosity(colour,stack)
        save(dst/'stack.png',result)
        np.save(dst/'result.npy',result.astype('f4'))
        table(dst/'layers.csv',records)
        table(dst/'sectors.csv',stats)
        print(len(records),'renders',flush=True)


def plates(out):
    z = np.load(out/'data.npz')
    d = z['d']
    h = len(d)//2
    gap = np.flatnonzero(d[h]<0)
    # Choose the third location by archived red excess, independent of candidates.
    rgb = z['rgb']
    peak = np.where((d>=0)&(d<12),rgb[...,0]-rgb[...,1],-np.inf)
    y,x = np.unravel_index(peak.argmax(),d.shape)
    centers = [(h,gap[0]),(h,gap[-1]),(y,x)]
    order = np.random.default_rng(714+h).permutation(['archive','smooth4','smooth12','bounded4'])
    (out/'key.txt').write_text('Top to bottom\n'+'\n'.join(order))
    for stage in ('master','stack'):
        def crops(name):
            a = np.asarray(Image.open(out/name/(stage+'.png')))
            return np.hstack([a[i-85:i+85,j-105:j+105] for i,j in centers])
        Image.fromarray(np.vstack([crops(name) for name in order])).save(out/(stage+'-blind.png'))


def appearance(folder,settings,out):
    from core.limb_protection import protected_alpha
    from core.memory import MemoryBudget
    original,p,_,rgb,d,sector,_ = scene(folder,settings)
    valid = d>=0
    display = psb_presentation_settings(original,valid,rgb=rgb,params=p)
    for k in p:
        if k.endswith('_enabled') and k[:-8] not in ('fnrgf','rhef'):
            p[k] = False
    rows = []
    for name in ('archive','bounded4','smooth4','smooth12'):
        dst = out/name
        image = np.load(out/(name+'.npy'))
        a,_ = split_source_channels(image)
        base,colour = psb_base(a,p,display,image)
        views = dict(stack=base,fade=base,light=base)
        cutoff = np.zeros_like(valid)
        for key,code,mask,mode,_ in capture(a,p):
            if key=='fnrgf':
                continue
            alpha = protected_alpha(a,dict(p,limb_width_px=2.5),'fnrgf' if key=='continuous' else key,
                                    mask,MemoryBudget())[:]
            cutoff |= alpha!=mask
            for tag in views:
                views[tag] = blend(views[tag],code/65535.,(mask if tag=='stack' else alpha)/65535.,
                                   mode,.2 if tag=='light' else .4)
        band = valid & (d<32)
        for tag,v in views.items():
            color = set_luminosity(colour,v)
            if tag=='stack':
                np.testing.assert_array_equal(color.astype('f4'),np.load(dst/'result.npy'))
            save(dst/(tag+'.png'),color)
            # Contrast across a real alpha onset, with both samples observed.
            def steps(q):
                return np.concatenate([abs(np.diff(q,axis=j))[np.diff(cutoff,axis=j)&
                    ~np.diff(band,axis=j)&np.take(band,range(band.shape[j]-1),axis=j)] for j in (0,1)])
            ref = np.load(out/'archive/result.npy')
            diff = (color-ref)[band]
            grad = np.diff(v,axis=1)
            truth = np.diff(views['stack'],axis=1)
            detail = (d[:,:-1]>=32)&(d[:,:-1]<128)&(abs(truth)>.005)
            rows.append(dict(name=name,view=tag,onset99=np.percentile(steps(v),99)*100,
                             onset_effect99=np.percentile(steps(v-base),99)*100,step=jumps(v,band),
                             rgb99=np.percentile(abs(diff),99)*100,mean=100*v[band].mean(),
                             rms=100*np.sqrt(np.mean(diff**2)),clip=100*np.mean((color[band]<=0)|(color[band]>=1)),
                             detail=100*grad[detail].std(),polarity=np.mean(grad[detail]*truth[detail]>0)))
        save(dst/'cutoff.png',cutoff)
    table(out/'appearance.csv',rows)


def gallery(root):
    import json
    labels = {'frames':'Contributors / N','visible':'Lunar visibility / N','saturated':'Saturation / N',
              'low':'Low signal / N','defects':'Defects / N','footprint':'Saturated footprints / N',
              'effective':'Effective count / N','diversity':'Distinct shutter times / total',
              'peak':'Largest share','swept':'Lunar sweep','emission':'Detected red emission',
              'valid':'Output coverage','mass':'Total weight / crop maximum',
              'transfer':'Exchanged green / 10%','reg':'Outer registration proxy',
              'agreement':'Mean absolute frame residual / 20%','cutoff':'EIP transition region'}
    graph = {}
    for k in 'AJ':
        out = root/('Audit'+k)
        data = np.load(out/'data.npz')
        path = out/'maps'
        path.mkdir()
        y,x = data['y'],data['x']
        w = data['w']
        n = len(w)
        valid = data['d']>=0
        master, mass = data['rgb'][y,x,1], data['mass'][y,x]
        residual = np.zeros_like(w[0])
        confidence = residual.copy()
        for i,(weights,g,reg) in enumerate(zip(w,data['values'][...,1],data['reg'])):
            plane = np.zeros_like(data['d'])
            plane[y,x] = weights/mass
            residual += plane[y,x]*abs(g/master-1)
            confidence += plane[y,x]*reg
            save(path/f'frame{i}.png',plane)
        for key in labels:
            if key=='cutoff':
                im = np.asarray(Image.open(out/'archive/cutoff.png'))/255.
            elif key in ('agreement','reg'):
                im = np.zeros_like(data['d'])
                im[y,x] = residual/.2 if key=='agreement' else confidence
            elif key=='valid':
                im = valid
            elif key=='transfer':
                im = np.load(out/'transfer.npy')/10
            else:
                im = data[key]
                if key=='mass':
                    im = im/im.max()
                if key in ('frames','visible','saturated','low','defects','footprint','effective'):
                    im = im/n
                if key=='diversity':
                    im = im/len(np.unique(data['times']))
            save(path/(key+'.png'),im)
        gap = np.flatnonzero(data['d'][len(valid)//2]<0)
        def pair(stage):
            a = np.asarray(Image.open(out/'archive'/(stage+'.png')))
            return np.hstack([a[len(a)//2-110:len(a)//2+110,j-135:j+135] for j in (gap[0],gap[-1])])
        Image.fromarray(np.vstack([pair(tag) for tag in ('stack','fade','light')])).save(out/'appearance.png')
        for tag in ('bounded4','smooth4','smooth12'):
            diff = np.load(out/tag/'result.npy')-np.load(out/'archive/result.npy')
            save(out/tag/'difference.png',.5+10*diff)
        graph[k] = {'frames':data['times'].tolist()}
        for name,label,metric in [('curves','radial','eff'),('sectors','angular','ex50')]:
            records = rows(out/(name+'.csv'))+rows(out/('bounded-'+name+'.csv'))
            graph[k][label] = {choice:[round(float(r[metric]),3) for r in records if r['name']==choice]
                               for choice in ('archive','bounded4','smooth4','smooth12')}
    html = Path(__file__).with_name('hdr_gallery.html').read_text()
    with (root/'index.html').open('x') as stream:
        stream.write(html.replace('/*DATA*/',json.dumps([graph,labels])))


if __name__ == '__main__':
    action = sys.argv[1]
    if action=='render':
        render(*map(Path,sys.argv[2:5]),sys.argv[5:])
    elif action=='plates':
        for k in 'AJ':
            plates(Path(sys.argv[2])/('Audit'+k))
    elif action=='appearance':
        appearance(*map(Path,sys.argv[2:]))
    elif action=='gallery':
        gallery(Path(sys.argv[2]))
    else:
        raise SystemExit('Expected render, appearance, plates or gallery')
