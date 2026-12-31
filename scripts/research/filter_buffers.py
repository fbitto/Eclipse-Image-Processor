"""Opt-in CPython 3.14 line probes for benchmark_layers. Never import from the app.

JSONL records describe first observation, aliases and final release of ndarray
storage. Expression temporaries and library-private buffers need a native trace.
"""
from contextlib import contextmanager
import json
import sys
from threading import RLock, current_thread
from time import perf_counter_ns
from types import CodeType
import weakref

import numpy as np


def _codes(code):
    yield code
    for item in code.co_consts:
        if isinstance(item, CodeType):
            yield from _codes(item)


@contextmanager
def trace_arrays(path, source, params):
    """Report each backing array once, even across views, queues and threads."""
    from core import ael_achf, ael_nafe, ael_wow
    from core.image_data import observed_image
    from core.layer_engine import LayerEngine
    from core.parallelism import filter_cpu_budget
    from core.presentation import quantize_u16
    from core.progress import report

    functions = (observed_image, LayerEngine._observations, LayerEngine._calculate, quantize_u16,
                 ael_nafe.nafe_layer, ael_nafe.nafe_noise_sigma, ael_nafe.nafe,
                 ael_achf.normalized_gaussian, ael_achf.gaussian, ael_achf.display_detail,
                 ael_wow.ael_wow_layer, ael_wow.wow_edge_aware, ael_wow._paired_b3_step,
                 ael_wow._b3_normalized, ael_wow._rows_shifted, ael_wow._shifted)
    live = {}
    lock = RLock()
    start = perf_counter_ns()
    sequence = total = peak = 0

    def emit(event, **fields):
        stream.write(json.dumps(dict(ns=perf_counter_ns()-start, event=event, live=total, **fields))+'\n')

    def observe(name, array, line, local):
        nonlocal sequence, total, peak
        root = array
        while isinstance(root.base, np.ndarray):
            root = root.base
        key = id(root)
        with lock:
            if key in live:
                _, number, names = live[key]
                if name not in names:
                    names.add(name)
                    emit('alias', id=number, name=name, shape=array.shape)
                return
            sequence += 1
            number, size = sequence, root.nbytes

            def released(ref):
                nonlocal total
                with lock:
                    if key in live and live[key][0] is ref:
                        del live[key]
                        total -= size
                        emit('free', id=number)

            live[key] = weakref.ref(root, released), number, {name}
            total += size
            peak = max(peak, total)
            location = {k: int(local[k]) for k in ('index', 'step', 'y0', 's')
                        if isinstance(local.get(k), (int, np.integer))}
            if name == 'conv.spectrum':
                location['threads'] = filter_cpu_budget()
            emit('add', id=number, name=name, line=line, thread=current_thread().name,
                 shape=root.shape, dtype=str(root.dtype), size=size, **location)

    def visit(code, line):
        local = sys._getframe(1).f_locals
        for key, value in local.items():
            if isinstance(value, np.ndarray):
                observe(code.co_name+'.'+key, value, line, local)
        # Paired taps share the padded roots. Mirror weights share dictionary entries.
        if code.co_name == 'block' and 'KG' in local and 'kg' not in local:
            for key in ('KG', 'POS'):
                for value in local[key].values():
                    observe('block.'+key, value, line, local)

    def phase(code, offset):
        detail = sys._getframe(1).f_locals['detail']
        if detail.startswith('WOW'):
            with lock:
                emit('phase', name=detail)

    monitor = sys.monitoring
    tool = monitor.PROFILER_ID
    with path.open('x', encoding='utf-8') as stream:
        monitor.use_tool_id(tool, 'EIP filter arrays')
        try:
            for group, values in [('source', source), ('params', params)]:
                for key, value in values.items():
                    if isinstance(value, np.ndarray):
                        observe(group+'.'+key, value, 0, {})
            emit('start')
            monitor.register_callback(tool, monitor.events.PY_START, phase)
            monitor.set_local_events(tool, report.__code__, monitor.events.PY_START)
            monitor.register_callback(tool, monitor.events.LINE, visit)
            for func in functions:
                for code in _codes(func.__code__):
                    monitor.set_local_events(tool, code, monitor.events.LINE)
            yield
        finally:
            monitor.clear_tool_id(tool)
            monitor.free_tool_id(tool)
            with lock:
                emit('end', peak=peak)
                live.clear()


def peaks(events):
    """Replay the live set at each phase peak. IDs map back to shape, thread and aliases."""
    stages = {'nafe_noise_sigma.m': 'noise', 'nafe.m': 'normalization', 'nafe.v': 'sorting',
              'nafe.out': 'levels', '_calculate.values': 'encoding'}
    active, result = {}, {}
    stage = kind = None
    total = 0
    for event in events:
        kind = event['event']
        if kind == 'add':
            active[event['id']] = event
            total += event['size']
        elif kind == 'free':
            total -= active.pop(event['id'])['size']
        if total != event['live']:
            raise ValueError('Inconsistent buffer accounting')
        if kind == 'start':
            initial = event['live']
            stage = 'preparation'
        elif kind == 'phase':
            stage = event['name']
        elif kind in ('add', 'alias'):
            stage = stages.get(event['name'], stage)
        if stage and (stage not in result or event['live'] > result[stage]['live']):
            buffers = {}
            for item in active.values():
                name = item['name']
                buffers[name] = buffers.get(name, 0) + item['size']
            result[stage] = dict(live=event['live'], extra=event['live']-initial, ns=event['ns'],
                                 buffers=buffers, ids=list(active))
    if kind != 'end' or not result:
        raise ValueError('Incomplete array trace')
    return result


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Summarize a benchmark_layers --trace-arrays capture')
    parser.add_argument('trace', type=Path)
    with parser.parse_args().trace.open(encoding='utf-8') as stream:
        print(json.dumps(peaks(map(json.loads, stream))))
