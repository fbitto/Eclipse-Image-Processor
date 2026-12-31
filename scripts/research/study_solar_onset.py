"""L7.18 photographic trials. Run after study_elliptical_limb.py, with PYTHONPATH=."""
import sys

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter

from core.colour import set_luminosity
from core.layer_engine import blend
from core.presentation_edges import black_edge_alpha, finish_presentation
from core.prominences import prominence_settings, prominence_layer, composite_prominences
from core.radial_profile import mask_rows
from scripts.research.study_elliptical_limb import (
    MASTERS, OUT, ROOT, operators, parameters, path, pct, real, rms, save, table,
)
from scripts.research.study_emission_support import classify
from scripts.research.study_limb_truth import scene
from scripts.research.study_onset import edges, normalized, ramp_distance

# Historical CSV names. preset = Soft lunar limb, short = Smooth start, zero = slow start.
CONTROLS = ('off', 'soft', 'preset', 'short', 'zero')
TRIALS = (*CONTROLS, 'long', 'low', 'support', 'distance', 'fonly', 'early',
          'recover', 'recover2', 'normalized', 'adaptive')


def curve(p, shape, method, name):
    if method in ('off', 'soft'):
        return 1.
    start = [[1., .3]]
    if method == 'zero' or (method == 'fonly' and name == 'continuous'):
        start = [[1., 0.]]
    if method in ('short', 'long'):
        start = [[1., 0.], [1.05 if method == 'short' else 1.08, .4]]
    if method == 'low':
        start = [[1., .1], [1.04, .36]]
    if method in ('recover', 'recover2'):
        start = [[1., 0.], [1.025 if method == 'recover' else 1.04, .35]]
    points = start + [[1.2, 1.], [3., 1.]]
    if name == 'continuous':
        points.append([5.9, 0.])
    return mask_rows(p, points, shape[1], 0, shape[0])/65535.


def truth_gate():
    """Compare the same recipe on complete and occulted skies with paired shot noise."""
    x, y, light, detail, red = (v[160:480, 160:480] for v in scene(715))
    sky = (light + detail + .35*red).astype('f4')
    p = parameters((160., 160., 104.), x.shape, 4)
    p.update(limb=dict(mode='contour', axes=[157., 162., 113., 105., 15.]))
    rows = []
    for kind in ('offset', 'irregular', 'static', 'ellipse'):
        jitter = 2*np.sin(21*np.arctan2(y, x)) if kind == 'irregular' else 0
        gap = np.maximum(np.hypot(x-6, y-5), np.hypot(x+12, y+1)) < 113+jitter
        if kind == 'static':
            gap = np.hypot(x+6, y-1) < 108
        if kind == 'ellipse':
            u, v = x+7, y-3
            gap = np.hypot((u*.8+v*.6)/111, (v*.8-u*.6)/102) <= 1.
        band = ~gap & (cv2.distanceTransform((~gap).astype('u1'), 2, 0)-.5 < 16)
        i, j = edges(band)
        for sigma in (.25, .85, 1.75):
            original = cv2.GaussianBlur(sky, (0, 0), sigma)
            obscured = cv2.GaussianBlur(np.where(gap, 0., sky), (0, 0), sigma)
            for seed in (15, 101, 102):
                noise = (np.random.default_rng(seed).poisson(original*10000)-original*10000)/10000
                inputs = [(original+noise).astype('f4'), np.where(gap, np.nan, obscured+noise).astype('f4')]
                stacks = [list(operators(a, p, ['continuous', 'rhef'])) for a in inputs]
                for key in CONTROLS:
                    results = []
                    for layers in stacks:
                        output = original
                        for name, code, mask, soft, mode in layers:
                            alpha = mask if key == 'off' else soft
                            weight = np.rint(alpha*curve(p, x.shape, key, name))/65535.
                            output = blend(output, code/65535., weight, mode, .4)
                        results.append(output)
                    ref, result = results
                    expect = ref.flat[j]-ref.flat[i]
                    actual = result.flat[j]-result.flat[i]
                    keep = abs(expect) > .005
                    rows.append(dict(kind=kind, sigma=sigma, seed=seed, method=key,
                                     gradient=rms(actual-expect), polarity=np.mean(expect[keep]*actual[keep] > 0),
                                     clip=np.sum((result[band] <= 0) | (result[band] >= 1)),
                                     emit=np.mean(abs(result-ref)[band & (red > .05)]), jump=pct(abs(actual))))
    assert len(rows) == 36*len(CONTROLS)
    table(OUT/'truth'/'gates.csv', rows)


