"""Regression checks for tile boundaries, batch sharing and limb detail."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from core import ael_achf, ael_edges
from core.ael_wow import ael_wow_layer
from core.layer_engine import LayerEngine


class UnbiasedTileTests(unittest.TestCase):
    def test_tiled_moments_match_full_frame_at_seams(self):
        y, x = np.ogrid[:289, :561]
        image = np.random.default_rng(17).normal(size=(289, 561))
        image[np.hypot(y-250, x-511) < 21] = np.nan
        image[256, 511] = np.inf
        valid = np.isfinite(image)
        kx = ael_edges.gaussian_kernel(2.5)
        ky = ael_edges.gaussian_kernel(1.75)

        def full(source, zeroth, powers, px, py, sel, bounds):
            return {key: cv2.sepFilter2D(source, cv2.CV_64F, px[key[0]], py[key[1]],
                                         borderType=cv2.BORDER_CONSTANT)[sel] for key in powers}

        for order in (1, 2):
            actual = ael_edges.local_fit(image, valid, kx, order, kernel_y=ky)
            with patch.object(ael_edges, '_moments', full):
                expected = ael_edges.local_fit(image, valid, kx, order, kernel_y=ky)
            np.testing.assert_array_equal(actual[0].astype('f'), expected[0].astype('f'))
            np.testing.assert_array_equal(actual[1], expected[1])

    def test_gaussian_strips_match_full_frame_at_mask_and_strip_edges(self):
        image = np.random.default_rng(42).normal(size=(1423, 137)).astype(np.float32)
        image[1013:1035, 37:65] = np.nan
        image[1024, 101] = np.inf
        valid = np.isfinite(image)
        valid[1022:1027, :12] = False
        for sigma in (1.5, 8.):
            kernel = ael_edges.gaussian_kernel(sigma)
            mean, support = ael_edges.local_fit(np.where(valid, image, 0), valid, kernel)
            expected = np.where(valid & (support >= .25), mean, np.nan).astype(np.float32)
            actual = ael_edges.normalized_gaussian_fit(image, valid, sigma)
            np.testing.assert_array_equal(actual, expected)

    def test_partial_annuli_keep_upper_median_and_stop_at_gap(self):
        from types import SimpleNamespace
        # Six shared angular cells. Upper middle samples give 5 - 3,
        # whereas averaging each middle pair would give 3.5 - 2.
        y, x = np.indices((101, 101))
        angle = np.arctan2(y-50, x-50)
        ci = ((angle+np.pi)/(2*np.pi)*24).astype(int) % 24
        pos = np.stack([np.flatnonzero(ci == cell)[:10] for cell in range(6)])
        other = np.flatnonzero(ci >= 6)
        indices = np.r_[other[:12], pos[:, :4].ravel(), pos[:, 4:].ravel(), other[12:96]]
        values = np.r_[np.zeros(12), np.tile([0., 1., 3., 9.], 6),
                       np.tile([0., 1., 2., 5., 8., 9.], 6), np.zeros(84)]
        counts = np.array([0, 0, 12, 0, 24, 36] + [12]*7)
        bins = np.flatnonzero(counts)
        med = np.full(len(bins), 10.)
        bins, med, _, info = ael_edges.chain_profile(
            values, indices, 101, SimpleNamespace(sun_xy=(50, 50)),
            np.r_[0, counts.cumsum()], bins, med, np.log(bins))
        self.assertEqual(info['chained_annuli'], 1)
        self.assertEqual(bins[0], 4)
        self.assertEqual(med[0], 8.)

    def test_parallel_edge_bands_match_serial_at_mask_and_tile_seams(self):
        from core.parallelism import filter_budget
        image = np.random.default_rng(42).normal(size=(1440, 1440)).astype(np.float32)
        image[250:272, 501:520] = np.nan
        image[1024, 1024] = np.inf
        mask = np.isfinite(image)
        kernel = ael_edges.gaussian_kernel(1.5)
        with filter_budget(1):
            serial = ael_edges.local_fit(image, mask, kernel)
        with filter_budget(4):
            parallel = ael_edges.local_fit(image, mask, kernel)
        for actual, expected in zip(parallel, serial):
            np.testing.assert_array_equal(actual, expected)

    def test_batch_shares_only_matching_radial_profiles(self):
        y, x = np.ogrid[:128, :160]
        r = np.hypot(x-80, y-64)
        image = (1/(1+r)).astype(np.float32)
        variants = dict(adaptive=dict(enabled=False))
        for name in ('ael_iso_01', 'ael_iso_04'):
            variants[name] = dict(enabled=True, edges='unbiased', sigmas=(1, 2, 3, 4, 5))
        params = dict(sx=80, sy=64, sr=23, valid_mask=r > 23, achf_enabled=True,
                      achf_variants=variants)
        with patch.object(ael_achf, 'radial_log_residual', wraps=ael_achf.radial_log_residual) as fit:
            engine = LayerEngine()
            self.assertEqual(engine.prepare(None, image, params), 2)
            self.assertEqual(engine.prepare(None, image, params), 0)
            self.assertEqual(fit.call_count, 1)
            variants['ael_iso_04']['edges'] = 'classic'
            LayerEngine().prepare(None, image, params)
            self.assertEqual(fit.call_count, 3)

    def test_guided_wow_flat_field_with_offset_limb(self):
        y, x = np.ogrid[:128, :160]
        valid = np.hypot(y-63, x-85) > 24
        image = np.where(valid, np.float32(.3), np.nan)
        layer, _ = ael_wow_layer(image, dict(sx=80, sy=64, sr=23, wow_scales=4), valid)
        np.testing.assert_array_equal(layer[valid], .5)
        self.assertTrue(np.isnan(layer[~valid]).all())
