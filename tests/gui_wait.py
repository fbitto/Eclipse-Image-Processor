"""Let queued GUI task completions run before inspecting the displayed result."""
import time
from PySide6.QtTest import QTest


def wait_for_gui(window, timeout=10000):
    deadline = time.monotonic() + timeout/1000
    while (getattr(window, '_source_dialog', None) is not None or
           getattr(window, '_load_thread', None) is not None or
           getattr(window, '_geometry_thread', None) is not None or
           getattr(window, '_half_thread', None) is not None or
           getattr(getattr(window,'background',None),'thread',None) is not None or
           getattr(window, '_presentation_thread', None) is not None or
           getattr(window, '_presentation_request', None) is not None):
        dialog = getattr(window, '_source_dialog', None)
        if dialog is not None and dialog.current is None:
            dialog.use_full()
        if time.monotonic() > deadline:
            raise AssertionError('GUI background task did not finish')
        QTest.qWait(10)
        # Qt's wait can retain the GIL; let Python task threads make progress too.
        time.sleep(.001)


def close_window(window):
    window.close()
    if hasattr(window, 'persistent_thread'):
        wait_for_gui(window)
        deadline = time.monotonic() + 10
        while window.persistent_thread.isRunning() or getattr(window, '_export_thread', None) is not None:
            if time.monotonic() > deadline:
                raise AssertionError('Window did not finish closing')
            QTest.qWait(10)
        QTest.qWait(1)


def check_inspector_tooltips(test, dialog):
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QWidget

    tips = dialog.in_window_tooltips
    for control in dialog.findChildren(QWidget):
        if isinstance(control, (QAbstractButton, QComboBox)):
            test.assertTrue(control.toolTip().strip(), control.accessibleName() or repr(control))
        if control.toolTip() and control.isVisible():
            tips.show_text(control, control.rect().center())
            test.assertTrue(dialog.rect().contains(tips.panel.geometry()), control.toolTip())
            test.assertGreaterEqual(tips.label.height(), tips.label.heightForWidth(tips.label.width()))
    tips.panel.hide()
