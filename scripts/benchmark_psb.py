"""Time a verified RGB16 PSB export in a fresh process, including masks and merged RGB.

The default 3072 x 2048 case writes about 350 MB. The optional 10242 x 7169
case writes over 4 GB and needs about 6 GB of temporary space with spooling.
"""
import argparse
from pathlib import Path
import sys
import tempfile
from threading import Event, Thread
import time

import numpy as np
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.layer_package import LayerPackage, PackageLayer
from core.memory import MemoryBudget
from core.parallelism import filter_budget
from core.psb_export import export_psb_layers


def build_package(shape):
    rng = np.random.default_rng(42)

    def plane():
        return rng.integers(65536, size=shape, dtype=np.uint16)

    alpha = plane()
    layers = []
    for i in range(5):
        record = dict(name=str(i), mode='Overlay', opacity_255=90, visible=True, mask_file=f'{i}.tif')
        layers.append(PackageLayer(record, (plane(),) * 3, alpha, plane()))
    merged = rng.integers(65536, size=(*shape, 3), dtype=np.uint16)
    return LayerPackage(shape, layers, merged, dict(layers=[layer.record for layer in layers], shape=shape))


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--large', action='store_true', help='Use the 10242 x 7169 canvas')
    parser.add_argument('--mode', choices=('auto', 'disk', 'memory'), default='auto')
    parser.add_argument('--workers', type=int, default=4, help='Maximum concurrent codec workers')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')
    package = build_package((7169, 10242) if args.large else (2048, 3072))
    spool = dict(auto=None, disk=True, memory=False)[args.mode]
    budget = MemoryBudget()
    budget.track(package.combined)
    for layer in package.layers:
        budget.track(*layer.rgb, layer.alpha, layer.mask)
    process = psutil.Process()
    stop = Event()
    initial = peak = process.memory_info().rss

    def sample():
        nonlocal peak
        while not stop.wait(.02):
            peak = max(peak, process.memory_info().rss)

    with tempfile.TemporaryDirectory() as folder, filter_budget(args.workers):
        target = Path(folder) / 'benchmark.psb'
        monitor = Thread(target=sample)
        monitor.start()
        try:
            start = time.perf_counter()
            export_psb_layers(package, target, memory=budget, disk_backed=spool)
            elapsed = time.perf_counter() - start
        finally:
            stop.set()
            monitor.join()
        if budget.reserved or list(target.parent.iterdir()) != [target]:
            raise RuntimeError('PSB export left reservations or temporary files behind')
        print(f'{args.mode} | {target.stat().st_size:,} bytes | {elapsed:.3f} s | '
              f'Peak RSS {peak / 2**20:.1f} MiB | Growth {(peak-initial) / 2**20:.1f} MiB')


if __name__ == '__main__':
    run()
