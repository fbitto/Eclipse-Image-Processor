"""L7.11 research controls. No external files required."""
import unittest
from unittest.mock import patch

import numpy as np

from scripts.research import study_limb_reliability as study


class ReliabilityTests(unittest.TestCase):
    def test_halves_disjoint_and_repeat_balanced_in_integration_order(self):
        frames = [(i, t, None) for i, t in zip((6, 8, 3, 5, 2, 1, 0), (1, 2, 1, 1, 2, 3, 3))]
        left, right = study.subset_indices(frames)
        self.assertFalse(set(left) & set(right))
        self.assertCountEqual(left+right, [i for i, _, _ in frames])
        for t in (1, 2, 3):
            group = {i for i, shutter, _ in frames if t == shutter}
            self.assertLessEqual(abs(len(group.intersection(left))-len(group.intersection(right))), 1)

    def test_disagreement_does_not_change_coverage(self):
        maps = dict(coverage=np.array([0, 1, 1, 1, 1], bool), swept=np.array([1, 0, 1, 1, 1], bool),
                    counts=np.array([6, 0, 1, 6, 4], 'u2'), effective=np.array([5, 0, 1, 1.5, 3]),
                    diversity=np.array([2, 0, 1, 1, 2]))
        result = dict(study.policies(maps))
        np.testing.assert_array_equal(result['current'], [0, 1, 0, 0, 0])
        np.testing.assert_array_equal(result['count3'], [0, 1, 0, 1, 1])
        np.testing.assert_array_equal(result['times2'], [0, 1, 0, 0, 1])
        np.testing.assert_array_equal(result['effective3'], [0, 1, 0, 0, 1])
        np.testing.assert_array_equal(result['soft'], [0, 1, 0, .125, .5])
        del maps['effective']
        self.assertNotIn('effective3', dict(study.policies(maps)))
        np.testing.assert_array_equal(study.confidence(maps), [0, 1, 0, 1, .75])

    def test_solar_grid_preserves_existing_edges_and_motion_null(self):
        values, p, axes, maps = study.moving_fixture()
        q = study.lunar_grid(p, values['clean'])
        self.assertGreater(q['fnrgf_nbins'], p['fnrgf_nbins'])
        self.assertEqual((q['sx'], q['sy'], q['sr']), (p['sx'], p['sy'], p['sr']))
        def edges(params):
            return np.linspace(params['fnrgf_rad']/10, 6., params['fnrgf_nbins']+1)
        old = edges(p)
        np.testing.assert_allclose(edges(q)[-len(old):], old, atol=1e-12)
        a = values['flat']
        z, alpha, mode = study.predictor(a, q, 'nrgf', maps['coverage'])
        self.assertFalse(alpha[~maps['coverage']].any())
        base = np.nan_to_num(a)
        np.testing.assert_allclose(study.blend(base, z, alpha, mode, .4), base, atol=1/65535)

    def test_soft_prediction_averages_premultiplied_results(self):
        source = np.ones((1, 3))
        q = np.array([[0., .25, 1.]])
        def model(worker, a, params, name):
            mask = params['statistics_mask']
            level = 65535 if mask[0, 1] else 0
            return dict(image=np.full(a.shape, level), alpha=65535*mask, mode='Multiply')
        with patch.object(study.LayerEngine, 'layer', side_effect=model):
            image, alpha, mode = study.predictor(source, {}, 'nrgf', q)
        np.testing.assert_array_equal(alpha, q)
        np.testing.assert_array_equal(image, [[0., 1., .25]])
        self.assertEqual(mode, 'Multiply')

    def test_residual_search_recovers_known_motion_away_from_missing_data(self):
        rng = np.random.default_rng(711)
        a = np.exp(.1*rng.normal(size=(180, 180)))
        b = np.roll(a, (1, -2), axis=(0, 1))
        mask = np.zeros_like(a, bool)
        self.assertEqual(study.residual_shift(a, b, mask), [None]*3)
        mask[30:-30, 30:-30] = True
        for broad in (False, True):
            dx, dy, score = study.residual_shift(a, b, mask, broad=broad)
            np.testing.assert_allclose([dx, dy], [-2, 1], atol=.05)
            self.assertGreater(score, .99)

    def test_jump_excludes_gaps_and_out_of_band_pairs(self):
        a = np.array([[1., 1.25, 50.], [1., 1.25, np.nan]])
        self.assertEqual(study.jumps(a, a < 2), 25.)
