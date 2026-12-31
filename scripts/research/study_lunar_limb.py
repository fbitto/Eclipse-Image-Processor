"""L7. Measure individual EIP layers on synthetic scenes or matched CoronaHDR masters.

Use a fresh private output folder. Numbers are unit display samples except distances
(native pixels), percentages and explicitly labelled percentage points.
"""
import argparse
import csv
import json
from pathlib import Path
import sys
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.benchmark_layers import (FilterWorker, LayerEngine, load_source,
                                      prepare_parameters, recipe, requests)
import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from core.eclipse_geometry import fit_gap
from core.export_crop import ExportCrop
from core.layer_engine import blend
from core.limb_protection import protected_alpha
from core.memory import MemoryBudget
from core.presentation import psb_base, psb_presentation_settings, quantize_u16


def parameters(circle, shape, scales):
    p = recipe(dict(circle=circle), [])
    p['achf_variants']['adaptive']['enabled'] = True
    p.update(achf_kernel=5, achf_boost=20, larson_sekanina_enabled=True,
             larson_sekanina_str=100, larson_sekanina_angular=3, wow_scales=scales,
             statistics_exclude_lunar=True, nrgf_rad=0)
    return prepare_parameters(p, shape, shape, shape)


def master(path):
    src = load_source(str(path), None, None)
    cx, cy, r = src['circle']
    meta = src['model']['metadata']
    if 'coverage_sha256' not in meta:
        raise ValueError('Use a matching CoronaHDR master and settings')
    half = max(512, int(np.ceil(r))+160)
    crop = ExportCrop(round(cx)-half, round(cy)-half, 2*half, 2*half, 'first')
    a = crop.cut(src['full'])
    rgb = crop.cut(src['rgb'])
    fit, _ = fit_gap(a)
    if not fit:
        raise ValueError('No closed lunar gap in the study crop')
    mx, my, mr = meta['moon']
    p = parameters((cx-crop.x, cy-crop.y, r), a.shape, 6)
    p.update(valid_mask=np.isfinite(a), statistics_mask=crop.cut(src['coverage']),
             limb=dict(mode='circle', axes=[mx-crop.x, my-crop.y, mr, mr, 0.]))
    display = psb_presentation_settings(a, p['valid_mask'], rgb=rgb, params=p)
    base, _ = psb_base(a, p, display, rgb)
    print(json.dumps(dict(metadata=meta, crop=crop.bounds, fit=fit, original_fit=src['model']['fit'])))
    if src['model']['fit'].get('nested'):
        full = src['model']['fit']['ellipse']
        np.testing.assert_allclose(fit['ellipse'][:4], [full[0]-crop.x, full[1]-crop.y, *full[2:4]], atol=.01)
    return a, p, base, rgb, fit['ellipse']


def synthetic(scene):
    """The clean/noisy pairs share sampling and geometry, including the false hole."""
    n = 384
    y, x = np.ogrid[:n, :n]
    solar = (191.3, 192.7, 62.)
    r = np.hypot(x-solar[0], y-solar[1])
    theta = np.arctan2(y-solar[1], x-solar[0])
    axes = [183.2, 195.75, 70., 56., 37.]
    if scene == 'flat':
        axes = [190.1, 196.2, 63., 63., 0.]
    elif scene == 'ellipse':
        axes = [197.2, 181.15, 75.5, 69.25, 117.]
    p = parameters(solar, r.shape, 4)
    p.update(limb=dict(mode='contour', axes=axes), nafe_sigma=.01)
    u, v = x-axes[0], y-axes[1]
    from core.eclipse_geometry import limb_fraction
    hole = limb_fraction(u, v, p) <= 1
    if scene in ('motion', 'partial'):
        hole = np.maximum(np.hypot(u-9, v-3), np.hypot(u+9, v+3)) < 70+1.4*np.sin(17*theta)
    if scene == 'false':
        hole = cv2.dilate(hole.astype('uint8'), np.ones((9, 9))).astype(bool)
    light = .05+.45*(62/np.maximum(50., r))**2.5
    if scene == 'flat':
        light.fill(.4)
    elif scene != 'gradient':
        light += .035*np.cos(21*theta)*np.exp(-abs(r-62)/100)
        light += .04*np.cos(33*theta+.13*r)*np.exp(-abs(r-62)/70)
        light += .05*np.exp(-((np.hypot(u-70, v+15)-18)/1.8)**2)
    if scene in ('noise1', 'noise2'):
        rng = np.random.default_rng(77+int(scene[-1]))
        light = (rng.poisson(light*4000)+rng.normal(0, 4, r.shape))/4000
    rgb = np.repeat(light[:, :, None], 3, axis=2)
    if scene in ('motion', 'partial'):
        dist = cv2.distanceTransform((~hole).astype('uint8'), 2, 0)
        red = .12*np.exp(-((dist-2)/1.2)**2)
        red += .3*np.exp(-((u-67)**2/60+(v+5)**2/8))
        red += .25*np.exp(-((dist-1)/2)**2)*np.maximum(0, np.cos(42*theta))**8
        rgb += red[:, :, None]*[1., .08, .14]
    rgb[hole | (x < 37) | ((x == 275) & (y == 180))] = np.nan
    if scene == 'partial':
        rgb = rgb[:, :226]
    a = (rgb @ [.299, .587, .114]).astype('float32')
    p['valid_mask'] = np.isfinite(a)
    return a, p, quantize_u16(np.nan_to_num(a))/65535., rgb.astype('float32'), axes


