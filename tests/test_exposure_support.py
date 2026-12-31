import unittest

import numpy as np

from scripts.research.study_exposure_support import decompose, ratio


class ExposureSupportTests(unittest.TestCase):
    def test_partial_turnover_and_unobserved_values(self):
        w = np.array([[[1], [2]], [[1], [0]]], float)
        v = np.array([[[4], [6]], [[10], [np.nan]]])
        common, exchange, turnover = decompose(w, v)
        np.testing.assert_allclose([common[0], exchange[0], turnover[0]], [1, -2, .5])
        np.testing.assert_array_equal(decompose(w*11, v), (common, exchange, turnover))
        w[1, 1] = 1
        with self.assertRaises(ValueError):
            decompose(w, v)
        w[:, 1] = 0
        with self.assertRaises(ValueError):
            decompose(w, v)

    def test_zero_share_differs_from_missing_evidence(self):
        np.testing.assert_equal(ratio(np.array([0., 0., 3.]), np.array([0., 4., 4.])),
                                [np.nan, 0., .75])
