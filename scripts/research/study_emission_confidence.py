"""L7.24 isolated native-crop trials. Run in a separate process with PYTHONPATH=."""
import argparse
from contextlib import contextmanager
from threading import Lock
from unittest.mock import patch

import numpy as np
from scipy.ndimage import distance_transform_edt

from core import radial_continuous as ranks
from core.linear_export import split_source_channels
from core.prominences import prominence_settings, prominence_layer
from scripts.research.study_elliptical_limb import MASTERS, ROOT, real, operators, path, save, table, rms, synthetic
from scripts.research.study_radial_stability import RECIPES, scene, layer, masks, render, edges, blend
from scripts.research.study_registration import frames, sample


OUT = ROOT/'l724'


def replay(key):
    """Use the archived registered linear samples and positive contributions only."""
    a, p, _, rgb = real(key)
    folder = ROOT/'l714'/key
    with np.load(folder/'maps.npz') as data:
        swept = data['swept']
        np.testing.assert_array_equal(data['coverage'] & ~swept, p['statistics_mask'])
        expected = data['effective']
        counts = data['counts'][swept]
    n = np.zeros(a.shape, 'u2')
    total, squares = np.zeros((2, *a.shape))
    short = np.zeros((2, *a.shape, 4))
    numerator = np.zeros(rgb.shape, float)
    for i, row in frames(folder).items():
        frame = sample(folder, i)
        w = frame['w'].astype(float)
        assert np.isfinite(frame['matrix']).all() and not (frame['sat'] & (w > 0)).any()
        n += w > 0
        total += w
        squares += w*w
        term = w[..., None]*np.where(w[..., None] > 0, frame['rgb'], 0)
        numerator += term
        if float(row['exposure']) <= .004:
            group = short[int(row['half'])]
            group[..., :3] += term
            group[..., 3] += w
    valid = total > 0
    np.testing.assert_array_equal(valid, np.isfinite(a))
    np.testing.assert_array_equal(n[swept], counts)
    diff = abs(numerator[valid]/total[valid, None]-rgb[valid])
    np.testing.assert_allclose(numerator[valid]/total[valid, None], rgb[valid], atol=.005, rtol=2e-6)
    eff = np.divide(total**2, squares, out=np.zeros_like(total), where=valid)
    np.testing.assert_allclose(eff[valid], expected[valid], rtol=2e-6)
    halves = np.divide(short[..., :3], short[..., 3:], out=np.full(short[..., :3].shape, np.nan),
                       where=short[..., 3:] > 0)
    print(key, 'observed', valid.sum(), 'p99 error', np.percentile(diff, 99),
          'both short halves', np.isfinite(halves[..., 0]).all(0).sum())
    np.savez(OUT/key/'replay.npz', counts=n, effective=eff.astype('f4'), halves=halves.astype('f4'))


def emission(rgb, p):
    """Unfeathered red excess in lunar coordinates, a proxy for emission only."""
    st = prominence_settings(rgb, p, natural=True, edge_softness=0.)
    return prominence_layer(rgb, p, st, masked_only=True)[1].astype('f4')/65535.


def confidence(rgb, p, effective=None, halves=None):
    observed = np.isfinite(rgb).all(2)
    eligible = observed & p['statistics_mask']
    red = emission(rgb, p)
    reliability = np.full(red.shape, np.nan, 'f4')
    if effective is not None:
        if effective.shape != red.shape or not np.isfinite(effective).all() or (effective < 0).any():
            raise ValueError('Invalid effective sample size')
        reliability[observed] = np.minimum(1, effective[observed]/4)
    witness = np.full_like(red, np.nan)
    if halves is not None:
        if halves.shape != (2, *rgb.shape):
            raise ValueError('Expected two registered RGB halves')
        known = observed & np.isfinite(halves).all(axis=(0, 3))
        votes = np.minimum(emission(halves[0], p), emission(halves[1], p))
        witness[known] = votes[known]
    confirmed = np.minimum(red, np.nan_to_num(witness))
    # Unknown shutter agreement abstains. Unknown sample count preserves existing weights.
    corona = eligible * (1-confirmed) * np.nan_to_num(reliability, nan=1.)
    return dict(missing=~observed, eligible=eligible, red=red, witness=witness,
                confirmed=confirmed, reliability=reliability, corona=corona)


