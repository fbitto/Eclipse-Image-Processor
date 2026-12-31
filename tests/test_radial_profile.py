"""Mask geometry, bypass, layer cache reuse and cost reporting."""
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from core.export_crop import ExportCrop
from core.export_estimate import forecast
from core.layer_engine import LayerEngine, VARIANTS
from core.pipeline import prepare_parameters
from core.radial_profile import contrast_plane, layer_mask, mask_rows, opacity_curve, validate_profiles


class RadialTests(unittest.TestCase):
    def setUp(self):
        self.profile = dict(enabled=True, points=[[1., 0.], [3., 1.]])
        self.params = dict(sx=7., sy=5., sr=2., radial_profiles=dict(mgn=self.profile))

    def test_mask_is_native_and_translation_invariant(self):
        p = self.params
        mask = layer_mask(p, 'mgn', (15, 23))
        np.testing.assert_array_equal(mask[5, 7:15],
            np.rint(np.array([0, 0, 0, .15625, .5, .84375, 1, 1])*65535))
        np.testing.assert_array_equal(mask[3:7], mask_rows(p, self.profile['points'], 23, 3, 7))
        crop = ExportCrop(9, 2, 8, 7)
        np.testing.assert_array_equal(crop.cut(mask), layer_mask(crop.parameters(p), 'mgn', (7, 8)))

    def test_psb_reads_native_mask_strips_after_trimming(self):
        params = dict(self.params, sx=218.4, sy=131.6, sr=64.7, radial_axis_ratio=.93)
        mask = layer_mask(params, 'mgn', (370, 517), lazy=True)
        expected = mask_rows(params, self.profile['points'], 517, 0, 370)
        crop = ExportCrop(29, 48, 403, 287)
        trimmed = crop.cut(mask)
        params['sx'] = 1.
        self.profile['points'][0][1] = 1.
        self.assertNotIsInstance(trimmed, np.ndarray)
        np.testing.assert_array_equal(np.vstack([trimmed[:59], trimmed[59:]]), crop.cut(expected))
        np.testing.assert_array_equal(mask[:], expected)

    def test_smooth_falloff_through_unequally_spaced_points(self):
        points = [[1., 1.], [1.9841, .7452], [3.95, .342], [5.75, .2]]
        curve = opacity_curve(points)
        x, y = np.asarray(points).T
        np.testing.assert_allclose(curve(x), y)
        for radius in x[1:-1]:
            slopes = curve(radius + np.array([-1.e-7, 0., 1.e-7]), nu=1)
            self.assertTrue(np.all(slopes < -.1))
            np.testing.assert_allclose(slopes, slopes[1], atol=1.e-6)
        samples = np.arange(700)/100
        expected = np.rint(curve(samples)*65535).astype(np.uint16)
        actual = mask_rows(dict(sx=0, sy=0, sr=100), points, len(samples), 0, 1)
        np.testing.assert_array_equal(actual[0], expected)

    def test_extrema_flat_intervals_and_constant_tails(self):
        points = [[.1, .2], [1., .9], [1.01, .4], [3., .4], [8., 1.]]
        curve = opacity_curve(points)
        np.testing.assert_allclose(curve([0., .1, 8., 1.e6]), [.2, .2, 1., 1.])
        np.testing.assert_allclose(curve([x for x, _ in points], nu=1), 0.)
        for (x, y), (u, v) in zip(points, points[1:]):
            values = curve(np.linspace(x, u, 201))
            self.assertGreaterEqual(values.min(), min(y, v)-1.e-12)
            self.assertLessEqual(values.max(), max(y, v)+1.e-12)

    def test_rounded_aspect_ratio_uses_native_pixel_centers(self):
        p = self.params
        preview = prepare_parameters(p, (15, 27), (5, 9), (5, 3))
        native = layer_mask(p, 'mgn', (15, 27))
        np.testing.assert_array_equal(layer_mask(preview, 'mgn', (5, 3)), native[1::3, 4::9])

    def test_missing_disabled_uniform_and_independent_variants(self):
        p = self.params
        for key in VARIANTS:
            p['radial_profiles'][key] = dict(self.profile, enabled=key == 'adaptive')
            self.assertEqual(layer_mask(p, key, (15, 23)) is not None, key == 'adaptive')
        self.assertIsNone(layer_mask(p, 'wow', (4, 4)))
        self.profile['points'][0][1] = 1.
        self.assertIsNone(layer_mask(p, 'mgn', (4, 4)))

    def test_rejects_nonfinite_duplicate_or_unknown(self):
        for pair in [[1., .3], [2., np.nan], [np.inf, .5], [2., 1.01], [True, 1]]:
            with self.assertRaises(ValueError):
                validate_profiles(dict(wow=dict(enabled=True, points=[[1., 1.], pair])))
        with self.assertRaises(ValueError):
            validate_profiles({'achf':self.profile})

    def test_blending_preserves_fractional_support_and_global_opacity(self):
        engine = LayerEngine()
        source = np.ones((13, 17), np.float32)
        alpha = np.full(source.shape, 32768, np.uint16)
        alpha[0] = 0
        layer = dict(image=np.zeros_like(alpha), alpha=alpha, mode='Multiply')
        p = dict(self.params, mgn_enabled=True, mgn_opacity=50)
        with patch.object(engine, 'layer', return_value=layer):
            result = engine.render(None, source, p, {}, calculate=False, base=source)
        expected = 1 - alpha/65535 * (128/255) * (layer_mask(p, 'mgn', source.shape)/65535)
        np.testing.assert_allclose(result, expected, rtol=1e-7)
        self.assertTrue((alpha[1:] == 32768).all())

    def test_contrast_uses_native_pixel_centers_and_preserves_input(self):
        from core.psb_stream import RowPlane
        from tempfile import TemporaryDirectory
        p = dict(sx=7.25, sy=4.75, sr=3., radial_contrast=dict(nrgf=self.profile))
        image = np.random.default_rng(6).integers(0, 65536, (15, 27), dtype=np.uint16)
        original = image.copy()
        validate_profiles(p['radial_contrast'], contrast=True)
        with self.assertRaises(ValueError):
            validate_profiles(dict(wow=self.profile), contrast=True)
        self.assertIs(contrast_plane(p, 'fnrgf', image), image)
        weights = mask_rows(p, self.profile['points'], 27, 0, 15)/65535.
        expected = np.rint((.5 + weights*(image/65535.-.5))*65535).astype(np.uint16)
        preview = prepare_parameters(p, image.shape, (5, 3), (5, 3))
        np.testing.assert_array_equal(contrast_plane(preview, 'nrgf', image[1::3, 4::9])[:],
                                      expected[1::3, 4::9])
        with TemporaryDirectory() as folder:
            cropped = ExportCrop(3, 2, 15, 9)
            plane = contrast_plane(p, 'nrgf', RowPlane.stage(folder, image))
            np.testing.assert_array_equal(cropped.cut(plane)[:], cropped.cut(expected))
        np.testing.assert_array_equal(image, original)
        self.profile['enabled'] = False
        self.assertIs(contrast_plane(p, 'nrgf', image), image)
        self.profile.update(enabled=True, points=[[1, 1], [3, 1]])
        self.assertIs(contrast_plane(p, 'nrgf', image), image)

    def test_zero_contrast_uses_strength_adjusted_midpoint(self):
        points = dict(enabled=True, points=[[1, 0], [3, 0]])
        p = dict(self.params, radial_contrast=dict(fnrgf=points))
        pixels = np.array([[0, 2048, 65535]], dtype=np.uint16)
        for strength, expected in ((100, 32768), (50, 49151), (0, 65535)):
            plane = contrast_plane(dict(p, fnrgf_str=strength), 'fnrgf', pixels)
            np.testing.assert_array_equal(plane[:], expected)

    def test_contrast_only_edit_and_cancel_reuse_cached_filter(self):
        from core.filters import FilterWorker
        from core.cancellation import ProcessingCancelled
        from core.memory import MemoryBudget
        engine = LayerEngine(MemoryBudget(limit=1 << 30))
        source = np.random.default_rng(13).random((128, 160), dtype=np.float32)
        params = dict(sx=80., sy=64., sr=20., nrgf_enabled=True, nrgf_opacity=40,
                      valid_mask=np.isfinite(source))
        worker = FilterWorker()
        def render():
            return engine.render(worker, source, params, {}, base=source)
        original = render()
        cached = engine.layer(worker, source, params, 'nrgf', calculate=False)
        pixels = cached['image'].copy()
        with patch.object(engine, '_calculate', side_effect=AssertionError('cache miss')):
            params['radial_contrast'] = dict(nrgf=self.profile)
            with patch('core.radial_profile.check_cancelled', side_effect=ProcessingCancelled):
                with self.assertRaises(ProcessingCancelled):
                    render()
            self.assertFalse(engine.memory.pins)
            self.assertEqual(engine.memory.reserved, 0)
            changed = render()
            self.assertTrue(np.any(original != changed))
            np.testing.assert_array_equal(cached['image'], pixels)
            self.profile['enabled'] = False
            np.testing.assert_array_equal(render(), original)

    def test_forecast_observes_native_cache_and_crop_first(self):
        from core.filters import FilterWorker
        engine = LayerEngine()
        source = np.linspace(.1, .9, 24*32, dtype=np.float32).reshape(24, 32)
        params = dict(self.params, valid_mask=np.isfinite(source), mgn_enabled=True, mgn_str=10, mgn_gam=32)
        def report(crop=None):
            return forecast(engine, source, params, False, 'psb', Path.cwd(), crop)
        self.assertIn('0/1 filters cached', report())
        engine.prepare(FilterWorker(), source, params)
        self.profile['points'][0][1] = .4
        self.assertIn('1/1 filters cached', report())
        self.assertIn('0/1 filters cached', report(ExportCrop(1, 1, 20, 20, 'first')))
        self.assertIn('1/1 filters cached', report(ExportCrop(1, 1, 20, 20)))
