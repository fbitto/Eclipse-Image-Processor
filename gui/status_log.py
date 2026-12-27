"""Bounded, session-only processing log."""
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QThreadPool, Signal, Slot
from PySide6.QtGui import QColor, QFontDatabase, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog,
                               QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout)

from config import APP_VERSION
from core.diagnostics import startup
from .components import InWindowTooltips

COLORS = {
    'INFO': '#D4D4D4', 'SYSTEM': '#D4D4D4', 'IMAGE': '#D4D4D4',
    'SCHEDULER': '#F2A9DC',
    'PROCESS': '#69B7FF', 'FILTER': '#69B7FF', 'EXPORT': '#69B7FF',
    'SUCCESS': '#73D99B', 'TIMING': '#4DD9D9', 'CPU': '#4DD9D9',
    'MEMORY': '#C5A3FF', 'DISK': '#65D6BC', 'WARNING': '#FFD166',
    'ERROR': '#FF7373', 'CANCEL': '#FFAB70',
}


class StatusLog(QDialog):
    incoming = Signal(object, str, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Status Log')
        self.in_window_tooltips = InWindowTooltips(self)
        self.resize(1000, 600)
        self.view = QPlainTextEdit()
        self.view.setObjectName('diagnosticLog')
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(10000)
        self.view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.view.setAccessibleName('Diagnostic messages')
        self.view.setToolTip('Select lines to copy individual entries. Long jobs report resource use every 15 seconds. The session keeps up to 10,000 lines.')
        self.view.viewport().setToolTip(self.view.toolTip())
        layout = QVBoxLayout(self)
        layout.addWidget(self.view)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.follow = QCheckBox('Auto-scroll')
        self.follow.setToolTip('Keep the newest entry visible. Scroll up to pause following and return to the bottom to resume.')
        self.follow.setChecked(True)
        self.follow.toggled.connect(self._follow)
        controls.addWidget(self.follow)
        controls.addStretch()
        for text, action, tip in [
            ('Copy All', self.copy_all, 'Copy every retained entry as plain text, including any file paths and error details.'),
            ('Save Log…', self.save, 'Save the current entries as a UTF-8 text file. Unsaved entries disappear when you quit EIP.'),
            ('Clear', self.clear, 'Discard the entries shown here. Previously saved log files stay unchanged.'),
        ]:
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(action)
            controls.addWidget(button)
        self.pending = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.flush)
        self.incoming.connect(self.enqueue, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(lambda: startup(self.incoming.emit, APP_VERSION))

    @Slot(object, str, str)
    def enqueue(self, when, category, message):
        self.pending.append((when, category, message))
        if not self.timer.isActive():
            self.timer.start(40)

    def status(self, message):
        lower = message.lower()
        category = 'INFO'
        for words, label in [(('failed', 'error', 'invalid'), 'ERROR'),
                             (('cancel', 'obsolete'), 'CANCEL'),
                             (('warning', 'unavailable'), 'WARNING'),
                             (('ready', 'complete', 'saved'), 'SUCCESS'),
                             (('processing', 'preparing', 'exporting'), 'PROCESS')]:
            if any(word in lower for word in words):
                category = label
                break
        self.enqueue(datetime.now(), category, message)
        self.flush()

    def flush(self):
        if not self.pending:
            return
        self.timer.stop()
        bar = self.view.verticalScrollBar()
        position = bar.value()
        follow = self.follow.isChecked() and position == bar.maximum()
        cursor = QTextCursor(self.view.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.beginEditBlock()
        for when, category, message in self.pending:
            if not self.view.document().isEmpty():
                cursor.insertBlock()
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(COLORS.get(category, COLORS['INFO'])))
            prefix = f'[{when:%H:%M:%S}] '
            if message.startswith('Status:'):
                cursor.insertText(f'{prefix}{message} [{category}]', fmt)
            else:
                cursor.insertText(f'{prefix}[{category}] {message}', fmt)
        cursor.endEditBlock()
        self.pending.clear()
        bar.setValue(bar.maximum() if follow else position)

    def _follow(self, checked):
        if checked:
            bar = self.view.verticalScrollBar()
            bar.setValue(bar.maximum())

    def clear(self):
        self.pending.clear()
        self.view.clear()

    def copy_all(self):
        self.flush()
        QApplication.clipboard().setText(self.view.toPlainText())

    def save(self):
        path, _ = QFileDialog.getSaveFileName(
            self, 'Save Log', datetime.now().strftime('EIP_Log_%Y-%m-%d_%H%M%S.txt'),
            'Text files (*.txt)')
        if not path:
            return
        self.flush()
        content = self.view.toPlainText()

        def write():
            try:
                Path(path).write_text(content, encoding='utf-8')
                self.incoming.emit(datetime.now(), 'SUCCESS', f'Log saved to {path}')
            except OSError as error:
                self.incoming.emit(datetime.now(), 'ERROR', f'Cannot save log: {error}')

        QThreadPool.globalInstance().start(write)
