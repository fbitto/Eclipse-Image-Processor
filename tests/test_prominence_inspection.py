"""L7.17 display-only proofs, native selection and transient controls."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from threading import Event
import unittest

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.cancellation import cancellation_scope, ProcessingCancelled
from core.prominence_inspection import inspect, _limb_path, _ribbon, saturation_colours
from core.prominences import composite_prominences, prominence_settings, prominence_layer
from gui.app import EclipseProcessorApp
from gui.edit_session import preset_for, with_preset
from gui.project_settings import capture_settings, restore_settings
from gui.prominence_inspector import ProminenceInspector
from gui_wait import check_inspector_tooltips, close_window


class Proofs(unittest.TestCase):
    def setUp(self):
        self.p = dict(sx=102, sy=106, sr=55, limb=dict(mode='ellipse', axes=[130, 120, 65, 50, 90]))
        self.rgb = np.ones((240, 260, 3), 'f4')
        self.rgb[110:130, 180:195] = [8., 1., 2.]
        self.rgb[117:124, 74:81] = [5., 1., 2.]
        self.rgb[54, 125:136] = [6., 1., 1.]
        self.base = np.full((240, 260), .2, 'f4')

    def render(self, natural, fine_tones=False, **kw):
        settings = prominence_settings(self.rgb, self.p, 0, .85, natural=True, fine_tones=fine_tones)
        settings['natural'] = natural
        image, mask, second = prominence_layer(self.rgb, self.p, settings, masked_only=True, both_masks=True)
        return inspect(self.rgb, self.base, self.p, settings, image, (mask, second),
                       kw.pop('pins', (None,)*3), **kw)

    def test_native_both_modes_negative_and_nan(self):
        self.rgb[115, 182, 2] = -1.
        self.rgb[113, 184] = np.nan
        self.rgb.setflags(write=False)
        for natural in (False, True):
            proof = self.render(natural, pins=((130, 120), None, None))
            crop = proof['views'][0]
            for i in (0, 1):
                settings = prominence_settings(self.rgb, self.p, 0, .85, natural=bool(i))
                layer = prominence_layer(self.rgb, self.p, settings)
                expected = composite_prominences(self.base, *layer)
                expected[113, 184] = 0.
                np.testing.assert_array_equal(crop[i+1], (expected[24:216,18:242]*255).astype('u1'))

    def test_fine_tones_held_and_active_proofs_match(self):
        pins = ((130, 120), None, None)
        plain = self.render(True, pins=pins)
        active = self.render(True, fine_tones=True, pins=pins)
        held = self.render(False, fine_tones=True, pins=pins)
        self.assertTrue(held['fine_tones'])
        np.testing.assert_array_equal(held['views'][0][:3], active['views'][0][:3])
        np.testing.assert_array_equal(plain['views'][0][:2], active['views'][0][:2])
        self.assertFalse(np.array_equal(plain['views'][0][2], active['views'][0][2]))

    def test_rotated_and_irregular_sweep(self):
        x, y = _ribbon(self.p, None)
        self.assertEqual((x[67, 0], y[67, 0]), (180, 120))
        self.assertEqual((x[67, x.shape[1]//4], y[67, y.shape[1]//4]), (130, 185))
        self.p['limb']['mode'] = 'contour'
        contour = [(176, 120), (130, 183), (77, 120), (130, 55)]
        x, y = _ribbon(self.p, contour)
        self.assertEqual((x[67, 0], y[67, y.shape[1]//4]), (176, 183))

    def test_inspection_geometry_does_not_change_legacy_circle_processing(self):
        self.p['geometry_native'] = dict(fit=dict(ellipse=[130, 120, 65, 50, 90]))
        self.p['limb'] = dict(mode='circle', axes=[130,120,60,60,0])
        pin = ((130,120), None, None)
        original = self.render(True, pins=pin)
        ellipse = self.render(True, pins=pin, path='ellipse')
        self.assertEqual(self.p['limb']['mode'], 'circle')
        self.assertEqual(original['coordinates'][0][67,0], 190)
        self.assertEqual(ellipse['coordinates'][0][67,0], 180)
        np.testing.assert_array_equal(original['views'][0], ellipse['views'][0])

    def test_tilted_ellipse_uniform_arc_and_outward_normals(self):
        from core.eclipse_geometry import limb_fraction
        self.p['limb']['axes'] = [118, 127, 95, 38, 37]
        x, y, nx, ny = _limb_path(self.p, None)
        self.assertAlmostEqual(y[0], 127)
        self.assertGreater(x[0], 118)
        self.assertGreater(y[1], y[0])
        np.testing.assert_allclose(limb_fraction(x-118, y-127, self.p), 1., atol=1e-12)
        np.testing.assert_allclose(np.hypot(nx, ny), 1., atol=1e-12)
        self.assertTrue(np.all(limb_fraction(x+nx-118, y+ny-127, self.p) > 1))
        step = np.hypot(np.roll(x, 1)-x, np.roll(y, 1)-y)
        self.assertLess(np.ptp(step), .001)
        # Check perpendicularity against the gradient of the implicit ellipse.
        def level(dx, dy):
            return limb_fraction(x+dx-118, y+dy-127, self.p)**2
        gx, gy = level(1, 0)-level(-1, 0), level(0, 1)-level(0, -1)
        np.testing.assert_allclose(gx*ny - gy*nx, 0., atol=1e-12)

    def test_candidates_missing_and_reduced_corona(self):
        self.base = self.base[::2, ::2]
        self.base[50, 50] = 1.
        self.rgb[103, 103] = np.nan
        support = np.ones(self.rgb.shape[:2], bool)
        support[110, 110] = False
        proof = self.render(True, support=support)
        self.assertFalse(proof['native'])
        large, small, thin = proof['centres']
        self.assertTrue(180 <= large[0] < 195 and 75 <= small[0] < 80 and thin[1] == 54)
        proof = self.render(True, pins=((112, 96), None, None), support=support)
        diag = proof['views'][0][3]
        for c, colour in [(100, [255,40,35]), (103, [87,62,125]), (110, [241,161,41])]:
            np.testing.assert_array_equal(diag[c,c], colour)

    def test_gradient_empty_and_cancel(self):
        st = prominence_settings(self.rgb, self.p, natural=True)
        _, mask = prominence_layer(self.rgb, self.p, st)
        colours = saturation_colours(self.rgb, mask, st)
        self.assertEqual(len(set(colours[0])), 1)
        self.assertGreater(colours[-1][0], colours[-1][1])
        self.assertEqual(saturation_colours(self.rgb, mask*0, st), [])
        self.rgb.fill(1.)
        self.assertEqual(self.render(False)['centres'], [None]*3)
        cancel = Event()
        with self.assertRaises(ProcessingCancelled), cancellation_scope(cancel, check_at_exit=False):
            cancel.set()
            inspect(self.rgb, self.base, self.p, st, self.rgb, (mask, mask), (None,)*3)

    def test_transient_navigation_and_press(self):
        app = QApplication.instance() or QApplication([])
        d = ProminenceInspector(None, fitted=True, circle=True)
        self.assertEqual(d.path.currentData(), "contour")
        d.show()
        try:
            proof = self.render(True)
            d.present(proof)
            app.processEvents()
            d.overlay.click()
            check_inspector_tooltips(self, d)
            for mode, button in enumerate(d.buttons):
                QTest.mousePress(button, Qt.MouseButton.LeftButton)
                self.assertEqual(d.held, mode)
                self.assertFalse(d.legend.isVisible())
                QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
                self.assertIsNone(d.held)
                self.assertTrue(d.legend.isVisible())
            for i, scale in enumerate((1, 2, 4)):
                d.zoom.setCurrentIndex(i)
                app.processEvents()
                self.assertTrue(all(a.widget().scale == scale for a in d.areas))
            bar = d.areas[-1].verticalScrollBar()
            self.assertTrue(bar.value() <= 67*4 < bar.value()+bar.pageStep())
            from PySide6.QtCore import QPoint
            QTest.mouseClick(d.overview, Qt.MouseButton.LeftButton, pos=QPoint(10, 5))
            self.assertLess(d.areas[-1].horizontalScrollBar().value(), 15)
            d.target.setCurrentIndex(1)
            d.pick(3, 0, 67)
            self.assertEqual(d.pins, (None, (180,120), None))
            d.auto_regions()
            self.assertEqual(d.pins, (None,)*3)
        finally:
            d.close()
            self.assertIsNone(d.proof)

    def test_panel_reset_and_original_preset(self):
        app = QApplication.instance() or QApplication([])
        w = EclipseProcessorApp()
        try:
            w.chk_prominences.setEnabled(True)
            w.chk_prominences.setChecked(True)
            w.sl_prominence_saturation.setValue(85)
            saved = capture_settings(w)
            preset = preset_for(w, saved)
            w.chk_natural_prominences.click()
            w.chk_natural_prominences.click()
            self.assertTrue(w.chk_natural_prominences.isChecked())
            w.chk_prominence_fine_tones.click()
            self.assertTrue(w.chk_prominence_fine_tones.isChecked())
            w.sl_prominence_exposure.setValue(-50)
            w.prominence_reset.click()
            self.assertEqual(w.sl_prominence_saturation.value(), 65)
            self.assertTrue(w.chk_prominences.isChecked())
            self.assertTrue(w.prominence_original.isChecked())
            self.assertFalse(w.chk_prominence_fine_tones.isChecked())
            self.assertFalse(w.chk_prominence_fine_tones.isEnabled())
            w.chk_natural_prominences.click()
            restore_settings(w, with_preset(w, capture_settings(w), preset))
            self.assertEqual(capture_settings(w), saved)
        finally:
            close_window(w)
