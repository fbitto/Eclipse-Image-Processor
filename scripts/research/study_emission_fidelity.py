"""L7.19. Run with PYTHONPATH=. after the private L7.14–18 studies. No source writes."""
import argparse

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from core.prominences import (prominence_settings, prominence_layer, composite_prominences,
                              _natural_rgb, _smooth)
from scripts.research.study_prominences import inputs, regions, Y, POINTS, sample, frames
from scripts.research.study_elliptical_limb import MASTERS, ROOT, rms, table, save

OUT = ROOT/'l719'


def paired(key):
    """Retain the actual linear weights. Disjoint frame sets share transforms and calibration."""
    folder = ROOT/'l714'/key
    rgb, _, _ = inputs(ROOT/'l716'/key)
    roi = np.load(ROOT/'l716'/key/'region.npy')
    group = {}
    counts = np.zeros(roi.shape, int)
    for i, row in frames(folder).items():
        frame = sample(folder, i)
        counts += frame['w'] > 0
        w = frame['w'][roi].astype(float)
        v = np.where(w[:, None] > 0, frame['rgb'][roi], 0.)
        for band in ('all', 'short' if float(row['exposure']) <= .004 else 'long'):
            sw, sv = group.setdefault((band, int(row['half'])), (np.zeros_like(w), np.zeros_like(v)))
            sw += w
            sv += v*w[:, None]
    np.testing.assert_array_equal(counts > 0, np.isfinite(rgb).all(axis=-1))
    (w0, a), (w1, b) = group['all', 0], group['all', 1]
    np.testing.assert_allclose((a+b)/(w0+w1)[:, None], rgb[roi], atol=.005, rtol=2e-6)
    result = {}
    for band in ('short', 'long', 'all'):
        halves = [group[band, i] for i in range(2)]
        both = (halves[0][0] > 0) & (halves[1][0] > 0)
        pair = np.array([v[both]/w[both, None] for w, v in halves])
        result[band] = pair
        result[band+'_common'] = both
        print(key, band, both.sum(), 'red correlation', np.corrcoef(pair[:, :, 0])[0, 1])
    np.savez(OUT/key/'split.npz', **result)


def tone(src, st, method):
    """Selected linear samples (N, 3) to display RGB. Research, no texture synthesis."""
    v = np.maximum(0., src.astype(float))
    peak = v.max(axis=-1)
    contrast = 1.05 if method == 'slider' else 1.
    natural = _natural_rgb(v, peak, st['reference'], 0., st['saturation'], contrast, st['blue_gain'])
    t = peak/st['reference']
    exponent = {'fine': 1.65, 'split': 1.7, 'rose': 2.}.get(method)
    if exponent:
        # A registered half may have a different dominant channel from the master.
        s = (1+(t/.55)**1.5)/(1+(t/.55)**exponent)
        top = natural.max(axis=1, keepdims=True)
        return top-(top-natural)*s[:, None]
    return natural


def luma_match(rgb, target):
    """Move display Y' to target, shrinking chroma just enough to stay inside the RGB cube."""
    delta = rgb-(rgb@Y)[:, None]
    scale = np.minimum(target/np.maximum(-delta.min(axis=1), 1e-14),
                       (1-target)/np.maximum(delta.max(axis=1), 1e-14))
    return target[:, None]+np.minimum(scale, 1.)[:, None]*delta


def feather(raw, mask, valid, method):
    # Independent distances to missing observations and unselected, observed sky.
    gap = ndi.distance_transform_edt(valid)
    sky = ndi.distance_transform_edt((raw > 0) | ~valid)
    use = (raw > 0) & (gap < sky) & (gap < 3)
    result = mask.copy()
    if method == 'open':
        weight = _smooth((sky-.5)/2.5)
    else:
        weight = np.minimum(_smooth((gap-.5)/2.), _smooth((sky-.5)/2.5))
    result[use] = np.maximum(result[use], np.rint(raw[use]*weight[use]))
    return result


