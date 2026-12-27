"""Job-scoped diagnostics shared by numerical workers and their helper threads."""
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from datetime import datetime
from itertools import count
from pathlib import Path
import platform
import shutil
from threading import Event, Lock, Thread
import time
import traceback

import numpy as np
import psutil

from .cancellation import ProcessingCancelled

_active = ContextVar('diagnostic_job', default=None)
_ids = count(1)
SAMPLE_SECONDS = 15
RSS_SECONDS = 0.1


def size(value):
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if value < 1024 or unit == 'TiB':
            return f'{value:.2f} {unit}'
        value /= 1024


def log(category, message):
    job = _active.get()
    if job is not None:
        job.emit(category, message)


def timing(message):
    print(message)
    log('TIMING', message)


def startup(send, version):
    import scipy
    from .memory import IMAGE_MEMORY
    with suppress(Exception):
        send(datetime.now(), 'SYSTEM',
             f'Eclipse Image Processor {version} | {platform.system()} {platform.release()} | '
             f'{platform.processor() or platform.machine()} | {psutil.cpu_count(logical=False) or "?"} physical, '
             f'{psutil.cpu_count()} logical CPUs | Python {platform.python_version()} | '
             f'NumPy {np.__version__} | SciPy {scipy.__version__}')
        ram = psutil.virtual_memory()
        send(datetime.now(), 'MEMORY', f'Installed {size(ram.total)} | Available {size(ram.available)} | '
             f'Image budget ceiling {size(IMAGE_MEMORY.limit)}')


class _Job:
    def __init__(self, send, name):
        self.send = send
        self.label = f'{name} #{next(_ids)}'
        self.stop = Event()
        self.start = time.perf_counter()
        self.peak = 0
        self.lock = Lock()
        self.filter_peaks = {}
        self.overlapping = set()
        self.scheduler = ''
        self.progress = ''
        self.process = None
        self.destination = None

    def emit(self, category, message):
        with suppress(Exception):
            self.send(datetime.now(), category, f'{self.label} | {message}')

    def read_rss(self):
        """One process-wide reading for the job and all overlapping filter intervals."""
        with self.lock:
            rss = self.process.memory_info().rss
            self.peak = max(self.peak, rss)
            for label in self.filter_peaks:
                self.filter_peaks[label] = max(self.filter_peaks[label], rss)
            return rss

    def sample(self):
        from .memory import IMAGE_MEMORY
        with suppress(Exception):
            ram = psutil.virtual_memory()
            rss = self.read_rss()
            self.emit('MEMORY', f'EIP RSS {size(rss)} | System used {size(ram.used)} / {size(ram.total)} | '
                      f'Available {size(ram.available)} | Sampled peak RSS {size(self.peak)}')
        with suppress(Exception):
            budget = IMAGE_MEMORY
            with budget.lock:
                used = budget.used
                reserved = budget.reserved
                limit = budget._current_limit()
            self.emit('MEMORY', f'Tracked {size(used-reserved)} | Reserved {size(reserved)} | '
                      f'Effective budget {size(limit)} | Remaining {size(max(0, limit-used))}')

    def monitor(self):
        with suppress(Exception):
            psutil.cpu_percent()
        deadline = time.monotonic() + SAMPLE_SECONDS
        while not self.stop.wait(min(RSS_SECONDS, max(0, deadline - time.monotonic()))):
            if time.monotonic() < deadline:
                with suppress(Exception):
                    self.read_rss()
                continue
            deadline += SAMPLE_SECONDS
            if self.scheduler:
                self.emit('SCHEDULER', self.scheduler)
            if self.progress:
                self.emit('PROCESS', self.progress)
            with suppress(Exception):
                self.emit('CPU', f'System {psutil.cpu_percent():.1f}% | '
                          f'EIP {self.process.cpu_percent() / (psutil.cpu_count() or 1):.1f}% of machine')
            self.sample()
            if self.destination is not None:
                with suppress(OSError, ValueError):
                    usage = shutil.disk_usage(self.destination)
                    self.emit('DISK', f'Export volume free {size(usage.free)} of {size(usage.total)}')


