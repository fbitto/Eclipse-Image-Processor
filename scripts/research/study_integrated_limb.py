"""L7.22 private photographic review. Run from the repository root with PYTHONPATH=."""
import argparse
import json
import sys

import numpy as np
from PIL import Image, ImageDraw

from core.background import sample_grid
from core.colour import set_luminosity
from core.presentation import psb_base_u16, psb_presentation_settings
from core.presentation_edges import black_edge_alpha, finish_presentation
from core.prominences import prominence_settings, prominence_layer, composite_prominences
from core.warmth import blend_warmth, colour_layers
from scripts.research.study_elliptical_limb import MASTERS, ROOT, operators, real, path, save, table, rms
from scripts.research.study_lunar_limb import load_source, prepare_parameters, LayerEngine, FilterWorker
from scripts.research.study_radial_stability import scene, render, layer, masks, blend
from scripts.research.study_emission_support import classify
from scripts.research.study_prominences import Y

OUT = ROOT/'l722'


def full(k, settings, grade=False, outer=False, late=False):
    """Native solar models, measured gap and actual coverage. Emit display proofs in strips."""
    src = load_source(str(settings),None,None)
    a,rgb = src['full'],src['rgb']
    p = json.loads((ROOT/'l718/verify/A/wholetiff_PS_layers/recipe.json').read_text())['parameters']
    x,y,r = src['circle']
    with np.load(ROOT/'l715'/k/'source.npz') as data:
        if not np.isclose(r, data['solar'][2], rtol=0, atol=1e-5):
            raise ValueError('Solar radius differs from the native study crop for ' + k)
    p.update(sx=x, sy=y, sr=r, fnrgf_bin_px=round(r/20),
             limb=dict(mode='contour', axes=src['model']['fit']['ellipse']))
    p = prepare_parameters(p,a.shape,src['preview'].shape,a.shape)
    p.update(valid_mask=np.isfinite(a), statistics_mask=src['coverage'])
    assert 'coverage_sha256' in src['model']['metadata']
    disp = psb_presentation_settings(a,p['valid_mask'],rgb=rgb,params=p)
    base,color = psb_base_u16(a,p,disp,rgb)
    engine, worker = LayerEngine(), FilterWorker()
    base = base.astype('f4')/65535.
    mono = engine.render(worker,a,p,{},base=base)
    edge = engine.edge_alpha(a,p)
    settings = prominence_settings(rgb,p,0,.65,natural=True,fine_tones=True)
    red,mask = prominence_layer(rgb,p,settings,masked_only=True)
    assert not mask[~p['valid_mask']].any()
    grades = []
    if grade:
        from core.neutral_grade import grade_layers
        circle = x,y,r
        bg = dict(geometry=circle, radius=1.2, grid=15, points=sample_grid(a.shape,circle,1.2,15))
        params = dict(corona_temperature=0.,sky_temperature=0.,sky_level=1.)
        with engine.memory.reserve('Research grade',a.size*80):
            grades = grade_layers(mono, rgb, params, bg, valid=p['valid_mask'], colour16=color)
    if outer or late:
        profile = p['radial_profiles']['fnrgf']
        if late:
            profile = dict(enabled=True, points=profile['points'][:-1]+[[5.9,1.],[9.,0.]])
        p = dict(p, radial_profiles=dict(p['radial_profiles'], rhef=profile))
        mono = engine.render(worker,a,p,{},base=base,calculate=False)
        assert mono is not None
    recipes = ('neutral','base') if grade else ('smooth','soft')
    if outer or late:
        recipes = ('late' if late else 'outer',)
    for recipe in recipes:
        if recipe=='soft':
            profiles = {}
            for name,data in p['radial_profiles'].items():
                profiles[name] = dict(enabled=True, points=[[1.,.3]]+data['points'][2:])
            mono = engine.render(worker,a,dict(p,radial_profiles=profiles),{},base=base,calculate=False)
            assert mono is not None
        if recipe=='base':
            grades = []
            mono = base
        field = np.empty(rgb.shape,'u1')
        for start in range(0,len(a),128):
            s = slice(start,start+128)
            bg = set_luminosity(color[s],mono[s],rgb16=True)
            for name,(delta,alpha) in grades:
                bg = blend_warmth(bg,(delta[s],alpha[s]),name)
            bg = finish_presentation(bg,edge[s])
            image = composite_prominences(bg,red[s],mask[s])
            assert not image[~p['valid_mask'][s]].any()
            field[s] = np.rint(255*image).astype('u1')
        view = Image.fromarray(field)
        view.save(OUT/k/(recipe+'-field.png'),compress_level=2)
        view.thumbnail((640,460))
        view.save(OUT/k/(recipe+'-small.png'))
        if sys.platform=='darwin':
            import resource
            print(k, recipe, a.shape, 'peak RSS bytes on macOS', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        del field
    assert not engine.memory.pins and not engine.memory.reserved


def crops(k):
    """Fixed native area, diagnostics independent of the recipe being compared."""
    from scipy.ndimage import distance_transform_edt
    from scripts.research.study_onset import edges
    a,p,b,rgb = real(k)
    _,q,_,_ = scene(k)
    folder = OUT/k
    with np.load(ROOT/'l715'/k/'source.npz') as data:
        color = data['color']
    valid = np.isfinite(a)
    d = distance_transform_edt(valid)
    i,j = edges(valid & (d<=32))
    u,v = edges((d>32)&(d<128))
    limit, emission = classify(rgb,p)
    uv = path(a,p)
    mid = uv[0].shape[1]//2
    roi = tuple(t[22:68,mid-50:mid+390] for t in uv)
    edge = black_edge_alpha(a,geometry=p)
    settings = prominence_settings(rgb,p,0,.65,natural=True,fine_tones=True)
    red,mask = prominence_layer(rgb,p,settings,masked_only=True)
    assert not mask[~valid].any()
    weights = masks(q,a.shape)
    primary = [(name,layer(a,q,name)) for name in ('fnrgf','rhef')]
    smooth = render(b,primary,weights,'smooth')
    circle = p['sx'],p['sy'],p['sr']
    bg = dict(geometry=circle,radius=1.2,grid=15,points=sample_grid(a.shape,circle,1.2,15))
    stats, panels = [], []

    def photo(label, mono, group, grade=None, verdict=''):
        view = set_luminosity(color, mono)
        if grade:
            temp, sky = grade
            params = dict(corona_temperature=temp,sky_temperature=sky,sky_level=1.)
            for key, item in colour_layers(view, neutral_grade=params, background=bg,
                                           grade_rgb=rgb,valid=valid):
                view = blend_warmth(view,item,key)
        view = finish_presentation(view,edge)
        final = composite_prominences(view,red,mask)
        assert np.isfinite(final).all() and not final[~valid].any()
        assert np.array_equal(final[mask==65535], red[mask==65535].astype('f4')/65535.)
        lum = final@Y
        diff = mono-(smooth if group=='mixed' else b)
        strips = np.vstack([final[roi], np.repeat((.5+3*diff[roi])[...,None],3,axis=-1)])
        ribbon = lum[uv][35:67]
        sectors = np.stack([s.mean(1) for s in np.array_split(ribbon,12,axis=1)])
        pixels = final[mask>32767]
        sat = np.ptp(pixels,axis=-1)/np.maximum(pixels.max(1),1e-10)
        stats.append(dict(name=label, group=group, gate=verdict,
                          step=np.percentile(abs(lum.flat[i]-lum.flat[j]),99),
                          sector=sectors.mean(1).std(), band=abs(np.diff(sectors[:, :-4])).max(),
                          bright=np.percentile(diff.flat[i],99), dark=np.percentile(diff.flat[i],1),
                          contrast=rms(lum.flat[u]-lum.flat[v]),
                          color=np.median(sat) if len(sat) else np.nan,
                          emission=rms(diff[emission]), clip=(final>=1).sum()))
        save(folder/(label+'.png'),final)
        if group!='single':
            save(folder/(label+'-strip.png'), final[uv])
        panels.append((label,strips))

    photo('base',b,'control')
    for recipe in weights:
        if recipe[1]=='fnrgf':
            name = recipe[0]
            photo(name,render(b,primary,weights,name),'control')
    for name,grade in [('neutral',(0.,0.)),('amber',(.2,.7))]:
        photo(name,smooth,'grade',grade)
    photo('regular',render(b,[('fnrgf',layer(a,q,'fnrgf',fnrgf_ridge=.1)),primary[1]],
                           weights,'smooth'),'control')
    for name,code,alpha,soft,mode in operators(a,p):
        if name not in ('legacy_rhef','log_ls','adaptive_67'):
            with np.load(ROOT/'l715'/k/(name+'.npz')) as file:
                for key,plane in zip(('code','mask','soft'),(code,alpha,soft)):
                    np.testing.assert_array_equal(file[key],plane)
        check = limit.check(dict(image=code,alpha=soft))['verdict']
        photo(name,blend(b,code/65535.,soft/65535.,mode,.4),'single',verdict=check)
        if name in ('wow','nafe','ael_iso_01','adaptive','ael_iso_04','ael_angular_4','mgn',
                    'tangential','larson_sekanina'):
            photo('plus-'+name,blend(smooth,code/65535.,soft/65535.,mode,.2),'mixed',verdict=check)
    assert sum(r['group']=='single' for r in stats)==19
    table(folder/'photography.csv',stats)
    for group in ('single','combined'):
        subset = [(label,strip) for (label,strip),s in zip(panels,stats)
                  if (group=='single')==(s['group']=='single')]
        sheet = Image.new('RGB',(1120,96*((len(subset)+1)//2)), '#202020')
        for n,(label,strip) in enumerate(subset):
            x,y = 560*(n%2),96*(n//2)
            ImageDraw.Draw(sheet).text((x+3,y+22),label,fill='white')
            sheet.paste(Image.fromarray(np.rint(strip.clip(0,1)*255).astype('u1')),(x+118,y))
        sheet.save(folder/(group+'.png'))
    print(k,'complete',len(stats))


def exposure(k):
    """Trace display saturation before and after each layer at fixed solar geometry."""
    from core.presentation import psb_base
    from scripts.research.study_onset import edges
    from scipy.ndimage import distance_transform_edt
    a,p,_,rgb = scene(k)
    valid = np.isfinite(a)
    circle = p['sx'],p['sy'],p['sr']
    bg = dict(geometry=circle, radius=1.2, grid=15, points=sample_grid(a.shape,circle,1.2,15))
    stack = [(name,layer(a,p,name)) for name in ('fnrgf','rhef')]
    weights = masks(p,a.shape)
    edge = black_edge_alpha(a,geometry=p)
    settings = prominence_settings(rgb,p,0,.65,natural=True,fine_tones=True)
    red,mask = prominence_layer(rgb,p,settings,masked_only=True)
    d = distance_transform_edt(valid)
    i,j = edges((d>32)&(d<128))
    rows = []
    for ev in (0,-.5,-1,-2,-3):
        disp = psb_presentation_settings(a,valid,rgb=rgb,params=p,exposure_ev=ev)
        b,c = psb_base(a,p,disp,rgb)
        mono = render(b,stack,weights,'smooth')
        view = set_luminosity(c,mono)
        counts = [int((view>=1).sum())]
        grade = dict(corona_temperature=0.,sky_temperature=0.,sky_level=1.)
        for name,item in colour_layers(view, neutral_grade=grade, background=bg,
                                       grade_rgb=rgb,valid=valid):
            view = blend_warmth(view,item,name)
            counts.append(int((view>=1).sum()))
        result = composite_prominences(finish_presentation(view,edge),red,mask)
        lum = result@Y
        clip = result>=1
        assert not result[~valid].any()
        rows.append(dict(ev=ev, base=counts[0], sky=counts[1], corona=counts[2],
                         final=clip.sum(), near=clip[d<=32].sum(), selected=clip[mask>0].sum(),
                         red=clip[...,0].sum(), blue=clip[...,2].sum(),
                         outer=rms(lum.flat[i]-lum.flat[j]), median=np.median(lum.flat[i])))
        if ev in (0,-1,-2):
            save(OUT/k/f'ev{ev}.png',result)
    table(OUT/k/'exposure.csv',rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key',choices=MASTERS)
    parser.add_argument('source',nargs='?')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--grade',action='store_true')
    group.add_argument('--late',action='store_true')
    group.add_argument('--exposure',action='store_true')
    group.add_argument('--outer',action='store_true')
    args = parser.parse_args()
    if args.exposure and args.source:
        parser.error('--exposure uses the archived crop and takes no source')
    if (args.grade or args.outer or args.late) and not args.source:
        parser.error('Full-field comparisons require a CoronaHDR settings path')
    (OUT/args.key).mkdir(parents=True,exist_ok=True)
    if args.exposure:
        exposure(args.key)
    elif args.source:
        full(args.key,args.source,args.grade,args.outer,args.late)
    else:
        crops(args.key)