def trials(k):
    rgb, p, base = inputs(ROOT/'l716'/k)
    valid = np.isfinite(rgb).all(axis=2)
    st = prominence_settings(rgb, p, 0, .65, natural=True)
    _, raw = prominence_layer(rgb, p, dict(st, mask_edge_width_native_px=0.))
    _, mask = prominence_layer(rgb, p, st)
    sel = mask > 0
    assert not mask[~valid].any()
    if not sel.any():
        assert k == 'EcMov'
        save(OUT/k/'base.png', base)
        return
    core, edge, _ = regions(k, mask, rgb)
    x, y = POINTS.get(k, (152, 573))
    gap = ndi.distance_transform_edt(valid)
    inside = (gap <= 2) & edge
    sky = edge & (gap >= 4)
    chrom = sel & (ndi.maximum_filter(ndi.distance_transform_edt(sel), 7) <= 1)
    original = rgb[sel]
    coarse = base[sel]
    noise = np.random.default_rng(719).normal(0, .005*st['reference'], original.shape)
    rows, tiles = [], []
    masks = {m: feather(raw, mask, valid, m) for m in ('align', 'open')}
    masks['clear'] = np.minimum(raw, np.rint(np.sqrt(raw.astype(float)*mask))).astype('u2')
    masks['confidence'] = np.rint(mask.astype(float)*(.5+.5*raw/65535.)).astype('u2')
    for sat in (.65, .85):
        st['saturation'] = sat
        images = []
        for method in ('original', 'legacy', 'natural', 'luma', 'rose', 'split', 'fine', 'slider', *masks):
            m = masks.get(method, mask)
            if method in ('original', 'legacy'):
                layer, m = prominence_layer(rgb, p, prominence_settings(
                    rgb, p, 3 if method == 'legacy' else 0, .43 if method == 'legacy' else sat))
                values = layer[sel]/65535.
            else:
                values = tone(original, st, method)
            if method == 'fine':
                actual, actual_mask = prominence_layer(rgb, p, prominence_settings(
                    rgb, p, 0, sat, natural=True, fine_tones=True))
                np.testing.assert_array_equal(actual_mask, mask)
                np.testing.assert_array_equal(actual[sel], np.rint(values*65535))
            if method == 'luma':
                values = luma_match(values, (.75*values+.25*coarse)@Y)
            assert values.min() >= -1e-12 and values.max() <= 1+1e-12
            alpha = m[sel, None]/65535.
            image = base.copy()
            image[sel] = alpha*(np.rint(values*65535)/65535.)+(1-alpha)*coarse
            lo, mid, hi = np.percentile(image[core]@Y, [10, 50, 90])
            lum = image@Y
            def border(region):
                steps = []
                for axis in (0, 1):
                    ok = np.diff(sel, axis=axis) & ~np.diff(valid, axis=axis)
                    steps.extend(abs(np.diff(lum, axis=axis))[ok & np.diff(region, axis=axis)])
                return np.percentile(steps, [50, 99]) if steps else [np.nan, np.nan]
            step, tail = border(sky)
            def median(region):
                return np.median(lum[region]) if region.any() else np.nan
            def saturation(region):
                px = image[region]
                return np.median(np.ptp(px, axis=1)/np.maximum(px.max(1), 1e-9))
            metrics = {}
            if method not in ('original', 'legacy'):
                def rendered(a):
                    v = tone(a, st, method)
                    return luma_match(v, (.75*v+.25*coarse)@Y) if method == 'luma' else v
                metrics['noise'] = rms(((rendered(original+noise)-values)@Y)[core[sel]])
                if k in POINTS:
                    with np.load(OUT/k/'split.npz') as data:
                        for band in ('short', 'long', 'all'):
                            u, v = data[band]
                            diff = (tone(u, st, method)-tone(v, st, method))@Y
                            metrics[band] = rms(diff)*(.75 if method == 'luma' else 1.)
            rows.append(dict(method=method, sat=sat, core=mid, span=hi-lo, hue_sat=saturation(core),
                             sky_sat=saturation(sky), moon=median(inside), sky=median(sky), thin=median(chrom),
                             step=step, tail=tail, clip=int((image[sel]>=1).sum()),
                             changed=int((m!=mask).sum()), **{b:metrics.get(b, np.nan) for b in ('noise','short','long','all')}))
            save(OUT/k/f'{method}{round(sat*100)}.png', image)
            images.append(image[y-50:y+50, x-48:x+48])
        tiles.append(np.hstack(images))
    table(OUT/k/'scores.csv', rows)
    save(OUT/k/'review.png', np.vstack(tiles))


