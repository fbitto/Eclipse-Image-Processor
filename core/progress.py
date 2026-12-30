"""Fine-grained progress from deep numerical code to whoever is listening.

Operators call ``report(done, total, detail)`` between their own steps (scales,
tiles, rings). The call costs one context-variable lookup and does nothing
unless a listener was installed with ``progress_scope``. Thread pools that run work
through ``copy_context`` inherit the listener, exactly like the cancellation
token in ``core.cancellation``.
"""
import time
from threading import Lock
from contextlib import contextmanager
from contextvars import ContextVar
from .diagnostics import progress

_listener = ContextVar('progress_listener', default=None)


def report(done, total, detail=''):
    """Announce that ``done`` of ``total`` steps of the current task are finished."""
    progress(done, total, detail)
    listener = _listener.get()
    if listener is not None:
        listener(done, total, detail)


@contextmanager
def progress_scope(listener):
    """Send ``report`` calls made inside this block (and its helper threads) to ``listener``."""
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


def stage_progress(callback, start, end, *, filters=False, remaining=0):
    """Map reports to an inclusive percentage range and throttle parallel updates.

    Only completed filters move the overall percentage. WOW and NAFE substeps
    share the stage label. A preview counts the final render as one extra step.
    """
    lock = Lock()
    current = start
    last_update = float('-inf')
    last_detail = None

    def update(done, total, detail):
        nonlocal current, last_update, last_detail
        completed = filters and detail == 'Filters completed'
        with lock:
            now = time.monotonic()
            if completed or not filters:
                value = start + (end - start) * done // max(total + remaining, 1)
                current = max(current, min(end, value))
            if completed or (not filters and detail != last_detail) or now - last_update >= .15:
                message = detail
                if completed:
                    message = f'Filters calculated ({done}/{total})'
                elif detail == 'NAFE intensity levels':
                    message = f'{detail} ({done}/{total})'
                callback(current, message)
                last_update = now
                last_detail = detail

    return progress_scope(update)