@contextmanager
def diagnostic_job(send, name):
    """Report a job without retaining its input, result or exception."""
    job = _Job(send, name)
    initial_cpu = time.process_time()
    token = _active.set(job)
    job.emit('PROCESS', 'Started')
    monitor = Thread(target=job.monitor, daemon=True, name='EIP diagnostics')
    with suppress(Exception):
        job.process = psutil.Process()
        job.process.cpu_percent()
        psutil.cpu_percent()
    job.sample()
    with suppress(Exception):
        monitor.start()
    try:
        yield
    except ProcessingCancelled:
        job.emit('CANCEL', 'Cancelled')
        raise
    except Exception:
        with suppress(Exception):
            job.emit('ERROR', traceback.format_exc().rstrip())
        raise
    else:
        job.emit('SUCCESS', 'Completed')
    finally:
        job.stop.set()
        if monitor.is_alive():
            monitor.join()
        job.sample()
        elapsed = time.perf_counter() - job.start
        job.emit('TIMING', f'Wall time {elapsed:.3f} s')
        with suppress(Exception):
            cpu = 100 * (time.process_time() - initial_cpu) / elapsed / (psutil.cpu_count() or 1)
            job.emit('CPU', f'Job interval average | System {psutil.cpu_percent():.1f}% | '
                     f'EIP {cpu:.1f}% of machine')
        _active.reset(token)


def scheduler_status(message):
    """Update the next periodic summary without repeating queue events."""
    job = _active.get()
    if job is not None:
        job.scheduler = message


@contextmanager
def filter_memory(label, estimate=None):
    """RSS includes other work in the process. Never attribute a delta to one filter."""
    job = _active.get()
    if job is None or job.process is None:
        yield
        return
    with suppress(Exception):
        start = job.read_rss()
        with job.lock:
            job.filter_peaks[label] = start
            if len(job.filter_peaks) > 1:
                job.overlapping.update(job.filter_peaks)
    try:
        yield
    finally:
        with suppress(Exception):
            job.read_rss()
        with job.lock:
            peak = job.filter_peaks.pop(label, None)
            overlapping = label in job.overlapping
            job.overlapping.discard(label)
        if peak is not None:
            extra = f' | Estimated scratch {size(estimate)}' if estimate is not None else ''
            if overlapping:
                extra += ' | Overlapping filters, shared process RSS'
            job.emit('MEMORY', f'{label} | EIP RSS at start {size(start)} | '
                     f'Sampled process peak during filter {size(peak)} | Process growth {size(peak-start)}{extra}')


def progress(done, total, detail):
    job = _active.get()
    if job is not None:
        job.progress = f'{detail} {done}/{total}'


def stage_snapshot(label):
    job = _active.get()
    if job is None:
        return
    job.progress = label
    with suppress(Exception):
        rss = job.read_rss()
        job.emit('MEMORY', f'EIP RSS {size(rss)} | Available {size(psutil.virtual_memory().available)}')


def disk_usage(folder):
    if _active.get() is None:
        return
    _active.get().destination = folder
    try:
        disk = shutil.disk_usage(folder)
        log('DISK', f'{folder} | Free {size(disk.free)} of {size(disk.total)}')
    except (OSError, ValueError) as error:
        log('WARNING', f'Disk usage unavailable: {error}')


def published(paths):
    if _active.get() is None:
        return
    with suppress(OSError, ValueError):
        total = 0
        for path in paths:
            files = path.rglob('*') if path.is_dir() else [path]
            amount = sum(item.stat().st_size for item in files if item.is_file())
            log('DISK', f'{path.name} | {size(amount)}')
            total += amount
        log('DISK', f'Total published {size(total)}')
    disk_usage(paths[0].parent)


def loaded(path, dtype, channels, full, rgb, missing, circle):
    if _active.get() is None:
        return
    with suppress(Exception):
        h, w = full.shape
        log('IMAGE', f'{Path(path).name} | {w} × {h} ({full.size/1e6:.2f} MP) | '
            f'{dtype.itemsize*8}-bit {dtype}, {channels} channel(s) | '
            f'File {size(Path(path).stat().st_size)} | Working mono + RGB '
            f'{size(full.nbytes + (0 if rgb is None else rgb.nbytes))} | '
            f'Valid {100*(1-missing/full.size):.3f}% | Circle (x, y, radius) {circle}')
