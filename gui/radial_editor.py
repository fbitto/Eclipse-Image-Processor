"""Edit relative radii without invalidating the numerical filter layer cache."""
from copy import deepcopy

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QSignalBlocker, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QRadialGradient
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from core.layer_engine import LABELS, ORDER, VARIANTS, requests
from core.radial_profile import CONTRAST_LAYERS, opacity_curve
from .components import InWindowTooltips

_UNIFORM = [[1., 1.], [2., 1.], [4., 1.], [6., 1.]]


class Graph(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.drag = False
        self.setMinimumSize(380, 170)
        self.setToolTip('Drag a point to change its radius and weight. Use the fields below for precise values.')

    def plot(self):
        return QRectF(self.rect()).adjusted(42, 12, -22, -28)

    def point(self, x, y):
        box = self.plot()
        return QPointF(box.left()+box.width()*x/self.editor.extent, box.bottom()-box.height()*y)

    def paintEvent(self, event):
        e = self.editor
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i in range(5):
            p = self.point(0, i/4)
            painter.setPen(QColor('#50505a'))
            painter.drawLine(p, self.point(e.extent, i/4))
            painter.setPen(QColor('#cccccc'))
            painter.drawText(QPointF(4, p.y()+4), f'{i*25}%')
            painter.drawText(self.point(i*e.extent/4, 0)+QPointF(-14, 19), f'{i*e.extent/4:.2g} R')
        path = QPainterPath(self.point(0, e.points[0][1]))
        path.lineTo(self.point(*e.points[0]))
        # Convert the same Hermite cubics as the export mask to Qt Béziers.
        slopes = opacity_curve(e.points)([p[0] for p in e.points], nu=1)
        for i, ((x, y), (u, v)) in enumerate(zip(e.points, e.points[1:])):
            dx = (u-x)/3
            path.cubicTo(self.point(x+dx, y+dx*slopes[i]),
                         self.point(u-dx, v-dx*slopes[i+1]), self.point(u, v))
        path.lineTo(self.point(e.extent, e.points[-1][1]))
        painter.setPen(QPen(QColor('#82c7ee'), 2))
        painter.drawPath(path)
        for i, pair in enumerate(e.points):
            painter.setBrush(QColor('#ffbb48' if i == e.index else '#eeeeee'))
            painter.drawEllipse(self.point(*pair), 6, 6)

    def mousePressEvent(self, event):
        for i, pair in enumerate(self.editor.points):
            if (self.point(*pair)-event.position()).manhattanLength() < 15:
                self.editor.select(i)
                self.drag = True
                break

    def mouseMoveEvent(self, event):
        if self.drag:
            box, pos = self.plot(), event.position()
            self.editor.radius.setValue((pos.x()-box.left())/box.width()*self.editor.extent)
            self.editor.weight.setValue((box.bottom()-pos.y())/box.height()*100)

    def mouseReleaseEvent(self, event):
        self.drag = False
        self.editor.rescale()


class RadialEditor(QDialog):
    def __init__(self, window, params):
        super().__init__(window)
        self.setWindowTitle('Radial curves')
        self.main_window = w = window
        self.original = deepcopy((w.radial_profiles, w.radial_contrast))
        self.clip = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(w.render_matrix_to_screen)
        layout = QVBoxLayout(self)
        self.layers = QComboBox()
        self.layers.setToolTip('Each filter and ACHF variant has an independent curve. Editing a curve keeps the filter’s activation unchanged.')
        self.maximums = {k:params[k+'_opacity'] for k in ORDER}
        self.maximums.update({k:v['opacity'] for k,v in params['achf_variants'].items()})
        active = [v or n for n,v,_,_ in requests(params)]
        for k in (*ORDER, *VARIANTS):
            label = LABELS.get(k, k.upper()).replace('_', ' ')
            self.layers.addItem(label + (' · active' if k in active else ''), k)
        if active:
            self.layers.setCurrentIndex(self.layers.findData(active[0]))
        selector = QHBoxLayout()
        layout.addLayout(selector)
        selector.addWidget(self.layers, 1)
        self.kind = QComboBox()
        self.kind.addItems(['Opacity', 'Contrast'])
        self.kind.setAccessibleName('Radial control')
        self.kind.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.kind.setToolTip('Each layer has opacity. NRGF and FNRGF also have independent contrast.')
        selector.addWidget(self.kind)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.readout = QLabel()
        self.readout.setToolTip('Value at the selected point before rounding. Inactive layers remain off.')
        layout.addWidget(self.readout)
        self.graph = Graph(self)
        layout.addWidget(self.graph)

        def row():
            line = QHBoxLayout()
            layout.addLayout(line)
            return line

        def button(line, label, tip, action):
            item = QPushButton(label)
            item.setAutoDefault(False)
            item.setToolTip(tip)
            item.clicked.connect(action)
            line.addWidget(item)
            return item

        line = row()
        self.nodes = QComboBox()
        self.nodes.setToolTip('Choose the control point to edit.')
        self.nodes.currentIndexChanged.connect(self.select)
        line.addWidget(self.nodes)
        self.radius, self.weight = QDoubleSpinBox(), QDoubleSpinBox()
        for box, suffix, tip in ((self.radius, ' R', 'Distance from the solar center in solar radii.'),
                                 (self.weight, ' %', 'Percentage of this layer’s global opacity.')):
            box.setDecimals(4 if box is self.radius else 2)
            box.setRange(0, 1000 if box is self.radius else 100)
            box.setSingleStep(.05 if box is self.radius else 1)
            box.setSuffix(suffix)
            box.setToolTip(tip)
            box.lineEdit().setToolTip(tip)
            box.valueChanged.connect(self.changed)
            line.addWidget(box)
        self.add = button(line, '+', 'Insert a point on the curve after the selected point.', self.insert)
        self.remove = button(line, '−', 'Remove the selected point. Keep at least two.', self.delete)
        line = row()
        self.bypass = QCheckBox('Bypass')
        self.show_mask = QCheckBox('Show mask')
        self.bypass.setToolTip('Temporarily use 100% of this control everywhere. Keep the points.')
        self.show_mask.setToolTip('Inspect the curve alone on the canvas. White means 100% and black means 0% of the selected control.')
        self.bypass.toggled.connect(self.changed)
        self.show_mask.toggled.connect(w.image_label.update)
        line.addWidget(self.bypass)
        line.addWidget(self.show_mask)
        button(line, 'Copy', 'Copy these points to use on another layer.', self.copy)
        self.paste = button(line, 'Paste', 'Replace this curve with the copied points.', lambda: self.replace(self.clip))
        self.paste.setEnabled(False)
        button(line, 'Uniform', 'Reset only this curve to 100% at all radii.', self.reset)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        for item in buttons.buttons():
            item.setToolTip('Keep all curve edits.' if item == buttons.button(QDialogButtonBox.StandardButton.Ok)
                            else 'Discard all curve edits from this dialog.')
        layout.addWidget(buttons)
        self.layers.currentIndexChanged.connect(self.load)
        self.kind.currentIndexChanged.connect(self.load)
        self.load()
        w.image_label.radial_editor = self
        w.image_label.update()
        self.tips = InWindowTooltips(self)

    def load(self):
        self.key = self.layers.currentData()
        multiply = self.key in CONTRAST_LAYERS
        self.kind.setEnabled(multiply)
        if not multiply:
            with QSignalBlocker(self.kind):
                self.kind.setCurrentIndex(0)
        self.contrast = self.kind.currentIndex() == 1
        self.profiles = self.main_window.radial_contrast if self.contrast else self.main_window.radial_profiles
        record = self.profiles.get(self.key, {})
        with QSignalBlocker(self.bypass):
            self.bypass.setChecked(not record.get('enabled', True))
        self.points = deepcopy(record.get('points', _UNIFORM))
        self.weight.setToolTip('Percentage of the original contrast around mid-gray.' if self.contrast
                               else 'Percentage of this layer’s global opacity.')
        self.weight.lineEdit().setToolTip(self.weight.toolTip())
        if self.contrast:
            self.note.setText('0% gives mid-gray and still darkens the image. Contrast is applied to exported '
                              'layer pixels. Save the project to edit it again.')
        elif multiply:
            self.note.setText('Lower opacity can brighten the corona. Try Contrast to soften detail with less brightening.')
        else:
            self.note.setText('Opacity is relative to the layer slider. The nearest endpoint applies beyond the curve.')
        self.note.setToolTip(self.note.text())
        self.refresh(0)

    def rescale(self):
        self.extent = max(2., self.points[-1][0]*1.15)
        self.graph.update()

    def refresh(self, index):
        self.rescale()
        with QSignalBlocker(self.nodes):
            self.nodes.clear()
            self.nodes.addItems([f'Point {i+1}' for i in range(len(self.points))])
        self.select(index)

    def select(self, index):
        self.index = i = index
        with QSignalBlocker(self.nodes), QSignalBlocker(self.radius), QSignalBlocker(self.weight):
            self.nodes.setCurrentIndex(i)
            lo = self.points[i-1][0] + .0001 if i else 0
            hi = self.points[i+1][0] - .0001 if i+1 < len(self.points) else 1000
            self.radius.setRange(lo, hi)
            x, y = self.points[i]
            self.radius.setValue(x)
            self.weight.setValue(y*100)
        self.add.setEnabled(len(self.points) < 16 and x+.0001 <= hi)
        self.remove.setEnabled(len(self.points) > 2)
        self.redraw()

    def redraw(self):
        amount = self.maximums[self.key]
        factor = 100 if self.bypass.isChecked() else self.weight.value()
        value = (f'{factor:g}% contrast' if self.contrast else
                 f'{amount:g}% × {factor:g}%   ≈   {amount*factor/100:.2f}% opacity')
        self.readout.setText(f'{self.radius.value():g} R   ·   {value}')
        self.graph.update()
        self.main_window.image_label.update()

    def insert(self):
        i = self.index
        x = self.points[i][0]
        u = self.points[i+1][0] if i+1 < len(self.points) else min(1000, x+2)
        radius = max(x+.0001, round((u+x)/2, 4))
        weight = float(opacity_curve(self.points)(radius))
        self.points.insert(i+1, [radius, weight])
        self.refresh(i+1)
        self.changed()

    def delete(self):
        del self.points[self.index]
        self.refresh(max(0, self.index-1))
        self.changed()

    def copy(self):
        self.clip = deepcopy(self.points)
        self.paste.setEnabled(True)

    def replace(self, points):
        self.points = deepcopy(points)
        self.refresh(0)
        self.changed()

    def reset(self):
        self.profiles.pop(self.key, None)
        self.load()
        self.timer.start(180)

    def changed(self):
        self.points[self.index] = [self.radius.value(), self.weight.value()/100]
        self.profiles[self.key] = dict(enabled=not self.bypass.isChecked(),
                                                     points=deepcopy(self.points))
        self.add.setEnabled(len(self.points) < 16 and self.radius.value()+.0001 <= self.radius.maximum())
        if not self.graph.drag:
            self.rescale()
        self.redraw()
        self.timer.start(180)

    def paint_guides(self, painter, view):
        if view.circle_r is None:
            return
        rect = view.image_rect()
        painter.save()
        painter.setClipRect(rect)
        painter.translate(rect.topLeft())
        painter.scale(rect.width()/view.native_w, rect.height()/view.native_h)
        center = QPointF(view.circle_x+.5, view.circle_y+.5)
        if self.show_mask.isChecked():
            grad = QRadialGradient(center, self.extent*view.circle_r)
            radii = np.asarray(self.points)[:, 0]
            stops = np.linspace(radii[:-1], radii[1:], 48, endpoint=False).T.ravel()
            stops = np.r_[stops, radii[-1]]
            for x, y in zip(stops, opacity_curve(self.points)(stops)):
                gray = round(255*y)
                grad.setColorAt(x/self.extent, QColor(gray, gray, gray))
            painter.fillRect(QRectF(0, 0, view.native_w, view.native_h), grad)
        pen = QPen(QColor('#ffbb48'), 1, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        r = self.points[self.index][0]*view.circle_r
        painter.drawEllipse(center, r, r)
        painter.restore()

    def done(self, result):
        self.timer.stop()
        self.tips.detach()
        self.main_window.image_label.radial_editor = None
        self.main_window.image_label.update()
        if not result:
            self.main_window.radial_profiles, self.main_window.radial_contrast = self.original
        self.main_window.render_matrix_to_screen()
        super().done(result)
