"""Modeless prominence inspection. Display choices never enter the recipe."""
from PySide6.QtCore import QEvent, Qt, Signal, QSize
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QRegion
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget)

from .components import InWindowTooltips, ScrollSafeComboBox, ScrollSafeSlider


class RenderingButton(QPushButton):
    def __init__(self, title):
        super().__init__(title)
        self.setCheckable(True)

    def nextCheckState(self):
        # Radio behaviour on click, but allow project restore to uncheck Natural.
        self.setChecked(True)


class SaturationSlider(ScrollSafeSlider):
    colours = ()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.colours or not self.isEnabled():
            return
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                             QStyle.SubControl.SC_SliderHandle, self)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        for i, colour in enumerate(self.colours):
            stop = i/(len(self.colours)-1)
            gradient.setColorAt(1-stop if option.upsideDown else stop, QColor(*colour, 200))
        painter = QPainter(self)
        painter.setClipRegion(QRegion(self.rect()).subtracted(QRegion(handle)))
        painter.fillRect(2, (self.height()-3)//2, self.width()-4, 3, gradient)
        painter.end()


class _Canvas(QWidget):
    picked = Signal(int, int)

    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.scale = 1
        self.setCursor(Qt.CursorShape.CrossCursor)

    def display(self, pixels, scale):
        self.scale = scale
        if pixels is None:
            self.image = QImage()
            self.resize(1, 1)
        else:
            h, w = pixels.shape[:2]
            self.image = QImage(pixels.data, w, h, pixels.strides[0], QImage.Format.Format_RGB888)
            self.resize(w*scale, h*scale)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawImage(self.rect(), self.image)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.image.isNull():
            self.picked.emit(int(event.position().x()/self.scale), int(event.position().y()/self.scale))


class _Overview(QWidget):
    """Show the whole circle and navigate the magnified strip without scaling its data."""
    def __init__(self, area):
        super().__init__()
        self.area = area
        self.setAccessibleName('Full limb overview')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        bar = area.horizontalScrollBar()
        bar.valueChanged.connect(self.update)
        bar.rangeChanged.connect(self.update)

    def sizeHint(self):
        return QSize(360, 40)

    def paintEvent(self, event):
        image = self.area.widget().image
        if image.isNull():
            return
        painter = QPainter(self)
        painter.drawImage(self.rect(), image)
        bar = self.area.horizontalScrollBar()
        unit = self.width()/self.area.widget().width()
        painter.setPen(QColor('#ffbf40'))
        painter.drawRect(round(unit*bar.value()), 0, round(unit*bar.pageStep())-1, self.height()-1)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            bar = self.area.horizontalScrollBar()
            x = event.position().x()*self.area.widget().width()/self.width()
            bar.setValue(round(x-bar.pageStep()/2))


class ProminenceInspector(QDialog):
    refresh = Signal()
    native_requested = Signal()
    roles = ('Large', 'Small', 'Thin rim')
    modes = ('Corona', 'Original', 'Natural')

    def __init__(self, parent, *, fitted=False, circle=False):
        super().__init__(parent)
        self.setWindowTitle('Inspect prominences')
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(908, 560)
        self.proof = self.held = None
        self.pins = (None,)*3
        layout = QVBoxLayout(self)
        tools = QHBoxLayout()
        layout.addLayout(tools)
        tools.addWidget(QLabel('Hold to compare'))
        self.buttons = []
        for i, title in enumerate(self.modes):
            button = QPushButton(title)
            button.setToolTip(f'Hold to preview {title} in all regions and the limb strip. Release to return to the current view without changing the export.')
            button.pressed.connect(lambda index=i: self.compare(index))
            button.released.connect(self.compare)
            self.buttons.append(button)
            tools.addWidget(button)
        tools.addStretch()
        self.overlay = QCheckBox('Diagnostics')
        self.overlay.setToolTip('Show the selection, mask edge, missing data and display limits. See the legend for colors and HDR support.')
        self.overlay.toggled.connect(self.redraw)
        tools.addWidget(self.overlay)
        self.zoom = ScrollSafeComboBox()
        self.zoom.setToolTip('Magnify the inspection regions and the limb strip without changing the main preview.')
        self.zoom.setAccessibleName('Inspection zoom')
        for level in (1, 2, 4):
            self.zoom.addItem(f'{100*level}%', level)
        self.zoom.currentIndexChanged.connect(self.change_zoom)
        tools.addWidget(self.zoom)
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        self.legend.hide()
        layout.addWidget(self.legend)
        grid = QHBoxLayout()
        layout.addLayout(grid, 3)
        self.titles, self.areas = [], []
        for i, name in enumerate((*self.roles, 'Limb')):
            col = QVBoxLayout()
            title = QLabel(name)
            col.addWidget(title)
            area = QScrollArea()
            area.setAlignment(Qt.AlignmentFlag.AlignCenter)
            canvas = _Canvas()
            canvas.setAccessibleName(name)
            title.setToolTip('Click the strip to center the region selected under Place in.' if i == 3 else
                             'Click inside this region to recenter it. Auto regions clears all manual positions.')
            canvas.picked.connect(lambda x, y, slot=i: self.pick(slot, x, y))
            area.setWidget(canvas)
            col.addWidget(area)
            self.titles.append(title)
            self.areas.append(area)
            if i < 3:
                grid.addLayout(col, 1)
            else:
                layout.addLayout(col, 2)
        self.titles[3].setText('360° clockwise from right · sky above · click the strip to place a crop or the overview to scroll')
        self.overview = _Overview(self.areas[-1])
        self.overview.setToolTip('Click to scroll the limb strip to this position.')
        layout.addWidget(self.overview)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.path = ScrollSafeComboBox()
        self.path.setToolTip('Choose the boundary used to unwrap the limb strip. This leaves the processing boundary unchanged.')
        self.path.setAccessibleName('Inspection strip boundary')
        self.path.addItem('Active boundary', None)
        if fitted:
            self.path.addItem('Measured gap', 'contour')
            self.path.addItem('Fitted ellipse', 'ellipse')
            if circle:
                self.path.setCurrentIndex(1)
        self.path.setVisible(fitted)
        self.path.currentIndexChanged.connect(lambda _: self.refresh.emit())
        footer.addWidget(self.path)
        footer.addWidget(QLabel('Place in'))
        self.target = ScrollSafeComboBox()
        self.target.addItems(self.roles)
        self.target.setToolTip('Choose which region to replace when you click the limb strip.')
        self.target.setAccessibleName('Manual crop destination')
        footer.addWidget(self.target)
        auto = QPushButton('Auto regions')
        auto.setToolTip('Clear all three manual positions and let the inspector choose regions again.')
        auto.clicked.connect(self.auto_regions)
        footer.addWidget(auto)
        self.status = QLabel('Preparing views…')
        footer.addWidget(self.status, 1)
        self.native = QPushButton('Use native corona')
        self.native.setToolTip('Switch the main preview to 100% to inspect the corona at native resolution.')
        self.native.clicked.connect(lambda: self.native_requested.emit())
        self.native.hide()
        footer.addWidget(self.native)
        self.in_window_tooltips = InWindowTooltips(self)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def done(self, result):
        self.present(None)
        super().done(result)

    def auto_regions(self):
        self.pins = (None,)*3
        self.refresh.emit()

    def pick(self, slot, x, y):
        if self.proof is None:
            return
        if slot == 3:
            x, y = (int(a[y, x]) for a in self.proof['coordinates'])
            slot = self.target.currentIndex()
        else:
            cx, cy = self.proof['centres'][slot]
            x, y = cx+x-112, cy+y-96
        h, w = self.proof['shape']
        if 0 <= x < w and 0 <= y < h:
            pins = list(self.pins)
            pins[slot] = (x, y)
            self.pins = tuple(pins)
            self.refresh.emit()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowDeactivate and self.held is not None:
            self.compare()

    def compare(self, mode=None):
        self.held = mode
        self.redraw()

    def change_zoom(self):
        scale = self.zoom.currentData()
        for area in self.areas:
            old = area.widget().scale
            bars = (area.horizontalScrollBar(), area.verticalScrollBar())
            centres = [(bar.value()+bar.pageStep()/2)/old if bar.maximum() else extent/old/2
                       for bar, extent in zip(bars, (area.widget().width(), area.widget().height()))]
            if area is self.areas[-1]:
                centres[1] = 67
            area.widget().scale = scale
            area.widget().resize(area.widget().image.size()*scale)
            for bar, centre in zip(bars, centres):
                bar.setValue(round(centre*scale-bar.pageStep()/2))
        self.redraw()

    def present(self, proof):
        first = self.proof is None
        self.proof = proof
        self.redraw()
        if first and proof is not None:
            for area in self.areas[:3]:
                for bar in (area.horizontalScrollBar(), area.verticalScrollBar()):
                    bar.setValue(bar.maximum()//2)

    def redraw(self):
        data = self.proof
        diagnostic = self.overlay.isChecked() and self.held is None
        self.overview.update()
        self.legend.setVisible(diagnostic and data is not None)
        self.native.setVisible(bool(data and not data['native']))
        if data is None:
            self.status.setText('Waiting for composition…')
            for area in self.areas:
                area.widget().display(None, 1)
            return
        if diagnostic:
            hdr = 'Amber · limited HDR support' if data['support'] else 'No HDR exclusions supplied'
            self.legend.setText('Green · selection     Cyan · mask edge     Violet · missing or outside     '
                                + hdr + '     Red · display limit')
        mode = self.held if self.held is not None else (3 if diagnostic else 1+data['natural'])
        label = 'Diagnostics' if diagnostic else self.modes[mode]
        if mode == 2 and data.get('fine_tones'):
            label += ' · Fine tones'
        self.status.setText(label + (' · native' if data['native'] else ' · reduced corona'))
        for i, (area, views) in enumerate(zip(self.areas, data['views'])):
            area.widget().display(None if views is None else views[mode], self.zoom.currentData())
            if i < 3:
                centre = data['centres'][i]
                role = self.roles[i] + (' · manual' if self.pins[i] else '')
                self.titles[i].setText(role + (f'   {centre[0]}, {centre[1]}' if centre else ' · no candidate'))
