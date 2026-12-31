"""Sidebar disclosure is independent of the numerical settings."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

from gui.app import EclipseProcessorApp
from gui.components import CollapsibleSection
from gui.project_settings import capture_settings, restore_settings
from gui_wait import close_window


class SidebarTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.w = EclipseProcessorApp()
        self.addCleanup(close_window, self.w)
        self.w.auto_calculate = False
        self.w.txt_r.setText('12')
        self.w.show()
        self.app.processEvents()

    def test_mouse_click_clears_keyboard_highlight_on_focused_header(self):
        section = self.w.sec_nrgf
        button = section.toggle_btn
        section.chk_active.setFocus()
        QTest.keyClick(section.chk_active, Qt.Key.Key_Backtab)
        self.assertTrue(button.hasFocus())
        self.assertTrue(button.keyboard_focus)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertFalse(button.keyboard_focus)
        self.assertTrue(section.is_expanded)

    def test_group_disclosure_is_local_and_keyboard_accessible(self):
        w = self.w
        self.assertEqual([g.is_expanded for g in w.sidebar_groups],
                         [True, False, True, True, True, True, False, False])
        group = w.sidebar_groups[0]
        before = capture_settings(w)
        with patch.object(w, 'dispatch_pipeline_request_if_auto') as request:
            group.toggle_btn.setFocus()
            QTest.keyClick(group.toggle_btn, Qt.Key.Key_Space)
            self.assertTrue(group.content_widget.isHidden())
            self.assertFalse(group.toggle_btn.isChecked())
            self.assertTrue(w.sec_geo.is_expanded)
            self.assertTrue(w.sidebar_groups[2].is_expanded)
            self.assertTrue(w.btn_export.isVisible())
            self.assertEqual(capture_settings(w), before)
            request.assert_not_called()

    def test_count_tracks_level_and_restore_without_counting_achf_master(self):
        w = self.w
        w.ui_level.setCurrentIndex(1)
        group = w.sidebar_groups[5]
        group.toggle_btn.click()
        w.chk_achf_adaptive.setChecked(True)
        w.sec_tangential.chk_active.setChecked(True)
        self.assertEqual(group.count.text(), '2 active')
        saved = capture_settings(w)
        w.ui_level.setCurrentIndex(0)
        self.assertEqual(group.count.text(), '1 active')
        restore_settings(w, saved)
        self.assertFalse(group.is_expanded)
        self.assertEqual(group.count.text(), '2 active')
        group.toggle_btn.click()
        self.assertTrue(group.count.isHidden())

    def test_preview_controls_fit_at_wrap_boundary(self):
        w = self.w
        w.lbl_view_state.setText('50% · half resolution · Prominence mask')
        self.app.processEvents()
        width = w.width() - w.zoom_toolbar.width() + w.zoom_toolbar.sizeHint().width()
        for offset in (-1, 0, 1):
            w.resize(width + offset, 768)
            self.app.processEvents()
            for control in (w.lbl_view_state, w.chk_verify_preview):
                self.assertGreaterEqual(control.width(), control.minimumSizeHint().width())
            self.assertLess(w.lbl_view_state.geometry().right(), w.chk_verify_preview.x())

    def test_expanded_expert_layout(self):
        w = self.w
        w.ui_level.setCurrentIndex(2)
        for section in w.findChildren(CollapsibleSection):
            if not section.is_expanded:
                section.toggle_expanded()
        for width, height in ((1024, 768), (1280, 720), (1440, 900), (1920, 1080)):
            w.resize(width, height)
            self.app.processEvents()
            self.app.processEvents()
            preview = w.chk_verify_preview
            self.assertGreaterEqual(preview.width(), preview.minimumSizeHint().width())
            self.assertEqual(w.findChild(QScrollArea).horizontalScrollBar().maximum(), 0)