def experiment(data, *, protect=False):
    a, p, base, rgb, axes = data
    p = dict(p, limb=dict(mode='contour', axes=axes))
    if protect:
        from core.inner_limit import InnerLimit
        limit = InnerLimit(rgb, p['limb'], p['sr'])
        p.update(inner_limit=limit.signature, _inner_limit=limit)
    return a, p, base, rgb, axes


def variants(name, variant, settings, extended):
    key = variant or name
    yield key, settings
    def changed(**kw):
        return dict(settings, **kw)
    if name == 'fnrgf':
        yield 'continuous', changed(fnrgf_mode='continuous')
    if name == 'wow':
        yield 'plain', changed(wow_mode='native', wow_bilateral=None)
        yield 'bilateral', changed(wow_mode='native', wow_bilateral=1.)
    if name == 'nafe':
        yield 'limb_aware', changed(nafe_method='limb_aware')
    if extended and name == 'fnrgf':
        yield 'inner09', changed(fnrgf_rad=9)
        yield 'smooth09', changed(fnrgf_mode='continuous', fnrgf_rad=9)
    if extended and name == 'rhef':
        yield 'rhef09', changed(rhef_rad=9)
    if extended and key == 'adaptive':
        yield 'adaptive_low', changed(achf_threshold=0)
    if not extended:
        return
    if name == 'nrgf':
        for mode in ('chain', 'chain_anchored'):
            yield mode, changed(nrgf_partial_annuli=mode)
        yield 'solar_cut', changed(nrgf_rad=10)
    if name == 'rhef':
        yield 'legacy_rhef', changed(rhef_mode='legacy')
    if name == 'fnrgf':
        yield 'continuous_compatible', changed(fnrgf_mode='continuous', normalization_mode='compatible')
        yield 'continuous_fade', changed(fnrgf_mode='continuous', fnrgf_fade=8.)
    if name == 'larson_sekanina':
        yield 'log_ls', changed(larson_sekanina_mode='log')
    if name in ('achf', 'tangential'):
        yield key+'_compatible', changed(normalization_mode='compatible')
    if name == 'tangential':
        yield 'relative', changed(tangential_encoding='source_relative')
    if name == 'achf' and variant != 'adaptive':
        options = settings['achf_ael_parameters']
        yield key+'_bounded', changed(achf_ael_parameters=dict(options, encoding='bounded'))
        if 'iso' in key:
            yield key+'_classic', changed(achf_ael_parameters=dict(options, edges='classic'))
    if name == 'wow':
        for n in range(1, settings['wow_scales']+1):
            yield f'guided_{n}', changed(wow_scales=n, wow_noise_reduction=0)
    if name == 'wow' or (name == 'achf' and variant != 'adaptive'):
        yield key+'_separate', changed(statistics_separate_ael=True)


def layers(a, p, extended):
    engine, worker = LayerEngine(), FilterWorker()
    engine.prepare(worker, a, p)
    for name, variant, settings, _ in requests(p):
        for label, params in variants(name, variant, settings, extended):
            layer = engine.layer(worker, a, params, name, variant)
            yield label, layer['image'], layer['alpha'], layer['mode']


