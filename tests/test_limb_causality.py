"""L7.13 · Independent alignment, held-out voting and known motion."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from scripts.research import study_registration as reg
from scripts.research import study_limb_causality as study
from scripts.research import study_limb_truth as truth
from scripts.research.study_limb_witnesses import bin_steps, profile


class LimbCausalityTests(unittest.TestCase):
    def test_trials_have_no_common_exposure_and_keep_prior_pairs(self):
        rows = {i:dict(exposure=i%2) for i in range(24)}
        folds = study.folds(rows)
        self.assertCountEqual([i for fold in folds for i in fold],rows.keys())
        for fold in folds:
            self.assertEqual(sum(i%2 for i in fold),4)
        pairs = list(reg.pairs(rows))
        self.assertEqual(len(pairs),len(set(pairs)))
        for start in range(0,24,4):
            self.assertIn((start,start+2),pairs)
        self.assertTrue(all(i%2 == j%2 for i,j in pairs))

    def test_missing_votes_never_count_against_emission(self):
        hits = np.array([[True,False,True],[False,False,False]])
        w = np.array([[1.,0.,1.],[0.,0.,3.]])
        score = study.votes(hits,w)
        np.testing.assert_allclose(score,[1.,np.nan,.25])
        masks = dict(study.targets(dict(fixed=hits[0],prob=score,weighted=score),hits[1]))
        np.testing.assert_allclose(masks['weighted'],[0.,1.,.75])
        np.testing.assert_array_equal(masks['vote'],[False,True,True])
        self.assertEqual(masks['none'],1.)
        for bad in (-1,np.nan,np.inf):
            w[0,0] = bad
            with self.assertRaises(ValueError):
                study.votes(hits,w)

    def test_null_ambiguous_peak_and_boundary_have_no_solution(self):
        scores = np.zeros((25,25),'f4')
        self.assertIsNone(reg.refine_peak(scores))
        scores[12,24] = 1
        self.assertIsNone(reg.refine_peak(scores))
        scores[12,12] = np.nan
        self.assertIsNone(reg.refine_peak(scores))
        image = np.ones((160,160),'f4')
        image[80,80] = np.nan
        patches = reg.windows(image,np.isfinite(image),(80,80),(10,20))
        self.assertFalse(patches)
        self.assertFalse(reg.check_pair(patches,patches)[0]['consistent'])

    def test_subpixel_rotation_scale_and_nonrigid_rejection(self):
        m = truth.recovery(4,.5,.25,1.002)
        self.assertTrue(m['consistent'])
        np.testing.assert_allclose([m['dx'],m['dy'],m['angle']],[.5,0,.25],atol=.04)
        self.assertAlmostEqual(m['ppm'],2000,delta=150)
        self.assertFalse(truth.recovery(4,.5,warp=2.)['consistent'])
        self.assertFalse(truth.recovery(4,13.)['consistent'])
        null = truth.recovery(4,0.,noise=False)
        self.assertLess(np.hypot(null['dx'],null['dy']),.01)

    def test_phase_and_gradient_agree_on_displacement_direction(self):
        tile = np.random.default_rng(5).normal(size=(96,96)).astype('f4')
        before = tile.copy()
        fit = reg.cross_check(tile,np.roll(tile,(3,-2),axis=(0,1)))
        for method in ('phase','gradient'):
            np.testing.assert_allclose([fit[method+'_dx'],fit[method+'_dy']],[-2,3],atol=.05)
        np.testing.assert_array_equal(tile,before)

    def test_held_stack_uses_only_available_weights_and_rejects_saturation(self):
        with TemporaryDirectory() as name:
            folder = Path(name)
            for i, weight in enumerate((1.,3.)):
                np.savez(folder/f'sample_{i}.npz', rgb=np.full((2,2,3),float(i)),
                         sat=np.array([[False,False],[bool(i),False]]), w=np.array([[weight,0.],[1.,1.]]))
            result = study.stack(folder,[0,1])
            np.testing.assert_allclose(result[...,0],[[.75,np.nan],[0.,.5]])
            self.assertEqual(study.stack(folder,[0,1],equal=True)[0,0,0],.5)

    def test_unobserved_boundary_is_not_agreement_or_an_edge(self):
        common = np.zeros((8,8),bool)
        self.assertIsNone(study.overlap(~common,~common,common)['iou'])
        common[1:7,1:7] = True
        result = study.overlap(common,common,common)
        self.assertEqual(result['iou'],1.)
        self.assertIsNone(result['edge90'])
        np.testing.assert_allclose(profile(np.array([1.,np.nan,3.]),np.array([.5,-1.,1.5]),
                                           np.array([True,False,True])),[1.,3.])

    def test_incomplete_registration_metadata_rejected(self):
        with TemporaryDirectory() as name:
            path = Path(name)
            (path/'frames.csv').write_text('index,exposure,time,x,y\n0,1,0,0,0\n1,1,1,1,1\n')
            with self.assertRaises(ValueError):
                reg.registration(path)

    def test_bin_edge_probe_distinguishes_staircase_from_ramp(self):
        radius = np.broadcast_to(np.arange(20.), (3,20))
        use = np.ones_like(radius,bool)
        self.assertEqual(bin_steps(radius,radius,use,4.), [1.,1.])
        self.assertEqual(bin_steps(np.floor(radius/4),radius,use,4.), [1.,0.])
