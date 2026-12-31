"""L7.17. Compare independent display edits with the existing Natural controls.

Run with PYTHONPATH=. after the private L7.16 study. All outputs stay local.
"""
from pathlib import Path
import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares

from core.prominences import _natural_rgb, prominence_layer, prominence_settings
from scripts.research.study_prominences import inputs, regions, Y


def study(name):
    rgb, geometry, base = inputs(Path('artifacts/l716')/name)
    st = prominence_settings(rgb, geometry, 0, .65, natural=True)
    _, mask = prominence_layer(rgb, geometry, st)
    if not mask.any():
        print(name, 'empty selection')
        return
    region, _, _ = regions(name, mask, rgb)
    selected = mask > 0
    core = region[selected]
    source = rgb[selected].astype(float)
    peak = source.max(axis=1)
    alpha = mask[selected, None]/65535.
    bg = base[selected]*(1-alpha)
    cy, cx = np.rint(np.argwhere(region).mean(axis=0)).astype(int)
    tiles = []

    def render(ticks):
        ev, chroma, contrast = ticks/np.array([100,100,20])
        return _natural_rgb(source.copy(), peak, st['reference'], ev, chroma, contrast, st['blue_gain'])

    def measure(label, values):
        assert np.isfinite(values).all() and values.min() >= 0 and values.max() <= 1
        pixels = bg + alpha*(np.rint(values*65535)/65535.)
        low, med, high = np.percentile(pixels[core]@Y, [10, 50, 90])
        print(f'{label:14} {med:.4f} {high-low:.4f} {(pixels >= 1).sum():4}', end='  ')
        view = base.copy()
        view[selected] = pixels
        tiles.append(view[cy-64:cy+64, cx-64:cx+64])

    print(name, 'median, span, clipped channels | matched existing ticks, RGB RMS in 8-bit levels')
    default = np.array([0.,65.,20.])
    natural = render(default)
    measure('Natural', natural)
    print()
    # Lift midtones at fixed RGB ratios, soften just the upper shoulder, or reshape the peak.
    x = natural.max(axis=1)
    knee = np.maximum(0., (x-.75)/.25)
    curve = PchipInterpolator([0,.4,.75,.9,1], [0,.38,.72,.92,1])
    for key, mapped in [('luminosity +', x**.72), ('luminosity -', x**1.4),
                        ('soft rolloff', x-.12*knee**2), ('curve', curve(x))]:
        target = natural*(mapped/x)[:, None]
        measure(key, target)

        def difference(ticks):
            return ((render(ticks)-target)*alpha).ravel()

        solution = least_squares(difference, default, bounds=([-300,0,10], [500,100,40]))
        ticks = np.rint(solution.x)
        measure('sliders', render(ticks))
        print(ticks.astype(int), round(float(np.mean(difference(ticks)**2)**.5*255), 2))
    return np.hstack(tiles)


if __name__ == '__main__':
    rows = [study(k) for k in ('A','J','Sony','EcMov')]
    out = Path('artifacts/l717')
    out.mkdir(exist_ok=True)
    grid = np.vstack([r for r in rows if r is not None])
    pixels = np.rint(np.clip(grid, 0, 1)*255).astype('u1')
    if not cv2.imwrite(str(out/'curves.png'), pixels[..., ::-1]):
        raise OSError('Could not write study crops')
