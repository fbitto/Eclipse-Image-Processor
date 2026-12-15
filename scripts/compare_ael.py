"""Compare native float layers against a separate AEL checkout on PYTHONPATH."""
import argparse
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ael import filterbank as ref
from ael.geometry import EclipseGeometry
from core.ael_achf import ael_achf_layer
from core.ael_nafe import nafe_layer
from core.ael_wow import ael_wow_layer
from core.nrgf import nrgf_layer
from core.radial_continuous import rhef_continuous_normalize


def compare(name, local, upstream, valid):
    both = valid & np.isfinite(local) & np.isfinite(upstream)
    mismatch = np.count_nonzero(np.isfinite(local) != np.isfinite(upstream))
    error = np.abs(local[both].astype(float) - upstream[both])
    print(f'{name:26} {error.size:7} {mismatch:7} {error.mean():10.3g} {error.max():10.3g}')


def compare_large_rings():
    geometry = EclipseGeometry((768, 768), (383.25, 383.75), 180.)
    r = geometry.radius_map()
    pa = geometry.pa_map()
    image = (1 + .25*np.cos(np.deg2rad(3*pa) + r/60)) / np.maximum(r/180, 1)**3
    for case, gap in [('inner', r < 220), ('middle', (r > 240) & (r < 290))]:
        m = (r > 180) & ~(gap & (pa > 20) & (pa < 125))
        a = np.where(m, image, np.nan).astype(np.float32)
        b = ref.make_filter('nrgf', a, m, geometry)[0]
        for mode in ('chain', 'chain_anchored', 'ael_161'):
            p = dict(sx=383.25, sy=383.75, sr=180., nrgf_partial_annuli=mode)
            local = nrgf_layer(a, p, m, targets=m)[0]
            compare(case + ' ' + mode, local, b, m)
            if mode == 'ael_161':
                np.testing.assert_array_equal(local, b)


def main():
    geometry = EclipseGeometry((320, 384), (176.25, 155.75), 32.)
    p = dict(sx=176.25, sy=155.75, sr=32.)
    r = geometry.radius_map()
    pa = geometry.pa_map()
    angle = np.deg2rad(pa)
    signal = (1 + .18*np.cos(5*angle) + .015*np.sin(37*angle))
    signal += np.random.default_rng(42).normal(0, .002, r.shape)
    image = (signal / np.maximum(r/32, 1)**2).astype(np.float32)
    for case in ('disk', 'offset', 'gap', 'flat'):
        m = r > 32
        if case == 'offset':
            y, x = np.indices(m.shape)
            m &= np.hypot(y - 155.75, x - 187.25) > 40
        elif case != 'disk':
            m &= ~((pa > 45) & (pa < 100))
        a = np.where(m, .3 if case == 'flat' else image, np.float32(np.nan))
        print(case, '                   common   masks        MAE        max')

        def check(name, layer, **options):
            for edges in (('unbiased', 'classic') if name.startswith('achf_iso') else ('unbiased',)):
                try:
                    b = ref.make_filter(name, a, m, geometry, edges=edges, **options)[0]
                except ValueError as exc:
                    if case != 'flat':
                        raise
                    print(name, edges, 'AEL:', exc, 'local finite:', np.isfinite(layer).sum())
                    continue
                compare(name + ' ' + edges, layer, b, m)
                if name == 'wow_edge_aware':
                    np.testing.assert_array_equal(layer, b)
                if name.startswith('achf_iso') and edges == 'unbiased':
                    updated = ael_achf_layer(a, p['sx'], p['sy'], p['sr'], m,
                                             variant=name.replace('achf_', 'ael_'),
                                             parameters={'edges': edges})[0]
                    compare(name + ' updated', updated, b, m)
                    np.testing.assert_array_equal(updated, b)

        check('nrgf', nrgf_layer(a, p, m, targets=m)[0])
        if case != 'flat':
            anchored = nrgf_layer(a, dict(p, nrgf_partial_annuli='chain_anchored'), m, targets=m)[0]
            compare('nrgf EIP anchored', anchored, ref.make_filter('nrgf', a, m, geometry)[0], m)
        check('rhef', rhef_continuous_normalize(a, r, valid=m, reference_precision=True,
                                                position_angles=pa))
        check('wow_edge_aware', ael_wow_layer(a, p, m)[0])
        for variant in ('iso_01', 'iso_04', 'angular_4'):
            layer = ael_achf_layer(a, p['sx'], p['sy'], p['sr'], m, variant='ael_'+variant)[0]
            check('achf_'+variant.replace('angular_', 'angular'), layer)
        if case != 'flat':
            check('nafe', nafe_layer(a, p, m, targets=m)[0])


def compare_tiff(path, geometry):
    """Native mono TIFF, observed positive pixels outside the given reference disk."""
    import tifffile

    a = tifffile.imread(path).astype(np.float32)
    if a.ndim != 2:
        raise ValueError('Expected a single linear luminance plane')
    cx, cy, radius = geometry
    g = EclipseGeometry(a.shape, (cx, cy), radius)
    m = np.isfinite(a) & (a > 0) & (g.radius_map() > radius)
    for name in ('wow_edge_aware', 'nrgf', 'achf_iso_04', 'achf_iso_01'):
        if name == 'wow_edge_aware':
            local = ael_wow_layer(a, dict(sx=cx, sy=cy, sr=radius), m)[0]
        elif name == 'nrgf':
            params = dict(sx=cx, sy=cy, sr=radius, nrgf_partial_annuli='ael_161')
            local = nrgf_layer(a, params, m, targets=m)[0]
        else:
            local = ael_achf_layer(a, cx, cy, radius, m, variant=name.replace('achf_', 'ael_'),
                                   parameters={'edges': 'unbiased'})[0]
        reference = ref.make_filter(name, a, m, g)[0]
        compare(name, local, reference, m)
        np.testing.assert_array_equal(local, reference)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tiff', type=Path)
    parser.add_argument('--geometry', nargs=3, type=float, metavar=('X', 'Y', 'RADIUS'))
    args = parser.parse_args()
    if args.tiff and args.geometry:
        compare_tiff(args.tiff, args.geometry)
    elif args.tiff or args.geometry:
        parser.error('Supply both --tiff and --geometry for a real-image comparison')
    else:
        main()
        compare_large_rings()
