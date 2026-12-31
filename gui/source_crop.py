"""Reversible original-canvas framing and isolated, cancellable preview jobs."""
from collections import OrderedDict
from threading import Event

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSettings, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QVBoxLayout)
from core.export_crop import ExportCrop
from core.source_crop import SourceCrop
from .background_tasks import TaskThread
from .components import InWindowTooltips
from .export_crop import CropControls
from .image_view import ImageView
from .source_jobs import (DRAFT_LIMIT, PREVIEW_LIMIT, projected_layout, render_proposal,
                          source_samples, validate_sample_fit)

CROP_UNDO_LIMIT = 100


def prompt_on_open():
    return QSettings('Eclipse Image Processor', 'Source').value('askCrop', True, type=bool)


def preview_backdrop(candidates, reference, proposal=None):
    """Choose one display frame covering the most otherwise unfiltered native pixels."""
    base = QRectF(*reference.rect.bounds)
    top = QRectF(*proposal.rect.bounds) if proposal else base

    def area(rect):
        return rect.width()*rect.height()

    best, extra = None, 0
    for layer in candidates:
        if layer is None:
            continue
        crop, pixels = layer
        # Never pin a native-resolution image or an array view into one.
        if (pixels.dtype != np.uint8 or not pixels.flags.owndata
                or pixels.nbytes > 3 * PREVIEW_LIMIT**2):
            continue
        rect = QRectF(*crop.rect.bounds)
        overlap = rect.intersected(base)
        outside = (area(rect) - area(overlap) - area(rect.intersected(top))
                   + area(overlap.intersected(top)))
        if outside > extra:
            best, extra = layer, outside
    return best


class SourceView(ImageView):
    """Use native samples only for the visible part of a zoomed original."""
    def __init__(self, original):
        super().__init__()
        self.original = original
        self.tile_key = None
        image = original.thumbnail
        finite = image[np.isfinite(image)]
        lo, hi = np.percentile(finite, [0.2, 99.95]) if finite.size else (0., 1.)
        self.black = float(lo)
        self.span = max(float(hi-lo), 1e-20)
        self.gain = 1.

    def stretch(self, image):
        values = np.subtract(image, self.black, dtype=np.float32)
        np.nan_to_num(values, copy=False)
        np.clip(values, 0, self.span, out=values)
        values *= 40*self.gain/self.span
        np.arcsinh(values, out=values)
        values *= 255/np.arcsinh(40.)
        return np.minimum(values, 255).astype(np.uint8)

    def visible_image(self):
        image, target, source = super().visible_image()
        if self.zoom is None or image is None:
            return image, target, source
        rect = self.image_rect()
        scale = self.zoom/self.devicePixelRatioF()
        native = QRectF((target.x()-rect.x())/scale, (target.y()-rect.y())/scale,
                        target.width()/scale, target.height()/scale)
        tile = native.toAlignedRect()
        key = (tile, self.gain)
        if key != self.tile_key:
            pixels = self.original.mono[tile.y():tile.bottom()+1, tile.x():tile.right()+1]
            self.tile_pixels = self.stretch(pixels)
            self.tile_key = key
        return self._image(self.tile_pixels), target, native.translated(-tile.x(), -tile.y())


