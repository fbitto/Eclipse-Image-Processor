"""Measure radial layer opacity with EIP's blend and PSB routines, outside the app.

Run without arguments for synthetic checks. An optional local master adds a
native crop comparison using the benchmark's NRGF, FNRGF and guided WOW settings.
All image files created by this study live in a temporary directory.
"""
import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import main  # Configure the native thread pools before importing NumPy.
import numpy as np

from core.export_crop import ExportCrop
from core.layer_engine import blend
from core.layer_package import LayerPackage, PackageLayer
from core.presentation import quantize_u16
from core.psb_export import export_psb_layers
from core.radial_profile import opacity_curve


# Deliberately strong test curve. Radii in reference solar radii, weights in [0,1].
POINTS = ((1., .2), (1.3, .6), (2., 1.), (4., .75), (6., .3))
profile = opacity_curve(POINTS)


def radial_mask(shape, geometry):
    """Reference uint16 mask in native (H,W) coordinates, calculated in row strips."""
    cx, cy, radius = geometry
    mask = np.empty(shape, np.uint16)
    x = np.arange(shape[1]) - cx
    for start in range(0, shape[0], 64):
        block = mask[start:start+64]
        y = np.arange(start, start + len(block))[:, None] - cy
        block[:] = quantize_u16(profile(np.hypot(x, y) / radius))
    return mask


def synthetic():
    shape = (191, 257)
    geometry = (122.25, 99.75, 22.5)
    crop = ExportCrop(37, 22, 185, 140)
    mask = radial_mask(shape, geometry)
    cx, cy, radius = geometry
    local = radial_mask((crop.height, crop.width), (cx-crop.x, cy-crop.y, radius))
    np.testing.assert_array_equal(local, crop.cut(mask))
    np.testing.assert_allclose(profile(np.array(POINTS)[:, 0]), np.array(POINTS)[:, 1])
    rng = np.random.default_rng(74)
    alpha = rng.choice(np.array([0, 32768, 65535], np.uint16), size=shape)
    base = quantize_u16(rng.random(shape))
    layers = []

    def add(mode, pixels, coverage, amount, weight):
        name = f'{len(layers):02d}_{mode}'
        row = dict(name=name, file=name+'.tif', mode=mode, visible=True,
                   opacity_255=amount, opacity=amount/255)
        if weight is not None:
            row['mask_file'] = name+'_MASK.tif'
        layers.append(PackageLayer(row, (pixels,)*3, coverage, weight))

    add('Normal', base, np.full(shape, 65535, np.uint16), 255, None)
    composite = base / 65535.
    for i, mode in enumerate(('Multiply', 'Overlay', 'Linear Light')):
        pixels = quantize_u16(rng.random(shape))
        weight = quantize_u16((mask/65535.)**(i+1))
        add(mode, pixels, alpha, 102, weight)
        original = blend(composite, pixels/65535., alpha/65535., mode, .4)
        for factor, expected in ((0., composite), (1., original)):
            actual = blend(composite, pixels/65535., alpha/65535.*factor, mode, .4)
            np.testing.assert_array_equal(actual, expected)
        mixed = blend(composite, pixels/65535., alpha/65535.*(weight/65535.), mode, .4)
        np.testing.assert_array_equal(mixed[alpha == 0], composite[alpha == 0])
        np.testing.assert_allclose(mixed, composite+(original-composite)*(weight/65535.),
                                   rtol=0, atol=1e-15)
        composite = mixed
        flat = blend(np.full(2, .4), np.full(2, .5), np.array([.2, 1.]), mode, .4)
        print(mode, 'flat base at 20% and 100% of opacity', flat)
    merged = np.repeat(quantize_u16(composite)[..., None], 3, axis=2)
    package = LayerPackage(shape, layers, merged, dict(shape=shape, layers=[v.record for v in layers]))
    with tempfile.TemporaryDirectory() as folder:
        report = export_psb_layers(package, Path(folder)/'probe.psb')
        if not report['exact_composite'] or len(report['layers']) != len(layers):
            raise AssertionError('PSB verification failed')
        print('Three separate PSB masks, channel data and merged pixels verified.')


def compare_master(path):
    from scripts.benchmark_layers import FilterWorker, LayerEngine, load_source, prepare_parameters, recipe
    from core.layer_engine import opacity, requests
    from core.presentation import psb_base, psb_presentation_settings

    source = load_source(str(path), None, None)
    a = source['full']
    if a.shape != (4587, 5810):
        raise ValueError('This comparison uses the 5810 × 4587 reference master.')
    p = recipe(source, ['nrgf', 'fnrgf', 'wow'])
    p.update(valid_mask=np.isfinite(a), statistics_mask=source['coverage'],
             nrgf_opacity=40, fnrgf_opacity=40, wow_opacity=10)
    p = prepare_parameters(p, a.shape, source['preview'].shape, a.shape)
    crop = ExportCrop(2144, 1718, 2048, 1536, 'first')
    image = crop.cut(a)
    params = crop.prepare(p, image)
    engine, worker = LayerEngine(), FilterWorker()
    engine.prepare(worker, image, params)
    rgb = crop.cut(source['rgb']) if source['rgb'] is not None else None
    display = psb_presentation_settings(image, params['valid_mask'], rgb=rgb, params=params)
    base, _ = psb_base(image, params, display, rgb)
    geometry = params['sx'], params['sy'], params['sr']
    weight = radial_mask(image.shape, geometry)/65535.
    y, x = np.ogrid[:image.shape[0], :image.shape[1]]
    r = np.hypot(x-geometry[0], y-geometry[1]) / geometry[2]
    print('Local solar reference', geometry)
    for name, variant, settings, active in requests(params):
        layer = engine.layer(worker, image, settings, name, variant, calculate=False)
        pixels = layer['image']/65535.
        alpha = layer['alpha']/65535.
        amount = opacity(name, settings, active)
        uniform = blend(base, pixels, alpha, layer['mode'], amount)
        varied = blend(base, pixels, alpha*weight, layer['mode'], amount)
        candidates = {'opacity': varied}
        if layer['mode'] == 'Multiply':
            # Alternative: attenuate the excursion from mid-grey before blending.
            # Test a second quantization as required by a stored 16-bit channel.
            detail = quantize_u16(.5 + weight*(pixels-.5))/65535.
            candidates['pivot'] = blend(base, detail, alpha, layer['mode'], amount)
        for low, high in ((1.05, 1.25), (1.9, 2.1), (3., 3.5)):
            valid = (r >= low) & (r < high) & (alpha > 0) & np.isfinite(base)
            for kind, candidate in candidates.items():
                sample = (candidate[valid]-uniform[valid])*100
                print(f'{name} {kind} {low}–{high} R, n={sample.size}, mean difference '
                      f'{sample.mean():+.5f} pp, mean absolute {np.abs(sample).mean():.5f} pp')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master', type=Path, nargs='?')
    args = parser.parse_args()
    synthetic()
    if args.master:
        compare_master(args.master)
