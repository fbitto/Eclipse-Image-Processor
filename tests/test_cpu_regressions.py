"""CPU handoff regressions at the operator, composite and presentation boundaries."""
import unittest
from unittest.mock import patch

import numpy as np

from core.continuous_fnrgf import continuous_fnrgf
from core.filters import FilterWorker
from core.layer_engine import LayerEngine
from core.presentation import PresentationCache, psb_base_u16


class CPURegressionTests(unittest.TestCase):
    def test_zero_width_annulus_has_no_layer_coverage(self):
        image = np.tile([1., 2.] * 4, (2, 1))
        angles = np.broadcast_to((np.arange(8) + .5) * np.pi / 4, image.shape)
        raw = continuous_fnrgf(image, np.ones_like(image), angles, [.5, 1.5],
                               order=1, segments=8, smooth_px=0, revised=True)
        self.assertTrue(np.isnan(raw).all())
        params = dict(sx=0, sy=0, sr=1, fnrgf_enabled=True, fnrgf_str=100,
                      fnrgf_opacity=100, fnrgf_ord=1, fnrgf_seg=8, fnrgf_cut=0,
                      fnrgf_rad=10, fnrgf_rmax=80, fnrgf_nbins=2,
                      fnrgf_mode='continuous', normalization_mode='revised')
        base = np.full(image.shape, .75, np.float32)
        worker = FilterWorker()
        with patch('core.continuous_fnrgf.continuous_fnrgf', return_value=raw) as operator:
            engine = LayerEngine()
            result = engine.render(worker, image, params, {}, base=base)
            operator.assert_called_once()
            self.assertFalse(engine.layer(worker, image, params, 'fnrgf')['alpha'].any())
            np.testing.assert_array_equal(result, base)

    def test_presentation_follows_mask_only_edits(self):
        source = np.array([[1., 100.], [2., 3.]], np.float32)
        settings = dict(scale=5.)
        for rgb in (None, source[..., None] * [1., .5, .25]):
            with self.subTest(colour=rgb is not None):
                cache = PresentationCache()
                mask = np.ones((2, 4), bool)[:, ::2]
                params = dict(valid_mask=mask)
                first = cache.base_u16(source, params, settings, rgb)
                mask[0, 1] = False
                expected = psb_base_u16(source, params, settings, rgb)
                actual = cache.base_u16(source, params, settings, rgb)
                self.assertGreater(first[0][0, 1], 0)
                hit = cache.base_u16(source, dict(valid_mask=mask.copy()), settings, rgb)
                for channel, reference, reused in zip(actual, expected, hit):
                    np.testing.assert_array_equal(channel, reference)
                    self.assertIs(reused, channel)

    def test_roundoff_in_three_identical_samples_is_not_dispersion(self):
        image = np.tile([1., 10.] * 4, (3, 1))
        angles = np.broadcast_to((np.arange(8) + .5) * np.pi / 4, image.shape)
        raw = continuous_fnrgf(image, np.ones_like(image), angles, [.5, 1.5],
                               order=1, segments=8, smooth_px=0)
        self.assertTrue(np.isnan(raw).all())

    def test_gap_separates_supported_runs(self):
        r = np.broadcast_to(np.repeat([1., 2., 3.], 2)[:, None], (6, 8))
        theta = np.broadcast_to((np.arange(8) + .5) * np.pi / 4, r.shape)
        image = np.broadcast_to(np.array([1., 3., 1., 1., 5., 7.])[:, None], r.shape).copy()
        image[2:4, 1::2] = 2.
        valid = np.ones_like(image, bool)
        valid[2:4, 6:] = False
        for width, scale in [('std', 1.), ('mad', 1.4826)]:
            for revised in (False, True):
                with self.subTest(width=width, revised=revised):
                    result = continuous_fnrgf(image, r, theta, np.arange(.5, 4.), order=1,
                                              segments=8, width_function=width, revised=revised,
                                              valid=valid, target_valid=np.ones_like(valid))
                    self.assertTrue(np.isnan(result[2:4]).all())
                    expected = np.tile(np.array([-1., 1.])[:, None], (2, 8)) / scale
                    np.testing.assert_allclose(result[[0, 1, 4, 5]], expected, atol=1e-12)

    def test_constant_frame_preserves_multiply_base(self):
        image = np.ones((64, 64), np.float32)
        params = dict(sx=32, sy=32, sr=5, fnrgf_enabled=True, fnrgf_str=100,
                      fnrgf_opacity=100, fnrgf_ord=1, fnrgf_seg=8, fnrgf_cut=0,
                      fnrgf_rad=10, fnrgf_rmax=60, fnrgf_nbins=5,
                      fnrgf_mode='continuous', normalization_mode='revised')
        base = image * .75
        engine = LayerEngine()
        worker = FilterWorker()
        result = engine.render(worker, image, params, {}, base=base)
        self.assertFalse(engine.layer(worker, image, params, 'fnrgf')['alpha'].any())
        np.testing.assert_array_equal(result, base)
