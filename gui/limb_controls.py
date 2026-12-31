"""Native measurements are immutable. Widgets edit a separate filter boundary."""
import cv2
import numpy as np
from PySide6.QtCore import Signal
from .components import InWindowTooltips, ScrollSafeComboBox, _scroll_sidebar
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QGridLayout,
                               QHBoxLayout, QPushButton, QLabel, QVBoxLayout, QWidget)


class CoordinateField(QDoubleSpinBox):
    def wheelEvent(self, event):
        _scroll_sidebar(self, event)


class LimbControls(QWidget):
    changed = Signal()
    overlays_changed = Signal()

    def __init__(self):
        super().__init__()
        self.model = None
        self.coverage = {}
        self.contour = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel('Open an image to measure the lunar boundary.')
        self.summary.setWordWrap(True)
        self.summary.setToolTip('Check the measured gap in native pixels. It includes any margin added during stacking. Set the solar radius separately.')
        layout.addWidget(self.summary)
        self.inspect_coverage = QPushButton('Inspect CoronaHDR coverage and motion')
        self.inspect_coverage.setToolTip('Compare the measured gap, lunar track, exposure contributions and filter support in the working image. No edits are applied.')
        self.inspect_coverage.hide()
        layout.addWidget(self.inspect_coverage)
        self.expert = QWidget()
        layout.addWidget(self.expert)
        controls = QVBoxLayout(self.expert)
        controls.setContentsMargins(0, 0, 0, 0)
        self.mode = ScrollSafeComboBox()
        self.mode.setToolTip('Automatic follows the missing area when available and otherwise uses the Moon circle. RGB alignment uses a fitted ellipse for a contour. Repeat Estimate from image after changing the boundary.')
        for name, key in [('Automatic boundary', 'auto'), ('Observed contour', 'contour'),
                          ('Fitted ellipse', 'ellipse'), ('Manual ellipse', 'manual'),
                          ('Reference Moon circle', 'circle'), ('CoronaHDR conservative circle', 'conservative')]:
            self.mode.addItem(name, key)
        controls.addWidget(self.mode)
        self.manual = QWidget()
        grid = QGridLayout(self.manual)
        grid.setContentsMargins(0, 0, 0, 0)
        self.fields = []
        for i, label in enumerate(('Moon X', 'Moon Y', 'Semi-axis A', 'Semi-axis B', 'Angle °')):
            field = CoordinateField()
            field.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            field.setDecimals(3)
            field.setRange(.001 if i in (2, 3) else -1e6, 1e6)
            field.setValue(1 if i in (2, 3) else 0)
            field.setKeyboardTracking(False)
            field.valueChanged.connect(self._edited)
            self.fields.append(field)
            row, col = divmod(i, 2)
            caption = QLabel(label)
            tip = (
                'Position the Moon’s center in native pixels from the left edge of the working image.',
                'Position the Moon’s center in native pixels from the top edge of the working image.',
                'Set the distance from the Moon’s center to the ellipse along axis A in native pixels.',
                'Set the radius perpendicular to axis A in native pixels. Use the same length as A for a circle.',
                'Rotate axis A clockwise from horizontal in degrees. Run Estimate from image again to update RGB offsets.',
            )[i]
            caption.setToolTip(tip)
            field.setToolTip(tip)
            field.lineEdit().setToolTip(tip)
            grid.addWidget(caption, row, 2*col)
            grid.addWidget(field, row, 2*col+1)
        controls.addWidget(self.manual)
        self.protection = None
        self.protect = QCheckBox('Protect emission (experimental)')
        self.protect.setToolTip('Protect the inner edge across corona filters using a shared native map. Linear RGB can identify red emission. Monochrome data supports the rim and bright beads.')
        controls.addWidget(self.protect)
        self.inspect = QPushButton('Inspect inner limit')
        self.inspect.setToolTip('Inspect the detected zones and filter warnings at native resolution. Calculate a full-resolution preview to update the checks.')
        self.inspect.setEnabled(False)
        controls.addWidget(self.inspect)
        self.protect.toggled.connect(self.inspect.setEnabled)
        self.protect.toggled.connect(self._edited)
        self.use_coverage = QCheckBox('Use CoronaHDR coverage for statistics')
        self.use_coverage.setToolTip('Use pixels covered by at least half the accepted frames for statistics. When available, the moving-limb mask also excludes partly occulted pixels. The original RGB stays intact.')
        controls.addWidget(self.use_coverage)
        self.use_coverage.toggled.connect(self._edited)
        row = QHBoxLayout()
        self.overlays = {}
        for label, guide in (('Sun', 'yellow solar reference circle'), ('Moon', 'blue lunar reference circle'),
                             ('Contour', 'white outline of missing pixels'), ('Ellipse', 'cyan ellipse for the selected boundary')):
            button = QCheckBox(label)
            button.setToolTip(f'Show the {guide} when Disk overlay is on. This guide appears only in the preview.')
            button.setChecked(label != 'Moon')
            button.toggled.connect(self.overlays_changed)
            self.overlays[label] = button
            row.addWidget(button)
        controls.addLayout(row)
        self.mode.currentIndexChanged.connect(self._edited)
        self.manual.hide()
        self.expert.setEnabled(False)

    def _edited(self, *_):
        self.manual.setVisible(self.mode.currentData() == 'manual')
        if not self.signalsBlocked():
            self.describe()
            self.overlays_changed.emit()
            self.changed.emit()

    def install(self, model, contour, coverage, saved=None):
        self.protection = None
        self.model, self.contour = model, contour
        self.inspect_coverage.setVisible(bool(model and model['metadata'].get('coverage_sha256')))
        self.coverage = {} if coverage is None else {coverage.shape: coverage}
        if model is None:
            self.expert.setEnabled(False)
            self.summary.setText('No saved lunar measurement. Use Auto-detect to measure the source.')
            return
        self.expert.setEnabled(True)
        fit, meta = model['fit'], model['metadata']
        for key in ('ellipse', 'contour', 'conservative'):
            enabled = meta.get('filter_margin') is not None if key == 'conservative' else bool(fit)
            self.mode.model().item(self.mode.findData(key)).setEnabled(enabled)
        self.use_coverage.setEnabled('covered' in meta)
        state = saved or dict(mode='auto', axes=fit.get('ellipse', self.circle()),
                              coverage='covered' in meta)
        # Older automatic projects used the reference on these stacks.
        if fit.get('nested') and state['mode'] == 'auto' and not (state.get('model') or {}).get('fit'):
            state = dict(state, mode='circle')
        self.restore(state)

    def circle(self):
        x, y, r = self.model['reference']
        return [x, y, r, r, 0.]

    def snapshot(self):
        return dict(mode=self.mode.currentData(), axes=[f.value() for f in self.fields],
                    protect=self.protect.isChecked(), coverage=self.use_coverage.isChecked(), model=self.model)

    def restore(self, state):
        old = self.blockSignals(True)
        try:
            self.mode.setCurrentIndex(self.mode.findData(state['mode']))
            for field, value in zip(self.fields, state['axes']):
                field.setValue(value)
            self.protect.setChecked(state.get('protect', False))
            self.use_coverage.setChecked(state['coverage'])
        finally:
            self.blockSignals(old)
        self.describe()

    def boundary(self):
        fit, meta = self.model['fit'], self.model['metadata']
        mode = self.mode.currentData()
        if mode == 'auto':
            mode = 'contour' if fit else 'circle'
        axes = self.circle()
        if mode in ('contour', 'ellipse') and fit:
            axes = fit['ellipse']
        elif mode == 'manual':
            axes = [f.value() for f in self.fields]
        elif mode == 'conservative':
            axes[2] += meta.get('filter_margin') or 0
            axes[3] = axes[2]
        return dict(mode=mode, axes=axes, coverage=self.use_coverage.isChecked())

    def describe(self):
        if not self.model:
            return
        meta, fit = self.model['metadata'], self.model['fit']
        text = ['Lunar boundary · ' + self.boundary()['mode']]
        if fit.get('nested') and self.mode.currentData() == 'circle':
            text.append('Stack gap measured inside missing frame. Select Observed contour in Expert to use it.')
        if self.protect.isChecked():
            text.append('Experimental emission protection · inspect before export')
        if 'sha256' in meta:
            text.append('CoronaHDR · verified' + (' · shared Sun/Moon estimate' if meta['sun'] == meta['moon'] else ''))
            if meta.get('swept_pixels'):
                action = 'excluded from statistics' if self.use_coverage.isChecked() else 'coverage check off'
                text.append(f"{meta['swept_pixels']:,} moving-limb pixels · {action} · original RGB retained")
                if meta.get('single_pixels'):
                    text.append(f"{meta['single_pixels']:,} have one contributing frame · inspect at 100%")
            if meta['stacking_margin'] is not None:
                text.append(f"Stack margin {meta['stacking_margin']:+d} px already applied")
            if meta['filter_margin'] is not None:
                text.append(f"Optional filter margin +{meta['filter_margin']:.2f} px")
        if fit:
            _, _, a, b, angle = fit['ellipse']
            text.append(f"Gap fit {a:.2f} × {b:.2f} px · {angle:.1f}° · RMS {fit['ellipse_rms']:.2f} px")
        if meta.get('warning'):
            text.append(meta['warning'])
        self.summary.setText('\n'.join(text))

    def add_parameters(self, params, shape):
        if not self.model:
            return
        from core.eclipse_geometry import scaled_boundary
        params['limb'] = scaled_boundary(self.boundary(), self.model['shape'], shape)
        params['geometry_native'] = self.model
        if self.use_coverage.isChecked() and self.coverage:
            shape = tuple(shape)
            if shape not in self.coverage:
                source = self.coverage[tuple(self.model['shape'])]
                resized = cv2.resize(source.view(np.uint8), shape[::-1], interpolation=cv2.INTER_AREA)
                self.coverage[shape] = resized.view(bool)
            params['statistics_mask'] = self.coverage[shape]

    def show_map(self, protection, report):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage, QPixmap
        from PySide6.QtWidgets import QDialog, QScrollArea, QPlainTextEdit
        from core.ael_inner import zones_preview

        dialog = QDialog(self)
        dialog.in_window_tooltips = InWindowTooltips(dialog)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle('Inner limit · native pixels')
        layout = QVBoxLayout(dialog)
        view = QScrollArea()
        picture = QLabel()
        picture.setToolTip('Black marks missing or excluded pixels, gray the corona and white the rim. Pink marks chromosphere, red prominences, cyan beads and brown cleaned corona.')
        pixels = zones_preview(protection.zones)
        h, w = pixels.shape[:2]
        picture.setPixmap(QPixmap.fromImage(QImage(pixels.data, w, h, pixels.strides[0],
                                                    QImage.Format.Format_RGB888)))
        view.setWidget(picture)
        layout.addWidget(view, 1)
        lines = [picture.toolTip(), *protection.zones.info['warnings']]
        for name, result in report['layers'].items():
            lines.append(f"{name} · {result['verdict']} " + ' '.join(result['failures'] + result['warnings']))
        if 'between' in report:
            result = report['between']
            lines.append(f"Layer agreement · {result['sectors_within_tolerance']} of "
                         f"{result['sectors_judged']} judged sectors within 4 px")
        if report['pending']:
            lines.append('Calculate at native resolution to check ' + ', '.join(report['pending']))
        notes = QPlainTextEdit('\n'.join(lines))
        notes.setReadOnly(True)
        notes.setToolTip('Review native layer checks before export. The measurements apply before opacity and blending, so inspect the final mix separately.')
        notes.viewport().setToolTip(notes.toolTip())
        layout.addWidget(notes)
        dialog.resize(850, 760)
        dialog.show()
