"""L7.12. Compare emission exclusions with L7.11 on verified native exposure replays."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.inner_limit import InnerLimit
from core.ael_inner import inner_limit
from scripts.research.study_limb_reliability import (
    blend, confidence, experiment, geometry, jumps, lunar_grid, master, moving_fixture,
    predictor, rms, sha, synthetic, table,
)

LAYERS = ('nrgf', 'fnrgf', 'continuous', 'rhef')


def solar_fits(arcs, track, origin):
    """Transfer Sun-minus-Moon offsets onto the registered lunar track in native pixels."""
    elapsed = track['time']
    centers = np.column_stack((track['x'], track['y']))
    # shortcut: neglect frame rotations here, apply saved matrices for larger offsets or rotations.
    if not all(np.isfinite(arcs[key]).all() for key in ('seconds', 'level', 'dx', 'dy', 'radius')):
        raise ValueError('Nonfinite partial-phase measurement')
    for level in np.unique(arcs['level']):
        for window in (600, None):
            rows = arcs[arcs['level'] == level]
            if window:
                rows = rows[np.abs(rows['seconds']-origin) <= window]
            t = rows['seconds']-origin
            if len(np.unique(t)) < 5 or t.min() >= elapsed.min() or t.max() <= elapsed.max():
                raise ValueError('Need distinct partial phases bracketing the track')
            offsets = np.column_stack((rows['dx'], rows['dy']))
            for degree in (1, 2):
                fit = np.polynomial.polynomial.polyfit(t, offsets, degree)
                predicted = np.polynomial.polynomial.polyval(t, fit).T
                points = centers+np.polynomial.polynomial.polyval(elapsed, fit).T
                sx, sy = center = np.median(points, axis=0)
                yield dict(level=level, window=window, degree=degree, n=len(rows),
                           sx=sx, sy=sy, sr=np.median(rows['radius']),
                           residual=rms(np.linalg.norm(offsets-predicted, axis=1)),
                           scatter=rms(np.linalg.norm(points-center, axis=1)))


def classify(rgb, p):
    limit = InnerLimit(rgb, p['limb'], p['sr'])
    limit.apply(np.zeros(rgb.shape[:2], np.float32), np.isfinite(rgb).all(axis=2))
    emission = np.zeros(rgb.shape[:2], bool)
    emission[limit.crop] = np.isin(limit.zones.classes, (3, 4))
    return limit, emission


def policies(p, extended, maps, limit, emission):
    strict = maps['coverage'] & ~maps['swept']
    soft = confidence(maps)
    protected = dict(inner_limit=limit.signature, _inner_limit=limit)
    yield 'current', p, strict
    yield 'soft', extended, soft
    yield 'stats', extended, np.where(emission, 0., soft)
    yield 'protect', dict(p, **protected), strict
    yield 'protect_soft', dict(extended, **protected), soft


def render(a, p, layer, support, base):
    valid = np.isfinite(a)
    image, alpha, mode = predictor(a, dict(p, valid_mask=valid), layer, support)
    if alpha[~valid].any():
        raise ValueError('Predicted into missing data')
    return blend(base, image, alpha, mode, .4), image, alpha


def pp(values):
    return 100*rms(values) if values.size else None


def compare(pair, common, emission, results):
    """The same shared and added targets for every candidate, even if a layer drops out."""
    baseline = results['current'][1]
    soft = results['soft'][1]
    for region, selected in [('shared', baseline & soft), ('added', ~baseline & soft)]:
        for label, mask in [('emission', emission), ('other', ~emission)]:
            use = selected & mask
            for rule, (diff, active, asymmetric) in results.items():
                yield dict(pair=pair, region=region, category=label, rule=rule,
                           pixels=int(use.sum()), active=int(active[use].sum()),
                           asymmetric=int(asymmetric[use].sum()), rms_pp=pp(diff[use]),
                           active_pp=pp(diff[use & active]), all_pp=pp(diff[common]))


def evaluate(folder, path, replay, solar=None):
    a, p, base, rgb, axes = experiment(master(path))
    with np.load(replay/'maps.npz') as data:
        maps = dict(data)
    digest = sha(path.with_name(next(iter(json.loads(path.read_text())['filter_data']))))
    if (digest != maps['digest'] or digest != json.loads((replay/'replay.json').read_text())['master']
            or 'effective' not in maps):
        raise ValueError('Require matching retained weights and master replay')
    np.testing.assert_array_equal(p['statistics_mask'], maps['coverage'] & ~maps['swept'])
    folder.mkdir()
    if solar:
        arcs, origin = solar
        fits = list(solar_fits(np.genfromtxt(arcs, names=True, delimiter=','),
                               np.genfromtxt(replay/'frames.csv', names=True, delimiter=','), origin))
        table(folder/'solar.csv', fits)
        choice = next((f for f in fits if f['level'] == .5 and f['window'] and f['degree'] == 1), None)
        if choice is None:
            raise ValueError('Missing half-peak partial measurements')
        p = dict(p, **{key:choice[key] for key in ('sx', 'sy', 'sr')})
        print('Partial phase estimate', choice, flush=True)
    d, sector = geometry(a, axes)
    band = np.isfinite(a) & (d < 16)
    extended = lunar_grid(p, a)
    limit, emission = classify(rgb, p)
    print(folder, 'emission', emission.sum(), limit.zones.info['warnings'], flush=True)
    samples = {}
    diagnostics = []
    for label in ('left', 'right', 'short', 'long'):
        source = np.load(replay/(label+'.npy'))
        if source.shape != rgb.shape:
            raise ValueError('Mismatched replay geometry')
        mono = (source @ [.299, .587, .114]).astype('f4')
        sub, detected = classify(source, p)
        samples[label] = mono, {k:(q, w) for k, q, w in policies(p, extended, maps, sub, detected)}
        seen = band & np.isfinite(mono)
        diagnostics.append(dict(label=label, pixels=seen.sum(), emission=detected[seen].sum(),
                                master=emission[seen].sum(), overlap=(emission & detected & seen).sum(),
                                warnings=' | '.join(sub.zones.info['warnings'])))
    table(folder/'detection.csv', diagnostics)
    rows, repeats, panels = [], [], []
    for layer in LAYERS:
        tiles = []
        for rule, params, support in policies(p, extended, maps, limit, emission):
            out, image, alpha = render(a, params, layer, support, base)
            effect = out-base
            sl = limit.crop
            gate = inner_limit({layer:(image[sl], alpha[sl])}, limit.zones.core, limit.geometry,
                               valid=limit.zones.seen)['layers'][layer]
            sector_jumps = [jumps(effect, band & (sector == i)) for i in range(8)]
            rows.append(dict(layer=layer, rule=rule, p99=jumps(effect, band), worst=max(sector_jumps),
                             mean=100*effect[band].mean(), off=np.sum(band & (alpha == 0)),
                             clip=np.sum(band & ((out <= 0) | (out >= 1))),
                             emission_pp=pp(effect[band & emission]), gate=gate['verdict'],
                             flags=' | '.join(gate['failures']+gate['warnings']),
                             **{f's{i}':v for i, v in enumerate(sector_jumps)}))
            y = round(axes[1])
            for side in (-1, 1):
                x = round(axes[0]+side*axes[2])
                tiles.append(out[y-100:y+100, x-80:x+80])
        panels.append(np.hstack(tiles))
        for left, right in [('left', 'right'), ('short', 'long')]:
            u, v = samples[left], samples[right]
            common = band & np.isfinite(u[0]) & np.isfinite(v[0])
            results = {}
            for rule in u[1]:
                pair = [render(src, params[rule][0], layer, params[rule][1], base)
                        for src, params in (u, v)]
                (first, _, m), (second, _, n) = pair
                results[rule] = first-second, common & (m > 0) & (n > 0), (m > 0) != (n > 0)
            repeats.extend(dict(layer=layer, **row) for row in compare(left, common, emission, results))
            print(folder, layer, left, flush=True)
    table(folder/'filters.csv', rows)
    table(folder/'repeats.csv', repeats)
    Image.fromarray(np.rint(np.clip(np.vstack(panels), 0, 1)*65535).astype('uint16')).save(folder/'native.png')


def controls(folder):
    """Keep the same red injection in both sides of each detail, noise or hole comparison."""
    values, p, axes, maps = moving_fixture()
    original = synthetic('motion')[3]
    red = original-values['clean'][..., None]
    d, sector = geometry(values['clean'], axes)
    band = (d >= 0) & (d < 8)
    false_d, _ = geometry(values['hole'], axes)
    common = np.isfinite(values['hole']) & (false_d < 8)
    injected = (values['red']-values['clean'] > .01) & band
    signal = values['clean']-values['quiet']
    use = band & (np.abs(signal) > .001)
    extended = lunar_grid(p, values['clean'])
    outputs = {}
    for tag, light in values.items():
        rgb = original if tag == 'red' else np.repeat(light[..., None], 3, axis=2)
        if tag not in ('red', 'flat', 'clean'):
            rgb += red
        a = (rgb @ [.299, .587, .114]).astype('f4')
        limit, emission = classify(rgb, p)
        if tag == 'red':
            print('Injected', injected.sum(), 'detected', emission[injected].sum(),
                  'other detections', (emission & band & ~injected).sum())
        for rule, params, support in policies(p, extended, maps, limit, emission):
            for layer in LAYERS:
                out, _, _ = render(a, params, layer, support, np.nan_to_num(a).astype(float))
                outputs.setdefault((layer, rule), {})[tag] = out
    rows = []
    for (layer, rule), out in outputs.items():
        response = out['red']-out['quiet']
        same = signal*response > 0
        rows.append(dict(layer=layer, rule=rule, sign=100*same[use].mean(),
                         worst=100*min(same[use & (sector == i)].mean() for i in range(8)),
                         gain=rms(response[band])/rms(signal[band]),
                         noise=rms((out['noise1']-out['noise2'])[band]) /
                               rms((values['noise1']-values['noise2'])[band]),
                         false_pp=pp((out['hole']-out['red'])[common]),
                         red_sign=100*((out['red']-out['clean'])[injected] > 0).mean(),
                         flat_pp=pp((out['flat']-values['flat'])[band])))
    table(folder/'controls.csv', rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('settings', type=Path, nargs='?')
    parser.add_argument('replay', type=Path, nargs='?')
    parser.add_argument('--partial', type=Path)
    parser.add_argument('--origin', type=int, help='First frame time in local seconds since midnight')
    args = parser.parse_args()
    if bool(args.partial) != (args.origin is not None):
        parser.error('Supply --partial and --origin together')
    if not args.settings and not args.partial:
        args.output.mkdir()
        controls(args.output)
        return
    if not args.replay:
        parser.error('Supply both settings and replay directory')
    evaluate(args.output, args.settings, args.replay, (args.partial, args.origin) if args.partial else None)


if __name__ == '__main__':
    main()