def review():
    names = [('original', 'Original'), ('natural', 'Natural'), ('fine', 'Fine tones'),
             ('slider', 'Contrast 1.05'), ('luma', '25% base luma'), ('open', 'Open edge')]
    page = ['''<!doctype html><meta charset="utf-8"><title>Prominence proofs</title>
<style>body{background:#242424;color:#eee;font:16px/1.5 system-ui;max-width:1180px;margin:2em auto}
a{color:#fca}img{max-width:100%}details{overflow:auto}details img{max-width:none}</style>
<h1>Prominence integration at native scale</h1>
<p>Natural at 0 EV, contrast 1, inward feather 3 px. Fine tones adjusts how saturation
fades toward the brightest samples. Contrast 1.05 uses the existing slider.
The base luminance and open edge trials have visible compromises. Select a link for the complete study crop.</p>''']
    sheet = Image.new('RGB', (6*185, 26+6*160), '#222')
    draw = ImageDraw.Draw(sheet)
    for i, (_, label) in enumerate(names):
        draw.text((i*185+5, 6), label, fill='white')
    for j, k in enumerate(('A', 'J', 'Sony')):
        x, y = POINTS.get(k, (152, 573))
        title = ('Nikon', 'Canon', 'Sony')[j]
        page.append(f'<h2>{title}</h2>')
        for n, sat in enumerate((65, 85)):
            links = []
            for i, (method, label) in enumerate(names):
                path = f'{k}/{method}{sat}.png'
                links.append(f'<a href="{path}">{label}</a>')
                with Image.open(OUT/path) as img:
                    crop = img.crop((x-45, y-39, x+45, y+39))
                    sheet.paste(crop.resize((180, 156), Image.Resampling.NEAREST), (i*185, 26+(2*j+n)*160))
            page.append(f'<p>{sat}% · ' + ' · '.join(links) + '</p>')
            page.append(f'<a href="{k}/natural{sat}.png"><img width="48%" src="{k}/natural{sat}.png"></a> '
                        f'<a href="{k}/fine{sat}.png"><img width="48%" src="{k}/fine{sat}.png"></a>')
    sheet.save(OUT/'comparison.png')
    page.insert(1, '<img alt="Nikon, Canon and Sony at 65 and 85 percent, 200%" src="comparison.png">')
    (OUT/'index.html').write_text('\n'.join(page), encoding='utf-8')


def controls():
    """Known emission on a displaced ellipse, moving disks, interior gaps and held noise."""
    y, x = np.indices((280, 320), dtype=float)
    u, v = x-151, y-143
    angle = np.arctan2(v, u)
    el = np.hypot((u*.8+v*.6)/95, (v*.8-u*.6)/88)
    disks = np.maximum(np.hypot(u-7, v+1), np.hypot(u+7, v-1))
    p = dict(sx=158., sy=139., sr=93., limb=dict(mode='contour', axes=[151, 143, 95, 88, 36.87]))
    rows = []
    for shape, d in [('ellipse', (el-1)*90), ('motion', disks-94), ('irregular', disks-94+1.6*np.sin(23*angle))]:
        gap = (d <= 0) | ((x == 155) & (y < 49) & (y > 44))
        thin = (d > 2) & (d <= 3) & (angle > .4)
        blob = (d > 0) & (d < 21) & (abs(angle+.8) < .23)
        emission = thin | blob
        for seed in (0, 719, 1019):
            level = .6+.16*np.sin(d*1.35)+.12*np.cos(78*angle)
            src = np.full((*x.shape, 3), .08)
            src[emission] = level[emission, None]*[1., .32, .41]
            if seed:
                src += np.random.default_rng(seed).normal(0, .001, src.shape)
            src[gap] = np.nan
            st = prominence_settings(src, p, 0, .85, natural=True)
            img, mask = prominence_layer(src, p, st)
            ok = mask > 0
            assert not mask[gap].any() and ok[thin].all()
            assert np.all(ok[blob])
            for method in ('natural', 'fine'):
                op = tone(src[ok], st, method)
                actual = img
                if method == 'fine':
                    actual, alpha = prominence_layer(src, p, prominence_settings(
                        src, p, 0, .85, natural=True, fine_tones=True))
                    np.testing.assert_array_equal(alpha, mask)
                np.testing.assert_array_equal(actual[ok], np.rint(op*65535))
                lum = np.zeros_like(x)
                lum[ok] = op@Y
                match = []
                for axis in (0, 1):
                    signal = np.diff(level, axis=axis)
                    use = ~np.diff(blob, axis=axis) & np.take(blob, range(signal.shape[axis]), axis=axis)
                    strong = use & (abs(signal) > .02)
                    match.extend(np.diff(lum, axis=axis)[strong]*signal[strong] > 0)
                rows.append(dict(shape=shape, seed=seed, method=method, selected=int(ok.sum()),
                                 outside=int((ok & ~emission).sum()), thin=int(ok[thin].sum()),
                                 polarity=np.mean(match), clip=int((op >= 1).sum())))
            assert rows[-1]['polarity'] >= rows[-2]['polarity']-.01
    table(OUT/'truth.csv', rows)


