"""L7.24 controls are independent of private camera data."""
import unittest
from threading import Event
from unittest.mock import patch

import numpy as np

from core import radial_continuous
from core.cancellation import ProcessingCancelled, cancellation_scope
from scripts.research.study_emission_confidence import (
    confidence, layer, synthetic, weighted_layer, weighted_table,
)


class EmissionConfidenceTests(unittest.TestCase):
    def test_missing_unknown_and_excluded_are_distinct(self):
        sky, p, hole = synthetic('irregular', 724)
        rgb = np.repeat(sky[..., None], 3, axis=2)
        rgb[hole] = np.nan
        rgb[175, 85:89, 0] += 3
        halves = np.stack([rgb, rgb])
        halves[0, 175, 86] = np.nan
        p['statistics_mask'] = ~hole
        p['statistics_mask'][175, 85] = False
        rgb.setflags(write=False)
        maps = confidence(rgb, p, np.ones_like(sky), halves)
        np.testing.assert_array_equal(maps['missing'], hole)
        self.assertFalse(maps['corona'][hole].any())
        self.assertFalse(maps['eligible'][175, 85])
        self.assertEqual(maps['confirmed'][175, 85], 1)
        self.assertTrue(np.isnan(maps['witness'][175, 86]))
        self.assertEqual(maps['corona'][175, 86], .25)
        self.assertEqual(maps['corona'][175, 87], 0)
        unknown = confidence(rgb, p)
        self.assertTrue(np.isnan(unknown['reliability']).all())
        np.testing.assert_array_equal(unknown['corona'], p['statistics_mask'])

    def test_weighted_ranks_and_unsupported_mass(self):
        z = np.array([4., 7., 8., 1., 7., 9.])
        grid = np.linspace(0, 1, 257)
        for w in (np.ones_like(z), np.array([0., .2, .2, 0., .2, .2])):
            np.testing.assert_allclose(weighted_table(z, w, grid), np.quantile(z[w>0], grid))
        for bad in (0., -1., np.nan, np.inf):
            with self.assertRaises(ValueError):
                weighted_table(z, np.full_like(z, bad), grid)

    def test_isolated_weighting_preserves_null_support_and_unwinds_on_cancel(self):
        a, p, hole = synthetic('tilted', 724)
        a[hole] = np.nan
        p.update(statistics_mask=~hole, rhef_mode='continuous', rhef_bin_px=2.)
        a.setflags(write=False)
        base = layer(a, p, 'rhef')
        w = np.ones_like(a)
        np.testing.assert_array_equal(weighted_layer(a, p, w)[0], base[0])
        w[170:190, 80:94] = .1
        trial = weighted_layer(a, p, w)
        self.assertTrue(np.any(trial[0] != base[0]))
        np.testing.assert_array_equal(trial[1], base[1])
        np.testing.assert_array_equal(trial[2], base[2])
        original = radial_continuous._reference_ranks
        event = Event()
        with patch('scripts.research.study_emission_confidence.weighted_table',
                   side_effect=ProcessingCancelled), cancellation_scope(event):
            with self.assertRaises(ProcessingCancelled):
                weighted_layer(a, p, w)
        self.assertIs(radial_continuous._reference_ranks, original)
        np.testing.assert_array_equal(layer(a, p, 'rhef')[0], base[0])
