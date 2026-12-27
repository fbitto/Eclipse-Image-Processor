"""Incremental admission, live CPU shares and failure cleanup."""
from threading import Event, Thread
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from core.cancellation import cancellation_scope, ProcessingCancelled
from core.diagnostics import diagnostic_job, filter_memory
from core.layer_scheduler import Task, dispatch, select
from core.memory import MemoryBudget
from core.parallelism import filter_cpu_budget


def task(name, scratch, levels=()):
    return Task(name, None, {}, name.upper(), scratch, levels)


class LayerSchedulerTests(TestCase):
    def test_select_nafe_and_companion(self):
        nafe = task('nafe', 100, tuple(range(30, 101, 10)))
        wow, iso = task('wow', 60), task('iso', 30)
        for room, count, companion in ((150, 5, wow), (120, 4, wow), (100, 5, iso),
                                       (80, 6, None), (30, 1, None)):
            chosen = select([nafe, wow, iso], 2, room, 10)
            self.assertEqual(chosen[0].settings['_nafe_level_workers'], count)
            self.assertEqual(chosen[1:], [companion] if companion else [])
            self.assertLessEqual(sum(t.scratch for t in chosen), room)
        self.assertEqual(select([nafe], 1, 100, 10)[0].settings['_nafe_level_workers'], 8)
        self.assertFalse(nafe.settings)
        radial = select([nafe, task('rhef', 40)], 2, 150, 10)
        self.assertEqual(radial[0].settings['_nafe_level_workers'], 8)

    def test_budget_transfers_and_competing_batch(self):
        memory = MemoryBudget(100)
        data = np.zeros(20, np.uint8)
        with memory.reserve_layers('first', 30, 50) as batch:
            batch.track(data, data)
            self.assertEqual((memory.reserved, memory.used), (10, 30))
            batch.claim(lambda free: [task('a', 50)])
            self.assertEqual(memory.used, 80)
            with memory.reserve_layers('second', 10, 10) as other:
                self.assertEqual(other.claim(lambda free: [task('b', free)])[1], 0)
                self.assertEqual(memory.used, 100)
            batch.release(50)
            self.assertEqual(memory.used, 30)
        self.assertEqual(memory.reserved, 0)

    def test_pressure_changes_between_completions(self):
        memory = MemoryBudget(100)
        calls = []
        def calculate(item):
            calls.append(item.label)
            self.assertLessEqual(memory.used, memory.limit)
            if item.label == 'A':
                memory.limit = 60
        with memory.reserve_layers('batch', 10, 80) as batch:
            with self.assertRaisesRegex(MemoryError, 'B needs'):
                dispatch([task('a', 80), task('b', 60), task('c', 40)], 1, 4, batch, calculate)
        self.assertEqual(calls, ['A', 'C'])
        self.assertEqual(memory.reserved, 0)

    def test_submission_failure_releases_claims(self):
        memory = MemoryBudget(100)
        with patch('core.layer_scheduler.ThreadPoolExecutor.submit', side_effect=RuntimeError('submit')):
            with self.assertRaisesRegex(RuntimeError, 'submit'), memory.reserve_layers('test', 20, 40) as batch:
                dispatch([task('a', 40), task('b', 40)], 2, 4, batch, lambda t: None)
        self.assertEqual(memory.reserved, 0)

    def test_external_release_and_cancellable_wait(self):
        memory = MemoryBudget(100)
        entered, release = Event(), Event()
        def hold():
            with memory.reserve('busy', 80):
                entered.set()
                release.wait(3)
        thread = Thread(target=hold)
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            cancel = Event()
            with cancellation_scope(cancel, check_at_exit=False), self.assertRaises(ProcessingCancelled), \
                    patch('core.memory.log', side_effect=lambda *args: cancel.set()):
                with memory.reserve_layers('cancel', 30, 10):
                    self.fail()
            with patch('core.memory.log', side_effect=lambda *args: release.set()):
                with memory.reserve_layers('resume', 30, 10):
                    self.assertEqual(memory.reserved, 30)
        finally:
            release.set()
            thread.join()
        self.assertEqual(memory.reserved, 0)

    def test_diagnostics_and_live_cpu_share(self):
        events = []
        memory = MemoryBudget(100)
        def calculate(item):
            if item.name == 'a':
                self.assertEqual(filter_cpu_budget(), 4)
        with diagnostic_job(lambda _, k, s: events.append(s), 'Batch'):
            with filter_memory('a', 20), filter_memory('b', 30):
                pass
            with memory.reserve_layers('batch', 10, 60) as batch:
                dispatch([task('a', 60), task('b', 50)], 2, 4, batch, calculate)
        for word in ('Shortfall 20.00 B', 'Concurrent time', 'Overlapping filters', 'Released 60.00 B'):
            self.assertIn(word, '\n'.join(events))

    def test_installed_limits_and_unavailable_metrics(self):
        gib = 1024**3
        for installed in (8, 16, 24, 32, 64):
            with self.subTest(installed=installed), \
                    patch('core.memory.physical_memory_bytes', return_value=installed*gib), \
                    patch('core.memory.psutil.virtual_memory') as stats:
                memory = MemoryBudget()
                stats.return_value.available = installed*gib
                with memory.reserve_layers('native', gib, 2*gib) as batch:
                    _, free = batch.claim(lambda room: [])
                    self.assertEqual(free, installed*gib*4//5 - gib)
                    stats.return_value.available = 4*gib
                    _, free = batch.claim(lambda room: [])
                    self.assertEqual(free, 4*gib*9//10 - gib)
                    stats.side_effect = OSError()
                    _, free = batch.claim(lambda room: [])
                    self.assertEqual(free, installed*gib//2 - gib)

    def test_earlier_iso_priority_and_stable_fallback(self):
        from core.layer_engine import COSTS
        order = ['nafe', 'wow', 'ael_iso_01', 'nrgf', 'rhef', 'ael_iso_04',
                 'mgn', 'tangential', 'fnrgf', 'ael_angular_4']
        self.assertEqual(sorted(reversed(order), key=COSTS.get, reverse=True), order)
        first, second, small = task('wow', 100), task('iso', 70), task('rhef', 50)
        self.assertEqual(select([first, second, small], 2, 150, 8), [first, small])

    def test_native_nafe_leaves_heavy_wow_for_later(self):
        heavy = Task('wow', None, {'wow_mode': 'ael_bilateral'}, 'WOW', 50)
        nafe = task('nafe', 100, tuple(range(30, 101, 10)))
        iso = task('iso', 50)
        self.assertEqual(select([nafe, heavy, iso], 2, 200, 10)[1], iso)
        self.assertFalse(select([heavy], 1, 200, 10, native_nafe=True))
        self.assertEqual(select([heavy], 1, 200, 10), [heavy])
        edge = Task('achf', 'ael_iso_01', {}, 'ISO 01', 50)
        radial = task('rhef', 40)
        chosen = select([nafe, heavy, edge, radial], 2, 200, 10)
        self.assertEqual(chosen[1], edge)
        self.assertEqual(chosen[0].settings['_nafe_level_workers'], 6)
        self.assertEqual(select([heavy, edge], 2, 200, 10), [heavy, edge])

    def test_releases_idle_sibling_share(self):
        memory = MemoryBudget(200)
        started, sibling = Event(), Event()
        budgets = []
        def calculate(item):
            if item.name == 'b':
                self.assertTrue(started.wait(2))
                return
            budgets.append(filter_cpu_budget())
            started.set()
            self.assertTrue(sibling.wait(2))
            budgets.append(filter_cpu_budget())

        from core import layer_scheduler
        original = layer_scheduler.scheduler_status
        def status(message):
            original(message)
            if 'A (4)' in message:
                sibling.set()
        with patch.object(layer_scheduler, 'scheduler_status', side_effect=status), \
                memory.reserve_layers('batch', 20, 50) as batch:
            dispatch([task('a', 50), task('b', 50)], 2, 4, batch, calculate)
        self.assertEqual(budgets, [2, 4])

    def test_reference_queue_overlaps_under_recorded_scratch_limit(self):
        from core.layer_engine import LayerEngine
        image = np.broadcast_to(np.float32(0.), (4587, 5810))
        settings = dict(sx=3167., sy=2487., sr=274., wow_mode='ael_bilateral',
                        rhef_mode='continuous', rhef_bin_px=2., achf_variants={
                            'adaptive': dict(enabled=False),
                            'ael_iso_01': dict(enabled=True, edges='unbiased'),
                            'ael_iso_04': dict(enabled=True, edges='unbiased'),
                            'ael_angular_4': dict(enabled=True)})
        for name in ('nafe', 'wow', 'achf', 'nrgf', 'rhef', 'mgn', 'tangential', 'fnrgf'):
            settings[name+'_enabled'] = True
        capacity = int(7.46 * 1024**3)
        memory = MemoryBudget(capacity + 46 * image.size + 4)
        engine = LayerEngine(memory)
        with patch('core.ael_nafe.memory_bounded_workers', return_value=8), \
                patch('core.layer_engine.CPU_CORES', 10), \
                patch.object(engine, '_dispatch') as dispatch_mock:
            engine.prepare(None, image, settings)
        tasks = dispatch_mock.call_args.args[2]
        self.assertEqual(len(tasks), 10)
        pair = select(tasks, 2, capacity, 10)
        self.assertEqual([task.name for task in pair], ['nafe', 'rhef'])
        self.assertEqual(pair[0].settings['_nafe_level_workers'], 5)
        self.assertLessEqual(sum(t.scratch for t in pair), capacity)
        self.assertEqual(memory.reserved, 0)
