"""Reversible source framing and filtered preview lifecycle."""
import json
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import tifffile

from core.export_crop import ExportCrop
from core.layer_engine import ORDER, engine_for
from core.source_crop import SourceCrop
from gui.app import EclipseProcessorApp
from gui.background_tasks import decode_source, prepare_source
from gui.project_settings import capture_settings, validate_settings
from gui.source_crop import preview_backdrop
from gui.source_jobs import projected_inputs
from gui_wait import close_window, wait_for_gui


def until(predicate, seconds=15):
    deadline = time.monotonic()+seconds
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError('Crop task timed out')
        QTest.qWait(10)
        time.sleep(.002)


class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'original.tif'
        y, x = np.indices((240, 360))
        r = np.hypot(x-180, y-120)
        self.pixels = np.where(r > 30, .1+np.exp(-r/40), np.nan).astype(np.float32)
        tifffile.imwrite(self.path, self.pixels)
        self.crop = SourceCrop(80, 40, 200, 160, 360, 240)

    def window(self):
        w = EclipseProcessorApp()
        self.addCleanup(close_window, w)
        w.auto_calculate = False
        w.ui_level.setCurrentIndex(1)
        return w

    def open(self, w):
        with patch('gui.app.prompt_on_open', return_value=True):
            w.open_file(str(self.path))
            until(lambda: w._source_dialog is not None)
        return w._source_dialog

    def load_crop(self, w):
        dialog = self.open(w)
        dialog.controls.set_crop(self.crop.rect)
        dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, self.crop, w.status_label.text())

    def test_source_edit_keeps_native_transition_and_never_replaces_a_measured_gap(self):
        w = self.window()
        self.load_crop(w)
        w.sl_limb_width.setValue(25)
        self.assertEqual(w.limb.boundary()['mode'], 'contour')
        w.edit_source_crop()
        w._source_dialog.controls.set_crop(ExportCrop(95, 55, 180, 130))
        w._source_dialog.accept()
        wait_for_gui(w)
        np.testing.assert_allclose(w.limb.boundary()['axes'][:2], [85, 65], atol=.01)
        self.assertEqual(w.collect_filter_parameters(w.full_raw_image.shape)['limb_width_px'], 2.5)
        previous = w.source_crop
        w.edit_source_crop()
        w._source_dialog.controls.set_crop(ExportCrop(95, 55, 102, 130))
        w._source_dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, previous)
        self.assertEqual(w.limb.boundary()['mode'], 'contour')
        self.assertIn('complete measured', w.status_label.text())

    def test_source_and_export_help_use_their_own_pixel_origins(self):
        from PySide6.QtWidgets import QAbstractButton, QComboBox, QLineEdit, QSlider, QSpinBox, QWidget
        w = self.window()
        dialog = self.open(w)
        try:
            for control in dialog.findChildren(QWidget):
                if isinstance(control, (QAbstractButton, QComboBox, QSlider, QLineEdit, QSpinBox)):
                    self.assertTrue(control.toolTip().strip(), control.accessibleName())
            for source, export in zip(dialog.controls.fields, w.export_crop.fields, strict=True):
                self.assertIn('original image', source.toolTip())
                self.assertIn('working image', export.toolTip())
                self.assertEqual(source.toolTip(), source.lineEdit().toolTip())
                self.assertEqual(export.toolTip(), export.lineEdit().toolTip())
            self.assertIn('Filtered', dialog.mode.toolTip())
            self.assertIn('Edit Source Crop', dialog.skip.toolTip())
        finally:
            dialog.reject()

    def test_context_verified_on_original_and_shifted_without_mutation(self):
        coverage = np.isfinite(self.pixels)
        meta = dict(sun=[179.,121.,30.], moon=[180.,120.,30.], coverage_sha256='original')
        with patch('core.eclipse_geometry.coronahdr_context', return_value=(meta, coverage)) as verify:
            source = decode_source(str(self.path))
            data = prepare_source(source, self.crop, None, None)
        verify.assert_called_once_with(str(self.path), self.pixels.shape)
        self.assertEqual(data['circle'], [99.,81.,30.])
        self.assertEqual(data['model']['metadata']['moon'], [100.,80.,30.])
        self.assertEqual(meta['moon'], [180.,120.,30.])
        self.assertFalse(source.mono.flags.writeable)
        np.testing.assert_array_equal(data['coverage'], coverage[40:200,80:280])
        self.assertTrue(np.shares_memory(data['full'], source.mono))
        with self.assertRaises(ValueError):
            SourceCrop.read(dict(vars(self.crop), original_width=361), self.pixels.shape)

    def test_before_detection_cancel_and_skip_preference(self):
        w = self.window()
        with patch('gui.background_tasks.prepare_source') as prepare, patch('core.eclipse_geometry.measure') as measure:
            dialog = self.open(w)
            self.assertFalse(measure.called or prepare.called)
            self.assertTrue(dialog.show_samples.isHidden())
            dialog.reject()
            self.assertIsNone(w.full_raw_image)
        with patch('gui.app.prompt_on_open', return_value=False):
            w.open_file(str(self.path))
            wait_for_gui(w)
        self.assertTrue(w.source_crop.entire)
        original = w.full_raw_image
        dialog = self.open(w)
        dialog.reject()
        self.assertIs(w.full_raw_image, original)

    def test_aspect_ratios_and_reset(self):
        w = self.window()
        dialog = self.open(w)
        for label, ratio in [('Original', 1.5), ('1:1',1.), ('3:2',1.5), ('4:3',4/3), ('16:9',16/9)]:
            dialog.aspect.setCurrentText(label)
            c = dialog.selected()
            self.assertAlmostEqual(c.width/c.height, ratio, delta=.01)
        dialog.use_full()
        wait_for_gui(w)
        self.assertTrue(w.source_crop.entire)

    def test_drag_is_one_history_step_and_new_edits_clear_redo(self):
        w = self.window()
        dialog = self.open(w)
        view = dialog.view
        self.app.processEvents()
        self.assertFalse(dialog.undo.isEnabled() or dialog.redo.isEnabled())
        rect = view.image_rect().toRect()
        start = rect.topLeft() + QPoint(40, 35)
        end = rect.bottomRight() - QPoint(40, 35)
        QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=start)
        for offset in (50, 80, 120):
            QTest.mouseMove(view, start + QPoint(offset, offset))
        self.assertFalse(dialog.undo.isEnabled())
        QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=end)
        drawn = dialog.selected()
        self.assertFalse(drawn.entire)
        view.setFocus()
        self.app.processEvents()
        QTest.keySequence(view, QKeySequence(QKeySequence.StandardKey.Undo))
        self.assertTrue(dialog.selected().entire)
        self.assertFalse(dialog.undo.isEnabled())
        QTest.keySequence(view, QKeySequence(QKeySequence.StandardKey.Redo))
        self.assertEqual(dialog.selected(), drawn)
        dialog.controls.reset()
        dialog.undo.click()
        self.assertEqual(dialog.selected(), drawn)
        self.assertTrue(dialog.redo.isEnabled())
        dialog.controls.fields[0].setValue(0)
        self.assertFalse(dialog.redo.isEnabled())
        dialog.reject()

    def test_history_restores_aspect_and_exact_dimensions_but_not_display_options(self):
        w = self.window()
        dialog = self.open(w)
        dialog.aspect.setCurrentText('Original')
        self.assertTrue(dialog.selected().entire)
        dialog.undo.click()
        self.assertEqual(dialog.aspect.currentText(), 'Free')
        dialog.redo.click()
        self.assertEqual(dialog.aspect.currentText(), 'Original')
        dialog.controls.fields[3].setValue(101)
        framed = dialog.selected()
        self.assertEqual(framed.height, 101)
        dialog.aspect.setCurrentText('1:1')
        square = dialog.selected()
        dialog.light.setValue(13)
        dialog.zoom.setCurrentText('100%')
        dialog.undo.click()
        self.assertEqual(dialog.selected(), framed)
        self.assertEqual(dialog.aspect.currentText(), 'Original')
        self.assertEqual(dialog.controls.ratio, 1.5)
        self.assertEqual(dialog.light.value(), 13)
        self.assertEqual(dialog.zoom.currentText(), '100%')
        dialog.redo.click()
        self.assertEqual(dialog.selected(), square)
        dialog.reject()

    def test_undo_reuses_filtered_pixels_and_restores_validation(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        w.background.points = [(10, 10), (187, 147)]
        pixels = np.full((160, 180), 90, np.uint8)
        with patch('gui.source_crop.render_proposal', return_value=pixels) as render:
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.show_samples.click()
            dialog.controls.set_crop(ExportCrop(100, 40, 180, 160))
            until(lambda: dialog.latest[1] is pixels)
            dialog.controls.set_crop(ExportCrop(0, 0, 50, 50))
            self.assertFalse(dialog.apply.isEnabled())
            dialog.undo.click()
            self.assertTrue(dialog.apply.isEnabled())
            self.assertIs(dialog.controls.filtered[1], pixels)
            self.assertEqual(dialog.controls.sample_markers[3], {(90, 50)})
            dialog.undo.click()
            self.assertEqual(dialog.selected(), self.crop)
            self.assertIs(dialog.controls.filtered[1], w.filtered_reference)
            dialog.redo.click()
            self.assertIs(dialog.controls.filtered[1], pixels)
            self.assertFalse(dialog.timer.isActive())
            dialog.redo.click()
            self.assertFalse(dialog.apply.isEnabled())
            dialog.reject()
            render.assert_called_once()
        self.assertEqual(w.source_crop, self.crop)

    def test_history_limit_and_dialog_isolation(self):
        w = self.window()
        dialog = self.open(w)
        with patch('gui.source_crop.CROP_UNDO_LIMIT', 2):
            for x in (10, 20, 30):
                dialog.controls.set_crop(ExportCrop(x, 40, 180, 160))
            dialog.undo.click()
            dialog.undo.click()
            self.assertEqual(dialog.selected().x, 10)
            self.assertFalse(dialog.undo.isEnabled())
            self.assertTrue(dialog.redo.isEnabled())
        dialog.reject()
        dialog = self.open(w)
        self.assertFalse(dialog.undo.isEnabled() or dialog.redo.isEnabled())
        self.assertTrue(dialog.selected().entire)
        dialog.reject()

    def test_undo_cancels_worker_and_discards_late_preview(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        started = Event()
        cancelled = Event()

        def render(original, crop, job, cancel):
            started.set()
            if cancel.wait(5):
                cancelled.set()
            return np.zeros(crop.shape, np.uint8)

        with patch('gui.source_crop.render_proposal', side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.reset()
            until(started.is_set)
            dialog.undo.click()
            until(lambda: dialog.thread is None)
            self.assertTrue(cancelled.is_set())
            self.assertIs(dialog.latest, dialog.reference)
            self.assertFalse(dialog.previews)
            self.assertFalse(dialog.timer.isActive())
            dialog.reject()

    def test_initial_center_uses_solar_metadata_clamps_and_supports_undo(self):
        w = self.window()
        original = decode_source(str(self.path))
        original.metadata.update(sun=[19., 220., 30.], moon=[180., 120., 30.])
        w._open_crop_editor(original)
        dialog = w._source_dialog
        controls = dialog.controls
        self.assertTrue(controls.center_button.isVisible())
        self.assertFalse(controls.center_button.isEnabled())
        controls.set_crop(ExportCrop(60, 30, 101, 81))
        controls.center_button.click()
        self.assertEqual(controls.selection.bounds, (0, 159, 101, 81))
        dialog.undo.click()
        self.assertEqual(controls.selection.bounds, (60, 30, 101, 81))
        dialog.redo.click()
        self.assertEqual(controls.selection.bounds, (0, 159, 101, 81))
        dialog.reject()

    def test_initial_center_maps_thumbnail_to_original_pixels(self):
        w = self.window()
        image = np.ones((601, 1601), np.float32)
        y, x = np.ogrid[:601, :1601]
        image[(x-1040)**2 + (y-336)**2 <= 80**2] = np.nan
        tifffile.imwrite(self.path, image)
        dialog = self.open(w)
        dialog.controls.set_crop(ExportCrop(20, 10, 301, 201))
        dialog.controls.center_button.click()
        self.assertFalse(dialog.apply.isEnabled())
        dialog.accept()
        self.assertIs(w._source_dialog, dialog)
        until(lambda: dialog.thread is None)
        self.assertTrue(dialog.apply.isEnabled())
        self.assertEqual(dialog.controls.selection.bounds, (890, 236, 301, 201))
        dialog.reject()

    def test_initial_center_keeps_selection_if_detection_fails(self):
        w = self.window()
        tifffile.imwrite(self.path, np.ones_like(self.pixels))
        dialog = self.open(w)
        dialog.controls.set_crop(self.crop.rect)
        dialog.controls.center_button.click()
        until(lambda: dialog.thread is None)
        self.assertEqual(dialog.selected(), self.crop)
        self.assertTrue(dialog.apply.isEnabled())
        self.assertIn('No disk found', dialog.status.text())
        dialog.reject()

    def test_initial_center_preserves_locked_dimensions_and_undo(self):
        w = self.window()
        dialog = self.open(w)
        dialog.aspect.setCurrentText('16:9')
        dialog.controls.fields[3].setValue(81)
        before = dialog.selected()
        dialog.controls.center_button.click()
        until(lambda: dialog.thread is None)
        self.assertEqual(dialog.selected().shape, before.shape)
        self.assertNotEqual(dialog.selected(), before)
        dialog.undo.click()
        self.assertEqual(dialog.selected(), before)
        self.assertEqual(dialog.aspect.currentText(), '16:9')
        dialog.reject()

    def test_initial_center_does_not_replace_a_newer_manual_selection(self):
        w = self.window()
        dialog = self.open(w)
        dialog.controls.set_crop(ExportCrop(0, 0, 100, 100))
        dialog.controls.center_button.click()
        newer = ExportCrop(30, 40, 100, 100)
        dialog.controls.set_crop(newer)
        until(lambda: dialog.thread is None)
        self.assertEqual(dialog.controls.selection, newer)
        self.assertTrue(dialog.controls.center_button.isEnabled())
        dialog.reject()

    def test_initial_crop_checks_size_before_detection(self):
        w = self.window()
        dialog = self.open(w)
        dialog.controls.set_crop(ExportCrop(0, 0, 3, 60))
        self.assertFalse(dialog.apply.isEnabled())
        dialog.accept()
        self.assertIs(w._source_dialog, dialog)
        self.assertIn('4 × 4', dialog.status.text())
        dialog.controls.set_crop(ExportCrop(0, 0, 50, 50))
        self.assertTrue(dialog.apply.isEnabled())
        dialog.reject()

    def test_invalid_center_stays_editable_in_both_preview_modes(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        with patch('gui.source_crop.render_proposal') as render:
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.set_crop(ExportCrop(0, 0, 80, 80))
            for mode in (0, 1):
                dialog.mode.setCurrentIndex(mode)
                self.assertIn('centers', dialog.status.text())
                self.assertFalse(dialog.apply.isEnabled())
                self.assertFalse(dialog.timer.isActive())
                dialog.accept()
                self.assertIs(w._source_dialog, dialog)
                self.assertIsNone(w._load_thread)
            dialog.controls.center_button.click()
            self.assertTrue(dialog.apply.isEnabled())
            self.assertFalse(dialog.timer.isActive())
            dialog.mode.setCurrentIndex(0)
            self.assertTrue(dialog.timer.isActive())
            # Move only the lunar center to the exclusive right edge.
            crop = dialog.selected()
            axes = list(dialog.job['boundary']['axes'])
            axes[0] = crop.x + crop.width - self.crop.x
            dialog.job['boundary']['axes'] = axes
            dialog.changed()
            self.assertFalse(dialog.apply.isEnabled())
            self.assertFalse(dialog.timer.isActive())
            self.assertIs(dialog.controls.filtered[1], w.filtered_reference)
            dialog.reject()
            render.assert_not_called()
        self.assertEqual(w.source_crop, self.crop)

    def test_export_crop_warning_tracks_selection_before_apply(self):
        w = self.window()
        self.load_crop(w)
        export = ExportCrop(10, 12, 175, 140, 'first')
        w.export_crop.restore(self.crop.shape, export)
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(100, 60, 160, 120))
        self.assertIn('export crop', dialog.impact.text())
        self.assertTrue(dialog.apply.isEnabled())
        self.assertEqual(w.export_crop.selection, export)
        dialog.controls.set_crop(ExportCrop(90, 52, 175, 140))
        self.assertNotIn('export crop', dialog.impact.text())
        dialog.controls.set_crop(ExportCrop(90, 52, 174, 140))
        self.assertIn('export crop', dialog.impact.text())
        dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.source_crop.rect, ExportCrop(90, 52, 174, 140))
        self.assertIsNone(w.export_crop.selection)
        frame = ExportCrop(90, 52, 175, 140, 'first')
        self.assertEqual(w.export_crop.paused, frame)
        self.assertIn('paused', w.export_crop.summary.text())
        w.edit_source_crop()
        dialog = w._source_dialog
        self.assertEqual(dialog.controls.export_frame, frame)
        revision = dialog.revision
        dialog.show_export.click()
        self.assertIsNone(dialog.controls.export_frame)
        self.assertEqual(dialog.revision, revision)
        dialog.controls.reset()
        self.assertIn('Restores the 175', dialog.impact.text())
        dialog.undo.click()
        self.assertIn('paused', dialog.impact.text())
        dialog.reject()
        self.assertEqual(w.export_crop.paused, frame)
        w.edit_source_crop()
        w._source_dialog.use_full()
        wait_for_gui(w)
        self.assertEqual(w.export_crop.selection, frame)
        self.assertIsNone(w.export_crop.paused)

    def test_equal_export_frame_survives_pause_until_replaced_or_reset(self):
        w = self.window()
        self.load_crop(w)
        w.export_crop.restore(self.crop.shape, ExportCrop(10, 12, 175, 140))
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(90, 52, 175, 140))
        dialog.accept()
        wait_for_gui(w)
        self.assertIsNone(w.export_crop.selection)
        self.assertEqual(w.export_crop.paused, ExportCrop(90, 52, 175, 140))
        saved = capture_settings(w)
        w.export_crop.reset()
        self.assertNotIn('paused_export_crop', capture_settings(w))
        w.export_crop.restore_project(w.source_crop.shape, saved)
        w.export_crop.toggle.click()
        self.assertIsNone(w.export_crop.paused)
        w.export_crop.restore_project(w.source_crop.shape, saved)
        w.export_crop.set_crop(ExportCrop(5, 6, 160, 120))
        self.assertIsNone(w.export_crop.paused)
        w.edit_source_crop()
        w._source_dialog.use_full()
        wait_for_gui(w)
        self.assertEqual(w.export_crop.selection, ExportCrop(95, 58, 160, 120))

    def test_paused_export_uses_full_working_image_and_round_trips_recipe(self):
        from PIL import Image
        w = self.window()
        self.load_crop(w)
        w.export_crop.restore(self.crop.shape, ExportCrop(10, 12, 175, 140, 'first'))
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(100, 60, 160, 120))
        dialog.accept()
        wait_for_gui(w)
        for name in ORDER:
            getattr(w, 'sec_'+name).chk_active.setChecked(False)
        for controls in w.achf_ael_controls.values():
            controls['enabled'].setChecked(False)
        w.sec_nrgf.chk_active.setChecked(True)
        w.chk_export_layers.setChecked(False)
        target = self.root/'paused.tif'
        with patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(target), '')), \
                patch.object(w.export_crop, 'choose', side_effect=AssertionError):
            w.export_image_action()
            until(lambda: w._export_thread is None)
        self.assertTrue(target.exists(), w.status_label.text())
        with tifffile.TiffFile(target) as tif:
            self.assertEqual(tif.series[0].shape, (120, 160, 3))
            self.assertEqual(tif.series[0].dtype, np.uint16)
            self.assertNotIn('export_crop', json.loads(tif.pages[0].description))
        with Image.open(self.root/'paused_preview.jpg') as preview:
            self.assertEqual(preview.size, (160, 120))
        recipe = target.with_suffix('.json')
        settings = json.loads(recipe.read_text())['settings']
        self.assertNotIn('export_crop', settings)
        frame = ExportCrop(90, 52, 175, 140, 'first')
        self.assertEqual(settings['paused_export_crop'], vars(frame))
        for bad in (dict(settings, export_crop=vars(ExportCrop(1, 1, 8, 8))),
                    dict(settings, paused_export_crop=vars(ExportCrop(105, 65, 50, 50))),
                    dict(settings, paused_export_crop=vars(ExportCrop(350, 5, 20, 20)))):
            with self.assertRaises(ValueError):
                validate_settings(w, bad)
        w.export_crop.reset()
        w.open_file(str(recipe))
        wait_for_gui(w)
        self.assertEqual(w.export_crop.paused, frame)
        self.assertIsNone(w.export_crop.selection)
        w.edit_source_crop()
        w._source_dialog.controls.set_crop(ExportCrop(50, 20, 280, 210))
        w._source_dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.export_crop.selection, ExportCrop(40, 32, 175, 140, 'first'))

    def test_quadratic_sample_check_prevents_apply_until_crop_expands(self):
        w = self.window()
        self.load_crop(w)
        w.sl_background_radius.setValue(15)
        w.combo_background_degree.setCurrentIndex(1)
        w.chk_background.setChecked(True)
        points = [(x, y) for x in (6, 40, 76, 120, 158, 190) for y in (10, 149)]
        w.background.points = points.copy()
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(85, 40, 195, 160))
        self.assertIn('10 manual', dialog.status.text())
        self.assertIn('12 required', dialog.status.text())
        self.assertFalse(dialog.timer.isActive())
        self.assertFalse(dialog.apply.isEnabled())
        dialog.show_samples.click()
        _, active, restored, hidden = dialog.controls.sample_markers
        self.assertEqual(len(active), 10)
        self.assertFalse(restored)
        self.assertEqual(hidden, {(86, 50), (86, 189)})
        dialog.mode.setCurrentIndex(1)
        dialog.accept()
        self.assertIs(w._source_dialog, dialog)
        # Both left-hand patches now fit exactly against the edge.
        dialog.controls.set_crop(ExportCrop(84, 40, 196, 160))
        self.assertTrue(dialog.apply.isEnabled())
        self.assertEqual(len(dialog.controls.sample_markers[1]), 12)
        self.assertFalse(dialog.controls.sample_markers[3])
        dialog.reject()
        self.assertEqual(w.background.points, points)

    def test_projected_grid_and_manual_sample_requirements(self):
        geometry = (100., 80., 30.)
        job = dict(previous=self.crop, linear=True, boundary=dict(axes=[*geometry, 30., 0.]),
                   display=dict(neutral_grade={}))
        narrow = SourceCrop(140, 80, 80, 80, 360, 240)
        job['background'] = (geometry, 3., 5, None, False, 2)
        # Automatic neutral grading may regenerate a denser grid.
        self.assertEqual(projected_inputs(job, narrow)[2][3], [])
        job['background'] = (geometry, 3., 5, None, True, 1)
        with self.assertRaisesRegex(ValueError, '6 required'):
            projected_inputs(job, narrow)
        manual = [(x, 5) for x in (5, 15, 25, 35, 45, 55, 65)]
        job['background'] = (geometry, 1.5, 5, manual, False, 2)
        six = SourceCrop(90, 40, 190, 160, 360, 240)
        _, _, fit, removed = projected_inputs(job, six)
        self.assertEqual(removed, 1)
        self.assertEqual(fit[3], [(x-10, y) for x, y in manual[1:]])
        five = SourceCrop(100, 40, 180, 160, 360, 240)
        with self.assertRaisesRegex(ValueError, '6 required'):
            projected_inputs(job, five)

    def test_tight_crop_increases_default_sky_grid_without_shrinking_exclusion(self):
        from core.background import sample_grid
        w = self.window()
        self.open(w).use_full()
        wait_for_gui(w)
        self.assertEqual(w.sl_background_grid.value(), 5)
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(100, 40, 160, 160))
        geometry, radius, grid, points, *_ = dialog.sample_layout[1]
        self.assertEqual((radius, grid), (3., 15))
        self.assertLess(len(sample_grid((160, 160), geometry, radius, 5)), 6)
        self.assertGreaterEqual(len(points), 12)
        dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.background.points, points)
        self.assertEqual(w.sl_background_grid.value_label.text(), '15')
        self.assertEqual(capture_settings(w)['controls']['sl_background_grid']['value'], 15)
        saved = self.root/'automatic-grid.json'
        with patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(saved), '')):
            w.save_settings_action()
        w.background.clear_samples()
        w.open_file(str(saved))
        wait_for_gui(w)
        self.assertEqual(w.background.points, points)
        self.assertEqual(w.sl_background_grid.value(), 15)
        w.edit_source_crop()
        w._source_dialog.use_full()
        wait_for_gui(w)
        self.assertEqual(w.sl_background_grid.value(), 5)

    def test_initial_crop_grid_and_custom_density(self):
        w = self.window()
        self.load_crop(w)
        self.assertEqual(w.sl_background_grid.value(), 15)
        w.sl_background_grid.setValue(19)
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(50, 20, 250, 190))
        self.assertEqual(dialog.sample_layout[1][2], 19)
        dialog.reject()

    def test_sample_loss_notice_with_correction_off_and_export_crop(self):
        w = self.window()
        self.load_crop(w)
        w.background.points = [(10, 10), (187, 147)]
        w.export_crop.restore(self.crop.shape, ExportCrop(0, 0, 160, 120))
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(100, 40, 180, 160))
        self.assertIn('1 of 2 manual sky samples', dialog.impact.text())
        self.assertIn('export crop', dialog.impact.text())
        self.assertTrue(dialog.apply.isEnabled())
        dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.background.points, [(167, 147)])
        self.assertEqual(w.background.hidden_samples, [(0, 90, 50)])
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(80, 40, 180, 160))
        self.assertIn('1 restored, 1 hidden', dialog.impact.text())
        dialog.show_samples.click()
        self.assertEqual(dialog.controls.sample_markers[1:], (set(), {(90, 50)}, {(267, 187)}))
        dialog.controls.reset()
        self.assertEqual(dialog.controls.sample_markers[1:], ({(267, 187)}, {(90, 50)}, set()))
        self.assertIn('Restores all 2', dialog.impact.text())
        dialog.reject()
        self.assertEqual(w.background.hidden_samples, [(0, 90, 50)])
        w.edit_source_crop()
        w._source_dialog.use_full()
        wait_for_gui(w)
        self.assertEqual(w.background.points, [(90, 50), (267, 187)])
        self.assertNotIn('hidden_background_samples', capture_settings(w))

    def test_sky_overlay_uses_native_pixel_centers_without_restarting_preview(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        w.background.points = [(10, 10), (187, 147)]
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(100, 40, 180, 160))
        revision = dialog.revision
        self.assertIsNone(dialog.controls.sample_markers)
        self.assertTrue(dialog.timer.isActive())
        dialog.show_samples.click()
        self.assertEqual(revision, dialog.revision)
        self.assertTrue(dialog.timer.isActive())
        dialog.timer.stop()
        self.assertFalse(dialog.view._background_edit)
        self.assertIs(dialog.controls.filtered[1], w.filtered_reference)
        self.assertEqual(dialog.controls.sample_markers[1:], ({(267, 187)}, set(), {(90, 50)}))
        for zoom in ('Fit', '100%', '200%'):
            dialog.zoom.setCurrentText(zoom)
            self.app.processEvents()
            view = dialog.view
            image = view.grab().toImage()
            rect = view.image_rect()
            scale = image.devicePixelRatio()
            x = round((rect.x() + 267.5 * rect.width()/360)*scale)
            y = round((rect.y() + 187.5 * rect.height()/240)*scale)
            delta = round(5*scale)
            colors = [image.pixelColor(i, j) for i in range(x-delta, x+delta)
                      for j in range(y-delta, y+delta)]
            self.assertTrue(any(c.green() > c.red()+60 and c.green() > c.blue()+40 for c in colors), zoom)
        dialog.show_samples.click()
        self.assertIsNone(dialog.controls.sample_markers)
        self.assertEqual(revision, dialog.revision)
        self.assertEqual(w.background.points, [(10, 10), (187, 147)])
        dialog.reject()

    def test_automatic_overlay_follows_proposed_grid_and_clears_on_invalid_crop(self):
        w = self.window()
        self.load_crop(w)
        w.background.points = None
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.show_samples.click()
        dialog.controls.set_crop(ExportCrop(45, 20, 280, 210))
        crop = dialog.selected()
        fit = projected_inputs(dialog.job, crop)[2]
        self.assertTrue(fit[3])
        self.assertEqual(dialog.controls.sample_markers[1], {(x+45, y+20) for x, y in fit[3]})
        self.assertIn('grid positions', dialog.sample_legend.text())
        dialog.controls.set_crop(ExportCrop(0, 0, 50, 50))
        self.assertIsNone(dialog.controls.sample_markers)
        self.assertFalse(dialog.apply.isEnabled())
        dialog.reject()

    def test_hidden_samples_survive_reload_and_respect_active_edits(self):
        w = self.window()
        self.load_crop(w)
        w.background.points = [(10, 10), (187, 147), (10, 147)]
        w.edit_source_crop()
        w._source_dialog.controls.set_crop(ExportCrop(100, 40, 180, 160))
        w._source_dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.background.points, [(167, 147)])
        self.assertEqual(w.background.hidden_samples, [(0, 90, 50), (2, 90, 187)])
        saved = self.root/'cropped.json'
        with patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(saved), '')):
            w.save_settings_action()
        w.background.clear_samples()
        w.open_file(str(saved))
        wait_for_gui(w)
        self.assertEqual(w.background.hidden_samples, [(0, 90, 50), (2, 90, 187)])
        w.background.remove_point(167, 147)
        w.background.add_point(167, 10)
        self.assertEqual(w.background.points, [(167, 10)])
        w.edit_source_crop()
        w._source_dialog.use_full()
        wait_for_gui(w)
        self.assertCountEqual(w.background.points, [(90, 50), (90, 187), (267, 50)])
        self.assertFalse(w.background.hidden_samples)

    def test_all_samples_hidden_then_partially_restored_and_regenerated(self):
        w = self.window()
        self.load_crop(w)
        w.background.points = [(10, 10), (187, 147)]
        for rect, expected in ((ExportCrop(100, 60, 160, 120), []),
                               (ExportCrop(80, 40, 180, 140), [(10, 10)])):
            w.edit_source_crop()
            w._source_dialog.controls.set_crop(rect)
            w._source_dialog.accept()
            wait_for_gui(w)
            self.assertEqual(w.background.points, expected)
            self.assertEqual(len(w.background.hidden_samples), 2-len(expected))
        settings = capture_settings(w)
        for invalid in ([[0, 360, 10]], [[0, 90, 50]], [[0, 1, 1], [0, 2, 2]], [[False, 1, 1]]):
            with self.assertRaisesRegex(ValueError, 'hidden sky sample'):
                validate_settings(w, dict(settings, hidden_background_samples=invalid))
        w.background.generate()
        self.assertFalse(w.background.hidden_samples)
        self.assertNotIn('hidden_background_samples', capture_settings(w))

    def test_expansion_reset_and_project_reload(self):
        w = self.window()
        self.load_crop(w)
        w.export_crop.restore(self.crop.shape, ExportCrop(10,12,175,140,'first'))
        w.sl_nrgf_opacity.setValue(47)
        w.background.points = [(12,15),(190,140)]
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(50,20,280,210))
        dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.export_crop.selection, ExportCrop(40,32,175,140,'first'))
        self.assertEqual(w.sl_nrgf_opacity.value(), 47)
        self.assertEqual(w.background.points, [(42,35),(220,160)])
        self.assertAlmostEqual(float(w.txt_x.value_text()),130.,delta=1)
        np.testing.assert_array_equal(w.full_raw_image,self.pixels[20:230,50:330])
        saved = self.root/'settings.json'
        with patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(saved),'')):
            w.save_settings_action()
        self.assertEqual(json.loads(saved.read_text())['settings']['source_crop']['x'],50)
        w.edit_source_crop()
        w._source_dialog.use_full()
        wait_for_gui(w)
        np.testing.assert_array_equal(w.full_raw_image,self.pixels)
        with patch.object(w,'_open_crop_editor',side_effect=AssertionError):
            w.open_file(str(saved))
            wait_for_gui(w)
        self.assertEqual(w.source_crop.x,50,w.status_label.text())
        self.assertEqual(w.export_crop.selection.x,40)
        np.testing.assert_array_equal(w.full_raw_image,self.pixels[20:230,50:330])

    def test_both_crops_export_metadata_and_native_float_source(self):
        from core.export import export_images
        from psd_tools import PSDImage
        from psd_tools.constants import Resource
        w = self.window()
        self.load_crop(w)
        export = ExportCrop(30, 20, 140, 120, 'first')
        w.export_crop.set_crop(export)
        for name in ORDER:
            getattr(w, 'sec_'+name).chk_active.setChecked(False)
        for controls in w.achf_ael_controls.values():
            controls['enabled'].setChecked(False)
        w.sec_nrgf.chk_active.setChecked(True)
        params = w.collect_filter_parameters(self.crop.shape)
        export_images(w.full_raw_image, params, {}, str(self.root/'combined.tif'), str(self.path),
                      crop=export, export_layers=True, layers_format='psb',
                      project_settings=capture_settings(w))
        folder = self.root/'combined_sources'
        record = json.loads((folder/'sources.json').read_text())
        self.assertEqual(SourceCrop.read(record['source_crop']), self.crop)
        self.assertEqual(ExportCrop.read(record['export_crop']), export)
        np.testing.assert_array_equal(tifffile.imread(next(folder.glob('*_L_float32.tif'))),
                                      np.nan_to_num(self.pixels[60:180,110:250]))
        psb = PSDImage.open(self.root/'combined_PS_layers.psb')
        self.assertEqual(psb.size,(140,120))
        xmp = psb._record.image_resources[Resource.XMP_METADATA].data
        self.assertIn(b'source_crop', xmp)
        self.assertIn(b'export_crop', xmp)
        with tifffile.TiffFile(self.root/'combined.tif') as tif:
            metadata = json.loads(tif.pages[0].description)
            self.assertEqual(metadata['parameters']['source_crop'], vars(self.crop))
            self.assertEqual(metadata['export_crop'], vars(export))

    def test_cancel_active_preview_and_close(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.zeros(self.crop.shape, np.uint8)
        started = Event()
        def render(original, crop, job, cancel):
            started.set()
            cancel.wait(5)
            return np.ones(crop.shape,np.uint8)
        with patch('gui.source_crop.render_proposal', side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.set_crop(ExportCrop(50,20,280,210))
            until(started.is_set)
            dialog.reject()
            until(lambda: w._source_dialog is None)
            self.assertEqual(w.source_crop, self.crop)
            self.assertFalse(w.filtered_reference.any())

    def test_original_zoom_brightness_and_filtered_switch(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.mode.setCurrentIndex(1)
        self.assertIsNone(dialog.controls.filtered)
        for zoom in (.5, 1, 2, None):
            dialog.view.set_zoom(zoom)
            dialog.view.grab()
            self.assertEqual(dialog.selected(), self.crop)
        dialog.mode.setCurrentIndex(0)
        dialog.light.setValue(10)
        self.assertTrue((dialog.controls.filtered[1] == 140).all())
        self.assertTrue((w.filtered_reference == 70).all())
        dialog.reject()

    def test_filter_reference_and_cache_isolation(self):
        w = self.window()
        self.load_crop(w)
        for name in ORDER:
            getattr(w,'sec_'+name).chk_active.setChecked(False)
        for controls in w.achf_ael_controls.values():
            controls['enabled'].setChecked(False)
        w.sec_nrgf.chk_active.setChecked(True)
        w.dispatch_pipeline_request()
        until(lambda: w.filtered_reference is not None)
        reference = w.filtered_reference
        before = w.full_raw_image
        keys = set(engine_for(w.filter_worker).sources)
        w.btn_compare.setChecked(True)
        wait_for_gui(w)
        w.edit_source_crop()
        dialog = w._source_dialog
        self.assertIs(dialog.controls.filtered[1], reference)
        dialog.controls.set_crop(ExportCrop(40,20,270,205))
        self.assertIs(dialog.controls.filtered[1], reference)
        until(lambda: not dialog.timer.isActive() and dialog.thread is None)
        self.assertEqual(dialog.latest[1].shape[:2], (205,270),dialog.status.text())
        self.assertEqual(keys, set(engine_for(w.filter_worker).sources))
        dialog.reject()
        self.assertIs(w.full_raw_image,before)
        self.assertIs(w.filtered_reference,reference)

    def test_draft_then_refinement_preserves_filtered_edges_and_original_toggle(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        limits = []
        def render(original, crop, job, cancel):
            limits.append(job['preview_limit'])
            return np.full((90, 120), 100+len(limits), np.uint8)
        with patch('gui.source_crop.DRAFT_LIMIT', 64), patch(
                'gui.source_crop.render_proposal', side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.set_crop(ExportCrop(100, 60, 160, 120))
            until(lambda: dialog.latest is not dialog.reference)
            self.assertEqual(limits, [64])
            self.assertEqual(dialog.controls.filtered[1][0,0], 101)
            self.assertIs(dialog.controls.underlay[1], w.filtered_reference)
            until(lambda: dialog.thread is None and not dialog.timer.isActive())
            self.assertEqual(limits, [64, 1500])
            self.assertEqual(dialog.controls.filtered[1][0,0], 102)
            dialog.controls.set_crop(ExportCrop(60, 20, 240, 200))
            self.assertIs(dialog.controls.underlay[1], w.filtered_reference)
            dialog.mode.setCurrentIndex(1)
            self.assertIsNone(dialog.controls.filtered)
            self.assertIsNone(dialog.controls.underlay)
            dialog.reject()
            self.assertFalse(dialog.timer.isActive())

    def test_applying_draft_resumes_refinement_on_reopen(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        limits = []

        def render(original, crop, job, cancel):
            limits.append(job['preview_limit'])
            return np.full((90, 120), len(limits), np.uint8)

        with patch('gui.source_crop.DRAFT_LIMIT', 64), patch(
                'gui.source_crop.render_proposal', side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.set_crop(ExportCrop(100, 60, 160, 120))
            until(lambda: dialog.latest_is_draft)
            draft = dialog.latest[1]
            dialog.accept()
            wait_for_gui(w)
            self.assertIs(w.filtered_reference, draft)
            working = w.full_raw_image
            w.edit_source_crop()
            dialog = w._source_dialog
            self.assertIs(dialog.controls.filtered[1], draft)
            self.assertTrue(dialog.timer.isActive())
            until(lambda: dialog.thread is None and not dialog.timer.isActive())
            self.assertEqual(limits, [64, 1500])
            refined = dialog.latest[1]
            self.assertEqual(refined[0, 0], 2)
            dialog.mode.setCurrentIndex(1)
            dialog.mode.setCurrentIndex(0)
            self.assertIs(dialog.controls.filtered[1], refined)
            dialog.accept()
            self.assertIs(w.full_raw_image, working)
            w.edit_source_crop()
            dialog = w._source_dialog
            self.assertIs(dialog.controls.filtered[1], refined)
            self.assertFalse(dialog.timer.isActive())
            dialog.reject()

    def test_wide_preview_survives_shrink_original_apply_and_reopen(self):
        w = self.window()
        self.load_crop(w)
        reference = np.full(self.crop.shape, 70, np.uint8)
        w.filtered_reference = reference
        wide = np.full(self.pixels.shape, 35, np.uint8)
        narrow = np.full((120, 160), 180, np.uint8)
        small = ExportCrop(100, 60, 160, 120)
        larger = ExportCrop(50, 20, 270, 200)
        with patch('gui.source_crop.render_proposal', side_effect=[wide, narrow]) as render:
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.reset()
            until(lambda: dialog.latest[1] is wide)
            dialog.controls.set_crop(small)
            until(lambda: dialog.latest[1] is narrow)
            dialog.controls.set_crop(larger)
            self.assertIs(dialog.controls.backdrop[1], wide)
            self.assertIs(dialog.controls.underlay[1], reference)
            self.assertIs(dialog.controls.filtered[1], narrow)
            dialog.controls.reset()
            dialog.mode.setCurrentIndex(1)
            dialog.controls.set_crop(small)
            self.assertIsNone(dialog.controls.backdrop)
            self.assertIs(dialog.latest[1], wide)
            dialog.accept()
            wait_for_gui(w)
            self.assertIs(w.filtered_reference, narrow)
            self.assertIs(w._crop_backdrop[1], wide)
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.reset()
            # The earlier display supplies context only, even for an exact match.
            self.assertTrue(dialog.timer.isActive())
            dialog.timer.stop()
            self.assertIs(dialog.controls.filtered[1], narrow)
            self.assertIs(dialog.controls.backdrop[1], wide)
            dialog.light.setValue(10)
            self.assertEqual(dialog.controls.backdrop[1][0, 0], 70)
            self.assertEqual(dialog.controls.filtered[1][0, 0], 255)
            self.assertEqual(wide[0, 0], 35)
            self.assertEqual(narrow[0, 0], 180)
            dialog.reject()
            self.assertEqual(render.call_count, 2)
        self.open(w).use_full()
        wait_for_gui(w)
        self.assertIsNone(w._crop_backdrop)
        self.assertIsNone(w.filtered_reference)

    def test_early_apply_keeps_prior_composition_until_replacement_is_ready(self):
        w = self.window()
        self.load_crop(w)
        pixels = np.full(self.crop.shape, 70, np.uint8)
        w.filtered_reference = pixels
        w.edit_source_crop()
        dialog = w._source_dialog
        dialog.controls.set_crop(ExportCrop(100, 60, 160, 120))
        dialog.accept()
        wait_for_gui(w)
        self.assertIs(w.filtered_reference, pixels)
        self.assertEqual(w._reference_crop, self.crop)
        updated = np.full((120, 160), 100, np.uint8)
        with patch('gui.source_crop.render_proposal', return_value=updated):
            w.edit_source_crop()
            dialog = w._source_dialog
            self.assertIs(dialog.controls.filtered[1], pixels)
            until(lambda: dialog.latest[1] is updated)
            dialog.accept()
        self.assertIs(w.filtered_reference, updated)
        self.assertIs(w._crop_backdrop[1], pixels)
        w._set_filtered_reference(pixels, self.crop)
        self.assertIsNone(w._crop_backdrop)

    def test_backdrop_requires_bounded_owned_display_pixels_and_extra_coverage(self):
        whole = SourceCrop(0, 0, 360, 240, 360, 240)
        pixels = np.full(whole.shape, 10, np.uint8)
        candidates = [(whole, pixels[:, :]), (whole, pixels.astype(np.float32)),
                      (whole, np.zeros((1501, 1500, 3), np.uint8))]
        self.assertIsNone(preview_backdrop(candidates, self.crop))
        left = SourceCrop(0, 0, 190, 240, 360, 240)
        right = SourceCrop(170, 0, 190, 240, 360, 240)
        self.assertIsNone(preview_backdrop([(whole, pixels)], left, right))
        frames = [(left, pixels), (right, pixels)]
        self.assertEqual(preview_backdrop(frames, self.crop, left)[0], right)

    def test_moving_again_cancels_pending_refinement(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        limits = []
        def render(original, crop, job, cancel):
            limits.append((crop.x, job['preview_limit']))
            return np.full((90,120), crop.x, np.uint8)
        with patch('gui.source_crop.DRAFT_LIMIT', 64), patch(
                'gui.source_crop.render_proposal', side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.set_crop(ExportCrop(100, 60, 160, 120))
            until(lambda: dialog.latest is not dialog.reference)
            dialog.controls.set_crop(ExportCrop(70, 50, 180, 130))
            until(lambda: dialog.thread is None and not dialog.timer.isActive())
            self.assertEqual(limits, [(100, 64), (70, 64), (70, 1500)])
            self.assertEqual(dialog.latest[0].x, 70)
            dialog.reject()

    def test_revisit_reuses_pixels_and_evicts_least_recent_selection(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        calls = []

        def render(original, crop, job, cancel):
            calls.append(crop.x)
            return np.full(crop.shape, crop.x, np.uint8)

        with patch('gui.source_crop.render_proposal', side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            def select(x):
                dialog.controls.set_crop(ExportCrop(x, 50, 180, 130))
                until(lambda: dialog.thread is None and not dialog.timer.isActive())

            for x in (60, 70, 90):
                select(x)
            dialog.light.setValue(10)
            select(60)
            self.assertEqual(calls, [60, 70, 90])
            self.assertTrue((dialog.controls.filtered[1] == 120).all())
            self.assertTrue((dialog.latest[1] == 60).all())
            select(100)
            self.assertEqual([crop.x for crop in dialog.previews], [90, 60, 100])
            select(70)
            self.assertEqual(calls, [60, 70, 90, 100, 70])
            dialog.reject()
            self.assertFalse(dialog.previews)

    def test_original_cancels_running_refinement_and_resumes_from_draft(self):
        w = self.window()
        self.load_crop(w)
        w.filtered_reference = np.full(self.crop.shape, 70, np.uint8)
        calls = []
        started = Event()
        cancelled = Event()

        def render(original, crop, job, cancel):
            calls.append(job['preview_limit'])
            if len(calls) == 2:
                started.set()
                if cancel.wait(5):
                    cancelled.set()
            return np.full(crop.shape, len(calls), np.uint8)

        with patch('gui.source_crop.DRAFT_LIMIT', 64), patch(
                'gui.source_crop.render_proposal', side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            draft = ExportCrop(60, 50, 180, 130)
            dialog.controls.set_crop(draft)
            until(started.is_set)
            dialog.mode.setCurrentIndex(1)
            until(lambda: dialog.thread is None)
            self.assertTrue(cancelled.is_set())
            dialog.controls.set_crop(ExportCrop(75, 50, 180, 130))
            self.assertFalse(dialog.timer.isActive())
            self.assertIsNone(dialog.controls.filtered)
            dialog.controls.set_crop(draft)
            dialog.mode.setCurrentIndex(0)
            self.assertEqual(dialog.controls.filtered[1][0,0], 1)
            until(lambda: dialog.thread is None and not dialog.timer.isActive())
            self.assertEqual(calls, [64, 1500, 1500])
            self.assertEqual(dialog.controls.filtered[1][0,0], 3)
            dialog.mode.setCurrentIndex(1)
            dialog.mode.setCurrentIndex(0)
            self.assertFalse(dialog.timer.isActive())
            self.assertEqual(dialog.controls.filtered[1][0,0], 3)
            dialog.reject()

    def test_stale_jobs_and_failed_preparation_leave_source_untouched(self):
        w = self.window()
        self.load_crop(w)
        before = capture_settings(w)
        source = w.full_raw_image
        w.filtered_reference = np.zeros(self.crop.shape, np.uint8)
        started = Event()
        def render(original, crop, job, cancel):
            if crop.x == 40:
                started.set()
                cancel.wait(5)
            return np.full(crop.shape,crop.x,np.uint8)
        with patch('gui.source_crop.render_proposal',side_effect=render):
            w.edit_source_crop()
            dialog = w._source_dialog
            dialog.controls.set_crop(ExportCrop(40,20,280,210))
            until(started.is_set)
            dialog.controls.set_crop(ExportCrop(55,20,240,200))
            until(lambda: dialog.thread is None and not dialog.timer.isActive())
            self.assertTrue((dialog.latest[1] == 55).all())
            with patch('gui.app.prepare_edit', side_effect=ValueError('No usable pixels')):
                dialog.accept()
                wait_for_gui(w)
        self.assertIn('No usable pixels', w.status_label.text())
        self.assertIs(w.full_raw_image,source)
        self.assertEqual(capture_settings(w),before)
