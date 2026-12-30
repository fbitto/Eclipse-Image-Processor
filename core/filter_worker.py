"""Qt job control for the independent numerical filter API."""
from threading import Event

from core.diagnostics import diagnostic_job
import numpy as np
from PySide6.QtCore import QObject, Signal, Slot

from .cancellation import ProcessingCancelled, cancellation_scope
from .filters import NumericalFilters
from .progress import stage_progress


class FilterWorker(QObject, NumericalFilters):
    """Run a numerical job under a cancellable Qt worker lifecycle."""

    diagnostic = Signal(object, str, str)
    progress = Signal(int, str)
    finished = Signal(np.ndarray)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cancel_event = Event()

    def prepare_job(self):
        """Called before dispatch, never reset a token from inside a running job."""
        self._cancel_event = Event()

    def cancel(self):
        """Thread-safe direct request; a queued Qt slot cannot interrupt a busy slot."""
        self._cancel_event.set()

    @Slot(np.ndarray, dict)
    def process_pipeline(self, raw_image: np.ndarray, params: dict):
        """Always report completion or failure so the GUI can accept new work."""
        try:
            if raw_image is None:
                raise ValueError("No image supplied")
            with (diagnostic_job(self.diagnostic.emit, "Preview"), cancellation_scope(self._cancel_event),
                  stage_progress(self.progress.emit, 0, 100, filters=True, remaining=1)):
                result = self._process_pipeline(raw_image, params)
            self.finished.emit(result)
        except ProcessingCancelled:
            print('[PREVIEW] Cancelled obsolete calculation')
            self.cancelled.emit()
        except Exception as error:
            import traceback
            traceback.print_exc()
            self.failed.emit(str(error))

    def _process_pipeline(self, raw_image: np.ndarray, params: dict):
        from .pipeline import execute_pipeline
        return execute_pipeline(self, raw_image, params)
