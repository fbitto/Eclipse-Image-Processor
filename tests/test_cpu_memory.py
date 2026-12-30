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

    def test_adaptive_ceiling_pressure_and_fallback(self):
        gib = 1024**3
        for size in (16, 32, 64):
            with self.subTest(size=size), patch('core.memory.physical_memory_bytes', return_value=size*gib), \
                    patch('core.memory.psutil.virtual_memory') as stats:
                memory = MemoryBudget()
                stats.return_value.available = size*gib
                with memory.reserve('busy', size*gib*4//5):
                    with self.assertRaises(MemoryError):
                        with memory.reserve('extra', 1):
                            self.fail()
                stats.return_value.available = 5*gib
                with memory.reserve('preview', gib):
                    with memory.reserve('filter', gib, workers=8) as workers:
                        self.assertEqual(workers, 3)
                stats.side_effect = OSError()
                with self.assertRaises(MemoryError):
                    with memory.reserve('fallback', size*gib//2 + 1):
                        self.fail()
                self.assertEqual(memory.reserved, 0)

    def test_cached_preparation_exact_fit_and_one_byte_short(self):
        worker = FilterWorker()
        self.engine.prepare(worker, self.source, self.params)
        changed = dict(self.params, mgn_gam=300)
        required = (256 + 4) * self.source.size
        self.memory.limit = self.memory.used + required - 1
        with self.assertRaisesRegex(MemoryError, r'MGN filter batch.*Shortfall 1\.00 B'):
            self.engine.prepare(worker, self.source, changed)
        self.memory.limit += 1
        with patch('core.layer_engine.observed_image', side_effect=AssertionError):
            self.assertEqual(self.engine.prepare(worker, self.source, changed), 1)
        reference = LayerEngine(MemoryBudget(2**20))
        np.testing.assert_array_equal(self.engine.render(worker, self.source, changed, {}),
                                      reference.render(worker, self.source, changed, {}))
        self.assertEqual(self.memory.reserved, 0)
        self.assertFalse(self.memory.pins)

    def test_limiting_filter_and_live_headroom(self):
        params = dict(self.params, rhef_enabled=True)
        required = (256 + 6 + 4) * self.source.size
        self.memory.installed = 2**20
        with patch('core.memory.psutil.virtual_memory') as stats, patch.object(self.engine, '_dispatch') as dispatch:
            stats.return_value.available = (required * 10 - 1) // 9
            with self.assertRaisesRegex(MemoryError, r'MGN filter batch.*Shortfall 1\.00 B'):
                self.engine.prepare(None, self.source, params)
            dispatch.assert_not_called()
            stats.return_value.available += 1
            self.engine.prepare(None, self.source, params)
            self.assertEqual(dispatch.call_args.args[2][0].label, 'RHEF')
        self.assertEqual(self.memory.reserved, 0)

    def test_publication_charges_shared_views_once(self):
        with self.memory.reserve_layers('batch', self.source.nbytes + 10, 0) as batch:
            batch.track(self.source[:, ::2], self.source.T)
            batch.track(self.source[::-1])
            self.assertEqual(self.memory.reserved, 10)
            self.assertEqual(self.memory.used, self.source.nbytes + 10)
        self.assertEqual(self.memory.reserved, 0)

    def test_reported_six_layer_export_capacity(self):
        shape = (7169, 10242)
        source = np.broadcast_to(np.float32(0.), shape)
        params = dict(sx=4959.38, sy=3484.71, sr=509.22, nrgf_enabled=True,
                      nafe_enabled=True, wow_enabled=True, tangential_enabled=True,
                      achf_enabled=True, achf_variants={
                          'adaptive': {'enabled': False}, 'ael_iso_04': {'enabled': True},
                          'ael_angular_4': {'enabled': True}})
        with patch('core.memory.physical_memory_bytes', return_value=65292*2**20), \
                patch('core.memory.psutil.virtual_memory') as stats:
            stats.return_value.available = 48*1024**3
            memory = MemoryBudget()
            engine = LayerEngine(memory)
            # Run the real PSB preflight and batch admission, stopping before
            # the six filters would materialize the broadcast canvas.
            rgb = np.broadcast_to(np.float32(0.), (*shape, 3))
            with memory.reserve('existing buffers', 6*1024**3), \
                    patch.object(engine, '_dispatch', side_effect=ProcessingCancelled) as dispatch:
                with self.assertRaises(ProcessingCancelled):
                    export_images(source, params, {}, 'out.tif', 'in.tif', source_rgb=rgb,
                                  export_layers=True, layers_format='psb', layer_cache=engine)
                self.assertEqual(len(dispatch.call_args.args[2]), 6)
                self.assertEqual(memory.reserved, 6*1024**3)
                self.assertFalse(memory.pins)
            self.assertEqual(memory.reserved, 0)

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

    def test_native_nafe_batch_does_not_reserve_future_composition(self):
        # WOW sets the peak at 320 B/px plus 6 B/px shared and 4 B/px output. Reproduce
        # admission without creating multi-gigabyte arrays or running the FFT.
        source = np.broadcast_to(np.float32(0.), (4593, 5798))
        params = dict(sx=3168, sy=2525, sr=272, nafe_enabled=True, wow_enabled=True,
                      mgn_enabled=True, nrgf_enabled=True, fnrgf_enabled=True)
        self.memory.limit = 12288 * 2**20
        occupied = self.memory.limit - int(10320.3 * 2**20) - 40 * source.size
        def dispatch(worker, image, pending, workers, batch, assembly):
            self.assertEqual(len(pending), 5)
            self.assertEqual(workers, 1)
            self.assertEqual(self.memory.reserved, occupied + source.size * 6)
            wow = next(task for task in pending if task.name == 'wow')
            batch.claim(lambda room: [wow])
            self.assertEqual(self.memory.reserved, occupied + source.size * 330)
            batch.release(wow.scratch)
            return 5
        with self.memory.reserve('other buffers', occupied), \
                patch('core.layer_engine.layer_workers', return_value=1), \
                patch.object(self.engine, '_dispatch', side_effect=dispatch) as batch, \
                patch.object(self.engine, '_render', return_value=source) as compose:
            self.engine.render(None, source, params, {})
            batch.assert_called_once()
            compose.assert_called_once()
        self.assertEqual(self.memory.reserved, 0)
        self.assertFalse(self.memory.pins)

    def test_low_memory_nafe_preview_and_cold_psb_match_roomy_budget(self):
        import tempfile
        from pathlib import Path
        import tifffile
        params = dict(sx=16, sy=16, sr=4, nafe_enabled=True, nafe_sigma=150., nafe_window=9)
        expected = LayerEngine(MemoryBudget(2**20)).render(FilterWorker(), self.source, params, {})
        self.memory.limit = 410 * self.source.size
        actual = self.engine.render(FilterWorker(), self.source, params, {})
        np.testing.assert_array_equal(actual, expected)
        self.engine.clear()
        rgb = np.repeat(self.source[..., None], 3, axis=2)
        self.memory.limit = 430 * self.source.size
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'native.tif'
            export_images(self.source, params, {}, str(out), 'original.tif',
                          layer_cache=self.engine, source_rgb=rgb, export_layers=True, layers_format='psb')
            self.assertTrue((out.parent/'native_PS_layers.psb').is_file())
            self.assertEqual(tifffile.imread(out).shape, rgb.shape)
        self.assertEqual(self.memory.reserved, 0)
        self.assertFalse(self.memory.pins)

    def test_native_nafe_uses_largest_fitting_level_count(self):
        from core.ael_nafe import scratch_bytes
        image = np.broadcast_to(np.float32(0.), (2048, 2048))
        params = dict(nafe_enabled=True)
        for levels in (1, 3, 5, 8):
            scratch = scratch_bytes(image.shape, params, levels)
            self.memory.limit = image.nbytes + 10 * image.size + scratch
            with patch('core.ael_nafe.memory_bounded_workers', return_value=10), \
                    patch.object(self.engine, 'layer', return_value=None) as layer:
                self.engine.prepare(None, image, params)
            self.assertEqual(layer.call_args.args[2]['_nafe_level_workers'], levels)
            self.assertEqual(self.memory.reserved, 0)
            self.assertNotIn('_nafe_level_workers', params)

    def test_guided_wow_charges_padded_canvas_and_strips(self):
        from core.layer_engine import _scratch_bytes
        image = np.broadcast_to(np.float32(0.), (4593, 5797))
        params = dict(wow_mode='ael_bilateral')
        with patch('core.ael_wow.memory_bounded_workers', return_value=10):
            eight = _scratch_bytes('wow', image, params)
            ten = _scratch_bytes('wow', image, dict(params, wow_scales=10))
        self.assertLess(eight, ten)
        self.assertLess(ten, _scratch_bytes('wow', image, {}))

    def test_nafe_level_fallback_is_exact_and_cacheable(self):
        params = dict(sx=16, sy=16, sr=4, nafe_enabled=True, nafe_sigma=150., nafe_window=9)
        worker = FilterWorker()
        with patch('core.ael_nafe.memory_bounded_workers', return_value=2):
            roomy = LayerEngine(MemoryBudget(2**20))
            expected = roomy.render(worker, self.source, params, {})
            self.assertEqual(roomy.layer(worker, self.source, params, 'nafe')['mapping']['level_workers'], 2)
            self.memory.limit = 300 * self.source.size
            actual = self.engine.render(worker, self.source, params, {})
            cached = self.engine.layer(worker, self.source, params, 'nafe', calculate=False)
            self.assertEqual(cached['mapping']['level_workers'], 1)
            np.testing.assert_array_equal(actual, expected)
        self.assertNotIn('_nafe_level_workers', params)
        self.assertFalse(self.memory.pins)
        self.assertEqual(self.memory.reserved, 0)

    def test_nafe_rejects_insufficient_memory_and_never_retries_operator_errors(self):
        params = dict(nafe_enabled=True, nafe_window=9)
        with patch.object(self.engine, '_dispatch', side_effect=MemoryError('operator')) as batch:
            self.memory.limit = 230 * self.source.size
            with self.assertRaisesRegex(MemoryError, 'NAFE filter batch'):
                self.engine.prepare(None, self.source, params)
            batch.assert_not_called()
            self.memory.limit = 500 * self.source.size
            with self.assertRaisesRegex(MemoryError, 'operator'):
                self.engine.prepare(None, self.source, params)
            batch.assert_called_once()
        self.assertEqual(self.memory.reserved, 0)

    def test_batch_reduces_workers_before_submitting_filters(self):
        params = dict(self.params, wow_enabled=True, wow_str=100)
        self.memory.limit = self.source.size * 400
        with patch('core.layer_engine.layer_workers', return_value=2), \
             patch.object(self.engine, 'layer', return_value=None) as layer, \
             patch('core.layer_scheduler.log') as events:
            self.engine.prepare(None, self.source, params)
            self.assertEqual(layer.call_count, 4)
            self.assertTrue(any('scratch limit' in str(call) for call in events.call_args_list))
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
