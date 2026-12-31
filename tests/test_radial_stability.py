"""L7.20–21 numerical safeguards on an occulted sky, independent of camera archives."""
import unittest

import numpy as np

from core import radial_continuous
from scripts.research.study_radial_stability import layer, masks, render, synthetic


class RadialStabilityTests(unittest.TestCase):
    def test_histogram_trial_is_isolated_and_never_extends_support(self):
        sky, p, hole = synthetic('irregular', 720)
        sky[hole] = np.nan
        p['statistics_mask'] = np.isfinite(sky)
        p['statistics_mask'][:120] = False
        sky.setflags(write=False)
        original = radial_continuous._reference_ranks
        before = layer(sky, p, 'rhef')
        trial = layer(sky, p, 'rhef', 'overlap')
        self.assertIs(radial_continuous._reference_ranks, original)
        self.assertTrue(np.any(trial[0] != before[0]))
        self.assertFalse(trial[1][hole].any())
        for idx in (1, 2):
            np.testing.assert_array_equal(before[idx], trial[idx])
        np.testing.assert_array_equal(before[0], layer(sky, p, 'rhef')[0])

    def test_display_step_has_a_lower_bound_with_fixed_masks(self):
        base, p, hole = synthetic('tilted', 721)
        base = np.clip(base, 0., 1.)
        sky = np.where(hole, np.nan, base)
        p.update(fnrgf_mode='continuous', fnrgf_nbins=26)
        layers = [(name, layer(sky,p,name)) for name in ('fnrgf','rhef')]
        weights = masks(p, sky.shape)
        def output(value):
            stack = [(name, (np.full_like(code, value), a, s, mode))
                     for name,(code,a,s,mode) in layers]
            return render(base, stack, weights, 'smooth')
        low, high = output(0), output(65535)
        actual = render(base, layers, weights, 'smooth')
        self.assertTrue(np.all((low<=actual)&(actual<=high)))
        pair = ~hole[:,1:] & ~hole[:,:-1]
        lower = np.maximum(low[:,1:]-high[:,:-1], low[:,:-1]-high[:,1:])
        self.assertTrue(np.any(lower[pair] > .001))
        self.assertTrue(np.all(lower[pair] <= abs(np.diff(actual))[pair]+1e-10))
