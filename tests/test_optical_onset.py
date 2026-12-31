import unittest

import numpy as np
from scipy.special import ndtr

from core.nrgf import nrgf_normalize
from scripts.research.study_onset import blend, decompose, edges, normalized, curve
from scripts.research.study_optics import fit_edge
from scripts.research.study_optical_weights import reliability, optics, sequence


class OpticalOnsetTests(unittest.TestCase):
    def test_partial_annulus_single_corner(self):
        x, y = 512.487734, 511.849795
        j, i = np.mgrid[-16:1040, -16:1040]
        image = np.sin(i*.07) + np.cos(j*.09)
        crop = np.s_[16:-16, 16:-16]
        bins = np.floor(np.hypot(i-x, j-y)/2)
        self.assertEqual((bins[crop] == bins[16, 16]).sum(), 1)
        self.assertGreater((bins == bins[16, 16]).sum(), 12)
        options = dict(partial_annuli='ael_161', min_count=12, bin_px=2.)
        local = nrgf_normalize(image[crop], x, y, 273.638, **options)
        full = nrgf_normalize(image, x+16, y+16, 273.638, **options)
        self.assertTrue(np.isnan(local[0, 0]))
        self.assertTrue(np.isfinite(full[16, 16]))

    def test_clipped_and_missing_pairs(self):
        b = np.array([[.9, .4, .45], [.3, .7, .2]])
        a = np.array([[0, 0, 1], [.2, .5, 0]])
        layer = 1-b
        i, j = edges(b != .2)
        for mode in ('Multiply', 'Overlay', 'Linear Light'):
            r = blend(b, layer, 1., mode, 1.) - b
            parts = decompose(b, r, a, i, j)
            c = blend(b, layer, a, mode, 1.)
            np.testing.assert_allclose(sum(parts), c.flat[j]-c.flat[i], atol=1e-14)
            np.testing.assert_array_equal(parts[1][a.flat[i]*a.flat[j] == 0], 0.)

    def test_fit_and_masked_field(self):
        x = np.arange(-14., 14., .5)
        fit = fit_edge(x, ndtr((x-.3)/1.7), 'gaussian')
        self.assertTrue(fit['usable'])
        np.testing.assert_allclose([fit['center'], fit['sigma']], [.3, 1.7], atol=1e-6)
        self.assertIsNone(fit_edge(x, x*0+1, 'gaussian'))
        self.assertIsNone(fit_edge(x, np.where(x == 0, np.nan, ndtr(x)), 'gaussian'))
        self.assertIsNone(fit_edge(x[:0], x[:0], 'gaussian'))
        z = np.full((8, 8), 3.)
        z[:, :4] = np.nan
        np.testing.assert_allclose(normalized(z, np.isfinite(z), 2), 3.)
        np.testing.assert_array_equal(normalized(z, np.zeros_like(z, bool), 2), 0.)
        for kind in ('smooth', 'quintic', 'normal', 'cosine', 'linear'):
            ramp = curve(kind, x/10)
            self.assertTrue(np.all(np.diff(ramp) >= 0))
            np.testing.assert_allclose(ramp[[0, -1]], [0, 1])

    def test_confidence_fallback_and_support(self):
        p = np.array([[0., 1., .5, .2], [0., 0., .5, .8]])
        v = np.array([[0., .1, 0., .1], [1., 1., 0., .9]])
        q = reliability(p, v, 'limited')
        np.testing.assert_array_equal(q[:, :3], p[:, :3])
        np.testing.assert_array_equal(reliability(p, v, 'limited', 0), p)
        self.assertTrue(np.all((q*q).sum(0)*.96 <= (p*p).sum(0)+1e-12))
        for bad in (np.nan, -1., 2.):
            with self.assertRaises(ValueError):
                reliability(p, v, 'limited', bad)
            with self.assertRaises(ValueError):
                reliability(p, v*bad, 'limited')

    def test_gaussian_reference_unchanged(self):
        before = sequence(15, 'clean', .85)
        after = sequence(15, 'clean', .85, optics=optics(.85, 'round'))
        for original, result in zip(before[0], after[0], strict=True):
            np.testing.assert_array_equal(original, result)

    def test_motion_and_scatter_do_not_invent_weight(self):
        for pattern in ('elliptical', 'drift', 'variable'):
            result = sequence(101, 'extreme', .85, optics=optics(.85, pattern))
            weights = result[0][0]
            p = weights / weights.sum(0)
            q = reliability(p, np.clip(result[-1], 0, 1), 'limited')
            np.testing.assert_array_equal(q[weights == 0], 0)
            np.testing.assert_allclose(q.sum(0), 1., atol=1e-12, rtol=0)
            self.assertTrue(np.all(q >= 0))
