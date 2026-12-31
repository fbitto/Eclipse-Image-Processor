"""L7.11 offline validation. Never modify a source, job, recipe or production filter.

Run from the checkout with a new output directory. The optional result folder
must be the original retained aesthetic job for the first master.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_lunar_limb import (experiment, master, synthetic, geometry,
                                               FilterWorker, LayerEngine, blend, rms)
import cv2
import numpy as np
from astropy.io import fits
from scipy.ndimage import map_coordinates, gaussian_filter

from core.coverage_inspector import read_history, read_weights
from core.source_crop import SourceCrop
from core.ael_inner import EclipseGeometry, inner_limit
from gui.background_tasks import decode_source


def table(path, rows):
    with path.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def subset_indices(frames):
    """Alternate repeats within each shutter time, balancing odd groups."""
    groups = {}
    for i, t, _ in frames:
        groups.setdefault(t, []).append(i)
    halves = [[], []]
    for group in groups.values():
        first = int(len(halves[0]) > len(halves[1]))
        halves[first].extend(group[::2])
        halves[1-first].extend(group[1::2])
    return halves


def residual_shift(left, right, mask, *, broad=False):
    """Integer search followed by local parabolic refinement on common coronal texture."""
    span = 6 if broad else 3
    scores = np.empty((2*span+1, 2*span+1))
    mask = cv2.erode(mask.astype('uint8'), np.ones((13, 13), 'uint8'),
                     borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
    if mask.sum() < 5000:
        return [None]*3
    def detail(a):
        if broad:
            ok = a > 0
            log = np.log(np.where(ok, a, 1.)).astype(float)
            def smooth(sigma):
                return gaussian_filter(log, sigma)/np.maximum(gaussian_filter(ok.astype(float), sigma), 1e-10)
            return np.clip(smooth(3)-smooth(12), -.04, .04)
        log = np.log(np.maximum(a, 1e-8))
        return gaussian_filter(log, 1.2) - gaussian_filter(log, 6.)
    y, x = np.nonzero(mask)
    a = detail(left)[y, x]
    b = detail(right)
    a -= a.mean()
    for i, j in np.ndindex(scores.shape):
        v = b[y+i-span, x+j-span]
        v -= v.mean()
        scores[i, j] = np.mean(a*v)/max(1e-15, rms(a)*rms(v))
    i, j = np.unravel_index(scores.argmax(), scores.shape)
    def refine(k, line):
        if k in (0, 2*span):
            return float(k-span)
        l, m, r = line[k-1:k+2]
        return float(k-span + .5*(l-r)/(l-2*m+r)) if l+r < 2*m else float(k-span)
    return refine(j, scores[i]), refine(i, scores[:, j]), float(scores[i, j])


def replay(root, lights, original, crop, history, folder, *, save_samples=False):
    """Decompose the fixed coadd using the archived calibrated samples and weights."""
    weights = read_weights(root, original, crop, history, Event())
    report = json.loads((root/'report.json').read_text())
    matches = json.loads((root/'matching.json').read_text())
    matrices = {f['index']: np.array(f['matrix_yx']) for f in report['transformations']}
    planes = {f['input_index']: np.array(f['parameters']) for f in matches['records']}
    if report['output']['method'] != 'aesthetic_weighted_empirical':
        raise ValueError('Replay expects a matched aesthetic job')
    if len({f['metadata']['response_group'] for f in report['inputs']}) != 1:
        raise ValueError('Expected one optical train and ISO')
    oy, ox = report['output']['origin_reference_yx']
    y, x = np.ogrid[:crop.height, :crop.width]
    y, x = y+oy+crop.y, x+ox+crop.x
    height, width = matches['domain_yx']
    half, other = subset_indices(history.frames)
    sums = np.zeros((4, *crop.shape, 4), float)
    rows = []
    previous = {}
    sx, sy, radius = original.metadata['sun']
    radial = np.hypot(x-ox-sx, y-oy-sy)
    ring = (radial > radius+45) & (radial < radius+170)
    for pos, (i, t, elapsed) in enumerate(history.frames):
        record = report['inputs'][i]
        m = record['metadata']
        raw = lights/Path(record['path']).name
        prepared = root.parent/'defect-profile'/f'prepared_{i:03d}'
        metadata = json.loads((prepared/'metadata.json').read_text())
        if (sha(raw) != m['source_sha256'] or metadata['source_sha256'] != m['source_sha256']
                or metadata['exposure_s'] != t or not t):
            raise ValueError(f'Cannot verify input {i}')
        data = np.load(prepared/'data.npy', mmap_mode='r')
        mx, my, mr = m['lunar_disk']
        cy, cx, _ = matrices[i] @ [my, mx, 1.]
        np.testing.assert_allclose([cx-ox-crop.x, cy-oy-crop.y, mr], history.track[i], atol=1e-6, rtol=0)
        inv = np.linalg.inv(matrices[i])
        grid = np.array([a*y + b*x + c for a, b, c in inv[:2]])
        w = crop.rect.cut(fits.getdata(root/f'frame_{pos:03d}/weight.fits', memmap=True)).astype(float)
        rgb = np.empty((*crop.shape, 3))
        for channel, (gain, intercept, dx, dy) in enumerate(planes[i]):
            sampled = map_coordinates(data[..., channel], grid, order=1, prefilter=False)
            if save_samples and channel == 1:
                green_before = sampled/t
            rgb[..., channel] = (sampled/t*gain + intercept + dx*(x-(width-1)/2)/width
                                 + dy*(y-(height-1)/2)/height)
        if not np.isfinite(rgb[w > 0]).all():
            raise ValueError('Invalid calibrated sample under positive weight')
        if save_samples:
            # L7.13 private crop only. Reject any interpolation footprint touching saturation.
            saturation = np.load(prepared/'saturation.npy', mmap_mode='r')
            sat = map_coordinates(saturation.view('u1'), grid, output='f4', order=1, cval=1) > 0
            with (folder/f'sample_{i}.npz').open('xb') as stream:
                np.savez(stream, rgb=rgb.astype('f4'), w=w.astype('f4'), sat=sat,
                         green=green_before.astype('f4'), matrix=matrices[i])
        rgb[w == 0] = 0
        # Both repeated-exposure pairs and the two balanced partitions are disjoint.
        green = rgb[..., 1]
        pair, shift = None, [None]*3
        wide = [None]*3
        if t in previous:
            pair, prior = previous.pop(t)
            common = ring & (prior > 0) & (green > 0)
            shift = residual_shift(prior, green, common)
            wide = residual_shift(prior, green, common, broad=True)
        else:
            previous[t] = (i, green.copy())
        cx, cy, r = history.track[i]
        rows.append(dict(index=i, sha256=m['source_sha256'], exposure=t, time=elapsed,
                         half=int(i in other), x=cx, y=cy, radius=r,
                         fit_residual=m['lunar_mask_fit_median_residual_px'], pair=pair,
                         dx=shift[0], dy=shift[1], score=shift[2],
                         broad_dx=wide[0], broad_dy=wide[1], broad_score=wide[2],
                         swept_used=int(np.count_nonzero(w[history.swept]))))
        for k in (int(i in other), 2+int(t > .004)):
            sums[k, ..., :3] += rgb*w[..., None]
            sums[k, ..., 3] += w
        print('Replayed', i, flush=True)
    total = sums[0]+sums[1]
    measured = crop.rect.cut(original.rgb)
    valid = np.isfinite(measured).all(axis=2)
    np.testing.assert_array_equal(valid, total[..., 3] > 0)
    reconstructed = total[valid, :3]/total[valid, 3:4]
    diff = np.abs(reconstructed - measured[valid])
    receipt = dict(master=original.metadata['sha256'], pixels=int(valid.sum()),
                   p99=float(np.percentile(diff, 99)), maximum=float(diff.max()),
                   left=half, right=other)
    print('RGB replay', receipt, flush=True)
    np.testing.assert_allclose(reconstructed, measured[valid], rtol=2e-6, atol=.005)
    (folder/'replay.json').write_text(json.dumps(receipt, indent=2))
    table(folder/'frames.csv', rows)
    for k, label in enumerate(('left', 'right', 'short', 'long')):
        good = sums[k, ..., 3] > 0
        result = np.full(measured.shape, np.nan, np.float32)
        result[good] = sums[k, good, :3]/sums[k, good, 3:4]
        np.save(folder/(label+'.npy'), result)
    return weights.effective


def acquire(path, folder, job=None, lights=None, *, save_samples=False):
    original = decode_source(str(path))
    x, y, radius = original.metadata['sun']
    half = max(512, int(np.ceil(radius))+160)
    crop = SourceCrop(round(x)-half, round(y)-half, half*2, half*2, *original.mono.shape[::-1])
    history = read_history(original, crop)
    if history.used is None or any(t is None for _, t, _ in history.frames):
        raise ValueError('Study requires verified contributions and shutter times')
    folder.mkdir()
    maps = dict(coverage=history.coverage, swept=history.swept)
    for name in ('counts', 'diversity'):
        maps[name] = np.zeros(crop.shape, np.uint16)
        maps[name][history.swept] = getattr(history, name)
    if job is not None:
        maps['effective'] = replay(job, lights, original, crop, history, folder, save_samples=save_samples)
    np.savez(folder/'maps.npz', **maps, digest=original.metadata['sha256'])


def confidence(maps):
    """Reliability experiment only. Never assign a count outside the swept record."""
    n = maps.get('effective', maps['counts']).astype(float)
    q = np.clip((n-1)/4, 0, 1)
    return np.where(maps['coverage'], np.where(maps['swept'], q, 1.), 0.)


def policies(maps):
    cov, swept = maps['coverage'], maps['swept']
    strict = cov & ~swept
    yield 'current', strict
    yield 'count3', strict | (cov & swept & (maps['counts'] >= 3))
    yield 'times2', strict | (cov & swept & (maps['diversity'] >= 2))
    if 'effective' in maps:
        yield 'effective3', strict | (cov & swept & (maps['effective'] >= 3))
    yield 'all', cov
    yield 'soft', confidence(maps)


def lunar_grid(p, a):
    """Extend the 1–6 R linear FNRGF grid by whole bins, keeping the Sun fixed."""
    y, x = np.ogrid[:a.shape[0], :a.shape[1]]
    rr = np.hypot(x-p['sx'], y-p['sy'])/p['sr']
    width = (p['fnrgf_rmax']/10-1)/p['fnrgf_nbins']
    extra = max(0, 1+int(np.floor((1-np.min(rr[np.isfinite(a)]))/width)))
    if extra*width >= 1:
        raise ValueError('Study requires a closed central gap around the solar origin')
    return dict(p, nrgf_rad=0, rhef_rad=0, fnrgf_rad=10*(1-extra*width),
                fnrgf_nbins=p['fnrgf_nbins']+extra)


def predictor(a, p, layer, support, steps=8):
    """Midpoint integration of the fitted models on nested confidence sets.

    A sample with reliability q enters a uniformly chosen fit with probability q.
    Keep missing model predictions transparent. No change to a source pixel.
    """
    name = 'fnrgf' if layer == 'continuous' else layer
    if layer == 'continuous':
        p = dict(p, fnrgf_mode='continuous')
    if support.dtype == bool:
        steps = 1
    engine = LayerEngine()
    worker = FilterWorker()
    total = np.zeros_like(a, dtype=float)
    mass = np.zeros_like(total)
    last = None
    for level in (np.arange(steps)+.5)/steps:
        mask = support >= level
        if last is None or not np.array_equal(last, mask):
            result = engine.layer(worker, a, dict(p, statistics_mask=mask), name)
            last = mask
            image, alpha = result['image']/65535., result['alpha']/65535.
        total += image*alpha
        mass += alpha
    return np.divide(total, mass, out=np.zeros_like(total), where=mass > 0), mass/steps, result['mode']


def jumps(effect, band):
    arrays = []
    for axis in (0, 1):
        a, b = (band[:-1], band[1:]) if axis == 0 else (band[:, :-1], band[:, 1:])
        arrays.append(np.abs(np.diff(effect, axis=axis)[a & b]))
    return float(100*np.percentile(np.concatenate(arrays), 99))


def evaluate(folder, path):
    from PIL import Image
    from core.ael_inner import inner_zones
    a, p, base, rgb, axes = experiment(master(path))
    with np.load(folder/'maps.npz') as data:
        maps = dict(data)
    if sha(Path(path).with_name(next(iter(json.loads(Path(path).read_text())['filter_data'])))) != maps['digest']:
        raise ValueError('Wrong master for study maps')
    np.testing.assert_array_equal(p['statistics_mask'], maps['coverage'] & ~maps['swept'])
    valid = np.isfinite(a)
    d, sector = geometry(a, axes)
    geo = EclipseGeometry(a.shape, tuple(axes[:2]), axes[2], p['sr'], d)
    zones = inner_zones(rgb, valid, geo, return_clean=False)
    emission = np.isin(zones.classes, [3, 4])
    print(folder, 'emission', emission.sum(), zones.info['warnings'], flush=True)
    band = valid & (d < 16)
    extended = lunar_grid(p, a)
    rows = []
    panels = []
    for layer in ('nrgf', 'fnrgf', 'continuous', 'rhef'):
        tiles = []
        for start, params in [('solar', dict(p, nrgf_rad=10)), ('gap', extended)]:
            for rule, support in policies(maps):
                z, alpha, mode = predictor(a, params, layer, support)
                if alpha[~valid].any():
                    raise ValueError('Predicted into a missing pixel')
                verdict = inner_limit({layer:(z, alpha)}, np.zeros_like(valid), geo, valid=valid)['layers'][layer]
                out = blend(base, z, alpha, mode, .4)
                effect = out-base
                by_sector = [jumps(effect, band & (sector == i)) for i in range(8)]
                far = (d >= 64) & (d < 96) & valid
                if rule == 'current':
                    initial = effect.copy()
                rows.append(dict(layer=layer, start=start, rule=rule, p99=jumps(effect, band),
                                 worst=max(by_sector), mean=100*effect[band].mean(),
                                 clip=int(np.count_nonzero(band & ((out <= 0) | (out >= 1)))),
                                 off=int(np.sum(band & (alpha == 0))),
                                 far_pp=100*rms((effect-initial)[far]),
                                 emission_pp=100*rms(effect[emission]) if emission.any() else None,
                                 gate=verdict['verdict'], flags=' | '.join(verdict['failures']+verdict['warnings']),
                                 **{f's{i}':v for i, v in enumerate(by_sector)}))
                if (start == 'solar' and rule == 'current') or start == 'gap':
                    y, x = round(p['sy']), round(p['sx']+p['sr'])
                    tiles.append(out[y-100:y+100, x-65:x+95])
        panels.append(np.hstack(tiles))
        print(folder, layer, 'complete', flush=True)
    table(folder/'filters.csv', rows)
    Image.fromarray(np.rint(np.clip(np.vstack(panels), 0, 1)*65535).astype('uint16')).save(folder/'native.png')


def witnesses(folder, path):
    """Evaluate overlap first. Never score a missing exposure as agreement."""
    from core.ael_inner import inner_zones
    a, p, _, rgb, axes = experiment(master(path))
    with np.load(folder/'maps.npz') as data:
        maps = dict(data)
    valid = np.isfinite(a)
    d, sector = geometry(a, axes)
    geo = EclipseGeometry(a.shape, tuple(axes[:2]), axes[2], p['sr'], d)
    def detect(image):
        good = np.isfinite(image).all(axis=2)
        zones = inner_zones(image, good, geo, return_clean=False)
        return zones.classes
    classes = detect(rgb)
    emission = np.isin(classes, (3, 4))
    swept = maps['swept']
    rows = []
    for first, second in [('left', 'right'), ('short', 'long')]:
        u, v = [np.load(folder/(k+'.npy')) for k in (first, second)]
        left, right = u[..., 1], v[..., 1]
        both = (left > 0) & (right > 0)
        diff = np.full(a.shape, np.nan)
        diff[both] = 200*np.abs(left[both]-right[both])/(left[both]+right[both])
        print(first, second, 'shift', residual_shift(np.where(both,left,0), np.where(both,right,0),
                                                      both & (d > 45) & (d < 170)))
        for tag, mask in [('all', swept), ('emission', emission), ('corona', swept & ~emission),
                          ('outer', (d >= 16) & (d < 32) & valid)]:
            use = both & mask
            print(first, tag, mask.sum(), use.sum(), np.percentile(diff[use], [50,95]) if use.any() else '-')
        one, two = detect(u), detect(v)
        for k in (3, 4):
            candidate = (classes == k) & both
            found = candidate & (one == k) & (two == k)
            print('class', k, (classes == k).sum(), 'common', candidate.sum(), 'confirmed', found.sum())
            if k == 4:
                n, _, stats, centers = cv2.connectedComponentsWithStats(found.astype('uint8'))
                print('prominence candidates', sorted([(int(size), tuple(np.round(center, 1)))
                      for size, center in zip(stats[1:, 4], centers[1:])], reverse=True)[:5])
        for name, support in policies(maps):
            weight = np.where(swept, support, 0.).astype(float)
            use = both & (weight > 0)
            total = weight.sum()
            measured = weight[use].sum()
            # Match sectors and distance from the observed gap to limit sampling bias.
            strata = sector + 8*np.floor(d/2).astype(int)
            within = []
            for group in np.unique(strata[use]):
                keep = use & (strata == group)
                exclude = both & swept & ~use & (strata == group)
                if min(keep.sum(), exclude.sum()) >= 20:
                    within.append(np.median(diff[keep])-np.median(diff[exclude]))
            rows.append(dict(pair=first, policy=name, mass=total, compared=measured,
                             missing_fraction=1-measured/total if total else None,
                             mean=np.average(diff[use], weights=weight[use]) if use.any() else None,
                             median=np.median(diff[use]) if use.any() else None,
                             strata=len(within), median_difference=np.median(within) if within else None))
    table(folder/'witness.csv', rows)


def moving_fixture():
    """Nine moving masks. Known rays, loop and separate red-emission injection."""
    a, p, _, rgb, axes = synthetic('motion')
    valid = np.isfinite(a)
    y, x = np.ogrid[:len(a), :a.shape[1]]
    theta = np.arctan2(y-p['sy'], x-p['sx'])
    r = np.hypot(y-p['sy'], x-p['sx'])
    u, v = x-axes[0], y-axes[1]
    disks = [np.hypot(u-t*9, v-t*3) < 70+1.4*np.sin(17*theta) for t in np.linspace(-1, 1, 9)]
    used = ~np.array(disks) & valid
    counts = used.sum(axis=0)
    np.testing.assert_array_equal(counts > 0, valid)
    weights = used*np.array([1., .3, .04, 1., .3, .04, 1., .3, .04])[:, None, None]
    effective = weights.sum(axis=0)**2/np.maximum(np.square(weights).sum(axis=0), 1e-12)
    maps = dict(coverage=valid, swept=valid & (counts < 9), counts=counts, effective=effective,
                diversity=sum(used[k::3].any(axis=0).astype(int) for k in range(3)))
    quiet = .05+.45*(62/np.maximum(50., r))**2.5
    clean = rgb[..., 1] - (rgb[..., 0]-rgb[..., 1])*(.08/.92)
    rng = np.random.default_rng(711)
    def noise():
        return (rng.poisson(np.nan_to_num(clean)*4000)+rng.normal(0, 4, r.shape))/4000
    values = dict(flat=np.full_like(a, .4), quiet=quiet, clean=clean, red=a,
                  noise1=noise(), noise2=noise(), hole=np.where(cv2.erode(valid.astype('u1'),
                  np.ones((9, 9), 'u1')), clean, np.nan))
    return {k:np.where(valid, value, np.nan).astype('f4') for k, value in values.items()}, p, axes, maps


def controls(folder):
    values, p, axes, maps = moving_fixture()
    d, sector = geometry(values['clean'], axes)
    band = (d >= 0) & (d < 8)
    false_d, _ = geometry(values['hole'], axes)
    common = np.isfinite(values['hole']) & (false_d < 8)
    red = (values['red']-values['clean'] > .01) & band
    rows = []
    for layer in ('nrgf', 'fnrgf', 'continuous', 'rhef'):
        for rule, support in policies(maps):
            for start in (['solar', 'gap'] if rule == 'current' else ['gap']):
                params = dict(p, nrgf_rad=10) if start == 'solar' else lunar_grid(p, values['clean'])
                out = {}
                for tag, a in values.items():
                    z, alpha, mode = predictor(a, dict(params, valid_mask=np.isfinite(a)), layer, support)
                    if alpha[~np.isfinite(a)].any():
                        raise ValueError('Filter touched missing data')
                    out[tag] = blend(np.nan_to_num(a).astype(float), z, alpha, mode, .4)
                signal = values['clean']-values['quiet']
                response = out['clean']-out['quiet']
                use = band & (np.abs(signal) > .001)
                same = signal*response > 0
                noise = out['noise1']-out['noise2']
                rows.append(dict(layer=layer, rule=rule, start=start,
                                 sign=100*same[use].mean(),
                                 worst=100*min(same[use & (sector == i)].mean() for i in range(8)),
                                 corr=np.corrcoef(signal[band], response[band])[0, 1],
                                 gain=rms(response[band])/rms(signal[band]),
                                 noise=rms(noise[band])/rms((values['noise1']-values['noise2'])[band]),
                                 false_pp=100*rms((out['hole']-out['clean'])[common]),
                                 red_sign=100*((out['red']-out['clean'])[red] > 0).mean(),
                                 flat_pp=100*rms((out['flat']-values['flat'])[band])))
                print('Control', layer, rule, start, flush=True)
    table(folder/'controls.csv', rows)


def repeatability(folder, path):
    """Fixed recipe and source masks, independent intensities and actual half support."""
    from core.ael_inner import inner_zones
    a, p, base, rgb, axes = experiment(master(path))
    with np.load(folder/'maps.npz') as data:
        maps = dict(data)
    d, _ = geometry(a, axes)
    geo = EclipseGeometry(a.shape, tuple(axes[:2]), axes[2], p['sr'], d)
    zones = inner_zones(rgb, np.isfinite(a), geo, return_clean=False)
    emission = np.isin(zones.classes, (3, 4))
    location = []
    inputs = [(np.load(folder/(label+'.npy')) @ [.299, .587, .114]).astype('f4')
              for label in ('left', 'right')]
    common = np.isfinite(inputs[0]) & np.isfinite(inputs[1]) & (d >= 0) & (d < 16)
    extended = lunar_grid(p, a)
    rows = []
    for layer in ('nrgf', 'fnrgf', 'continuous', 'rhef'):
        reference = None
        for rule, support in policies(maps):
            halves = []
            params = p if rule == 'current' else extended
            for source in inputs:
                z, alpha, mode = predictor(source, dict(params, valid_mask=np.isfinite(source)), layer, support)
                halves.append((blend(base, z, alpha, mode, .4), alpha > 0))
            (u, m), (v, n) = halves
            use = common & m & n
            if rule == 'current':
                reference = use
            shared, added = reference & use, use & ~reference
            row = dict(layer=layer, rule=rule, compared=int(common.sum()), active=int(use.sum()),
                       asymmetric=int(np.count_nonzero(common & (m != n))),
                       rms_pp=100*rms((u-v)[common]), active_rms_pp=100*rms((u-v)[use]),
                       shared=int(shared.sum()), shared_rms_pp=100*rms((u-v)[shared]),
                       added=int(added.sum()), added_rms_pp=100*rms((u-v)[added]) if added.any() else None,
                       refined_rms_pp=None, refined_p99=None)
            if rule == 'soft':
                for region, selected in [('shared', shared), ('added', added)]:
                    for label, mask in [('emission', emission), ('other', ~emission)]:
                        take = selected & mask
                        location.append(dict(layer=layer, region=region, class_name=label, pixels=int(take.sum()),
                                             rms_pp=100*rms((u-v)[take]) if take.any() else None))
                outputs = []
                for steps in (8, 16):
                    z, alpha, mode = predictor(a, params, layer, support, steps)
                    outputs.append(blend(base, z, alpha, mode, .4))
                band = (d >= 0) & (d < 16) & np.isfinite(a)
                row['refined_rms_pp'] = 100*rms((outputs[1]-outputs[0])[band])
                row['refined_p99'] = jumps(outputs[1]-base, band)
            rows.append(row)
    table(folder/'location.csv', location)
    table(folder/'matched.csv', rows)


def gallery(folder):
    """Side-by-side native witnesses with local CSVs. No external resources."""
    layers = dict(nrgf='NRGF', fnrgf='Reference FNRGF', continuous='Continuous FNRGF', rhef='RHEF')
    labels = dict(current='Exclude swept', count3='3+ frames', times2='2+ shutters',
                  effective3='Effective ≥ 3', all='All covered', soft='Confidence')
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<title>L7.11 · Moving-limb comparisons</title>
<style>body{background:#181b20;color:#efeff1;font:15px system-ui;margin:32px}
td,th{padding:5px;text-align:left}td{font-variant-numeric:tabular-nums;color:#bbb}
th{max-width:145px}div{width:160px;height:200px;margin-bottom:6px}
a{color:#92cbef}p{line-height:1.55;max-width:85ch}section{overflow-x:auto}
h2{border-top:1px solid #444;padding-top:20px}</style>
<h1>Moving-limb comparisons</h1>
<p>Each tile shows the same 160 × 200 native pixels on the right limb of its master.
Numbers give the 99th percentile step in the enhancement across the first 16 px around
the entire gap, in percentage points, followed by the inner-limit verdict.
A small step alone cannot establish fidelity. Each row uses a single layer at 40%.</p>
<p>The first column starts at one solar radius. The rest follow the measured gap.
The second column is the NRGF baseline. Other rows use the first column as baseline.</p>
<a href="controls.csv">Synthetic controls</a>"""]
    for path in sorted(folder.glob('*/filters.csv')):
        with path.open() as stream:
            rows = list(csv.DictReader(stream))
        key = path.parent.name
        policies_here = [row['rule'] for row in rows if row['start'] == 'gap' and row['layer'] == 'nrgf']
        columns = [('solar', 'current')]+[('gap', rule) for rule in policies_here]
        index = {(r['layer'], r['start'], r['rule']):r for r in rows}
        source = 'effective count' if 'effective3' in policies_here else 'raw count proxy'
        parts.append(f'<h2>Master {key}</h2><p>Confidence uses {source}.</p>')
        files = ['filters.csv', 'native.png', 'witness.csv', 'matched.csv', 'location.csv', 'frames.csv']
        parts.extend(f'<a href="{key}/{f}">{f}</a> ' for f in files if (path.parent/f).exists())
        parts.append('<section><table><tr><th>Filter</th><th>Solar · exclude</th>')
        parts.extend(f'<th>{labels[k]}</th>' for k in policies_here)
        parts.append('</tr>')
        for y, (layer, title) in enumerate(layers.items()):
            parts.append(f'<tr><th>{title}</th>')
            for x, (start, name) in enumerate(columns):
                row = index[layer, start, name]
                parts.append(f'<td><div style="background:url({key}/native.png) {-160*x}px {-200*y}px"></div>'
                             f'{float(row["p99"]):.2f} pp · {row["gate"]}</td>')
            parts.append('</tr>')
        parts.append('</table></section>')
    (folder/'index.html').write_text('\n'.join(parts)+'</html>', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('companions', type=Path, nargs='*')
    parser.add_argument('--result', type=Path)
    parser.add_argument('--lights', type=Path)
    args = parser.parse_args()
    if bool(args.result) != bool(args.lights) or args.result and not args.companions:
        parser.error('Supply both --result and --lights with the first companion')
    if len(args.companions) > 26:
        parser.error('Use up to 26 masters per experiment')
    args.out.mkdir(parents=True)
    for i, path in enumerate(args.companions):
        folder = args.out/chr(65+i)
        if i == 0 and args.result:
            acquire(path, folder, args.result, args.lights)
            witnesses(folder, path)
            repeatability(folder, path)
        else:
            acquire(path, folder)
        evaluate(folder, path)
    controls(args.out)
    gallery(args.out)


if __name__ == '__main__':
    main()
