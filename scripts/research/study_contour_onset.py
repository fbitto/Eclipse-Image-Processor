"""L7.29. Run with PYTHONPATH=. and a fresh output directory."""
from scripts.research.study_elliptical_limb import (
    FilterWorker, LayerEngine, MASTERS, blend, parameters, path, real, table,
)
from scripts.research.study_onset import edges
from core.eclipse_geometry import lunar_region, signed_distance
from core.presentation import psb_base, psb_presentation_settings, quantize_u16
from core.presentation_edges import black_edge_alpha, finish_presentation
from core.prominences import composite_prominences, prominence_layer, prominence_settings
from core.source_crop import SourceCrop
from gui.background_tasks import decode_source, prepare_source
from utils.helpers import recommended_radial_bins
from pathlib import Path
import csv
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw


def acquisition(key, folder):
    if key in MASTERS:
        a, p, base, rgb = real(key)
        if key in ('A', 'J'):
            with open(f'artifacts/l714/{key}/frames.csv') as stream:
                track = [[float(row[k]) for k in ('x', 'y')] for row in csv.DictReader(stream)]
        else:
            track = None
    else:
        from core.coverage_inspector import read_history
        file, = folder.glob(key+'*_2024_04_08/EIP/*_settings.json')
        src = decode_source(str(file))
        x, y, radius = src.metadata['sun']
        h = round(radius)+144
        crop = SourceCrop(round(x)-h, round(y)-h, 2*h, 2*h, *src.mono.shape[::-1])
        data = prepare_source(src, crop, None, None)
        track = [row[:2] for row in read_history(src, crop).track.values()]
        a, rgb = data['full'], data['rgb']
        p = parameters(data['circle'], a.shape, 6)
        p.update(valid_mask=np.isfinite(a), statistics_mask=data['coverage'],
                 limb=dict(mode='contour', axes=data['model']['fit']['ellipse']))
        display = psb_presentation_settings(a, p['valid_mask'], rgb=rgb, params=p)
        base, _ = psb_base(a, p, display, rgb)
    axis = np.array([1., 0.])
    if track:
        axis = np.linalg.svd(track-np.mean(track, axis=0), full_matrices=False)[2][0]
        if axis[0] < 0:
            axis = -axis
    return a, p, base, rgb, axis


def synthetic(kind, seed):
    """Two otherwise identical solar skies, only the second contains injected rays."""
    y, x = np.ogrid[:912, :912]
    x, y = x-455.5, y-455.5
    r, theta = np.hypot(x, y), np.arctan2(y, x)
    cx, cy, u, v, angle = -10, 4, 302, 292, 107
    c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    dx, dy = x-cx, y-cy
    hole = np.hypot((dx*c+dy*s)/u, (dy*c-dx*s)/v) <= 1
    if kind == 'circle':
        cx, cy, u, v, angle = 0, 0, 300, 300, 0
        hole = r <= 300
    if kind in ('moving', 'irregular'):
        cx, cy, u, v, angle = 0, 0, 288, 300, 0
        jitter = 4*np.sin(29*theta) if kind == 'irregular' else 0
        hole = np.maximum(np.hypot(x-12, y), np.hypot(x+12, y)) <= 300+jitter
    valid = ~hole
    valid[455, 769] = False
    p = parameters((455.5, 455.5, 300.), valid.shape, 6)
    p.update(valid_mask=valid, statistics_mask=valid,
             limb=dict(mode='contour', axes=[cx+455.5, cy+455.5, u, v, angle]))
    sky = .65*np.maximum(.8, r/300)**-3
    if seed:
        sky += np.random.default_rng(seed).normal(0, .002, sky.shape)
    rays = sky*(.025*np.sin(29*theta)+.015*np.cos(87*theta+.15*r))
    return p, sky, rays


def ramp(z, limited=False):
    """Compare smoothstep with a linear middle and quadratic ends of 1/6 width."""
    t = np.clip(z, 0., 1.)
    if not limited:
        return t*t*(3-2*t)
    k = 1/6
    s = np.minimum(t, 1-t)
    low = np.where(s < k, s*s/(2*k), s-k/2)/(1-k)
    return np.where(t <= .5, low, 1-low)


