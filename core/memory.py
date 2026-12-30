"""Admission control for image jobs. Estimates are bytes, not a hard RSS cap."""
from collections import Counter
from contextlib import contextmanager
from threading import Condition, RLock
import time
from weakref import WeakSet, WeakValueDictionary

import numpy as np
import psutil

from .parallelism import physical_memory_bytes
from .diagnostics import log, size
from .cancellation import check_cancelled


class MemoryBudget:
    """Share reservations across preview, native processing and export threads.

    Count ndarray storage once, including snapshots and views. Weak references
    keep an evicted buffer charged until its last consumer actually lets go.
    Caches use the same lock for metadata only, never for image processing.
    """

    def __init__(self, limit=None):
        self.installed = physical_memory_bytes() if limit is None else None
        self.limit = int(limit if limit is not None else 2 * 1024**3)
        if self.installed:
            self.limit = self.installed * 4 // 5
        self.lock = RLock()
        self.arrays = WeakValueDictionary()
        self.caches = WeakSet()
        self.pins = Counter()
        self.reserved = 0
        self.changed = Condition(self.lock)

    def track(self, *arrays):
        added = 0
        with self.lock:
            for a in arrays:
                if isinstance(a, np.ndarray):
                    while isinstance(a.base, np.ndarray):
                        a = a.base
                    if id(a) not in self.arrays:
                        self.arrays[id(a)] = a
                        added += a.nbytes
        return added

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

    def _current_limit(self):
        return self._ceiling()[0]

    def _ceiling(self):
        if not self.installed:
            return self.limit, None
        try:
            available = psutil.virtual_memory().available
        except (OSError, RuntimeError, NotImplementedError):
            return self.installed // 2, None
        # Tracked buffers already occupy RAM. Outstanding reservations may
        # still allocate their full workspace, so charge them against headroom.
        tracked = self.used - self.reserved
        return min(self.limit, tracked + available * 9 // 10), available

    def _available(self, label, minimum):
        """Check admission with the budget lock held, evicting inactive entries first."""
        limit, system = self._ceiling()
        for cache in list(self.caches):
            if self.used + minimum <= limit:
                break
            before = self.used
            cache.evict_inactive(minimum + self.limit - limit)
            freed = before - self.used
            if freed > 0:
                log('MEMORY', f'{label} | Released {size(freed)} from inactive cache')
            limit, system = self._ceiling()
        available = limit - self.used
        deficit = max(0, minimum - available)
        log('WARNING' if deficit else 'MEMORY',
            f'{label} | Requested {size(minimum)} | Available {size(max(0, available))} | '
            f'Shortfall {size(deficit)} | Effective budget {size(limit)} | '
            f'Tracked {size(self.used-self.reserved)} | Reserved {size(self.reserved)} | '
            f'OS available {size(system) if system is not None else "unavailable or fixed limit"}')
        if deficit:
            raise MemoryError(
                f'{label} needs an estimated {minimum / 2**20:.1f} MiB, '
                f'{max(0, available) / 2**20:.1f} MiB available under the '
                f'{limit / 2**20:.1f} MiB image budget. Shortfall {size(deficit)}. '
                'Use a smaller image, disable layers or wait for other jobs.')
        return available

    def _wait_for_room(self, label, amount, owned=0):
        """Under lock, allow a competing job to release memory. Bound circular waits."""
        deadline = time.monotonic() + 2
        announced = False
        while self.reserved > owned and self._current_limit() - self.used < amount:
            check_cancelled()
            if time.monotonic() >= deadline:
                break
            if not announced:
                log('SCHEDULER', f'{label} waiting for another reservation | Needs {size(amount)}')
                announced = True
            self.changed.wait(.1)
        check_cancelled()
        return self._available(label, amount)

    @contextmanager
    def reserve_layers(self, label, fixed, minimum):
        """Check the serial peak, reserving only shared preparation up front."""
        batch = LayerReservation(self, fixed)
        with self.lock:
            self._wait_for_room(label, fixed + minimum)
            self.reserved += fixed
        try:
            log('MEMORY', f'{label} | Reserved shared preparation {size(fixed)}')
            yield batch
        finally:
            # The executor has joined, including failed submissions and cancellation.
            with self.lock:
                self.reserved -= batch.fixed + batch.scratch
                self.changed.notify_all()

    @contextmanager
    def reserve(self, label, scratch, *, workers=1, fixed=0):
        """Reserve a batch before submission, reducing concurrency if necessary."""
        with self.lock:
            minimum = fixed + scratch
            available = self._available(label, minimum)
            count = min(workers, (available - fixed) // max(1, scratch))
            amount = fixed + count * scratch
            self.reserved += amount
            if count < workers:
                log('WARNING', f'{label} | Memory limited workers from {workers} to {count}')
            log('MEMORY', f'{label} | Estimated reservation {size(amount)} | '
                f'Remaining {size(available-amount)}')
        try:
            yield count
        finally:
            with self.lock:
                self.reserved -= amount
                self.changed.notify_all()


class LayerReservation:
    """One batch's share of the process budget, guarded by the budget lock."""

    def __init__(self, budget, fixed):
        self.budget = budget
        self.fixed = fixed
        self.scratch = 0

    def track(self, *arrays):
        """Convert reserved preparation/output bytes to tracked storage once."""
        with self.budget.lock:
            transferred = min(self.fixed, self.budget.track(*arrays))
            self.fixed -= transferred
            self.budget.reserved -= transferred

    def claim(self, choose, minimum=0, label='Filter'):
        """Choose and charge a group atomically. Only wait with no active layers."""
        with self.budget.lock:
            if minimum:
                available = self.budget._wait_for_room(label, minimum, self.fixed)
            else:
                available = max(0, self.budget._current_limit() - self.budget.used)
            selected = choose(available)
            scratch = sum(item.scratch for item in selected)
            outputs = sum(item.output for item in selected)
            if scratch + outputs > available:
                raise MemoryError('Layer selection exceeded available workspace')
            self.scratch += scratch
            self.fixed += outputs
            self.budget.reserved += scratch + outputs
            if selected:
                log('MEMORY', f'Filter dispatch | Scratch {size(scratch)} | Outputs {size(outputs)} | '
                    f'Total reserved {size(self.budget.reserved)} | Free {size(available-scratch-outputs)}')
            return selected, available - scratch - outputs

    def release(self, amount):
        with self.budget.lock:
            self.scratch -= amount
            self.budget.reserved -= amount
            self.budget.changed.notify_all()


IMAGE_MEMORY = MemoryBudget()
