import unittest

import numpy as np
from scipy.ndimage import convolve1d

from core.dark_structure import _b3_smooth, dark_structure_enhance


class DarkStructureTests(unittest.TestCase):
    def test_strips_and_channel_reduction_match_full_rgb(self):
        source = np.random.default_rng(42).random((271, 57, 3))
        valid = np.ones(source.shape[:2], bool)
        valid[123:135, 7:19] = False
        source[~valid] = np.nan
        observed = np.where(valid[..., None], source, 0.)
        mask = np.maximum(_b3_smooth(observed, 4, valid) - observed, 0).mean(axis=2)
        mask[~valid] = 0
        mask /= mask.max()
        mask = np.clip(_b3_smooth(mask, 1, valid), 0, 1)
        mask[~valid] = 0
        expected = observed.copy()
        mid = .5 + .4 / 2
        for _ in range(3):
            dark = (mid - 1) * expected / ((2 * mid - 1) * expected - mid)
            expected += mask[..., None] * (dark - expected)
        expected[~valid] = np.nan
        actual, coverage = dark_structure_enhance(source, layers=4, iterations=3, valid=valid)
        np.testing.assert_array_equal(coverage, mask)
        np.testing.assert_array_equal(actual, expected)

    def test_missing_samples_do_not_affect_observed_output(self):
        image = np.full((33, 49), .6)
        image[12:20, 23:26] = .25
        valid = np.ones(image.shape, bool)
        valid[:, :8] = False
        missing = image.copy()
        missing[~valid] = np.nan
        poisoned = missing.copy()
        poisoned[~valid] = 1e30
        result, mask = dark_structure_enhance(missing, layers=3, valid=valid)
        other, other_mask = dark_structure_enhance(poisoned, layers=3, valid=valid)
        np.testing.assert_array_equal(result[valid], other[valid])
        np.testing.assert_array_equal(mask, other_mask)
        self.assertTrue(np.isnan(result[~valid]).all())
        self.assertTrue((mask[~valid] == 0).all())
        constant = np.where(valid, .6, np.nan)
        unchanged, _ = dark_structure_enhance(constant, valid=valid)
        np.testing.assert_allclose(unchanged[valid], .6)

    def test_preview_uses_nearest_native_wavelet_scale(self):
        from core.dark_structure import presentation_dark_structure
        image = np.random.default_rng(9).random((32, 48))
        settings = dict(dark_structure=dict(amount=.4, layers=5, native_shape=[128,192]))
        result, mask = presentation_dark_structure(image, np.ones(image.shape, bool), settings)
        expected, expected_mask = dark_structure_enhance(image, layers=3)
        np.testing.assert_allclose(result, expected, atol=1e-14)
        np.testing.assert_allclose(mask, expected_mask, atol=1e-14)

    def test_dark_lane_and_fixed_mask_iterations(self):
        image = np.full((65, 65), 0.6)
        image[:, 30:35] = 0.25
        original = image.copy()
        once, mask = dark_structure_enhance(image, layers=3)
        twice, mask2 = dark_structure_enhance(image, layers=3, iterations=2)
        self.assertGreater(mask[32, 32], mask[32, 10])
        self.assertLess(once[32, 32], image[32, 32])
        self.assertLess(twice[32, 32], once[32, 32])
        self.assertTrue((twice <= image).all())
        self.assertTrue((twice >= 0).all())
        np.testing.assert_array_equal(mask, mask2)
        np.testing.assert_array_equal(image, original)

    def test_bypass_constants_endpoints_and_rgb(self):
        for value in (0., 0.3, 1.):
            image = np.full((7, 9, 3), value)
            result, mask = dark_structure_enhance(image)
            np.testing.assert_array_equal(result, image)
            np.testing.assert_array_equal(mask, 0)
        image = np.random.default_rng(42).random((9, 13, 3))
        result, mask = dark_structure_enhance(image, amount=0)
        np.testing.assert_array_equal(result, image)
        self.assertEqual(mask.shape, image.shape[:2])
        endpoints, _ = dark_structure_enhance(np.array([[0., 1.]]), amount=.99)
        np.testing.assert_array_equal(endpoints, [[0., 1.]])

    def test_b3_residual_matches_two_explicit_scales(self):
        image = np.random.default_rng(7).random((11, 17))
        expected = image.copy()
        for kernel in ([1/16, 4/16, 6/16, 4/16, 1/16],
                       [1/16, 0, 4/16, 0, 6/16, 0, 4/16, 0, 1/16]):
            for axis in (0, 1):
                expected = convolve1d(expected, kernel, axis=axis, mode='reflect')
        np.testing.assert_array_equal(_b3_smooth(image, 2), expected)

    def test_rejects_invalid_data_and_parameters(self):
        for image in ([], [[np.nan]], [[np.inf]], [[-1]], [[2]],
                      np.zeros((3, 3, 4)), np.ones((2, 2), complex)):
            with self.subTest(image=str(image)), self.assertRaises(ValueError):
                dark_structure_enhance(image)
        for parameters in (dict(amount=np.nan), dict(amount=1), dict(layers=0),
                           dict(layers=13), dict(layers=2.5), dict(iterations=0),
                           dict(iterations=11)):
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                dark_structure_enhance(np.ones((3, 3)), **parameters)


if __name__ == '__main__':
    unittest.main()