def edge_contrast(code, solar, distance, width=24., *, bounded=True):
    """Experimental Multiply opacity. All distances are native pixels.

    Keep the darkening solar. Ease contrast recovery over the first third
    of the width outside the connected gap. sqrt(2) is the widest smoothstep
    ratio for which broad >= narrow/2 everywhere, keeping opacity bounded.
    """
    narrow = ramp(solar/width)
    broad = ramp(solar/(width*np.sqrt(2.)))
    if not bounded:
        return broad+(1-2*code)*(narrow-broad)*ramp(distance/(width/2))
    # Limit opacity correction below quarter gray, leaving the layer code intact.
    return broad+np.minimum(.5, 1-2*code)*(narrow-broad)*ramp(distance/(width/3))


def geometry(p):
    valid = p['valid_mask']
    region, inside = lunar_region(valid, p)
    moon = np.zeros_like(valid)
    moon[region] = inside
    d = signed_distance(moon).astype(float)-.5
    y, x = np.ogrid[:len(d), :d.shape[1]]
    r = np.hypot(x-p['sx'], y-p['sy'])
    return r-p['sr'], d


def variants(a, p, base, solar, distance, *, confirm=False, shared_contour=False):
    radius = p['sr']
    settings = dict(p, fnrgf_rmax=30, fnrgf_ord=6, fnrgf_seg=16, fnrgf_mode='continuous',
                    fnrgf_width_func='mad', fnrgf_radial_binning='log',
                    fnrgf_nbins=recommended_radial_bins(radius, 3*radius, True, 4),
                    normalization_mode='compatible', fnrgf_fade=0., fnrgf_smooth=8.)
    engine, worker = LayerEngine(), FilterWorker()
    layer = engine.layer(worker, a, settings, 'fnrgf')
    code = layer['image']/65535.
    active = layer['alpha'] > 0
    assert not active[~p['valid_mask']].any()
    # The solar model cannot contribute where it has no support. Limit the
    # ramp by both distances instead of forcing the lunar mask to a circle.
    contour = np.minimum(solar, distance)
    # A missing annular fit can delay activation even beyond both boundaries.
    region, unsupported = lunar_region(active, settings)
    hole = np.zeros_like(active)
    hole[region] = unsupported
    available = signed_distance(hole).astype(float)-.5
    outer = 2*radius-solar
    reference = None
    for name, pos, width, limited in (
        ('solar8', solar, 8, False), ('solar16', solar, 16, False),
        ('solar24', solar, 24, False),
        ('contour', contour, 24, False), ('limited', solar, 24, True),
        ('combined', contour, 24, True),
        ('adaptive', solar-.5*(solar-contour), 24, True),
        ('support', available, 24, False),
        ('solar28', solar, 28, False), ('contour28', contour, 28, False),
        ('support28', available, 28, False),
        ('split', solar, 28, False), ('splitContour', contour, 28, False),
        ('split32', solar, 32, False), ('splitContour32', contour, 32, False),
        ('splitCapped', np.maximum(contour, solar-1), 28, False),
        ('splitCapped32', np.maximum(contour, solar-1), 32, False),
        ('edgeContrast', solar, 24*np.sqrt(2.), False),
        ('bounded', solar, 24*np.sqrt(2.), False),
    ):
        if confirm and name not in ('solar24', 'edgeContrast', 'bounded'):
            continue
        if name in ('edgeContrast', 'bounded'):
            weight = edge_contrast(code, solar, distance, bounded=name == 'bounded')
            assert np.all((weight >= 0) & (weight <= 1))
        else:
            weight = ramp(pos/width, limited)
        if name.startswith('split'):
            # At mid-gray, match the wider fade's darkening and the narrower
            # fade's contrast derivative. The response remains monotonic when
            # wide >= narrow/2. Keep the same outer fade on all split trials.
            narrow = ramp(pos/24)
            weight = narrow-2*code*(narrow-weight)
            assert np.all((weight >= 0) & (weight <= 1))
        alpha = quantize_u16(active*np.minimum(weight, ramp(outer/24)))
        if name == 'solar24':
            baseline = engine.layer(worker, a, dict(settings, fnrgf_fade=24.), 'fnrgf')
            np.testing.assert_array_equal(alpha, baseline['alpha'])
            np.testing.assert_array_equal(layer['image'], baseline['image'])
            reference = alpha
        elif reference is not None:
            far = pos >= width
            np.testing.assert_array_equal(alpha[far], reference[far])
            lost = (alpha == 0) & (reference > 0)
            if lost.any():
                print(name, 'rounded to zero', lost.sum(), 'max prior alpha16', reference[lost].max())
                # Preserve the measured support exactly, including quantization
                # at the first pixel. Never activate a previously absent sample.
                alpha[lost] = 1
            alpha[reference == 0] = 0
            np.testing.assert_array_equal(alpha > 0, reference > 0)
        assert not alpha[~active].any()
        if name == 'bounded' and not shared_contour:
            from core.limb_protection import protected_alpha
            enabled = dict(settings, fnrgf_enabled=True, fnrgf_fade=24., fnrgf_adaptive_fade=True)
            actual = protected_alpha(a, enabled, 'fnrgf', baseline['alpha'], engine.memory, baseline['image'])
            np.testing.assert_array_equal(actual[:], alpha)
        yield name, blend(base, code, alpha/65535., 'Multiply', .2)


