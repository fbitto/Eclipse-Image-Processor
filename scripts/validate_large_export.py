"""Replay roadmap 04 on a synthetic 10242 × 7169 RGB master with automatic limits.

Use a new local directory per run. The synthetic input is retained even on a
refusal. Allow 35 GiB free for the graded run. Run without --graded first.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from threading import Event
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.benchmark_layers import digest, recipe  # Initializes CPU settings before NumPy.

import numpy as np
from PIL import Image
import psutil
from psd_tools.constants import Resource
import tifffile

from config import APP_VERSION
from core.background import sample_grid
from core.diagnostics import diagnostic_job, startup
from core.export import export_images
from core.export_crop import ExportCrop
from core.export_estimate import forecast
from core.layer_engine import LayerEngine, requests
from core.pipeline import prepare_parameters
from core.psb_export import _channel_matches
from core.psb_stream import check_composite, read_document
from core.radial_profile import layer_mask
from gui.background_tasks import load_source


def synthetic_master(path, shape=(7169, 10242)):
    """Linear float32 RGB in native pixels. The lunar disk and gaps are unobserved."""
    h, w = shape
    cx, cy, radius = .53 * w, .49 * h, .065 * h
    rng = np.random.default_rng(42)
    rgb = tifffile.memmap(path, shape=(h, w, 3), dtype=np.float32, photometric='rgb')
    x = np.arange(w)[None, :]
    for first in range(0, h, 128):
        block = rgb[first:first + 128]
        y = np.arange(first, first + len(block))[:, None]
        r = np.hypot(x - cx, y - cy) / radius
        angle = np.arctan2(y - cy, x - cx)
        rays = 1 + .26 * np.cos(14 * angle + .2 * r) + .09 * np.cos(57 * angle)
        sky = .008 + .004 * x / w + .002 * y / h
        block[:] = (sky + rays / np.maximum(r, 1)**3)[..., None] * [1., .98, .94]
        block += rng.normal(0., .0003, block.shape)
        block[..., 0] += 2 * np.exp(-((r - 1.012) / .012)**2) * np.maximum(0., np.cos(9 * angle))
        missing = (r < 1) | (x < 19) | (x >= w - 31) | (y < 13) | (y >= h - 29)
        for u, v in ((.25, .6), (.77, .31)):
            missing |= np.hypot(x - w*u, y - h*v) < .006 * h
        block[missing] = np.nan
    rgb.flush()
    return cx, cy, radius


def filter_parameters(circle, shape, preview_shape, normalization='revised'):
    params = recipe(dict(circle=circle), [])
    params['normalization_mode'] = normalization
    keys = [variant or name for name, variant, *_ in requests(params)]
    assert len(keys) == 10
    profiles = {key: dict(enabled=True, points=[[1., 1 - .03*i], [2., .84 - .04*i],
                                               [4., .29 + .03*i], [6., .10 + .02*i]])
                for i, key in enumerate(keys)}
    params['radial_profiles'] = profiles
    return prepare_parameters(params, shape, preview_shape, shape)


@contextmanager
def measure_export(memory, source_path):
    """Sample the live job without changing its budget or holding files open."""
    process = psutil.Process()
    stop = Event()
    peaks = dict(rss=0, reserved=0, tracked_plus_reserved=0, destination=0)

    def sample():
        while True:
            final = stop.wait(.05)
            peaks['rss'] = max(peaks['rss'], process.memory_info().rss)
            with memory.lock:
                peaks['reserved'] = max(peaks['reserved'], memory.reserved)
                peaks['tracked_plus_reserved'] = max(peaks['tracked_plus_reserved'], memory.used)
            try:
                total = sum(p.stat().st_size for p in source_path.parent.rglob('*')
                            if p != source_path and p.is_file())
            except FileNotFoundError:
                pass  # A staged file was published or removed during this scan.
            else:
                peaks['destination'] = max(peaks['destination'], total)
            if final:
                break

    with ThreadPoolExecutor(max_workers=1) as pool:
        monitor = pool.submit(sample)
        try:
            yield
        finally:
            stop.set()
            monitor.result()
            print('SAMPLED_PEAK_BYTES', json.dumps(peaks), flush=True)


def run(folder, graded, normalization='revised', crop=None, *, contrast=False, limb_width=0):
    if not __debug__:
        raise RuntimeError('Run validation without -O so all verification checks are enabled')
    folder = folder.absolute()
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / 'synthetic.tif'

    def report(_, category, message):
        print(category, message.replace(str(folder), '<destination>'), flush=True)

    startup(report, APP_VERSION)
    circle = synthetic_master(path)
    source = load_source(str(path), circle, None)
    mono, rgb = source['full'], source['rgb']
    original = digest(mono), digest(rgb)
    valid = np.isfinite(mono)
    params = filter_parameters(circle, mono.shape, source['preview'].shape, normalization)
    if limb_width:
        # The generator has a known circular gap. Leave observed pixels
        # between it and the NRGF cutoff to exercise a real alpha transition.
        params.update(limb=dict(mode='contour', axes=[*circle, circle[2], 0.]),
                      limb_width_px=limb_width, nrgf_rad=11)
    if contrast:
        params['radial_contrast'] = dict(
            nrgf=dict(enabled=True, points=[[1., .2], [1.3, .6], [2., 1.], [4., .75], [6., .3]]),
            fnrgf=dict(enabled=True, points=[[1., .8], [2., .45], [3., 1.]]))
    params.update(valid_mask=valid, statistics_mask=valid)
    display = {}
    background = None
    if graded:
        background = dict(geometry=circle, radius=2., grid=15, points=sample_grid(mono.shape, circle, 2., 15))
        display['neutral_grade'] = dict(corona_temperature=.22, sky_temperature=-.46, sky_level=.79,
                                        rgb_offsets=[.33, -.15, -.22, .15], rgb_protect_edge=True,
                                        atmospheric_gradient=dict(strength=.3, angle=10))
    engine = LayerEngine()
    print('Synthetic', mono.shape, circle, 'observed', valid.mean(), 'graded', graded,
          'normalization', normalization)
    print(forecast(engine, mono, params, True, 'psb', folder, crop=crop, snapshot=bool(crop),
                   grades=2 if graded else 0, prominences=graded, grade_radius=circle[2]))
    start = time.perf_counter()
    try:
        with measure_export(engine.memory, path), diagnostic_job(report, 'Synthetic'):
            export_images(mono, params, display, str(folder / 'proof.tif'), str(path),
                          source_rgb=rgb, original_rgb=rgb, input_state='linear', layer_cache=engine,
                          export_layers=True, layers_format='psb', warmth_background=background, crop=crop,
                          export_prominences=graded, prominence_exposure_ev=3., prominence_saturation=.4,
                          prominence_contrast=1.25, prominence_edge_softness=10.)
    finally:
        print('Elapsed', time.perf_counter() - start, 'reserved', engine.memory.reserved,
              'pins', len(engine.memory.pins), flush=True)
        assert not engine.memory.reserved and not engine.memory.pins
        assert original == (digest(mono), digest(rgb))
        assert not list(folder.glob('.eclipse-export-*'))
        assert not list(folder.glob('.eclipse-planes-*'))
    if crop:
        mono, rgb = crop.cut(mono), crop.cut(rgb)
        params = crop.parameters(params)
    verify(folder, mono, rgb, graded, params)


def verify(folder, mono, rgb, graded, params):
    psb = folder / 'proof_PS_layers.psb'
    with tifffile.TiffFile(folder / 'proof.tif') as tif:
        profile = tif.pages[0].tags[34675].value
        pixels = tif.asarray()
    assert pixels.shape == rgb.shape and pixels.dtype == np.uint16
    doc = read_document(psb, mono.shape)
    check_composite(doc._record.image_data.data, pixels, 64)
    print('TIFF pixel SHA-256', digest(pixels))
    del pixels
    assert profile and profile == doc.image_resources.get_data(Resource.ICC_PROFILE)
    assert len(doc) == (18 if graded else 15)
    masks = [layer.mask for layer in doc if layer.has_mask()]
    assert len(masks) == (13 if graded else 10)
    assert all(mask.bbox == (0, 0, *mono.shape[::-1]) and not mask.disabled for mask in masks)
    def mask_channel(layer):
        return next(c for i, c in zip(layer._record.channel_info, layer._channels) if int(i.id) == -2)

    # Compare against full native planes independently of the writer's row reads.
    for layer, (name, variant, settings, _) in zip(list(doc)[3:13], requests(params), strict=True):
        expected = layer_mask(settings, variant or name, mono.shape)
        assert _channel_matches(mask_channel(layer), expected), layer.name
    del expected
    with Image.open(folder / 'proof_preview.jpg') as preview:
        preview.load()
        assert preview.mode == 'RGB' and preview.size == mono.shape[::-1]
        assert preview.info['icc_profile'] == profile
    sources = folder / 'proof_sources'
    for suffix, expected in (('LINEAR_L_float32', mono), ('LINEAR_RGB_float32', rgb),
                             ('VALID', np.isfinite(mono).astype(np.uint8) * 255)):
        data = tifffile.imread(sources / f'synthetic_{suffix}.tif')
        assert data.shape == expected.shape and data.dtype == expected.dtype
        for y in range(0, len(data), 64):
            assert np.array_equal(data[y:y+64], np.nan_to_num(expected[y:y+64]))
        del data
    if graded:
        folder = folder / 'proof_prominences'
        mask = tifffile.imread(folder / 'PROMINENCES_MASK.tif')
        assert mask.shape == mono.shape and mask.any() and _channel_matches(mask_channel(doc[-1]), mask)
        with tifffile.TiffFile(folder / 'PROMINENCES.tif') as tif:
            assert tif.pages[0].shape == rgb.shape and tif.pages[0].dtype == np.uint16
    print('Verified', len(doc), 'layers, PSB bytes', psb.stat().st_size)


if __name__ == '__main__':
    sys.stdout.reconfigure(errors='backslashreplace', line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--graded', action='store_true')
    parser.add_argument('--normalization', choices=('revised', 'compatible'), default='revised',
                        help='Use the roadmap reference (revised) or the GUI default (compatible)')
    parser.add_argument('--crop-first', nargs=4, type=int, metavar=('X', 'Y', 'WIDTH', 'HEIGHT'),
                        help='Load the full master and calculate filters on this native rectangle')
    parser.add_argument('--contrast', action='store_true', help='Exercise independent NRGF and FNRGF contrast curves')
    parser.add_argument('--limb-width', type=float, default=0, help='Test the inner transition in native pixels')
    args = parser.parse_args()
    crop = ExportCrop(*args.crop_first, mode='first') if args.crop_first else None
    run(args.folder, args.graded, args.normalization, crop, contrast=args.contrast, limb_width=args.limb_width)