def geometry(a, axes):
    cx, cy = axes[:2]
    _, labels = cv2.connectedComponents((~np.isfinite(a)).astype('uint8'))
    label = labels[round(cy), round(cx)]
    if not label:
        raise ValueError('Missing central component')
    outside = (labels != label).astype('uint8')
    d = cv2.distanceTransform(outside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE) - .5
    y, x = np.ogrid[:len(a), :a.shape[1]]
    sector = (np.arctan2(y-cy, x-cx)*4/np.pi % 8).astype(int)
    return d, sector


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def measure(out, base, d, sector):
    change = out-base
    support = d >= 0
    hp = out-gaussian_filter(out*support, 1.5)/np.maximum(gaussian_filter(support.astype(float), 1.5), 1.e-12)
    valid = (d >= 0) & (d < 96) & np.isfinite(out)
    # Adjacent observed pairs only. A black hole would manufacture an edge.
    jumps = np.zeros_like(out)
    for axis in (0, 1):
        diff = np.abs(np.diff(out, axis=axis))
        pair = np.diff(valid.astype(int), axis=axis) == 0
        dest = jumps[1:] if axis == 0 else jumps[:, 1:]
        np.maximum(dest, diff*pair, out=dest)
    bins = np.searchsorted([1, 2, 4, 8, 16, 32, 64], d[valid], side='right')
    groups = bins*8 + sector[valid]
    order = np.argsort(groups, kind='stable')
    data = np.stack([plane[valid][order] for plane in (out, change, hp, jumps, d)])
    start = 0
    for i, count in enumerate(np.bincount(groups)):
        if not count:
            continue
        values, delta, detail, step, dist = data[:, start:start+count]
        start += count
        ring = dist.astype(int)
        n = np.bincount(ring)
        profile = np.bincount(ring, delta)[n > 0]/n[n > 0]
        yield dict(band=(0, 1, 2, 4, 8, 16, 32, 64)[i//8], sector=i%8, count=count,
                   mean=values.mean(), median=np.median(values), detail=rms(detail),
                   change=delta.mean(), rms=rms(delta), low=delta.min(), high=delta.max(),
                   band_amplitude=np.ptp(profile), derivative=np.max(abs(np.diff(profile)), initial=0.),
                   max_jump=step.max(), clip_pct=100*np.mean((values <= 0) | (values >= 1)))


def record(folder, scene, data, extended=False):
    a, p, base, rgb, axes = data
    d, sector = geometry(a, axes)
    d[~np.isfinite(a)] = -1
    cx, cy = map(round, axes[:2])
    roi = np.s_[cy-90:cy+90, cx+round(axes[3])-45:cx+round(axes[3])+125]
    folder.mkdir()
    np.savez(folder/'scene.npz', base=base, d=d, sector=sector, axes=axes, a=a,
             solar=[p['sx'], p['sy'], p['sr']])
    with (folder/'baseline.csv').open('w', newline='') as stream:
        writer = None
        stack = base
        for key, image, alpha, mode in layers(a, p, extended):
            out = blend(base, image/65535., alpha/65535., mode, .4)
            assert np.isfinite(out).all()
            assert not np.any(alpha[~np.isfinite(a)])
            np.savez(folder/(key+'.npz'), image=image, alpha=alpha, mode=mode)
            if key in ['nrgf','fnrgf','rhef','mgn','ael_iso_01','ael_iso_04','ael_angular_4','wow','nafe','tangential']:
                stack = blend(stack, image/65535., alpha/65535., mode, .4)
            for row in measure(out, base, d, sector):
                if writer is None:
                    writer = csv.DictWriter(stream, fieldnames=['scene','layer','blend',*row])
                    writer.writeheader()
                writer.writerow(dict(scene=scene, layer=key, blend=mode, **row))
            Image.fromarray(quantize_u16(out[roi])).save(folder/(key+'.png'))
        for key, plane in [('base',base), ('stack',stack)]:
            Image.fromarray(quantize_u16(plane[roi])).save(folder/(key+'.png'))


def composite(scene, key, width):
    with np.load(scene/'scene.npz') as data, np.load(scene/(key+'.npz')) as layer:
        base = data['base']
        p = dict(limb_width_px=width, limb=dict(mode='contour', axes=data['axes']), wow_mode='ael_bilateral')
        name = 'fnrgf' if key == 'continuous' else key
        original = layer['alpha']
        alpha = protected_alpha(data['a'], p, name, original, MemoryBudget())[:]
        assert np.all(alpha <= original)
        result = blend(base, layer['image']/65535., alpha/65535., str(layer['mode']), .4)
        return base, result


def paired(folder, width=0):
    """Retain local failures in sector rows even when the average looks good."""
    filename = f'pairs-{width}px.csv' if width else 'pairs.csv'
    with (folder/filename).open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['layer', 'band', 'sector', 'gain', 'correlation', 'sign', 'noise_gain',
                         'false_hole_rms', 'null_rms'])
        scene = np.load(folder/'rays'/'scene.npz')
        d, sectors = scene['d'], scene['sector']
        false = np.load(folder/'false'/'scene.npz')['d']
        flat_scene = np.load(folder/'flat'/'scene.npz')
        flat, flat_sectors = flat_scene['d'], flat_scene['sector']
        for path in sorted((folder/'flat').glob('*.npz')):
            key = path.stem
            if key == 'scene':
                continue
            def pair(first, second):
                return np.subtract(composite(folder/first, key, width), composite(folder/second, key, width))
            signal, response = pair('rays', 'gradient')
            noise, noisy = pair('noise1', 'noise2')
            _, change = pair('false', 'rays')
            base, out = composite(folder/'flat', key, width)
            null = out-base
            for start, end in zip((0, 1, 2, 4, 8, 16, 32, 64, 0), (1, 2, 4, 8, 16, 32, 64, 96, 8)):
                for sector in ([-1] if (start, end) == (0, 8) else range(8)):
                    def band(dist, angles=sectors):
                        mask = (dist >= start) & (dist < end)
                        return mask & (angles == sector) if sector >= 0 else mask
                    take = band(d)
                    x, y = signal[take], response[take]
                    use = abs(x) > .001
                    writer.writerow([key, start, sector, rms(y)/rms(x), np.corrcoef(x, y)[0, 1],
                                     np.mean(x[use]*y[use] > 0), rms(noisy[take])/rms(noise[take]),
                                     rms(change[band(false)]), rms(null[band(flat, flat_sectors)])])


