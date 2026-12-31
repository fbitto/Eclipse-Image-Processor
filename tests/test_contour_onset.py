"""Continuous FNRGF onset against the independent moving-limb experiment."""
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from core.cancellation import cancellation_scope, ProcessingCancelled
from core.filters import FilterWorker
from core.layer_engine import LayerEngine
from core.layer_export import to_u16
from core.limb_protection import protected_alpha, protection_bytes
from core.psb_stream import RowPlane
from scripts.research.study_contour_onset import edge_contrast, geometry, ramp, synthetic


class ContourOnsetTests(unittest.TestCase):
    def test_bounded_weight_and_monotonic_multiply(self):
        codes = np.linspace(0., 1., 1025)
        solar = np.linspace(-2., 40., 191)[:, None]
        for distance in (.5, 4., 8., 20.):
            weight = edge_contrast(codes, solar, distance)
            self.assertTrue(np.all((weight >= 0) & (weight <= 1)))
            self.assertTrue(np.all(weight[solar[:, 0] <= 0] == 0))
            self.assertTrue(np.all(weight[solar[:, 0] >= 24*np.sqrt(2.)] == 1))
            self.assertTrue(np.all(np.diff(1-(1-codes)*weight, axis=1) >= -1e-14))
            np.testing.assert_allclose(weight[:, 512], ramp(solar[:, 0]/(24*np.sqrt(2.))))
            np.testing.assert_array_equal(weight[:, 0], weight[:, 256])

    def test_detached_hole_does_not_seed_a_second_fade(self):
        params, _, _ = synthetic('irregular', 0)
        solar, distance = geometry(params)
        params['valid_mask'][455, 769] = True
        _, repaired = geometry(params)
        np.testing.assert_array_equal(distance, repaired)
        np.testing.assert_array_equal(edge_contrast(.3, solar, distance),
                                      edge_contrast(.3, solar, repaired))

    def test_adaptive_alpha_is_local_and_preserves_support(self):
        y, x = np.ogrid[:244, :266]
        r = np.hypot(x-131.5, y-121.)
        valid = np.hypot((x-128)/44, (y-120)/38) > 1
        valid[123, 181] = False
        source = np.where(valid, 1., np.nan)
        p = dict(sx=131.5, sy=121., sr=40., valid_mask=valid, statistics_mask=r > 58,
                 limb=dict(mode='contour', axes=[128, 120, 44, 38, 0]),
                 fnrgf_enabled=True, fnrgf_mode='continuous', fnrgf_rad=10,
                 fnrgf_rmax=22, fnrgf_adaptive_fade=True, fnrgf_apply_mask=30)
        solar, d = geometry(p)
        memory = LayerEngine().memory
        code = np.random.default_rng(42).integers(65536, size=r.shape, dtype=np.uint16)
        mask = 1-.3*np.clip(1-abs(r/40-1)/.05, 0, 1)
        for width in (2., 8., 24., 48.):
            p['fnrgf_fade'] = width
            outer = ramp((88-r)/width)
            alpha = to_u16(valid*mask*np.minimum(ramp(solar/width), outer))
            weight = edge_contrast(code/65535., solar, d, width)
            expected = np.where(alpha, np.maximum(1, to_u16(mask*np.minimum(weight, outer))), 0)
            actual = protected_alpha(source, p, 'fnrgf', alpha, memory, code)
            np.testing.assert_array_equal(actual[:], expected)
            self.assertTrue(np.any(expected != alpha))
        with tempfile.TemporaryDirectory() as folder:
            staged = protected_alpha(source, p, 'fnrgf', RowPlane.stage(folder, alpha),
                                     memory, RowPlane.stage(folder, code))
            np.testing.assert_array_equal(staged[16:190, 13:252][:], expected[16:190, 13:252])
        for key, value in (('fnrgf_mode', 'legacy'), ('fnrgf_fade', 0),
                           ('fnrgf_adaptive_fade', False), ('limb', None)):
            off = dict(p, **{key: value})
            self.assertIs(protected_alpha(source, off, 'fnrgf', alpha, memory, code), alpha)
            self.assertEqual(protection_bytes(source.shape, off), 0)

    def test_toggle_reuses_layer_and_cancels_cleanly(self):
        y, x = np.ogrid[:192, :192]
        a = np.where(np.hypot(x-96, y-95) > 31, .6+.1*np.sin(x+y), np.nan).astype('f4')
        p = dict(sx=96, sy=96, sr=32, limb=dict(mode='ellipse', axes=[96, 95, 33, 30, 45]),
                 fnrgf_enabled=True, fnrgf_mode='continuous', fnrgf_fade=12, fnrgf_str=100,
                 fnrgf_rad=10, fnrgf_rmax=30, fnrgf_ord=2, fnrgf_seg=16, fnrgf_cut=0,
                 fnrgf_nbins=16, fnrgf_smooth=1)
        engine, worker = LayerEngine(), FilterWorker()
        def render(**changes):
            return engine.render(worker, a, dict(p, **changes), {}, base=np.ones(a.shape))
        before = render()
        with patch.object(engine, '_calculate', side_effect=AssertionError('refit')):
            after = render(fnrgf_adaptive_fade=True)
            self.assertTrue(np.any(after != before))
            np.testing.assert_array_equal(render(fnrgf_adaptive_fade=False), before)
            event = Event()
            import cv2
            transform = cv2.distanceTransform
            def cancel(*args):
                event.set()
                return transform(*args)
            with cancellation_scope(event, check_at_exit=False), patch.object(cv2, 'distanceTransform', cancel):
                with self.assertRaises(ProcessingCancelled):
                    render(fnrgf_adaptive_fade=True)
            self.assertFalse(engine.memory.reserved or engine.memory.pins)
            np.testing.assert_array_equal(render(fnrgf_adaptive_fade=True), after)
