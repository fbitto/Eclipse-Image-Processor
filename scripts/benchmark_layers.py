"""Run one cold native filter batch. Use a fresh process for every sample.

Example: python scripts/benchmark_layers.py /path/to/226FFT_EIP_aesthetic.fits
Add --layers nafe wow to measure a pair. The recipe reconstructs the December
2026 handoff and is independent of saved GUI preferences. Never writes images.
"""
import argparse
from contextlib import ExitStack, suppress
import hashlib
import json
from pathlib import Path
import sys
from threading import Event, Thread
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main  # Apply the application's CPU settings before importing NumPy.
import numpy as np
import psutil

from core.diagnostics import diagnostic_job
from core.filters import FilterWorker
from core.layer_engine import LayerEngine, requests
from core.pipeline import prepare_parameters
from gui.background_tasks import load_source


def recipe(source, selected):
    x, y, radius = source['circle']
    p = dict(sx=x, sy=y, sr=radius, normalization_mode='revised',
             fnrgf_str=100, fnrgf_ord=3, fnrgf_seg=32, fnrgf_cut=0, fnrgf_rad=10,
             fnrgf_rmax=60, fnrgf_nbins=100, fnrgf_mode='legacy',
             rhef_str=100, rhef_rad=10, rhef_mode='continuous', rhef_upsilon=35,
             rhef_bin_px=2., mgn_str=100, mgn_gam=320,
             mgn_sigmas=(1.25, 2.5, 5., 10., 20., 40.), achf_str=100,
             wow_mode='ael_bilateral', wow_noise_reduction=3, wow_native_scales=True,
             wow_scales=8, nrgf_partial_annuli='ael_161')
    variants = dict(ael_iso_01=dict(edges='unbiased', opacity=50),
                    ael_iso_04=dict(edges='unbiased'), ael_angular_4={})
    names = ('rhef', 'mgn', 'fnrgf', 'tangential', 'nrgf', 'nafe', 'wow')
    selected = set(selected or (*names, *variants))
    unknown = selected.difference(names, variants)
    if unknown:
        raise ValueError(f'Unknown layers: {sorted(unknown)}')
    for name in names:
        p[name + '_enabled'] = name in selected
    for name, options in variants.items():
        options['enabled'] = name in selected
    p['achf_enabled'] = bool(selected.intersection(variants))
    p['achf_variants'] = dict(adaptive=dict(enabled=False), **variants)
    return p