def edge_dist(alpha, axes, valid):
    """Test attenuation from gaps in the numerical response inside observed support."""
    cx, cy = map(round, axes[:2])
    missing = (alpha == 0).astype('uint8')
    assert missing[cy, cx]
    cv2.floodFill(missing, None, (cx, cy), 2, flags=8)
    seeds = (missing == 2) & valid
    return cv2.distanceTransform((~seeds).astype('uint8'), 2, 0) - .5


def sweep(folder):
    from core.radial_profile import opacity_curve
    with np.load(folder/'scene.npz') as data:
        base, d, axes, sector = [data[k] for k in ('base', 'd', 'axes', 'sector')]
        sx, sy, radius = data['solar']
    y, x = np.ogrid[:len(d), :d.shape[1]]
    solar = np.hypot(x-sx, y-sy)-radius
    valid = d >= 0
    use = valid & (d < 80)
    b, gap, sun = base[use], d[use], solar[use]
    group = sector[use]*80 + gap.astype(int)
    n = np.bincount(group, minlength=640).reshape(8, 80)
    cx, cy = map(round, axes[:2])
    roi = np.s_[cy-90:cy+90, cx+round(axes[3])-45:cx+round(axes[3])+125]
    with (folder/'ramps.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['layer','width','curve','action','inner_shift_pp','worst_sector_pp',
                         'peak_gradient_pp','onset_p95_pp','distant_max_pp'])
        for key in ('nrgf','fnrgf','continuous','rhef','mgn','wow','nafe','larson_sekanina'):
            with np.load(folder/(key+'.npz')) as file:
                alpha, image, mode = file['alpha'], file['image'], str(file['mode'])
            edge = edge_dist(alpha, axes, valid)[use]
            a, z = alpha[use]/65535., image[use]/65535.
            reference = blend(b, z, a, mode, .4)
            onset = (edge < 1) & (a > 0)
            for width in (0, 1, 2, 2.5, 4, 8, 16, 32, 64):
                for name, curve in [('linear', lambda x:x), ('smooth', lambda x:x*x*(3-2*x)),
                                    ('quintic', lambda x:x**3*(10+x*(6*x-15))),
                                    ('pchip', opacity_curve([[0,0],[.4,.25],[1,1]]))]:
                    if not width and name != 'linear':
                        continue
                    def ramp(distance):
                        return curve(np.clip(distance/width, 0, 1)) if width else 1.
                    w = ramp(gap)
                    tests = [('opacity', w, 1), ('contrast', 1, w), ('both', w, w),
                             ('support', ramp(edge), 1)]
                    if name == 'smooth':
                        tests += [('solar_opacity', ramp(sun), 1), ('solar_contrast', 1, ramp(sun))]
                    for action, weight, contrast in tests:
                        out = blend(b, .5+(z-.5)*contrast, a*weight, mode, .4)
                        change = (out-reference)*100
                        means = np.bincount(group, change, minlength=640).reshape(8,80)/n.clip(1)
                        profile = np.bincount(group, 100*(out-b), minlength=640).reshape(8,80)/n.clip(1)
                        adjacent = (n[:, 1:] > 0) & (n[:, :-1] > 0)
                        writer.writerow([key, width, name, action, change[gap < 8].mean(),
                                         abs(means).max(), abs(np.diff(profile)[adjacent]).max(),
                                         np.percentile(abs(out[onset]-b[onset])*100, 95) if onset.any() else '',
                                         abs(change[gap >= 64]).max()])
                        if width == 8 and name == 'smooth':
                            patch = blend(base, image/65535., alpha/65535., mode, .4)
                            patch[use] = out
                            Image.fromarray(quantize_u16(patch[roi])).save(folder/f'{key}_{action}.png')