def trial(key):
    a, p, base, rgb = real(key)
    out = OUT/key
    with np.load(ROOT/'l715'/key/'source.npz') as data:
        d, color = data['d'], data['color']
    uv = path(a, p)
    y, x = np.ogrid[:len(a), :a.shape[1]]
    radius = np.hypot(x-p['sx'], y-p['sy'])
    valid = np.isfinite(a)
    near = (radius < 1.08*p['sr']) & (radius >= p['sr']) & valid
    use = valid & (d < 34)
    i, j = edges(use)
    f, g = edges(use & (abs(radius-p['sr']) < 4))
    u, v = edges(valid & (d >= 32) & (d < 128))
    ci, cj = edges(valid & (d < 16))
    left, right = edges(valid & (d < 32))
    limit, red = classify(rgb, p)
    em = prominence_settings(rgb, p, 0, .65, natural=True)
    image, selection = prominence_layer(rgb, p, em, masked_only=True)
    edge = black_edge_alpha(a, geometry=p)
    coverage = gaussian_filter(p['statistics_mask'].astype(float), 3)
    names = ('continuous', 'rhef')
    layers = {}
    affected = np.zeros_like(valid)
    for name in names:
        with np.load(ROOT/'l715'/key/(name+'.npz')) as file:
            layers[name] = file['code'], file['mask'], file['soft'], str(file['mode'])
            affected |= file['soft'] != file['mask']
    cross = affected.flat[left] ^ affected.flat[right]
    for name, *layer in operators(a, dict(p, fnrgf_rad=9, rhef_rad=9), names):
        layers[name+'09'] = layer
    rows, gates, pictures = [], [], []
    for method in ('base', *TRIALS):
        result = base
        verdicts = []
        for name in (() if method == 'base' else names):
            code, alpha, soft, mode = layers[name+('09' if method == 'early' else '')]
            weight = alpha if method == 'off' else soft*curve(p, a.shape, method, name)
            response = code/65535.
            if method == 'support':
                weight *= .15+.85*coverage
            if method == 'distance':
                t = np.clip((d-.5)/8, 0, 1)
                weight *= t*t*(3-2*t)
            if method == 'adaptive':
                distance = ramp_distance(a, alpha, p['limb']['axes'])
                t = np.clip(distance/(4 if name == 'continuous' else 6), 0, 1)
                weight *= t*t*(3-2*t)
            if method == 'normalized':
                # Experimental low-pass of the filter response only. Never extend its support.
                low = normalized(response, alpha > 0, 2.5)
                response = np.where(alpha > 0, low, response)
            if method in CONTROLS:
                verdicts.append(limit.check(dict(image=code, alpha=np.rint(weight).astype('u2')))['verdict'])
            result = blend(result, response, weight/65535., mode, .4)
        change = result-base

        def delta(l, r):
            return pct(abs(change.flat[l]-change.flat[r]))

        rows.append(dict(method=method, jump=pct(abs(result.flat[i]-result.flat[j])),
                         extra=delta(i, j), cutoff=delta(f, g), inner=delta(ci, cj),
                         detail=rms((change-gaussian_filter(change, 1.3))[near]),
                         outer=rms(change.flat[u]-change.flat[v]), red=rms(change[selection > 0]),
                         mean=np.mean(change[near])))
        if method in CONTROLS or method == 'base':
            grad = result.flat[right]-result.flat[left]
            gates.append(dict(key=method, onset=pct(abs(grad[cross])), inner=pct(abs(grad)),
                              outer=rows[-1]['outer'], overall=rms(result.flat[u]-result.flat[v]),
                              emission=rms(change[red]), gate=' '.join(verdicts)))
        full = composite_prominences(finish_presentation(set_luminosity(color, result), edge), image, selection)
        save(out/(method+'Field.png'), full)
        pictures.append(full[uv])
    save(out/'trials.png', np.vstack(pictures))
    table(out/'trials.csv', rows)
    table(out/'gates.csv', gates)