def maps(key, rgb, p):
    if key in ('A', 'J'):
        with np.load(OUT/key/'replay.npz') as data:
            result = confidence(rgb, p, data['effective'], data['halves'])
    else:
        result = confidence(rgb, p)
        with np.load(OUT/key/'history.npz') as data:
            q = np.minimum(data['counts']/4, 1)*np.minimum(data['diversity']/2, 1)
            swept = data['swept']
            assert not (swept & result['eligible']).any()
            result['reliability'][swept] = q
    return result


def weighted_table(values, weight, grid):
    """Weighted sample centers in log intensity. One equal mass per usable sample for the null."""
    if not np.isfinite(weight).all() or (weight < 0).any() or weight.max() <= 0:
        raise ValueError('Need positive finite mass')
    ids = np.flatnonzero(weight > 0)
    ids = ids[np.argsort(values[ids])]
    w = weight[ids].astype(float)/weight.max()
    centers = w.cumsum()-.5*w
    return np.interp(.5+grid*(w.sum()-1), centers, values[ids])


def weighted_layer(a, p, weight, robust=False, *, proxy=None, overlap=False):
    with rank_trial(a, lambda idx: weight.flat[idx], robust, proxy, overlap):
        return layer(a, p, 'rhef')


@contextmanager
def rank_trial(a, weights_at, robust=False, proxy=None, overlap=False):
    """Replace only RHEF quantiles in this standalone trial, keeping observed output targets."""
    from core.cancellation import check_cancelled
    groups, evaluate = ranks.radial_groups, ranks._reference_ranks
    updates = {}
    lock = Lock()
    new = None

    def capture(*args, **kwargs):
        counts, cuts, ids = groups(*args, **kwargs)
        for k in np.flatnonzero(counts >= 12):
            idx = ids[cuts[k]:cuts[k+1]]
            check_cancelled()
            w = weights_at(idx)
            if np.all(w == 1):
                continue
            z = np.log(a.flat[idx].astype(np.float32, copy=False))
            if robust:
                median = np.median(z)
                mad = 1.4826*np.median(abs(z-median))
                w = 1-(1-w)*np.clip((z-median)/max(1e-6, mad)-2, 0, 1)
            if np.sum(w)**2 >= 12*np.dot(w, w) and w.max() > 0:
                updates[k] = (z, w, idx)
        return counts, cuts, ids

    def lookup(q, *args):
        nonlocal new
        with lock:
            if new is None:
                new = q.copy()
                grid = np.linspace(0, 1, q.shape[1])
                for k, (z, w, idx) in updates.items():
                    np.testing.assert_array_equal(q[k], np.quantile(z, grid).astype(q.dtype))
                    if proxy is not None:
                        measured = a.flat[idx]*w+proxy.flat[idx]*(1-w)
                        new[k] = np.quantile(np.log(measured), grid)
                    elif overlap:
                        near = np.arange(max(0, k-3), min(len(q), k+4))
                        near = near[np.any(q[near] != 0, axis=1)]
                        if k in near and np.all(np.diff(near) == 1):
                            strength = min(1., (1-w).mean()/.01)
                            smooth = np.average(q[near], axis=0, weights=np.exp(-.5*((near-k)/1.5)**2))
                            new[k] = q[k]+strength*(smooth-q[k])
                    else:
                        new[k] = weighted_table(z, w, grid)
        return evaluate(new, *args)

    with (patch.object(ranks, 'radial_groups', capture),
          patch.object(ranks, '_reference_ranks', lookup)):
        yield


def trials(a, p, m, family, rgb):
    yield 'current', layer(a, p, family)
    for name in ('red', 'confirmed'):
        selected = m[name]
        use = m['eligible'] & (selected < .5)
        yield name+'-cut', layer(a, dict(p, statistics_mask=use), family)
        if family == 'rhef':
            yield name, weighted_layer(a, p, 1-selected)
            yield name+'-tail', weighted_layer(a, p, 1-selected, True)
    if family == 'rhef':
        yield 'green', weighted_layer(a, p, 1-m['confirmed'], proxy=np.maximum(rgb[..., 1], 1e-12))
        yield 'half', weighted_layer(a, p, 1-.5*m['confirmed'])
        yield 'overlap', weighted_layer(a, p, 1-m['confirmed'], overlap=True)
        yield 'joint', weighted_layer(a, p, m['corona'])
        yield 'count', weighted_layer(a, p, np.nan_to_num(m['reliability'], nan=1.))


