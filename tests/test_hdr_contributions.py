"""Private observation files are never required for the L7.14 controls."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np

from core.cancellation import ProcessingCancelled, cancellation_scope
from scripts.research import study_hdr_weights as hdr
from scripts.research.study_hdr_truth import trial


class Contributions(unittest.TestCase):
    def test_all_rules_preserve_observations_and_gaps(self):
        w = np.array([[0,1e-10,0,1,1],[0,0,1e10,1,100]],float)
        dist = np.array([[-1,.5,-1,2,1],[-1,-1,.5,.5,2]])
        sat = np.maximum(0,dist)
        rgb = np.full((*w.shape,3),3.)
        rgb[:,1] = 0
        rgb[:,2] = -1
        for _,kind,width in hdr.candidates(300):
            p = hdr.estimate(kind,width,w,dist,sat,rgb,np.array([1e-5,10.]),
                             np.array([0.,1.]),np.ones(5))
            np.testing.assert_allclose(p.sum(0),[0,1,1,1,1],rtol=0,atol=1e-12)
            self.assertTrue((p>=0).all() and not p[w==0].any())
            h = hdr.mean(p,np.where((w>0)[...,None],rgb,np.nan))
            self.assertTrue(np.isnan(h[0]).all())
            np.testing.assert_allclose(h[1:],rgb[0,1:],rtol=1e-12)
            if kind=='bounded':
                self.assertTrue(((p*p).sum(0)*.96 <= (hdr.normalize(w)**2).sum(0)+1e-12).all())

    def test_fallback_errors_and_bypass(self):
        w = np.array([[0.,2.],[0.,3.]])
        p = hdr.normalize(w)
        np.testing.assert_array_equal(hdr.normalize(w*0,p),p)
        np.testing.assert_array_equal(hdr.estimate('archive',0,w,None,None,None,None,None,None),p)
        for v in (np.nan,np.inf,-1.):
            with self.assertRaises(ValueError):
                hdr.normalize(np.array([[v]]))
        with self.assertRaises(ValueError):
            hdr.mean(p,np.full((2,2,3),np.nan))

    def test_handover_and_discrete_decomposition(self):
        w = np.array([[1.,1.],[0.,100.]])
        entry = np.array([[1.,1.],[0.,.5]])
        p = hdr.normalize(hdr.level_shares(w,entry))
        self.assertAlmostEqual(p[1,1],.5*100/101)
        np.testing.assert_allclose(hdr.normalize(w*entry),hdr.normalize(hdr.normalize(w)*entry))
        g = np.array([[3.,5.],[0.,8.]])
        h = (p*g).sum(0)
        share,delta,exc = hdr.exchange(p,g,h,np.array([0]),np.array([1]))
        self.assertAlmostEqual(share[0],100*p[1,1])
        self.assertAlmostEqual((delta-exc)[0],p[0,1]*2*200/h.sum())

    def test_worker_count_and_cancel(self):
        args = ('smooth',3,np.ones((3,4)),np.ones((3,4)),None,None,None,None,None)
        event = Event()
        with self.assertRaises(ProcessingCancelled), cancellation_scope(event):
            event.set()
            hdr.estimate(*args)
        with ThreadPoolExecutor(2) as pool:
            result = list(pool.map(lambda _: hdr.estimate(*args),range(2)))
        for p in result:
            np.testing.assert_array_equal(p,hdr.estimate(*args))

    def test_known_motion_and_emission(self):
        for case in ('null','single','both','extreme'):
            rows = list(trial(2,case,{'archive','bounded12','levels12','joint12'}))
            self.assertEqual(len(rows),4)
            self.assertEqual(len({r['n'] for r in rows}),1)
            if case=='null':
                self.assertLess(max(r['rmse'] for r in rows),1e-12)
