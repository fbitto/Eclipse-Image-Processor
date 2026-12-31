"""Shared sidebar controls, section widgets and in-window tooltips."""


from shiboken6 import isValid
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QMouseEvent, QPainter, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QAbstractScrollArea,
    QComboBox,
    QListView,
    QStyledItemDelegate,
    QSlider,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QToolTip,
    QStyle,
    QStyleOptionSlider,
    QStylePainter,
)


class StatusLabel(QLabel):
    """Report each distinct status even while its text is clipped."""

    text_changed = Signal(str)

    def setText(self, text):
        if text != self.text():
            super().setText(text)
            self.setToolTip(text)
            self.text_changed.emit(text)


def _scroll_sidebar(widget, event):
    """Forward wheel/trackpad motion without editing a parameter, even with focus."""
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QAbstractScrollArea):
            viewport = parent.viewport()
            forwarded = QWheelEvent(
                QPointF(viewport.mapFromGlobal(event.globalPosition().toPoint())),
                event.globalPosition(), event.pixelDelta(), event.angleDelta(),
                event.buttons(), event.modifiers(), event.phase(), event.inverted(),
                event.source(),
            )
            QApplication.sendEvent(viewport, forwarded)
            event.accept()
            return
        parent = parent.parentWidget()
    event.ignore()


class ScrollSafeSlider(QSlider):
    """A slider edited by dragging or keyboard; the wheel scrolls its panel."""

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange and hasattr(self, 'value_label'):
            self.value_label.setEnabled(self.isEnabled())
            self.title_label.setEnabled(self.isEnabled())

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.NoButton:
            # A release can be lost when the window or mouse grab changes.
            # Clear Qt's pressed control before accepting another drag.
            if self.isSliderDown() or self.repeatAction() != QSlider.SliderAction.SliderNoAction:
                release = QMouseEvent(
                    QEvent.Type.MouseButtonRelease, event.position(),
                    event.globalPosition(), Qt.MouseButton.LeftButton,
                    Qt.MouseButton.NoButton, event.modifiers(),
                )
                super().mouseReleaseEvent(release)
                self.setSliderDown(False)
            event.ignore()
            return
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        default = self.property('reset_value')
        if default is not None and event.button() == Qt.MouseButton.LeftButton:
            self.setValue(max(self.minimum(), min(self.maximum(), default)))
            self.sliderReleased.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        _scroll_sidebar(self, event)


class OpacitySlider(ScrollSafeSlider):
    """Keep percentage values canonical; pointer travel follows opacity = x**1.5."""

    def _position_option(self):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        option.subControls = QStyle.SubControl.SC_SliderGroove | QStyle.SubControl.SC_SliderHandle
        option.minimum, option.maximum = 0, 10000
        option.sliderPosition = option.sliderValue = round(10000*(self.value()/100)**(2/3))
        return option

    def paintEvent(self, event):
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_Slider, self._position_option())

    def _move_to(self, point):
        option = self._position_option()
        style = self.style()
        groove = style.subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                      QStyle.SubControl.SC_SliderGroove, self)
        handle = style.subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                      QStyle.SubControl.SC_SliderHandle, self)
        span = max(1, groove.width()-handle.width())
        position = round(point.x()-groove.x()-handle.width()/2-self._drag_offset)
        tick = QStyle.sliderValueFromPosition(0, 10000, position, span, option.upsideDown)
        self.setValue(round(100*(tick/10000)**1.5))

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        option = self._position_option()
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                            QStyle.SubControl.SC_SliderHandle, self)
        self._drag_offset = event.position().x()-handle.center().x() if handle.contains(event.position().toPoint()) else 0
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.setSliderDown(True)
        self._move_to(event.position())
        event.accept()

    def mouseMoveEvent(self, event):
        if self.isSliderDown() and event.buttons() & Qt.MouseButton.LeftButton:
            self._move_to(event.position())
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self._move_to(event.position())
            self.setSliderDown(False)
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class ScrollSafeComboBox(QComboBox):
    """Keep sidebar scrolling from changing the selected algorithm."""

    def __init__(self, parent=None):
        super().__init__(parent)
        # Avoid the native popup's light top/bottom frame on the dark sidebar.
        self.setStyleSheet("QComboBox { combobox-popup: 0; }")
        view = QListView(self)
        view.setFrameShape(QFrame.Shape.NoFrame)
        view.setItemDelegate(QStyledItemDelegate(view))
        view.setStyleSheet("""
            QListView {
                background-color: #282828;
                color: #eeeeee;
                font-size: 11px;
                border: none;
                outline: 0;
            }
            QListView::item { padding: 6px 10px; border: none; }
            QListView::item:selected {
                background-color: #505050;
                color: #ffffff;
            }
        """)
        self.setView(view)


    def wheelEvent(self, event):
        _scroll_sidebar(self, event)