def transfer(k):
    """Same pixels for shutter comparisons, same source and tone for filter comparisons."""
    from core.colour import set_luminosity
    from core.layer_engine import blend
    from core.presentation_edges import finish_presentation, black_edge_alpha
    from core.radial_profile import mask_rows
    from scripts.research.study_onset import edges

    rgb, p, _ = inputs(ROOT/'l716'/k)
    st = prominence_settings(rgb, p, 0, .65, natural=True)
    _, mask = prominence_layer(rgb, p, st)
    sel = mask > 0
    if k in POINTS:
        with np.load(OUT/k/'split.npz') as data:
            # Both short halves are subsets of the all-shutter halves.
            keep = data['short_common'][data['all_common']]
            short, all_pairs = data['short'], data['all'][:, keep]
            assert short.shape == all_pairs.shape
            for name, pair in [('all', all_pairs), ('short', short)]:
                a, b = pair
                print(k, name, len(a), 'red corr', np.corrcoef(a[:, 0], b[:, 0])[0, 1],
                      'luma rms', rms((tone(a, st, 'natural')-tone(b, st, 'natural'))@Y))
    folder = ROOT/'l715'/k
    with np.load(folder/'source.npz') as data:
        base, color, mono = data['b'], data['color'], data['a']
    overlay = black_edge_alpha(mono, geometry=p)
    valid = np.isfinite(mono)
    gap = ndi.distance_transform_edt(valid)
    raw = prominence_layer(rgb, p, dict(st, mask_edge_width_native_px=0))[1]
    sky = ndi.distance_transform_edt((raw > 0) | ~valid)
    use = (raw >= 60000) & (gap > 0) & (gap <= 2) & (sky > 3)
    weights = {'natural': mask, 'align': feather(raw, mask, valid, 'align'),
               'open': feather(raw, mask, valid, 'open')}
    pairs = edges(valid)
    i, j = pairs
    boundary = sel.flat[i] ^ sel.flat[j]
    i, j = i[boundary], j[boundary]
    records, strips = [], []
    for recipe in ('base', 'fnrgf', 'continuous', 'rhef', 'stack', 'soft', 'smooth'):
        lum = base
        for name in ('fnrgf', 'continuous', 'rhef'):
            if recipe != name and (name == 'fnrgf' or recipe not in ('stack', 'soft', 'smooth')):
                continue
            with np.load(folder/(name+'.npz')) as file:
                alpha = file['mask' if recipe == 'stack' else 'soft']/65535.
                if recipe in ('soft', 'smooth'):
                    start = [[1., .3]] if recipe == 'soft' else [[1., 0.], [1.05, .4]]
                    points = start+[[1.2, 1.], [3., 1.]]+([[5.9, 0.]] if name == 'continuous' else [])
                    alpha *= mask_rows(p, points, mask.shape[1], 0, len(mask))/65535.
                lum = blend(lum, file['code']/65535., alpha, str(file['mode']), .4)
        bg = finish_presentation(set_luminosity(color, lum), overlay)
        for sat in (.65, .85):
            st['saturation'] = sat
            for method in ('natural', 'fine'):
                pixels = np.rint(tone(rgb[sel], st, method)*65535).astype('u2')
                fg = np.zeros_like(rgb, dtype='u2')
                fg[sel] = pixels
                result = composite_prominences(bg, fg, mask)
                np.testing.assert_array_equal(result[~sel], bg[~sel])
                y = result@Y
                row = dict(recipe=recipe, method=method, sat=sat,
                           border=np.percentile(abs(y.flat[i]-y.flat[j]), 99) if len(i) else 0,
                           clip=int((result[sel] >= 1).sum()), lit_gap=int(result[~valid].any(axis=1).sum()))
                assert not row['lit_gap']
                if use.any():
                    # Diagnostic target: apply display antialias once after the unfeathered core.
                    a = raw[use]/65535.
                    back = bg[use]@Y
                    front = fg[use]@Y/65535.
                    target = back*(1-a)+_smooth((gap[use]-.5)/2)*front*a
                    for label, m in weights.items():
                        row[label] = rms(back+(front-back)*(m[use]/65535.)-target)
                records.append(row)
                if sat == .85:
                    cx, cy = POINTS.get(k, (152, 573))
                    strips.append(result[cy-68:cy+68, cx-64:cx+64])
    table(OUT/k/'filters.csv', records)
    save(OUT/k/'filters.png', np.vstack([np.hstack(strips[j::2]) for j in (0, 1)]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('pairs', 'trials', 'truth', 'transfer'))
    stage = parser.parse_args().stage
    OUT.mkdir(exist_ok=True, parents=True)
    if stage == 'truth':
        controls()
        raise SystemExit
    for key in MASTERS:
        (OUT/key).mkdir(exist_ok=True)
        if stage == 'transfer':
            transfer(key)
        if stage == 'pairs' and key in POINTS:
            paired(key)
        if stage == 'trials':
            trials(key)
    if stage == 'trials':
        review()