def combined(a, p, m):
    """Follow-up only. Apply two distinct rank estimates to the same target domain."""
    use = m['eligible'] & (m['confirmed'] < .5)
    fourier = layer(a, dict(p, statistics_mask=use), 'fnrgf')
    weight = 1-m['confirmed']
    weighted = weighted_layer(a, p, weight)
    overlap = weighted_layer(a, p, weight, overlap=True)
    for plane in (1, 2):
        np.testing.assert_array_equal(weighted[plane], overlap[plane])
    code = np.rint(.5*weighted[0]+.5*overlap[0]).astype('u2')
    return [('fnrgf', fourier), ('rhef', (code, *weighted[1:]))]


def radial(key):
    a, p, base, rgb = scene(key)
    m = maps(key, rgb, p)
    folder = OUT/key
    np.savez_compressed(folder/'confidence.npz', **m)
    uv = path(a, p)
    mid = uv[0].shape[1]//2
    save(folder/'map.png', np.vstack([np.nan_to_num(v[uv], nan=.35) for v in m.values()]))
    print(key, {k: (np.isfinite(v).sum().item(), (v > 0).sum().item(),
                   ((v > 0) & m['eligible']).sum().item()) for k, v in m.items()})
    d = distance_transform_edt(np.isfinite(a))
    i, j = edges((d > 0) & (d < 32))
    u, v = edges((d >= 32) & (d < 128))
    weights = masks(p, a.shape)
    rows = []
    for family in ('rhef', 'fnrgf', 'nrgf'):
        fixed = 'fnrgf' if family == 'rhef' else 'rhef'
        other = layer(a, p, fixed)
        strips = []
        for method, active in trials(a, p, m, family, rgb):
            if method == 'current':
                original = active[1]
            for recipe in RECIPES:
                stack = [('fnrgf', other), ('rhef', active)] if fixed == 'fnrgf' else [
                    ('fnrgf', active), ('rhef', other)]
                z = render(base, stack, weights, recipe)
                ribbon = z[uv][35:67][::-1]
                steps = np.diff(ribbon[7:28, mid+58:mid+230].mean(1))
                sectors = np.stack([s.mean(1) for s in np.array_split(ribbon[4:], 12, axis=1)])
                change = z-base
                rows.append(dict(family=family, method=method, recipe=recipe, step=steps[9],
                                 peak=abs(steps).max(), worst=abs(np.diff(sectors)).max(),
                                 inner=np.percentile(abs(z.flat[i]-z.flat[j]), 99),
                                 outer=rms(change.flat[u]-change.flat[v]),
                                 clip=((z.flat[i]>=1) | (z.flat[i]<=0)).sum(),
                                 alpha=(active[1] != original).sum()))
                if recipe == 'smooth':
                    if method == 'current':
                        initial = ribbon.copy()
                    strips.append(np.vstack([ribbon, .5+6*(ribbon-initial)])[:, mid-50:mid+390])
        save(folder/(family+'.png'), np.vstack(strips))
    table(folder/'radial.csv', rows)


