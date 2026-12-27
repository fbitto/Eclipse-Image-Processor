"""Expert NXT controls and a native, display-only signed difference viewer."""
from threading import Event

import numpy as np
from PySide6.QtCore import Qt, QSignalBlocker, QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QFileDialog, QCheckBox, QDialog, QLabel, QPushButton, QProgressDialog,
                               QScrollArea, QVBoxLayout, QWidget)

from .components import CollapsibleSection, InWindowTooltips
from .factories import create_slider_float


def build_nxt(w, layout):
    w.sec_nxt = CollapsibleSection('NOISEXTERMINATOR · EXPERIMENTAL',
                                   has_checkbox=False, is_expanded=False)
    w.sec_nxt.toggle_btn.setToolTip('Run local NoiseXTerminator on linear RGB before filtering, on the enhanced image afterward, or at both stages. Inspect removed signal for lost detail.')
    panel = w.sec_nxt.content_layout
    w.nxt_test_thread = None
    w.nxt_post_cache = None
    w.nxt_status = QLabel()
    w.nxt_status.setToolTip('Check which local RC-Astro executable EIP will run and whether the installation test passed.')
    w.nxt_status.setWordWrap(True)
    w.nxt_status.setTextFormat(Qt.TextFormat.PlainText)
    panel.addWidget(w.nxt_status)
    for title, action in [('Browse…', browse), ('Test installation', test_cli)]:
        button = QPushButton(title)
        button.setToolTip('Locate the standalone RC-Astro executable on this computer.' if action is browse
                          else 'Run NXT 3.1 on a synthetic gradient to check the license, device and model without processing your image.')
        button.clicked.connect(lambda checked=False, fn=action: fn(w))
        panel.addWidget(button)
    show_path(w)
    w.nxt_warning = QLabel('Two passes can remove faint coronal structure. Inspect both differences.')
    w.nxt_warning.setToolTip('Check the removed signal for each pass. Two passes can erase faint coronal rays.')
    w.nxt_warning.setWordWrap(True)
    w.nxt_warning.hide()
    panel.addWidget(w.nxt_warning)
    for suffix, title in [('', 'Preprocessing · linear RGB'), ('_post', 'Postprocessing · enhanced RGB')]:
        check = QCheckBox(title)
        check.setToolTip('Denoise the enhanced RGB composition before the final color adjustments. Inspect the result separately from preprocessing.' if suffix
                         else 'Denoise full-resolution linear RGB after background correction. Filters receive the denoised image.')
        setattr(w, 'chk_nxt'+suffix, check)
        panel.addWidget(check)
        callback = post_changed if suffix else invalidate
        check.toggled.connect(lambda checked, fn=callback: fn(w))
        for name in ('Intensity', 'Colour'):
            slider, _ = create_slider_float(name, 0, 100, 50, 100., panel,
                tooltip=('Reduce brightness noise. Check for lost fine structure.' if name == 'Intensity' else
                         'Reduce color noise. Check for lost color in faint structures.') +
                        ' Set both strengths to zero to skip this pass.')
            setattr(w, 'sl_nxt'+suffix+'_'+name.lower(), slider)
            slider.valueChanged.connect(lambda value, fn=callback, box=check: fn(w) if box.isChecked() else None)
        diff = QPushButton('Inspect removed signal')
        setattr(w, 'btn_nxt'+suffix+'_diff', diff)
        panel.addWidget(diff)
        diff.setToolTip('Inspect what this pass removed. Gray means unchanged or excluded. Look for lost streamers before increasing the strength.')
        diff.setEnabled(False)
        diff.clicked.connect(lambda checked=False, post=bool(suffix): inspect(w, post))
    layout.addWidget(w.sec_nxt)


def show_path(w):
    from core.nxt import executable
    try:
        w.nxt_status.setText(executable())
    except ValueError as error:
        w.nxt_status.setText(str(error))


def browse(w):
    import os
    if os.environ.get('EIP_RC_ASTRO'):
        w.nxt_status.setText('EIP_RC_ASTRO overrides the local selection. Unset it to browse.')
        return
    path, _ = QFileDialog.getOpenFileName(w, 'Select RC-Astro CLI', '',
        'RC-Astro (rc-astro.exe)' if os.name == 'nt' else 'RC-Astro (rc-astro)')
    if path:
        QSettings('Eclipse Image Processor', 'NXT').setValue('executable', path)
        show_path(w)
        w.nxt_post_cache = None
        if w.chk_nxt.isChecked():
            invalidate(w)
        elif w.chk_nxt_post.isChecked():
            post_changed(w)


def test_cli(w):
    from .background_tasks import TaskThread
    from core.nxt import test_installation
    if w.nxt_test_thread is not None:
        return
    cancel = Event()
    dialog = progress(w, cancel, 'Testing NXT 3.1 on a synthetic gradient…')
    thread = w.nxt_test_thread = TaskThread(test_installation, cancel, parent=w)

    def finished():
        dialog.reset()
        dialog.deleteLater()
        w.nxt_status.setText(thread.error or thread.result)
        w.nxt_test_thread = None
        thread.deleteLater()
        if w._closing:
            w.close()

    thread.finished.connect(finished)
    thread.start()


