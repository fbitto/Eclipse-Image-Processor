"""Non-destructive crop overlay and native pixel controls."""
from dataclasses import replace

from PySide6.QtCore import QEvent, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                               QPushButton, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from core.diagnostics import size
from core.export_crop import ExportCrop, assembly_bytes, compact_psb
from .components import InWindowTooltips


class CropControls(QWidget):
    drag_finished = Signal()

    def __init__(self, view, toolbar):
        super().__init__()
        self.view = view
        view.crop_controls = self
        self.selection = self.paused = self.drag = None
        self.canvas = (0, 0)
        self.toggle = QPushButton('Crop for export')
        self.toggle.setCheckable(True)
        self.toggle.setEnabled(False)
        self.toggle.setToolTip('Select a smaller area for export. When exporting, choose whether to calculate filters before or after trimming. Turn this off to clear the export crop.')
        if toolbar is not None:
            toolbar.insertWidget(min(5, toolbar.count()), self.toggle)
        else:
            self.toggle.setParent(self)
            self.toggle.hide()
        self.toggle.toggled.connect(self.activate)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.fields = []
        source = toolbar is None
        canvas = 'original image' if source else 'working image'
        for label, tip in (
                ('X', f'Set the left edge in native pixels from the left of the {canvas}. Zero starts at the edge.'),
                ('Y', f'Set the top edge in native pixels from the top of the {canvas}. Zero starts at the edge.'),
                ('Width', f'Set the number of native pixels across the selection, up to the right edge of the {canvas}.'),
                ('Height', f'Set the number of native pixels down the selection, up to the bottom of the {canvas}.')):
            field = QSpinBox()
            field.setAccessibleName(('Export crop ' if toolbar is not None else 'Source crop ') + label)
            field.setToolTip(tip)
            field.lineEdit().setToolTip(field.toolTip())
            field.setKeyboardTracking(False)
            # With NoButtons, macOS QSS can leave the line editor 1 px wide.
            field.setProperty('cropCoordinate', True)
            field.valueChanged.connect(self.edit)
            self.fields.append(field)
            caption = QLabel(label)
            caption.setToolTip(field.toolTip())
            caption.setBuddy(field)
            row.addWidget(caption)
            row.addWidget(field, 1)
        for label, slot, tip in (
                ('Center on Sun', self.center, 'Move the selection as close to the solar center as the image edges allow. Its size stays the same.'),
                ('Reset', self.reset, 'Select the entire original image. Confirm to change the working area.' if source else
                                      'Clear the active or paused export crop. Export will use the entire working image.')):
            button = QPushButton(label)
            if label == 'Center on Sun':
                self.center_button = button
            button.setToolTip(tip)
            button.clicked.connect(slot)
            row.addWidget(button)
        self.summary = QLabel()
        self.summary.setWordWrap(toolbar is not None)
        self.summary.setToolTip('Compare the working image with the export size. A paused export crop stays saved until you expand the source crop, replace the selection or reset it.')
        layout.addWidget(self.summary)
        self.hide()
        view.installEventFilter(self)

    def restore(self, shape, crop=None):
        if crop:
            crop.validate(shape)
        self.drag = None
        self.canvas = tuple(shape[:2])
        self.toggle.setEnabled(True)
        self.toggle.setChecked(bool(crop))
        self.set_crop(crop)

    def restore_project(self, shape, project):
        """Paused frames stay in original coordinates and never become export requests."""
        crop = ExportCrop.read(project['export_crop']) if 'export_crop' in project else None
        self.restore(shape, crop)
        if 'paused_export_crop' in project:
            self.toggle.setChecked(True)
            self.paused = ExportCrop.read(project['paused_export_crop'])
            h, w = self.canvas
            self.summary.setText(
                f'Export crop paused · Full output {w} × {h} px · Expand source to restore '
                f'{self.paused.width} × {self.paused.height} px or click Reset to clear.')

    def activate(self, active):
        self.drag = None
        self.setVisible(active)
        self.reset()

    def reset(self):
        self.set_crop(None)

    def set_crop(self, crop):
        h, w = self.canvas
        if not w or not h:
            return
        if crop and crop.bounds == (0, 0, w, h):
            crop = None
        self.paused = None
        self.selection = crop
        x, y, cw, ch = crop.bounds if crop else (0, 0, w, h)
        for field, value, low, high in zip(self.fields, (x, y, cw, ch),
                                          (0, 0, 1, 1), (w-1, h-1, w-x, h-y)):
            with QSignalBlocker(field):
                field.setRange(low, high)
                field.setValue(value)
        self.summary.setText(f'{w} × {h}  →  {cw} × {ch} px  ·  {100*cw*ch/(w*h):.1f}% retained'
                             '  ·  Drag to crop or move. Middle-drag to pan.')
        self.view.update()

    def edit(self):
        x, y, w, h = (f.value() for f in self.fields)
        self.set_crop(ExportCrop(x, y, min(w, self.canvas[1]-x), min(h, self.canvas[0]-y)))

    def center(self):
        if self.view.circle_x is None:
            return
        w, h = (f.value() for f in self.fields[2:])
        self.move_crop(round(self.view.circle_x+.5-w/2), round(self.view.circle_y+.5-h/2), w, h)

    def move_crop(self, x, y, w, h):
        self.set_crop(ExportCrop(max(0, min(self.canvas[1]-w, x)),
                                 max(0, min(self.canvas[0]-h, y)), w, h))

    def rectangle(self):
        rect = self.view.image_rect()
        h, w = self.canvas
        sx, sy = rect.width()/w, rect.height()/h
        x, y, width, height = self.selection.bounds
        return QRectF(rect.x()+x*sx, rect.y()+y*sy, width*sx, height*sy)

    def paint(self, painter):
        if not self.selection or self.view._background_edit:
            return
        painter.save()
        rect = self.rectangle()
        shade = QPainterPath()
        shade.addRect(self.view.image_rect())
        shade.addRect(rect)
        painter.fillPath(shade, QColor(0, 0, 0, 145))
        color = QColor('#ffc34d')
        painter.setPen(QPen(color, 1.5))
        painter.drawRect(rect)
        for x in (rect.left(), rect.center().x(), rect.right()):
            for y in (rect.top(), rect.center().y(), rect.bottom()):
                if x != rect.center().x() or y != rect.center().y():
                    painter.fillRect(QRectF(x-3, y-3, 6, 6), color)
        painter.restore()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
            return False
        if (not self.toggle.isChecked() or not self.toggle.isEnabled() or not self.isEnabled()
                or self.view._background_edit or self.view._preview is None):
            self.drag = None
            return False
        image = self.view.image_rect()
        pos = event.position()
        h, w = self.canvas
        x = max(0, min(w, round((pos.x()-image.left())*w/image.width())))
        y = max(0, min(h, round((pos.y()-image.top())*h/image.height())))
        if kind == QEvent.Type.MouseButtonPress:
            if (event.button() != Qt.MouseButton.LeftButton or not image.contains(pos)
                    or event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                return False
            action = 'new'
            if self.selection:
                rect = self.rectangle()
                if rect.adjusted(-6,-6,6,6).contains(pos):
                    action = ''.join(k for k, distance in (
                        ('l', pos.x()-rect.left()), ('r', pos.x()-rect.right()),
                        ('t', pos.y()-rect.top()), ('b', pos.y()-rect.bottom())) if abs(distance) <= 6) or 'move'
            self.drag = action, x, y, self.selection
            return True
        if self.drag is None:
            return False
        action, ox, oy, previous = self.drag
        if action == 'new':
            if x != ox and y != oy:
                self.set_crop(ExportCrop(min(x, ox), min(y, oy), abs(x-ox), abs(y-oy)))
        elif action == 'move':
            self.move_crop(previous.x+x-ox, previous.y+y-oy, previous.width, previous.height)
        else:
            left, top, width, height = previous.bounds
            right, bottom = left+width, top+height
            if 'l' in action:
                left = min(x, right-1)
            elif 'r' in action:
                right = max(x, left+1)
            if 't' in action:
                top = min(y, bottom-1)
            elif 'b' in action:
                bottom = max(y, top+1)
            self.set_crop(ExportCrop(left, top, right-left, bottom-top))
        if kind == QEvent.Type.MouseButtonRelease:
            self.drag = None
            self.drag_finished.emit()
        return True

    def choose(self, parent, rgb, psb, post, *, masks=0, grades=False, dark=False, prominences=False,
               grade_radius=None):
        crop = self.selection
        h, w = self.canvas
        dialog = QDialog(parent)
        dialog.in_window_tooltips = InWindowTooltips(dialog)
        dialog.setWindowTitle('Process export crop')
        layout = QVBoxLayout(dialog)
        question = QLabel(f'How should EIP process the {crop.width} × {crop.height} px crop?')
        question.setToolTip('Both options produce the same output dimensions. The area used to calculate filters can change the result.')
        layout.addWidget(question)
        full = QRadioButton('Process the full working image, then crop')
        first = QRadioButton('Crop first, then calculate filters')
        full.setChecked(True)
        for option, width, height, note, tip in (
                (full, w, h, 'Preserves full-frame results and can reuse calculated filters.',
                 'Keep the working image’s filter statistics and trim only the output. Choose this for consistent detail or a crop away from the Sun.'),
                (first, crop.width, crop.height, 'Uses less memory. Contrast, radial detail and edges may change.',
                 'Recalculate on the selection to reduce filter memory use. Include enough of the corona for radial filters to work.')):
            option.setToolTip(tip)
            layout.addWidget(option)
            compact = compact_psb((height, width), rgb, 'psb' if psb else None, post=post, dark=dark)
            estimate = assembly_bytes(width*height, rgb, psb, post, compact=compact, masks=masks,
                                      grades=2 if grades else 0, prominences=prominences, dark=dark,
                                      grade_radius=grade_radius)
            caption = QLabel(f'{width} × {height} px  ·  Minimum assembly estimate {size(estimate)}\n{note}')
            caption.setToolTip(tip)
            layout.addWidget(caption)
        memory_note = QLabel('Filter calculations and PSB encoding have separate memory requirements.')
        memory_note.setToolTip('The estimate covers assembling the output. EIP also needs space for loaded images, filter calculations and any PSB encoding and verification.')
        layout.addWidget(memory_note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setToolTip('Return to the preview and keep the export selection.')
        proceed = buttons.addButton('Continue', QDialogButtonBox.ButtonRole.AcceptRole)
        proceed.setToolTip('Use this processing order for the export. The working image keeps its current source crop.')
        proceed.setDefault(True)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        result = dialog.exec()
        dialog.deleteLater()
        if result != QDialog.DialogCode.Accepted:
            return None
        self.selection = replace(crop, mode='first' if first.isChecked() else 'full')
        return self.selection
