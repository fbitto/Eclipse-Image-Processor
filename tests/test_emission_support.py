"""L7.12 independent crescent geometry, support and repeatability checks."""
import unittest

import numpy as np

from scripts.research.measure_partial_phase import arcs
from scripts.research import study_emission_support as study


class EmissionTests(unittest.TestCase):
    def test_partial_arcs_reverse_without_exchanging_the_radii(self):
        y, x = np.ogrid[:400, :500]
        for before in (True, False):
            moon = 250+(65 if before else -65)
            crescent = ((x-250)**2+(y-200)**2 < 130**2) & ((x-moon)**2+(y-205)**2 > 135**2)
            sun, lunar = arcs(3000.*crescent, before, .5)
            np.testing.assert_allclose(sun[:3], [500.5, 400.5, 260], atol=.5)
            np.testing.assert_allclose(lunar[:3], [2*moon+.5, 410.5, 270], atol=.5)
        with self.assertRaises(ValueError):
            arcs(np.zeros_like(crescent, float), True, .5)

    def test_offset_transfer_requires_bracketing_and_keeps_moon_separate(self):
        track = np.rec.fromarrays([[0, 10], [50, 49], [60, 62]], names='time,x,y')
        t = np.array([-100, -60, -40, 30, 50, 90])
        rows = np.rec.fromarrays([1000+t, .5+0*t, 5+.1*t, 1-.2*t, 40+0*t],
                                 names='seconds,level,dx,dy,radius')
        for fit in study.solar_fits(rows, track, 1000):
            np.testing.assert_allclose([fit[k] for k in ('sx', 'sy', 'sr', 'scatter')], [55, 61, 40, 0],
                                       atol=1e-10)
        with self.assertRaises(ValueError):
            list(study.solar_fits(rows, track, 800))

    def test_exclusion_keeps_observations_and_protection_uses_existing_core(self):
        values, p, axes, maps = study.moving_fixture()
        rgb = study.synthetic('motion')[3]
        rgb.setflags(write=False)
        a = values['red']
        a.setflags(write=False)
        limit, emission = study.classify(rgb, p)
        policies = {k:(q, w) for k, q, w in study.policies(p, study.lunar_grid(p, a), maps, limit, emission)}
        soft = policies['soft'][1]
        params, stats = policies['stats']
        self.assertTrue(soft[emission].any())
        self.assertFalse(stats[emission].any())
        np.testing.assert_array_equal(stats[~emission], soft[~emission])
        self.assertTrue(params['valid_mask'][emission].all())
        base = np.nan_to_num(a)
        for rule in ('stats', 'protect_soft'):
            q, w = policies[rule]
            out, _, alpha = study.render(a, q, 'nrgf', w, base)
            self.assertFalse(alpha[~maps['coverage']].any())
            if rule == 'stats':
                self.assertTrue(alpha[emission].any())
            else:
                self.assertFalse(alpha[emission].any())
                np.testing.assert_array_equal(out[emission], base[emission])

    def test_dropped_targets_are_counted_and_never_reported_as_perfect(self):
        common = np.array([True, True, False])
        new = np.array([False, True, False])
        old = common & ~new
        results = dict(current=(old, old, new), soft=(common, common, ~common))
        rows = list(study.compare('left', common, new, results))
        a, b = [r for r in rows if r['region'] == 'added' and r['category'] == 'emission']
        self.assertEqual((a['pixels'], a['active'], a['asymmetric'], a['active_pp']), (1, 0, 1, None))
        self.assertEqual((b['pixels'], b['active'], b['active_pp']), (1, 1, 100))