def update_visibility(w):
    pre, post = w.chk_nxt.isChecked(), w.chk_nxt_post.isChecked()
    w.nxt_warning.setVisible(pre and post)
    w.sec_nxt.setVisible(pre or post or w.ui_level.currentData() == 'expert')


def post_changed(w):
    if getattr(w, '_restoring_settings', False):
        return
    update_visibility(w)
    w.btn_nxt_post_diff.setEnabled(False)
    w.nxt_post_cache = None
    if w.full_raw_image is not None:
        w.dispatch_pipeline_request_if_auto()


def invalidate(w):
    if getattr(w, '_restoring_settings', False):
        return
    update_visibility(w)
    w.btn_nxt_diff.setEnabled(False)
    if w.full_raw_image is not None:
        w.background.dirty = True
        w.dispatch_pipeline_request_if_auto()


def reset(w):
    for check in (w.chk_nxt, w.chk_nxt_post):
        with QSignalBlocker(check):
            check.setChecked(False)
    for slider in (w.sl_nxt_intensity, w.sl_nxt_colour, w.sl_nxt_post_intensity, w.sl_nxt_post_colour):
        slider.setValue(50)
    w.nxt_post_cache = None
    w.btn_nxt_post_diff.setEnabled(False)
    update_visibility(w)


def snapshot(w):
    if not w.chk_nxt.isChecked():
        return None
    if not (w.sl_nxt_intensity.value() or w.sl_nxt_colour.value()):
        return None
    if w.combo_input_state.currentData() != 'linear' or w.original_source_rgb is None:
        raise ValueError('NXT requires linear RGB. Disable NXT to continue without it.')
    if not w.limb.model:
        raise ValueError('Measure the lunar boundary before using NXT')
    from core.inner_limit import InnerLimit
    boundary = w.limb.boundary()
    protection = None
    if w.limb.protect.isChecked():
        protection = InnerLimit(w.original_source_rgb, boundary, float(w.txt_r.value_text()))
    return (w.sl_nxt_intensity.value()/100, w.sl_nxt_colour.value()/100,
            boundary, protection, Event())


def progress(w, cancel, label='Preparing native NXT image…'):
    dialog = QProgressDialog(label, 'Cancel', 0, 0, w)
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    dialog.setWindowTitle('NoiseXTerminator')
    dialog.findChild(QPushButton).setToolTip('Request cancellation of the current NoiseXTerminator pass.')
    dialog.canceled.connect(cancel.set)
    dialog.show()
    return dialog


class Difference(QWidget):
    """Paint only the exposed native rectangle, avoiding another full RGB allocation."""
    def __init__(self, before, after, gain):
        super().__init__()
        self.before, self.after, self.gain = before, after, gain
        self.setFixedSize(before.shape[1], before.shape[0])

    def paintEvent(self, event):
        from PySide6.QtGui import QPainter
        rect = event.rect()
        sl = np.s_[rect.top():rect.bottom()+1, rect.left():rect.right()+1]
        delta = self.before[sl] - self.after[sl]
        pixels = np.clip(128 + np.nan_to_num(delta)*self.gain, 0, 255).astype('uint8', order='C')
        image = QImage(pixels.data, rect.width(), rect.height(), pixels.strides[0],
                       QImage.Format.Format_RGB888)
        painter = QPainter(self)
        painter.drawImage(rect.topLeft(), image)
        painter.end()


def inspect(w, post=False):
    if w.background.dirty or (w.nxt_post_cache is None if post else w.background.linear_baseline is None):
        w.status_label.setText('Status: Calculate NXT before inspecting the removed signal')
        return
    if post:
        before, after = w.nxt_post_cache.before, w.nxt_post_cache.after
    else:
        before = w.background.linear_baseline[1]
        after = w.full_source_rgb
    sample = np.abs(before[::16, ::16] - after[::16, ::16])
    finite = sample[np.isfinite(sample)]
    limit = float(np.percentile(finite, 99)) if finite.size else 0
    gain = 112 / (limit or 1)
    dialog = QDialog(w)
    dialog.in_window_tooltips = InWindowTooltips(dialog)
    dialog.setWindowTitle(f'NXT removed signal · {before.shape[1]} × {before.shape[0]}')
    layout = QVBoxLayout(dialog)
    legend = QLabel(f'Baseline − NXT · grey = unchanged or excluded · ±{127/gain:.4g} source units')
    legend.setToolTip('The display amplifies differences to make faint changes visible. The range is measured in the input units of this pass.')
    layout.addWidget(legend)
    view = QScrollArea()
    difference = Difference(before, after, gain)
    difference.setToolTip('Scroll to inspect removed detail. Gray marks unchanged or excluded pixels. Visible rays here may indicate excessive noise reduction.')
    view.setWidget(difference)
    layout.addWidget(view)
    dialog.resize(900, 650)
    x, y = w.limb.model['reference'][:2] if w.limb.model else (0, 0)
    x *= before.shape[1]/w.full_raw_image.shape[1]
    y *= before.shape[0]/w.full_raw_image.shape[0]
    view.ensureVisible(int(x), int(y), 400, 280)
    dialog.exec()
    dialog.deleteLater()
