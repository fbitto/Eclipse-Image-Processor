"""Diagnostic events, worker lifetimes and plain-text log rendering."""
from datetime import datetime
import os
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from core.cancellation import ProcessingCancelled
from core.diagnostics import diagnostic_job, filter_memory, log, progress
from core.export import export_images
from core.memory import MemoryBudget
from gui.status_log import StatusLog, COLORS


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.events = []

    def record(self, when, category, text):
        self.events.append((category, text))

    def test_long_job_samples_and_stops(self):
        sampled = Event()

        def collect(when, category, text):
            self.record(when, category, text)
            if 'levels 4/9' in text:
                sampled.set()

        with patch('core.diagnostics.SAMPLE_SECONDS', .02), diagnostic_job(collect, 'Preview'):
            progress(4, 9, 'NAFE levels')
            self.assertTrue(sampled.wait(3))
        count = len(self.events)
        log('INFO', 'outside scope')
        self.assertEqual(len(self.events), count)
        self.assertTrue({'CPU', 'MEMORY', 'SUCCESS', 'TIMING'} <= {k for k, _ in self.events})

    def test_short_peak_is_captured_without_periodic_log_messages(self):
        sampled = Event()
        def rss():
            from types import SimpleNamespace
            high = not sampled.is_set() and active.is_set()
            if high:
                sampled.set()
            return SimpleNamespace(rss=(9 if high else 1)*2**20)

        active = Event()
        with patch('core.diagnostics.psutil.Process') as process:
            process.return_value.memory_info.side_effect = rss
            with diagnostic_job(self.record, 'Preview'), filter_memory('RHEF'):
                active.set()
                self.assertTrue(sampled.wait(3))
        self.assertTrue(any('RHEF' in text and '9.00 MiB' in text for _, text in self.events))
        self.assertEqual(sum('EIP RSS ' in text and 'System used' in text for _, text in self.events), 2)

    def test_low_memory_traceback_and_cancel(self):
        with self.assertRaises(MemoryError), diagnostic_job(self.record, 'Export'):
            with MemoryBudget(32).reserve('NAFE', 64):
                self.fail()
        messages = '\n'.join(text for _, text in self.events)
        for word in ('Traceback', 'MemoryError', 'Requested', 'Reserved', 'Remaining', 'NAFE'):
            self.assertIn(word, messages)
        self.events.clear()
        with self.assertRaises(ProcessingCancelled), diagnostic_job(self.record, 'Preview'):
            raise ProcessingCancelled()
        categories = {key for key, _ in self.events}
        self.assertIn('CANCEL', categories)
        self.assertFalse(categories & {'SUCCESS', 'ERROR'})

    def test_export_timings_disk_and_filter_details(self):
        source = np.arange(1024, dtype=np.float32).reshape(32, 32)
        params = dict(sx=16, sy=16, sr=4, nafe_enabled=True, nafe_sigma=150., nafe_window=9)
        with tempfile.TemporaryDirectory() as tmp, diagnostic_job(self.record, 'Export'):
            export_images(source, params, {}, str(Path(tmp)/'out.tif'), 'original.tif',
                          export_layers=True, layers_format='psb')
        messages = '\n'.join(text for _, text in self.events)
        for word in ('Padded FFT', 'NAFE started', 'encoding', 'PSB: VERIFY', 'Total published',
                     'Writing TIFF took', 'Writing JPEG took', 'out_PS_layers.psb', 'Free'):
            self.assertIn(word, messages)

    def test_unavailable_metrics_and_broken_listener_are_isolated(self):
        with patch('core.diagnostics.psutil.Process', side_effect=OSError()), \
                diagnostic_job(self.record, 'Preview'):
            log('INFO', 'Still running')
        self.assertIn('SUCCESS', {key for key, _ in self.events})
        with diagnostic_job(lambda *args: 1/0, 'Preview'):
            log('INFO', 'Still running')


class LogDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_colors_scrolling_copy_save_and_clear(self):
        dialog = StatusLog(None)
        self.addCleanup(dialog.close)
        dialog.show()
        QThreadPool.globalInstance().waitForDone()
        self.app.processEvents()
        dialog.clear()
        for category in COLORS:
            dialog.enqueue(datetime.now(), category, 'Test × 2')
        dialog.flush()
        block = dialog.view.document().begin()
        for category, color in COLORS.items():
            self.assertIn(category, block.text())
            self.assertEqual(block.begin().fragment().charFormat().foreground().color().name(), color.lower())
            block = block.next()
        dialog.copy_all()
        expected = dialog.view.toPlainText()
        self.assertEqual(self.app.clipboard().text(), expected)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'test.txt'
            with patch('gui.status_log.QFileDialog.getSaveFileName', return_value=(str(out), '')):
                dialog.save()
            QThreadPool.globalInstance().waitForDone()
            self.assertEqual(out.read_text(encoding='utf-8'), expected)
        for i in range(120):
            dialog.enqueue(datetime.now(), 'INFO', str(i))
        dialog.flush()
        bar = dialog.view.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        self.assertEqual(bar.value(), bar.maximum())
        bar.setValue(5)
        dialog.status('Status: Preview ready')
        self.assertEqual(bar.value(), 5)
        dialog.clear()
        self.assertEqual(dialog.view.toPlainText(), '')
