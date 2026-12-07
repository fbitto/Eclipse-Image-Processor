"""Neutral grades use cached working RGB without invalidating detail filters."""
from gui_wait import wait_for_gui, close_window

import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.image_data import resize_observed
from core.result_cache import parameter_signature
from gui.app import EclipseProcessorApp


class FastColourPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        w = self.window = EclipseProcessorApp()
        w.auto_calculate = False
        w.btn_psb_preview.setChecked(False)
        w.request_processing_signal.disconnect()
        y, x = np.indices((160,192))
        radius = np.hypot(x-96,y-80)
        signal = .18 * np.maximum(1-radius/58,0.)**2
        self.rgb = (.015*np.array([.8,1.,.75]) +
                    signal[...,None]*np.array([1.,.85,.65])).astype(np.float32)
        self.rgb[20:22,30:32] = np.nan
        w.full_source_rgb = self.rgb
        w.full_raw_image = self.rgb @ np.array([.299,.587,.114], np.float32)
        w.raw_image = resize_observed(w.full_raw_image,(96,80))
        w.preview_image = w.raw_image
        w.processed_image = w.raw_image.copy()
        w.txt_x.setText('96')
        w.txt_y.setText('80')
        w.txt_r.setText('20')
        w.on_input_state_changed()
        w.recalculation_timer.stop()
        w.presentation_timer.stop()
        w.render_matrix_to_screen()
        wait_for_gui(w)

    def tearDown(self):
        close_window(self.window)

    def test_grade_edits_reuse_rgb_and_leave_filter_recipe_alone(self):
        w = self.window
        self.assertTrue(w.chk_neutral_grade.isChecked())
        self.assertGreaterEqual(len(w.background.points),6)
        self.assertIs(w._colour_cache[0],self.rgb)
        reduced = w._preview_colour_cache[2]
        before = w.last_preview_presentation.copy()
        signature = parameter_signature(w.collect_filter_parameters(w.raw_image.shape))
        with patch.object(w,'dispatch_pipeline_request_if_auto') as dispatch:
            w.sl_sky_temperature.setValue(-75)
            QTest.qWait(120)
            wait_for_gui(w)
            dispatch.assert_not_called()
        self.assertGreater(np.max(np.abs(w.last_preview_presentation-before)), .002)
        self.assertIs(w._preview_colour_cache[2],reduced)
        self.assertEqual(parameter_signature(w.collect_filter_parameters(w.raw_image.shape)),signature)

    def test_original_view_bypasses_grade_in_fit_and_native_zoom(self):
        w = self.window
        for native in (False,True):
            with self.subTest(native=native):
                if native:
                    full = w.full_raw_image
                    params = w.collect_filter_parameters(full.shape)
                    w._full_cache = (full,parameter_signature(params),full.copy(),w._preview_revision)
                    w.set_preview_zoom(1)
                    wait_for_gui(w)
                graded = w.last_preview_presentation.copy()
                w.show_original_mode = True
                w.render_matrix_to_screen()
                wait_for_gui(w)
                self.assertGreater(np.max(np.abs(w.last_preview_presentation-graded)),.002)
                w.show_original_mode = False
                w.render_matrix_to_screen()
                wait_for_gui(w)
                np.testing.assert_array_equal(w.last_preview_presentation,graded)

    def test_psb_color_correction_does_not_change_fast_preview(self):
        w = self.window
        before = w.last_preview_presentation.copy()
        w.chk_color_correction.setChecked(True)
        w.render_matrix_to_screen()
        wait_for_gui(w)
        np.testing.assert_array_equal(w.last_preview_presentation,before)
