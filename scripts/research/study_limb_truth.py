"""L7.13 · Known motion and emission in linear synthetic camera samples."""
import argparse
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_registration import windows, check_pair, texture, pooled, table
from scripts.research.study_limb_causality import overlap, classify, geometry, LAYERS, predictor, blend, pp
from scripts.research.study_lunar_limb import parameters, fit_gap

CENTER = 320
RADIUS = 104


def scene(seed):
    """Fixed solar coordinates, red excess and injected coronal detail."""
    rng = np.random.default_rng(seed)
    y,x = np.mgrid[-CENTER:CENTER,-CENTER:CENTER].astype('f4')
    r = np.hypot(x,y)
    theta = np.arctan2(y,x)
    light = .015+.35*(RADIUS/np.maximum(r,RADIUS))**2.2
    fine = cv2.GaussianBlur(rng.standard_normal(r.shape).astype('f4'),(0,0),2)
    rays = .14*np.sin(23*theta+.015*r)+.08*np.cos(51*theta-.05*r)+.36*fine
    loop = np.exp(-((np.hypot(x-108,y+8)-16)/1.8)**2)
    detail = light*(rays+.25*loop)
    red = .2*np.exp(-((r-107)/2)**2)+.32*np.exp(-((x-115)**2/60+(y+4)**2/40))
    return x,y,light,detail,red


def shift(a, x, y, dx, angle, scale=1., warp=0.):
    """Translate in X and rotate counterclockwise in array (right, down) coordinates."""
    c,s = np.cos(np.radians(angle))/scale, np.sin(np.radians(angle))/scale
    u = (x-dx)*c+y*s+warp*np.sin(y/38)
    v = y*c-(x-dx)*s
    return cv2.remap(a,(u+CENTER).astype('f4'),(v+CENTER).astype('f4'),cv2.INTER_CUBIC)


def recovery(seed, dx, angle=0., scale=1., warp=0., noise=True):
    x,y,light,detail,_ = scene(seed)
    rng = np.random.default_rng(seed+1000)
    a = light+detail
    b = shift(a,x,y,dx,angle,scale,warp)
    if noise:
        a,b = [(rng.poisson(np.maximum(z,0)*60000)+rng.normal(0,3,z.shape))/60000 for z in (a,b)]
    valid = np.hypot(x,y) > 125
    radii = [RADIUS+78,RADIUS+138]
    f, _ = check_pair(windows(a,valid,(CENTER,CENTER),radii), windows(b,valid,(CENTER,CENTER),radii))
    row = dict(seed=seed, truth=dx, rotation=angle, scale=scale, warp=warp, noise=noise, **f)
    for name, sigmas in [('fine',(1.2,6)),('broad',(3,12))]:
        l,ok = texture(a,valid,sigmas)
        r,seen = texture(b,valid,sigmas)
        fit = pooled(l,r,ok & seen,RADIUS)
        row[name] = fit['dx'] if fit else None
    return row


def sequence(seed, motion, scatter, quiet=False):
    x,y,light,detail,red = scene(seed)
    r = np.hypot(x,y)
    target = light if quiet else light+detail
    rgb = target[...,None]+red[...,None]*np.array([1.,.08,.14],'f4')
    total = np.zeros_like(rgb,float)
    mass = np.zeros_like(light,float)
    rng = np.random.default_rng(seed)
    saturated = 0
    for i, t in enumerate(np.linspace(-1,1,9)):
        exposure = (1,4,16)[i%3]
        moon = np.hypot(x+3-t*motion, y-2-t*motion/3)
        visible = moon >= 113+1.4*np.sin(17*np.arctan2(y,x))
        sample = cv2.GaussianBlur(rgb*visible[...,None], (0,0), .85)
        sample += (scatter*exposure*np.exp(-np.abs(moon-113)/4))[...,None]
        # Independent photon draws, read noise and a shared saturation ceiling in electrons.
        value = rng.poisson(sample*exposure*8000)+rng.normal(0,4,rgb.shape)
        high = value.max(axis=2)
        saturated += (high >= 30000).sum()
        w = exposure*visible*np.clip((30000-high)/5000,0,1)
        w[(x < -300) | ((x == 130) & (y == 0))] = 0
        total += value*(w/(exposure*8000))[...,None]
        mass += w
    image = np.divide(total,mass[...,None],out=np.full_like(total,np.nan),where=mass[...,None]>0)
    return image.astype('f4'), rgb, red, detail, saturated


def controls(folder):
    folder.mkdir()
    tests = [recovery(713,0,noise=False)]
    for seed in range(10):
        for dx in (0., .125, .25, .5, 1., 3., 13.):
            tests.append(recovery(seed,dx))
        tests.append(recovery(seed,.5,.25,1.002))
        tests.append(recovery(seed,.5,warp=2.))
    table(folder/'recovery.csv',tests)
    scenes, quality = [], []
    for motion, scatter in [(0,0.),(9,0.),(9,.001)]:
        image, truth, red, detail, saturated = sequence(713,motion,scatter)
        quiet = sequence(713,motion,scatter,True)[0]
        mono = (image @ [.299,.587,.114]).astype('f4')
        axes = fit_gap(mono)[0]['ellipse']
        d,_ = geometry(mono,axes)
        valid = np.isfinite(mono)
        band = valid & (d < 16)
        p = parameters((CENTER,CENTER,RADIUS),mono.shape,4)
        p.update(limb=dict(mode='contour',axes=axes),valid_mask=valid)
        detected = classify(image,p)[1]
        signal = red > .03
        scenes.append(dict(motion=motion,scatter=scatter,saturated=saturated,
                           a=axes[2],b=axes[3],observed_band=band.sum(),
                           fp=(band & detected & ~signal).sum(),fn=(band & ~detected & signal).sum(),
                           green=pp((image-truth)[...,1][band]),**overlap(signal,detected,band)))
        for layer in LAYERS:
            for name in ('baseline','solar','dilated','misclassified'):
                params = dict(p,sx=CENTER+2,sr=RADIUS-3) if name=='solar' else p
                outputs = []
                for frame in image,quiet:
                    src = (frame @ [.299,.587,.114]).astype('f4')
                    seen = np.isfinite(src)
                    support = cv2.erode(seen.astype('u1'),np.ones((9,9),'u1')).astype(bool) if name=='dilated' else seen
                    if name=='misclassified':
                        support &= ~np.roll(signal,4,axis=1)
                    code,alpha,mode = predictor(src,dict(params,valid_mask=seen),layer,support)
                    if alpha[~seen].any():
                        raise ValueError('Predicted into missing observations')
                    outputs.append(blend(np.nan_to_num(src),code,alpha,mode,.4))
                change = outputs[0]-outputs[1]
                use = band & np.isfinite(quiet[...,1]) & (abs(detail) > .005)
                if name == 'baseline':
                    original = outputs[0]
                quality.append(dict(motion=motion,scatter=scatter,layer=layer,case=name,
                                    sign=100*(change[use]*detail[use]>0).mean(),
                                    drift=pp((outputs[0]-original)[band])))
    table(folder/'scenes.csv',scenes)
    table(folder/'quality.csv',quality)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    controls(parser.parse_args().folder)
