"""Mask geometry, bypass, layer cache reuse and cost reporting."""
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from core.export_crop import ExportCrop
from core.export_estimate import forecast
from core.layer_engine import LayerEngine, VARIANTS
from core.pipeline import prepare_parameters
from core.radial_profile import layer_mask, mask_rows, opacity_curve, validate_profiles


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
