"""Delivery A CPU benchmark for macOS/Linux. Run one workload per fresh process.

Example: python scripts/benchmark_cpu.py fnrgf --mp 2 > fnrgf.json
Use --source mono.tif --geometry X Y R for a native real image. Large synthetic
sizes are opt-in. RSS is the process high-water mark including input preparation.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
from threading import Event, Timer
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
             'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[name] = '1'

import cv2
import numpy as np
import tifffile

from core.cancellation import cancellation_scope, ProcessingCancelled
from core.export import export_images
from core.filters import FilterWorker
from core.layer_engine import LayerEngine
from core.parallelism import CPU_CORES, physical_memory_bytes
from core.presentation import PresentationCache

cv2.setNumThreads(min(2, CPU_CORES))
cv2.setUseOptimized(True)


def system_info(*command):
    try:
        return subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def scene(args):
    if args.source:
        image = tifffile.imread(args.source).astype(np.float32)
        if image.ndim != 2:
            raise ValueError('Expected a monochrome TIFF')
        return image, args.geometry
    h, w = {2: (1000, 2000), 24: (4000, 6000), 80: (8000, 10000)}[args.mp]
    sx, sy, sr = .48*w, .49*h, .16*h
    image = np.empty((h, w), np.float32)
    x = np.arange(w) - sx
    for start in range(0, h, 128):
        block = image[start:start+128]
        y = np.arange(start, start+len(block))[:, None] - sy
        r = np.hypot(x, y) / sr
        block[:] = (1 + .001*np.exp(-((y-.2*x)/8)**2)) / np.maximum(r, 1)**3
        block[(r < 1) | ((x < 0) & (y < 0))] = np.nan
    return image, (sx, sy, sr)


def event_loop_delay(image, params, display):
    """Maximum lateness of a 10 ms Qt heartbeat during a background stack render."""
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer, Qt

    app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    timer = QTimer()
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    ticks = [time.perf_counter()]

    def render():
        return LayerEngine().render(FilterWorker(), image, params, display)

    def heartbeat():
        ticks.append(time.perf_counter())
        if job.done():
            loop.quit()

    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(render)
        timer.timeout.connect(heartbeat)
        timer.start(10)
        loop.exec()
        timer.stop()
        return job.result(), max(0., max(np.diff(ticks)) - .010)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=['fnrgf', 'rhef', 'mgn', 'stack', 'opacity', 'mono', 'rgb',
                                         'tiff', 'psb', 'cancel', 'heartbeat', 'iso', 'iso_cancel'])
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--mp', type=int, choices=[2, 24, 80], default=2)
    inputs.add_argument('--source', type=Path)
    parser.add_argument('--geometry', type=float, nargs=3)
    args = parser.parse_args()
    if bool(args.source) != bool(args.geometry):
        parser.error('Supply --source and --geometry together')
    case = args.case
    image, (sx, sy, sr) = scene(args)
    params = dict(sx=sx, sy=sy, sr=sr, valid_mask=np.isfinite(image), layered_model=True,
                  normalization_mode='revised', fnrgf_enabled=case not in ('mgn', 'rhef'), fnrgf_str=100,
                  fnrgf_opacity=100, fnrgf_ord=3, fnrgf_seg=32, fnrgf_cut=0,
                  fnrgf_rad=10, fnrgf_rmax=60, fnrgf_nbins=100, fnrgf_mode='continuous',
                  rhef_enabled=case == 'rhef', rhef_str=100, rhef_rad=10, rhef_opacity=100,
                  rhef_mode='continuous', rhef_upsilon=35, rhef_bin_px=2.,
                  mgn_enabled=case not in ('fnrgf', 'rhef', 'cancel'), mgn_str=100,
                  mgn_gam=320, mgn_opacity=40, mgn_sigmas=(1., 2., 4.))
    if case in ('iso', 'iso_cancel'):
        variants = dict(adaptive=dict(enabled=False))
        for name in ('ael_iso_01', 'ael_iso_04'):
            variants[name] = dict(enabled=True, edges='unbiased', opacity=50)
        params.update(fnrgf_enabled=False, mgn_enabled=False, achf_enabled=True,
                      achf_variants=variants)
    display = dict(mode='log', strength=30)
    worker = FilterWorker()
    cache = PresentationCache()
    engine = LayerEngine()
    rgb = image[..., None] * np.array([1., .8, .6], np.float32) if case == 'rgb' else None
    if case == 'opacity':
        engine.prepare(worker, image, params)
    samples = []
    hits = 0
    before = system_info('sysctl', '-n', 'vm.swapusage')
    for index in range(6):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'result.tif'
            start = time.perf_counter()
            if case in ('mono', 'rgb'):
                pair = cache.base_u16(image, params, dict(scale=1.), rgb)
                if index and pair[0] is result:
                    hits += 1
                result = pair[0]
            elif case == 'opacity':
                params['mgn_opacity'] = 30 if index % 2 else 60
                result = engine.render(worker, image, params, display, calculate=False)
                if result is None:
                    raise RuntimeError('Opacity edit missed the prepared layers')
                hits += 1
            elif case in ('tiff', 'psb'):
                export_images(image, params, display, str(target), str(args.source or 'input.tif'),
                              export_layers=True, layers_format=case)
            elif case == 'heartbeat':
                result, delay = event_loop_delay(image, params, display)
            elif case in ('cancel', 'iso_cancel'):
                event = Event()
                def cancel():
                    nonlocal start
                    start = time.perf_counter()
                    event.set()
                timer = Timer(.5 if case == 'iso_cancel' else .02, cancel)
                timer.start()
                try:
                    with cancellation_scope(event):
                        LayerEngine().prepare(worker, image, params)
                except ProcessingCancelled:
                    pass
                else:
                    raise RuntimeError('Job completed before cancellation')
                finally:
                    timer.cancel()
                    timer.join()
                result = None
            else:
                result = LayerEngine().render(worker, image, params, display)
            samples.append(delay if case == 'heartbeat' else time.perf_counter() - start)
            if case in ('tiff', 'psb'):
                result = tifffile.imread(target)
                assert result.shape[:2] == image.shape and result.dtype == np.uint16
    metric = {'heartbeat': 'maximum Qt timer lateness', 'cancel': 'cancellation latency',
              'iso_cancel': 'cancellation latency'}
    return dict(case=case, metric=metric.get(case, 'wall time'), shape=image.shape,
                geometry=[sx, sy, sr], cold_s=samples[0],
                warm_s=samples[1:], median_s=statistics.median(samples[1:]),
                range_s=[min(samples[1:]), max(samples[1:])], cache_hits=hits,
                last_output_sha256=hashlib.sha256(result).hexdigest() if result is not None else None,
                peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss *
                               (1 if sys.platform == 'darwin' else 1024),
                swap_before=before, swap_after=system_info('sysctl', '-n', 'vm.swapusage'),
                model=system_info('sysctl', '-n', 'hw.model'), ram=physical_memory_bytes(),
                power_mode=[line.strip() for line in (system_info('pmset', '-g') or '').splitlines()
                            if 'powermode' in line],
                platform=platform.platform(), python=platform.python_version(),
                cpu_budget=CPU_CORES, opencv_threads=cv2.getNumThreads(),
                packages={p: version(p) for p in ('numpy', 'scipy', 'opencv-python', 'PySide6',
                                                   'psd-tools', 'tifffile', 'pillow')},
                numpy_config=np.show_config(mode='dicts'))


if __name__ == '__main__':
    with redirect_stdout(sys.stderr):
        report = main()
    print(json.dumps(report, indent=2))
