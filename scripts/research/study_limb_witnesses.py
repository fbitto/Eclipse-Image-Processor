"""L7.13 · Native layer witnesses. Read intermediate arrays without changing the engine."""
import argparse
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_lunar_limb import (
    experiment, master, requests, variants, FilterWorker, geometry, measure, LayerEngine, blend, quantize_u16,
)
from scripts.research.study_limb_reliability import table, jumps
from scripts.research.study_emission_support import classify, pp, LAYERS
from core.ael_inner import inner_limit


def profile(delta, d, valid):
    rings = d[valid].astype(int)
    return np.bincount(rings, weights=delta[valid])/np.maximum(1, np.bincount(rings))


def capture(a, p):
    """Observe raw operator values at return, including the production normalization path."""
    previous = sys.getprofile()
    values = []
    def on_return(frame, event, result):
        if event == 'return' and frame.f_code is LayerEngine._calculate.__code__ and result is not None:
            values.append(frame.f_locals['values'])
    engine, worker = LayerEngine(), FilterWorker()
    for name, variant, settings, _ in requests(p):
        for label, params in variants(name, variant, settings, False):
            try:
                sys.setprofile(on_return)
                item = engine.layer(worker, a, params, name, variant)
            finally:
                sys.setprofile(previous)
            if len(values) != 1:
                raise RuntimeError('Expected one fresh operator result')
            yield label, item['image'], item['alpha'], item['mode'], values.pop()


def bin_steps(plane, radius, use, width):
    """Median absolute change for active neighbors across real and half-bin offset edges."""
    samples = [[],[]]
    for axis in (0,1):
        inside = np.diff(use.astype('u1'),axis=axis)==0
        inside &= np.take(use,range(1,use.shape[axis]),axis=axis)
        delta = np.abs(np.diff(plane,axis=axis))
        for parts,offset in zip(samples,(0.,.5)):
            cross = np.diff(np.floor(radius/width+offset),axis=axis) != 0
            parts.append(delta[inside & cross])
    return [float(np.median(np.concatenate(group))) for group in samples]


def rings(folder,settings):
    a,p,base,rgb,axes = experiment(master(settings))
    y,x = np.ogrid[:a.shape[0],:a.shape[1]]
    radius = np.hypot(x-p['sx'],y-p['sy'])-p['sr']
    d,_ = geometry(a, axes)
    valid = np.isfinite(a)
    rows = []
    for count in (80,100,125):
        params = dict(p,fnrgf_nbins=count)
        for key in list(params):
            if key.endswith('_enabled') and key != 'fnrgf_enabled':
                params[key] = False
        for layer,code,mask,mode,values in capture(a,params):
            use = valid & (mask>0) & (d>=32) & (d<128)
            width = 5*p['sr']/count
            effect = blend(base,code/65535.,mask/65535.,mode,.4)-base
            radial = profile(effect,d,valid)
            line = np.polyfit(np.arange(16,41),radial[16:41],1)
            near = np.abs(radial[:16]-np.polyval(line,np.arange(16)))
            for stage,z in [('source',a),('raw',values),('encoded',code/65535.),('effect',effect)]:
                step,control = bin_steps(z,radius,use,width)
                rows.append(dict(layer=layer,bins=count,width=width,stage=stage,
                                 step=step,control=control,ratio=step/control if control else None,
                                 near_pp=100*near.max(),half_peak_bins=(near>near.max()/2).sum()))
    table(folder/'rings.csv',rows)


def study(folder, settings):
    a,p,base,rgb,axes = experiment(master(settings))
    folder.mkdir()
    d, sector = geometry(a, axes)
    valid = np.isfinite(a)
    d[~valid] = -1
    band = valid & (d < 16)
    limit, red = classify(rgb,p)
    rows, stages, curves, tiles = [], [], [], []
    y, x = round(axes[1]), round(axes[0]-axes[3])
    roi = np.s_[y-90:y+90, x-100:x+60]
    for key, code, mask, mode, values in capture(a,p):
        image, alpha = code/65535., mask/65535.
        if alpha[~valid].any():
            raise ValueError('Missing data was enhanced')
        sl = limit.crop
        gate = inner_limit({key:(image[sl],alpha[sl])},limit.zones.core,limit.geometry,
                           valid=limit.zones.seen)['layers'][key]
        out = blend(base,image,alpha,mode,.4)
        delta = out-base
        for row in measure(out,base,d,sector):
            rows.append(dict(layer=key,blend=mode,**row))
        radial = profile(delta,d,valid)
        for k in range(min(96,len(radial))):
            curves.append(dict(layer=key,px=k,effect=100*radial[k]))
        active = band & (alpha > 0) & np.isfinite(values)
        def step(z, use):
            return jumps(z,use) if use.sum() > 5 else None
        stages.append(dict(layer=key, mode=mode, raw_step_x100=step(values,active),
                           encoded_step=step(image,active), alpha_step=step(alpha,band),
                           base_step=step(base,band), effect_step=step(delta,band),
                           on_step=step(delta,active), active=active.sum(),
                           emission=pp(delta[red & band]), onset=gate['verdict'],
                           flags=' | '.join(gate['failures']+gate['warnings'])))
        if key in LAYERS:
            tiles.append(np.hstack([z[roi] for z in (base,image,alpha,out,.5+2*delta)]))
    table(folder/'measure.csv', rows)
    table(folder/'stages.csv', stages)
    table(folder/'profiles.csv', curves)
    Image.fromarray(quantize_u16(np.vstack(tiles))).save(folder/'native.png')
    html = ['<meta charset="utf-8"><title>L7.13</title><style>body{font:16px system-ui;margin:32px}',
            'img{image-rendering:pixelated}svg{display:block}</style><h1>Native limb witnesses</h1>',
            '<p>Left limb · rows NRGF, reference FNRGF, continuous FNRGF, RHEF. Columns base, encoded layer, ',
            'alpha, 40% blend, signed change ×2 around 50% gray clipped to display range. Black gap is missing.</p>',
            '<h2>1 pixel per image pixel</h2><img src="native.png"><h2>3× nearest neighbour</h2>',
            '<img src="native.png" width="2400"><h2>Mean change in display percentage points</h2>']
    for key in LAYERS:
        points = ' '.join(f"{r['px']*6},{120-r['effect']*3}" for r in curves if r['layer']==key)
        html.append(f'<h3>{key} · radius from contour 0–95 px · ±40 pp</h3>'
                    '<svg width="580" height="240"><path stroke="gray" d="M0 120H576 M0 0V240"/>'
                    f'<polyline points="{points}" stroke="#007577" fill="none"/></svg>'
                    '<p>Sector 0–7 clockwise from right · average change in first 16 px · ±40 pp</p>'
                    '<svg width="580" height="240"><path stroke="gray" d="M0 120H576"/>')
        for s in range(8):
            cells = [r for r in rows if r['layer']==key and r['sector']==s and r['band'] < 16]
            if cells:
                v = 100*np.average([r['change'] for r in cells], weights=[r['count'] for r in cells])
                html.append(f'<rect fill="#116b95" x="{72*s}" y="{min(120,120-3*v)}" width="65" '
                            f'height="{abs(3*v)}"/><text x="{72*s}" y="20">{v:.1f}</text>')
        html.append('</svg>')
    (folder/'index.html').write_text(''.join(html),encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('settings', type=Path)
    args = parser.parse_args()
    study(args.folder, args.settings)
    rings(args.folder, args.settings)