def statistics(key, p, base, solar, d, axis, renders):
    valid = p['valid_mask']
    y, x = np.ogrid[:len(d), :d.shape[1]]
    cx, cy = p['limb']['axes'][:2]
    side = (x-cx)*axis[0]+(y-cy)*axis[1] >= 0
    i, j = edges(valid & (d <= 32))
    left = ~side.flat[i] & ~side.flat[j]
    right = side.flat[i] & side.flat[j]
    # Group outward signed differences by 1 px midpoint. Exclude nearly
    # tangential pairs. This measures coherent arcs in either coordinate.
    groups = []
    for z in (solar, d):
        mid = (z.flat[i]+z.flat[j])*.5
        diff = z.flat[j]-z.flat[i]
        take = (abs(diff) >= .7) & (mid >= 0) & (mid < 32)
        bins = mid[take].astype(int)
        counts = np.bincount(bins)
        groups.append((take, np.sign(diff[take]), bins, counts))
    for name, image in renders.items():
        delta = image-base
        g = (delta.flat[j]-delta.flat[i])*100
        peak = []
        for take, sign, bins, counts in groups:
            sums = np.bincount(bins, g[take]*sign)
            ok = counts >= 100
            peak.append(np.max(abs(sums[ok]/counts[ok])))
        def tail(z):
            return np.percentile(abs(z), 99)
        yield dict(key=key, method=name, added=tail(g), left=tail(g[left]), right=tail(g[right]),
                   solar_peak=peak[0], contour_peak=peak[1], total=tail(image.flat[j]-image.flat[i])*100,
                   clipping=np.count_nonzero(valid & (base > 0) & (image <= 0)))


def proof(out, key, a, p, base, rgb, axis, renders):
    settings = prominence_settings(rgb, p, 0, .65, natural=True)
    fg, mask = prominence_layer(rgb, p, settings, masked_only=True)
    edge = black_edge_alpha(a, geometry=p)
    assert not mask[~np.isfinite(a)].any()
    y, x = np.ogrid[:len(a), :a.shape[1]]
    cx, cy, u, v, _ = p['limb']['axes']
    projection = (x-cx)*axis[0]+(y-cy)*axis[1]
    boxes = []
    for sign in (-1, 1):
        region = (sign*projection > 0) & (mask > 0)
        if region.any():
            density = cv2.boxFilter(np.where(region, mask, 0).astype('f'), -1, (45,45))
            i, j = np.unravel_index(np.argmax(np.where(region, density, 0)), region.shape)
        else:
            j, i = np.rint([cx, cy]+sign*axis*np.sqrt(u*v)).astype(int)
        i, j = np.clip([i,j], [96,120], np.array(a.shape)-[96,120])
        boxes.append(np.s_[i-96:i+96, j-120:j+120])
    names = ('solar8', 'solar24', 'bounded')
    panel = Image.new('RGB', (240*(1+len(names)), 414), '#171717')
    uv = path(a, p)
    strips = Image.new('RGB', (uv[0].shape[1], 104*(1+len(names))), '#171717')
    full = None
    for col, (name, image) in enumerate([('base', base)]+[(k, renders[k]) for k in names]):
        result = composite_prominences(finish_presentation(image, edge), fg, mask)
        np.testing.assert_allclose(result[mask == 65535], fg[mask == 65535]/65535.)
        assert not result[~np.isfinite(a)].any()
        ImageDraw.Draw(panel).text((col*240+5, 5), name, fill='white')
        ImageDraw.Draw(strips).text((5, 104*col+4), name, fill='white')
        strips.paste(Image.fromarray(np.rint(result[uv]*255).astype('u1')), (0, 104*col+22))
        if name == 'solar24':
            full = result
        elif name == 'bounded':
            translucent = (mask > 0) & (mask < 65535)
            change = np.abs(result-full)[translucent]
            print(key, 'partial pixels', len(change), 'max channel change', change.max(initial=0.))
        if name in ('solar24', 'bounded'):
            Image.fromarray(np.rint(result*255).astype('u1')).save(out/(key+'-'+name+'.png'))
        for k, box in enumerate(boxes):
            panel.paste(Image.fromarray(np.rint(result[box]*255).astype('u1')), (240*col, 26+194*k))
    panel.save(out/(key+'.png'))
    strips.save(out/(key+'-strip.png'))


