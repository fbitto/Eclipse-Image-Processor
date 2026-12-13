"""Admission control for image jobs. Estimates are bytes, not a hard RSS cap."""
from collections import Counter
from contextlib import contextmanager
from threading import RLock
from weakref import WeakSet, WeakValueDictionary

import numpy as np

from .parallelism import physical_memory_bytes


class MemoryBudget:
    """Share reservations across preview, native processing and export threads.

    Count ndarray storage once, including snapshots and views. Weak references
    keep an evicted buffer charged until its last consumer actually lets go.
    Caches use the same lock for metadata only, never for image processing.
    """

    def __init__(self, limit=None):
        installed = physical_memory_bytes()
        self.limit = int(limit if limit is not None else
                         (installed // 2 if installed else 2 * 1024**3))
        self.lock = RLock()
        self.arrays = WeakValueDictionary()
        self.caches = WeakSet()
        self.pins = Counter()
        self.reserved = 0

    def track(self, *arrays):
        with self.lock:
            for a in arrays:
                if isinstance(a, np.ndarray):
                    while isinstance(a.base, np.ndarray):
                        a = a.base
                    self.arrays[id(a)] = a

    @property
    def used(self):
        with self.lock:
            return self.reserved + sum(a.nbytes for a in self.arrays.values())

    @contextmanager
    def pin(self, source, *arrays):
        key = id(source)
        with self.lock:
            self.track(source, *arrays)
            self.pins[key] += 1
        try:
            yield
        finally:
            with self.lock:
                self.pins[key] -= 1
                if not self.pins[key]:
                    del self.pins[key]

    @contextmanager
    def reserve(self, label, scratch, *, workers=1, fixed=0):
        """Reserve a batch before submission, reducing concurrency if necessary."""
        with self.lock:
            minimum = fixed + scratch
            for cache in list(self.caches):
                if self.used + minimum <= self.limit:
                    break
                cache.evict_inactive(minimum)
            available = self.limit - self.used
            if minimum > available:
                raise MemoryError(
                    f'{label} needs an estimated {minimum / 2**20:.1f} MiB, '
                    f'{max(0, available) / 2**20:.1f} MiB available under the '
                    f'{self.limit / 2**20:.1f} MiB image budget. '
                    'Use a smaller image, disable layers or wait for other jobs.')
            count = min(workers, (available - fixed) // max(1, scratch))
            amount = fixed + count * scratch
            self.reserved += amount
        try:
            yield count
        finally:
            with self.lock:
                self.reserved -= amount


IMAGE_MEMORY = MemoryBudget()
