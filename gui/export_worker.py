"""File export has no widgets and reports completion through QThread.finished."""
import traceback
import numpy as np
from threading import Event
from PySide6.QtCore import QThread, Signal
from core.export import export_images
from core.cancellation import ProcessingCancelled, cancellation_scope, check_cancelled


class ExportThread(QThread):
    progress = Signal(int,str)

    def __init__(self, request, parent=None, *, snapshot_engine=None):
        super().__init__(parent)
        self.request = request
        self.snapshot_engine = snapshot_engine
        self.message = None
        self.error = None
        self.cancelled = False
        self.publishing = False
        self._cancel_event = Event()

    def cancel(self):
        if self.publishing:return False
        self._cancel_event.set()
        return True

    def report_progress(self,value,label):
        if label == 'Publishing export':self.publishing=True
        self.progress.emit(value,label)

    def run(self):
        try:
            with cancellation_scope(self._cancel_event,check_at_exit=False):
                if self.snapshot_engine is not None:
                    original = self.request['source']
                    copied = self.snapshot_engine.copy_for_export(original)
                    check_cancelled()
                    params = dict(self.request['parameters'], valid_mask=np.isfinite(copied))
                    cache = self.snapshot_engine.snapshot(original, copied)
                    self.request.update(source=copied, parameters=params, layer_cache=cache)
                    check_cancelled()
                self.message = export_images(**self.request,progress=self.report_progress)
        except ProcessingCancelled:
            self.cancelled=True
            self.message='Status: Export cancelled'
        except Exception as error:
            self.error = str(error)
            traceback.print_exc()