def paired(key):
    """Estimate emission separately on disjoint shutter halves. No label from the opposite half."""
    a, p, base, _ = scene(key)
    rgb = [np.load(ROOT/'l714'/key/(side+'.npy')) for side in ('left', 'right')]
    short = np.load(OUT/key/'replay.npz')['halves']
    weights = masks(p, a.shape)
    d = distance_transform_edt(np.isfinite(a))
    common = np.isfinite(rgb).all(axis=(0, 3)) & (d > 0) & (d < 32)
    rows = []
    changes = {}
    for h, image in enumerate(rgb):
        source = split_source_channels(image)[0]
        q = dict(p, valid_mask=np.isfinite(source))
        m = confidence(image, q)
        # One short coadd per half, abstaining where it has no samples.
        m['confirmed'] = np.minimum(m['red'], emission(short[h], q))
        fixed = {name: layer(source, q, name) for name in ('fnrgf', 'rhef')}
        for family in ('rhef', 'fnrgf', 'nrgf'):
            for method, result in trials(source, q, m, family, image):
                if method in ('joint', 'count'):
                    continue
                stack = [('fnrgf', fixed['fnrgf']), ('rhef', result)] if family == 'rhef' else [
                    ('fnrgf', result), ('rhef', fixed['rhef'])]
                for recipe in RECIPES:
                    val = render(base, stack, weights, recipe)[common]
                    key0 = family, method, recipe
                    if h == 0:
                        changes[key0] = val
                    else:
                        delta = changes.pop(key0)-val
                        rows.append(dict(family=family, method=method, recipe=recipe,
                                         rms=rms(delta), p99=np.percentile(abs(delta), 99)))
    assert not changes
    table(OUT/key/'paired.csv', rows)


def others(key):
    """Audit the existing support contract for each filter and variant on a native RGB crop."""
    a, p, b, rgb = real(key)
    m = maps(key, rgb, p)
    d = distance_transform_edt(np.isfinite(a))
    i, j = edges((d > 0) & (d < 32))
    u, v = edges((d >= 32) & (d < 128))
    rows = []
    for name in ('confirmed', 'red'):
        use = m['eligible'] & (m[name] < .5)
        if not (use != m['eligible']).any() and name == 'confirmed':
            continue
        for label, code, alpha, soft, mode in operators(a, dict(p, statistics_mask=use)):
            ref = next(operators(a, p, [label]))
            assert ref[0] == label
            for recipe, before, after in (('off', ref[2], alpha), ('transition', ref[3], soft)):
                z = blend(b, code/65535., after/65535., mode, .4)
                old = blend(b, ref[1]/65535., before/65535., mode, .4)
                diff = z-old
                rows.append(dict(layer=label, method=name, recipe=recipe,
                                 alpha=(before != after).sum(), new=((before == 0) & (after > 0)).sum(),
                                 peak=abs(diff).max(), p99=np.percentile(abs(diff.flat[i]), 99),
                                 clip=((z.flat[i]>=1) & (old.flat[i]<1)).sum(),
                                 step=np.percentile(abs(z.flat[i]-z.flat[j]),99),
                                 prior=np.percentile(abs(old.flat[i]-old.flat[j]),99),
                                 outer=rms(z.flat[u]-z.flat[v]), baseline=rms(old.flat[u]-old.flat[v])))
    table(OUT/key/'others.csv', rows)