class InWindowTooltips(QObject):
    """Opaque child overlay: no native tooltip window or cross-app overlap."""

    class Panel(QWidget):
        def paintEvent(self, event):
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor("#151a21"))
            painter.setPen(QColor("#8796a8"))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.panel = self.Panel(window)
        self.panel.setObjectName("inWindowTooltip")
        self.panel.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.panel.setAutoFillBackground(False)
        self.label = QLabel(self.panel)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("QLabel { color: #f5f7fa; background: transparent; border: none; font-size: 12px; font-weight: normal; }")
        self.panel.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.panel.hide)
        self.hover_delay_ms = 800
        self.hover_timer = QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self._show_pending)
        self.pending_widget = None
        self.pending_position = None
        # Hidden dialogs (especially the persistent log) need only their own
        # Show event. Listen for child hover events while the window is open.
        window.installEventFilter(self)

    def _cancel_hover(self):
        self.hover_timer.stop()
        self.timer.stop()
        self.pending_widget = None
        self.panel.hide()

    def _schedule(self, widget, position):
        if widget is self.pending_widget:
            return
        self._cancel_hover()
        if widget.toolTip():
            self.pending_widget = widget
            self.pending_position = position
            self.hover_timer.start(self.hover_delay_ms)

    def _show_pending(self):
        widget = self.pending_widget
        if widget is not None and isValid(widget) and widget.isVisible():
            self.show_text(widget, self.pending_position)

    def show_text(self, widget, position):
        text = widget.toolTip()
        if not text:
            return
        width = min(420, max(1, self.window.width()-24))
        self.label.setFixedWidth(max(1, width-22))
        self.label.setText(text)
        height = min(self.window.height()-24,
                     self.label.heightForWidth(self.label.width())+18)
        self.panel.resize(width, max(24, height))
        self.label.setGeometry(11, 9, width-22, self.panel.height()-18)
        point = widget.mapTo(self.window, position)
        x = min(max(12, point.x()+12), self.window.width()-width-12)
        y = point.y()+20
        if y+self.panel.height() > self.window.height()-12:
            y = point.y()-self.panel.height()-16
        y = min(max(12, y), self.window.height()-self.panel.height()-12)
        self.panel.move(x, y)
        self.panel.raise_()
        self.panel.show()
        self.timer.start(10000)

    def detach(self):
        self._cancel_hover()
        self.window.removeEventFilter(self)
        QApplication.instance().removeEventFilter(self)

    def eventFilter(self, watched, event):
        # Qt can still deliver events while PySide is clearing the wrapper
        # during dialog destruction.
        if not hasattr(self, 'window') or not isValid(self.window) or not isValid(self.panel):
            return False
        kind = event.type()
        if watched is self.window and kind == QEvent.Type.Show:
            self.window.removeEventFilter(self)
            QApplication.instance().installEventFilter(self)
        elif watched is self.window and kind == QEvent.Type.Hide:
            QApplication.instance().removeEventFilter(self)
            self.window.installEventFilter(self)
        if kind in (QEvent.Type.ToolTip, QEvent.Type.Enter):
            # A parented dialog needs its own overlay, in its own coordinates.
            if not isinstance(watched, QWidget) or watched.window() is not self.window:
                return False
            if kind == QEvent.Type.ToolTip:
                QToolTip.hideText()
                self._schedule(watched, event.pos())
                event.accept()
                return True
            self._schedule(watched, watched.mapFromGlobal(QCursor.pos()))
        if kind == QEvent.Type.Leave and watched is self.pending_widget:
            self._cancel_hover()
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.Wheel,
                    QEvent.Type.ApplicationDeactivate):
            self._cancel_hover()
        if watched is self.pending_widget and kind == QEvent.Type.Hide:
            self._cancel_hover()
        if watched is self.window and kind in (QEvent.Type.Hide, QEvent.Type.Resize,
                                               QEvent.Type.Move, QEvent.Type.WindowDeactivate,
                                               QEvent.Type.Leave):
            self._cancel_hover()
        return False


PANEL_CONTENT_STYLE = """
    QWidget { background: #383838; border-radius: 0; }
    QComboBox { color: #dddddd; background: #333333; border: 1px solid #494949;
                border-radius: 2px; padding: 3px 6px; font-size: 11px; combobox-popup: 0; }
    QComboBox::drop-down { background: transparent; border: none; width: 16px; }
"""

BUTTON_STYLE = """
    QPushButton { background: #3c3c3c; color: #dddddd; border: 1px solid #555555;
                  border-radius: 3px; padding: 4px 6px; font-size: 11px; font-weight: 500; }
    QPushButton:hover { background: #494949; border-color: #777777; }
    QPushButton:pressed, QPushButton:checked { background: #575757; border-color: #999999; }
    QPushButton:disabled { background: #303030; color: #777777; border-color: #444444; }
"""


CHECKBOX_STYLE = """
                QCheckBox {
                    background: transparent;
                    color: #a0a0a0;
                    font-size: 11px;
                    font-weight: 600;
                    spacing: 5px;
                }
                QCheckBox:hover {
                    color: #ffffff;
                }
                QCheckBox::indicator {
                    width: 13px;
                    height: 13px;
                    border-radius: 2px;
                    border: 1px solid #888888;
                    background-color: #303030;
                }
                QCheckBox::indicator:hover {
                    border: 1px solid #aaaaaa;
                    background-color: #3a3a3a;
                }
                QCheckBox::indicator:checked {
                    background-color: #e5a00d;
                    border: 1px solid #f5b025;
                }
            """


