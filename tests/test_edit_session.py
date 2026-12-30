"""Project-level edits, comparison and crash recovery without source duplication."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication
import tifffile

from core.export_crop import ExportCrop
from core.project_settings import read_settings
from core.source_crop import SourceCrop
from gui.app import EclipseProcessorApp
from gui.edit_session import preset_for, with_preset
from gui.project_settings import capture_settings
from gui_wait import close_window, wait_for_gui
from test_source_crop import until


class EditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'image.tif'
        y, x = np.indices((240, 360))
        r = np.hypot(x-180, y-120)
        tifffile.imwrite(self.path, np.where(r > 30, .1+np.exp(-r/40), np.nan).astype(np.float32))
        self.w = w = EclipseProcessorApp()
        self.addCleanup(close_window, w)
        w.auto_calculate = False
        self.e = w.edits
        with patch('gui.app.prompt_on_open', return_value=False):
            w.open_file(str(self.path))
            wait_for_gui(w)
        self.assertIsNotNone(self.e.state, w.status_label.text())

    def test_radial_dialog_hover_and_tooltips_stay_in_the_dialog(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QHelpEvent

        self.w.show()
        self.e.curves()
        editor = self.e.editor
        try:
            # Entering the dialog itself also passes through the main window's filter.
            enter = QEvent(QEvent.Type.Enter)
            self.assertFalse(self.w.in_window_tooltips.eventFilter(editor, enter))
            self.assertFalse(editor.tips.eventFilter(editor, enter))
            self.assertIs(editor.window(), editor)
            graph = editor.graph
            point = graph.rect().center()
            self.app.sendEvent(graph, QHelpEvent(QEvent.Type.ToolTip, point, graph.mapToGlobal(point)))
            self.assertIs(editor.tips.pending_widget, graph)
            self.assertIsNot(self.w.in_window_tooltips.pending_widget, graph)
            editor.tips._show_pending()
            self.assertTrue(editor.tips.panel.isVisible())
            self.assertEqual(editor.tips.label.text(), graph.toolTip())
        finally:
            editor.reject()

    def test_insert_samples_the_fitted_curve(self):
        from core.radial_profile import opacity_curve
        self.e.curves()
        editor = self.e.editor
        points = [[1., 1.], [2., .75], [4., .35], [6., .2]]
        editor.replace(points)
        editor.insert()
        self.assertEqual(editor.points[1][0], 1.5)
        self.assertAlmostEqual(editor.points[1][1], float(opacity_curve(points)(1.5)), delta=.00005)
        editor.reject()

    def test_edit_recall_and_cancel(self):
        e, w = self.e, self.w
        e.store('A')
        e.curves()
        d = e.editor
        d.weight.setValue(20)
        d.copy()
        d.layers.setCurrentIndex((d.layers.currentIndex()+1) % d.layers.count())
        d.paste.click()
        d.accept()
        e.store('B')
        self.assertEqual(len(w.radial_profiles), 2)
        e.compare('A')
        self.assertFalse(w.radial_profiles)
        e.compare('B')
        self.assertEqual(len(w.radial_profiles), 2)
        e.backward()
        self.assertFalse(w.radial_profiles)
        e.forward()
        self.assertEqual(len(w.radial_profiles), 2)
        e.curves()
        e.editor.reset()
        e.editor.reject()
        self.assertEqual(len(w.radial_profiles), 2)

    def test_global_undo_redo_and_recovery(self):
        e, w = self.e, self.w
        e.enable_recovery(self.root)
        prior = w.sl_mgn_opacity.value()
        w.sl_mgn_opacity.setValue(prior+1)
        e.poll()
        e.backward()
        self.assertEqual(w.sl_mgn_opacity.value(), prior, w.status_label.text())
        e.forward()
        self.assertEqual(w.sl_mgn_opacity.value(), prior+1, w.status_label.text())
        e.save()
        until(lambda: e.writer is None)
        path, state = read_settings(e.recovery)
        self.assertEqual(path, self.path.resolve())
        self.assertEqual(state['controls']['sl_mgn_opacity']['value'], prior+1)
        self.assertTrue(e.close())
        self.assertFalse(e.recovery.exists())

    def test_presets_exclude_geometry_and_crop_and_reject_extra_controls(self):
        e, w = self.e, self.w
        preset = preset_for(w, capture_settings(w))
        self.assertIn('sl_mgn_opacity', preset['controls'])
        self.assertNotIn('combo_input_state', preset['controls'])
        w.export_crop.set_crop(ExportCrop(10, 5, 120, 80))
        original = capture_settings(w)
        target = with_preset(w, original, preset)
        self.assertEqual(original['geometry'], target['geometry'])
        self.assertEqual(original['export_crop'], target['export_crop'])
        preset['controls']['chk_background'] = dict(kind='check', value=True)
        with self.assertRaises(ValueError):
            with_preset(w, original, preset)

    def test_preset_file_crosses_documents_but_slots_and_history_do_not(self):
        w, e = self.w, self.e
        e.curves()
        e.editor.weight.setValue(25)
        e.editor.accept()
        w.sl_mgn_opacity.setValue(38)
        e.store('A')
        recipe = preset_for(w, capture_settings(w))
        path = self.root / 'recipe.json'
        with patch('gui.edit_session.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            e.preset(True)
        other = self.root / 'other.tif'
        tifffile.imwrite(other, tifffile.imread(self.path)[:, :320])
        with patch('gui.app.prompt_on_open', return_value=False):
            w.open_file(str(other))
            wait_for_gui(w)
        self.assertFalse(e.slots or e.past or e.future)
        self.assertFalse(e.recall['A'].isEnabled())
        w.sl_mgn_opacity.setValue(15)
        w.export_crop.set_crop(ExportCrop(10, 5, 120, 80))
        e.store('B')
        before = capture_settings(w)
        with patch('gui.edit_session.QFileDialog.getOpenFileName', return_value=(str(path), '')):
            e.preset(False)
        loaded = capture_settings(w)
        self.assertEqual(preset_for(w, loaded), recipe)
        for key in ('geometry', 'export_crop', 'background_samples'):
            self.assertEqual(loaded[key], before[key])
        e.backward()
        self.assertEqual(capture_settings(w), before)
        e.forward()
        self.assertEqual(capture_settings(w), loaded)
        e.compare('B')
        self.assertEqual(capture_settings(w), before)
        e.backward()
        self.assertEqual(capture_settings(w), loaded)
        w.sl_mgn_opacity.setValue(22)
        e.poll()
        self.assertFalse(e.future or e.redo.isEnabled())

    def test_recovery_write_failure_preserves_previous_snapshot_and_retries(self):
        e, w = self.e, self.w
        e.enable_recovery(self.root)
        e.save()
        until(lambda: e.writer is None)
        previous = e.recovery.read_bytes()
        w.sl_mgn_opacity.setValue(37)
        e.poll()
        with patch('core.project_settings.os.replace', side_effect=OSError('disk full')):
            e.save()
            until(lambda: e.writer is None)
        self.assertIn('disk full', w.status_label.text())
        self.assertEqual(e.recovery.read_bytes(), previous)
        self.assertEqual(list(e.recovery.parent.iterdir()), [e.recovery])
        w.sl_mgn_opacity.setValue(38)
        e.save_timer.setInterval(10)
        e.poll()
        until(lambda: e.writer is None and e.recovery.read_bytes() != previous)
        self.assertEqual(read_settings(e.recovery)[1]['controls']['sl_mgn_opacity']['value'], 38)

    def test_automatic_recovery_round_trips_a_curve_and_skips_active_sessions(self):
        w, e = self.w, self.e
        e.enable_recovery(self.root)
        e.save_timer.setInterval(10)
        e.curves()
        e.editor.weight.setValue(25)
        e.editor.accept()
        until(lambda: e.recovery.exists() and e.writer is None)
        _, saved = read_settings(e.recovery)
        self.assertEqual(saved['radial_profiles'], w.radial_profiles)
        with patch('gui.edit_session.psutil.pid_exists', return_value=True):
            e.enable_recovery(self.root)
        self.assertTrue(e.recover.isHidden())
        stale = e.recovery.with_name('23456-old.json')
        e.recovery.rename(stale)
        with patch('gui.edit_session.psutil.pid_exists', return_value=False):
            e.enable_recovery(self.root)
        self.assertFalse(e.recover.isHidden())
        w.radial_profiles = {}
        e.recover.menu().actions()[0].trigger()
        wait_for_gui(w)
        self.assertEqual(saved['radial_profiles'], w.radial_profiles)
        self.assertFalse(e.past)

    def test_estimate_reports_both_crop_modes_without_writing(self):
        w, e = self.w, self.e
        w.export_crop.set_crop(ExportCrop(20, 20, 240, 150))
        files = list(self.root.iterdir())
        with patch('gui.edit_session.QFileDialog.getExistingDirectory', return_value=str(self.root)), \
                patch('gui.edit_session.QMessageBox.information') as message:
            e.estimate_export()
            until(lambda: e.task is None)
        report = message.call_args.args[-1]
        for field in ('Crop first', 'Process full image', 'workspace', 'Disk', 'time'):
            self.assertIn(field, report)
        self.assertEqual(files, list(self.root.iterdir()))

    def test_undo_source_crop_preserves_original(self):
        w, e = self.w, self.e
        original = w.original
        crop = SourceCrop(80, 40, 200, 160, 360, 240)
        w.edit_source_crop()
        w._source_dialog.controls.set_crop(crop.rect)
        w._source_dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, crop)
        e.backward()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, original.canvas, w.status_label.text())
        self.assertIs(w.original, original)
        e.forward()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, crop, w.status_label.text())
