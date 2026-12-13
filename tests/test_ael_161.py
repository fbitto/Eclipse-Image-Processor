"""Regression tests for the AEL 1.6.1 algorithms, without an AEL dependency."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import tifffile

from core.ael_achf import ael_achf_layer
from core.ael_edges import normalized_gaussian_fit
from core.cancellation import ProcessingCancelled
from core.filters import NumericalFilters
from core.layer_export import export_layer_package
from core.layer_engine import LayerEngine
from core.nrgf import _anchored_chain


class AEL161Tests(unittest.TestCase):
    def test_multi_anchor_bridges_gap_and_preserves_whole_rings(self):
        terms = np.array([0., 2., 4., 1., 5., 3.])
        whole = np.array([False, True, False, False, True, False])
        np.testing.assert_allclose(_anchored_chain(terms, whole), [-2, 0, 2/3, -5/3, 0, 3])
        np.testing.assert_array_equal(_anchored_chain(terms, np.zeros_like(whole)), terms.cumsum())

    def test_quadratic_fit_uses_only_observed_neighbours(self):
        y, x = np.indices((60, 72))
        m = x >= 18
        a = (x + .02*y*y).astype(np.float32)
        a[~m] = np.inf
        q = normalized_gaussian_fit(a, m, 2.)
        self.assertTrue(np.isnan(q[~m]).all())
        self.assertAlmostEqual(q[25, 18], 18 + .02*(25**2 + 4), delta=.015)
        a[~m] = -1.e20
        np.testing.assert_array_equal(q, normalized_gaussian_fit(a, m, 2.))

    def test_flat_field_and_no_whole_annulus(self):
        a = np.full((96, 96), .3, np.float32)
        y, x = np.indices(a.shape)
        m = (x > 48) & (np.hypot(x-48, y-48) > 10)
        layer, info = ael_achf_layer(a, 48, 48, 10, m, parameters=dict(edges='unbiased'))
        self.assertEqual(info['chained_annuli'], 0)
        self.assertEqual(info['upstream_version'], '1.6.1')
        self.assertTrue(np.isnan(layer[~m]).all())
        np.testing.assert_array_equal(layer[m], .5)

    def test_bounded_mapping_retains_upstream_profile_and_support(self):
        y, x = np.indices((128, 128))
        r = np.hypot(x - 64, y - 64)
        m = (r > 18) & (np.hypot(x - 74, y - 64) > 25)
        a = (1 + .02*np.sin(x)) / np.maximum(r/18, 1)**2
        q, info = ael_achf_layer(a, 64, 64, 18, m, revised=True,
                                 parameters=dict(edges='unbiased', encoding='bounded'))
        self.assertEqual(info['radial_profile'], 'AEL chain')
        self.assertFalse(info['revised'])
        self.assertGreater(info['chained_annuli'], 0)
        self.assertTrue(np.isnan(q[~m]).all())
        self.assertTrue(np.isfinite(q[m]).all())

    def test_export_records_selected_versions_and_masks(self):
        y, x = np.indices((96, 96))
        m = np.hypot(x - 48, y - 48) > 10
        a = np.random.default_rng(42).uniform(.5, 1, m.shape).astype(np.float32)
        params = dict(sx=48., sy=48., sr=10., valid_mask=m,
                      nrgf_enabled=True, nrgf_str=100, nrgf_partial_annuli='ael_161',
                      achf_enabled=True, achf_str=100,
                      achf_variants=dict(adaptive=dict(enabled=False),
                                         ael_iso_04=dict(enabled=True, edges='unbiased')))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'layers'
            export_layer_package(NumericalFilters(), a, params, {}, 'source.tif', out)
            recipe = json.loads((out / 'recipe.json').read_text())
            layers = {item['filter']: item for item in recipe['layers']}
            for key, setting, value in [('nrgf', 'partial_annuli', 'ael_161'),
                                        ('achf', 'edges', 'unbiased')]:
                info = layers[key]['normalization']
                self.assertEqual(info[setting], value)
                self.assertEqual(info['upstream_version'], '1.6.1')
                rgba = tifffile.imread(out / layers[key]['file'])
                self.assertEqual(rgba.dtype, np.uint16)
                self.assertFalse(rgba[..., 3][~m].any())
                self.assertTrue(rgba[..., 3][m].any())

    def test_cancellation_and_cache_identity(self):
        a = np.random.default_rng(42).uniform(.5, 1, (96, 96)).astype(np.float32)
        worker, engine = NumericalFilters(), LayerEngine()
        p = dict(sx=48., sy=48., sr=10., achf_str=100, achf_variant='ael_iso_04')
        def render(settings, calculate=True):
            return engine.layer(worker, a, dict(p, achf_ael_parameters=settings),
                                'achf', 'ael_iso_04', calculate=calculate)
        original = render({})
        new = dict(edges='unbiased')
        with patch('core.ael_edges.check_cancelled', side_effect=ProcessingCancelled):
            with self.assertRaises(ProcessingCancelled):
                render(new)
        self.assertIsNone(render(new, False))
        self.assertIs(original, render({}))
        updated = render(new)
        self.assertIsNot(updated, original)
        self.assertIs(updated, render(dict(new, opacity=73)))
        self.assertEqual(updated['mapping']['edges'], 'unbiased')
