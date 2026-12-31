"""L7. Native alpha is independent of solar curves and the calculation cache."""
import gc
from threading import Event
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication

from core.cancellation import cancellation_scope, ProcessingCancelled
from core.eclipse_geometry import fit_gap, limb_fraction, measure, restored_model
from core.filters import FilterWorker, larson_sekanina_residual
from core.layer_engine import LayerEngine
from core.limb_protection import protected_alpha, protection_bytes
from core.memory import MemoryBudget
from core.psb_stream import RowPlane
from gui.limb_controls import LimbControls


class LimbTests(unittest.TestCase):
    def setUp(self):
        y, x = np.ogrid[:180, :220]
        self.p = dict(sx=108.25, sy=91., sr=39., limb_width_px=2.5,
                      limb=dict(mode='contour', axes=[103.7, 92.4, 42., 33., 36.]))
        rho = limb_fraction(x-103.7, y-92.4, self.p)
        self.a = np.where(rho > 1., np.exp(-x/24.) + .01*np.sin(y), np.nan).astype(np.float32)
        self.a[0] = self.a[-1] = self.a[:, 0] = self.a[:, -1] = np.nan
        self.a[90, 158] = np.inf
        self.valid = np.isfinite(self.a)
        self.alpha = (self.valid & (rho > 1.1)).astype('uint16') * 65535
        self.alpha.setflags(write=False)
        self.memory = MemoryBudget(limit=100 << 20)

    def test_nested_stack_gap_requires_matching_reference_and_keeps_old_pixels(self):
        app = QApplication.instance() or QApplication([])
        self.assertEqual(fit_gap(self.a), ({}, None))
        for moon in ([158, 90, 40], [159, 90, 40], [105, 92, 3]):
            self.assertEqual(fit_gap(self.a, moon), ({}, None))
        info = dict(sun=[108,91,39], moon=[105.4,92.3,40], stacking_margin=-2)
        model, points, _ = measure(self.a, '', None, context=(info, None))
        self.assertTrue(model['fit']['nested'])
        np.testing.assert_allclose(model['fit']['ellipse'], self.p['limb']['axes'], atol=.8)
        self.assertFalse(self.valid[points[:, 1], points[:, 0]].any())
        panel = LimbControls()
        old = dict(mode='auto', axes=[105.4,92.3,40,40,0], model=dict(model, fit={}), coverage=False)
        panel.install(restored_model(old, model), points, None, old)
        self.assertEqual(panel.boundary()['mode'], 'circle')
        panel.mode.setCurrentIndex(panel.mode.findData('auto'))
        self.assertEqual(panel.boundary()['mode'], 'contour')
        panel.install(model, points, None, panel.snapshot())
        self.assertEqual(panel.boundary()['mode'], 'contour')
        self.assertEqual(fit_gap(self.a[:, :120], info['moon']), ({}, None))
        y, x = np.ogrid[:180, :120]
        partial = self.a[:, :120].copy()
        partial[np.hypot(x-25, y-32) < 15] = np.nan
        self.assertTrue(fit_gap(partial[1:-1, 1:])[0])
        self.assertEqual(fit_gap(partial[1:-1, 1:], info['moon']), ({}, None))

    def test_irregular_component_only_observed_seeds_and_staged_crop(self):
        alpha = self.alpha.copy()
        alpha[90, 139:149] = 0
        alpha[83, 156] = 0
        alpha.setflags(write=False)
        original = self.a.copy()
        out = protected_alpha(self.a, self.p, 'nrgf', alpha, self.memory)
        actual = out[:]
        self.assertTrue(np.all(actual <= alpha))
        self.assertEqual(actual[90, 149], round(65535*(.5/2.5)**2*(3-2*.5/2.5)))
        self.assertEqual(actual[90, 153], 65535)
        self.assertEqual(actual[90, 157], 65535)
        self.assertEqual(actual[83, 155], 65535)
        self.assertFalse(actual[~self.valid].any())
        self.assertGreater(self.memory.used, 0)
        self.assertLess(self.memory.used, protection_bytes(self.a.shape, self.p))
        with tempfile.TemporaryDirectory() as folder:
            plane = RowPlane.stage(folder, alpha)
            test = protected_alpha(self.a, dict(self.p, sx=12), 'nrgf', plane, self.memory)
            np.testing.assert_array_equal(test[74:121, 102:176][:], actual[74:121, 102:176])
            del test
        np.testing.assert_array_equal(self.a, original)
        del out
        gc.collect()
        self.assertEqual(self.memory.used, 0)

    def test_bypass_no_false_hole_or_distant_cutoff(self):
        for p in (dict(self.p, limb_width_px=0), dict(self.p, limb=None),
                  dict(self.p, inner_limit={'method': 'AEL 1.6.1'})):
            self.assertIs(protected_alpha(self.a, p, 'mgn', self.alpha, self.memory), self.alpha)
            self.assertEqual(protection_bytes(self.a.shape, p), 0)
        alpha = self.valid.astype('uint16')*65535
        self.assertIs(protected_alpha(self.a, self.p, 'nrgf', alpha, self.memory), alpha)
        alpha[:, 50:160] = 0
        self.assertIs(protected_alpha(self.a, self.p, 'fnrgf', alpha, self.memory), alpha)
        for width in (-1, 2.6, np.nan, np.inf):
            with self.assertRaises(ValueError):
                protection_bytes(self.a.shape, dict(self.p, limb_width_px=width))

    def test_ellipse_subpixel_preview_and_partial_canvas(self):
        p = dict(self.p, nrgf_scale=.15, limb_width_px=2.5)
        for mode in ('ellipse', 'manual', 'circle', 'conservative', 'contour'):
            params = dict(p, limb=dict(p['limb'], mode=mode))
            a, alpha = self.a[:, :121], self.alpha[:, :121]
            expected = protected_alpha(self.a, p, 'rhef', self.alpha, self.memory)[:]
            actual = protected_alpha(a, params, 'rhef', alpha, self.memory)[:]
            np.testing.assert_array_equal(actual[:, :114], expected[:, :114])
            self.assertTrue((actual < alpha).any())
            self.assertEqual(actual[actual > 0].min(), round(65535*(1-.15*2.5/2)))

    def test_cached_render_and_cancellation(self):
        engine, worker = LayerEngine(self.memory), FilterWorker()
        p = dict(self.p, limb=dict(mode='manual', axes=[103.7,92.4,46.,36.,36.]),
                 valid_mask=self.valid, mgn_enabled=True, mgn_str=100, mgn_gam=320)
        base = np.full(self.a.shape, .45)
        before = engine.render(worker, self.a, dict(p, limb_width_px=0), {}, base=base)
        layer = engine.layer(worker, self.a, p, 'mgn', calculate=False)
        with patch.object(engine, '_calculate', side_effect=AssertionError):
            after = engine.render(worker, self.a, p, {}, calculate=False, base=base)
            self.assertTrue((before != after).any())
            self.assertIs(layer, engine.layer(worker, self.a, p, 'mgn', calculate=False))
            self.assertIsNone(engine.layer(worker, self.a, self.p, 'mgn', calculate=False))
            event = Event()
            with self.assertRaises(ProcessingCancelled), cancellation_scope(event):
                event.set()
                protected_alpha(self.a, p, 'mgn', self.alpha, self.memory)
        self.assertFalse(self.memory.reserved or self.memory.pins)

    def test_flat_rotation_and_excluded_bright_target(self):
        a = np.where(self.valid, .4, np.nan)
        def rotate():
            return larson_sekanina_residual(a, 108.25, 91., 39., valid=self.valid,
                                             nearby_delta=.5, independent_limb=True)
        np.testing.assert_array_equal(rotate(), 0.)
        a[90, 180] = 1.e6
        support = self.valid.copy()
        support[90, 180] = False
        out = larson_sekanina_residual(a, 108.25, 91., 39., valid=support, target_valid=self.valid)
        self.assertAlmostEqual(out[90, 180], 2*(1.e6-.4))
        self.assertTrue(np.isfinite(out).all())
