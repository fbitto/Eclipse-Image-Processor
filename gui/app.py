"""Main application window: EclipseProcessorApp."""

import os
from typing import Optional, Tuple

import cv2
import numpy as np
from PySide6.QtCore import QThread, QTime, QTimer, Signal, Qt, QSignalBlocker
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QStyledItemDelegate,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from config import APP_VERSION, CPU_CORES
from core.filter_worker import FilterWorker
from core.filter_settings import MGN
from core.pipeline import prepare_parameters
from core.presentation import PresentationCache, composition_settings
from core.layer_engine import engine_for
from gui.background_tasks import TaskThread, half_resolution, load_source, render_snapshot
from gui.export_worker import ExportThread
from gui.image_view import ImageView
from gui.background_controls import BackgroundExtraction
from core.colour import set_luminosity
from core.result_cache import parameter_signature
from core.export_paths import export_paths, protect_source, available_export_path
from core.project_settings import MissingSourceImage, read_settings, write_settings
from gui.project_settings import capture_settings, restore_settings, validate_settings, initialize_filter_defaults, reset_filter_defaults, apply_basic_starter
from gui.filter_controls import add_controls, collect_controls, add_advanced_mode, add_achf_variants, collect_achf_variants, add_layer_opacities
from gui.ui_levels import build_achf_cards, add_ui_levels, apply_ui_level, update_dse_visibility
from gui.components import BUTTON_STYLE, CHECKBOX_STYLE, CollapsibleSection, InWindowTooltips, ScrollSafeComboBox, StatusLabel
from gui.factories import (
    create_filter_group,
    create_slider,
    update_slider_display,
    create_slider_float,
    create_stepper_input,
    create_dyadic_slider,
)
from utils.helpers import application_icon_path, recommended_radial_bins