def truth(suite='truth'):
    kinds = ('circle', 'ellipse', 'moving', 'irregular')
    seeds = {'truth': (0, 101, 102), 'held': (307, 421), 'fresh': (842, 1237)}
    for kind in kinds:
        for seed in seeds[suite]:
            p, sky, rays = synthetic(kind, seed)
            solar, d = geometry(p)
            assert d[455, 769] > 10  # Detached bad pixel is not the lunar edge.
            if suite != 'truth':
                # Vary ray frequencies and the two-sided statistical exclusion.
                y, x = np.ogrid[:len(d), :d.shape[1]]
                theta = np.arctan2(y-p['sy'], x-p['sx'])
                if suite == 'held':
                    theta += .83
                    rays = sky*(.022*np.cos(17*theta+.06*solar)+.012*np.sin(133*theta))
                    p['statistics_mask'] = p['valid_mask'] & (d > 14*np.abs(np.cos(theta)))
                else:
                    theta += seed/100
                    rays = sky*(.021*np.cos(37*theta+.035*solar)+.013*np.sin(104*theta-.17*solar))
                    if seed == 1237:
                        p['statistics_mask'] = p['valid_mask'] & (d > 12*np.abs(np.sin(theta)))
            use = p['valid_mask'] & (d <= 32) & (solar >= 0)
            def process(base):
                image = np.where(p['valid_mask'], base, np.nan).astype('f')
                return dict(variants(image, p, base, solar, d, confirm=suite != 'truth'))
            plain, injected = process(sky), process(sky+rays)
            for name in plain:
                response = (injected[name]-plain[name])[use]
                target = rays[use]
                detected = abs(target) > .003
                yield dict(scene=kind, seed=seed, method=name,
                           gain=response@target/(target@target),
                           wrong=np.mean((response*target)[detected] < 0)*100,
                           error=np.mean((response-target)**2)**.5)


def paired(*, shared_contour=True):
    """Compare disjoint exposure samples with shared alignment and fixed display base."""
    from core.linear_export import split_source_channels
    for key in ('A', 'J'):
        a, p, base, _ = real(key)
        images = [split_source_channels(np.load(f'artifacts/l714/{key}/{k}.npy'))[0]
                  for k in ('left', 'right')]
        common = np.isfinite(a) & np.isfinite(images).all(axis=0)
        solar, d = geometry(p)
        use = common & (d <= 32)
        i, j = edges(use)
        def process(image):
            settings = dict(p, valid_mask=np.isfinite(image))
            distance = d if shared_contour else geometry(settings)[1]
            return dict(variants(image, settings, base, solar, distance,
                                 confirm=True, shared_contour=shared_contour))
        first, second = map(process, images)
        for name in first:
            diff = first[name]-second[name]
            yield dict(key=key, method=name, samples=use.sum(), rms=np.mean(diff[use]**2)**.5,
                       gradient=np.mean((diff.flat[i]-diff.flat[j])**2)**.5,
                       p99=np.percentile(abs(diff[use]), 99))


def main(out, folder):
    out.mkdir()
    records = []
    for key in (*MASTERS, 'CanonR6', 'NikonD', 'CanonR5'):
        a, p, base, rgb, axis = acquisition(key, folder)
        solar, d = geometry(p)
        renders = dict(variants(a, p, base, solar, d))
        records.extend(statistics(key, p, base, solar, d, axis, renders))
        proof(out, key, a, p, base, rgb, axis, renders)
        table(out/'measured.csv', records)
    for suite in ('truth', 'held', 'fresh'):
        table(out/(suite+'.csv'), list(truth(suite)))
    table(out/'paired.csv', list(paired()))
    table(out/'independent.csv', list(paired(shared_contour=False)))


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
