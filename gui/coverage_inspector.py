"""Read-only, native-coordinate CoronaHDR inspection. No filter jobs are launched."""
from threading import Event
from weakref import proxy

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QGraphicsScene,
                               QGraphicsView, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from core.coverage_inspector import inspect, read_weights
from core.layer_engine import STACK_ORDER, VARIANTS
from .background_tasks import TaskThread
from .components import InWindowTooltips


# Dark gray is unreported, black is missing. Ordered colours run from violet to gold.
RAMP = np.column_stack([np.interp(np.linspace(0, 4, 256), np.arange(5), channel)
                        for channel in ((149, 69, 44, 131, 255), (78, 105, 171, 215, 220),
                                        (205, 207, 183, 136, 92))]).astype(np.uint8)
LEGENDS = {
    'counts': 'Contributing frames · violet 1 → gold {n}',
    'frame': 'Selected exposure in swept region · teal contributed · rust did not contribute',
    'diversity': 'Known shutter times · violet 1 → gold {t}',
    'unresolved': 'Orange unresolved saturation · teal observed · black other missing samples',
    'coverage': 'Teal ≥ half detector coverage · rust below half · violet swept',
    'support': 'Teal statistical input · amber target only · blue input only · gray excluded',
    'alpha': 'Native alpha · gray 0 · violet to gold up to 100% · before limb transition and opacity',
    'effective': 'Effective contributors · violet 1 → gold {n}',
    'short_share': 'Weight at ≤4 ms · violet 0% → gold 100%',
    'largest': 'Largest frame share · violet 0% → gold 100%',
}


def shutter(value):
    return 'unknown' if value is None else f'{value:g} s'


