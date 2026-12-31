"""Sky-sample controls and asynchronous source preparation before enhancement layers."""
from functools import partial
import numpy as np
from . import nxt_controls
from core.nxt import prepare as prepare_nxt
from PySide6.QtCore import QObject, QSignalBlocker
from PySide6.QtWidgets import QCheckBox,QLabel,QPushButton
from core.background import default_sky_grid, equalize_background,sample_grid,sample_allowed
from .background_tasks import TaskThread
from .components import CollapsibleSection,ScrollSafeComboBox
from .factories import create_slider,create_slider_float, update_slider_display


def _prepare(base, *args, nxt):
    baseline = equalize_background(base, *args)
    return prepare_nxt(baseline, *nxt)


class BackgroundExtraction(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.w=window
        self.nxt_report = self.linear_baseline = self.progress = self.cancel_event = None
        self.base=None;self.points=None;self.report=None
        self.hidden_samples = []
        self.dirty=False;self.thread=None;self.export_pending=False

    def build(self,layout):
        w=self.w
        w.sec_background=CollapsibleSection('Background Gradient',has_checkbox=False,is_expanded=False)
        panel=w.sec_background.content_layout
        w.sec_background.toggle_btn.setToolTip('Choose clear sky patches for color grading and gradient correction. For linear input, you can also even out sky brightness before filtering.')
        w.chk_background=QCheckBox('Equalize background gradient')
        w.chk_background.setToolTip('Remove uneven sky brightness from each linear channel while keeping the average fitted sky level. Check that the samples avoid faint corona first.')
        panel.addWidget(w.chk_background)
        w.combo_background_degree=ScrollSafeComboBox()
        w.combo_background_degree.addItem('Plane (degree 1)',1)
        w.combo_background_degree.addItem('Quadratic (degree 2)',2)
        w.combo_background_degree.setToolTip('Use at least six well-spaced patches for a plane or twelve for a curved surface. Changing models keeps your sample positions.')
        model_label=QLabel('Background model')
        model_label.setToolTip(w.combo_background_degree.toolTip())
        panel.addWidget(model_label)
        panel.addWidget(w.combo_background_degree)
        w.combo_background_degree.currentIndexChanged.connect(lambda _:self.invalidate(False))
        w.sl_background_radius,_=create_slider_float('Exclude corona (disk radii)',15,60,30,10.,panel,
            tooltip='Keep sky patches outside this distance from the Sun, measured in solar radii. Increasing it can protect faint rays. Changing it replaces your sample positions.')
        w.sl_background_grid,_=create_slider('Samples per row',5,25,default_sky_grid(False),panel,
            tooltip='The default grid uses 5 positions per axis for a full image and 15 for a crop. Only patches outside the circle with at least 90% valid pixels contribute. Changing density replaces manual edits.')
        w.btn_background_generate=QPushButton('Regenerate samples')
        w.btn_background_generate.setToolTip('Replace all sky patches, including manual edits, with a fresh grid. EIP shows the patches and updates the fit if equalization is on.')
        panel.addWidget(w.btn_background_generate)
        w.btn_background_samples=QPushButton('Show / edit sky samples')
        w.btn_background_samples.setCheckable(True)
        w.btn_background_samples.setToolTip('Left-click outside the circle to add a sky patch. Right-click a patch to remove it. Middle-drag to pan. Ctrl-click (Command-click on Mac) moves the solar center.')
        panel.addWidget(w.btn_background_samples)
        w.lbl_background_fit=QLabel('Background equalization is off.')
        w.lbl_background_fit.setWordWrap(True)
        w.lbl_background_fit.setToolTip('Check whether the background fit succeeded. If it failed, spread more clear sky patches across both axes of the working image.')
        panel.addWidget(w.lbl_background_fit)
        w.chk_background.toggled.connect(lambda _:self.invalidate(False))
        w.sl_background_radius.valueChanged.connect(lambda _:self.invalidate(True))
        w.sl_background_grid.valueChanged.connect(lambda _:self.invalidate(True))
        w.btn_background_generate.clicked.connect(self.generate)
        w.btn_background_samples.toggled.connect(self.overlay)
        w.export_crop.toggle.toggled.connect(
            lambda active: w.btn_background_samples.setChecked(False) if active else None)
        w.image_label.background_point_added.connect(self.add_point)
        w.image_label.background_point_removed.connect(self.remove_point)
        layout.addWidget(w.sec_background)

    def geometry(self):
        return tuple(float(getattr(self.w,'txt_'+key).value_text()) for key in ('x','y','r'))

    def warmth_parameters(self, *, read_only=False):
        """Copy native sky sampling settings for preview/export worker snapshots."""
        if not read_only:
            self.ensure_grade_samples()
        points = self._sample_grid() if read_only and self._needs_grade_samples() else self.points
        return dict(geometry=self.geometry(), radius=self.w.sl_background_radius.value()/10,
                    grid=self.w.sl_background_grid.value(),
                    points=None if points is None else list(points))

    def _sample_grid(self):
        w = self.w
        return sample_grid(w.full_raw_image.shape, self.geometry(),
                           w.sl_background_radius.value()/10, w.sl_background_grid.value())

    def restore_samples(self, project):
        """Only active, working-canvas positions go to fitting and overlays."""
        active = project.get('background_samples')
        self.points = None if active is None else list(map(tuple, active))
        self.hidden_samples = list(map(tuple, project.get('hidden_background_samples', ())))

    def clear_samples(self):
        self.points = None
        self.hidden_samples = []

    def _needs_grade_samples(self):
        w = self.w
        return (w.chk_neutral_grade.isChecked() and w.full_source_rgb is not None
                and w.full_raw_image is not None and not self.points and not self.hidden_samples)

    def ensure_grade_samples(self):
        """Initialize an empty grade recipe without replacing its saved samples."""
        if self._needs_grade_samples():
            self.points = self._sample_grid()
            self.overlay()

    def invalidate(self,regenerate=True):
        w=self.w
        if getattr(w,'_restoring_settings',False):return
        if regenerate:self.clear_samples()
        if self.base is not None or w.full_raw_image is not None:
            self.dirty=True
            w.lbl_background_fit.setText('Settings changed — recalculate background.' if w.chk_background.isChecked() else
                                        'Disabled — recalculate to restore original input.')
            w.dispatch_pipeline_request_if_auto()
        self.overlay()
        w.on_colour_changed()

    def generate(self):
        w=self.w
        if w.full_raw_image is None:return
        try:self.points=self._sample_grid()
        except ValueError as error:
            w.lbl_background_fit.setText(str(error));return
        self.hidden_samples = []
        w.btn_background_samples.setChecked(True)
        self.invalidate(False)
        if w.chk_background.isChecked():w.dispatch_pipeline_request()

    def overlay(self,*_):
        w=self.w
        try:radius=self.geometry()[2]*w.sl_background_radius.value()/10
        except ValueError:radius=0
        w.image_label.set_background_samples(self.points or [],radius,w.btn_background_samples.isChecked())

    def add_point(self,x,y):
        w=self.w
        point=(int(x),int(y))
        try:
            if not sample_allowed(point,w.full_raw_image.shape,self.geometry(),w.sl_background_radius.value()/10):
                w.lbl_background_fit.setText('Sample rejected: inside excluded corona or too close to the image edge.')
                return
            if self.points is None:
                self.points=self._sample_grid()
        except (ValueError,TypeError):return
        if self.hidden_samples:
            crop = w.source_crop
            absolute = (point[0] + crop.x, point[1] + crop.y)
            self.hidden_samples = [p for p in self.hidden_samples if p[1:] != absolute]
        if len(self.points) + len(self.hidden_samples) >= 5000:
            w.lbl_background_fit.setText('Maximum of 5000 sky samples reached, including hidden samples.');return
        if point not in self.points:self.points.append(point)
        self.invalidate(False)

    def remove_point(self,x,y):
        if not self.points:return
        points=np.asarray(self.points)
        index=int(np.argmin(np.sum((points-[x,y])**2,axis=1)))
        rect=self.w.image_label.image_rect()
        scale=rect.width()/self.w.image_label.native_w
        if np.linalg.norm(points[index]-[x,y])*scale<=12:
            self.points.pop(index);self.invalidate(False)

    def reset_source(self,loaded,project):
        self.base=loaded;self.report=None
        slider = self.w.sl_background_grid
        default = default_sky_grid(self.w.source_crop is not None and not self.w.source_crop.entire)
        grid = slider.value()
        if project is None and grid == slider.property('reset_value'):
            grid = default
        elif project is not None:
            grid = project['controls']['sl_background_grid']['value']
        slider.setProperty('reset_value', default)
        with QSignalBlocker(slider):
            slider.setValue(grid)
        update_slider_display(slider)
        self.linear_baseline = self.nxt_report = None
        self.w.btn_nxt_diff.setEnabled(False)
        if project is None:
            nxt_controls.reset(self.w)
            self.clear_samples()
        self.dirty=self.w.chk_background.isChecked() or self.w.chk_nxt.isChecked()
        self.w.lbl_background_fit.setText('Background fit pending.' if self.w.chk_background.isChecked() else 'Background equalization is off.')
        self.overlay()

    def start(self):
        w=self.w
        if self.thread is not None:return
        if self.base is None:
            self.base=dict(full=w.full_raw_image,rgb=w.full_source_rgb,preview=w.preview_image)
        try:
            if w.chk_background.isChecked() and w.combo_input_state.currentData()!='linear':
                raise ValueError('Background equalization requires linear input')
            nxt = nxt_controls.snapshot(w)
            function = partial(_prepare, nxt=nxt) if nxt else equalize_background
            self.thread=TaskThread(function,self.base,*self.fit_parameters(),parent=w)
            if nxt:
                self.cancel_event = nxt[-1]
                self.progress = nxt_controls.progress(w, self.cancel_event)
                self.thread.nxt_revision = w._preview_revision
            self.thread.finished.connect(self.finished)
            w.control_sidebar.setEnabled(False);w.zoom_toolbar.setEnabled(False)
            w.status_label.setText('Status: Preparing NXT…' if nxt else 'Status: Fitting background model…')
            self.thread.start()
            if self.export_pending:
                w.show_export_progress('Preparing export input…', cancellable=False)
        except Exception as error:
            self.thread=None;self.export_pending=False;w.lbl_background_fit.setText(str(error));w.status_label.setText(f'Status: Preparation failed — {error}')

    def fit_parameters(self):
        w=self.w
        geometry=self.geometry()
        if not np.isfinite(geometry).all() or geometry[2] <= 0:
            raise ValueError('Background geometry must be finite with a positive radius')
        return (geometry,w.sl_background_radius.value()/10,w.sl_background_grid.value(),
                None if self.points is None else list(self.points),w.chk_background.isChecked(),
                w.combo_background_degree.currentData())

    def finished(self):
        w=self.w;thread=self.thread;self.thread=None
        cancelled = self.cancel_event is not None and self.cancel_event.is_set()
        if self.progress is not None:
            self.progress.reset()
            self.progress.deleteLater()
            self.progress = self.cancel_event = None
        w.control_sidebar.setEnabled(True);w.zoom_toolbar.setEnabled(True)
        if self.export_pending:
            w.hide_export_progress('Preparation finished')
        try:
            if w._closing:return
            if cancelled:
                self.export_pending = False
                w.has_pending_request = False
                w.status_label.setText('Status: NXT cancelled. Calculate to retry.')
                return
            if (thread.args[0] is not self.base or thread.args[1:] != self.fit_parameters()
                    or getattr(thread, 'nxt_revision', w._preview_revision) != w._preview_revision):
                self.dirty=True
                if w.auto_calculate or w.has_pending_request or self.export_pending:
                    w.dispatch_pipeline_request()
                return
            if thread.error is not None:raise ValueError(thread.error)
            result=thread.result
            self.nxt_report = result.get('nxt')
            self.linear_baseline = result.get('linear_baseline')
            w.btn_nxt_diff.setEnabled(self.linear_baseline is not None)
            self.points=result['points'];self.report=result['report'];self.dirty=False
            w.full_raw_image=result['full'];w.full_source_rgb=result['rgb']
            w._display_reference_source=w.full_raw_image;w._display_bounds=result.get('display_bounds')
            w.raw_image=w.preview_image=result['preview'];w.processed_image=w.raw_image
            w._has_layer_result=False;w._full_cache=None
            w._half_cache=w._half_source=None
            w._colour_cache=w._preview_colour_cache=None;w._colour_revision+=1
            w._native_display_revision=w._native_filter_revision=None
            w.lbl_background_fit.setText(f"Degree {self.report['degree']} fitted: {self.report['inliers']}/{self.report['samples']} sky samples; mean sky preserved." if self.report else 'Background equalization is off.')
            self.overlay();w.render_matrix_to_screen()
            if self.export_pending:
                self.export_pending=False;w.export_image_action()
            else:w.dispatch_pipeline_request()
        except Exception as error:
            self.export_pending=False
            w.lbl_background_fit.setText(str(error));w.status_label.setText(f'Status: Preparation failed — {error}')
        finally:
            thread.deleteLater();w._finish_close()
