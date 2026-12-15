"""Research only. Compare EIP detail layers with and without AEL 1.6.1 inner zones.

Put the independent AEL checkout on PYTHONPATH. Input is a linear mono or
channel-last RGB TIFF. Coordinates and radii are native pixels on that canvas.
"""
import argparse
from functools import partial
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
import tifffile

from ael import gates
from ael.geometry import EclipseGeometry
from ael.zones import inner_zones, zones_preview

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.ael_achf import AEL_PRESETS, achf_isotropic, ael_achf_layer
from core.ael_wow import ael_wow_layer, wow_edge_aware


def luminance(a):
    return a if a.ndim == 2 else (a[..., 0] + 2*a[..., 1] + a[..., 2])/4


def evaluate(image, support, geometry, core, valid):
    x, y = geometry.sun_xy
    radius = geometry.sun_radius_px
    layers = {}
    rings = {}
    for name in ('wow', 'ael_iso_04', 'ael_iso_01'):
        if name == 'wow':
            layer, _ = ael_wow_layer(image, dict(sx=x, sy=y, sr=radius), support)
        else:
            layer, _ = ael_achf_layer(image, x, y, radius, support, variant=name,
                                      parameters={'edges': 'unbiased'})
        observed = support & np.isfinite(layer)
        layers[name] = (np.where(observed, layer, np.nan), observed.astype(np.float32))
        rings[name] = gates.gramophone(layer, observed, geometry)
        print(name, 'rings', rings[name]['verdict'], flush=True)
    limit = gates.inner_limit(layers, core, geometry, valid=valid)
    print('Inner limit', limit['verdict'])
    for name, result in limit['layers'].items():
        print(name, result['verdict'], result['failures'], result['warnings'])
    return dict(inner_limit=limit, rings=rings)


def edge_sensitivity(image, support, geometry):
    """Measure raw filter artefacts by withholding an extra 80 px of real corona."""
    def isotropic(a, mask, *, preset):
        return achf_isotropic(a, mask, geometry, sigmas=preset['sigmas'],
                              outer_sigma=preset['outer_sigma'], edges='unbiased')[0]

    operators = {'wow': wow_edge_aware}
    for name in ('ael_iso_04', 'ael_iso_01'):
        operators[name] = partial(isotropic, preset=AEL_PRESETS[name])
    results = {}
    for name, operator in operators.items():
        result = gates.false_hole(operator, image, support, geometry)
        print(name, 'false hole', result['absolute'], result['failures'])
        results[name] = result
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--false-hole', action='store_true',
                        help='Also measure raw detail sensitivity to an artificial edge')
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    for name in ('sun', 'moon'):
        parser.add_argument('--'+name, nargs=3, type=float, required=True, metavar=('X', 'Y', 'R'))
    args = parser.parse_args()
    a = tifffile.imread(args.source).astype(np.float32)
    if a.ndim != 2 and not (a.ndim == 3 and a.shape[-1] == 3):
        parser.error('Expected linear mono or RGB data')
    lum = luminance(a)
    geo = EclipseGeometry(lum.shape, tuple(args.sun[:2]), args.sun[2],
                          tuple(args.moon[:2]), args.moon[2])
    valid = np.isfinite(lum) & (lum > 0) & (geo.radius_map(which='moon') > args.moon[2])
    zones = inner_zones(a, valid, geo)
    args.output.mkdir(parents=True, exist_ok=False)
    Image.fromarray(zones_preview(zones, lum)).save(args.output/'inner_limit_map.png')
    np.save(args.output/'classes.npy', zones.classes)
    for warning in zones.info['warnings']:
        print(warning)
    clean = luminance(zones.clean)
    support = zones.support(valid) & np.isfinite(clean) & (clean > 0)
    report = dict(sun=args.sun, moon=args.moon, zones=zones.info,
                  original=evaluate(lum, valid, geo, zones.core, valid),
                  protected=evaluate(clean, support, geo, zones.core, valid))
    if args.false_hole:
        report['false_hole'] = edge_sensitivity(clean, support, geo)
    (args.output/'report.json').write_text(json.dumps(report, indent=2, default=lambda x: x.tolist()))


if __name__ == '__main__':
    main()
