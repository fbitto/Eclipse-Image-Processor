"""Incremental admission, live CPU shares and failure cleanup."""
from threading import Event, Thread
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from core.cancellation import cancellation_scope, ProcessingCancelled
from core.diagnostics import diagnostic_job, filter_memory
from core.layer_scheduler import Task, dispatch, select, serial_peak
from core.memory import MemoryBudget
from core.parallelism import filter_cpu_budget


def task(name, scratch, levels=(), output=0):
    return Task(name, None, {}, name.upper(), scratch, levels, output, native_nafe=name == 'nafe')


class LayerSchedulerTests(TestCase):
    def test_select_nafe_and_companion(self):
        nafe = task('nafe', 100, tuple(range(30, 101, 10)))
        wow, iso = task('wow', 60), task('iso', 30)
        for room, count, companion in ((150, 5, wow), (120, 4, wow), (100, 5, iso),
                                       (80, 6, None)):
            chosen = select([nafe, wow, iso], 2, room, 10)
            self.assertEqual(chosen[0].settings['_nafe_level_workers'], count)
            self.assertEqual(chosen[1:], [companion] if companion else [])
            self.assertLessEqual(sum(t.scratch for t in chosen), room)
        self.assertEqual(select([nafe], 1, 100, 10)[0].settings['_nafe_level_workers'], 8)
        self.assertEqual(select([nafe], 1, 30, 10)[0].settings['_nafe_level_workers'], 1)
        self.assertFalse(select([nafe, wow], 2, 30, 10))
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
        self.assertEqual(calls, ['A'])
        self.assertEqual(memory.reserved, 0)

    def test_submission_failure_releases_claims(self):
        memory = MemoryBudget(100)
        with patch('core.layer_scheduler.ThreadPoolExecutor.submit', side_effect=RuntimeError('submit')):
            with self.assertRaisesRegex(RuntimeError, 'submit'), memory.reserve_layers('test', 20, 40) as batch:
                dispatch([task('a', 40), task('b', 40)], 2, 4, batch, lambda t: None)
        self.assertEqual(memory.reserved, 0)

    def test_second_submission_failure_drains_first_before_releasing_outputs(self):
        from concurrent.futures import ThreadPoolExecutor
        from core.cancellation import check_cancelled

        memory = MemoryBudget(100)
        started = Event()
        observed = []
        submit = ThreadPoolExecutor.submit

        def fail_second(pool, *args):
            if started.is_set():
                raise RuntimeError('second submit')
            future = submit(pool, *args)
            self.assertTrue(started.wait(2))
            return future

        def calculate(item):
            started.set()
            try:
                for _ in range(200):
                    check_cancelled()
                    Event().wait(.01)
            finally:
                observed.append(memory.reserved)

        queue = [task('a', 30, output=10), task('b', 30, output=10)]
        with self.assertRaisesRegex(RuntimeError, 'second submit'), \
                patch.object(ThreadPoolExecutor, 'submit', fail_second), \
                memory.reserve_layers('batch', 20, 50) as batch:
            dispatch(queue, 2, 2, batch, calculate)
        self.assertEqual(observed, [100])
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
        running = nafe.choose(200, None, 10)
        self.assertFalse(select([heavy], 1, 200, 10, active=[running]))
        self.assertFalse(select([nafe], 1, 200, 10, active=[heavy]))
        self.assertFalse(select([iso], 1, 200, 8, active=[running]))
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

    def reference_queue(self):
        image = np.broadcast_to(np.float32(0.), (4587, 5810))
        settings = dict(sx=3167., sy=2487., sr=274., wow_mode='ael_bilateral',
                        rhef_mode='continuous', rhef_bin_px=2., achf_variants={
                            'adaptive': dict(enabled=False),
                            'ael_iso_01': dict(enabled=True, edges='unbiased'),
                            'ael_iso_04': dict(enabled=True, edges='unbiased'),
                            'ael_angular_4': dict(enabled=True)})
        for name in ('nafe', 'wow', 'achf', 'nrgf', 'rhef', 'mgn', 'tangential', 'fnrgf'):
            settings[name+'_enabled'] = True
        return image, settings

    def test_reference_queue_overlaps_under_recorded_scratch_limit(self):
        from core.layer_engine import LayerEngine
        image, settings = self.reference_queue()
        capacity = int(7.46 * 1024**3)
        memory = MemoryBudget(capacity + 46 * image.size + 4)
        engine = LayerEngine(memory)
        with patch('core.ael_nafe.memory_bounded_workers', return_value=8), \
                patch('core.layer_engine.CPU_CORES', 10), \
                patch.object(engine, '_dispatch') as dispatch_mock:
            engine.prepare(None, image, settings)
        tasks = dispatch_mock.call_args.args[2]
        self.assertEqual(len(tasks), 10)
        # The recorded 7.46 GiB was free for scratch after output charges.
        pair = select(tasks, 2, capacity + 8 * image.size, 10)
        self.assertEqual([task.label for task in pair], ['NAFE', 'ACHF_AEL_ISO_01'])
        # Six levels leave four threads for the newly admitted ISO fit.
        self.assertEqual(pair[0].settings['_nafe_level_workers'], 6)
        self.assertGreater(pair[0].levels[7] + pair[1].scratch, capacity)
        self.assertLessEqual(sum(t.scratch for t in pair), capacity)
        self.assertEqual(memory.reserved, 0)

    def test_serial_order_preserves_late_heavy_task_and_retained_storage(self):
        light = task('first', 10, output=10)
        twin = task('second', 10, output=10)
        heavy = task('late', 80, output=10)
        queue = [light, twin, heavy]
        self.assertEqual(serial_peak(queue), (90, 'LATE'))
        self.assertEqual(serial_peak(queue, 75), (105, 'Output assembly'))
        self.assertEqual(select(queue, 2, 100, 2), [light])
        self.assertEqual(select(queue, 2, 110, 2), [light, twin])
        self.assertFalse(select([twin, heavy], 1, 80, 2, active=[light]))
        for workers, cores in ((2, 1), (1, 2)):
            memory = MemoryBudget(95)
            planes = []
            def calculate(item):
                self.assertLessEqual(memory.used, memory.limit)
                self.assertEqual(memory.reserved, 5 + item.scratch + item.output)
                plane = np.empty(item.output, np.uint8)
                batch.track(plane)
                planes.append((item, plane))
                self.assertEqual(memory.reserved, 5 + item.scratch)
            with memory.reserve_layers('batch', 5, 90) as batch:
                dispatch(queue, workers, cores, batch, calculate)
            self.assertEqual([item for item, _ in planes], [heavy, light, twin])
            self.assertEqual(memory.used, 30)
            self.assertEqual(memory.reserved, 0)

    def test_native_filters_exact_fit_and_one_byte_deficit(self):
        from core.layer_engine import LayerEngine, plan_tasks, requests

        source = np.broadcast_to(np.float32(0.), (7169, 10242))
        iso_options = [dict(achf_ael_scale=.5), dict(normalization_mode='legacy')]
        for name, alternatives in (
            ('rhef', [dict(rhef_bin_px=1.), dict(rhef_quantiles=513), dict(rhef_noise_confidence=1.)]),
            ('wow', [dict(wow_scales=10), dict(wow_mode='native')]),
            ('ael_angular_4', [*iso_options, dict(achf_ael_parameters=dict(outer_sigma=20.))]),
            ('fnrgf', [dict(fnrgf_ord=6), dict(fnrgf_seg=64), dict(fnrgf_radial_binning='log')]),
            ('mgn', [dict(mgn_trunc=4), dict(mgn_sigmas=(1., 64.))]),
            ('ael_iso_01', iso_options),
            ('ael_iso_04', iso_options),
            ('nrgf', [dict(nrgf_bin_px=.5), dict(nrgf_scale=.5)]),
            ('tangential', [dict(normalization_mode='legacy'), dict(tangential_denoise=1.),
                            dict(tangential_encoding='source_relative')]),
        ):
            with self.subTest(name=name):
                params = dict(sx=5428.26, sy=3512.81, sr=465.985, normalization_mode='revised',
                              rhef_mode='continuous', rhef_bin_px=2., wow_mode='ael_bilateral', wow_scales=8,
                              nrgf_partial_annuli='ael_161', fnrgf_mode='legacy',
                              fnrgf_ord=3, fnrgf_seg=32, fnrgf_nbins=100, fnrgf_rmax=60)
                if name.startswith('ael_'):
                    params.update(achf_enabled=True, achf_variants={
                        'adaptive': dict(enabled=False), name: dict(enabled=True)})
                    if name.startswith('ael_iso_'):
                        params['achf_variants'][name]['edges'] = 'unbiased'
                else:
                    params[name + '_enabled'] = True
                family, variant, settings, _ = requests(params)[0]

                def claim(**options):
                    return plan_tasks(source, [(family, variant, settings | options)])[0].minimum

                scratch = claim()
                if name.startswith('ael_') or name == 'tangential':
                    compatible = claim(normalization_mode='compatible')
                    self.assertEqual(compatible, 80 * source.size)
                    self.assertGreater(compatible, scratch)
                    scale = 'nrgf_scale' if name == 'tangential' else 'achf_ael_scale'
                    self.assertGreater(claim(normalization_mode='compatible', **{scale: .5}), compatible)
                if name != 'wow':
                    self.assertGreater(claim(sx=-1), scratch)
                for option in alternatives:
                    self.assertGreater(claim(**option), scratch)
                required = scratch + 10 * source.size
                self.assertLess(required, (6832.8 if name == 'wow' else 5933.5) * 2**20)
                memory = MemoryBudget(limit=1 << 34)
                memory.track(source)
                memory.limit = memory.used + required - 1
                engine = LayerEngine(memory)
                with patch.object(engine, '_dispatch', return_value=1) as dispatch_mock:
                    label = 'ACHF_AEL_ANGULAR' if name == 'ael_angular_4' else name.upper()
                    with self.assertRaisesRegex(MemoryError, label + r' filter batch.*Shortfall 1\.00 B'):
                        engine.prepare(None, source, params)
                    dispatch_mock.assert_not_called()
                    memory.limit += 1
                    self.assertEqual(engine.prepare(None, source, params), 1)
                    dispatch_mock.assert_called_once()
                self.assertEqual(memory.reserved, 0)
                self.assertFalse(memory.pins)

    def test_reference_pressure_refusals(self):
        from core.export_crop import assembly_bytes
        from core.layer_engine import LayerEngine
        source, params = self.reference_queue()
        params.update(normalization_mode='revised', nrgf_partial_annuli='ael_161',
                      fnrgf_mode='legacy', fnrgf_ord=3,
                      fnrgf_seg=32, fnrgf_nbins=100, fnrgf_rmax=60)
        output = assembly_bytes(source.size, True, True, compact=True, masks=10,
                                grades=2, prominences=True)
        with patch('core.memory.physical_memory_bytes', return_value=24 << 30), \
                patch('core.memory.psutil.virtual_memory') as stats, \
                patch('core.layer_engine.CPU_CORES', 10), \
                patch('core.ael_wow.memory_bounded_workers', return_value=10):
            memory = MemoryBudget()
            engine = LayerEngine(memory)
            stats.return_value.available = int(5423.4 * 2**20 / .9)
            with memory.reserve('Export', output):
                pass
            calls = []
            def simulate(worker, image, settings, name, variant, calculate=True):
                if calculate:
                    self.assertLessEqual(memory.used, memory._current_limit())
                    calls.append(variant or name)
            with patch.object(engine, 'layer', side_effect=simulate), \
                    patch('core.layer_engine.layer_workers', return_value=1):
                with self.assertRaisesRegex(MemoryError, r'Output assembly.*6557.3 MiB.*5423.4 MiB'):
                    engine.prepare(None, source, params, assembly=output)
                self.assertEqual(calls, [])
                self.assertEqual(engine.prepare(None, source, params), 10)
                self.assertEqual(len(set(calls)), 10)
                self.assertEqual(calls[:4], ['nafe', 'wow', 'ael_iso_01', 'nrgf'])
            self.assertEqual(memory.reserved, 0)
            stats.return_value.available = int(4673.1 * 2**20 / .9)
            with self.assertRaisesRegex(MemoryError, r'Export.*5388.2 MiB.*4673.1 MiB'):
                with memory.reserve('Export', output):
                    self.fail()
        self.assertEqual(memory.reserved, 0)
        self.assertFalse(memory.pins)
