"""Export runs away from Qt's GUI thread and always restores its controls."""
from gui_wait import close_window

import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest, QSignalSpy
from PySide6.QtCore import QTimer
from gui.app import EclipseProcessorApp


class ExportWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_export_cancel_is_cooperative_and_not_reported_as_failure(self):
        from gui.export_worker import ExportThread
        from core.cancellation import check_cancelled
        started=Event();release=Event()
        def export(**kwargs):
            started.set();release.wait(3);check_cancelled()
        thread=ExportThread({})
        try:
            with patch('gui.export_worker.export_images',side_effect=export):
                thread.start();self.assertTrue(started.wait(3))
                self.assertTrue(thread.cancel());release.set()
                self.assertTrue(thread.wait(3000))
            self.assertTrue(thread.cancelled)
            self.assertIsNone(thread.error)
            self.assertIn('Export cancelled',thread.message)
            self.assertFalse(thread.publishing)
        finally:release.set();thread.wait(3000)

    def test_cancel_is_refused_after_publication_begins(self):
        from gui.export_worker import ExportThread
        thread=ExportThread({})
        thread.report_progress(90,'Publishing export')
        self.assertFalse(thread.cancel())
        self.assertFalse(thread._cancel_event.is_set())

    def test_missing_attribute_reports_full_console_traceback(self):
        import io
        from contextlib import redirect_stderr
        from gui.export_worker import ExportThread
        thread=ExportThread({})
        output=io.StringIO()
        with patch('gui.export_worker.export_images',side_effect=AttributeError("'LayerEngine' object has no attribute 'prepare'")):
            with redirect_stderr(output):
                thread.run()
        self.assertIn("has no attribute 'prepare'",thread.error)
        self.assertIn('Traceback (most recent call last)',output.getvalue())
        self.assertIn("has no attribute 'prepare'",output.getvalue())

    def test_source_destination_is_rejected_and_pending_preview_resumes(self):
        w = EclipseProcessorApp()
        w.auto_calculate = False
        image = np.ones((8, 10), np.float32)
        w.full_raw_image = image
        w.raw_image = image.copy()
        w.preview_image = image.copy()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp)/'source.tif'
                source.write_bytes(b'original')
                w.source_path = str(source)
                w.recalculation_timer.start(10000)
                with patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(source), '')), \
                     patch('gui.app.QMessageBox.question') as question, \
                     patch('gui.app.ExportThread') as worker, \
                     patch.object(w, 'dispatch_pipeline_request_if_auto') as resume:
                    w.export_image_action()
                    worker.assert_not_called()
                    question.assert_not_called()
                    resume.assert_called_once()
                    self.assertIn('original image', w.status_label.text())
                    self.assertEqual(source.read_bytes(), b'original')
        finally:
            close_window(w)

    def test_gui_companion_collisions_choose_a_common_stem_without_overwriting(self):
        w=EclipseProcessorApp();w.auto_calculate=False;w.chk_export_layers.setChecked(False)
        image=np.ones((8,10),np.float32)
        w.full_raw_image=w.raw_image=w.preview_image=image
        try:
            with tempfile.TemporaryDirectory() as tmp:
                target=Path(tmp)/'new.tif';jpeg=Path(tmp)/'new_preview.jpg'
                jpeg.write_bytes(b'old preview')
                with patch('gui.app.QFileDialog.getSaveFileName',return_value=(str(target),'')), \
                     patch('gui.app.QMessageBox.question') as question,patch('gui.app.ExportThread') as worker:
                    w.export_image_action()
                    question.assert_not_called()
                    self.assertEqual(worker.call_args.args[0]['file_path'],str(Path(tmp)/'new_2.tif'))
                    self.assertTrue(worker.call_args.args[0]['export_linear'])
                    self.assertEqual(jpeg.read_bytes(),b'old preview')
        finally:
            w._export_thread=None
            close_window(w)

    def test_layered_collision_selects_one_new_bundle_stem_before_worker(self):
        w=EclipseProcessorApp();w.auto_calculate=False
        image=np.ones((8,10),np.float32)
        w.full_raw_image=w.raw_image=w.preview_image=image
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);target=root/'new.tif';jpeg=root/'new_preview.jpg'
                jpeg.write_bytes(b'old preview')
                with patch('gui.app.QFileDialog.getSaveFileName',return_value=(str(target),'')),patch('gui.app.QMessageBox.question') as question,patch('gui.app.ExportThread') as worker:
                    w.export_image_action()
                    question.assert_not_called()
                    self.assertEqual(worker.call_args.args[0]['file_path'],str(root/'new_2.tif'))
                    worker.return_value.start.assert_called_once()
                self.assertEqual(jpeg.read_bytes(),b'old preview')
        finally:
            w._export_thread=None
            close_window(w)

    def test_editable_layer_export_uses_format_keys(self):
        w = EclipseProcessorApp()
        self.addCleanup(close_window, w)
        w.auto_calculate = False
        w.full_raw_image = w.raw_image = w.preview_image = np.ones((32, 40), np.float32)
        with tempfile.TemporaryDirectory() as tmp, \
                patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(Path(tmp)/'out.tif'), '')), \
                patch('gui.export_worker.export_images', return_value='Exported') as export:
            for index, key in enumerate(('psb', 'tiff')):
                w.combo_layers_format.setCurrentIndex(index)
                w.export_image_action()
                thread = w._export_thread
                self.assertTrue(thread.wait(3000))
                self.app.processEvents()
                self.assertIsNone(thread.error)
                self.assertTrue(export.call_args.kwargs['export_layers'])
                self.assertEqual(export.call_args.kwargs['layers_format'], key)

    def test_snapshot_copy_is_off_thread_and_keeps_the_captured_source(self):
        from core.layer_engine import LayerEngine
        from gui.export_worker import ExportThread
        from threading import get_ident
        source = np.ones((32, 48), np.float32)
        source[0, 0] = np.nan
        engine = LayerEngine()
        original = engine.copy_for_export
        entered, release = Event(), Event()
        callers = []
        def delayed(image):
            callers.append(get_ident())
            entered.set()
            if not release.wait(3):
                raise TimeoutError('snapshot timed out')
            return original(image)
        thread = ExportThread(dict(source=source, parameters=dict(sx=20)), snapshot_engine=engine)
        with patch.object(engine, 'copy_for_export', side_effect=delayed), \
             patch('gui.export_worker.export_images') as export:
            try:
                thread.start()
                self.assertTrue(entered.wait(2))
                ticks = []
                QTimer.singleShot(0, lambda: ticks.append(True))
                QTest.qWait(20)
                self.assertEqual(ticks, [True])
            finally:
                release.set()
                self.assertTrue(thread.wait(3000))
            self.assertIsNone(thread.error)
            self.assertNotEqual(callers, [get_ident()])
            saved = export.call_args.kwargs
            self.assertFalse(np.shares_memory(saved['source'], source))
            np.testing.assert_array_equal(saved['source'], source)
            np.testing.assert_array_equal(saved['parameters']['valid_mask'], np.isfinite(source))

    def test_snapshot_worker_keeps_event_loop_running_and_handles_failure(self):
        for fail in (False, True):
            w = EclipseProcessorApp()
            w.auto_calculate = False
            a = np.ones((32, 40), np.float32)
            w.full_raw_image = a
            w.raw_image = a.copy()
            w.preview_image = a.copy()
            w.txt_x.setText('20'); w.txt_y.setText('16'); w.txt_r.setText('4')
            entered, release = Event(), Event()
            captured = []
            def export(**request):
                captured.append(request)
                request["progress"](35,"Calculating filters")
                entered.set()
                if not release.wait(3):
                    raise AssertionError('Test did not release export')
                if fail:
                    raise OSError('simulated write failure')
                return 'Status: Exported test.tiff + preview'
            try:
                w.resize(1250, 690)
                w.show()
                self.app.processEvents()
                with tempfile.TemporaryDirectory() as tmp, \
                     patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(Path(tmp)/'test.tiff'), '')), \
                     patch('gui.export_worker.export_images', side_effect=export):
                    w.export_panel.delay.setInterval(20)
                    w.export_image_action()
                    self.assertFalse(w.export_progress.isVisible())
                    self.assertTrue(w.image_label._spinner_timer.isActive())
                    self.assertTrue(w.export_panel.timer.isActive())
                    self.assertTrue(entered.wait(3))
                    self.assertFalse(w.control_sidebar.isEnabled())
                    ticks = []
                    QTimer.singleShot(0, lambda: ticks.append('responsive'))
                    self.assertTrue(QSignalSpy(w.export_panel.delay.timeout).wait(500))
                    self.assertFalse(w.image_label._spinner_timer.isActive())
                    self.assertTrue(w.export_progress.isVisible())
                    self.assertEqual(ticks, ['responsive'])
                    self.assertEqual(w.export_progress.value(),35)
                    self.assertIn('Calculating filters',w.export_progress.format())
                    self.assertFalse(w.export_progress.visibleRegion().isEmpty())
                    self.assertTrue(w.export_progress.isEnabled())
                    self.assertFalse(w.control_sidebar.isAncestorOf(w.export_progress))
                    self.assertEqual(w.export_panel.stage.text(), 'Calculating filters')
                    self.assertIn('35%', w.export_panel.summary.text())
                    self.assertTrue(w.btn_cancel_export.isEnabled())
                    # Work owns a source copy and a captured recipe.
                    a[:] = 9
                    np.testing.assert_array_equal(captured[0]['source'], 1)
                    self.assertEqual(captured[0]['parameters']['sx'], 20)
                    self.assertTrue(captured[0].get('export_linear', False))
                    self.assertEqual(captured[0]['layers_format'],'psb')
                    self.assertFalse(hasattr(w, 'chk_export_linear'))
                    release.set()
                    self.assertTrue(w._export_thread.wait(3000))
                    self.app.processEvents()
                    self.assertIsNone(w._export_thread)
                    self.assertEqual(w.export_progress.format(),'Export failed' if fail else 'Export complete')
                    self.assertFalse(w.export_progress.isVisible())
                    self.assertFalse(w.export_panel.timer.isActive())
                    self.assertTrue(w.zoom_toolbar.isVisible())
                    self.assertTrue(w.control_sidebar.isEnabled())
                    self.assertIn('simulated write failure' if fail else 'Exported test.tiff', w.status_label.text())
                    self.assertIn('simulated write failure' if fail else 'Exported test.tiff', w.status_label.toolTip())
            finally:
                release.set()
                close_window(w)

    def test_progress_during_snapshot_and_cancellation(self):
        from core.layer_engine import LayerEngine
        w = EclipseProcessorApp()
        w.auto_calculate = False
        w.full_raw_image = w.raw_image = w.preview_image = np.ones((32, 40), np.float32)
        entered, release = Event(), Event()

        def delayed_copy(source):
            entered.set()
            release.wait(5)
            return source.copy()

        try:
            w.show()
            with tempfile.TemporaryDirectory() as tmp, \
                    patch('gui.app.QFileDialog.getSaveFileName', return_value=(str(Path(tmp)/'test.tif'), '')), \
                    patch.object(LayerEngine, 'copy_for_export', side_effect=delayed_copy):
                w.export_panel.delay.setInterval(20)
                w.export_image_action()
                self.assertTrue(entered.wait(3))
                self.assertTrue(QSignalSpy(w.export_panel.delay.timeout).wait(500))
                self.assertTrue(w.export_panel.isVisible())
                self.assertEqual(w.export_progress.maximum(), 0)
                self.assertIn('Preparing', w.export_panel.stage.text())
                w.btn_cancel_export.click()
                w._export_thread.report_progress(10, 'Calculating filters')
                self.app.processEvents()
                self.assertIn('Cancelling', w.export_panel.stage.text())
                self.assertFalse(w.btn_cancel_export.isEnabled())
                release.set()
                self.assertTrue(w._export_thread.wait(3000))
                self.app.processEvents()
                self.assertEqual(w.export_progress.format(), 'Export cancelled')
                self.assertFalse(w.export_panel.isVisible())
                self.assertTrue(w.zoom_toolbar.isVisible())
        finally:
            release.set()
            close_window(w)

    def test_preparation_indicator_clears_on_background_failure(self):
        w = EclipseProcessorApp()
        w.auto_calculate = False
        w.full_raw_image = w.raw_image = w.preview_image = np.ones((32, 40), np.float32)
        w.txt_r.setText('4')
        w.background.dirty = True
        try:
            w.show()
            # A queued preview can legitimately restart the shared spinner after export fails.
            w.presentation_timer.stop()
            with patch('gui.background_controls.equalize_background', side_effect=ValueError('bad fit')), \
                    patch('gui.app.QFileDialog.getSaveFileName') as save:
                w.export_image_action()
                self.assertEqual(w.export_panel.delay.interval(), 3000)
                self.assertTrue(w.image_label._spinner_timer.isActive())
                self.assertFalse(w.export_progress.isVisible())
                self.assertFalse(w.btn_cancel_export.isVisible())
                self.assertTrue(w.background.thread.wait(3000))
                self.app.processEvents()
                self.assertFalse(w.export_panel.timer.isActive())
                self.assertFalse(w.export_panel.delay.isActive())
                self.assertFalse(w.image_label._spinner_timer.isActive())
                self.assertFalse(w.export_panel.isVisible())
                self.assertTrue(w.zoom_toolbar.isVisible())
                self.assertIn('bad fit', w.status_label.text())
                save.assert_not_called()
        finally:
            close_window(w)