def truth():
    """Compare with the same occulted sky before adding a measured-color contaminant."""
    rows = []
    for case in ('flat', 'radial', 'circle', 'tilted', 'shift', 'moving', 'irregular', 'colored', 'warm', 'weak'):
        for seed in (0, 724, 725):
            sky, p, hole = synthetic(case, seed)
            d = distance_transform_edt(~hole)
            y, x = np.indices(sky.shape)
            theta = np.arctan2(y-175.5, x-175.5)
            safe = d > 5+4*np.sin(3*theta)
            p.update(statistics_mask=safe, fnrgf_mode='continuous', fnrgf_nbins=26,
                     normalization_mode='compatible', rhef_mode='continuous', rhef_bin_px=2.)
            rgb = np.repeat(sky[..., None], 3, axis=2)
            rgb[hole] = np.nan
            knot = np.maximum(0., 1-((x-91)/9)**2-((y-176)/14)**2)
            if case == 'flat':
                knot.fill(0.)
            original = split_source_channels(rgb)[0]
            if case == 'warm':
                rgb[..., 0] *= 1.09
            else:
                rgb[..., 0] += (.22 if case == 'weak' else 3.)*knot
                rgb[..., 1] += (.01 if case == 'weak' else .15)*knot
            source = split_source_channels(rgb)[0]
            if case in ('colored', 'warm'):
                # A stable red coronal feature with identical RGB evidence must be retained.
                original = source
                knot.fill(0.)
            witnesses = np.stack([rgb, rgb])
            if seed:
                witnesses += np.random.default_rng(seed+80).normal(0, .003, witnesses.shape)
            m = confidence(rgb, p, np.full(sky.shape, 4.), witnesses)
            weights = masks(p, sky.shape)
            i, j = edges((d>0) & (d<32) & (knot == 0))
            for family in ('rhef', 'fnrgf', 'nrgf', 'stack'):
                if family == 'stack':
                    ideal = [(f, layer(original, p, f)) for f in ('fnrgf', 'rhef')]
                    current = [(f, layer(source, p, f)) for f in ('fnrgf', 'rhef')]
                    options = [('current', current), ('mixed', combined(source, p, m))]
                else:
                    name = 'fnrgf' if family == 'nrgf' else family
                    ideal = [(name, layer(original, p, family))]
                    options = ((label, [(name, z)]) for label, z in trials(source, p, m, family, rgb))
                for method, result in options:
                    for recipe in RECIPES:
                        z = render(sky, result, weights, recipe)
                        expected = render(sky, ideal, weights, recipe)
                        if case == 'flat':
                            np.testing.assert_array_equal(z, expected)
                        grad = z.flat[i]-z.flat[j]
                        ref = expected.flat[i]-expected.flat[j]
                        strong = abs(ref) > .005
                        rows.append(dict(case=case, seed=seed, family=family, method=method, recipe=recipe,
                                         error=rms((z-expected).flat[i]), gradient=rms(grad-ref),
                                         halo=np.percentile(abs((z-expected).flat[i]), 99),
                                         polarity=(ref[strong]*grad[strong]>0).mean() if strong.any() else 1.,
                                         clip=(z.flat[i]>=1).sum(), alpha=sum((x[1][1]!=y[1][1]).sum() for x, y in zip(result, ideal))))
    table(OUT/'truth.csv', rows)


def proof(key):
    """Trace the same native coordinates through the base, grade, black overlay and foreground."""
    from core.presentation import psb_base, psb_presentation_settings, quantize_u16
    from core.presentation_edges import black_edge_alpha, finish_presentation
    from core.background import sample_grid
    from core.colour import set_luminosity
    from core.prominences import composite_prominences
    from core.warmth import blend_warmth, colour_layers
    from scripts.research.study_prominences import Y

    a, p, _, rgb = scene(key)
    valid = np.isfinite(a)
    circle = p['sx'], p['sy'], p['sr']
    bg = dict(geometry=circle, radius=1.2, grid=15, points=sample_grid(a.shape, circle, 1.2, 15))
    stack = [(name, layer(a, p, name)) for name in ('fnrgf', 'rhef')]
    weights = masks(p, a.shape)
    edge = black_edge_alpha(a, geometry=p)
    settings = prominence_settings(rgb, p, 0, .65, natural=True, fine_tones=True)
    red, mask = prominence_layer(rgb, p, settings, masked_only=True)
    d = distance_transform_edt(valid)
    i, j = edges((d>0) & (d<32))
    l, h = edges((d>32) & (d<128))
    affected = np.logical_or.reduce([z[1] != z[2] for _, z in stack])
    switch = affected.flat[i] ^ affected.flat[j]
    b, color = psb_base(a, p, psb_presentation_settings(a, valid, rgb=rgb, params=p), rgb)
    m = maps(key, rgb, p)
    uv = path(a, p)
    panels, rows = [], []
    folder = OUT/key

    def inspect(name, image):
        lum = image @ Y
        steps = abs(lum.flat[i]-lum.flat[j])
        rows.append(dict(name=name, inner=np.percentile(steps, 99), switch=np.percentile(steps[switch], 99),
                         outer=rms(lum.flat[l]-lum.flat[h]), clip=(image>=1).sum(),
                         selected=(image[mask>0]>=1).sum(), chroma=np.mean(np.ptp(image[d==3], axis=1))))

    def finish(name, view):
        image = composite_prominences(finish_presentation(view, edge), red, mask)
        assert not image[~valid].any()
        np.testing.assert_array_equal(image[mask==65535], red[mask==65535].astype('f4')/65535.)
        inspect(name, image)
        save(folder/(name+'.png'), image)
        panels.append(image[uv])
        return image

    inspect('input-base', set_luminosity(color, b))
    finish('base', set_luminosity(color, b))
    for recipe in RECIPES:
        view = set_luminosity(color, render(b, stack, weights, recipe))
        finish(recipe, view)
    for name in ('confirmed', 'overlap'):
        trial = weighted_layer(a, p, 1-m['confirmed'], overlap=name=='overlap')
        new = render(b, [stack[0], ('rhef', trial)], weights, 'smooth')
        finish(name, set_luminosity(color, new))
    mix = render(b, combined(a, p, m), weights, 'smooth')
    finish('combined', set_luminosity(color, mix))
    for name, temperatures in [('neutral', (0., 0.)), ('amber', (.2, .7))]:
        grade = dict(corona_temperature=temperatures[0], sky_temperature=temperatures[1], sky_level=1.)
        s, c = colour_layers(view, neutral_grade=grade, background=bg, grade_rgb=rgb, valid=valid)
        sky = blend_warmth(view, s[1], s[0])
        inspect(name+'-sky', sky)
        initial = blend_warmth(sky, c[1], c[0])
        inspect(name+'-graded', initial)
        baseline = finish(name, initial)
        plane, alpha = c[1]
        z = sky+2*plane.astype(float)/65535.-1
        for mode in ('ratio', 'channel'):
            value = z.max(2, keepdims=True) if mode=='ratio' else z
            over = np.maximum(0, value-.95)
            scale = (.95+.05*over/(.05+over))/np.maximum(value, 1e-8)
            mapped = np.where(value>.95, z*scale, z)
            trial = np.where(mapped!=z, quantize_u16(.5+.5*(mapped-sky)), plane)
            result = finish(name+'-'+mode, blend_warmth(sky, (trial, alpha), c[0]))
            delta = result-baseline
            print(key, name, mode, 'RGB extremes', delta.min(), delta.max(),
                  'luma', (delta@Y).min(), (delta@Y).max())
            if name=='neutral':
                save(folder/(mode+'-delta.png'), .5+5*delta)
    table(folder/'grade.csv', rows)
    save(folder/'proof.png', np.vstack(panels))


