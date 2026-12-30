"""Plan full-resolution work using measured costs, per-layer RAM and live CPU shares."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextvars import copy_context
from dataclasses import dataclass, replace
from threading import Event
import time

from .cancellation import cancellation_check, cancellation_scope, check_cancelled
from .diagnostics import log, scheduler_status, size, timing
from .parallelism import filter_budget
from .progress import report


@dataclass(frozen=True, eq=False)
class Task:
    name: str
    variant: str | None
    settings: dict
    label: str
    scratch: int
    # Ordered by increasing NAFE concurrency. Empty for other filters.
    levels: tuple = ()
    output: int = 0  # retained uint16 image and alpha
    native_nafe: bool = False

    @property
    def minimum(self):
        return self.levels[0] if self.levels else self.scratch

    def staged(self):
        """An export-only output occupies RAM until the worker finishes writing it."""
        return replace(self, scratch=self.scratch + self.output,
                       levels=tuple(level + self.output for level in self.levels), output=0)

    def choose(self, available, companion, cores):
        if not self.levels:
            return self
        count = min(cores, sum(cost <= available for cost in self.levels))
        # Keep at least four levels on large frames if possible. Giving up
        # most of NAFE's parallelism to run another layer delays the batch.
        if companion:
            paired = sum(cost + companion.minimum + companion.output <= available for cost in self.levels)
            # NRGF and RHEF are light on CPU. Keep four threads available
            # for the independent edge-fit bands of an isotropic layer.
            if companion.name in ('rhef', 'nrgf'):
                partner_threads = 2
            elif companion.variant in ('ael_iso_01', 'ael_iso_04'):
                partner_threads = 4
            else:
                partner_threads = (cores + 1) // 2
            paired = min(paired, max(1, cores - partner_threads))
            if paired >= min(4, count):
                count = paired
        return replace(self, scratch=self.levels[count-1],
                       settings=dict(self.settings, _nafe_level_workers=count))


def competes_with_nafe(task):
    """Guided WOW alone saturates most cores on the reference native job."""
    return task.name == 'wow' and task.settings.get('wow_mode') == 'ael_bilateral'


def serial_peak(queue, assembly=0):
    """Minimum additional bytes and limiting stage after active scratch drains.

    Swapping a larger scratch job ahead of a smaller one cannot raise the
    peak: both outputs already coexist at the second job.
    """
    retained = peak = 0
    label = 'Filters'
    for task in sorted(queue, key=lambda t: -t.minimum):
        retained += task.output
        if retained + task.minimum > peak:
            peak, label = retained + task.minimum, task.label
    if retained + assembly > peak:
        return retained + assembly, 'Output assembly'
    return peak, label


def cpu_cost(task):
    return task.settings['_nafe_level_workers'] if task.levels else 1


def start_bytes(task, queue, draining, assembly):
    """Free bytes needed now, allowing reuse of running scratch later."""
    rest = (t for t in queue if t is not task)
    later, _ = serial_peak(rest, assembly)
    return task.output + max(task.minimum, later - draining)


def select(queue, slots, available, cores, active=(), assembly=0):
    """Prefer queue order whenever a feasible serial completion remains."""
    ready = []
    remaining = list(queue)
    draining = sum(t.scratch for t in active)
    cores -= sum(cpu_cost(t) for t in active)
    native_nafe = any(t.native_nafe for t in active)
    guided = any(competes_with_nafe(t) for t in active)
    for task in queue:
        if len(ready) == slots or cores < 1:
            break
        if (native_nafe and competes_with_nafe(task)) or (guided and task.native_nafe):
            continue
        if start_bytes(task, remaining, draining, assembly) > available:
            continue
        remaining.remove(task)
        available -= task.output
        if task.levels:
            native_nafe = task.native_nafe
            chosen = task.choose(available, None, cores)
            if slots > len(ready) + 1 and cores > 1:
                for other in remaining:
                    if native_nafe and competes_with_nafe(other):
                        continue
                    candidate = task.choose(available, other, cores)
                    partner = start_bytes(other, remaining, draining + candidate.scratch, assembly)
                    if cpu_cost(candidate) < cores and candidate.scratch + partner <= available:
                        chosen = candidate
                        break
            task = chosen
        guided |= competes_with_nafe(task)
        ready.append(task)
        available -= task.scratch
        draining += task.scratch
        cores -= cpu_cost(task)
    return ready


def dispatch(tasks, workers, cores, batch, calculate, assembly=0):
    """Reserve before submit. Keep every claim until its worker has stopped."""
    start = time.perf_counter()
    cpu_start = time.process_time()
    queue = list(tasks)
    running = {}
    durations = {}
    waiting = {}
    overlap = 0.
    shares = {}
    stopped = Event()
    parent_check = cancellation_check()

    class BatchToken:
        def is_set(self):
            parent_check()
            return stopped.is_set()

    def run(task):
        with cancellation_scope(BatchToken()), filter_budget(lambda: shares[task.label]):
            calculate(task)

    def update_status(active, available):
        nonlocal shares
        # A running NAFE pool cannot shrink until its FFTs return.
        base = max(1, cores // len(active))
        nafe = next((t for t in active if t.levels), None)
        budgets = dict.fromkeys((t.label for t in active), base)
        if nafe and len(active) > 1:
            levels = cpu_cost(nafe)
            if levels > base:
                budgets = dict.fromkeys(budgets, (cores - levels) // (len(active)-1))
                budgets[nafe.label] = levels
        shares = budgets
        delays = []
        cpu_full = sum(map(cpu_cost, active)) >= cores
        guided = any(competes_with_nafe(t) for t in active)
        draining = sum(t.scratch for t in active)
        for task in queue:
            need = start_bytes(task, queue, draining, assembly)
            reason = 'worker limit' if len(active) >= workers else 'scratch limit'
            if nafe and nafe.native_nafe and competes_with_nafe(task):
                reason = 'CPU contention with NAFE'
            elif guided and task.native_nafe:
                reason = 'CPU contention with WOW'
            elif cpu_full:
                reason = 'CPU limit'
            elif len(active) < workers and task.minimum + task.output <= available < need:
                reason = 'preserving remaining serial workspace'
            deficit = max(0, need - available)
            delays.append(f'{task.label} ({reason}, short {size(deficit)})')
            if waiting.get(task.label) != (reason, bool(deficit)):
                log('SCHEDULER', f'{task.label} waiting {time.perf_counter()-start:.2f} s | {reason} | '
                    f'Needs {size(need)} | Free budget {size(available)} | Shortfall {size(deficit)}')
                waiting[task.label] = (reason, bool(deficit))
        scheduler_status('Active (CPU threads) ' + ', '.join(f'{k} ({v})' for k,v in budgets.items()) +
                         ' | Waiting ' + (', '.join(delays) or 'none'))

    executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='corona-layer')
    try:
        while queue or running:
            check_cancelled()
            slots = workers - len(running)
            active = [t for t, _ in running.values()]
            minimum, label = serial_peak(queue, assembly) if not active else (0, 'Filters')
            ready, available = batch.claim(
                lambda free: select(queue, slots, free, cores, active, assembly),
                minimum=minimum, label=label)
            if not active and not ready:
                raise MemoryError(f'{label} cannot start within the available filter budget')
            labels = {t.label for t in ready}
            queue = [t for t in queue if t.label not in labels]
            update_status(active + ready, available)
            for task in ready:
                if task.levels:
                    chosen = task.settings['_nafe_level_workers']
                    log('SCHEDULER', f'NAFE levels {chosen}/{len(task.levels)} | CPU and scratch limits')
                now = time.perf_counter()
                log('SCHEDULER', f'Starting {task.label} | {shares[task.label]} CPU threads | '
                    f'Claimed {size(task.scratch + task.output)} | Waited {now-start:.2f} s')
                future = executor.submit(copy_context().run, run, task)
                running[future] = task, now
            before = time.perf_counter()
            done, _ = wait(running, timeout=.5, return_when=FIRST_COMPLETED)
            if len(running) > 1:
                overlap += time.perf_counter() - before
            for future in done:
                task, began = running.pop(future)
                batch.release(task.scratch)
                future.result()
                durations[task.label] = time.perf_counter() - began
                log('SCHEDULER', f'{task.label} completed | Released {size(task.scratch)}')
                report(len(durations), len(tasks), 'Filters completed')
    finally:
        stopped.set()
        executor.shutdown(wait=True, cancel_futures=True)
        scheduler_status('')
    check_cancelled()
    longest = sorted(durations, key=durations.get, reverse=True)[:3]
    cpu = 100 * (time.process_time() - cpu_start) / (time.perf_counter() - start) / cores
    log('SCHEDULER', f'Concurrent time {overlap:.2f} s | Process CPU {cpu:.1f}% | Longest filters ' +
        ', '.join(f'{label} {durations[label]:.2f} s' for label in longest))
    timing(f'[FILTERS] Calculation finished in {time.perf_counter()-start:.3f}s (wall time)')
    return len(tasks)