def verify_transition(folder, width=2.5):
    """Compare native production planes with the unconstrained experimental transform."""
    with np.load(folder/'scene.npz') as data:
        a, base, d, axes, sector = [data[k] for k in ('a', 'base', 'd', 'axes', 'sector')]
        sx, sy, radius = data['solar']
    p = dict(limb_width_px=width, limb=dict(mode='contour', axes=axes), wow_mode='ael_bilateral')
    valid = np.isfinite(a)
    cx, cy = map(round, axes[:2])
    roi = np.s_[cy-90:cy+90, cx+round(axes[3])-45:cx+round(axes[3])+125]
    y, x = np.ogrid[:len(a), :a.shape[1]]
    outside = np.hypot(x-sx, y-sy) > radius

    def pairs(plane, changed=None):
        steps = []
        for axis in (0, 1):
            if changed is None:
                cut = np.diff(outside, axis=axis)
            elif axis == 0:
                cut = changed[1:] | changed[:-1]
            else:
                cut = changed[:, 1:] | changed[:, :-1]
            cut &= ~np.diff(valid, axis=axis)
            cut &= np.take(valid, range(valid.shape[axis]-1), axis=axis)
            steps.append(abs(np.diff(plane, axis=axis)[cut]))
        return np.concatenate(steps)

    def p95(values):
        return np.percentile(values, 95)*100 if values.size else ''

    stack = control = base
    with (folder/'verification.csv').open('w', newline='') as stream, \
            (folder/'sectors.csv').open('w', newline='') as sectors:
        writer = csv.writer(stream)
        writer.writerow(['layer','changed','experimental_mismatch','old_ref_p95_pp','new_ref_p95_pp',
                         'old_onset_p95_pp','new_onset_p95_pp','distant_max_pp',
                         'old_affected_step_p95_pp','new_affected_step_p95_pp'])
        report = None
        for key in ('nrgf','fnrgf','continuous','rhef','mgn','ael_iso_01','ael_iso_04',
                    'ael_angular_4','wow','nafe','limb_aware','tangential','larson_sekanina'):
            with np.load(folder/(key+'.npz')) as file:
                alpha, z, mode = file['alpha'], file['image']/65535., str(file['mode'])
            name = 'fnrgf' if key == 'continuous' else key
            memory = MemoryBudget()
            tracemalloc.start()
            try:
                plane = protected_alpha(a, p, name, alpha, memory)
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            print(folder.name, key, 'peak traced bytes', peak, 'patch bytes', memory.used)
            actual = plane[:]
            del plane
            assert not memory.used
            edge = edge_dist(alpha, axes, valid)
            onset = (edge < 1) & (alpha > 0) & valid
            if key in ('nrgf', 'fnrgf', 'continuous', 'rhef', 'mgn', 'wow'):
                t = np.clip(edge/width, 0, 1)
                expected = np.rint(alpha*(t*t*(3-2*t)))
            else:
                expected = alpha
            assert np.all(actual <= alpha) and not actual[~valid].any()
            before = blend(base, z, alpha/65535., mode, .4)
            after = blend(base, z, actual/65535., mode, .4)
            assert np.all((before-base)*(after-base) >= -1.e-14)
            if key not in ('continuous', 'limb_aware', 'larson_sekanina'):
                control = blend(control, z, alpha/65535., mode, .4)
                stack = blend(stack, z, actual/65535., mode, .4)
            np.testing.assert_array_equal(actual, expected)
            changed = actual != alpha
            writer.writerow([key, np.count_nonzero(actual != alpha), np.count_nonzero(actual != expected),
                             p95(pairs(before-base)), p95(pairs(after-base)),
                             p95(abs(before-base)[onset]), p95(abs(after-base)[onset]),
                             np.max(abs(before-after)[d >= 64], initial=0.)*100,
                             p95(pairs(before-base, changed)), p95(pairs(after-base, changed))])
            if changed.any():
                Image.fromarray(quantize_u16(after[roi])).save(folder/f'{key}_protected.png')
                for row in measure(after, base, d, sector):
                    if report is None:
                        report = csv.DictWriter(sectors, fieldnames=['layer', *row])
                        report.writeheader()
                    report.writerow(dict(layer=key, **row))
        if report:
            for label, plane in [('stack', control), ('stack_protected', stack)]:
                for row in measure(plane, base, d, sector):
                    report.writerow(dict(layer=label, **row))
        Image.fromarray(quantize_u16(stack[roi])).save(folder/'stack_protected.png')