def digest(array):
    return hashlib.sha256(np.ascontiguousarray(array)).hexdigest()


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--layers', nargs='+')
    parser.add_argument('--circle', type=float, nargs=3, metavar=('X', 'Y', 'R'))
    parser.add_argument('--crop-first', type=int, nargs=4, metavar=('X', 'Y', 'W', 'H'))
    parser.add_argument('--workers', type=int, help='Cap isolated NAFE levels or guided WOW block workers')
    parser.add_argument('--wow-noise', type=float, default=3.)
    trace = parser.add_mutually_exclusive_group()
    trace.add_argument('--trace-arrays', type=Path, help='Write named array lifetimes to a new JSONL file')
    trace.add_argument('--native-trace', type=Path, help='Write a separate allocation capture (optional Memray)')
    parser.add_argument('--curve-edit', choices=('nafe', 'wow'),
                        help='Also time a native cached composition after changing radial opacity')
    args = parser.parse_args()
    if args.trace_arrays and args.layers not in (['nafe'], ['wow']):
        parser.error('--trace-arrays requires --layers nafe or --layers wow in isolation')
    if args.workers is not None:
        from core import ael_nafe, ael_wow
        limits = {'nafe': ael_nafe.MAX_LEVEL_WORKERS, 'wow': ael_wow.MAX_BLOCK_WORKERS}
        if not args.layers or len(args.layers) != 1 or not 1 <= args.workers <= limits.get(args.layers[0], 0):
            parser.error('--workers requires isolated NAFE (1–8) or WOW (1–4)')
    if not 0 <= args.wow_noise <= 5:
        parser.error('--wow-noise must be in [0,5]')
    source = load_source(str(args.source), args.circle, None)
    a = source['full']
    control = recipe(source, args.layers)
    control['wow_noise_reduction'] = args.wow_noise
    if args.curve_edit and not control[args.curve_edit + '_enabled']:
        parser.error('--curve-edit requires its layer to be enabled')
    print('RECIPE', json.dumps(control, sort_keys=True))
    control.update(valid_mask=np.isfinite(a), statistics_mask=source['coverage'])
    params = prepare_parameters(control, a.shape, source['preview'].shape, a.shape)
    if args.crop_first:
        from core.export_crop import ExportCrop
        crop = ExportCrop(*args.crop_first, mode='first')
        a = crop.cut(a)
        params = crop.prepare(params, a)
    original = digest(source['full'])
    print('INPUT', json.dumps(dict(master=source['full'].shape, crop=args.crop_first,
          valid_fraction=float(params['valid_mask'].mean()), worker_cap=args.workers,
          available=psutil.virtual_memory().available)))
    engine, worker = LayerEngine(), FilterWorker()
    process = psutil.Process()
    stop = Event()
    initial = peak = process.memory_info().rss

    def sample():
        nonlocal peak
        while not stop.wait(.02):
            peak = max(peak, process.memory_info().rss)

    def report(_, category, message):
        print(f'[{category}] {message}', flush=True)

    def swap():
        with suppress(OSError, NotImplementedError):
            return psutil.swap_memory().used

    before = swap()
    monitor = Thread(target=sample)
    with diagnostic_job(report, 'Benchmark'), ExitStack() as stack:
        if args.workers is not None:
            from unittest.mock import patch
            if args.layers == ['nafe']:
                preferred = ael_nafe.preferred_workers
                stack.enter_context(patch.object(ael_nafe, 'preferred_workers',
                    lambda *a: min(args.workers, preferred(*a))))
            else:
                stack.enter_context(patch.object(ael_wow, 'MAX_BLOCK_WORKERS', args.workers))
        if args.trace_arrays:
            from scripts.research.filter_buffers import trace_arrays
            inputs = dict(source, input_valid=control['valid_mask'])
            stack.enter_context(trace_arrays(args.trace_arrays, inputs, params))
        if args.native_trace:
            import memray
            stack.enter_context(memray.Tracker(args.native_trace, native_traces=True))
        monitor.start()
        try:
            start, cpu = time.perf_counter(), time.process_time()
            engine.prepare(worker, a, params)
            elapsed = time.perf_counter() - start
            cpu = (time.process_time() - cpu) / elapsed / (psutil.cpu_count() or 1)
            final_rss = process.memory_info().rss
        finally:
            stop.set()
            monitor.join()
    peak = max(peak, final_rss)
    print('RESULT', json.dumps(dict(seconds=elapsed, cpu_percent=100*cpu,
          rss_start=initial, rss_peak=peak, incremental_bytes_per_pixel=(peak-initial)/a.size,
          swap_before=before, swap_after=swap(), shape=a.shape, missing=int(a.size-params['valid_mask'].sum()),
          rss_end=final_rss, tracked_end=engine.memory.used,
          reserved_end=engine.memory.reserved, pins_end=len(engine.memory.pins))))
    for name, variant, settings, _ in requests(params):
        layer = engine.layer(worker, a, settings, name, variant, calculate=False)
        print('HASH', variant or name, digest(layer['image']), digest(layer['alpha']))
    print('FINAL', digest(engine.render(worker, a, params, {})))
    if args.curve_edit:
        curve = dict(enabled=True, points=[[1., 1.], [2., .75], [4., .35], [6., .2]])
        edited = dict(params, radial_profiles={args.curve_edit: curve})
        start = time.perf_counter()
        if engine.prepare(worker, a, edited):
            raise RuntimeError('Opacity edit unexpectedly recalculated a filter')
        image = engine.render(worker, a, edited, {}, calculate=False)
        seconds = time.perf_counter() - start
        print('CURVE', json.dumps(dict(layer=args.curve_edit, seconds=seconds, hash=digest(image))))
    if digest(source['full']) != original:
        raise RuntimeError('Filter batch modified the source')


if __name__ == '__main__':
    run()
