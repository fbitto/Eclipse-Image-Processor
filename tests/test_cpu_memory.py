"""Small deterministic canvases exercise job admission without exhausting RAM."""
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from core.cancellation import ProcessingCancelled, cancellation_scope, check_cancelled
from core.export import export_images
from core.filters import FilterWorker
from core.image_data import observed_image
from core.layer_engine import LayerEngine
from core.memory import MemoryBudget
from core.presentation import PresentationCache
from core.result_cache import mask_revisions, parameter_signature


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.source = np.arange(1024, dtype=np.float32).reshape(32, 32)
        self.params = dict(sx=16, sy=16, sr=4, mgn_enabled=True, mgn_str=100,
                           mgn_gam=320, mgn_sigmas=(1., 2.), mgn_opacity=50)
        self.memory = MemoryBudget(1024**2)
        self.engine = LayerEngine(self.memory)

    def test_short_budget_prevents_filter_snapshot_and_export(self):
        self.memory.limit = self.source.nbytes + 1
        with patch.object(self.engine, '_calculate') as calculate:
            with self.assertRaisesRegex(MemoryError, 'MGN.*smaller image'):
                self.engine.prepare(None, self.source, self.params)
            calculate.assert_not_called()
        with self.assertRaisesRegex(MemoryError, 'Export snapshot'):
            self.engine.copy_for_export(self.source)
        with patch('core.export.available_export_path') as path:
            with self.assertRaisesRegex(MemoryError, 'Export needs'):
                export_images(self.source, self.params, {}, 'out.tif', 'in.tif',
                              layer_cache=self.engine, export_layers=True)
            path.assert_not_called()
        self.assertEqual(self.memory.reserved, 0)
        self.assertFalse(self.memory.pins)

    def test_concurrent_jobs_share_capacity_and_release_on_cancel(self):
        event = Event()
        with self.memory.reserve('export', 512 * 1024):
            with self.memory.reserve('filter', 200 * 1024, workers=4) as count:
                self.assertEqual(count, 2)
                with self.assertRaises(MemoryError):
                    with self.memory.reserve('another', 128 * 1024):
                        self.fail('Reservation should have failed')
        def cancel(*args):
            event.set()
            check_cancelled()
        with patch.object(self.engine, '_calculate', side_effect=cancel), cancellation_scope(event, check_at_exit=False):
            with self.assertRaises(ProcessingCancelled):
                self.engine.prepare(None, self.source, self.params)
        self.assertEqual(self.memory.reserved, 0)
        self.assertFalse(self.memory.pins)

    def test_byte_pressure_releases_inactive_cache_and_preserves_live_views(self):
        cache = PresentationCache(memory=self.memory)
        settings = dict(scale=1.)
        cache.base_u16(self.source, {}, settings)
        self.assertEqual(self.memory.used, self.source.nbytes + self.source.size * 2)
        self.memory.track(self.source[:, ::2])
        self.memory.limit = self.source.nbytes + 100
        with self.memory.reserve('next', 100):
            self.assertIsNone(cache.lookup(self.source, None, settings))
            self.assertEqual(self.memory.used, self.memory.limit)

    def test_source_replacement_pinned_entry_and_snapshot_sharing(self):
        worker = FilterWorker()
        self.engine.prepare(worker, self.source, self.params)
        before = self.memory.used
        copy = self.engine.copy_for_export(self.source)
        snapshot = self.engine.snapshot(self.source, copy)
        self.assertEqual(self.memory.used, before + copy.nbytes)
        self.assertEqual(snapshot.prepare(worker, copy, self.params), 0)
        snapshot.clear()
        del copy
        with self.memory.pin(self.source):
            for i in range(6):
                other = self.source + i
                self.engine.prepare(worker, other, self.params)
                self.assertLessEqual(len(self.engine.sources), 2)
                self.assertIn(id(self.source), self.engine.sources)
            self.memory.limit = self.memory.used
            with self.memory.reserve('pressure', 1):
                self.assertEqual(list(self.engine.sources), [id(self.source)])
        self.engine.clear()
        del other
        self.assertEqual(self.memory.used, self.source.nbytes)

    def test_one_preparation_per_mask_revision_and_resolution(self):
        mask = np.ones((32, 64), bool)[:, ::2]
        params = dict(self.params, valid_mask=mask, wow_enabled=True, wow_str=100, wow_scales=1)
        worker = FilterWorker()
        with patch('core.layer_engine.observed_image', wraps=observed_image) as prepare:
            self.engine.prepare(worker, self.source, params)
            self.engine.prepare(worker, self.source, dict(params, mgn_gam=300))
            self.assertEqual(prepare.call_count, 1)
            mask[3, 5] = False
            self.engine.prepare(worker, self.source, params)
            self.assertEqual(prepare.call_count, 2)
            prepared, valid, stats = self.engine._observations(self.source, params)
            self.assertTrue(np.isnan(prepared[3, 5]))
            self.assertFalse(valid[3, 5])
            self.assertTrue(mask.flags.writeable)
            for array in (prepared, valid, stats):
                self.assertFalse(array.flags.writeable)

    def test_strided_signature_and_nonfinite_observations(self):
        source = self.source[:, ::-2]
        source[2, 1] = np.inf
        source[5, 0] = np.nan
        valid = np.isfinite(self.source)[:, ::-2]
        with self.assertRaises(ValueError):
            observed_image(source, np.ones_like(valid))
        prepared, _ = observed_image(source, valid)
        np.testing.assert_array_equal(prepared, np.where(valid, source, np.nan))
        params = dict(valid_mask=valid)
        with mask_revisions(params):
            first = parameter_signature(params)
            self.assertEqual(first, parameter_signature(dict(valid_mask=valid.copy())))
        valid[0, 0] = False
        self.assertNotEqual(first, parameter_signature(params))

    def test_broadcast_geometry_matches_dense_at_bin_edges(self):
        worker = FilterWorker()
        y, x = np.indices(self.source.shape, dtype=np.float64)
        for cx, cy in [(16., 16.), (10.25, 8.75)]:
            r = np.hypot(x-cx, y-cy)
            for mode in ('continuous', 'legacy'):
                with self.subTest(center=(cx, cy), mode=mode):
                    operator = ('core.continuous_fnrgf.continuous_fnrgf' if mode == 'continuous'
                                else 'core.filters.fnrgf_normalize')
                    output = np.where((r >= 4) & (r < 16), 1., np.nan)
                    with patch(operator, return_value=output) as fn:
                        result = worker.run_fnrgf_native(self.source, 100, 1, 8, 0, 10, 40,
                                                         12, cx, cy, 4, operator_output=True, mode=mode)
                        radius = fn.call_args.args[1]
                        np.testing.assert_array_equal(radius, r if mode == 'continuous' else r/4)
                        np.testing.assert_array_equal(fn.call_args.args[2], np.arctan2(y-cy, x-cx))
                        np.testing.assert_array_equal(np.isfinite(result), np.isfinite(output))
                    operator = ('core.radial_continuous.rhef_continuous_normalize' if mode == 'continuous'
                                else 'core.filters.rhef_normalize')
                    with patch(operator, return_value=output) as fn:
                        worker.run_rhef_native(self.source, 100, 10, 100, cx, cy, 4,
                                               operator_output=True, mode=mode)
                        np.testing.assert_array_equal(fn.call_args.args[1], r)
                        if mode == 'continuous':
                            angles = np.mod(-np.degrees(np.arctan2(x-cx, cy-y)), 360).astype(np.float32)
                            np.testing.assert_array_equal(fn.call_args.kwargs['position_angles'], angles)

    def test_batch_reduces_workers_before_submitting_filters(self):
        params = dict(self.params, wow_enabled=True, wow_str=100)
        self.memory.limit = self.source.size * 400
        with patch('core.layer_engine.layer_workers', return_value=2), \
             patch.object(self.engine, '_dispatch', return_value=2) as dispatch:
            self.engine.prepare(None, self.source, params)
            self.assertEqual(dispatch.call_args.args[-1], 1)
        self.assertEqual(self.memory.reserved, 0)

    def test_concurrent_export_failure_does_not_leak_reservations(self):
        with self.memory.reserve('other preview', 100):
            with patch('core.export.available_export_path', side_effect=OSError('disk error')):
                with self.assertRaisesRegex(OSError, 'disk error'):
                    export_images(self.source, self.params, {}, 'out.tif', 'in.tif',
                                  layer_cache=self.engine, export_layers=True)
            self.assertEqual(self.memory.reserved, 100)
            self.assertFalse(self.memory.pins)

    def test_oversized_canvas_is_rejected_without_materializing_it(self):
        # A scalar broadcast gives the scheduler the real 80 MP dimensions.
        source = np.broadcast_to(np.float32(0.), (8000, 10000))
        self.memory.limit = 12 * 1024**3
        with patch.object(self.engine, '_dispatch') as dispatch:
            with self.assertRaisesRegex(MemoryError, 'FNRGF'):
                self.engine.prepare(None, source, dict(fnrgf_enabled=True))
            dispatch.assert_not_called()
        self.assertEqual(self.memory.reserved, 0)

    def test_masked_float32_conversion_and_area_resize_preserve_support(self):
        from core.image_data import resize_observed
        image = self.source[:, ::-1].astype(np.float64)
        valid = np.ones_like(image, dtype=bool)
        valid[0, 0] = False
        image[0, 0] = np.finfo(np.float64).max
        with np.errstate(over='raise'):
            canvas, _ = observed_image(image, valid, dtype=np.float32)
        self.assertTrue(np.isnan(canvas[0, 0]))
        image[0, 0] = np.nan
        before = image.copy()
        expected = image.reshape(16, 2, 16, 2).mean(axis=(1, 3)).astype(np.float32)
        np.testing.assert_array_equal(resize_observed(image, (16, 16)), expected)
        np.testing.assert_array_equal(image, before)
