"""L6 study. Writes private 1:1 samples and metrics to a new local directory."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.benchmark_layers import (FilterWorker, LayerEngine, load_source,
                                      prepare_parameters, recipe, requests)
from scripts.research.study_radial_opacity import POINTS
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from core.export_crop import ExportCrop
from core.layer_engine import blend
from core.presentation import psb_base, psb_presentation_settings, quantize_u16
from core.radial_profile import mask_rows, opacity_curve


def geometry(shape, p):
    y, x = np.ogrid[:shape[0], :shape[1]]
    return np.hypot(x-p['sx'], y-p['sy']) / p['sr']


def scenes(masters):
    shape = (512, 512)
    circle = (255.39, 256.61, 58.2)
    p = recipe(dict(circle=circle), [])
    p.update(wow_scales=5, valid_mask=np.ones(shape, bool), statistics_mask=np.ones(shape, bool))
    p = prepare_parameters(p, shape, shape, shape)
    r = geometry(shape, p)
    y, x = np.ogrid[:512, :512]
    angle = np.arctan2(y-circle[1], x-circle[0])
    gradient = .06 + .70 / np.maximum(1., r)**1.85
    rays = gradient * (1 + .21 * np.cos(7*angle)**16 + .035*np.sin(91*angle))
    rays[r < 1] = .01
    yield 'flat', np.full(shape, .4), p, None
    yield 'gradient', gradient, p, None
    yield 'step', np.where(r < 1.3, .65, .25), p, None
    yield 'rays', rays, p, None
    for seed in (6, 7):
        rng = np.random.default_rng(seed)
        yield f'noise{seed}', rng.poisson(rays*12000)/12000 + rng.normal(0, .002, shape), p, None
    for i, path in enumerate(masters):
        src = load_source(str(path), None, None)
        a = src['full']
        if a.shape != (4587, 5810):
            raise ValueError('This comparison requires the 5810 × 4587 reference masters.')
        p = recipe(src, [])
        p.update(valid_mask=np.isfinite(a), statistics_mask=src['coverage'])
        p = prepare_parameters(p, a.shape, src['preview'].shape, a.shape)
        crop = ExportCrop(2144, 1718, 2048, 1536, 'first')
        image = crop.cut(a)
        rgb = crop.cut(src['rgb']) if src['rgb'] is not None else None
        p = crop.prepare(p, image)
        display = psb_presentation_settings(image, p['valid_mask'], rgb=rgb, params=p)
        base, _ = psb_base(image, p, display, rgb)
        yield f'real{i+1}', image, p, base


def layers(image, p):
    p['achf_variants']['adaptive']['enabled'] = True
    p.update(achf_kernel=5, achf_boost=20, larson_sekanina_enabled=True, larson_sekanina_str=100, larson_sekanina_angular=3)
    engine, worker = LayerEngine(), FilterWorker()
    engine.prepare(worker, image, p)
    for name, variant, settings, _ in requests(p):
        options = [(variant or name, settings)]
        if name == 'fnrgf':
            options.append(('continuous', dict(settings, fnrgf_mode='continuous')))
        if name == 'wow':
            options.append(('standard_wow', dict(settings, wow_mode='native')))
        for label, params in options:
            layer = engine.layer(worker, image, params, name, variant)
            yield label, layer['image']/65535., layer['alpha']/65535., layer['mode']


def treatments(sample, alpha, weight, r, experiment):
    yield 'uniform', sample, alpha
    yield 'opacity', sample, alpha*weight
    if not experiment:
        return
    mid = quantize_u16(.5 + weight*(sample-.5))/65535.
    yield 'gray', mid, alpha
    yield 'both', mid, alpha*weight
    # Soft bins avoid steps at hard annular boundaries. Ignore unsupported pixels.
    pos = r*50
    idx = pos.astype(int)
    frac = pos-idx

    def accumulate(a):
        return (np.bincount(idx.ravel(), (a*(1-frac)).ravel(), minlength=idx.max()+2)
                + np.bincount(idx.ravel()+1, (a*frac).ravel(), minlength=idx.max()+2))

    total = accumulate(alpha)
    mean = np.divide(accumulate(alpha*sample), total, out=np.full_like(total, .5), where=total > 0)
    pivot = mean[idx]*(1-frac) + mean[idx+1]*frac
    ring = quantize_u16(pivot + weight*(sample-pivot))/65535.
    yield 'ring', ring, alpha
    yield 'ring-both', ring, alpha*weight


def rms(a):
    return float(np.sqrt(np.mean(a*a)))


def check_arc():
    """A local change must not create structure across the disk."""
    _, base, p, _ = next(scenes([]))
    r = geometry(base.shape, p)
    y, x = np.ogrid[:512, :512]
    strip = (abs(y-256) < 20) & (abs(r-1.18) < .05)
    sample = np.full_like(base, .5)
    sample[strip & (x > 256)] = 1
    weight = mask_rows(p, POINTS, 512, 0, 512)/65535.
    for kind, pixels, alpha in treatments(sample, np.ones_like(base), weight, r, True):
        if kind in ('gray', 'ring'):
            opposite = blend(base, pixels, alpha, 'Multiply', .4)[strip & (x < 256)]
            change = np.max(np.abs(opposite-.32))
            print(kind, 'opposite arc change in pp', 100*change)
            if kind == 'gray':
                assert change < 1/65535.


def study(folder, masters, experiment):
    folder.mkdir(parents=True)
    if experiment:
        check_arc()
    paired = {}
    steep = opacity_curve(((1., 0.), (1.001, 1.)))
    assert np.all(np.diff(steep(np.linspace(0, 3, 300001))) >= -1e-14)
    np.testing.assert_allclose(steep([0, 1, 1.0005, 1.001, 1000]), [0, 0, .5, 1, 1])
    with (folder/'metrics.csv').open('w', newline='') as f, (folder/'index.html').open('w') as html:
        writer = None
        print('<!doctype html><meta charset=utf-8><title>L6 radial study</title>'
              '<style>body{background:#242424;color:#eee;font:16px system-ui}'
              'section{display:flex;gap:4px}figure{margin:0}img{display:block}</style>'
              '<h1>L6 · Native luminance strips</h1>One pixel per sample at 100%. '
              'Same display scale throughout. <a style="color:skyblue" href="metrics.csv">Metrics</a>', file=html)
        for scene, image, p, base in scenes(masters):
            print(scene, p['sx'], p['sy'], p['sr'], flush=True)
            if base is None:
                base = quantize_u16(image)/65535.
            if scene == 'noise6':
                first_base = base
            r = geometry(image.shape, p)
            weight = mask_rows(p, POINTS, image.shape[1], 0, len(image))/65535.
            inner = (r >= 1.05) & (r < 1.25)
            region = (r >= 1.05) & (r < 2.7)
            bins = ((r[region]-1.05)*50).astype(int)
            counts = np.bincount(bins)
            x, y = round(p['sx'] + .96*p['sr']), round(p['sy'])
            strip = np.s_[y-80:y+80, x:x+512]
            for key, sample, alpha, mode in layers(image, p):
                if experiment and mode == 'Multiply' and alpha.any():
                    mean = np.average(sample, weights=alpha)
                    scaled = quantize_u16(mean + weight*(sample-mean))/65535.
                    change = base*.4*alpha*(scaled-sample)
                    print(scene, key, 'global mean pivot shift in pp', 100*change[inner].mean())
                print(f'<h3>{scene} · {key} · {mode}</h3><section>', file=html)
                for kind, pixels, coverage in treatments(sample, alpha, weight, r, experiment):
                    out = blend(base, pixels, coverage, mode, .4)
                    assert np.isfinite(out).all() and np.array_equal(out[alpha == 0], base[alpha == 0])
                    if kind == 'uniform':
                        ref = out
                    delta = out - ref
                    radial = np.bincount(bins, delta[region])/counts
                    hp = out - gaussian_filter(out, 2)
                    row = dict(scene=scene, layer=key, mode=mode, method=kind,
                               support_pct=100*np.mean(alpha[inner] > 0),
                               inner_mean_pp=100*out[inner].mean(), shift_pp=100*delta[inner].mean(),
                               supported_shift_pp=100*delta[inner & (alpha > 0)].mean() if alpha[inner].any() else '',
                               band_pp=100*np.ptp(radial), detail_pp=100*rms(hp[inner]),
                               clip_pct=100*np.mean((out[region] <= 0) | (out[region] >= 1)),
                               max_change_pp=100*np.max(np.abs(delta[region])),
                               halo_pp='', noise_gain='', ray_gain='', blend_clip_pct='')
                    if mode == 'Linear Light':
                        mixed = base[region] + 2*pixels[region] - 1
                        row['blend_clip_pct'] = 100*np.mean(((mixed < 0) | (mixed > 1)) & (coverage[region] > 0))
                    if scene == 'step':
                        shoulder = np.abs(r-1.3)*p['sr'] < 4
                        row['halo_pp'] = 100*max(0., out[shoulder].max()-.65, .25-out[shoulder].min())
                    if scene == 'noise6':
                        paired[key, kind] = out[inner]
                    if scene == 'noise7':
                        row['noise_gain'] = rms(out[inner]-paired[key, kind])/rms(base[inner]-first_base[inner])
                    if scene == 'rays':
                        yy, xx = np.nonzero(inner)
                        wave = np.sin(91*np.arctan2(yy-p['sy'], xx-p['sx']))
                        row['ray_gain'] = np.mean(out[inner]*wave)/np.mean(base[inner]*wave)
                    if writer is None:
                        writer = csv.DictWriter(f, fieldnames=row)
                        writer.writeheader()
                    writer.writerow(row)
                    name = f'{scene}-{key}-{kind}.png'
                    Image.fromarray(quantize_u16(out[strip])).save(folder/name)
                    print(f'<figure>{kind}<img alt="{kind}" src="{name}"></figure>', file=html)
                print('</section>', file=html)
            f.flush()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('masters', type=Path, nargs='*', help='5810 × 4587 reference companions')
    parser.add_argument('--experiment', action='store_true', help='Compare encoded contrast candidates')
    args = parser.parse_args()
    study(args.folder, args.masters, args.experiment)