class SourceControls(CropControls):
    changed = Signal()
    center_requested = Signal()

    def center(self):
        if self.view.circle_x is None:
            self.center_requested.emit()
        else:
            super().center()

    def __init__(self, view):
        super().__init__(view, None)
        self.ratio = None
        self.backdrop = self.underlay = self.filtered = None
        self.sample_markers = None
        self.export_frame = None
        self.summary.setToolTip('Compare the original and selected dimensions. The estimate covers buffers that scale with pixel count. EIP keeps the decoded original in memory.')

    def set_crop(self, crop, *, constrain=None):
        if constrain is None and crop:
            # Moving a locked rectangle must not round its dimensions a second time.
            constrain = not self.selection or crop.bounds[2:] != self.selection.bounds[2:]
        if constrain and crop and self.ratio:
            x, y, w, h = crop.bounds
            if self.sender() is self.fields[3] or (self.drag and self.drag[0] in ('t', 'b')):
                w = round(h*self.ratio)
            else:
                h = round(w/self.ratio)
            scale = min(1., self.canvas[1]/max(1,w), self.canvas[0]/max(1,h))
            w, h = max(1, round(w*scale)), max(1, round(h*scale))
            if self.drag:
                action, ox, oy, previous = self.drag
                if action == 'new':
                    x, y = (ox-w if x < ox else ox), (oy-h if y < oy else oy)
                elif previous and action != 'move':
                    if 'l' in action:
                        x = previous.x+previous.width-w
                    if 't' in action:
                        y = previous.y+previous.height-h
            crop = ExportCrop(max(0, min(self.canvas[1]-w,x)), max(0, min(self.canvas[0]-h,y)), w, h)
        before = self.selection
        super().set_crop(crop)
        h, w = self.canvas
        if w and h:
            area = self.selection.width*self.selection.height if self.selection else w*h
            self.summary.setText(f'{w} × {h}  →  {self.selection.width if self.selection else w} × '
                f'{self.selection.height if self.selection else h} px  ·  {area/1e6:.2f} MP  ·  '
                f'Estimated reduction in pixel buffers {100*(1-area/(w*h)):.1f}%')
        if before != self.selection:
            self.changed.emit()

    def paint(self, painter):
        # The overlay is anchored to the crop that produced it, independent
        # of the rectangle being dragged and of viewport zoom/panning.
        for layer in (self.backdrop, self.underlay, self.filtered):
            if layer is None:
                continue
            crop, pixels = layer
            rect = self.view.image_rect()
            sx, sy = rect.width()/crop.original_width, rect.height()/crop.original_height
            target = QRectF(rect.x()+crop.x*sx, rect.y()+crop.y*sy, crop.width*sx, crop.height*sy)
            painter.drawImage(target, self.view._image(pixels))
        super().paint(painter)
        if self.export_frame:
            frame = self.export_frame
            rect = self.view.image_rect()
            sx, sy = rect.width()/self.canvas[1], rect.height()/self.canvas[0]
            target = QRectF(rect.x()+frame.x*sx, rect.y()+frame.y*sy, frame.width*sx, frame.height*sy)
            painter.save()
            painter.setPen(QPen(QColor('#80caff'), 1.5, Qt.PenStyle.DashLine))
            painter.drawRect(target)
            painter.restore()
        if self.sample_markers is not None:
            self.paint_samples(painter)

    def paint_samples(self, painter):
        """Draw fixed-size guides at native pixel centers, above the crop shading."""
        rect = self.view.image_rect()
        sx, sy = rect.width()/self.canvas[1], rect.height()/self.canvas[0]
        center = QPointF(rect.x()+(self.view.circle_x+.5)*sx, rect.y()+(self.view.circle_y+.5)*sy)
        radius, active, restored, hidden = self.sample_markers
        painter.save()
        painter.setClipRect(rect)
        painter.setPen(QPen(QColor('#ffcc55'), 1, Qt.PenStyle.DashLine))
        painter.drawEllipse(center, radius*sx, radius*sy)
        visible = self.view.rect().adjusted(-5, -5, 5, 5)
        for points, color, shape in ((active, '#66ff99', 'square'),
                                     (restored, '#55ddff', 'plus'),
                                     (hidden, '#ff7899', 'cross')):
            path = QPainterPath()
            for px, py in points:
                x, y = rect.x()+(px+.5)*sx, rect.y()+(py+.5)*sy
                if not visible.contains(round(x), round(y)):
                    continue
                if shape == 'square':
                    path.addRect(x-3, y-3, 6, 6)
                elif shape == 'plus':
                    path.moveTo(x-4, y)
                    path.lineTo(x+4, y)
                    path.moveTo(x, y-4)
                    path.lineTo(x, y+4)
                else:
                    path.moveTo(x-3, y-3)
                    path.lineTo(x+3, y+3)
                    path.moveTo(x-3, y+3)
                    path.lineTo(x+3, y-3)
            painter.strokePath(path, QPen(QColor('#141414'), 3))
            painter.strokePath(path, QPen(QColor(color), 1.5))
        painter.restore()


