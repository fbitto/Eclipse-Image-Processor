"""Preview and export feedback in the fixed viewer header, independent of sidebar scrolling."""
from PySide6.QtCore import QElapsedTimer, QTimer, Qt
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)


class JobProgress(QWidget):
    def __init__(self, job):
        super().__init__()
        self.job = job
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 3, 0, 3)
        details = QVBoxLayout()
        details.setSpacing(4)
        details.setContentsMargins(0, 0, 0, 0)
        row.addLayout(details, 1)
        heading = QHBoxLayout()
        details.addLayout(heading)
        self.stage = QLabel()
        self.stage.setTextFormat(Qt.TextFormat.PlainText)
        self.stage.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.stage.setToolTip(f'Current {job} task. Open Log for detailed timings and resource use.')
        heading.addWidget(self.stage, 1)
        self.summary = QLabel()
        self.summary.setToolTip('Each filter and the final render count as one step. The clock shows elapsed time.'
                                if job == 'preview' else 'Completed export steps and elapsed time. One step can take longer than another.')
        heading.addWidget(self.summary)
        self.bar = QProgressBar()
        self.bar.setObjectName('jobProgress')
        self.bar.setAccessibleName(f'{job.capitalize()} progress')
        self.bar.setToolTip(f'Track completed {job} steps. The percentage can hold steady during a long calculation.')
        # Native styles can suppress progress text. Keep the labels above the bar.
        self.bar.setTextVisible(False)
        details.addWidget(self.bar)
        self.cancel = QPushButton(f'Cancel {job}')
        self.cancel.setToolTip('Stop calculating preview filters at the next safe point.' if job == 'preview' else
                               'Stop the export at the next safe point. A temporary write may finish first. Cancellation ends when EIP starts publishing the files.')
        self.cancel.hide()
        row.addWidget(self.cancel)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._refresh_time)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.setTimerType(Qt.TimerType.PreciseTimer)
        self.delay.setInterval(3000)
        self.delay.timeout.connect(self._refresh_time)
        self.cancelling = False

    def begin(self, label, *, cancellable):
        self.cancelling = False
        self.cancel.setEnabled(cancellable)
        self.cancel.setVisible(cancellable)
        self.clock.start()
        self.timer.start()
        self.delay.start()
        self.advance(0, label)

    def advance(self, value, label):
        if self.cancelling:
            return  # Ignore queued reports from work winding down.
        if label == 'Publishing export':
            self.cancel.setEnabled(False)
        self.bar.setRange(0, 100 if value else 0)
        self.bar.setValue(value)
        self.bar.setFormat(label + ' — %p%')
        self.stage.setText(label)
        self._refresh_time()

    def _refresh_time(self):
        minutes, seconds = divmod(self.clock.elapsed() // 1000, 60)
        percent = f'{self.bar.value()}%   ·   ' if self.bar.maximum() else ''
        self.summary.setText(f'{percent}{minutes:02d}:{seconds:02d}')

    def request_cancel(self):
        self.cancelling = True
        self.cancel.setEnabled(False)
        self.stage.setText(f'Cancelling {self.job}…')
        self.bar.setFormat(f'Cancelling {self.job} — %p%')

    def finish(self, result):
        self.delay.stop()
        self.timer.stop()
        self.cancel.hide()
        self.bar.setRange(0, 100)
        if result == 'Export complete':
            self.bar.setValue(100)
        self.bar.setFormat(result)
        self.stage.setText(result)
        self._refresh_time()