def onset_checks(folder):
    """Additional Gate L sensitivity check with the missing gap alone as the limit."""
    from types import SimpleNamespace
    from core.ael_inner import EclipseGeometry, gramophone, inner_limit
    with np.load(folder/'scene.npz') as data:
        a, d, axes, solar, base = [data[k] for k in ('a', 'd', 'axes', 'solar', 'base')]
    geometry = EclipseGeometry(a.shape, tuple(axes[:2]), axes[2], solar[2], d)
    sun = SimpleNamespace(shape=a.shape, sun_xy=solar[:2], sun_radius_px=solar[2])
    valid = np.isfinite(a)
    with (folder/'gates.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['layer', 'width', 'limit', 'median_error_px', 'sectors', 'rings_vs_control'])
        for key in ('nrgf', 'fnrgf', 'continuous', 'mgn', 'rhef', 'wow'):
            with np.load(folder/(key+'.npz')) as file:
                alpha, z, mode = file['alpha'], file['image']/65535., str(file['mode'])
            edge = edge_dist(alpha, axes, valid)
            for width in (0, 2, 2.5, 3, 4, 8, 16):
                m = alpha/65535.
                if width:
                    t = np.clip(edge/width, 0, 1)
                    m = np.rint(alpha*(t*t*(3-2*t)))/65535.
                result = inner_limit({key:(z, m)}, np.zeros_like(valid), geometry, valid=valid)['layers'][key]
                details = result['measure']
                ring = ''
                if width == 2.5:
                    ring = gramophone(blend(base, z, m, mode, .4), valid, sun, image=True,
                                      control=blend(base, z, alpha/65535., mode, .4))['verdict']
                writer.writerow([key, width, result['verdict'], details['d50_error_median_px'],
                                 details['sectors_judged'], ring])


def colour_checks(folder, data):
    """Measure changes under the original prominence layer on the same display base."""
    from core.colour import set_luminosity
    from core.prominences import composite_prominences, prominence_layer, prominence_settings
    a, p, _, rgb, _ = experiment(data)
    original = rgb.copy()
    display = psb_presentation_settings(a, p['valid_mask'], rgb=rgb, params=p)
    base, colour = psb_base(a, p, display, rgb)
    with np.load(folder/'continuous.npz') as layer:
        image, alpha = layer['image']/65535., layer['alpha']
    protected = protected_alpha(a, dict(p, limb_width_px=2.5), 'fnrgf', alpha, MemoryBudget())[:]
    pair = [set_luminosity(colour, blend(base, image, mask/65535., 'Multiply', .4))
            for mask in (alpha, protected)]
    with (folder/'colour.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['softness_px','overlap','opaque','max_channel_pp','max_red_minus_green_pp'])
        for softness in (0, 3, 10):
            settings = prominence_settings(rgb, p, edge_softness=softness)
            fg, mask = prominence_layer(rgb, p, settings)
            overlap = (alpha != protected) & (mask > 0)
            delta = np.subtract(*(composite_prominences(v, fg, mask) for v in pair))[overlap]*100
            opaque = mask[overlap] == 65535
            assert not delta[opaque].any()
            writer.writerow([softness, len(delta), opaque.sum(), np.max(abs(delta), initial=0.),
                             np.max(abs(delta[:,0]-delta[:,1]), initial=0.)])
    np.testing.assert_array_equal(original, rgb)


def emission_checks(folder, data):
    """Run the unchanged AEL Gate L on actual layer coverages, before blending."""
    from core.ael_inner import inner_limit_between
    a, p, _, rgb, _ = experiment(data, protect=True)
    original = rgb.copy()
    limit = p['_inner_limit']
    limit.apply(a.copy(), p['valid_mask'].copy())
    results = {}
    for width in (0, 1, 2, 4, 8, 16):
        measurements = {}
        for key in ('nrgf', 'fnrgf', 'continuous', 'rhef', 'mgn', 'wow'):
            with np.load(folder/(key+'.npz')) as file:
                alpha, image = file['alpha'], file['image']
            name = 'fnrgf' if key == 'continuous' else key
            assert protected_alpha(a, dict(p, limb_width_px=width), name, alpha, MemoryBudget()) is alpha
            # Reproduce the rejected double fade on saved emission-protected planes.
            actual = alpha
            if width:
                t = np.clip(edge_dist(alpha, p['limb']['axes'], np.isfinite(a))/width, 0, 1)
                actual = np.rint(alpha*(t*t*(3-2*t))).astype(np.uint16)
            assert not actual[limit.crop][limit.zones.core].any()
            measurements[key] = limit.check(dict(image=image, alpha=actual))
        starts = [(k, v['measure']['d50_per_sector']) for k, v in measurements.items() if k != 'continuous']
        results[width] = dict(layers=measurements, between=inner_limit_between(starts))
    np.testing.assert_array_equal(original, rgb)
    (folder/'inner_limit.json').write_text(json.dumps(results, indent=2, allow_nan=False))


def controls(folder):
    """Test support exclusions on the same simulated moving RGB master."""
    data = synthetic('motion')
    a, p, base, rgb, axes = data
    for name, updates in [('guard', dict(statistics_guard_px=4)),
                          ('bright', dict(statistics_exclude_bright=True)),
                          ('emission_test', experiment(data, protect=True)[1])]:
        record(folder/name, name, (a, dict(p, **updates), base, rgb, axes))
    emission_checks(folder/"emission_test", data)
    colour_checks(folder/'motion', data)
    # Compare sampled distances with closest points on two known rotated ellipses.
    for scene in ('rays', 'ellipse'):
        with np.load(folder/scene/'scene.npz') as data:
            cx, cy, a, b, angle = data['axes']
            d = data['d']
        y, x = np.where((d >= 0) & (d <= 2.5))
        c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
        u, v = (x-cx)*c+(y-cy)*s, (y-cy)*c-(x-cx)*s
        t = np.arctan2(v/b, u/a)
        for _ in range(5):
            dx, dy = a*np.cos(t)-u, b*np.sin(t)-v
            t -= (dy*b*np.cos(t)-dx*a*np.sin(t))/(
                (a*np.sin(t))**2+(b*np.cos(t))**2-dx*a*np.cos(t)-dy*b*np.sin(t))
        error = d[y,x]-np.hypot(a*np.cos(t)-u, b*np.sin(t)-v)
        print(scene, 'sampled error px RMS and maximum', rms(error), max(abs(error)))
    # Compare an implicit-gradient estimate against known normal offsets.
    t = np.linspace(0, 2*np.pi, 721)
    for a, b in [(70, 56), (271.92, 265.70), (447.83, 447.72)]:
        u, v = np.cos(t)/a, np.sin(t)/b
        for offset in (.25, .75, 4, 8, 16, 64):
            x = a*np.cos(t)+offset*u/np.hypot(u, v)
            y = b*np.sin(t)+offset*v/np.hypot(u, v)
            rho = np.hypot(x/a, y/b)
            estimate = (rho-1)*rho/np.hypot(x/a**2, y/b**2)
            print('ellipse', a, b, offset, np.max(abs(estimate-offset)))


def gallery(folder):
    """Fixed transfer and nearest-neighbour zoom. Keep stack pixels on the user's machine."""
    body = ['<meta charset=utf-8><title>L7 · Native limb samples</title>',
            '<style>body{background:#242629;color:#eee;font:15px system-ui;margin:28px}'
            'figure{display:inline-grid;margin:6px}img{image-rendering:pixelated}'
            'figcaption{padding:5px 0}a{color:#80cdff}nav{position:sticky;top:0;background:#242629;padding:10px 0}'
            'section{display:flex;overflow:auto}select{font:inherit}</style>',
            '<h1>Lunar limb · east</h1>Each crop starts 45 px inside the fitted minor radius and 90 px '
            'above the gap centre. Fixed 0–1. Missing pixels are black. Each layer uses 40% opacity.'
            '<p>Compare the edge and the adjacent rays. A bright strip can remain when an annulus has no '
            'usable samples. Only changed layers and the combined stack appear side by side.</p>',
            '<nav>Zoom <select onchange="document.querySelectorAll(\'img\').forEach(i=>i.width=i.naturalWidth*this.value)">'
            '<option value=1>100%</option><option value=2>200%</option><option value=4>400%</option></select>']
    scenes = sorted((p for p in folder.iterdir() if (p/'base.png').exists()),
                    key=lambda p: (not p.name.endswith('_gap'), not (p/'verification.csv').exists(), p.name))
    body.extend(f' · <a href="#{p.name}">{p.name}</a>' for p in scenes)
    body.append('</nav>')
    body.extend(f'<a href="{p.name}">{p.name}</a> ' for p in sorted(folder.glob('pairs*.csv')))

    def figure(path, label):
        src = path.relative_to(folder).as_posix()
        return f'<figure><img alt="{label}" src="{src}"><figcaption>{label}</figcaption></figure>'

    for scene in scenes:
        label = scene.name.replace('_gap', ' · observed contour')
        body.append(f'<h2 id="{scene.name}">{label}</h2>')
        body.extend(f'<a href="{scene.name}/{p.name}">{p.name}</a> ' for p in sorted(scene.glob('*.csv')))
        for key in ('nrgf','fnrgf','continuous','mgn','rhef','wow','stack'):
            target = scene/f'{key}_protected.png'
            if not target.exists():
                continue
            body.append(f'<h3>{key}</h3><section>')
            body.append(figure(scene/'base.png', 'Base'))
            if scene.name.endswith('_gap'):
                old = folder/scene.name.removesuffix('_gap')/f'{key}.png'
                body.append(figure(old, 'Reference circle'))
            body.append(figure(scene/f'{key}.png', 'Contour · 0 px'))
            body.append(figure(target, 'Contour · 2.5 px'))
            body.append('</section>')
        body.append('<details><summary>All layers and experiments · ramp samples use the rejected 8 px width</summary>')
        for path in sorted(scene.glob('*.png')):
            body.append(figure(path, path.stem))
        body.append('</details>')
    (folder/'index.html').write_text('\n'.join(body), encoding='utf-8')


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('masters', type=Path, nargs='*')
    parser.add_argument('--synthetic', action='store_true')
    parser.add_argument('--experiment', action='store_true')
    args = parser.parse_args()
    args.folder.mkdir(parents=True)
    if args.synthetic:
        for scene in ('flat', 'gradient', 'rays', 'false', 'noise1', 'noise2', 'ellipse', 'motion', 'partial'):
            print(scene, flush=True)
            record(args.folder/scene, scene, synthetic(scene), extended=scene == 'rays')
        paired(args.folder)
        if args.experiment:
            paired(args.folder, 2)
            paired(args.folder, 2.5)
            controls(args.folder)
            for scene in ('rays', 'motion', 'partial'):
                verify_transition(args.folder/scene)
                onset_checks(args.folder/scene)
            sweep(args.folder/'rays')
    for i, path in enumerate(args.masters, 1):
        scene = f'real{i}'
        data = master(path)
        record(args.folder/scene, scene, data, extended=i == 1)
        if args.experiment:
            record(args.folder/(scene+'_gap'), scene+'_gap', experiment(data), extended=True)
            verify_transition(args.folder/(scene+'_gap'))
            colour_checks(args.folder/(scene+'_gap'), data)
            onset_checks(args.folder/(scene+'_gap'))
            sweep(args.folder/(scene+'_gap'))
            if i == 1:
                record(args.folder/'emission', 'emission', experiment(data, protect=True))
                emission_checks(args.folder/'emission', data)

    gallery(args.folder)


if __name__ == '__main__':
    run()
