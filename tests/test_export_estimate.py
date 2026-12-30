"""Export projections use the scheduler without submitting work or changing the cache."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from core.cancellation import ProcessingCancelled
from core.export_crop import ExportCrop, assembly_bytes, compact_psb
from core.export_estimate import _disk_bytes, _schedule, forecast
from core.filter_history import FilterHistory
from core.filters import FilterWorker
from core.layer_engine import LayerEngine
from core.layer_scheduler import Task
from core.memory import MemoryBudget
from gui.edit_session import estimate_folder, estimate_html


class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.engine = LayerEngine(MemoryBudget(limit=1 << 30))
        self.source = np.linspace(.1, 1, 48 * 64, dtype=np.float32).reshape(48, 64)
        self.params = dict(sx=32., sy=24., sr=6., mgn_enabled=True, mgn_str=10, mgn_gam=32)

    def report(self, **kwargs):
        return forecast(self.engine, self.source, self.params, False, 'psb', Path.cwd(), **kwargs)

    def test_only_recent_comparable_timings_contribute(self):
        history = FilterHistory()
        for seconds in (900, 800, 1, 2, 3, 4, 200):
            history.record('wow', None, dict(wow_mode='ael_bilateral', wow_scales=8), 5000, seconds)
        history.record('wow', None, dict(wow_mode='ael_bilateral', wow_scales=8), 50, 900)
        settings = dict(wow_mode='ael_bilateral', wow_scales=8, wow_opacity=15)
        self.assertEqual(history.estimate('wow', None, settings, 7500), 4.5)
        self.assertIsNone(history.estimate('wow', None, settings, 50000))
        self.assertIsNone(history.estimate('wow', None, dict(settings, wow_scales=6), 5000))
        self.assertIsNone(history.estimate('wow', None, dict(settings, wow_mode='other'), 5000))
        self.assertIsNone(history.estimate('achf', 'ael_iso_01', settings, 5000))

    def test_snapshot_history_outlives_cache_but_is_local_to_window(self):
        copied = self.source.copy()
        snapshot = self.engine.snapshot(self.source, copied)
        snapshot.prepare(FilterWorker(), copied, self.params)
        snapshot.clear()
        self.assertIn('1/1 filters timed this session', self.report())
        self.assertIsNone(LayerEngine().history.estimate('mgn', None, self.params, self.source.size))
        self.assertIn('0/1 filters timed this session',
                      self.report(crop=ExportCrop(20, 15, 20, 20, 'first')))

    def test_cached_layers_cost_no_filter_time_and_forecast_is_read_only(self):
        for factor in (1, 2):
            image = self.source * factor
            self.engine.prepare(FilterWorker(), image, dict(self.params, valid_mask=np.isfinite(image)))
        keys = list(self.engine.sources)
        usage = self.engine.memory.used
        with patch.object(self.engine, '_calculate', side_effect=AssertionError('Calculated a layer')):
            self.report()
            report = forecast(self.engine, image, self.params, False, None, Path.cwd())
        self.assertIn('No filter calculations needed', report)
        self.assertEqual(list(self.engine.sources), keys)
        self.assertEqual(self.engine.memory.used, usage)
        self.assertEqual(self.engine.memory.reserved, 0)

    def test_worker_estimate_respects_the_actual_snapshot_mask(self):
        self.engine.prepare(FilterWorker(), self.source, self.params)
        self.assertIn('1/1 filters cached', self.report(snapshot=False))
        self.assertIn('0/1 filters cached', self.report(snapshot=True))

    def test_partial_cache_credits_only_matching_observations(self):
        self.engine.prepare(FilterWorker(), self.source, self.params)
        used = self.engine.memory.used
        self.engine.memory.limit = used + (256 + 4) * self.source.size
        self.params['mgn_gam'] += 1
        self.assertNotIn('Image budget short', self.report(snapshot=False))
        self.params['sx'] += 1
        self.assertIn('Image budget short by ~18.00 KiB', self.report(snapshot=False))
        self.assertEqual(self.engine.memory.used, used)
        self.assertEqual(self.engine.memory.reserved, 0)

    def test_cancelled_or_failed_filter_does_not_train_estimate(self):
        for error in (ProcessingCancelled, RuntimeError):
            with patch.object(self.engine, '_calculate', side_effect=error):
                with self.assertRaises(error):
                    self.engine.layer(None, self.source, self.params, 'mgn')
            self.assertIn('0/1 filters timed this session', self.report())

    def test_estimate_uses_measured_time_and_skips_tiny_preview(self):
        history = self.engine.history
        history.record('mgn', None, self.params, self.source.size // 4, 1000)
        self.assertIn('~1–2 s', self.report())
        history.record('mgn', None, self.params, self.source.size, 10)
        self.assertIn('~8–15 s', self.report())

    def test_admission_respects_memory_and_nafe_wow_exclusion(self):
        a = Task('nafe', None, {}, 'NAFE', 80, (20, 40, 60, 80), native_nafe=True)
        b = Task('wow', None, {'wow_mode': 'ael_bilateral'}, 'WOW', 70)
        c = Task('rhef', None, {}, 'RHEF', 50)
        times = dict(NAFE=30, WOW=15, RHEF=8)
        with patch('core.export_estimate.CPU_CORES', 10):
            self.assertEqual(_schedule([a, b], times, 2, 200), (80, 45))
            self.assertEqual(_schedule([a, c], times, 2, 200), (130, 30))
            self.assertEqual(_schedule([a, c], times, 2, 55), (50, 38))
            self.assertEqual(_schedule([a, c], times, 2, 0), (50, 38))
            self.assertEqual(_schedule([], {}, 1, -1), (0, 0))

    def test_shortfalls_and_unknown_space_are_advisory(self):
        self.engine.memory.limit = 1
        with patch('core.export_estimate.shutil.disk_usage', return_value=SimpleNamespace(free=0)):
            report = self.report()
        self.assertIn('Image budget short', report)
        self.assertIn('Disk space may be short', report)
        self.assertIn('<b>Image budget short', estimate_html(report))
        self.assertIn('&lt;folder&gt;', estimate_html('Unavailable — <folder>'))
        with patch('core.export_estimate.shutil.disk_usage', side_effect=OSError):
            self.assertIn('free space unknown', self.report())

    def test_schedule_includes_only_started_outputs_and_final_assembly(self):
        a = Task('a', None, {}, 'A', 10, output=10)
        b = Task('b', None, {}, 'B', 80, output=10)
        times = dict(A=2, B=5)
        with patch('core.export_estimate.CPU_CORES', 2):
            self.assertEqual(_schedule([a, b], times, 2, 90), (90, 7))
            self.assertEqual(_schedule([a, b], times, 2, 110), (110, 5))
            self.assertEqual(_schedule([a, b], times, 2, 0, assembly=85), (105, 7))

    def test_disk_includes_masks_companions_and_temporary_planes(self):
        def disk(layers, masks=0, **kwargs):
            options = dict(linear=False, post=False, correction=False, prominences=False, grades=0, dark=False)
            options.update(kwargs)
            return _disk_bytes(10000, True, layers, 4, masks, **options)
        self.assertEqual(disk('tiff')[1], 0)
        self.assertGreater(disk(None, linear=True)[0], disk(None)[0])
        base, temporary = disk('psb')
        self.assertGreater(temporary, 0)
        for option in ({'masks': 2}, {'correction': True}, {'prominences': True}, {'grades': 2},
                       {'dark': True}, {'post': True}):
            output, spool = disk('psb', **option)
            self.assertGreater(output, base)
            self.assertGreater(spool, temporary)

    def test_compact_assembly_includes_grading_and_prominence_storage(self):
        shape = (1024, 192)
        size = 1024 * 192
        self.assertTrue(compact_psb(shape, True, 'psb'))
        self.assertFalse(compact_psb((1023, 192), True, 'psb'))
        self.assertFalse(compact_psb(shape, False, 'psb'))
        self.assertFalse(compact_psb(shape, True, 'tiff'))
        compact = assembly_bytes(size, True, True, compact=True, masks=10)
        self.assertEqual(compact, 164 * size)
        charges = dict(calibrate=12, dark=8, post=8, correction=48)
        for key, extra in charges.items():
            option = {key: True}
            self.assertTrue(compact_psb(shape, True, 'psb', **option))
            self.assertEqual(assembly_bytes(size, True, True, compact=True, masks=10, **option),
                             compact + extra * size)
            for other in charges.keys() - {key}:
                self.assertFalse(compact_psb(shape, True, 'psb', **option, **{other: True}))
        self.assertEqual(assembly_bytes(size, True, True, compact=True, masks=10,
                                        grades=2, prominences=True), 212 * size)
        self.assertEqual(assembly_bytes(size, True, True, masks=10), 268 * size)
        self.engine.memory.limit = compact
        source = np.ones(shape, np.float32)
        def estimate(**options):
            return forecast(self.engine, source, {}, True, 'psb', Path.cwd(), **options)
        with patch('core.export_estimate.shutil.disk_usage',
                   side_effect=[SimpleNamespace(free=1 << 30), SimpleNamespace(free=24 * size - 1)]):
            report = estimate(post=True, crop=ExportCrop(0, 0, 128, 512))
        self.assertIn('temporary RGB files', report)
        self.assertIn('NXT temporary space may be short by ~1.00 B', report)
        self.assertNotIn('Image budget short', estimate())
        self.assertIn('Image budget short', estimate(grades=2))
        self.engine.memory.limit = size * 189  # RGB16, two grades and export snapshot
        self.assertNotIn('Image budget short', estimate(grades=2))
        self.assertIn('Image budget short', estimate(grades=2, prominences=True))
        self.engine.memory.limit += size * 8
        self.assertNotIn('Image budget short', estimate(grades=2, prominences=True))

    def test_strip_assembly_rechecks_the_regular_path_and_bounds_the_grade_fit(self):
        source = np.broadcast_to(np.float32(0.), (7169, 10242))
        pixels = source.size
        options = dict(grades=2, prominences=True, grade_radius=465.985)
        def charge(**changes):
            return assembly_bytes(pixels, True, True, compact=True, masks=10, **(options | changes))
        self.assertEqual(charge(), 68 * pixels)
        self.assertEqual(charge(room=212 * pixels - 1), 68 * pixels)
        self.assertEqual(charge(room=212 * pixels), 212 * pixels)
        for extra in (dict(grade_radius=None), dict(grade_radius=1600.), dict(grades=1),
                      dict(correction=True), dict(calibrate=True), dict(post=True), dict(dark=True)):
            self.assertGreater(charge(**extra), 144 * pixels)
        # With no cold filters, exactly the strip workspace is enough.
        def report():
            return forecast(self.engine, source, {}, True, 'psb', Path.cwd(), snapshot=False, **options)
        self.engine.memory.limit = charge() - 1
        self.assertIn('short by ~1.00 B', report())
        self.engine.memory.limit += 1
        self.assertNotIn('Image budget short', report())
        self.assertIn('Peak workspace +4.65 GiB', report())
        self.engine.memory.limit = 192 * pixels
        self.assertIn('Peak workspace +13.13 GiB', report())

    def test_crop_first_keeps_the_native_gradient_fit_in_the_strip_budget(self):
        radius = 465.985
        pixels = 4096 * 3072
        options = dict(compact=True, masks=10, grades=2, grade_radius=radius, prominences=True)
        # The 2797 × 1539 fit no longer fits in a tenth of the cropped area.
        expected = 68 * pixels + 256 * (2797 * 1539 - pixels // 10)
        self.assertEqual(assembly_bytes(pixels, True, True, **options), expected)
        self.assertLess(expected, 212 * pixels)
        self.assertEqual(assembly_bytes(pixels, True, True, room=212 * pixels, **options), 212 * pixels)
        options['grade_radius'] = 700.
        self.assertEqual(assembly_bytes(pixels, True, True, **options), 212 * pixels)

    def test_only_stage_cache_misses_with_space_for_the_complete_bundle(self):
        from core.export_estimate import export_plan

        source = np.broadcast_to(np.float32(0.), (7169, 10242))
        params = dict(sx=5428., sy=3513., sr=466., nrgf_enabled=True, mgn_enabled=True)
        expected = 4 * source.size
        final, temp = _disk_bytes(source.size, True, 'psb', 2, 0, linear=True, post=False,
                                  correction=False, prominences=False, grades=0, dark=False)
        self.engine.memory.limit = 8 << 30
        with patch.object(self.engine, 'layer', side_effect=lambda *args: {} if args[3] == 'mgn' else None), \
                patch('core.export_estimate.shutil.disk_usage') as disk:
            def plan():
                return export_plan(self.engine, source, params, True, 'psb', Path.cwd(), snapshot=False)
            disk.return_value.free = final + temp + expected
            report, staged, _ = plan()
            self.assertEqual(staged, expected)
            self.assertIn('Temporary filter planes', report)
            disk.return_value.free -= 1
            self.assertEqual(plan()[1], 0)
            disk.return_value.free += 1
            self.engine.memory.limit = 32 << 30
            self.assertEqual(plan()[1], 0)

    def test_cached_layers_still_need_time_to_materialize_masks_before_trimming(self):
        source = np.broadcast_to(np.float32(1.), (4587, 5810))
        params = dict(sx=3167., sy=2487., sr=274.)
        keys = ('nrgf', 'fnrgf', 'rhef', 'mgn', 'wow', 'nafe', 'tangential')
        params.update({name + '_enabled': True for name in keys})
        crop = ExportCrop(2144, 1718, 2048, 1536)
        with patch.object(self.engine, 'layer', return_value={}):
            def estimate():
                return forecast(self.engine, source, params, True, 'psb', Path.cwd(), crop, snapshot=False)
            self.assertIn('~4–8 s', estimate())
            params['radial_profiles'] = {name: dict(enabled=True, points=[[1, 1], [4, .2]])
                                         for name in keys}
            self.assertIn('~6–12 s', estimate())

    def test_invalid_crop_first_does_not_hide_full_estimate(self):
        report = estimate_folder(self.engine, self.source, self.params, False, 'psb',
                                 Path.cwd(), ExportCrop(0, 0, 10, 10), {}, False, False)
        self.assertIn('Process full image', report)
        self.assertIn('Disk', report)
        self.assertIn('Crop first\nUnavailable', report)
        self.assertIn('centers', report)

    def test_crop_first_checks_manual_sky_samples_for_neutral_grade(self):
        crop = ExportCrop(10, 10, 40, 30)
        def estimate(points):
            return estimate_folder(self.engine, self.source, self.params, True, 'psb',
                                   Path.cwd(), crop, {'neutral_grade': {}}, False, False,
                                   background={'points': points})
        points = [(1, 1)] + [(x, 12) for x in range(12, 32, 4)]
        self.assertIn('Crop first\nUnavailable — Neutral color grade', estimate(points))
        self.assertNotIn('Unavailable', estimate(points + [(36, 12)]))