def verify_source(key, settings):
    from core.coverage_inspector import read_history
    from core.source_crop import SourceCrop
    from gui.background_tasks import decode_source
    import json

    src = decode_source(settings)
    x, y, _ = src.metadata['sun']
    a, p, _, rgb = real(key)
    h = len(a)//2
    crop = SourceCrop(round(x)-h, round(y)-h, h*2, h*2, *src.mono.shape[::-1])
    history = read_history(src, crop)
    np.testing.assert_array_equal(crop.rect.cut(src.rgb), rgb)
    np.testing.assert_array_equal(crop.rect.cut(src.mono), a)
    if history.swept is None or history.counts is None or history.diversity is None:
        raise ValueError('Study requires verified sparse contribution history')
    np.testing.assert_array_equal(history.coverage & ~history.swept, p['statistics_mask'])
    if key in ('A', 'J'):
        with (ROOT/'l714'/key/'replay.json').open() as stream:
            assert src.metadata['sha256'] == json.load(stream)['master']
    print(key, src.metadata['sha256'], len(history.frames), history.mode,
          'swept', history.swept.sum(), 'track span', np.ptp(list(history.track.values()), axis=0))
    np.savez(OUT/key/'history.npz', swept=history.swept, counts=history.counts, diversity=history.diversity)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('verify', 'replay', 'radial', 'paired', 'truth', 'others', 'proof'))
    parser.add_argument('key', nargs='?', choices=MASTERS)
    parser.add_argument('settings', nargs='?')
    args = parser.parse_args()
    if (args.stage == 'truth') != (args.key is None):
        parser.error('Provide a camera key for every stage except truth')
    if (args.stage == 'verify') != bool(args.settings):
        parser.error('Only verify takes a required CoronaHDR settings file')
    if args.stage in ('replay', 'paired') and args.key not in ('A', 'J'):
        parser.error('Independent samples only exist for A and J')
    (OUT/(args.key or '')).mkdir(parents=True, exist_ok=True)
    if args.stage == 'truth':
        truth()
    elif args.stage == 'verify':
        verify_source(args.key, args.settings)
    else:
        stages = dict(replay=replay, radial=radial, paired=paired, others=others, proof=proof)
        stages[args.stage](args.key)