class EclipseProcessorApp(QMainWindow):
    """Main application window for solar eclipse processing."""

    request_processing_signal = Signal(np.ndarray, dict)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Eclipse Image Processor v{APP_VERSION}")
        self.resize(1180, 780)
        self.setMinimumSize(960, 600)
        self.setAcceptDrops(True)

        self.setWindowIcon(QIcon(application_icon_path()))

        self.raw_image: Optional[np.ndarray] = None
        self.processed_image: Optional[np.ndarray] = None
        self.full_raw_image: Optional[np.ndarray] = None
        self.preview_image: Optional[np.ndarray] = None
        self.source_path: Optional[str] = None
        self.full_source_rgb: Optional[np.ndarray] = None
        self.original_source_rgb: Optional[np.ndarray] = None
        self._display_reference_source = None
        self._display_bounds = None
        self._colour_cache = None
        self._preview_colour_cache = None
        self._colour_revision = 0
        self._half_cache = None
        self._half_source = None
        self._half_thread = None
        self._half_calculate = False
        self._full_cache = None
        self._export_thread = None
        self._load_thread = None
        self._geometry_thread = None
        self._presentation_thread = None
        self._presentation_request = None
        self._native_display_revision = None
        self._native_filter_revision = None
        self._presentation_revision = 0
        self._preview_ready_status = None
        self._closing = False
        self._running_half_job = False
        self._running_full_job = False
        self._running_signature = None
        self._running_full_source = None
        self.preview_scale: float = 1.0
        self.show_original_mode: bool = False
        self.auto_calculate: bool = True
        self.is_processing: bool = False
        self.has_pending_request: bool = False
        # Only one worker job runs at a time; revisions reject obsolete results
        # while cooperative cancellation stops superseded work at safe checkpoints.
        self._preview_revision = 0
        self._running_revision = None
        self._running_image = None
        self._pending_manual = False
        self.recalculation_timer = QTimer(self)
        self.recalculation_timer.setSingleShot(True)
        self.recalculation_timer.setInterval(650)
        self.recalculation_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.recalculation_timer.timeout.connect(self.dispatch_pipeline_request)
        self.presentation_timer = QTimer(self)
        self.presentation_timer.setSingleShot(True)
        self.presentation_timer.setInterval(100)
        self.presentation_timer.timeout.connect(self.render_matrix_to_screen)

        self.persistent_thread = QThread()
        self.filter_worker = FilterWorker()
        self.filter_worker.moveToThread(self.persistent_thread)
        self.request_processing_signal.connect(self.filter_worker.process_pipeline)
        self.filter_worker.finished.connect(self.on_processing_finished)
        self.filter_worker.failed.connect(self.on_processing_failed)
        self.filter_worker.cancelled.connect(self.on_processing_cancelled)
        self.persistent_thread.finished.connect(self._finish_close)
        self.persistent_thread.start()

        self.background=BackgroundExtraction(self)
        self._build_ui()
        initialize_filter_defaults(self)
        for checkbox in self.findChildren(QCheckBox):
            checkbox.setStyleSheet(CHECKBOX_STYLE)
            checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
        for button in self.findChildren(QPushButton):
            if not button.isFlat():
                button.setStyleSheet(BUTTON_STYLE)
        self.in_window_tooltips = InWindowTooltips(self)

    def _build_ui(self):
        """Build the main user interface."""
        main_widget = QWidget()
        main_widget.setObjectName("centralWidget")
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        viewer_panel=QWidget()
        viewer_layout=QVBoxLayout(viewer_panel)
        viewer_layout.setContentsMargins(0,0,0,0)
        viewer_layout.setSpacing(6)
        zoom_row=QHBoxLayout()
        view_label=QLabel('View:')
        view_label.setToolTip('Choose how much of the image to see and which resolution to use for preview calculations.')
        zoom_row.addWidget(view_label)
        self.zoom_buttons=QButtonGroup(self)
        self.zoom_buttons.setExclusive(True)
        for label,zoom in (('Fit',None),('50%',.5),('100%',1),('200%',2)):
            button=QPushButton(label)
            button.setCheckable(True)
            button.setEnabled(False)
            button.setToolTip('Fit the complete image; subsequent edits use fast processing unless Full-resolution preview is checked.' if zoom is None else
                              ('Calculate filters at half the original width and height, even with Full-resolution preview on. Drag to pan.' if zoom == .5 else f'Show each original pixel at {zoom} × {zoom} physical screen pixels. Drag to pan. This view uses full-resolution filters.'))
            button.clicked.connect(lambda checked,zoom=zoom:self.set_preview_zoom(zoom))
            self.zoom_buttons.addButton(button,0 if zoom is None else int(100*zoom))
            zoom_row.addWidget(button)
        self.zoom_buttons.button(0).setChecked(True)
        zoom_row.addStretch()
        self.lbl_view_state=QLabel('Open an image')
        self.lbl_view_state.setToolTip('Shows the current view and whether the native-resolution preview is ready.')
        zoom_row.addWidget(self.lbl_view_state)
        self.zoom_toolbar=QWidget()
        self.zoom_toolbar.setLayout(zoom_row)
        view_header=QHBoxLayout()
        view_header.addWidget(self.zoom_toolbar,stretch=1)
        self.btn_cancel_export=QPushButton('Cancel export')
        self.btn_cancel_export.setToolTip('Cancel at the next safe checkpoint. An active write may finish in temporary storage. Cancellation is available until the app begins publishing the export files.')
        self.btn_cancel_export.clicked.connect(self.cancel_export)
        self.btn_cancel_export.hide()
        view_header.addWidget(self.btn_cancel_export)
        viewer_layout.addLayout(view_header)
        self.image_label=ImageView()
        self.image_label.circle_center_requested.connect(self.on_circle_center_requested)
        self.image_label.view_changed.connect(self._update_view_scale_label)
        self.image_label.setToolTip('Fit shows the whole frame. 50% uses half-resolution calculations. At 100% and 200%, drag, scroll or use the arrow keys to pan across native detail. Ctrl-click (Command-click on macOS) moves the reference disk center.')
        viewer_layout.addWidget(self.image_label,stretch=1)
        main_layout.addWidget(viewer_panel,stretch=3)

        right_container = QWidget()
        self.control_sidebar = right_container
        right_container.setFixedWidth(380)
        right_container.setStyleSheet("background-color: #2b2b2b; border-radius: 6px;")
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(6, 6, 6, 6)
        right_layout.setSpacing(6)

        top_header_panel = QFrame()
        top_header_panel.setStyleSheet("QFrame { background-color: #303030; border: 1px solid #3c3c3c; border-radius: 4px; }")
        top_header_layout = QVBoxLayout(top_header_panel)
        top_header_layout.setContentsMargins(10, 8, 10, 8)
        top_header_layout.setSpacing(6)

        self.status_label = StatusLabel()
        self.status_label.setStyleSheet("color: #9cdcfe; font-weight: bold; font-size: 11px;")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.btn_copy_status = QPushButton("Copy")
        self.btn_copy_status.setAccessibleName("Copy status message")
        self.btn_copy_status.setToolTip("Copy the full status message to the clipboard.")
        self.btn_copy_status.clicked.connect(lambda: QApplication.clipboard().setText(self.status_label.text()))
        self.status_log_window = QDialog(self)
        self.status_log_window.setWindowTitle("Status Log")
        self.status_log_window.resize(720, 400)
        self.status_log = QPlainTextEdit()
        self.status_log.setReadOnly(True)
        self.status_log.setMaximumBlockCount(1000)
        QVBoxLayout(self.status_log_window).addWidget(self.status_log)
        self.status_label.text_changed.connect(self._append_status_log)
        self.status_label.setText(f"Status: Ready ({CPU_CORES} CPU cores available)")
        self.btn_status_log = QPushButton("Log")
        self.btn_status_log.setToolTip("Review recent status messages from this session. The log keeps up to 1,000 lines.")
        self.btn_status_log.clicked.connect(self._show_status_log)
        status_row = QHBoxLayout()
        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.btn_copy_status)
        status_row.addWidget(self.btn_status_log)
        top_header_layout.addLayout(status_row)

        btn_row = QHBoxLayout()
        self.btn_load = QPushButton("Open Image / Settings")
        self.btn_load.setToolTip('Open an image or a saved settings JSON. You can also drop one file onto the window. If the original image has moved, the app asks you to locate it.')
        self.btn_load.clicked.connect(self.load_image_action)
        btn_row.addWidget(self.btn_load)

        self.btn_compare = QPushButton("View Original")
        self.btn_compare.setCheckable(True)
        self.btn_compare.setToolTip('Compare with the working input. This bypasses filters, dark structure enhancement, Neutral color grade including RGB alignment and gradient correction, and the prominence layer. Background equalization, exposure and presentation stay active. Toggle a single correction to isolate its effect.')
        self.btn_compare.toggled.connect(self.toggle_compare_mode)
        btn_row.addWidget(self.btn_compare)

        self.btn_auto_calc = QPushButton("Auto Calculate")
        self.btn_auto_calc.setCheckable(True)
        self.btn_auto_calc.setChecked(True)
        self.btn_auto_calc.setToolTip('Update the preview automatically after you pause for 650 ms while editing geometry or filter settings. Turn off to choose when to Calculate.')
        self.btn_auto_calc.clicked.connect(self.toggle_auto_calc_mode)
        btn_row.addWidget(self.btn_auto_calc)

        self.btn_recalc = QPushButton("🔄")
        self.btn_recalc.setFixedSize(32, 26)
        self.btn_recalc.setToolTip('Apply the current settings to the preview. The app reuses unchanged filter layers and queues your latest settings if a calculation is already running.')
        self.btn_recalc.clicked.connect(self.dispatch_pipeline_request)
        self.btn_recalc.setVisible(False)
        btn_row.addWidget(self.btn_recalc)

        top_header_layout.addLayout(btn_row)
        self.chk_verify_preview = QCheckBox('Full-resolution preview')
        self.chk_verify_preview.setChecked(False)
        self.chk_verify_preview.setToolTip('Calculate at full resolution in Fit view. Select 100% or 200% to inspect native detail. The 50% view always calculates at half resolution. Export can reuse matching full-resolution layers.')
        self.chk_verify_preview.toggled.connect(self.dispatch_pipeline_request_if_auto)
        view_header.insertWidget(1,self.chk_verify_preview)
        right_layout.addWidget(top_header_panel)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        control_panel = QWidget()
        control_panel.setStyleSheet("background-color: transparent;")
        control_layout = QVBoxLayout(control_panel)
        control_layout.setContentsMargins(2, 2, 6, 2)
        control_layout.setSpacing(6)

        scroll_area.setWidget(control_panel)
        right_layout.addWidget(scroll_area, stretch=1)
        main_layout.addWidget(right_container)

        self.lbl_input_linearity = QLabel()
        self.lbl_input_linearity.setToolTip('Choose the input type based on how the image was prepared. Declaring a type leaves the source pixel values as loaded.')
        self.lbl_input_linearity.setWordWrap(False)
        self.lbl_input_linearity.setStyleSheet("color: #e5a00d; font-size: 11px;")
        self.lbl_input_linearity.setVisible(False)
        self.preparation_layout=create_filter_group('PREPARATION',control_layout)
        self._build_geometry_section(self.preparation_layout)
        self.background.build(self.preparation_layout)
        from .nxt_controls import build_nxt
        build_nxt(self, self.preparation_layout)
        self._build_filters_section(control_layout)
        add_layer_opacities(self)
        for section in (self.sec_nrgf, self.sec_nafe, self.sec_fnrgf, self.sec_mgn, self.sec_wow, self.sec_rhef,
                        self.sec_tangential, self.sec_larson_sekanina, self.sec_achf):
            for slider in section.findChildren(QSlider):
                if slider.property("mix_only"):
                    continue
                slider.valueChanged.connect(
                    lambda value, section=section, slider=slider: self.on_filter_slider_released(section, slider.property("achf_variant")))
        build_achf_cards(self)
        self._build_presentation_section(control_layout)
        input_label=QLabel('Input type')
        input_label.setToolTip(self.combo_input_state.toolTip())
        self.preparation_layout.insertWidget(0,input_label)
        self.preparation_layout.insertWidget(1,self.combo_input_state)
        self.preparation_layout.insertWidget(2,self.lbl_input_linearity)
        add_advanced_mode(self, top_header_layout)
        self.chk_advanced.toggled.connect(self._update_prominence_mode)
        self._update_prominence_mode()
        self.sl_wow_scales.valueChanged.connect(lambda _: self.update_wow_controls())
        self.update_wow_controls()
        add_ui_levels(self,top_header_layout)
        section_help = {
            self.sec_geo: "Set the disk center and reference radius in native image pixels for radial filtering and the circle overlay.",
            self.sec_nrgf: "Normalizing Radial Graded Filter. Reduce the radial brightness falloff using a model fitted to rings around the disk. Rings without support stay transparent in this Multiply layer.",
            self.sec_nafe: "Noise-adaptive fuzzy equalization. Enhance local contrast using a noise estimate. Expert offers control over the noise estimate and neighborhood size.",
            self.sec_fnrgf: "Fourier Normalizing Radial Gradient Filter. Model brightness and contrast around each ring so the radial correction can adapt to angular structure.",
            self.sec_mgn: "Multi-scale Gaussian Normalization. Bring out local detail at several sizes and mix it with a global brightness curve.",
            self.sec_wow: "Wavelets Optimized Whitening. Balance the contrast of fine and broad structures. Noise controls can suppress weak variations, including faint detail.",
            self.sec_rhef: "Radial Histogram Equalization. Adjust contrast using each pixel’s brightness rank at its distance from the reference disk center.",
            self.sec_tangential: "Reveal detail across angles around the disk by subtracting a locally smoothed angular background. The detail layer includes both brighter and darker departures.",
            self.sec_larson_sekanina: "Reveal rotational detail by comparing the image with copies rotated in both directions around the reference disk center. The result blends in Linear Light.",
            self.sec_achf: "Extract fine detail from the working image. Adaptive uses opposite neighbor pairs. The AEL variants work on log-luminance.",
        }
        for section, description in section_help.items():
            expand_help = " Click to expand or collapse the controls."
            if section.chk_active is not None:
                expand_help += " Use the checkbox to activate the filter."
                section.chk_active.setToolTip(description + " Turn the filter on or off while keeping its settings.")
            section.toggle_btn.setToolTip(description + expand_help)

    def _build_geometry_section(self, layout: QVBoxLayout):
        """Build the solar disk geometry section."""
        self.sec_geo = CollapsibleSection("SOLAR DISK GEOMETRY", has_checkbox=False, is_expanded=True)
        coord_layout = QHBoxLayout()
        self.txt_x = create_stepper_input(
            "Center X:", "0", coord_layout, "Solar center in native pixels from the left edge. Centers radial filters and atmospheric color sampling. RGB alignment uses the lunar boundary.",
            on_change_callback=self.dispatch_pipeline_request_if_auto
        )
        self.txt_y = create_stepper_input(
            "Center Y:", "0", coord_layout, "Solar center in native pixels from the top edge. Centers radial filters and atmospheric color sampling. RGB alignment uses the lunar boundary.",
            on_change_callback=self.dispatch_pipeline_request_if_auto
        )
        self.txt_r = create_stepper_input(
            "Radius R:", "300", coord_layout, "Solar reference radius in native pixels. Sets radial filter distances, the disk overlay and the atmospheric color sampling region. A stacked lunar gap can differ from the solar disk.",
            on_change_callback=self.dispatch_pipeline_request_if_auto
        )
        self.sec_geo.content_layout.addLayout(coord_layout)

        self.lbl_scale_info = QLabel("Scale: 1.0x (100% resolution)")
        self.lbl_scale_info.setToolTip('Pipeline scale describes the image used for preview calculations. Display scale describes its on-screen size. Enter center and radius in original-image pixels.')
        self.lbl_scale_info.setStyleSheet("color: #aaaaaa; font-size: 10px;")
        self.sec_geo.content_layout.addWidget(self.lbl_scale_info)

        self.txt_x.textChanged.connect(self.trigger_circle_redraw)
        self.txt_y.textChanged.connect(self.trigger_circle_redraw)
        self.txt_r.textChanged.connect(self.trigger_circle_redraw)
        for field in (self.txt_x, self.txt_y, self.txt_r):
            field.textChanged.connect(self._on_geometry_changed)

        self.btn_auto_moon = QPushButton("Auto-detect Lunar Disk")
        self.btn_auto_moon.setToolTip('Re-estimate the reference disk and reset the lunar boundary to automatic. A missing-data gap is only an estimate of the solar disk.')
        self.btn_auto_moon.clicked.connect(self.auto_detect_moon_action)
        detection_row = QHBoxLayout()
        detection_row.addWidget(self.btn_auto_moon, 1)
        self.btn_disk_overlay = QPushButton('Disk overlay')
        self.btn_disk_overlay.setCheckable(True)
        self.btn_disk_overlay.setChecked(True)
        self.btn_disk_overlay.setToolTip('Show solar reference (yellow), lunar reference (blue), missing-data contour (white) and ellipse (cyan). Viewport only.')
        self.btn_disk_overlay.toggled.connect(self.image_label.set_disk_overlay_visible)
        detection_row.addWidget(self.btn_disk_overlay)
        self.sec_geo.content_layout.addLayout(detection_row)
        from .limb_controls import LimbControls
        self.limb = LimbControls()
        self.limb.inspect.clicked.connect(self._inspect_inner_limit)
        self.limb.overlays_changed.connect(self.trigger_circle_redraw)
        self.limb.changed.connect(self._on_limb_changed)
        self.sec_geo.content_layout.addWidget(self.limb)
        layout.addWidget(self.sec_geo)

    def _build_filter_statistics(self, layout: QVBoxLayout):
        """Build shared statistical support controls outside disk geometry."""
        self.chk_statistics_lunar = QCheckBox('Exclude lunar guard from statistics')
        self.chk_statistics_lunar.setChecked(True)
        self.chk_statistics_lunar.setToolTip('The selected lunar boundary always limits the filter layers. Enable this to add a statistics-only guard. A supported model can still produce output at observed pixels. AEL ACHF and guided WOW follow their original support rules unless Experimental AEL support separation is enabled.')
        self.chk_statistics_separate_ael=QCheckBox('Experimental AEL support separation')
        self.chk_statistics_separate_ael.setToolTip('For AEL ACHF and guided WOW, use positive observed pixels for local filter responses and apply statistical exclusions to model fitting and display statistics. NAFE uses its own support rules. Basic enables this for newly opened images.')
        self.chk_statistics_separate_ael.toggled.connect(self.on_ael_support_changed)
        layout.addWidget(self.chk_statistics_separate_ael)
        self.chk_statistics_bright = QCheckBox('Exclude bright limb samples from statistics')
        self.chk_statistics_bright.setToolTip('Omit the brightest pixels near the limb when estimating filter statistics. Set the intensity percentile and the outer radius below. The separate prominence layer uses its own selection mask.')
        for checkbox in (self.chk_statistics_lunar, self.chk_statistics_bright):
            checkbox.toggled.connect(self.dispatch_pipeline_request_if_auto)
            layout.addWidget(checkbox)
        self.sl_statistics_guard, _ = create_slider_float('Lunar guard (native px)', 0, 640, 0, 10., layout,
            tooltip='Widen the area skipped in filter statistics beyond the lunar boundary. Enter the width in native pixels. Zero adds no extra margin.', on_release_callback=self.dispatch_pipeline_request_if_auto)
        self.sl_statistics_percentile, _ = create_slider_float('Bright-limb percentile', 900, 1000, 995, 10., layout,
            tooltip='Exclude samples brighter than this percentile within the limb ring. Lower values omit more bright samples. At 100, none are omitted.', on_release_callback=self.dispatch_pipeline_request_if_auto)
        self.sl_statistics_outer, _ = create_slider_float('Limb annulus outer radius', 11, 30, 15, 10., layout,
            tooltip='Set the outer boundary for bright-sample exclusion in reference disk radii. The range starts at the limb (1 R).', on_release_callback=self.dispatch_pipeline_request_if_auto)
        for slider in (self.sl_statistics_guard, self.sl_statistics_percentile, self.sl_statistics_outer):
            slider.valueChanged.connect(self.dispatch_pipeline_request_if_auto)
        self.chk_statistics_lunar.toggled.connect(self.sl_statistics_guard.setEnabled)
        self.sl_statistics_guard.setEnabled(self.chk_statistics_lunar.isChecked())
        for slider in (self.sl_statistics_percentile, self.sl_statistics_outer):
            self.chk_statistics_bright.toggled.connect(slider.setEnabled)
            slider.setEnabled(self.chk_statistics_bright.isChecked())

    def _build_filters_section(self, layout: QVBoxLayout):
        """Build radial, multiscale and sharpening filter sections."""
        self.filter_settings_layout = create_filter_group('FILTER STATISTICS & NORMALIZATION', layout)
        self._build_filter_statistics(self.filter_settings_layout)
        radial_group = create_filter_group("RADIAL ENHANCEMENT", layout)
        self.sec_nrgf = CollapsibleSection("NRGF", has_checkbox=True, is_expanded=False, is_active=False)
        self.sl_nrgf_rad, _ = create_slider_float(
            'Inner radius (R)', 0, 25, 0, 10., self.sec_nrgf.content_layout,
            tooltip='Zero follows the selected lunar boundary. Positive values add a solar cutoff in reference radii. Only supported rings contribute.',
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_nrgf))
        self.sl_nrgf_bin_px, _ = create_slider_float(
            'Ring width (native px)', 5, 320, 20, 10., self.sec_nrgf.content_layout,
            tooltip='Width of the rings used to measure radial brightness and spread, in original-image pixels. Wider rings include more samples. Fast preview scales the ring width down.',
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_nrgf))
        self.combo_nrgf_statistics = ScrollSafeComboBox()
        self.combo_nrgf_statistics.addItems(['Median / MAD (AEL)', 'Mean / STD'])
        self.combo_nrgf_statistics.setToolTip('Choose median and scaled median absolute deviation for an estimate less sensitive to outliers, or mean and standard deviation for the original NRGF statistics. Both use a continuous radial profile fitted to observed pixels.')
        self.combo_nrgf_statistics.currentIndexChanged.connect(lambda _: self.on_filter_slider_released(self.sec_nrgf))
        self.sec_nrgf.content_layout.addWidget(self.combo_nrgf_statistics)
        self.sec_nrgf.toggled_active.connect(self.on_filter_toggled)
        radial_group.addWidget(self.sec_nrgf)
        self.sec_fnrgf = CollapsibleSection("FNRGF", has_checkbox=True, is_expanded=False, is_active=False)
        self.sl_fnrgf_ord, _ = create_slider(
            "Fourier order", 1, 24, 6, self.sec_fnrgf.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_fnrgf),
            tooltip="Highest angular Fourier harmonic in the annular brightness and spread models. Higher orders follow finer angular variations; they do not guarantee additional real detail."
        )
        self.sl_fnrgf_seg, _ = create_dyadic_slider(
            "Angular segments", 4, 10, 4, self.sec_fnrgf.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_fnrgf),
            tooltip="Divide each ring into this many angular sectors. The minimum is the smallest power of two that allows at least twice the Fourier order plus one sector."
        )
        self.sl_fnrgf_cut, _ = create_slider(
            "Remove coefficients", 0, 7, 0, self.sec_fnrgf.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_fnrgf),
            tooltip="Remove this many highest-order model coefficients. Zero retains them all; the maximum is Fourier order + 1."
        )
        def sync_fnrgf_limits(_=None):
            order = self.sl_fnrgf_ord.value()
            self.sl_fnrgf_cut.setMaximum(order + 1)
            exponent = (2 * order).bit_length()
            self.sl_fnrgf_seg.setMinimum(exponent)
            if self.sl_fnrgf_seg.value() < exponent:
                self.sl_fnrgf_seg.setValue(exponent)

        self.sl_fnrgf_ord.valueChanged.connect(sync_fnrgf_limits)
        sync_fnrgf_limits()
        self.sl_fnrgf_rad, _ = create_slider(
            "Inner radius (R)", 5, 25, 10, self.sec_fnrgf.content_layout,
            divisor=10,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_fnrgf),
            tooltip="Start FNRGF at this multiple of the reference disk radius. Basic starts at 1 R. This boundary changes filter coverage, not source validity or the separate prominence mask."
        )
        self.sl_fnrgf_rmax, _ = create_slider(
            "Outer radius (R)", 15, 60, 30, self.sec_fnrgf.content_layout,
            divisor=10,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_fnrgf),
            tooltip="Stop FNRGF at this multiple of the reference disk radius. Basic starts at 12.6 R; other first-load defaults reach the farthest image corner. Check the boundary on images with different framing."
        )
        self.sl_fnrgf_rmax.setMinimum(self.sl_fnrgf_rad.value() + 1)
        self.sl_fnrgf_rad.valueChanged.connect(
            lambda value: self.sl_fnrgf_rmax.setMinimum(value + 1))
        self.sl_fnrgf_bin_px, _ = create_slider(
            "Ring width (native px)", 1, 32, 4, self.sec_fnrgf.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_fnrgf),
            tooltip="Annular width in native image pixels. Basic starts at 2 px; Standard/Expert first-load defaults use 4 px. With Log spacing, this is the inner-ring width and outer rings grow wider. Fast preview rescales the bins approximately; inspect native output for banding."
        )

        w_row = QHBoxLayout()
        w_lbl = QLabel("Spread estimator")
        w_lbl.setFixedWidth(126)
        w_lbl.setStyleSheet("color: #aaa; font-size: 11px;")
        self.combo_fnrgf_width = ScrollSafeComboBox()
        self.combo_fnrgf_width.addItems(["STD", "MAD"])
        self.combo_fnrgf_width.setCurrentIndex(1)
        self.combo_fnrgf_width.setToolTip("Estimate angular-sector spread using standard deviation or scaled median absolute deviation (MAD). MAD reduces sensitivity to outliers. The brightness model uses sector means, with a radial-centering correction in Continuous/Revised mode.")
        self.combo_fnrgf_width.currentIndexChanged.connect(lambda _: self.on_filter_slider_released(self.sec_fnrgf))
        w_lbl.setToolTip(self.combo_fnrgf_width.toolTip())
        w_row.addWidget(w_lbl)
        w_row.addWidget(self.combo_fnrgf_width)
        self.sec_fnrgf.content_layout.addLayout(w_row)

        b_row = QHBoxLayout()
        b_lbl = QLabel("Radial spacing")
        b_lbl.setFixedWidth(126)
        b_lbl.setStyleSheet("color: #aaa; font-size: 11px;")
        self.combo_fnrgf_binning = ScrollSafeComboBox()
        self.combo_fnrgf_binning.addItems(["Linear", "Log"])
        self.combo_fnrgf_binning.setCurrentIndex(1)
        self.combo_fnrgf_binning.setToolTip("Linear bins have equal radial widths. Log-spaced bins are finer near the inner boundary and wider farther out.")
        self.combo_fnrgf_binning.currentIndexChanged.connect(lambda _: self.on_filter_slider_released(self.sec_fnrgf))
        b_lbl.setToolTip(self.combo_fnrgf_binning.toolTip())
        b_row.addWidget(b_lbl)
        b_row.addWidget(self.combo_fnrgf_binning)
        self.sec_fnrgf.content_layout.addLayout(b_row)

        self.sl_fnrgf_mask, _ = create_slider(
            "Limb protection (%)", 0, 100, 0, self.sec_fnrgf.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_fnrgf),
            tooltip="Fade the FNRGF layer near the limb, between 0.95 and 1.05 disk radii. At 0% the filter applies normally. At 100% the layer is fully transparent at the limb and fades back in toward either edge of the band."
        )
        self.sec_fnrgf.toggled_active.connect(self.on_filter_toggled)
        radial_group.addWidget(self.sec_fnrgf)

        histogram_group = create_filter_group("RADIAL HISTOGRAM EQUALIZATION", layout)
        self.sec_rhef = CollapsibleSection("RHEF", has_checkbox=True, is_expanded=False, is_active=False)
        self.combo_rhef_mode = ScrollSafeComboBox()
        self.combo_rhef_mode.addItem("Legacy / compatible", "legacy")
        self.combo_rhef_mode.addItem("Continuous global", "continuous")
        self.combo_rhef_mode.setCurrentIndex(1)
        self.combo_rhef_mode.setToolTip("Legacy ranks samples independently within rings. Continuous global interpolates positive log-intensity quantiles across populated neighboring rings. Undefined layer output stays transparent, preserving the underlying presentation.")
        self.combo_rhef_mode.currentIndexChanged.connect(lambda _: self.on_filter_slider_released(self.sec_rhef))
        self.sec_rhef.content_layout.addWidget(self.combo_rhef_mode)
        self.sl_rhef_rad, _ = create_slider(
            "Application Radius (disk radii)", 0, 100, 10, self.sec_rhef.content_layout,
            divisor=10,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_rhef),
            tooltip="Start RHEF at this multiple of the reference disk radius. Regions without a supported radial distribution remain transparent in the layer."
        )
        self.sl_rhef_upsilon, _ = create_slider(
            "Lower-tail Upsilon", 1, 500, 35, self.sec_rhef.content_layout,
            divisor=100,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_rhef),
            tooltip="Values below 1 bring ranks closer to mid-gray. Values above 1 push them toward black or white. At 1, ranks stay unchanged. Editing in Standard links both tails. In Expert, unlink them to adjust only the lower tail here."
        )
        self.sl_rhef_bin, _ = create_slider(
            "Ring Width (native px)", 5, 100, 10, self.sec_rhef.content_layout,
            divisor=10,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_rhef),
            tooltip="Annular width in original-image pixels; scaled down for preview. Sparse preview rings may remain undefined."
        )
        self.sec_rhef.toggled_active.connect(self.on_filter_toggled)
        histogram_group.addWidget(self.sec_rhef)

        self.sec_nafe = CollapsibleSection('NAFE (AEL)', has_checkbox=True, is_expanded=False, is_active=False)
        self.sec_nafe.toggled_active.connect(self.on_filter_toggled)
        nafe_note = QLabel('Linear HDR input. Fast preview is approximate; export recalculates at native resolution. Noise and window controls are in Expert.')
        nafe_note.setWordWrap(True)
        nafe_note.setToolTip('NAFE reads the shared linear HDR. Preview scales the window and twelve internal Gaussians together. Local equalization still differs after resampling; inspect native results before choosing opacity.')
        self.sec_nafe.content_layout.addWidget(nafe_note)
        histogram_group.addWidget(self.sec_nafe)

        multiscale_group = create_filter_group("MULTI-SCALE / WAVELETS", layout)
        self.sec_mgn = CollapsibleSection("MGN", has_checkbox=True, is_expanded=False, is_active=False)
        self.sl_mgn_gam, _ = create_slider(
            "Gamma", 1, 100, MGN.gamma, self.sec_mgn.content_layout,
            divisor=10,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_mgn),
            tooltip="Set the brightness curve for the global MGN component. Above 1 brightens faint tones, below 1 darkens them, and 1 keeps the response linear. Global weight controls how much of this component is used."
        )
        self.sl_mgn_k, _ = create_slider(
            "Factor k", 0, 500, MGN.k, self.sec_mgn.content_layout,
            divisor=100,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_mgn),
            tooltip="Local MGN contrast factor, from 0 to 5. Larger values make normalized local differences more pronounced before compression; they can also emphasize noise."
        )
        self.sl_mgn_h, _ = create_slider(
            "Global Weight h", 0, 100, MGN.h, self.sec_mgn.content_layout,
            divisor=100,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_mgn),
            tooltip="Global gamma-image weight, from 0 to 1. At 0, use local multiscale normalization; at 1, use the global gamma image. Layer opacity controls its contribution."
        )
        self.sl_mgn_trunc, _ = create_slider(
            "Kernel Truncation (Sigmas)", 1, 6, MGN.truncate, self.sec_mgn.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_mgn),
            tooltip="Set how far each Gaussian blur reaches, in standard deviations. Higher values retain more of the kernel and can take longer."
        )
        self.sec_mgn.toggled_active.connect(self.on_filter_toggled)
        multiscale_group.addWidget(self.sec_mgn)

        self.sec_wow = CollapsibleSection("WOW", has_checkbox=True, is_expanded=False, is_active=False)
        self.sl_wow_scales, _ = create_slider(
            "Native wavelet scales", 0, 10, 0, self.sec_wow.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_wow),
            tooltip="Choose how many wavelet scales WOW uses. More scales include broader detail. Auto uses eight for AEL and up to ten for the other modes, depending on image size. Fast preview approximates the native scale sizes."
        )
        self.sl_wow_scales.setProperty("zero_label", "Auto")
        update_slider_display(self.sl_wow_scales)
        self.sl_wow_denoise = []
        for scale in range(10):
            slider, _ = create_slider(
                f"Denoise Scale {scale+1} (sigma)", 0, 100, 0,
                self.sec_wow.content_layout,
                divisor=10,
                on_release_callback=lambda: self.on_filter_slider_released(self.sec_wow),
                tooltip="Standard/watroo modes: noise-significance threshold in sigma units for this native-resolution band. Fast preview shifts thresholds with its spatial bands. Zero disables thresholding; higher values suppress more weak detail. Noise is estimated from the current input, with approximate thresholds on masked inputs."
            )
            self.sl_wow_denoise.append(slider)
        self.combo_wow_bilateral = ScrollSafeComboBox()
        self.combo_wow_bilateral.addItems(["Standard WOW (observed support)", "watroo bilateral (observed support)", "AEL edge-aware (guided)"])
        self.combo_wow_bilateral.setToolTip('Choose Standard for wavelet whitening, watroo bilateral to limit mixing across intensity differences, or AEL edge-aware for guided weighting with symmetric observed pixel pairs. Inspect faint detail at native resolution because even AEL can reverse local contrast.')
        self.combo_wow_bilateral.setCurrentIndex(1)
        self.combo_wow_bilateral.currentIndexChanged.connect(lambda _: self.on_filter_slider_released(self.sec_wow))
        self.combo_wow_bilateral.currentIndexChanged.connect(lambda _: self.update_wow_controls())
        self.sec_wow.content_layout.addWidget(self.combo_wow_bilateral)
        self.sec_wow.toggled_active.connect(self.on_filter_toggled)
        multiscale_group.addWidget(self.sec_wow)

        sharpening_group = create_filter_group("SHARPENING", layout)
        self.sec_tangential = CollapsibleSection("TANGENTIAL DETAIL", has_checkbox=True, is_expanded=False, is_active=False)
        self.sec_tangential.toggled_active.connect(self.on_filter_toggled)
        sharpening_group.addWidget(self.sec_tangential)

        self.sec_larson_sekanina = CollapsibleSection("LARSON-SEKANINA", has_checkbox=True, is_expanded=False, is_active=False)
        self.sl_larson_sekanina_str, _ = create_slider(
            "Gain (%)", 0, 200, 10, self.sec_larson_sekanina.content_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_larson_sekanina),
            tooltip="Gain scales the signed residual before Linear Light clipping; opacity controls the mixture after clipping.")
        self.sec_larson_sekanina.toggled_active.connect(self.on_filter_toggled)
        sharpening_group.addWidget(self.sec_larson_sekanina)

        self.sec_achf = CollapsibleSection("ACHF", has_checkbox=True, is_expanded=False, is_active=False)
        self.combo_achf_variant = ScrollSafeComboBox()
        self.combo_achf_variant.addItem("Adaptive circular", "adaptive")
        self.combo_achf_variant.addItem("AEL · ISO 01", "ael_iso_01")
        self.combo_achf_variant.addItem("AEL · ISO 04", "ael_iso_04")
        self.combo_achf_variant.addItem("AEL · Angular", "ael_angular_4")
        self.combo_achf_variant.setToolTip('Choose which ACHF controls to show. Each variant keeps its own settings, opacity and Active checkbox. Active AEL variants contribute independent Overlay layers.')
        self.sec_achf.content_layout.addWidget(self.combo_achf_variant)
        self.achf_adaptive_panel = QWidget()
        adaptive_layout = QVBoxLayout(self.achf_adaptive_panel)
        adaptive_layout.setContentsMargins(0,0,0,0)
        self.sec_achf.content_layout.addWidget(self.achf_adaptive_panel)
        self.sl_achf_kernel, _ = create_slider(
            "Support Radius (preview px)", 10, 200, 20, adaptive_layout,
            divisor=10,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_achf,"adaptive"),
            tooltip="Adaptive ACHF neighborhood radius in preview pixels; scales to native pixels for full-resolution preview and export. Larger radii extract broader detail and increase computation. Use native preview to judge the result."
        )
        self.sl_achf_boost, _ = create_slider(
            "Contrast Gain", 0, 50, 20, adaptive_layout,
            divisor=10,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_achf,"adaptive"),
            tooltip="Scale adaptive ACHF detail from 0 to 5; zero gives a neutral layer. Compatible applies gain after ring encoding; Revised applies it inside the bounded contrast curve. Higher gain increases noise as well as detail. Opacity controls the final mixture."
        )
        self.sl_achf_threshold, _ = create_slider(
            "Neighbor contrast threshold (%)", 0, 200, 10, adaptive_layout,
            on_release_callback=lambda: self.on_filter_slider_released(self.sec_achf,"adaptive"),
            tooltip="Maximum difference relative to the mean absolute intensity of each neighbor pair; both opposite neighbors must pass. Valid for signed/zero observations. At 200% there is no intensity-based rejection; missing samples and region boundaries still apply."
        )
        for slider in self.achf_adaptive_panel.findChildren(QSlider):
            slider.setProperty("achf_variant","adaptive")
        add_achf_variants(self)
        self.sec_achf.toggled_active.connect(self.on_filter_toggled)
        sharpening_group.addWidget(self.sec_achf)
        add_controls(self)

    def _build_color_grade_controls(self):
        self.chk_neutral_grade = QCheckBox('Neutral color grade')
        self.chk_neutral_grade.setToolTip('Balance sky and inner corona separately. Check Background Gradient samples even when equalization is off. For linear RGB, enable this grade to adjust channel alignment and directional color casts in preview and export.')
        self.appearance_layout.addWidget(self.chk_neutral_grade)
        self.sl_corona_temperature, _ = create_slider('Corona temperature', -100, 100, 0,
            self.appearance_layout, tooltip='Shift the corona toward cooler colors with negative values or warmer colors with positive values. Zero uses the neutral reference from the inner corona.')
        self.sl_sky_temperature, _ = create_slider('Sky temperature', -100, 100, 0,
            self.appearance_layout, tooltip='Shift the sky toward blue with negative values or sunset gold with positive values. Zero uses the neutral sky estimate from Background Gradient samples.')
        self.sl_sky_level, _ = create_slider('Sky level (%)', 60, 140, 100,
            self.appearance_layout, tooltip='Adjust the estimated sky contribution. Below 100% darkens it, above 100% brightens it, and 100% keeps the fitted sky brightness.')
        self.chk_rgb_alignment = QCheckBox('RGB channel alignment')
        self.chk_rgb_alignment.setToolTip('Reduce colored fringes near the Moon by shifting red and blue relative to green. Requires linear RGB. The shifts apply only to the color grade. Missing pixels and the separate original prominence layer stay in place. Check at 100% zoom.')
        self.appearance_layout.addWidget(self.chk_rgb_alignment)
        self.btn_estimate_rgb = QPushButton('Estimate from image')
        self.btn_estimate_rgb.setToolTip('Replace all four offsets using detail 7–25 native pixels outside the selected lunar ellipse or circle. EIP skips missing patches. Weak detail, inconsistent fits or shifts over 2 px leave your values unchanged. Click again after changing the boundary.')
        self.btn_estimate_rgb.clicked.connect(self._estimate_rgb)
        self.appearance_layout.addWidget(self.btn_estimate_rgb)
        self.sl_rgb_offsets = []
        for channel in ('Red', 'Blue'):
            for axis, positive, negative in (('X', 'right', 'left'), ('Y', 'down', 'up')):
                slider, _ = create_slider(f'{channel} {axis} (px)', -500, 500, 0,
                    self.appearance_layout, divisor=100,
                    tooltip=f'Shift {channel.lower()} relative to green. Positive moves {positive}, negative moves {negative}. Enter -5 to +5 native pixels in 0.01 px steps. For a quarter pixel {positive}, enter 0.25.')
                self.sl_rgb_offsets.append(slider)
        self.chk_atmospheric_gradient = QCheckBox('Atmospheric color gradient')
        self.chk_atmospheric_gradient.setToolTip('Reduce a broad color cast, such as a blue upper corona and yellow lower corona. EIP measures linear RGB above the fitted sky at 1.15–1.65 solar radii. Natural color differences can also fade. Compare with this option off.')
        self.appearance_layout.addWidget(self.chk_atmospheric_gradient)
        self.sl_gradient_strength, _ = create_slider('Strength (%)', 0, 100, 100,
            self.appearance_layout, tooltip='Start low and increase until the color cast weakens. At 0% the correction is off. At 100% EIP applies the maximum correction it estimated. The effect fades from 2 to 3 solar radii.')
        self.sl_gradient_angle, _ = create_slider('Axis (°)', -90, 90, 0,
            self.appearance_layout, tooltip='Choose the direction in which color changes. Use 0° for top to bottom and ±90° for left to right. Positive angles tilt the lower end right, negative angles left. EIP estimates which end is bluer.')
        for toggle in (self.chk_rgb_alignment, self.chk_atmospheric_gradient):
            toggle.toggled.connect(self._on_neutral_grade_changed)
        for slider in (*self.sl_rgb_offsets, self.sl_gradient_strength, self.sl_gradient_angle):
            slider.valueChanged.connect(lambda _: self.presentation_timer.start(100))
        self.chk_neutral_grade.setEnabled(False)
        self.chk_neutral_grade.setChecked(True)
        for slider in (self.sl_corona_temperature, self.sl_sky_temperature, self.sl_sky_level):
            slider.valueChanged.connect(lambda _: self.presentation_timer.start(100))
        self.chk_neutral_grade.toggled.connect(self._on_neutral_grade_changed)
        self._on_neutral_grade_changed()

    def _build_presentation_section(self, layout: QVBoxLayout):
        """Build the shared PSB/JPEG presentation controls above export options."""
        psb_group = create_filter_group('APPEARANCE', layout)
        self.appearance_layout=psb_group
        # 16-bit PSB bases shared by the fast view and the native view.
        self._presentation_cache = PresentationCache()
        self.sl_psb_exposure, self.lbl_psb_exposure = create_slider(
            'Exposure (EV)', -600, 600, 0, psb_group,
            divisor=100, formatter=None,
            tooltip='Adjust exposure relative to the automatic scale. +1 EV doubles exposure and −1 EV halves it before the tone curve. Applies to the PSB presentation preview and to TIFF, JPEG and layered exports. Double-click the slider to reset to 0 EV.')
        self.sl_psb_exposure.valueChanged.connect(self._on_psb_exposure_changed)
        self._build_color_grade_controls()
        self.sl_dark_structure_amount, _ = create_slider(
            'Dark structures (DSE)', 0, 99, 0, psb_group, divisor=100,
            tooltip='Darken detail below a locally smoothed background to reveal dark coronal structures. Zero turns the effect off. It can deepen noise and limb artifacts, so inspect it at full resolution. Layered exports include a separate dark-structure layer.')
        self.sl_dark_structure_layers, _ = create_slider(
            'DSE layers (native scale)', 1, 12, 8, psb_group,
            tooltip='Choose the spatial scale used to estimate the local background. Higher values include broader dark structures. The scale refers to the native image, and fast preview approximates it.')
        self.sl_dark_structure_iterations, _ = create_slider(
            'DSE iterations', 1, 10, 1, psb_group,
            tooltip='Repeat the darkening on the same selected detail. Start with one pass and increase for a stronger effect.')
        for slider in (self.sl_dark_structure_amount, self.sl_dark_structure_layers, self.sl_dark_structure_iterations):
            slider.valueChanged.connect(lambda _: self.presentation_timer.start(100))
        self.sl_dark_structure_amount.valueChanged.connect(lambda _: update_dse_visibility(self))
        self.chk_prominences = QCheckBox('Original prominences and chromosphere')
        self.chk_prominences.setEnabled(False)
        self.chk_prominences.setToolTip('Restore prominences and chromosphere from the original RGB using a red-excess mask. RGB alignment and atmospheric color correction leave this layer unchanged. Adjust its exposure and saturation separately. Layered exports include the masked layer.')
        psb_group.addWidget(self.chk_prominences)
        self.sl_prominence_exposure, _ = create_slider(
            'Prominences (EV)', -300, 500, 0, psb_group, divisor=100,
            tooltip='Set exposure for the original prominence layer before its highlight curve. −1 EV halves exposure and +1 EV doubles it. Expert supports −3 to +5 EV.')
        # Keep one recipe value; the Basic editor never clamps a saved negative exposure.
        self.prominence_exposure_basic, _ = create_slider(
            'Prominences (EV)', 0, 500, 0, psb_group, divisor=100,
            tooltip='Basic and Standard prominence exposure from 0 to +5 EV. Expert also permits negative exposure.')
        self.lbl_prominence_ev_retained = QLabel()
        self.lbl_prominence_ev_retained.setWordWrap(True)
        self.lbl_prominence_ev_retained.setToolTip('A saved negative prominence exposure remains active in Basic and Standard. Move this slider to choose a nonnegative value, or use Expert to edit the negative value.')
        self.lbl_prominence_ev_retained.setStyleSheet('color: #aaaaaa; font-size: 10px;')
        psb_group.addWidget(self.lbl_prominence_ev_retained)
        self.sl_prominence_contrast, _ = create_slider(
            'Prominence contrast', 10, 40, 20, psb_group, divisor=20,
            tooltip='Change tonal separation in the prominence layer. Below 1 softens differences, 1 uses the default curve, and above 1 increases contrast and can emphasize noise. Use Prominences (EV) for exposure.')
        self.prominence_exposure_basic.valueChanged.connect(self.sl_prominence_exposure.setValue)
        self.prominence_exposure_basic.sliderReleased.connect(
            lambda: self.sl_prominence_exposure.setValue(self.prominence_exposure_basic.value()))
        self.prominence_exposure_basic.value_label.editingFinished.connect(
            lambda: self.sl_prominence_exposure.setValue(self.prominence_exposure_basic.value()))
        self.sl_prominence_exposure.valueChanged.connect(self._update_prominence_mode)
        self.sl_prominence_contrast.valueChanged.connect(self._on_prominence_changed)
        self.sl_prominence_saturation, _ = create_slider(
            'Prominence saturation (%)', 0, 100, 65, psb_group,
            tooltip='Adjust color intensity in the separate prominence layer. 0% gives grayscale, the 65% default softens intense reds, and 100% keeps the original saturation. Applies to the preview and exports.')
        self.sl_prominence_saturation.valueChanged.connect(self._on_prominence_changed)
        self.sl_prominence_edge_softness, _ = create_slider(
            'Prominence edge softness (px)', 0, 200, 30, psb_group, divisor=10,
            tooltip='Soften the prominence mask inward by up to 20 native pixels. Zero keeps a hard edge. The default is 3 px and thin chromosphere detail is protected. Applies to the preview and exports.')
        self.sl_prominence_edge_softness.valueChanged.connect(self._on_prominence_changed)
        self.prominence_view = ScrollSafeComboBox()
        self.prominence_view.addItem('Preview composition', 'composition')
        self.prominence_view.addItem('Preview prominences on black', 'image')
        self.prominence_view.addItem('Preview prominence mask', 'mask')
        self.prominence_view.setToolTip('Inspect the full composition, the exposed prominences on black, or the mask. In the mask, white reveals prominences and black keeps the underlying image. The mask fades between 1.3 and 1.5 disk radii. This selector affects only the viewport.')
        psb_group.addWidget(self.prominence_view)
        self.chk_prominences.toggled.connect(self._on_prominence_changed)
        self.sl_prominence_exposure.valueChanged.connect(self._on_prominence_changed)
        self.prominence_view.currentIndexChanged.connect(self._on_prominence_changed)
        self._on_prominence_changed()
        self.btn_psb_preview = QPushButton('Preview PSB presentation')
        self.btn_psb_preview.setCheckable(True)
        self.btn_psb_preview.setChecked(True)
        self.btn_psb_preview.setToolTip('Show the same Asinh presentation used by export. Turn this off to inspect the working composition without that stretch. Use native verification to check export detail. Fit normally uses a reduced preview.')
        self.btn_psb_preview.toggled.connect(self.render_matrix_to_screen)
        psb_group.addWidget(self.btn_psb_preview)
        self.lbl_psb_presentation = QLabel('Auto scale + exposure compensation · Asinh 10')
        self.lbl_psb_presentation.setWordWrap(True)
        self.lbl_psb_presentation.setToolTip('Automatic scale comes from the 99.5th percentile of positive native luminance sampled beyond 1.2 disk radii. All preview resolutions and exports share this reference. Exposure adjusts brightness from it.')
        psb_group.addWidget(self.lbl_psb_presentation)
        layout.addSpacing(8)
        layout=create_filter_group('EXPORT',layout)

        self.chk_export_layers = QCheckBox("Also export editable Photoshop layers")
        self.chk_export_layers.setChecked(True)
        self.chk_export_layers.setStyleSheet("QCheckBox { color: #dddddd; font-size: 11px; }")
        self.chk_export_layers.setToolTip('Include an editable 16-bit PSB or a folder of TIFF layers. The package includes a display base, independent filter layers and available RGB, grade and prominence layers. The separate source folder preserves the float32 working image and its validity mask.')
        layout.addWidget(self.chk_export_layers)
        self.combo_layers_format = ScrollSafeComboBox()
        self.combo_layers_format.addItem("Photoshop · PSB (16-bit layers)", "psb")
        self.combo_layers_format.addItem("TIFF layers + Photoshop script", "tiff")
        self.combo_layers_format.setToolTip('PSB opens directly as a layered Photoshop document. TIFF layers are separate files with a JSX script that assembles them in Photoshop. Both include every active ACHF variant.')
        layout.addWidget(self.combo_layers_format)
        self.combo_input_state = ScrollSafeComboBox()
        # Use a Qt list rather than the native macOS popup, whose light item
        # background can conflict with our inherited dark-theme text colours.
        self.combo_input_state.setStyleSheet("""
            QComboBox {
                combobox-popup: 0;
                color: #eeeeee;
                background-color: #333333;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 5px 8px;
            }
        """)
        input_view = QListView(self.combo_input_state)
        input_view.setItemDelegate(QStyledItemDelegate(input_view))
        input_view.setUniformItemSizes(True)
        input_view.setStyleSheet("""
            QListView {
                background-color: #282828;
                color: #eeeeee;
                border: 1px solid #606060;
                border-radius: 0;
                outline: 0;
                selection-background-color: #505050;
                selection-color: #ffffff;
            }
            QListView::item {
                background-color: #282828;
                color: #eeeeee;
                padding: 7px 10px;
                border: none;
            }
            QListView::item:selected, QListView::item:hover {
                background-color: #505050;
                color: #ffffff;
            }
        """)
        input_view.viewport().setStyleSheet("background-color: #282828; border-radius: 0;")
        self.combo_input_state.setView(input_view)
        self.combo_input_state.addItem('Linear','linear')
        self.combo_input_state.addItem('Non-linear (stretched)','nonlinear')
        self.combo_input_state.setCurrentIndex(self.combo_input_state.findData("linear"))
        self.combo_input_state.setToolTip('Choose Linear for unstretched data or Non-linear for a display stretch. Linear enables background equalization and emission protection. RGB alignment and atmospheric color correction also require linear RGB. This choice leaves source pixels unchanged.')
        self.combo_input_state.currentIndexChanged.connect(self.on_input_state_changed)
        self.btn_export = QPushButton("Export Final Image")
        self.btn_export.setToolTip('Save a full-resolution 16-bit RGB TIFF, a JPEG preview and a settings JSON. Export also saves the float32 working image and validity mask in a companion folder. Enable editable Photoshop layers for a PSB or TIFF layer folder. Exposure applies regardless of the viewport mode.')
        self.btn_export.clicked.connect(self.export_image_action)
        self.btn_save_settings = QPushButton("Save Settings Only")
        self.btn_save_settings.setToolTip('Save adjustments and the source path in a JSON file. Keep the original image so you can reopen the project. If it moves, the app asks you to locate it.')
        self.btn_save_settings.clicked.connect(self.save_settings_action)
        layout.addWidget(self.btn_save_settings)
        layout.addWidget(self.btn_export)
        self.export_progress = QProgressBar()
        self.export_progress.setRange(0,100)
        self.export_progress.setToolTip('Shows the current export step and progress across the steps. The percentage tracks work completed, so it may pause during a long filter or file write.')
        self.export_progress.hide()
        layout.addWidget(self.export_progress)

    def _append_status_log(self, message):
        timestamp = QTime.currentTime().toString("HH:mm:ss")
        self.status_log.appendPlainText(f"[{timestamp}] {message}")

    def _show_status_log(self):
        self.status_log_window.show()
        self.status_log_window.raise_()
        self.status_log_window.activateWindow()

    def reset_corona_colour(self):
        self.chk_rgb_alignment.setChecked(False)
        self.chk_atmospheric_gradient.setChecked(False)
        for slider in (*self.sl_rgb_offsets, self.sl_gradient_strength, self.sl_gradient_angle):
            slider.setValue(slider.property('reset_value'))

    def _estimate_rgb(self):
        from core.corona_colour import estimate_offsets
        if self.original_source_rgb is None or not self.limb.model:
            self.status_label.setText('RGB estimate needs a loaded image and lunar geometry')
            return
        try:
            offsets = estimate_offsets(self.original_source_rgb, self.limb.boundary()['axes'])
        except ValueError as exc:
            self.status_label.setText(f'RGB offsets unchanged. {exc}')
            return
        for slider, shift in zip(self.sl_rgb_offsets, offsets):
            slider.setValue(round(100*shift))
        self.status_label.setText('Estimated RGB offsets. Inspect the limb at native scale.')

    def _on_neutral_grade_changed(self, *_):
        active = self.chk_neutral_grade.isChecked()
        enabled = (self.full_source_rgb is not None and self.combo_input_state.currentData() == 'linear')
        self.btn_estimate_rgb.setVisible(active and self.chk_rgb_alignment.isChecked())
        self.btn_estimate_rgb.setEnabled(enabled and self.original_source_rgb is not None)
        for toggle, sliders in ((self.chk_rgb_alignment, self.sl_rgb_offsets),
                                (self.chk_atmospheric_gradient, (self.sl_gradient_strength, self.sl_gradient_angle))):
            toggle.setVisible(active)
            toggle.setEnabled(enabled)
            for slider in sliders:
                slider.parameter_row.setVisible(active and toggle.isChecked())
                slider.parameter_row.setEnabled(enabled)
        for slider in (self.sl_corona_temperature, self.sl_sky_temperature, self.sl_sky_level):
            slider.parameter_row.setVisible(active)
            slider.setEnabled(self.full_source_rgb is not None)
        if self.full_raw_image is not None:
            self.render_matrix_to_screen()

    def on_input_state_changed(self, *_):
        warning = getattr(self, '_input_linearity_warning', '')
        state = self.combo_input_state.currentData()
        if self.chk_nxt.isChecked() and not getattr(self, '_restoring_settings', False):
            self.background.dirty = True
            self.btn_nxt_diff.setEnabled(False)
        self.limb.protect.setEnabled(state == 'linear')
        if state != 'linear':
            self.limb.protect.setChecked(False)
        self.lbl_input_linearity.setText(
            'Linear input (user declaration).' if state == 'linear' else 'Non-linear (stretched) input.')
        self.lbl_input_linearity.setToolTip(warning or self.combo_input_state.toolTip())
        self.lbl_input_linearity.setVisible(bool(warning))
        self.chk_background.setEnabled(self.full_raw_image is not None and state == 'linear')
        if state != 'linear' and self.chk_background.isChecked():
            self.chk_background.setChecked(False)
        self.chk_neutral_grade.setEnabled(self.full_source_rgb is not None)
        self._on_neutral_grade_changed()
        self.chk_prominences.setEnabled(self.original_source_rgb is not None)
        if self.original_source_rgb is None:
            self.chk_prominences.setChecked(False)
        self._on_prominence_changed()

    def apply_ui_level(self, *, recalculate=True):
        apply_ui_level(self,recalculate=recalculate)

    def on_colour_changed(self, *_):
        """Update presentation colour without invalidating the numerical cache."""
        self._colour_cache = None
        self._preview_colour_cache = None
        self._colour_revision += 1
        self.render_matrix_to_screen()

    def reset_filter_settings(self):
        if self.full_raw_image is not None:
            try:
                geometry = [float(field.value_text()) for field in (self.txt_x, self.txt_y, self.txt_r)]
                if not np.isfinite(geometry).all() or geometry[2] <= 0:
                    raise ValueError
            except ValueError:
                QMessageBox.warning(self, 'Reset Filter Settings',
                                    'Enter a valid disk center and positive radius before resetting filters.')
                return
        mode = self.ui_level.currentText()
        answer = QMessageBox.question(
            self, 'Reset Filter Settings',
            f'Are you sure you want to reset filter settings?\n\n'
            f'This will replace filter parameters, opacities, active filters and filter '
            f'statistics with the defaults for {mode} mode, including hidden filter controls. '
            'Image-dependent defaults will use the current image and disk radius.\n\n'
            'Geometry, background correction, Appearance (including DSE), and export settings '
            'will stay unchanged. Custom filter settings will be lost unless saved.\n\n'
            'Auto Calculate will refresh the result; in manual mode, press Calculate afterward.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._restoring_settings = True
        try:
            reset_filter_defaults(self, ael=True)
            self.combo_normalization_mode.setCurrentIndex(0)
            self.chk_statistics_lunar.setChecked(True)
            self.chk_statistics_bright.setChecked(False)
            self.chk_statistics_separate_ael.setChecked(False)
            self.sl_statistics_guard.setValue(0)
            self.sl_statistics_percentile.setValue(995)
            self.sl_statistics_outer.setValue(15)
            if self.full_raw_image is not None:
                h, w = self.full_raw_image.shape[:2]
                self.apply_recommended_parameters_to_gui(float(self.txt_r.value_text()), w, h)
            if self.ui_level.currentData() == 'basic':
                apply_basic_starter(self)
            self.apply_ui_level(recalculate=False)
        finally:
            self._restoring_settings = False
            self.presentation_timer.stop()
        self.dispatch_pipeline_request_if_auto()
        self.render_matrix_to_screen()

    def collect_display_parameters(self):
        """Snapshot normalization and presentation-only dark-structure controls."""
        settings=dict(blend=1., dark_structure=dict(
            amount=self.sl_dark_structure_amount.value()/100,
            layers=self.sl_dark_structure_layers.value(),
            iterations=self.sl_dark_structure_iterations.value(),
            native_shape=list(self.full_raw_image.shape) if self.full_raw_image is not None else [1, 1]))
        if self.chk_neutral_grade.isChecked() and self.full_source_rgb is not None:
            settings['neutral_grade'] = dict(corona_temperature=self.sl_corona_temperature.value()/100,
                sky_temperature=self.sl_sky_temperature.value()/100, sky_level=self.sl_sky_level.value()/100)
            if self.combo_input_state.currentData() == 'linear':
                grade = settings['neutral_grade']
                if self.chk_rgb_alignment.isChecked():
                    grade['rgb_offsets'] = [slider.value()/100 for slider in self.sl_rgb_offsets]
                if self.chk_atmospheric_gradient.isChecked():
                    grade['atmospheric_gradient'] = dict(strength=self.sl_gradient_strength.value()/100,
                                                         angle=self.sl_gradient_angle.value())
        if self.chk_nxt_post.isChecked() and (self.sl_nxt_post_intensity.value() or self.sl_nxt_post_colour.value()):
            settings['nxt_post'] = dict(intensity=self.sl_nxt_post_intensity.value()/100,
                                        colour=self.sl_nxt_post_colour.value()/100)
        if self._display_reference_source is self.full_raw_image and self._display_bounds is not None:
            settings['normalization_range']=list(self._display_bounds)
        return settings

    def on_circle_center_requested(self, x: int, y: int):
        """Only modified canvas clicks move the lunar center."""
        self.txt_x.setText(str(x))
        self.txt_y.setText(str(y))
        self.dispatch_pipeline_request_if_auto()

    def _on_geometry_changed(self, *_):
        if self.full_raw_image is not None and not getattr(self,'_restoring_settings',False):
            try:
                cx, cy, radius = (float(getattr(self,'txt_'+key).value_text()) for key in ('x','y','r'))
                h, w = self.full_raw_image.shape[:2]
                if radius > 0 and all(np.isfinite(v) for v in (cx,cy,radius)):
                    maximum = int(np.ceil(10*max(np.hypot(x-cx,y-cy) for x in (0,w-1) for y in (0,h-1))/radius))
                    previous=getattr(self,'_fnrgf_frame_extent',None)
                    follows_frame=self.sl_fnrgf_rmax.value()==previous
                    self._fnrgf_frame_extent=maximum
                    with QSignalBlocker(self.sl_fnrgf_rmax):
                        self.sl_fnrgf_rmax.setMaximum(max(self.sl_fnrgf_rmax.minimum(),maximum,
                            self.sl_fnrgf_rmax.value() if not follows_frame else maximum))
                        if follows_frame:self.sl_fnrgf_rmax.setValue(maximum)
                    update_slider_display(self.sl_fnrgf_rmax)
            except (ValueError,OverflowError):
                pass
        if self.background.base is not None and self.chk_background.isChecked() and not getattr(self,'_restoring_settings',False):
            self.background.points=None;self.background.dirty=True
        self.background.overlay()
        self._on_limb_changed()

    def _inspect_inner_limit(self):
        from core.inner_limit import diagnostics
        try:
            params = self.collect_filter_parameters(self.full_raw_image.shape)
            protection = params.get('_inner_limit')
            if protection is None or protection.zones is None:
                QMessageBox.information(self, 'Inner limit', 'Calculate a corona layer on linear input first.')
                return
            worker = self.filter_worker
            report = diagnostics(engine_for(worker), worker, self.full_raw_image, params)
            self.limb.show_map(protection, report)
        except ValueError as error:
            QMessageBox.warning(self, 'Inner limit', str(error))

    def _on_limb_changed(self):
        """Lunar edits leave the solar sky-sample grid and radial limits intact."""
        self._colour_cache = self._preview_colour_cache = None
        self._colour_revision += 1
        if self.chk_nxt.isChecked() and not getattr(self, '_restoring_settings', False):
            self.background.dirty = True
            self.btn_nxt_diff.setEnabled(False)
        # Wait for geometry edits to settle before preparing native RGB colour.
        self.presentation_timer.start(100)
        self.dispatch_pipeline_request_if_auto()

    def trigger_circle_redraw(self):
        """Redraw the solar disk circle on the canvas."""
        if self.raw_image is None or self.full_raw_image is None:
            return
        try:
            cx_full = float(self.txt_x.value_text())
            cy_full = float(self.txt_y.value_text())
            r_full = float(self.txt_r.value_text())
            if not np.isfinite([cx_full,cy_full,r_full]).all() or r_full <= 0:
                return
            h_full, w_full = self.full_raw_image.shape[:2]
            if self.limb.model:
                self.image_label.set_limb_overlay(self.limb)
            else:
                self.image_label.limb_overlay = None
            self.image_label.set_circle_parameters(cx_full, cy_full, r_full, native_w=w_full, native_h=h_full)
        except ValueError:
            pass

    def toggle_compare_mode(self, checked: bool):
        """Toggle between original and processed image display."""
        if self.raw_image is None:
            self.btn_compare.setChecked(False)
            return
        self.show_original_mode = checked
        if checked:
            self.btn_compare.setText("View Processed")
            self.status_label.setText("Status: Showing Original")
            self.status_label.setStyleSheet("color: #cc3335; font-weight: bold;")
        else:
            self.btn_compare.setText("View Original")
            self.status_label.setText("Status: Showing Processed")
            self.status_label.setStyleSheet("color: #00ff00; font-weight: bold;")
        self.render_matrix_to_screen()

    def toggle_auto_calc_mode(self, checked: bool):
        """Toggle automatic calculation mode."""
        self.auto_calculate = checked
        self.recalculation_timer.stop()
        self.has_pending_request = False
        self._pending_manual = False
        self.btn_auto_calc.setText("Auto Calculate" if checked else "Man Calc")
        self.btn_recalc.setVisible(not checked)
        self.status_label.setText("Status: Auto Calculate" if checked else "Status: Manual Calculate")
        if checked:
            self.dispatch_pipeline_request()

    def on_layer_mix_changed(self, *_):
        """Wait for a short pause in opacity edits, then recompose cached layers."""
        self.presentation_timer.start(250)

    def on_ael_support_changed(self,*_):
        active_achf=self.sec_achf.is_filter_active() and any(c['enabled'].isChecked() for c in self.achf_ael_controls.values())
        active_wow=self.sec_wow.is_filter_active() and self.combo_wow_bilateral.currentIndex()==2
        if active_achf or active_wow:self.dispatch_pipeline_request_if_auto()

    def on_filter_toggled(self, is_active: bool):
        """Enable or bypass a layer without changing its opacity."""
        self.dispatch_pipeline_request_if_auto()

    def on_filter_slider_released(self, section, variant=None):
        # Editing an excluded layer must not invalidate an active calculation.
        if section is self.sec_achf and variant is not None:
            included=(self.chk_achf_adaptive if variant == 'adaptive' else self.achf_ael_controls[variant]['enabled'])
            if not included.isChecked():return
        if section.is_filter_active():
            self.dispatch_pipeline_request_if_auto()

    def dispatch_pipeline_request_if_auto(self):
        """Record edits immediately, dispatch only after the user pauses."""
        if self._closing or getattr(self, '_restoring_settings', False):
            return
        self._preview_revision += 1
        self.btn_nxt_post_diff.setEnabled(False)
        if self.image_label.zoom is not None:
            self.image_label.set_pending(True,None if self.auto_calculate else 'Settings changed · press Calculate')
        if self.is_processing:
            self.filter_worker.cancel()
            self.status_label.setText('Status: Cancelling outdated calculation...')
        if self.auto_calculate and self.raw_image is not None:
            self.has_pending_request = True
            self.recalculation_timer.start()
        elif self.raw_image is not None:
            self.status_label.setText('Status: Settings changed — recalculate')

    def _half_resolution_source(self, *, calculate=False):
        """Return a ready canvas or coalesce requests until preparation finishes."""
        if self._half_source is not None and self._half_source[0] is self.full_raw_image:
            return self._half_source[1]
        if calculate:
            self._half_calculate = True
        if self._half_thread is None and not self._closing:
            memory = engine_for(self.filter_worker).memory
            self._half_thread = TaskThread(half_resolution, self.full_raw_image, memory, parent=self)
            self._half_thread.finished.connect(self._on_half_prepared)
            self._half_thread.start()
        return None

    def _on_half_prepared(self):
        thread = self._half_thread
        self._half_thread = None
        calculate, self._half_calculate = self._half_calculate, False
        thread.deleteLater()
        if self._closing:
            self._finish_close()
            return
        current = thread.args[0] is self.full_raw_image
        if current and thread.error is None:
            self._half_source = (self.full_raw_image, thread.result)
            self._half_cache = None
        if self.image_label.zoom != .5 or self.full_raw_image is None:
            return
        if current and thread.error is not None:
            self.status_label.setText(f'Status: Half-resolution preview failed — {thread.error}')
            self.image_label.set_pending(True, 'Preview failed · see status')
            return
        # Re-read the current source and recipe after any intervening edits.
        if calculate:
            self.dispatch_pipeline_request()
        else:
            self.render_matrix_to_screen()

    def dispatch_pipeline_request(self):
        """Run the latest complete recipe; snapshot errors never lock the worker."""
        self.recalculation_timer.stop()
        if self.raw_image is None or self.full_raw_image is None:
            return
        if self._closing:
            return
        if self._load_thread is not None or self._export_thread is not None or self.background.thread is not None:
            self.has_pending_request = True
            self._pending_manual = self._pending_manual or not self.auto_calculate
            return
        if self.is_processing:
            self.filter_worker.cancel()
            self.has_pending_request = True
            self._pending_manual = not self.auto_calculate
            return
        self.has_pending_request = False
        self._pending_manual = False
        if self.background.thread is not None:return
        if self.background.dirty:
            self.background.start()
            return
        self._running_half_job = self.image_label.zoom == .5
        self._running_full_job = not self._running_half_job and (self.chk_verify_preview.isChecked() or self.image_label.zoom is not None)
        job_image = (self._half_resolution_source(calculate=True) if self._running_half_job else
                     self.full_raw_image if self._running_full_job else self.raw_image)
        if job_image is None:
            return
        try:
            params = self.collect_filter_parameters(job_image.shape[:2])
            if not np.isfinite([params['sx'], params['sy'], params['sr']]).all() or params['sr'] <= 0:
                raise ValueError("Sun center must be finite and radius must be positive")
        except (ValueError, TypeError, OverflowError) as error:
            self.status_label.setText(f"Status: Invalid parameters — {error}")
            if self.image_label.zoom is not None:
                self.image_label.set_pending(True,"Check geometry · see status")
            self.status_label.setStyleSheet("color: #ff3333; font-weight: bold;")
            return
        if self.btn_compare.isChecked() and self.image_label.zoom is None:
            self.btn_compare.setChecked(False)
            self.show_original_mode = False
        self._running_revision = self._preview_revision
        self._running_image = self.raw_image
        self._running_full_source = self.full_raw_image
        self._running_signature = parameter_signature(params)
        self._set_filter_busy(True)
        self.status_label.setText("Status: Processing Filters...")
        self.status_label.setStyleSheet("color: #e5a00d; font-weight: bold;")
        self.filter_worker.prepare_job()
        self.request_processing_signal.emit(job_image, params)

    def collect_filter_parameters(self, target_shape, *, include_mask=True):
        """Snapshot UI once; prepare the same recipe for preview or export."""
        wow_scales = self.sl_wow_scales.value() or (8 if self.combo_wow_bilateral.currentIndex() == 2 else self.sl_wow_scales.maximum())
        params = {
            'nafe_enabled': self.sec_nafe.is_filter_active(),
            'nafe_str': 100,
            "nrgf_enabled": self.sec_nrgf.is_filter_active(),
            "nrgf_str": 100,
            "nrgf_rad": self.sl_nrgf_rad.value(),
            "nrgf_bin_px": self.sl_nrgf_bin_px.value()/10.,
            "nrgf_robust": self.combo_nrgf_statistics.currentIndex() == 0,
            "fnrgf_enabled": self.sec_fnrgf.is_filter_active(),
            "fnrgf_str": 100,
            "fnrgf_ord": self.sl_fnrgf_ord.value(),
            "fnrgf_seg": 2 ** self.sl_fnrgf_seg.value(),
            "fnrgf_cut": self.sl_fnrgf_cut.value(),
            "fnrgf_rad": self.sl_fnrgf_rad.value(),
            "fnrgf_rmax": self.sl_fnrgf_rmax.value(),
            "fnrgf_bin_px": self.sl_fnrgf_bin_px.value(),
            "fnrgf_width_func": "mad" if self.combo_fnrgf_width.currentIndex() == 1 else "std",
            "fnrgf_radial_binning": "log" if self.combo_fnrgf_binning.currentIndex() == 1 else "linear",
            "fnrgf_apply_mask": self.sl_fnrgf_mask.value(),
            "mgn_enabled": self.sec_mgn.is_filter_active(),
            "mgn_str": 100,
            "mgn_gam": self.sl_mgn_gam.value(),
            "mgn_k": self.sl_mgn_k.value(),
            "mgn_h": self.sl_mgn_h.value(),
            "mgn_trunc": self.sl_mgn_trunc.value(),
            "rhef_mode": self.combo_rhef_mode.currentData(),
            "rhef_enabled": self.sec_rhef.is_filter_active(),
            "rhef_str": 100,
            "rhef_rad": self.sl_rhef_rad.value(),
            "rhef_upsilon": self.sl_rhef_upsilon.value(),
            "rhef_bin_px": self.sl_rhef_bin.value()/10.0,
            "wow_enabled": self.sec_wow.is_filter_active(),
            "wow_str": 100,
            "wow_scales": wow_scales,
            "wow_native_scales": True,
            "wow_denoise": [slider.value()/10 for slider in self.sl_wow_denoise[:wow_scales]],
            "wow_bilateral": 1 if self.combo_wow_bilateral.currentIndex() else None,
            "tangential_enabled": self.sec_tangential.is_filter_active(),
            "tangential_str": 100,
            "larson_sekanina_enabled": self.sec_larson_sekanina.is_filter_active(),
            "larson_sekanina_str": self.sl_larson_sekanina_str.value(),
            "achf_variant": self.combo_achf_variant.currentData(),
            "achf_enabled": self.sec_achf.is_filter_active(),
            "achf_str": 100,
            "achf_kernel": self.sl_achf_kernel.value(),
            "achf_boost": self.sl_achf_boost.value(),
            "achf_threshold": self.sl_achf_threshold.value(),
            "achf_threshold_mode": "relative",
            "achf_background": 100,
            "sx": float(self.txt_x.value_text()),
            "sy": float(self.txt_y.value_text()),
            "sr": float(self.txt_r.value_text()),
        }
        variants = collect_achf_variants(self)
        params['layer_display'] = composition_settings(self.collect_display_parameters())
        for name in ('nrgf','nafe','fnrgf','rhef','mgn','wow','tangential','larson_sekanina','achf'):
            params[name+'_opacity'] = getattr(self,'sl_'+name+'_opacity').value()
        variants['adaptive'] = dict(enabled=self.chk_achf_adaptive.isChecked(),
                                    opacity=self.sl_achf_opacity.value(),strength=100)
        params['achf_variants'] = variants
        params['achf_adaptive_strength'] = 100
        selected = params['achf_variant']
        if selected in variants and selected != 'adaptive':
            params['achf_str'] = variants[selected]['strength']
            params['achf_ael_parameters'] = variants[selected]
        params.update(collect_controls(self))
        params.update(statistics_exclude_lunar=self.chk_statistics_lunar.isChecked(),
                      statistics_separate_ael=self.chk_statistics_separate_ael.isChecked(),
                      statistics_exclude_bright=self.chk_statistics_bright.isChecked(),
                      statistics_guard_px=self.sl_statistics_guard.value()/10,
                      statistics_bright_percentile=self.sl_statistics_percentile.value()/10,
                      statistics_limb_outer=self.sl_statistics_outer.value()/10)
        if params['tangential_outer'] and params['tangential_outer'] <= params['tangential_inner']:
            raise ValueError('Tangential outer radius must exceed inner radius or be zero')
        params['background_extraction']=self.background.report
        if self.background.nxt_report is not None and not self.background.dirty:
            params['nxt'] = self.background.nxt_report
        params = prepare_parameters(params, self.full_raw_image.shape[:2],
                                    self.preview_image.shape[:2], target_shape)
        data = self.full_raw_image if tuple(target_shape) == self.full_raw_image.shape[:2] else self.preview_image
        if include_mask:
            if tuple(target_shape) not in (self.full_raw_image.shape[:2],self.preview_image.shape[:2]):
                if self._half_source is None or self._half_source[0] is not self.full_raw_image:
                    raise ValueError('Half-resolution image is not ready')
                data = self._half_source[1]
            params["valid_mask"] = np.isfinite(data)
        self.limb.add_parameters(params, target_shape)
        # Disabling coverage statistics must not expose unverified pixels to NXT.
        if (not include_mask and self.chk_nxt_post.isChecked() and self.limb.coverage
                and 'statistics_mask' not in params):
            params['_nxt_coverage'] = self.limb.coverage[self.full_raw_image.shape[:2]]
        if self.limb.model and self.limb.protect.isChecked() and self.combo_input_state.currentData() == 'linear':
            from core.inner_limit import InnerLimit
            raw = self.original_source_rgb
            if raw is None:
                raw = self.background.base['full'] if self.background.base else self.full_raw_image
            candidate = InnerLimit(raw, self.limb.boundary(), float(self.txt_r.value_text()))
            current = self.limb.protection
            if current is None or current.source is not raw or current.signature != candidate.signature:
                self.limb.protection = candidate
            params.update(inner_limit=candidate.signature, _inner_limit=self.limb.protection)
        return params

    def _dispatch_pending_preview(self):
        # An edit restarted the debounce timer: don't execute early or lose it.
        if self.recalculation_timer.isActive():
            return
        if self.has_pending_request and (self.auto_calculate or self._pending_manual):
            self.dispatch_pipeline_request()

    def _log_processing_end(self, process, outcome):
        pending=(self.recalculation_timer.isActive() or self.presentation_timer.isActive()
                 or (self.has_pending_request and (self.auto_calculate or self._pending_manual)))
        if (self.is_processing or self._export_thread is not None
                or self._presentation_thread is not None or self._presentation_request is not None):
            state="Another process is running"
        elif pending:
            state="Waiting for pending update"
        else:
            state="Idle — no processing running or queued"
        print(f"[{process}] {outcome}. {state}.",flush=True)

    def _set_filter_busy(self, busy):
        self.is_processing = busy
        self.btn_export.setEnabled(not busy)
        self._update_preview_spinner()

    def _update_preview_spinner(self):
        thread = self._presentation_thread
        rendering = thread is not None and thread.args[0]['native']
        self.image_label.set_filter_busy(self.is_processing or rendering)

    def on_processing_cancelled(self):
        """Keep the last accepted preview and start only the latest paused edit."""
        self._set_filter_busy(False)
        self._running_revision = None
        self._running_image = None
        self.status_label.setText('Status: Waiting for slider adjustments...' if self.auto_calculate
                                  else 'Status: Settings changed — recalculate')
        self.status_label.setStyleSheet('color: #e5a00d; font-weight: bold;')
        self._dispatch_pending_preview()
        self._log_processing_end("PIPELINE", "Cancelled")

    def on_processing_failed(self, message: str):
        self._set_filter_busy(False)
        self._running_revision = None
        self._running_image = None
        self.status_label.setText(f"Status: Processing failed — {message}")
        if self.image_label.zoom is not None:
            self.image_label.set_pending(True,"Native calculation failed · see status")
        self.status_label.setStyleSheet("color: #ff3333; font-weight: bold;")
        self._dispatch_pending_preview()
        self._log_processing_end("PIPELINE", "Failed")

    def on_processing_finished(self, output_matrix: np.ndarray):
        """Never publish an obsolete image or recipe as the finished preview."""
        current = (self._running_revision is None or
                   (self._running_revision == self._preview_revision
                    and self._running_image is self.raw_image
                    and self._running_full_source is self.full_raw_image
                    and self._running_half_job == (self.image_label.zoom == .5)))
        self._set_filter_busy(False)
        self._running_revision = None
        self._running_image = None
        if current and not self.recalculation_timer.isActive():
            self._has_layer_result = True
            if self._running_half_job:
                self._half_cache = (self.full_raw_image, self._running_signature, output_matrix, self._preview_revision)
            if self._running_full_job:
                self._full_cache = (self.full_raw_image, self._running_signature, output_matrix, self._preview_revision)
            self.processed_image = output_matrix
            ready = ('Status: Half-resolution preview ready' if self._running_half_job else
                     'Status: Full-resolution verification ready' if self._running_full_job else
                     'Status: Fast preview ready (approximate)')
            self._preview_ready_status = (self.full_raw_image, self._preview_revision, ready)
            self.render_matrix_to_screen()
        else:
            self.status_label.setText("Status: Updated settings pending..." if
                                      (self.auto_calculate or self._pending_manual) else
                                      "Status: Settings changed — recalculate")
            self.status_label.setStyleSheet("color: #e5a00d; font-weight: bold;")
        self._dispatch_pending_preview()
        self._log_processing_end("FILTERS", "Calculated")

    def update_wow_controls(self, *, preserve_settings=False):
        shape = getattr(self, '_restoring_source_shape',
                        self.full_raw_image.shape if self.full_raw_image is not None else (5120, 5120))
        maximum = max(1, min(10, int(np.round(np.log2(min(shape)/5.)))))
        ael = self.combo_wow_bilateral.currentIndex() == 2
        if ael:
            maximum = 10
        if preserve_settings:
            maximum = max(maximum, self.sl_wow_scales.value())
        previous = self.sl_wow_scales.blockSignals(True)
        self.sl_wow_scales.setMaximum(maximum)
        self.sl_wow_scales.blockSignals(previous)
        update_slider_display(self.sl_wow_scales)
        self.sec_wow.chk_active.setEnabled(min(shape) >= 10)
        if min(shape) < 10 and not preserve_settings:
            self.sec_wow.chk_active.setChecked(False)
        count = self.sl_wow_scales.value() or (8 if ael else maximum)
        for index, slider in enumerate(self.sl_wow_denoise):
            slider.setEnabled(not ael and index < count)
        self.sl_wow_noise_reduction.setEnabled(ael)
        self.sl_wow_noise.setEnabled(not ael)
        self.sl_wow_noise_floor.setEnabled(False)
        from .filter_controls import set_control_visible
        set_control_visible(self.sl_wow_noise_floor, False)
        self.sl_wow_bilateral.setEnabled(self.combo_wow_bilateral.currentIndex() == 1)

    def apply_recommended_parameters_to_gui(self, r_full: float, w_full: int, h_full: int):
        """Auto-populate sliders based on image resolution."""
        if r_full <= 5:
            return

        preview_radius = r_full*np.sqrt(self.preview_image.shape[0]/h_full*self.preview_image.shape[1]/w_full)
        rec_achf_kernel_px = max(1.5, preview_radius * 0.025)

        rec_fnrgf_ord = int(np.clip(r_full * 0.015 + 4, 6, 24))
        # Half-diagonal reaches the corners for a disk at the frame center.
        # Round upwards to the slider's 0.1 R_sun step to include corner pixels.
        cx_full, cy_full = float(self.txt_x.value_text()), float(self.txt_y.value_text())
        rmax_slider = int(np.ceil(10 * max(np.hypot(x-cx_full, y-cy_full) for x in (0, w_full-1) for y in (0, h_full-1)) / r_full))
        self.sl_fnrgf_rmax.setMaximum(max(self.sl_fnrgf_rmax.minimum(), rmax_slider))
        rec_fnrgf_rmax = self.sl_fnrgf_rmax.maximum() / 10.0
        rec_fnrgf_nbins = recommended_radial_bins(
            self.sl_fnrgf_rad.value() / 10.0 * r_full,
            rec_fnrgf_rmax * r_full,
            logarithmic=self.combo_fnrgf_binning.currentIndex() == 1,
            width_px=4,
        )
        adaptive_defaults = (
            (self.sl_fnrgf_ord, rec_fnrgf_ord),
            (self.sl_fnrgf_seg, (2 * rec_fnrgf_ord).bit_length()),
            (self.sl_fnrgf_bin_px, 4),
            (self.sl_fnrgf_rmax, int(round(rec_fnrgf_rmax * 10.0))),
            (self.sl_wow_scales, 8 if self.combo_wow_bilateral.currentIndex() == 2 else 0),
            (self.sl_achf_kernel, int(round(rec_achf_kernel_px * 10.0))),
        )
        for slider, value in adaptive_defaults:
            slider.setValue(value)
        for slider, _ in adaptive_defaults:
            slider.setProperty("reset_value", slider.value())
        self.update_wow_controls()

        print(f"\n{'='*80}")
        print(f"INITIAL FILTER HEURISTICS (Reference disk radius = {r_full:.1f} native px)")
        print(f"{'='*80}")
        print(f"   • Full image: {w_full} × {h_full} px")
        print("   • Reference disk geometry may enclose missing data; no astrometric scale inferred.")
        print(f"   • FNRGF: order = {self.sl_fnrgf_ord.value()} | sectors = {2**self.sl_fnrgf_seg.value()} | rings = {rec_fnrgf_nbins} (full resolution) | outer radius = {rec_fnrgf_rmax:.1f} reference radii")
        print(f"   • WOW: {self.sl_wow_scales.value() or 'Auto'} native scales; fast preview adapts the bands")
        print(f"   • ACHF: support radius = {self.sl_achf_kernel.value()/10:.1f} preview px")
        print(f"{'='*80}\n")

    def auto_detect_moon_action(self):
        """Detect geometry in the background, just as when opening an image."""
        if self.full_raw_image is None or self._geometry_thread is not None or self._closing:
            return
        self.status_label.setText('Status: Detecting lunar disk...')
        self.control_sidebar.setEnabled(False)
        self.zoom_toolbar.setEnabled(False)
        detect = self.detect_lunar_limb
        def redetect(image):
            from core.eclipse_geometry import fit_gap
            return detect(image), fit_gap(image)
        reference = (self.background.base['full'] if self.background.linear_baseline is not None
                     else self.full_raw_image)
        self._geometry_thread = TaskThread(redetect, reference, parent=self)
        self._geometry_thread.source_identity = self.full_raw_image
        self._geometry_thread.finished.connect(self._on_geometry_detected)
        self._geometry_thread.start()

    def _on_geometry_detected(self):
        thread = self._geometry_thread
        self._geometry_thread = None
        self.control_sidebar.setEnabled(True)
        self.zoom_toolbar.setEnabled(True)
        if not self._closing and thread.source_identity is self.full_raw_image:
            if thread.error is not None:
                self.status_label.setText(f'Status: Lunar detection failed — {thread.error}')
            else:
                (cx, cy, radius), (fit, contour) = thread.result
                initial = self.limb.model is None
                model = self.limb.model or dict(shape=list(self.full_raw_image.shape), metadata={},
                                                solar_reference=[cx, cy, radius], header={})
                model = dict(model, fit=fit, reference=model['metadata'].get('moon', [cx, cy, radius]))
                self.limb.install(model, contour, self.limb.coverage.get(tuple(model['shape'])))
                self.trigger_circle_redraw()
                self._on_limb_changed()
                if initial:
                    for key,value in zip(('x','y','r'),(cx,cy,radius)):
                        getattr(self,'txt_'+key).setText(str(value))
                self.status_label.setText(f'Status: Moon detected (Full-res X:{cx}, Y:{cy}, R:{radius})')
        thread.deleteLater()
        self._finish_close()

    @staticmethod
    def detect_lunar_limb(raw_img: np.ndarray) -> Tuple[int, int, int]:
        """Estimate a circular data boundary or a contrast-normalized lunar limb.

        The robust stretch below is a detection-only working image: it never
        modifies the linear source, filter input or presentation settings.
        """
        if raw_img is None:
            return 0, 0, 100

        if raw_img.ndim == 3:
            if raw_img.shape[2] in (3, 4):
                img_gray = 0.299 * raw_img[:, :, 0] + 0.587 * raw_img[:, :, 1] + 0.114 * raw_img[:, :, 2]
            elif raw_img.shape[0] in (3, 4):
                img_gray = 0.299 * raw_img[0, :, :] + 0.587 * raw_img[1, :, :] + 0.114 * raw_img[2, :, :]
            else:
                img_gray = raw_img[:, :, 0]
        else:
            img_gray = raw_img

        h, w = img_gray.shape
        # A calibrated stack can have an unobserved lunar disc instead of a
        # black disc. Fit only a closed, nearly circular missing-data boundary;
        # edge gaps and isolated defective pixels are not lunar candidates.
        missing = (~np.isfinite(img_gray)).astype(np.uint8)
        if missing.any():
            contours, _ = cv2.findContours(missing, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            for contour in sorted(contours, key=cv2.contourArea, reverse=True):
                if cv2.contourArea(contour) < np.pi * (min(h, w) * .02)**2:
                    break
                points = contour[:, 0].astype(float)
                if (points[:, 0].min() <= 0 or points[:, 0].max() >= w-1
                        or points[:, 1].min() <= 0 or points[:, 1].max() >= h-1):
                    continue
                origin = points.mean(axis=0)
                offsets = points-origin
                matrix = np.column_stack([2*offsets, np.ones(len(points))])
                solution = np.linalg.lstsq(matrix, np.sum(offsets**2, axis=1), rcond=None)[0]
                center = origin+solution[:2]
                distances = np.linalg.norm(points-center, axis=1)
                radius = float(np.mean(distances))
                if radius > 0 and np.sqrt(np.mean((distances-radius)**2))/radius < .03:
                    cx, cy = int(round(center[0])), int(round(center[1]))
                    # Enclose the whole boundary around the integer center used by filters.
                    enclosing_radius = int(np.ceil(np.linalg.norm(points-(cx, cy), axis=1).max()))
                    print("Disk protection geometry estimated from missing-data boundary; radius encloses the data gap, not necessarily the physical lunar limb")
                    return cx, cy, enclosing_radius
        clean_img = np.nan_to_num(img_gray, nan=0.0, posinf=0.0, neginf=0.0)
        # A saturated star or prominence can dominate min/max scaling and leave
        # the actual limb below Hough's edge threshold. Ignore extreme tails and
        # compress the detection image before quantizing it to eight bits.
        observed = clean_img[np.isfinite(img_gray)]
        if not observed.size:
            return w // 2, h // 2, min(w, h) // 4
        lower, upper = np.percentile(observed, [1, 99.8])
        if upper <= lower:
            return w // 2, h // 2, min(w, h) // 4
        contrast = np.clip((clean_img.astype(np.float64)-lower)/(upper-lower), 0, 1)
        # Retain floating-point samples for full-resolution radial refinement.
        norm = (255*np.arcsinh(10*contrast)/np.arcsinh(10)).astype(np.float32)

        scale = min(1.0, 800.0 / max(h, w))
        sw, sh = max(1, int(w * scale)), max(1, int(h * scale))
        small = cv2.resize(norm, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.uint8)
        filtered = cv2.bilateralFilter(small, 9, 75, 75)

        circles = cv2.HoughCircles(
            filtered,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=max(1, min(sw, sh) // 4),
            param1=100,
            param2=30,
            minRadius=int(min(sw, sh) * 0.04),
            maxRadius=int(min(sw, sh) * 0.48),
        )

        best_candidate = None
        if circles is not None:
            circles = np.round(circles[0, :]).astype(int)
            best_contrast = -1.0
            for cx, cy, r in circles:
                if cx - r < 0 or cx + r >= sw or cy - r < 0 or cy + r >= sh:
                    continue
                mask_in = np.zeros((sh, sw), dtype=np.uint8)
                mask_out = np.zeros((sh, sw), dtype=np.uint8)
                cv2.circle(mask_in, (cx, cy), int(r * 0.8), 255, -1)
                cv2.circle(mask_out, (cx, cy), int(r * 1.25), 255, -1)
                cv2.circle(mask_out, (cx, cy), int(r * 1.05), 0, -1)

                contrast = cv2.mean(small, mask=mask_out)[0] - cv2.mean(small, mask=mask_in)[0]
                if contrast > best_contrast and contrast > 5:
                    best_contrast = contrast
                    best_candidate = ((cx + 0.5) * w / sw - 0.5,
                                      (cy + 0.5) * h / sh - 0.5,
                                      float(r) / scale)

        if best_candidate is None:
            return w // 2, h // 2, min(w, h) // 4

        init_cx, init_cy, init_r = best_candidate
        r_search = int(init_r * 0.15)
        radii = np.arange(max(1, init_r - r_search), min(min(w, h) / 2, init_r + r_search), 0.5)
        angles = np.linspace(0, 2 * np.pi, 360, endpoint=False)

        edge_pts = []
        for ang in angles:
            xs = (init_cx + radii * np.cos(ang)).astype(np.float32)
            ys = (init_cy + radii * np.sin(ang)).astype(np.float32)
            if not len(radii) or xs.min() < 0 or xs.max() > w - 1 or ys.min() < 0 or ys.max() > h - 1:
                continue
            profile = cv2.remap(norm, xs[None, :], ys[None, :], cv2.INTER_LINEAR)[0]
            grad = np.diff(profile)
            if len(grad) > 0 and grad.max() > 2.5:
                index = np.argmax(grad)
                best_r = (radii[index] + radii[index + 1]) / 2
                edge_pts.append((init_cx + best_r * np.cos(ang), init_cy + best_r * np.sin(ang)))

        if len(edge_pts) >= 12:
            pts = np.array(edge_pts)
            x_pts, y_pts = pts[:, 0], pts[:, 1]
            A = np.column_stack([x_pts, y_pts, np.ones_like(x_pts)])
            B = -(x_pts**2 + y_pts**2)
            try:
                from scipy.optimize import least_squares
                sol, _, _, _ = np.linalg.lstsq(A, B, rcond=None)
                cx, cy = -sol[0]/2.0, -sol[1]/2.0
                radius = np.sqrt(max(1.0, cx**2 + cy**2 - sol[2]))
                # Limit the pull of prominences and bright arcs outside the limb.
                fit = least_squares(
                    lambda circle: np.hypot(x_pts-circle[0], y_pts-circle[1])-circle[2],
                    (cx, cy, radius), loss='soft_l1', f_scale=0.5,
                )
                final_cx, final_cy, final_r = fit.x
                if abs(final_cx - init_cx) < init_r * 0.2 and abs(final_cy - init_cy) < init_r * 0.2:
                    return int(round(final_cx)), int(round(final_cy)), int(round(final_r))
            except Exception:
                pass

        return int(round(init_cx)), int(round(init_cy)), int(round(init_r))

    def _dropped_file(self, mime):
        if self._closing or self._load_thread is not None or not self.control_sidebar.isEnabled():
            return None
        urls = mime.urls()
        if len(urls) != 1 or not urls[0].isLocalFile():
            return None
        path = urls[0].toLocalFile()
        if os.path.isfile(path) and path.lower().endswith(('.json', '.tiff', '.tif', '.fits', '.fit', '.fts', '.xisf', '.png', '.jpg', '.jpeg', '.bmp')):
            return path
        return None

    def dragEnterEvent(self, event):
        if self._dropped_file(event.mimeData()) is not None:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        path = self._dropped_file(event.mimeData())
        if path is None:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if self.full_raw_image is not None and QMessageBox.question(
                self, 'Replace current image?',
                f'Open "{os.path.basename(path)}" and replace the current image?\n'
                'Save your settings first if you want to keep them.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.open_file(path)

    def load_image_action(self):
        """Load an astronomical image (FITS, XISF, TIFF, etc)."""
        file_filter = (
            "Images and Settings (*.json *.tiff *.tif *.fits *.fit *.fts *.xisf *.png *.jpg *.jpeg *.bmp);;"
            "Processing Settings (*.json);;"
            "Astronomical FITS (*.fits *.fit *.fts);;"
            "PixInsight XISF (*.xisf);;"
            "TIFF Images (*.tiff *.tif);;"
            "PNG Images (*.png);;"
            "All Files (*)"
        )
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Image / Settings", "", file_filter)
        if not file_path:
            return
        self.open_file(file_path)

    def open_file(self, file_path):
        """Open an image or recipe through the shared asynchronous loader."""
        if self._load_thread is not None or self._closing:
            return
        try:
            project = None
            if file_path.lower().endswith('.json'):
                try:
                    image_path, project = read_settings(file_path)
                except MissingSourceImage as error:
                    validate_settings(self, error.settings)
                    image_path, _ = QFileDialog.getOpenFileName(
                        self, f'Locate original image — saved source: {error.source}',
                        os.path.dirname(file_path),
                        'Original image (*.tiff *.tif *.fits *.fit *.fts *.xisf *.png *.jpg *.jpeg *.bmp);;All Files (*)')
                    if not image_path:
                        return
                    image_path, project = read_settings(file_path, source_override=image_path)
                validate_settings(self, project)
                file_path = str(image_path)
            geometry = None if project is None else tuple(float(project['geometry'][k]) for k in ('x','y','r'))
            self._load_thread = TaskThread(load_source, file_path, geometry, self.detect_lunar_limb, parent=self)
            self._load_thread.file_path = file_path
            self._load_thread.project = project
            self._load_thread.finished.connect(self._on_source_loaded)
            self.control_sidebar.setEnabled(False)
            self.zoom_toolbar.setEnabled(False)
            self.status_label.setText('Status: Loading image...')
            self.recalculation_timer.stop()
            self.has_pending_request = False
            self._preview_revision += 1
            self.filter_worker.cancel()
            self._load_thread.start()
        except Exception as error:
            self._show_load_error(error)

    def _show_load_error(self, error):
        self.status_label.setText(f'Error loading file: {error}')
        self.status_label.setStyleSheet('color: #ff3333; font-weight: bold;')

    def _on_source_loaded(self):
        thread = self._load_thread
        self._load_thread = None
        self.control_sidebar.setEnabled(True)
        self.zoom_toolbar.setEnabled(True)
        try:
            if self._closing:
                return
            if thread.error is not None:
                raise ValueError(thread.error)
            loaded, file_path, project = thread.result, thread.file_path, thread.project
            first_image = self.full_raw_image is None
            lower_path = file_path.lower()
            # Reject incompatible recipes before replacing the current source.
            model = loaded['model']
            if project is not None:
                from core.eclipse_geometry import restored_model
                model = restored_model(project['limb'], model)
                restore_settings(self, project, source_shape=loaded['full'].shape)
            self.background.reset_source(loaded,project)
            self._has_layer_result = False
            engine_for(self.filter_worker).clear()
            self.image_label.clear()
            self.btn_disk_overlay.setChecked(True)
            self.zoom_buttons.button(0).setChecked(True)
            self._native_display_revision=self._native_filter_revision=None
            self.full_raw_image = loaded['full']
            self._display_reference_source=self.full_raw_image
            self._display_bounds=loaded['display_bounds']
            self.full_source_rgb = loaded['rgb']
            self.original_source_rgb = loaded['rgb']
            self._colour_cache = None
            self._preview_colour_cache = None
            self._preview_ready_status = None
            self._presentation_cache.clear()
            # Restore the requested defaults without rendering the previous image
            # or scheduling a worker until the new source and geometry are ready.
            for control in (() if project is not None else (self.combo_input_state, self.chk_verify_preview)):
                blocked = control.blockSignals(True)
                if control is self.combo_input_state:
                    control.setCurrentIndex(control.findData("linear"))
                else:
                    control.setChecked(False)
                control.blockSignals(blocked)
            self._input_linearity_warning = ('Input type is a user declaration; no automatic detection. '
                                             'Choose Non-linear (stretched) if a stretch was already applied.')
            if project is None:
                with QSignalBlocker(self.chk_neutral_grade):
                    self.chk_neutral_grade.setChecked(loaded['rgb'] is not None)
                self.sl_corona_temperature.setValue(0)
                self.sl_sky_temperature.setValue(0)
                self.sl_sky_level.setValue(100)
                self.reset_corona_colour()
                with QSignalBlocker(self.sl_prominence_saturation):
                    self.sl_prominence_saturation.setValue(65)
            self.combo_input_state.setVisible(True)
            self.source_path = file_path
            self._full_cache = None
            self._half_cache = self._half_source = None
            h_full, w_full = self.full_raw_image.shape[:2]

            self.preview_scale = loaded['scale']
            self.preview_image = loaded['preview']
            self.raw_image = self.preview_image

            self.processed_image = self.raw_image.copy()
            scale_ratio = h_full / float(self.preview_image.shape[0])
            self.lbl_scale_info.setText(f"Scale: {scale_ratio:.1f}x (100% = {w_full}×{h_full}px)")

            cx_full, cy_full, r_full = loaded['circle']
            self.limb.install(model, loaded['contour'], loaded['coverage'],
                              project['limb'] if project else None)

            for key,value in zip(('x','y','r'),(cx_full,cy_full,r_full)):
                with QSignalBlocker(getattr(self,'txt_'+key)):
                    getattr(self,'txt_'+key).setText(project['geometry'][key] if project is not None else f'{value:.3f}'.rstrip('0').rstrip('.'))

            self.on_input_state_changed()
            self.trigger_circle_redraw()
            if project is None:
                self._on_geometry_changed()
            if project is None and first_image:
                reset_filter_defaults(self, ael=True)
                self.apply_recommended_parameters_to_gui(r_full, w_full, h_full)
                if self.ui_level.currentData() == 'basic':
                    apply_basic_starter(self)
            if project is not None:
                cx_full,cy_full,r_full=(float(getattr(self,"txt_"+key).value_text()) for key in ("x","y","r"))
            if project is not None:
                self.background.points=([tuple(p) for p in project.get('background_samples',[])] if project.get('background_samples') is not None else None)
            self.background.overlay()
            self.update_wow_controls(preserve_settings=project is None and not first_image)

            # Invalidate the filter revision before snapshotting the first preview.
            self.apply_ui_level(recalculate=False)
            self.dispatch_pipeline_request_if_auto()
            self.render_matrix_to_screen()
            missing = loaded['missing']
            self.status_label.setText(f"Status: Loaded {os.path.basename(file_path)} (X:{cx_full}, Y:{cy_full}, R:{r_full}); {missing} missing pixels")
            self.status_label.setStyleSheet("color: #00ff00; font-weight: bold;")
        except Exception as error:
            self._show_load_error(error)
        finally:
            thread.deleteLater()
            self._finish_close()

    def save_settings_action(self):
        """Save a reloadable recipe without running the processing/export pipeline."""
        if self.full_raw_image is None or not self.source_path:
            self.status_label.setText("Status: Load an image before saving settings")
            return
        file_path,_=QFileDialog.getSaveFileName(self,"Save Settings Only",
            os.path.splitext(self.source_path)[0]+'.json',"Processing Settings (*.json)")
        if not file_path:
            return
        if not file_path.lower().endswith('.json'):
            file_path+='.json'
        try:
            self.background.ensure_grade_samples()
            parameters=self.collect_filter_parameters(self.full_raw_image.shape[:2])
            destination=write_settings(file_path,self.source_path,capture_settings(self),
                                       parameters,self.collect_display_parameters())
            message=f"Status: Settings saved — {destination}"
            self.status_label.setStyleSheet("color: #00ff00; font-weight: bold;")
        except Exception as error:
            message=f"Status: Settings save failed — {error}"
            self.status_label.setStyleSheet("color: #ff3333; font-weight: bold;")
        self.status_label.setText(message)

    def export_image_action(self):
        """Snapshot settings on the GUI thread, calculate/write on an export thread."""
        if self.background.dirty or self.background.thread is not None:
            self.background.export_pending=True
            self.dispatch_pipeline_request()
            return
        if self.raw_image is None or self.full_raw_image is None:
            self.status_label.setText("Status: No image loaded")
            return
        if self.is_processing or self._export_thread is not None:
            return
        pending_preview = self.recalculation_timer.isActive()
        self.recalculation_timer.stop()
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Filtered Image", "", "TIFF Files (*.tiff *.tif)", options=QFileDialog.Option.DontConfirmOverwrite)
        if not file_path:
            if pending_preview:
                self.dispatch_pipeline_request_if_auto()
            return
        if not file_path.lower().endswith((".tiff", ".tif")):
            file_path += ".tiff"
        try:
            products=dict(layers_format=self.combo_layers_format.currentData() if self.chk_export_layers.isChecked() else None,
                          prominences=self.chk_prominences.isChecked(),linear=True)
            protect_source(export_paths(file_path,**products), self.source_path)
            file_path=str(available_export_path(file_path,**products))
            destinations = export_paths(file_path,**products)
            protect_source(destinations, self.source_path)
            collisions = [str(path) for path in destinations if path.exists() or path.is_symlink()]
            if collisions and QMessageBox.question(self, "Replace export files?",
                    "Replace these existing files?\n\n" + "\n".join(collisions),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                if pending_preview:
                    self.dispatch_pipeline_request_if_auto()
                return
            # GUI edits replace the source arrays. Hold this identity and capture
            # widget values now, then copy pixels and derive validity in the worker.
            parameters = self.collect_filter_parameters(self.full_raw_image.shape[:2], include_mask=False)
            request = dict(source=self.full_raw_image, parameters=parameters,
                display=self.collect_display_parameters(), file_path=file_path,
                original_path=self.source_path or '',
                scale_factor=self.full_raw_image.shape[0]/float(self.preview_image.shape[0]),
                source_rgb=self.full_source_rgb,
                original_rgb=self.original_source_rgb,
                export_prominences=self.chk_prominences.isEnabled() and self.chk_prominences.isChecked(),
                prominence_exposure_ev=self.sl_prominence_exposure.value()/100,
                prominence_saturation=self.sl_prominence_saturation.value()/100,
                prominence_contrast=self.sl_prominence_contrast.value()/20,
                prominence_edge_softness=self.sl_prominence_edge_softness.value()/10,
                warmth_background=self.background.warmth_parameters(),
                export_layers=self.chk_export_layers.isChecked(), layers_format=self.combo_layers_format.currentData(),
                psb_exposure_ev=self.sl_psb_exposure.value()/100 if hasattr(self,'sl_psb_exposure') else 0.,
                psb_preview_jpeg=self.btn_psb_preview.isChecked() if hasattr(self,'btn_psb_preview') else False,
                input_state=self.combo_input_state.currentData(), export_linear=True,
                linear_baseline=self.background.linear_baseline,
                project_settings=capture_settings(self))
        except (ValueError, TypeError, OverflowError, OSError, MemoryError) as error:
            self.status_label.setText(f"Status: Export failed - {error}")
            if pending_preview:
                self.dispatch_pipeline_request_if_auto()
            return
        self.recalculation_timer.stop()
        self.presentation_timer.stop()
        self.control_sidebar.setEnabled(False)
        self.zoom_toolbar.setEnabled(False)
        self.status_label.setText("Status: Exporting full resolution...")
        self._export_thread = ExportThread(request, self, snapshot_engine=engine_for(self.filter_worker))
        self._export_thread.source_identity = self.full_raw_image
        self._export_thread.finished.connect(self._on_export_finished)
        self.export_progress.setValue(0)
        self.export_progress.setFormat("Preparing export — %p%")
        self.export_progress.show()
        self._export_thread.progress.connect(self._on_export_progress)
        self.btn_cancel_export.setEnabled(True)
        self.btn_cancel_export.show()
        self._export_thread.start()

    def cancel_export(self):
        if self._export_thread is not None and self._export_thread.cancel():
            self.btn_cancel_export.setEnabled(False)
            self.status_label.setText('Status: Cancelling export at the next safe checkpoint...')
            self.export_progress.setFormat('Cancelling export — %p%')

    def _on_export_progress(self, value, label):
        if label == 'Publishing export':self.btn_cancel_export.setEnabled(False)
        self.export_progress.setValue(value)
        self.export_progress.setFormat(label+" — %p%")

    def _on_export_finished(self):
        thread = self._export_thread
        self._export_thread = None
        self.btn_cancel_export.hide()
        if (getattr(thread,'source_identity',None) is self.full_raw_image
                and thread.request.get('layer_cache') is not None):
            engine_for(self.filter_worker).absorb(thread.request['layer_cache'],
                thread.request['source'],self.full_raw_image)
        self.control_sidebar.setEnabled(True)
        self.zoom_toolbar.setEnabled(True)
        if thread.error is None:
            self.status_label.setText(thread.message)
            self.status_label.setStyleSheet("color: #00ff00; font-weight: bold;")
        else:
            self.status_label.setText(f"Status: Export failed - {thread.error}")
            self.status_label.setToolTip(f"Export failed: {thread.error}\nFull traceback is available in the application console.")
            self.status_label.setStyleSheet("color: #ff3333; font-weight: bold;")
        self.export_progress.setValue(100 if thread.error is None and not thread.cancelled else self.export_progress.value())
        self.export_progress.setFormat("Export cancelled" if thread.cancelled else "Export complete" if thread.error is None else "Export failed")
        thread.deleteLater()
        self._log_processing_end("EXPORT", "Cancelled" if thread.cancelled else "Complete" if thread.error is None else "Failed")
        self._finish_close()
        if not self._closing:
            self._dispatch_pending_preview()

    def render_matrix_to_screen(self):
        """Snapshot widgets now; compose pixels without blocking Qt's event loop."""
        self.presentation_timer.stop()
        if self.raw_image is None or self.full_raw_image is None or self._closing or getattr(self,'_restoring_settings',False):
            return
        self._presentation_revision += 1
        if self.image_label.zoom is not None:
            self.image_label.set_pending(True)
        try:
            half = self.image_label.zoom == .5
            half_source = self._half_resolution_source() if half else None
            if half and half_source is None:
                return
            cache = self._half_cache if half else self._full_cache
            native = (cache is not None
                      and cache[0] is self.full_raw_image and cache[3] == self._preview_revision)
            source = half_source if half else self.full_raw_image if native else self.raw_image
            params = self.collect_filter_parameters(source.shape, include_mask=False)
            display = self.collect_display_parameters()
            if self.background.dirty:
                display.pop('nxt_post', None)
            if self.show_original_mode:
                display = dict(display, blend=0.)
            ready = self._preview_ready_status
            ready_status = (ready[2] if ready is not None and ready[0] is self.full_raw_image
                            and ready[1] == self._preview_revision else None)
            if ready_status is not None and self.show_original_mode:
                ready_status = 'Status: Showing Original'
            self._presentation_request = dict(
                revision=self._presentation_revision, filter_revision=self._preview_revision,
                ready_status=ready_status,
                colour_revision=self._colour_revision,
                source_identity=self.full_raw_image,
                source=source, params=params, display=display, native=native, half=half,
                fallback=cache[2] if native else (self.processed_image if self.processed_image is not None else source),
                show_original=self.show_original_mode,
                has_layers=native or getattr(self,'_has_layer_result',False),
                engine=engine_for(self.filter_worker), worker=self.filter_worker,
                rgb=self.full_source_rgb,
                linear_baseline=self.background.linear_baseline,
                original_rgb=self.original_source_rgb,
                prominences_enabled=self.chk_prominences.isChecked() and not self.show_original_mode,
                prominence_exposure_ev=self.sl_prominence_exposure.value()/100,
                prominence_saturation=self.sl_prominence_saturation.value()/100,
                prominence_contrast=self.sl_prominence_contrast.value()/20,
                prominence_edge_softness=self.sl_prominence_edge_softness.value()/10,
                warmth_background=self.background.warmth_parameters(),
                prominence_view=self.prominence_view.currentData(),
                colour_cache=self._colour_cache, preview_cache=self._preview_colour_cache,
                set_luminosity=set_luminosity,
                psb_preview=self.btn_psb_preview.isChecked(), psb_exposure_ev=self.sl_psb_exposure.value()/100,
                presentation_cache=self._presentation_cache,
                psb_params=(self.collect_filter_parameters(self.full_raw_image.shape,include_mask=False)
                            if self.btn_psb_preview.isChecked() or self.chk_prominences.isChecked() else None),
                preview_size=(self.raw_image.shape[1],self.raw_image.shape[0]))
        except (ValueError, TypeError, OverflowError):
            self._presentation_request = None
            return  # Keep the last valid view while geometry is being edited.
        if (ready_status is not None and not self.is_processing and self._export_thread is None
                and not self.recalculation_timer.isActive() and not self.has_pending_request):
            self.status_label.setText('Status: Preparing preview...')
            self.status_label.setStyleSheet('color: #e5a00d; font-weight: bold;')
        self._start_presentation()

    def _on_psb_exposure_changed(self):
        if self.btn_psb_preview.isChecked():
            self.presentation_timer.start(100)
        else:
            self.lbl_psb_presentation.setText(f'Auto scale + {self.sl_psb_exposure.value()/100:+.2f} EV · Asinh 10')

    def _update_prominence_mode(self, *_):
        advanced = hasattr(self,'chk_advanced') and self.chk_advanced.isChecked()
        value = self.sl_prominence_exposure.value()
        self.sl_prominence_exposure.parameter_row.setVisible(advanced)
        self.prominence_exposure_basic.parameter_row.setVisible(not advanced)
        self.sl_prominence_contrast.parameter_row.setVisible(advanced)
        with QSignalBlocker(self.prominence_exposure_basic):
            self.prominence_exposure_basic.setValue(max(0,value))
        update_slider_display(self.prominence_exposure_basic)
        self.prominence_exposure_basic.value_label.setReadOnly(value < 0)
        self.lbl_prominence_ev_retained.setText(
            f'Saved exposure {value/100:+.2f} EV is active. Move the slider to select 0 to +5 EV, or use Expert.')
        self.lbl_prominence_ev_retained.setVisible(not advanced and value < 0 and self.chk_prominences.isChecked())

    def _on_prominence_changed(self, *_):
        enabled=self.chk_prominences.isEnabled() and self.chk_prominences.isChecked()
        if enabled and self.prominence_view.currentData() != 'composition' and self.btn_compare.isChecked():
            self.btn_compare.setChecked(False)
        self.sl_prominence_exposure.parameter_row.setEnabled(enabled)
        self.sl_prominence_edge_softness.parameter_row.setEnabled(enabled)
        self.sl_prominence_saturation.parameter_row.setEnabled(enabled)
        self.prominence_exposure_basic.parameter_row.setEnabled(enabled)
        self.sl_prominence_contrast.parameter_row.setEnabled(enabled)
        self._update_prominence_mode()
        self.prominence_view.setEnabled(enabled)
        self.presentation_timer.start(100)

    def _start_presentation(self):
        if self._presentation_thread is not None or self._presentation_request is None or self._closing:
            return
        job = self._presentation_request
        # An obsolete display job may still have computed reusable colour data.
        if job['colour_revision'] == self._colour_revision and job['source_identity'] is self.full_raw_image:
            job.update(colour_cache=self._colour_cache, preview_cache=self._preview_colour_cache)
        self._presentation_request = None
        if job['display'].get('nxt_post') and not job['show_original'] and not self.background.dirty:
            from threading import Event
            from .nxt_controls import progress
            job['nxt_cancel'] = Event()
            job['nxt_cache'] = self.nxt_post_cache
            self.nxt_progress = progress(self, job['nxt_cancel'], 'Rendering NXT postprocessing…')
        self._presentation_thread = TaskThread(render_snapshot, job, parent=self)
        self._presentation_thread.finished.connect(self._on_presentation_finished)
        self._update_preview_spinner()
        self._presentation_thread.start()

    def _on_presentation_finished(self):
        thread = self._presentation_thread
        self._presentation_thread = None
        job = thread.args[0]
        if 'nxt_cancel' in job:
            self.nxt_progress.reset()
            self.nxt_progress.deleteLater()
            if job['nxt_cancel'].is_set():
                thread.error = 'NXT cancelled'
        if (thread.error is None and thread.result[4] is None and not self._closing
                and job['colour_revision'] == self._colour_revision
                and job['source_identity'] is self.full_raw_image):
            self._colour_cache, self._preview_colour_cache = thread.result[2:4]
        if (not self._closing and job['revision'] == self._presentation_revision
                and job['source_identity'] is self.full_raw_image
                and job['filter_revision'] == self._preview_revision
                and job.get('half',False) == (self.image_label.zoom == .5)):
            if not job['show_original']:
                self.nxt_post_cache = job.get('nxt_result') if thread.error is None else None
                self.btn_nxt_post_diff.setEnabled(self.nxt_post_cache is not None)
            if thread.error is not None:
                self.status_label.setText(f'Status: Presentation failed — {thread.error}')
                self.image_label.set_pending(True,'Native rendering failed · see status')
            else:
                final, pixels, self._colour_cache, self._preview_colour_cache, colour_error, native_pixels, psb_settings, grade_error = thread.result
                self.last_preview_presentation = final
                if psb_settings is not None:
                    pending = ' · filters pending calculation' if psb_settings.get('pending_filters') else ''
                    self.lbl_psb_presentation.setText(f"Auto scale: {psb_settings['automatic_scale']:.5g} · Exposure: {psb_settings['exposure_ev']:+.2f} EV\nPSB preview{pending}")
                else:
                    self.lbl_psb_presentation.setText(f'Auto scale + {self.sl_psb_exposure.value()/100:+.2f} EV · Asinh 10')
                # An older presentation of the baseline can finish after a
                # failed NXT run. Keep the preparation diagnostic visible.
                if grade_error and not (self.background.dirty and self.chk_nxt.isChecked()):
                    message = f'Status: Neutral color grade unavailable — {grade_error}'
                    self.status_label.setText(message)
                elif not grade_error and self.status_label.text().startswith('Status: Neutral color grade unavailable'):
                    self.status_label.setText(job.get('ready_status') or 'Status: Preview ready')
                if native_pixels is not None:
                    self._native_display_revision=self._presentation_revision
                    self._native_filter_revision=self._preview_revision
                self._install_display_pixels(pixels,native_pixels)
                if (not colour_error and not grade_error and job.get('ready_status') is not None
                        and not self.is_processing and self._export_thread is None
                        and not self.recalculation_timer.isActive() and not self.has_pending_request
                        and not self.presentation_timer.isActive()
                        and self.status_label.text() == 'Status: Preparing preview...'):
                    self.status_label.setText(job['ready_status'])
                    self.status_label.setStyleSheet('color: #00ff00; font-weight: bold;')
                    self._log_processing_end('PREVIEW', 'Ready')
        thread.result = None
        thread.args = ()
        thread.deleteLater()
        self._start_presentation()
        self._update_preview_spinner()
        self._finish_close()

    def _install_display_pixels(self, display_img, native_pixels=None):
        self._display_pixels=display_img
        h,w=self.full_raw_image.shape[:2]
        self.image_label.set_images(display_img,native_pixels,w,h)
        self.image_label.set_pending(self.image_label.zoom is not None and native_pixels is None)
        for button in self.zoom_buttons.buttons():
            button.setEnabled(True)
        self.trigger_circle_redraw()
        self._update_view_scale_label()

    def _update_view_scale_label(self):
        if not hasattr(self,'lbl_scale_info') or self.full_raw_image is None:
            return
        h,w=self.full_raw_image.shape[:2]
        rect=self.image_label.image_rect()
        physical_width=rect.width()*self.image_label.devicePixelRatioF()
        zoom=physical_width/w if physical_width>0 else 0
        buffer_scale=(h/self.image_label._native.height() if self.image_label._native is not None else
                      h/float(self.preview_image.shape[0]) if self.preview_image is not None else 1.)
        self.lbl_scale_info.setText(f'Pipeline: {buffer_scale:.2f}x | Display: {100*zoom:.1f}% ({w}×{h}px native)')
        self.lbl_view_state.setText('Fit' if self.image_label.zoom is None else
                                   f'{100*self.image_label.zoom}% · '+('half resolution' if self.image_label.zoom == .5 else 'native') if self.image_label._native is not None else
                                   'Preparing native view…')
        if self.chk_prominences.isChecked() and not self.show_original_mode and self.prominence_view.currentData() != 'composition':
            self.lbl_view_state.setText(self.lbl_view_state.text()+' · '+('Prominence mask' if self.prominence_view.currentData() == 'mask' else 'Prominences'))
        elif self.btn_psb_preview.isChecked():
            self.lbl_view_state.setText(self.lbl_view_state.text()+' · PSB preview')

    def set_preview_zoom(self, zoom):
        if self.full_raw_image is None or self._closing:
            return
        self.zoom_buttons.button(0 if zoom is None else int(100*zoom)).setChecked(True)
        self.image_label.set_zoom(zoom)
        if zoom != .5:
            self._half_calculate = False
        if zoom is None:
            return
        expected_shape = self.full_raw_image.shape
        if zoom == .5:
            expected_shape = tuple(max(1, side // 2) for side in expected_shape)
        ready=(self.image_label._native_pixels is not None
               and self.image_label._native_pixels.shape[:2] == expected_shape[:2]
               and self._native_filter_revision == self._preview_revision
               and self._native_display_revision == self._presentation_revision
               and not self.presentation_timer.isActive())
        if ready:
            return
        self.image_label.set_pending(True)
        cache=self._half_cache if zoom == .5 else self._full_cache
        if cache is not None and cache[0] is self.full_raw_image and cache[3] == self._preview_revision:
            scheduled=self._presentation_request or (self._presentation_thread.args[0] if self._presentation_thread is not None else None)
            if (scheduled is None or not scheduled['native'] or scheduled.get('half',False) != (zoom == .5)
                    or scheduled['revision'] != self._presentation_revision
                    or scheduled['filter_revision'] != self._preview_revision
                    or self.presentation_timer.isActive()):
                self.render_matrix_to_screen()
            return
        # A second zoom click must not cancel the same native job already running.
        if (self.is_processing and (self._running_half_job if zoom == .5 else self._running_full_job)
                and self._running_revision == self._preview_revision
                and self._running_full_source is self.full_raw_image):
            return
        self.dispatch_pipeline_request()

    def _finish_close(self):
        if self._closing:
            self.close()

    def closeEvent(self, event: QCloseEvent):
        """Defer closing until background tasks finish; keep Qt responsive."""
        self._closing = True
        if self.nxt_test_thread is not None:
            self.nxt_test_thread.args[0].set()
        if self._presentation_thread is not None:
            cancel = self._presentation_thread.args[0].get('nxt_cancel')
            if cancel is not None:
                cancel.set()
        if self.background.cancel_event is not None:
            self.background.cancel_event.set()
        self.recalculation_timer.stop()
        self.presentation_timer.stop()
        self._presentation_request = None
        self.in_window_tooltips.detach()
        self.filter_worker.cancel()
        if self._export_thread is not None:self._export_thread.cancel()
        self.persistent_thread.quit()
        busy = (self._export_thread is not None or self._load_thread is not None
                or self._half_thread is not None or self._geometry_thread is not None or self._presentation_thread is not None
                or self.background.thread is not None or self.nxt_test_thread is not None
                or self.persistent_thread.isRunning())
        if busy:
            self.control_sidebar.setEnabled(False)
            self.zoom_toolbar.setEnabled(False)
            self.status_label.setText('Status: Finishing background tasks before closing...')
            event.ignore()
        else:
            event.accept()