class SourceDialog(QDialog):
    def __init__(self, parent, original, current=None, reference=None, job=None, *, backdrop=None):
        super().__init__(parent)
        self.original, self.current, self.job = original, current, job
        self.backdrop = backdrop
        self.reference = self.latest = (job.get('reference_crop') or current, reference) if reference is not None else None
        self.reference_is_draft = self.latest_is_draft = bool(reference is not None and job.get('reference_is_draft'))
        # The modal editor owns one immutable source and settings snapshot.
        # Keep only display pixels, at most three 1500² RGB8 frames (<20 MiB).
        self.previews = OrderedDict()
        self.thread = self.pending_result = None
        self.revision = 0
        self.preview_limit = PREVIEW_LIMIT
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.start_preview)
        self.setWindowTitle('Edit Source Crop' if current else 'Prepare Image')
        self.in_window_tooltips = InWindowTooltips(self)
        self.resize(1040, 770)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.view = SourceView(original)
        self.controls = SourceControls(self.view)
        self.view.setAccessibleName('Source crop. Drag edges to resize. Middle-drag to pan.')
        self.view.setToolTip('Drag to select the working area. Drag inside to move it, an edge to resize it, or outside to start again. Middle-drag to pan.')
        self.undo = QPushButton('Undo')
        self.redo = QPushButton('Redo')
        for button, key in ((self.undo, QKeySequence.StandardKey.Undo),
                            (self.redo, QKeySequence.StandardKey.Redo)):
            button.setAutoDefault(False)
            button.setEnabled(False)
            shortcut = QShortcut(key, self)
            shortcut.activated.connect(button.click)
            sequence = shortcut.key().toString(QKeySequence.SequenceFormat.NativeText)
            button.setToolTip(f'{button.text()} the last change to the rectangle or aspect ratio ({sequence}).')
            row.addWidget(button)
        self.undo.clicked.connect(lambda: self.step_history(-1))
        self.redo.clicked.connect(lambda: self.step_history(1))
        self.aspect = QComboBox()
        self.aspect.setAccessibleName('Source crop aspect ratio')
        for text, value in (('Free',None), ('Original',original.canvas.width/original.canvas.height),
                            ('1:1',1.), ('3:2',1.5), ('4:3',4/3), ('16:9',16/9)):
            self.aspect.addItem(text, value)
        self.aspect.setToolTip('Lock the width and height to a ratio. Original follows the full image proportions. Free lets you resize each side independently.')
        aspect_label = QLabel('Aspect')
        aspect_label.setToolTip(self.aspect.toolTip())
        row.addWidget(aspect_label)
        row.addWidget(self.aspect)
        self.zoom = QComboBox()
        self.zoom.setAccessibleName('Source crop zoom')
        self.zoom.setToolTip('Zoom in to position the crop or use Fit to see the entire original. Zoom leaves the selection and filter resolution unchanged.')
        for label, zoom in (('Fit',None),('50%',.5),('100%',1),('200%',2)):
            self.zoom.addItem(label,zoom)
        row.addWidget(self.zoom)
        self.zoom.currentIndexChanged.connect(lambda: self.view.set_zoom(self.zoom.currentData()))
        self.mode = QComboBox()
        self.mode.setAccessibleName('Filtered or original crop preview')
        self.mode.setToolTip('Filtered keeps the last result while you drag and recalculates a reduced preview when you pause. Original shows the source in grayscale and pauses filter previews.')
        self.mode.addItems(['Filtered','Original'])
        self.mode.setVisible(bool(self.reference))
        row.addWidget(self.mode)
        brightness_label = QLabel('Preview brightness')
        row.addWidget(brightness_label)
        self.light = QSlider(Qt.Orientation.Horizontal)
        self.light.setRange(-40, 80)
        self.light.setAccessibleName('Preview brightness')
        self.light.setToolTip('Adjust brightness here to find faint outer detail. Exposure and exported pixels stay unchanged.')
        brightness_label.setToolTip(self.light.toolTip())
        row.addWidget(self.light, 1)
        self.show_samples = QCheckBox('Sky samples')
        self.show_samples.setVisible(bool(current))
        self.show_samples.setToolTip('Check which sky samples the new crop would keep or restore. Edit positions in Background Gradient after applying the crop.')
        row.addWidget(self.show_samples)
        layout.addWidget(self.controls)
        layout.addWidget(self.view, 1)
        self.sample_legend = QLabel()
        self.sample_legend.setToolTip('Green marks active sky samples, cyan marks restored samples and pink marks hidden ones. The dashed circle excludes the corona.')
        self.sample_legend.setWordWrap(True)
        self.sample_legend.hide()
        layout.addWidget(self.sample_legend)
        self.sample_layout = None
        self.status = QLabel('Drag to select. Middle-drag or scroll to pan. Changes apply only after confirmation.')
        self.status.setWordWrap(True)
        self.status.setToolTip('Check preview progress and any selection warnings here. Each side of the crop must be at least four native pixels.')
        status_row = QHBoxLayout()
        status_row.addWidget(self.status, 1)
        self.backdrop_note = QLabel('Earlier preview at edges')
        self.backdrop_note.setToolTip('An earlier filtered view helps you frame the edges. Judge the new selection after its filtered preview finishes.')
        status_row.addWidget(self.backdrop_note)
        layout.addLayout(status_row)
        if current:
            job['source_samples'] = source_samples(job)
            self.manual_positions = (None if job['source_samples'] is None else
                                     set(map(tuple, job['source_samples'].tolist())))
            self.previously_hidden = {(x, y) for _, x, y in job['project'].get('hidden_background_samples', ())}
            self.export_frame = current.export_frame(job['project'])
            if self.export_frame:
                self.show_export = QCheckBox('Export frame')
                self.show_export.setToolTip('Show the saved export crop in blue. Keep it inside the source crop to use it. Hiding this guide keeps the saved area.')
                self.show_export.toggled.connect(self.toggle_export_frame)
                self.show_export.setChecked(True)
                row.addWidget(self.show_export)
            self.impact = QLabel()
            self.impact.setToolTip('Review changes to calculated layers, manual sky samples and the export area. Expand the source crop to recover a paused export crop.')
            self.impact.setWordWrap(True)
            layout.addWidget(self.impact)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.skip = QCheckBox("Don't show this dialog when opening images")
        self.skip.setToolTip('After you confirm, new images open at full size without this step. Use Edit Source Crop to change this preference later.')
        self.skip.setChecked(not prompt_on_open())
        footer.addWidget(self.skip)
        footer.addStretch()
        cancel = QPushButton('Cancel')
        cancel.setToolTip('Discard these edits and keep the current working image.' if current else
                          'Stop opening this image and keep your previous opening preference.')
        self.full = QPushButton('Restore Full Image' if current else 'Use Full Image')
        self.full.setToolTip('Use every pixel of the original as the working image. You can choose a smaller area later with Edit Source Crop.')
        self.apply = QPushButton('Apply Crop')
        self.apply.setToolTip('Use this area for preparation, filters and export. You can revise it later or trim the export further. The original file stays unchanged.')
        for button in (cancel, self.full, self.apply):
            button.setAutoDefault(False)
            footer.addWidget(button)
        cancel.clicked.connect(self.reject)
        self.full.clicked.connect(self.use_full)
        self.apply.clicked.connect(self.accept)
        self.controls.restore(original.mono.shape, current.rect if current else None)
        self.controls.toggle.setChecked(True)
        if job:
            x,y,r = job['background'][0]
            self.view.set_circle_parameters(x+current.x, y+current.y, r)
        elif 'sun' in original.metadata:
            self.view.set_circle_parameters(*original.metadata['sun'])
        else:
            self.controls.center_requested.connect(self.estimate_center)
            self.controls.center_button.setToolTip(
                'Estimate the center from the lunar disk in the preview and move the selection without resizing it. Check the framing before applying.')
        self.view.set_disk_overlay_visible(False)
        self.controls.center_button.setEnabled(self.controls.selection is not None)
        # History owns only immutable rectangles and aspect indices. The
        # independent preview cache bounds the memory spent on display pixels.
        self.history = [(self.controls.selection, self.aspect.currentIndex())]
        self.history_index = 0
        self.controls.changed.connect(self.record_crop)
        self.controls.drag_finished.connect(self.record_crop)
        self.controls.changed.connect(self.changed)
        self.aspect.currentIndexChanged.connect(self.change_aspect)
        self.light.valueChanged.connect(self.redraw)
        self.mode.currentIndexChanged.connect(self.change_mode)
        self.show_samples.toggled.connect(self.update_sample_overlay)
        self.redraw()
        if current:
            self.changed()

    def estimate_center(self):
        detect = self.parent().detect_lunar_limb
        self.controls.center_button.setEnabled(False)
        self.apply.setEnabled(False)
        self.status.setText('Finding the disk in the preview…')
        self.thread = TaskThread(lambda image: detect(image, allow_fallback=False),
                                 self.original.thumbnail, parent=self)
        self.thread.cancel = Event()
        self.thread.finished.connect(self.center_ready)
        self.thread.start()

    def center_ready(self):
        thread, self.thread = self.thread, None
        thread.deleteLater()
        if self.pending_result is not None:
            self.done(self.pending_result)
            return
        self.changed()
        if not thread.cancel.is_set() and not self.controls.drag:
            if thread.error is not None:
                self.status.setText(thread.error)
                return
            # The thumbnail samples original pixels at integer strides from (0, 0).
            self.view.set_circle_parameters(*(v * self.original.thumbnail_stride for v in thread.result))
            self.controls.center()
            if self.apply.isEnabled():
                self.status.setText('Estimated from the lunar disk. Check the framing before applying.')

    def selected(self):
        canvas = self.original.canvas
        crop = self.controls.selection
        return SourceCrop(*crop.bounds, canvas.width, canvas.height) if crop else canvas

    def change_aspect(self):
        self.controls.ratio = self.aspect.currentData()
        self.controls.set_crop(self.controls.selection or self.original.canvas.rect, constrain=True)
        self.record_crop()  # The aspect lock can change without moving any edge.

    def record_crop(self):
        state = self.controls.selection, self.aspect.currentIndex()
        if self.controls.drag or state == self.history[self.history_index]:
            return
        del self.history[self.history_index+1:]
        self.history.append(state)
        if len(self.history) > CROP_UNDO_LIMIT + 1:
            self.history.pop(0)
        self.history_index = len(self.history)-1
        self.undo.setEnabled(True)
        self.redo.setEnabled(False)

    def step_history(self, direction):
        index = self.history_index + direction
        if self.controls.drag or not 0 <= index < len(self.history):
            return
        self.history_index = index
        crop, aspect = self.history[index]
        with QSignalBlocker(self.aspect):
            self.aspect.setCurrentIndex(aspect)
        self.controls.ratio = self.aspect.currentData()
        # Reapplying the ratio could round a height-driven edit differently.
        self.controls.set_crop(crop, constrain=False)
        self.undo.setEnabled(index > 0)
        self.redo.setEnabled(index + 1 < len(self.history))

    def use_full(self):
        self.controls.reset()
        self.accept()

    def change_mode(self):
        self.redraw()
        self.changed()

    def toggle_export_frame(self, visible):
        self.controls.export_frame = self.export_frame if visible else None
        self.view.update()

    def cached_backdrop(self, crop, proposal=None):
        candidates = [(area, pixels) for area, (pixels, _) in reversed(self.previews.items())]
        candidates.append(self.backdrop)
        return preview_backdrop(candidates, crop, proposal)

    def redraw(self):
        gain = 2.**(self.light.value()/10.)
        if self.view.gain != gain or self.view._preview is None:
            self.view.gain = gain
            raw = self.view.stretch(self.original.thumbnail)
            self.view.set_images(raw, raw, self.original.canvas.width, self.original.canvas.height)

        # Convert only the 256 possible display levels, avoiding full-frame
        # floating point copies of each RGB layer when brightness changes.
        levels = np.minimum(np.arange(256, dtype=np.float32)*gain, 255).astype(np.uint8) if gain != 1 else None

        def adjusted(layer):
            crop, pixels = layer
            if levels is not None:
                pixels = levels[pixels]
            return crop, pixels

        self.controls.backdrop = self.controls.underlay = self.controls.filtered = None
        if self.latest and self.mode.currentIndex() == 0:
            backdrop = self.cached_backdrop(self.reference[0], self.latest[0])
            if backdrop:
                self.controls.backdrop = adjusted(backdrop)
            # When a smaller proposal finishes, retain the previous working
            # composition beyond its edges for subsequent moves or expansion.
            if self.latest is not self.reference:
                self.controls.underlay = adjusted(self.reference)
            self.controls.filtered = adjusted(self.latest)
        self.backdrop_note.setVisible(self.controls.backdrop is not None)
        self.view.update()

    def preview_status(self, text):
        if self.job['nxt'] or self.job['display'].get('nxt_post'):
            text += ' · NXT skipped until Apply'
        self.status.setText(text)

    def update_sample_overlay(self):
        # A display-only toggle must never cancel previews or change sample editing mode.
        self.controls.sample_markers = None
        self.sample_legend.setVisible(self.show_samples.isChecked())
        self.view.update()
        if not self.show_samples.isChecked():
            return
        if self.sample_layout is None:
            self.sample_legend.setText('Sky samples unavailable for this selection.')
            return
        crop, fit = self.sample_layout
        positions = {(x+crop.x, y+crop.y) for x, y in fit[3]}
        restored = positions & self.previously_hidden
        active = positions - restored
        hidden = self.manual_positions - positions if self.manual_positions is not None else set()
        self.controls.sample_markers = (fit[0][2]*fit[1], active, restored, hidden)
        legend = f'Green squares · {len(active)} grid positions'
        if self.manual_positions is not None:
            legend = (f'Green squares · {len(active)} retained     Cyan plus signs · {len(restored)} restored'
                      f'     Pink crosses · {len(hidden)} hidden')
        self.sample_legend.setText(legend + '     Dashed circle · excluded corona')

    def changed(self):
        self.revision += 1
        self.controls.center_button.setEnabled(self.controls.selection is not None and
                                               (self.current is not None or self.thread is None))
        self.timer.stop()
        if self.thread:
            self.thread.cancel.set()
        if self.current:
            self.impact.setText('The export crop is paused. Expand the source frame to restore it.'
                                if 'paused_export_crop' in self.job['project'] else
                                'Changing the source crop clears calculated layers.')
        self.sample_layout = None
        try:
            crop = self.selected()
            if self.current:
                _, _, fit, removed = projected_layout(self.job, crop)
                self.sample_layout = crop, fit
            if self.current and crop != self.current:
                validate_sample_fit(self.job, fit, removed)
                impact = 'Applying this crop clears calculated layers.'
                if self.export_frame:
                    if self.export_frame.bounds == crop.rect.bounds:
                        impact += ' Both frames match. Exports will use the full working image.'
                    elif crop.local_export(self.export_frame) is None:
                        impact += ' The export crop will be paused. Exports will use the full working image.'
                    elif 'paused_export_crop' in self.job['project']:
                        impact += f' Restores the {self.export_frame.width} × {self.export_frame.height} px export crop.'
                hidden = self.job['project'].get('hidden_background_samples', ())
                if removed:
                    kept = len(fit[3])
                    impact += f' {kept} of {kept + removed} manual sky samples active'
                    if hidden:
                        active = set(fit[3])
                        restored = sum((x-crop.x, y-crop.y) in active for _, x, y in hidden)
                        impact += f' ({restored} restored, {removed} hidden).'
                    else:
                        impact += f' ({removed} hidden).'
                elif hidden:
                    impact += f' Restores all {len(fit[3])} manual sky samples.'
                self.impact.setText(impact)
        except ValueError as exc:
            self.apply.setEnabled(False)
            self.status.setText(str(exc))
            return
        finally:
            self.update_sample_overlay()
        self.apply.setEnabled(True)
        if not self.reference:
            self.status.setText('Drag to move or resize the selection. Middle-drag to pan.')
        elif self.mode.currentIndex() != 0:
            self.status.setText('Original image · Switch to Filtered to resume preview calculations.')
        elif crop in self.previews or self.reference[0] == crop:
            if crop in self.previews:
                self.previews.move_to_end(crop)
                pixels, limit = self.previews[crop]
                self.latest = crop, pixels
                self.latest_is_draft = limit == DRAFT_LIMIT
            else:
                self.latest = self.reference
                self.latest_is_draft = self.reference_is_draft
            self.redraw()
            if self.latest_is_draft:
                self.preview_limit = PREVIEW_LIMIT
                self.preview_status('Refining filtered preview…')
                self.timer.start(400)
            elif self.latest is self.reference:
                self.status.setText('Current filtered image')
            else:
                self.preview_status('Reusing filtered preview')
        else:
            # Skip a second pass if the draft would save little work.
            self.preview_limit = DRAFT_LIMIT if max(crop.shape) > 1.5*DRAFT_LIMIT else PREVIEW_LIMIT
            self.status.setText('Updating filtered preview…')
            self.timer.start(400)

    def start_preview(self):
        if self.mode.currentIndex() != 0 or self.pending_result is not None:
            return
        if self.thread or self.controls.drag:
            self.timer.start(100)
            return
        job = dict(self.job, preview_limit=self.preview_limit)
        self.thread = TaskThread(render_proposal, self.original, self.selected(), job, Event(), parent=self)
        if hasattr(self.parent(), 'status_log_window'):
            self.thread.diagnostic.connect(self.parent().status_log_window.enqueue, Qt.ConnectionType.QueuedConnection)
        self.thread.cancel = self.thread.args[-1]
        self.thread.revision = self.revision
        self.thread.finished.connect(self.finished_preview)
        self.thread.start()

    def finished_preview(self):
        thread, self.thread = self.thread, None
        thread.deleteLater()
        if self.pending_result is not None:
            self.done(self.pending_result)
        elif self.revision == thread.revision:
            if thread.error is None:
                crop = thread.args[1]
                self.latest = crop, thread.result
                self.latest_is_draft = self.preview_limit == DRAFT_LIMIT
                self.previews[crop] = thread.result, self.preview_limit
                self.previews.move_to_end(crop)
                if len(self.previews) > 3:
                    self.previews.popitem(last=False)
                self.redraw()
            if self.preview_limit == DRAFT_LIMIT:
                # A reduced canvas can be too small for the selected filters.
                # Still try the regular preview, keeping the last good pixels.
                self.preview_limit = PREVIEW_LIMIT
                self.preview_status('Refining filtered preview…')
                self.timer.start(400)
            elif thread.error is not None:
                self.status.setText(f'Preview unavailable — {thread.error}')
            else:
                self.preview_status('Approximate filtered preview')

    def done(self, result):
        if result == QDialog.DialogCode.Accepted and self.pending_result is None and not self.apply.isEnabled():
            return
        self.timer.stop()
        if self.thread:
            self.pending_result = result
            self.thread.cancel.set()
            self.setEnabled(False)
            return
        if result == QDialog.DialogCode.Accepted and self.previews:
            # Original mode allows moving back to a cached selection without
            # updating the visible filtered layer. Transfer only an exact hit.
            crop = self.selected()
            if crop != self.current:
                self.job['preview_backdrop'] = self.cached_backdrop(crop)
            if crop in self.previews:
                pixels, limit = self.previews[crop]
                self.latest = crop, pixels
                self.latest_is_draft = limit == DRAFT_LIMIT
        self.previews.clear()
        ask = not self.skip.isChecked()
        if result == QDialog.DialogCode.Accepted and ask != prompt_on_open():
            QSettings('Eclipse Image Processor', 'Source').setValue('askCrop', ask)
        super().done(result)