class MapView(QGraphicsView):
    sampled = Signal(int, int)

    def __init__(self, parent):
        super().__init__(parent)
        self.dialog = proxy(parent)
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMouseTracking(True)
        self.setAccessibleName('CoronaHDR map, drag to pan and scroll to zoom')
        self.pinned = None
        self.setBackgroundBrush(QColor('#12141a'))
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)

    def zoom(self, factor):
        if .01 < self.transform().m11()*factor <= 64:
            self.scale(factor, factor)

    def wheelEvent(self, event):
        self.zoom(1.3 if event.angleDelta().y() > 0 else 1/1.3)
        event.accept()

    def mousePressEvent(self, event):
        self.start = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if (event.position()-self.start).manhattanLength() < 4:
            pos = self.mapToScene(event.position().toPoint())
            if not self.sceneRect().contains(pos):
                return
            self.pinned = None if self.pinned else (round(pos.x()), round(pos.y()))
            self.sampled.emit(round(pos.x()), round(pos.y()))
            self.viewport().update()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if not self.pinned:
            pos = self.mapToScene(event.position().toPoint())
            self.sampled.emit(round(pos.x()), round(pos.y()))

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        d = self.dialog
        if d.data is None:
            return
        # Native centres lie at integer scene positions. Sample only the visible tile.
        area = rect.intersected(self.sceneRect())
        if area.isEmpty():
            return
        step = max(1, int(1/self.transform().m11()))
        x, y = max(0, int(area.left())), max(0, int(area.top()))
        x, y = x-x%step, y-y%step
        end_x, end_y = int(area.right()+1), int(area.bottom()+1)
        for row in range(y, end_y, 256*step):
            region = np.s_[row:min(end_y, row+256*step):step, x:end_x:step]
            rgb = d.colours(region)
            h, w = rgb.shape[:2]
            image = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format.Format_RGB888)
            painter.drawImage(QRectF(x-step/2, row-step/2, w*step, h*step), image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = d.data.params
        def pen(colour, dashed=False):
            line = QPen(QColor(colour))
            line.setCosmetic(True)
            line.setWidthF(1.4)
            if dashed:
                line.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(line)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if d.guides['Measured gap'].isChecked() and d.contour:
            pen('#ffffff')
            painter.drawPolygon(d.contour)
        if d.guides['Solar reference'].isChecked():
            pen('#ffdc5c', True)
            painter.drawEllipse(QPointF(p['sx'], p['sy']), p['sr'], p['sr'])
        track = d.data.history.track
        if d.guides['Lunar track'].isChecked():
            pen('#63eaff')
            for cx, cy, r in track.values():
                size = 2/self.transform().m11()
                painter.drawEllipse(QPointF(cx, cy), size, size)
            if d.frame.currentData() in track:
                cx, cy, r = track[d.frame.currentData()]
                painter.drawEllipse(QPointF(cx, cy), r, r)
                painter.drawEllipse(QPointF(cx, cy), 5/self.transform().m11(), 5/self.transform().m11())
        if self.pinned:
            pen('#ff73aa')
            size = 6/self.transform().m11()
            painter.drawEllipse(QPointF(*self.pinned), size, size)


class CoverageDialog(QDialog):
    def __init__(self, parent, original, crop, source, params, contour, engine):
        super().__init__(parent)
        self.setWindowTitle('CoronaHDR coverage and motion · Read only')
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(1080, 740)
        self.original, self.crop = original, crop
        self.data = self.weights = self.point = None
        self.contour = QPolygonF([QPointF(float(x), float(y)) for x, y in contour]) if contour is not None else None
        layout = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.body = QWidget()
        layout.addWidget(self.body, 1)
        self.body.hide()
        split = QHBoxLayout(self.body)
        split.setContentsMargins(0, 0, 0, 0)
        left = QVBoxLayout()
        split.addLayout(left, 1)
        bar = QHBoxLayout()
        left.addLayout(bar)
        self.mode = QComboBox()
        self.mode.setAccessibleName('Diagnostic map')
        self.mode.setToolTip('Choose a diagnostic map. Available maps depend on the source, retained weights and cached native layers.')
        bar.addWidget(self.mode, 1)
        self.view = MapView(self)
        self.view.sampled.connect(self.probe)
        for title, action, tip in [
            ('Limb', self.fit_limb, 'Fit the solar reference disk and its surroundings in the view.'),
            ('Full', self.fit_full, 'Fit the entire working image in the view.'),
            ('−', lambda: self.view.zoom(.5), 'Zoom out by a factor of two.'),
            ('+', lambda: self.view.zoom(2), 'Zoom in by a factor of two.'),
        ]:
            button = QPushButton(title)
            button.setToolTip(tip)
            button.setAutoDefault(False)
            button.clicked.connect(action)
            bar.addWidget(button)
        left.addWidget(self.view, 1)
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        left.addWidget(self.legend)
        overlays = QHBoxLayout()
        left.addLayout(overlays)
        self.guides = {}
        for label, colour, tip in [
            ('Measured gap', 'white', 'Trace the measured edge of the missing area when a contour is available.'),
            ('Solar reference', 'yellow', 'Show the solar center and radius settings as a dashed circle.'),
            ('Lunar track', 'cyan', 'Show lunar centers across exposures and the lunar disk for the selected frame when available.'),
        ]:
            box = QCheckBox(f'{label} · {colour}')
            box.setToolTip(tip)
            box.setChecked(True)
            box.toggled.connect(self.view.viewport().update)
            self.guides[label] = box
            overlays.addWidget(box)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(310)
        scroll.setMaximumWidth(360)
        split.addWidget(scroll)
        panel = QWidget()
        scroll.setWidget(panel)
        side = QVBoxLayout(panel)
        def label(text=''):
            item = QLabel(text)
            item.setTextFormat(Qt.TextFormat.PlainText)
            item.setWordWrap(True)
            item.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            side.addWidget(item)
            return item
        def selector(text, tip):
            combo = QComboBox()
            combo.setAccessibleName(text)
            combo.setToolTip(tip)
            caption = label(text)
            caption.setBuddy(combo)
            caption.setToolTip(tip)
            side.addWidget(combo)
            return combo
        self.summary = label()
        self.frame = selector('Exposure · integration order',
                              'Select a frame to inspect its contribution and lunar position in integration order.')
        self.geometry = label()
        self.layer = selector('Filter · current settings',
                              'Inspect support for a filter or ACHF variant. Native marks layers with cached alpha data.')
        self.support_note = label()
        self.readout = label()
        side.addStretch(1)
        self.load = QPushButton('Open retained weights…')
        self.load.setToolTip('Choose the matching CoronaHDR result folder containing master.fits and frame weight files.')
        self.load.setAutoDefault(False)
        self.load.clicked.connect(self.open_weights)
        side.addWidget(self.load)
        bottom = QHBoxLayout()
        layout.addLayout(bottom)
        navigation = QLabel('Scroll to zoom · Drag to pan · Click to pin or release a pixel')
        navigation.setToolTip('Move over the map to inspect a pixel. Click to keep its values in the readout, then click again to resume tracking.')
        bottom.addWidget(navigation, 1)
        self.close_button = QPushButton('Close')
        self.close_button.setToolTip('Close the inspector and cancel any inspection in progress. Your processing settings stay unchanged.')
        self.close_button.clicked.connect(self.reject)
        self.in_window_tooltips = InWindowTooltips(self)
        bottom.addWidget(self.close_button)
        self.start_job(inspect, original, crop, source, params, engine)

    def start_job(self, function, *args):
        self.cancel = Event()
        self.load.setEnabled(False)
        self.status.setText('Checking the retained weights…' if self.data else 'Reading coverage and native statistical support…')
        self.close_button.setText('Cancel and close')
        self.thread = TaskThread(function, *args, self.cancel, parent=self)
        self.thread.finished.connect(self.loaded)
        self.thread.start()

    def done(self, result):
        if self.thread is not None:
            self.cancel.set()
            self.status.setText('Stopping inspection…')
            return
        # Qt can defer deletion until a later event loop. Drop large maps now.
        self.data = self.weights = self.original = None
        super().done(result)

    def open_weights(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose the CoronaHDR result folder')
        if folder:
            self.start_job(read_weights, folder, self.original, self.crop, self.data.history)

    def loaded(self):
        job, self.thread = self.thread, None
        job.deleteLater()
        if self.cancel.is_set():
            self.reject()
            return
        self.close_button.setText('Close')
        if job.error is not None:
            message = 'Weights rejected' if self.data else 'Inspection unavailable'
            self.status.setText(message + ' · ' + (job.error or 'Invalid diagnostic data'))
            self.load.setEnabled(self.data is not None)
            return
        if self.data is None:
            self.data = job.result
            h = self.data.history
            self.view.setSceneRect(-.5, -.5, self.crop.width, self.crop.height)
            self.guides['Measured gap'].setEnabled(bool(self.contour))
            self.guides['Lunar track'].setEnabled(bool(h.track))
            for i, t, elapsed in h.frames:
                time = '' if elapsed is None else f' · +{elapsed:g} s'
                self.frame.addItem(f'#{i} · {shutter(t)}{time}', i)
            for name in STACK_ORDER:
                for variant in VARIANTS if name == 'achf' else (None,):
                    key = (name, variant)
                    text = (variant or name).replace('_', ' ').upper()
                    text = ('ACHF ' if variant else '') + text
                    self.layer.addItem(text + (' · native' if key in self.data.alpha else ''), key)
            if h.counts is not None:
                self.mode.addItem('Contributing frames', 'counts')
                self.mode.addItem('Exposure diversity', 'diversity')
                self.mode.addItem('Selected exposure', 'frame')
                self.load.setEnabled(True)
            self.mode.addItem('Detector coverage', 'coverage')
            if h.unresolved is not None:
                self.mode.addItem('Unresolved saturation', 'unresolved')
            if self.data.stats is not None:
                self.mode.addItem('Filter support', 'support')
            if self.data.alpha:
                self.mode.addItem('Native layer alpha', 'alpha')
            for combo in (self.mode, self.frame, self.layer):
                combo.currentIndexChanged.connect(self.refresh)
            self.body.show()
            self.swept_count = np.count_nonzero(h.swept) if h.swept is not None else None
            QTimer.singleShot(0, self, self.fit_limb)
        else:
            self.weights = job.result
            self.mode.addItem('Effective contributors', 'effective')
            self.mode.addItem('Largest weight share', 'largest')
            if self.weights.short_share is not None:
                self.mode.addItem('Short exposure share (≤4 ms)', 'short_share')
            self.mode.setCurrentIndex(self.mode.findData('effective'))
        self.refresh()

    def fit_limb(self):
        if self.data is None:  # A queued initial fit may follow an immediate close.
            return
        cx, cy, r = self.data.params['geometry_native']['reference']
        r *= 1.14
        self.view.fitInView(QRectF(cx-r, cy-r, 2*r, 2*r), Qt.AspectRatioMode.KeepAspectRatio)

    def fit_full(self):
        self.view.fitInView(self.view.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def refresh(self):
        h, p = self.data.history, self.data.params
        key = self.layer.currentData()
        n = len(h.frames)
        times = {t for _, t, _ in h.frames if t is not None}
        self.maxima = dict(counts=n, effective=n, diversity=len(times), largest=1, short_share=1, alpha=65535)
        scope = ('Retained weights verified · working image' if self.weights else
                 'Companion · counts only in the swept region · weight magnitudes unavailable')
        if self.thread is None:
            self.status.setText(scope + '  ' + h.warning)
        lines = [f'{n} frames · {len(times)} known shutter times' if n else 'Frame list unavailable',
                 f'Weight mode · {h.mode}']
        if self.swept_count is not None:
            lines.append(f'{self.swept_count:,} swept pixels in working image')
        if h.track:
            dx, dy, _ = np.ptp(list(h.track.values()), axis=0)
            lines.append(f'Track span · X {dx:.2f}   Y {dy:.2f} px')
        if any(t is None for _, t, _ in h.frames):
            lines.append('Missing shutter times omitted from diversity.')
        self.summary.setText('\n'.join(lines))
        sx, sy, sr = p['sx'], p['sy'], p['sr']
        lines = [f'Sun · {sx:.2f}, {sy:.2f}   R {sr:.2f} px']
        meta = self.original.metadata
        if meta['moon'] == meta['sun']:
            lines.append('Companion shares Sun and Moon estimate.')
        current = h.track.get(self.frame.currentData())
        if current:
            x, y, r = current
            lines.extend([f'Moon · {x:.2f}, {y:.2f}   R {r:.2f} px',
                          f'Moon − Sun · ΔX {x-sx:+.2f}   ΔY {y-sy:+.2f}   ΔR {r-sr:+.2f} px'])
        else:
            lines.append('No lunar fit for this exposure.')
        if self.contour:
            distance = np.array([np.hypot(pt.x()-sx, pt.y()-sy)-sr for pt in self.contour])
            lines.append(f'Gap − solar rim · {distance.min():+.2f} to {distance.max():+.2f} px')
        else:
            lines.append('No closed lunar gap measured.')
        self.geometry.setText('\n'.join(lines))
        note = (f"Boundary · {p['limb']['mode']} · coverage "
                + ('on' if p['limb']['coverage'] else 'off') + '\n')
        name, variant = key
        if name in ('nrgf', 'fnrgf', 'rhef'):
            note += f"Solar start · {p[name+'_rad']/10:g} R\n"
        if (name == 'achf' and variant != 'adaptive' or
                name == 'wow' and p.get('wow_mode') == 'ael_bilateral'):
            note += ('Separate AEL targets. ' if p.get('statistics_separate_ael') else 'AEL targets follow statistics. ')
        note += 'Eligibility before bin and neighbourhood tests. ' if self.data.stats is not None else 'Support unavailable. '
        note += 'Native alpha available.' if key in self.data.alpha else 'No matching native alpha cached.'
        self.support_note.setText(note)
        mode = self.mode.currentData()
        legend = LEGENDS[mode].format(n=n, t=len(times))
        if mode == 'alpha' and key not in self.data.alpha:
            legend = 'Choose a filter marked native to view its cached alpha.'
        if mode != 'unresolved':
            legend += '\nBlack missing · dark gray unreported or excluded'
        self.legend.setText(legend)
        if self.point is None and self.swept_count and h.used:
            y, x = divmod(int(h.positions[len(h.positions)//2]), self.crop.width)
            self.point = (x, y)
        if self.point:
            self.probe(*self.point)
        self.view.viewport().update()

    def colours(self, region):
        mode, key = self.mode.currentData(), self.layer.currentData()
        h = self.data.history
        observed = self.data.observed[region]
        rgb = np.full((*observed.shape, 3), (53, 56, 67), np.uint8)
        if mode == 'unresolved':
            rgb[:] = 0
            rgb[observed] = (35, 155, 151)
            rgb[h.unresolved[region]] = (238, 166, 70)
            return rgb
        if mode == 'frame' or (mode in ('counts', 'diversity') and self.weights is None):
            rows, cols = np.nonzero(h.swept[region])
            y, x = region
            flat = (rows*(y.step or 1) + y.start)*self.crop.width + cols*(x.step or 1) + x.start
            ids = h.positions.searchsorted(flat)
            if mode == 'frame':
                packed = h.used[self.frame.currentData()]
                used = (packed[ids//8] & (128 >> (ids % 8))) != 0
                rgb[rows, cols] = (174, 87, 50)
                rgb[rows[used], cols[used]] = (35, 155, 151)
            else:
                rgb[rows, cols] = self.ramp(mode, getattr(h, mode)[ids])
        elif mode == 'coverage':
            rgb[:] = (174, 87, 50)
            rgb[h.coverage[region]] = (35, 155, 151)
            if h.swept is not None:
                rgb[h.swept[region]] = (158, 95, 209)
        elif mode == 'support':
            stats, targets = self.data.support(key, region)
            rgb[targets] = (238, 166, 70)
            rgb[stats] = (75, 120, 221)
            rgb[stats & targets] = (35, 155, 151)
        else:
            values = self.data.alpha.get(key) if mode == 'alpha' else getattr(self.weights, mode)
            if values is not None:
                rgb = self.ramp(mode, values[region])
                if mode == 'short_share':
                    rgb[self.weights.counts[region] == 0] = (53, 56, 67)
        rgb[~observed] = 0
        return rgb

    def ramp(self, mode, tile):
        lower = 0 if mode in ('largest', 'alpha', 'short_share') else 1
        fraction = (tile.astype(np.float32)-lower)/max(1, self.maxima[mode]-lower)
        colours = RAMP[np.clip(np.rint(fraction*255), 0, 255).astype(np.uint8)]
        if mode != 'short_share':
            colours[tile == 0] = (53, 56, 67)
        return colours

    def probe(self, x, y):
        if not (0 <= x < self.crop.width and 0 <= y < self.crop.height):
            return
        self.point = x, y
        h = self.data.history
        lines = [f'Working pixel · {x}, {y}']
        if not self.crop.entire:
            lines.append(f'Original · {x+self.crop.x}, {y+self.crop.y}')
        lines.append('Detector ≥ half' if h.coverage[y, x] else 'Detector below half')
        if not self.data.observed[y, x]:
            lines.append('Missing sample')
            if h.unresolved is not None and h.unresolved[y, x]:
                lines.append('CoronaHDR reports unresolved saturation')
        elif h.swept is not None:
            lines.append('Swept by Moon' if h.swept[y, x] else 'Outside swept region')
        indices = h.contributors(y, x)
        if indices is not None or self.weights:
            a = self.weights or h
            pos = (y, x) if self.weights else h.position(y, x)
            lines.append(f'{a.counts[pos]} frames · {a.diversity[pos]} known shutter times')
            if indices is not None:
                times = sorted({t for i, t, _ in h.frames if i in indices and t is not None})
                lines.append(' · '.join(map(shutter, times)))
                lines.append('Selected exposure ' + ('contributed' if self.frame.currentData() in indices else 'did not contribute'))
            if self.weights and a.counts[y, x]:
                lines.append(f'Weight sum {a.total[y,x]:.5g} · effective {a.effective[y,x]:.2f}\nLargest share {a.largest[y,x]:.1%}')
                if a.short_share is not None:
                    lines.append(f'Weight at ≤4 ms {a.short_share[y,x]:.1%}')
        else:
            lines.append('Contributors unknown')
        key = self.layer.currentData()
        if self.data.stats is not None:
            stats, targets = self.data.support(key, np.s_[y:y+1, x:x+1])
            lines.append(('Statistical input' if stats.item() else 'Excluded from statistics') +
                         (' · target' if targets.item() else ' · no target'))
        if key in self.data.alpha:
            lines.append(f'Native alpha {self.data.alpha[key][y,x]/65535:.2%}')
        self.readout.setText('\n'.join(lines))
