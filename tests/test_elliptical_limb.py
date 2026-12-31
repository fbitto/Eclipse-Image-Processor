"""L7.18 — distinguish a solar activation edge from a missing lunar observation."""
import unittest

import numpy as np

from core.radial_profile import mask_rows
from scripts.research.study_elliptical_limb import operators, origins, path, synthetic


class EllipticalLimbTests(unittest.TestCase):
    def test_solar_cutoff_crosses_rotated_lunar_gap(self):
        sky, params, gap = synthetic('tilted', 101)
        source = np.where(gap, np.nan, sky)
        y, x = path(source, params)
        y, x = y[::-1], x[::-1]
        radius = np.hypot(x - params['sx'], y - params['sy']) - params['sr']
        valid = ~gap[y, x]
        _, _, alpha, protected, _ = next(operators(source, params, ['continuous']))
        self.assertFalse(alpha[gap].any())
        self.assertTrue((valid & (radius < 0)).any())
        events = origins(alpha[y, x], valid, valid, radius)
        self.assertGreater(events['solar_edges'], 0)
        self.assertEqual(events['solar_edges'], events['observed_edges'])
        points = [[1., 0.], [1.05, .4], [1.2, 1.], [3., 1.], [5.9, 0.]]
        weights = mask_rows(params, points, source.shape[1], 0, len(source))
        self.assertFalse(weights[y, x][radius <= 0].any())
        self.assertFalse((weights.astype('u4') * protected)[gap].any())
        np.testing.assert_array_equal(source[~gap], sky[~gap])