class _SectionButton(QPushButton):
    """Keep mouse focus for shortcuts, but draw the underline only for keyboard users."""

    keyboard_focus = False

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() in (Qt.FocusReason.TabFocusReason,
                                                  Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def mousePressEvent(self, event):
        self.keyboard_focus = False
        super().mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.keyboard_focus and self.hasFocus():
            painter = QPainter(self)
            painter.fillRect(0, self.height() - 1, self.width(), 1, QColor("#80bfff"))


class CollapsibleSection(QWidget):
    """Collapsible UI container with optional filter enable/bypass checkbox."""

    toggled_active = Signal(bool)

    def __init__(
        self,
        title: str,
        has_checkbox: bool = False,
        is_expanded: bool = True,
        is_active: bool = True,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.title_text = title
        self.has_checkbox = has_checkbox
        self.is_expanded = is_expanded

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 2, 0, 2)
        main_layout.setSpacing(2)

        self.header_frame = QFrame()
        self.header_frame.setStyleSheet("QFrame { background: #303030; border: none; border-bottom: 1px solid #202020; }")
        header_layout = QHBoxLayout(self.header_frame)
        header_layout.setContentsMargins(8, 4, 8, 4)
        header_layout.setSpacing(6)

        self.toggle_btn = _SectionButton()
        self.toggle_btn.setToolTip(f"Show or hide the controls for {title}.")
        self.toggle_btn.setFlat(True)
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.setStyleSheet("QPushButton { color: #dddddd; background: transparent; border: none; text-align: left; font-size: 12px; font-weight: 500; padding: 2px 0; }"
                                      "QPushButton:hover { background: #414141; }")
        self.toggle_btn.clicked.connect(self.toggle_expanded)
        header_layout.addWidget(self.toggle_btn, stretch=1)

        if self.has_checkbox:
            self.chk_active = QCheckBox("Active")
            self.chk_active.setToolTip(f"Include {title} in the image. Turning it off keeps your settings.")
            self.chk_active.setChecked(is_active)
            self.chk_active.setCursor(Qt.CursorShape.PointingHandCursor)
            self.chk_active.setStyleSheet(CHECKBOX_STYLE)
            self.chk_active.toggled.connect(self._on_active_toggled)
            header_layout.addWidget(self.chk_active)
        else:
            self.chk_active = None

        main_layout.addWidget(self.header_frame)

        self.content_widget = QWidget()
        self.content_widget.setStyleSheet(PANEL_CONTENT_STYLE)
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(8, 6, 8, 8)
        self.content_layout.setSpacing(2)
        self.content_widget.setVisible(self.is_expanded)
        # Note: We do NOT disable content_widget initially, even if not active.
        # Users should be able to configure filter parameters before enabling the filter.

        main_layout.addWidget(self.content_widget)
        self._update_header_text()

    def _update_header_text(self):
        arrow = "▼" if self.is_expanded else "▶"
        self.toggle_btn.setChecked(self.is_expanded)
        self.toggle_btn.setAccessibleName(self.title_text)
        self.toggle_btn.setText(f"{arrow}  " + self.title_text.replace("&", "&&"))

    def toggle_expanded(self):
        self.is_expanded = not self.is_expanded
        self.content_widget.setVisible(self.is_expanded)
        self._update_header_text()

    def _on_active_toggled(self, checked: bool):
        """Handle checkbox toggle. Sliders remain enabled for configuration."""
        # Note: We do NOT disable content_widget when unchecked.
        # This allows users to adjust filter parameters even when the filter is inactive.
        # The pipeline will skip disabled filters anyway.
        self.toggled_active.emit(checked)

    def is_filter_active(self) -> bool:
        if self.has_checkbox and self.chk_active is not None:
            return self.chk_active.isChecked()
        return True


class FilterGroup(CollapsibleSection):
    """Sidebar group whose expansion belongs to the window, not the recipe."""

    def __init__(self, title, expanded):
        super().__init__(title, is_expanded=expanded)
        self.header_frame.setStyleSheet("QFrame { background: #393939; border: none; }")
        self.content_widget.setStyleSheet("")
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(4)
        self.toggle_btn.setStyleSheet(self.toggle_btn.styleSheet() +
                                      "QPushButton { font-size: 11px; font-weight: 600; }")
        self.count = QLabel()
        self.count.setToolTip('Active layers still apply when this group is closed. Expand the group to see which layers are active.')
        self.header_frame.layout().addWidget(self.count)

    def toggle_expanded(self):
        super().toggle_expanded()
        self.refresh_count()

    def watch_filters(self):
        for section in self.findChildren(CollapsibleSection):
            section.toggled_active.connect(self.refresh_count)
        self.refresh_count()

    def refresh_count(self):
        active = sum(section.is_filter_active() for section in self.findChildren(CollapsibleSection)
                     if section.has_checkbox and not section.isHidden())
        text = f"{active} active" if active and not self.is_expanded else ""
        self.count.setText(text)
        self.count.setVisible(bool(text))
        self.toggle_btn.setAccessibleDescription(text)