def gallery():
    """Private, native crops selected on the L7.15 masters. Keep output local."""
    import csv
    from PIL import Image, ImageDraw

    names = ('base', *CONTROLS)
    titles = ('Source base', 'No protection', '2.5 px', 'Soft lunar limb', 'Smooth start', 'Slow start')
    html = ['''<!doctype html><meta charset="utf-8"><title>L7.18 · Limb comparison</title>
<style>body{background:#242424;color:#eee;font:16px/1.5 system-ui;max-width:1180px;margin:2em auto}
img{max-width:100%}a{color:#fca}details img{max-width:none}details{overflow:auto}td{padding:1em}</style>
<h1>Solar filter onset at the moving lunar limb</h1>
<p>Continuous FNRGF and RHEF at 40% each. The study uses 100 rings and Natural emission at 65%.
Open a field for native pixels. Compare the bright collar at the top and the fine texture near the pink knots.
Smooth start reaches 40% mask weight at 1.05 solar radii. Slow start omits that point.
The dark gaps beside the Canon prominence have no contributing frames.</p>''']
    contact = Image.new('RGB', (960, 619), '#222')
    draw = ImageDraw.Draw(contact)
    for j, label in enumerate(titles):
        draw.text((j*160+6, 10), label, fill='white')
    crops = [(238, 519), (150, 505), (151, 573), (163, 710)]
    for n, key in enumerate(MASTERS):
        folder = OUT/key
        html.append('<h2>'+('Nikon', 'Canon', 'Sony', 'EcMov')[n]+'</h2>')
        x, y = crops[n]
        with np.load(ROOT/'l715'/key/'source.npz') as data:
            cx, cy, major, *_ = data['axes']
        ix, iy = round(cx), round(cy-major)
        fields = []
        for j, name in enumerate(names):
            with Image.open(folder/(name+'Field.png')) as img:
                column = Image.new('RGB', (150, 292))
                column.paste(img.crop((x-75, y-86, x+75, y+86)))
                column.paste(img.crop((ix-75, iy-60, ix+75, iy+60)), (0, 172))
                fields.append(np.asarray(column))
                if n < 2:
                    contact.paste(column, (j*160+4, 35+292*n))
        Image.fromarray(np.hstack(fields)).save(folder/'compare.png')
        html.append(' · '.join(f'<a href="{key}/{name}Field.png">{title}</a>' for name, title in zip(names, titles)))
        html.append(f'<p><a href="{key}/compare.png"><img alt="Crops in the order above" src="{key}/compare.png"></a></p>')
        html.append('<details><summary>360° sweep · observations, statistical support, solar cutoff, '
                    'base before and after antialiasing, red selection, final base with emission</summary>'
                    f'<img src="{key}/source.png"></details>')
        with (folder/'edges.csv').open() as stream:
            for row in csv.DictReader(stream):
                if row['method'] == 'off':
                    name = row['layer']
                    html.append(f'<details><summary>{name} · alpha, composition and amplified change before '
                                f'and after 2.5 px protection</summary><img loading="lazy" src="{key}/{name}.png"></details>')
    contact.save(OUT/'compare.png')
    (OUT/'index.html').write_text('\n'.join(html), encoding='utf-8')


if __name__ == '__main__':
    if sys.argv[1] == 'truth':
        (OUT/'truth').mkdir(parents=True, exist_ok=True)
        truth_gate()
    elif sys.argv[1] == 'real':
        for key in sys.argv[2:] or MASTERS:
            trial(key)
    elif sys.argv[1] == 'gallery':
        gallery()
    else:
        sys.exit('Specify truth, real or gallery')
