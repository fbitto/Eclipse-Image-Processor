import json
import unittest
from copy import deepcopy

import numpy as np

from core.image_data import recipe_parameters
from core.inner_limit import InnerLimit
from core.layer_engine import LayerEngine
from core.result_cache import parameter_signature


class InnerLimitTests(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((240, 240))
        self.raw = np.random.default_rng(42).normal(1, .002, (240, 240, 3)).astype('f')
        self.raw[((x-120)/60)**2 + ((y-120)/40)**2 <= 1] = np.nan
        self.raw[115:125, 181:194, 0] += 3
        self.raw[10, 10] = np.nan
        self.boundary = dict(mode='contour', axes=[120, 120, 60, 40, 0])
        self.limit = InnerLimit(self.raw, self.boundary, 60)

    def test_shared_map_and_cache_bypass(self):
        original = self.raw.copy()
        engine = LayerEngine()
        source = self.raw.mean(axis=2)
        params = dict(sx=125, sy=120, sr=60, limb=self.boundary, valid_mask=np.isfinite(source))
        protected = dict(params, inner_limit=self.limit.signature, _inner_limit=self.limit)
        self.assertIs(deepcopy(protected)['_inner_limit'], self.limit)
        self.assertNotEqual(parameter_signature(params), parameter_signature(protected))
        json.dumps(recipe_parameters(protected))
        prepared, valid, stats = engine._observations(source, protected)
        self.assertFalse(valid[120, 190] or stats[120, 190])
        self.assertTrue(np.isnan(prepared[120, 190]))
        self.assertTrue(valid[168, 120])  # corona inside enclosing circle
        self.assertFalse(valid[10, 10])
        self.assertEqual(self.limit.zones.classes[120, 190], 4)
        self.assertGreater(self.limit.geometry.distance[10, 10], 0)
        self.assertTrue(engine._observations(source, params)[1][120, 190])
        np.testing.assert_array_equal(original, self.raw)
        np.testing.assert_array_equal(params['valid_mask'], np.isfinite(source))
        small = np.ones((120, 120), np.float32)
        self.limit.apply(small, np.ones_like(small, bool))
        self.assertTrue(np.isnan(small[60, 95]))
        self.assertEqual(small[84, 60], 1)

    def test_mono_warning_and_unjudged_flat_layer(self):
        source = self.raw[:, :, 1]
        limit = InnerLimit(source, dict(self.boundary, mode='manual'), 60)
        limit.apply(source.copy(), np.isfinite(source))
        self.assertTrue(any('mono' in s for s in limit.zones.info['warnings']))
        blank = np.zeros_like(source, dtype=np.uint16)
        result = limit.check(dict(image=blank, alpha=blank))
        self.assertEqual(result['measure']['sectors_judged'], 0)
        self.assertTrue(result['warnings'])
        json.dumps(result, allow_nan=False)

    def test_solar_ring_gate_detects_injected_rings(self):
        from types import SimpleNamespace
        from core.ael_inner import gramophone
        y, x = np.ogrid[:800, :800]
        image = np.cos(np.hypot(y-400, x-400)*.7)
        solar = SimpleNamespace(shape=image.shape, sun_xy=(400, 400), sun_radius_px=115)
        self.assertEqual(gramophone(image, None, solar)['verdict'], 'FAIL')

    def test_wrong_contour_never_silently_substitutes_a_circle(self):
        self.raw[120, 120] = 1
        with self.assertRaisesRegex(ValueError, 'gap missing'):
            self.limit.apply(self.raw[..., 0].copy(), np.isfinite(self.raw[..., 0]))
        self.assertIsNone(self.limit.zones)

    def test_weak_emission_is_cleaned_only_in_working_luminance(self):
        self.raw[115:125, 47:52, 0] += .08
        original = self.raw.copy()
        source = self.raw @ np.array([.299, .587, .114], np.float32)
        prepared = source.copy()
        valid = np.isfinite(source)
        self.limit.apply(prepared, valid)
        self.assertEqual(self.limit.zones.classes[120, 49], 7)
        self.assertTrue(valid[120, 49])
        self.assertLess(prepared[120, 49], source[120, 49])
        unmodified = valid & (self.limit.zones.classes != 7)
        np.testing.assert_array_equal(prepared[unmodified], source[unmodified])
        np.testing.assert_array_equal(original, self.raw)
