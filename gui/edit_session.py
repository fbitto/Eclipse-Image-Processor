"""Per-document history, comparison slots, crash snapshots and portable filter settings."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from html import escape
import json
import os
from pathlib import Path
from uuid import uuid4

import psutil
from PySide6.QtCore import QObject, QStandardPaths, QThread, QTimer, QSaveFile, QIODevice
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QSlider, QApplication, QFileDialog, QHBoxLayout, QMenu,
                               QMessageBox, QPushButton, QWidget)

from core.export_estimate import forecast
from core.layer_engine import ORDER, engine_for
from core.project_settings import write_settings
from core.source_crop import SourceCrop
from .background_tasks import TaskThread
from .project_settings import (capture_settings, controls, filter_widgets, restore_settings,
                               validate_settings)


_OPTIONAL_MIX = {'sl_limb_width', 'chk_fnrgf_adaptive_fade'}
_PROMINENCE_KEYS = {'chk_prominences', 'chk_natural_prominences', 'sl_prominence_exposure',
                    'sl_prominence_saturation', 'sl_prominence_contrast', 'sl_prominence_edge_softness',
                    'chk_prominence_fine_tones'}


def preset_for(window, state):
    keys = set(filter_widgets(window))
    values = state['controls']
    if values['chk_prominences']['value']:
        keys.update(_PROMINENCE_KEYS)
        # Projects omit Original, but presets must distinguish it from leaving the layer alone.
        values = {'chk_natural_prominences': dict(kind='check', value=False), **values}
    keys.update(k for k in state['controls'] if k.startswith(
        ('combo_normalization_mode', 'chk_statistics_', 'sl_statistics_')))
    sections = ['sec_' + k for k in (*ORDER, 'achf')]
    return dict(format='eip-filter-preset', version=1,
                controls={k:v for k,v in values.items() if k in keys},
                active={k:state['sections'][k]['active'] for k in sections},
                radial_profiles=state.get('radial_profiles', {}),
                **({'radial_contrast': state['radial_contrast']} if state.get('radial_contrast') else {}))


def with_preset(window, state, data):
    template = preset_for(window, state)
    if (not isinstance(data, dict) or data.keys() - {'radial_contrast'} != template.keys() - {'radial_contrast'}
            or data['format'] != template['format'] or data['version'] != 1
            or not isinstance(data['active'], dict) or data['active'].keys() != template['active'].keys()
            or not isinstance(data['controls'], dict)
            or data['controls'].keys() - _PROMINENCE_KEYS - _OPTIONAL_MIX !=
               template['controls'].keys() - _PROMINENCE_KEYS - _OPTIONAL_MIX):
        raise ValueError('Incompatible EIP filter preset')
    emission = data['controls'].keys() & _PROMINENCE_KEYS
    if emission and emission not in (_PROMINENCE_KEYS, _PROMINENCE_KEYS - {'chk_prominence_fine_tones'}):
        raise ValueError('Incomplete prominence preset')
    result = deepcopy(state)
    if emission:
        # A saved Natural recipe from before Fine tones must restore the original curve.
        result['controls'].pop('chk_prominence_fine_tones', None)
    for key in _OPTIONAL_MIX:
        result['controls'].pop(key, None)
    result['controls'].update(data['controls'])
    for k, active in data['active'].items():
        result['sections'][k]['active'] = active
    # Basic would silently switch off RHEF, including on a saved copy of Soft lunar limb.
    if result['ui_mode'] == 'basic' and data['active']['sec_rhef']:
        result['ui_mode'] = 'standard'
    result['radial_profiles'] = data['radial_profiles']
    if 'radial_contrast' in data:
        result['radial_contrast'] = data['radial_contrast']
    else:
        result.pop('radial_contrast', None)
    return validate_settings(window, result)


def soft_limb_preset(window, state, *, smooth_start=False):
    """L7.15 and L7.18 photographic presets use the same numerical layers."""
    data = deepcopy(preset_for(window, state))
    for section in data['active']:
        data['active'][section] = section in ('sec_fnrgf', 'sec_rhef')
    values = data['controls']
    values['chk_achf_adaptive']['value'] = False
    for variant in window.achf_ael_controls:
        values[f'achf_ael_controls.{variant}.enabled']['value'] = False
    for name, option in (('combo_fnrgf_mode', 'continuous'), ('combo_rhef_mode', 'continuous'),
                         ('combo_fnrgf_width', 'STD'), ('combo_fnrgf_binning', 'Linear')):
        combo = getattr(window, name)
        index = combo.findData(option) if option == 'continuous' else combo.findText(option)
        values[name].update(value=index, text=combo.itemText(index))
    for key in ('fnrgf', 'rhef'):
        values[f'sl_{key}_opacity']['value'] = 40
        values[f'sl_{key}_rad']['value'] = 10
        # The filter cutoff is circular and solar even when the lunar mask is elliptical.
        onset = [[1., 0.], [1.05, .4]] if smooth_start else [[1., .3]]
        data['radial_profiles'][key] = dict(enabled=True, points=onset + [[1.2, 1.], [3., 1.]])
    values['sl_limb_width'] = dict(kind='slider', value=25)
    values.pop('chk_fnrgf_adaptive_fade', None)
    # Approximate the study's 100 rings from 1 to 6 R with integer native widths.
    width = window.sl_fnrgf_bin_px
    ring_px = min(width.maximum(), max(width.minimum(), round(float(state['geometry']['r']) / 20)))
    for name, value in (('fnrgf_rmax', 60), ('fnrgf_bin_px', ring_px), ('fnrgf_ord', 3),
                        ('fnrgf_seg', 5), ('fnrgf_cut', 0), ('fnrgf_fade', 0), ('rhef_bin', 20)):
        values['sl_'+name]['value'] = value
    data['radial_profiles']['fnrgf']['points'].append([5.9, 0.])
    # Bypass custom contrast without losing the user's points.
    if 'fnrgf' in data.get('radial_contrast', {}):
        data['radial_contrast']['fnrgf']['enabled'] = False
    return data


class RecoveryWriter(QThread):
    """Serialize a detached snapshot without touching Qt widgets or image arrays."""
    error = None

    def run(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_settings(self.path, self.source, self.state, {}, {})
        except Exception as exc:
            self.error = str(exc)


def estimate_folder(engine, source, params, rgb, layers, folder, crop, display, cold, prominences,
                    background=None):
    post = display.get('nxt_post') or {}
    def report(frame):
        return forecast(engine, source, params, rgb, layers, folder, frame,
                        bool(post.get('intensity') or post.get('colour')), cold=cold,
                        prominences=prominences, grades=2 if display.get('neutral_grade') is not None else 0,
                        grade_radius=background['geometry'][2] if (background or {}).get('geometry') is not None else None,
                        dark=bool(display.get('dark_structure', {}).get('amount')))
    location = f'Free space checked in {folder}\n\n'
    if not crop:
        return location + report(None)
    full = report(replace(crop, mode='full'))
    try:
        first = report(replace(crop, mode='first'))
        if display.get('neutral_grade') is not None:
            crop.export_background(background, source.shape, neutral_grade=True)
    except ValueError as exc:
        first = f'Unavailable — {exc}'
    return location + 'Process full image\n' + full + '\n\nCrop first\n' + first


def estimate_html(report):
    """Keep long comparisons readable even when the platform bolds message boxes."""
    lines = []
    for line in report.splitlines():
        text = escape(line.removeprefix('Warning — '))
        if line in ('Process full image', 'Crop first') or line.startswith(('Warning — ', 'Unavailable — ')):
            text = f'<b>{text}</b>'
        lines.append(text)
    return '<div style="font-weight: normal">' + '<br>'.join(lines) + '</div>'


class EditSession(QObject):
    def __init__(self, window, layout):
        super().__init__(window)
        self.window = w = window
        self.original = self.state = self.pending = self.writer = self.task = None
        self.recovery = self.editor = None
        self.past, self.future, self.slots = [], [], {}
        self.bar = QWidget()
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.bar)

        def button(text, tip, action):
            item = QPushButton(text)
            item.setToolTip(tip)
            if action:
                item.clicked.connect(action)
            row.addWidget(item)
            return item

        self.undo = button('Undo', 'Undo the last project edit, including a change of crop.', self.backward)
        self.redo = button('Redo', 'Restore the last edit you undid.', self.forward)
        for key, action in ((QKeySequence.StandardKey.Undo, self.backward),
                            (QKeySequence.StandardKey.Redo, self.forward)):
            QShortcut(QKeySequence(key), w).activated.connect(action)
        self.recall = {}
        for label in 'AB':
            button('Set '+label, f'Store the current project settings in slot {label} for this image.',
                   lambda checked, k=label: self.store(k))
            self.recall[label] = button(label, f'Recall slot {label} for comparison. Undo returns to the previous settings.',
                                        lambda checked, k=label: self.compare(k))
        menu_button = button('Presets', 'Save or load filters, radial curves and active prominence settings. Keeps this image and geometry.', None)
        menu = QMenu(menu_button)
        menu.addAction('Save filter preset…', lambda: self.preset(True))
        menu.addAction('Load filter preset…', lambda: self.preset(False))
        menu.addSeparator()
        menu.addAction('Soft lunar limb · FNRGF + RHEF', self.soft_limb)
        menu.addAction('Smooth start · FNRGF + RHEF', lambda: self.soft_limb(smooth_start=True))
        menu_button.setMenu(menu)
        self.radial = button('Radial curves…', 'Adjust opacity for each layer and contrast for NRGF and FNRGF by solar radius. The count shows enabled nonuniform curves.', self.curves)
        self.estimate = button('Estimate…', 'Estimate export time, RAM and disk space, including temporary PSB files. Free space is checked in the source image folder. No files are written.', self.estimate_export)
        row.addStretch()
        self.recover = QPushButton('Recover…')
        self.recover.setToolTip('Open the last automatic settings snapshot from an interrupted session.')
        self.recover.hide()
        layout.addWidget(self.recover)
        self.bar.setEnabled(False)
        self.timer = QTimer(self)
        # Fallback for compound edits such as custom sky points and the limb.
        self.timer.setInterval(800)
        self.checkpoint = QTimer(self)
        self.checkpoint.setSingleShot(True)
        self.checkpoint.setInterval(0)
        self.checkpoint.timeout.connect(self.poll)
        self.timer.timeout.connect(self.poll)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(1500)
        self.save_timer.timeout.connect(self.save)

    def enable_recovery(self, directory=None):
        root = Path(directory or QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation)) / 'recovery'
        if self.recovery is None:
            self.recovery = root / f'{os.getpid()}-{uuid4().hex}.json'
        if self.recover.menu():
            self.recover.menu().deleteLater()
        menu = QMenu(self.recover)
        self.recover.setMenu(menu)
        for path in root.glob('*.json'):
            pid = path.stem.partition('-')[0]
            if not pid.isdigit() or len(pid) > 9:
                continue
            try:
                stamp = path.stat().st_mtime
                if psutil.pid_exists(int(pid)) and psutil.Process(int(pid)).create_time() <= stamp:
                    continue
                title = datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M:%S')
                if path.stat().st_size <= 2 << 20:
                    source = json.loads(path.read_text('utf-8')).get('source', '')
                    title += ' · ' + Path(source).name
            except psutil.AccessDenied:
                continue
            except (OSError, ValueError, TypeError, AttributeError, psutil.Error):
                title = path.name
            menu.addAction('Restore ' + title, lambda checked=False, p=path: self.restore_file(p))
            menu.addAction('Discard ' + title, lambda checked=False, p=path: self.discard(p))
        self.recover.setVisible(bool(menu.actions()))

    def discard(self, path):
        if QMessageBox.question(self.window, 'Discard recovery', 'Delete this recovery snapshot?') == QMessageBox.StandardButton.Yes:
            try:
                path.unlink(missing_ok=True)
                self.enable_recovery(self.recovery.parent.parent)
            except OSError as exc:
                self.error(exc)

    def restore_file(self, path):
        if not self.busy():
            self.window.open_file(str(path))

    def error(self, exc):
        self.window.status_label.setText(f'Error: {exc}')

    def busy(self):
        w = self.window
        return bool(w._closing or w._load_thread or w._source_dialog or w._export_thread
                    or w.background.thread or self.editor)

    def schedule(self, *_):
        if not self.busy() and not getattr(self.window, '_restoring_settings', False):
            self.checkpoint.start()

    def loaded(self):
        w = self.window
        if self.original is None:
            # Commit a drag once, after all linked controls have settled.
            for widget in controls(w).values():
                if isinstance(widget, QSlider):
                    widget.sliderReleased.connect(self.schedule)
                elif isinstance(widget, QComboBox):
                    widget.activated.connect(self.schedule)
                elif isinstance(widget, QAbstractButton):
                    widget.clicked.connect(self.schedule)
            for section in capture_settings(w)['sections']:
                getattr(w, section).toggled_active.connect(self.schedule)
            w.export_crop.drag_finished.connect(self.schedule)
        if w.original is not self.original:
            self.original = w.original
            self.state = None
            self.past.clear()
            self.future.clear()
            self.slots.clear()
        if self.pending:
            self.move(*self.pending)
            self.pending = None
            self.state = capture_settings(w)
        self.record(capture_settings(w))
        self.bar.setEnabled(not self.busy())
        self.timer.start()

    def poll(self):
        w = self.window
        if self.original is None:
            return
        self.recover.setEnabled(not self.busy())
        self.bar.setEnabled(not self.busy())
        if self.busy() or QApplication.mouseButtons() or getattr(w, '_restoring_settings', False):
            return
        try:
            state = capture_settings(w)
            if state != self.state:
                validate_settings(w, state)
                self.record(state)
        except (ValueError, TypeError):
            return  # Geometry text may be incomplete while typing.

    def record(self, state):
        if self.state != state:
            if self.state is not None:
                self.push(self.past, self.state)
                self.future.clear()
            self.state = state
            if self.recovery:
                self.save_timer.start()
        self.update_buttons()

    def update_buttons(self):
        from core.radial_profile import active_profile
        self.undo.setEnabled(bool(self.past))
        self.redo.setEnabled(bool(self.future))
        for label, item in self.recall.items():
            item.setEnabled(label in self.slots)
        count = sum(active_profile(self.state, k, field) is not None
                    for field in ('radial_profiles', 'radial_contrast') for k in self.state.get(field, {}))
        self.radial.setText('Radial curves' + (f' ({count})' if count else '') + '…')

    @staticmethod
    def push(stack, state):
        stack.append(state)
        del stack[:-60]

    def move(self, stack, opposite):
        self.push(opposite, self.state)
        self.state = stack.pop()
        if self.recovery:
            self.save_timer.start()

    def apply(self, target, stack=None, opposite=None):
        w = self.window
        if self.busy():
            return
        try:
            target = validate_settings(w, target)
            if self.state.get('source_crop') != target.get('source_crop'):
                crop = (SourceCrop.read(target['source_crop'], w.original.mono.shape)
                        if 'source_crop' in target else w.original.canvas)
                w._prepare_canvas(w.original, crop, target)
                if stack is not None:
                    self.pending = stack, opposite
                return
            # Presentation-only changes recompose even in manual mode.
            previous, controls = self.state['controls'], target['controls']
            if (all(self.state.get(k) == target.get(k) for k in
                    (self.state.keys() | target.keys()) - {'radial_profiles', 'radial_contrast', 'controls'})
                    and all(previous.get(k) == controls.get(k) for k in
                            (previous.keys() | controls.keys()) - _OPTIONAL_MIX - _PROMINENCE_KEYS)):
                w.radial_profiles = deepcopy(target.get('radial_profiles', {}))
                w.radial_contrast = deepcopy(target.get('radial_contrast', {}))
                for key in _OPTIONAL_MIX | _PROMINENCE_KEYS:
                    if controls.get(key) != previous.get(key):
                        widget = getattr(w, key)
                        if isinstance(widget, QSlider):
                            widget.setValue(controls.get(key, {}).get('value', 0))
                        else:
                            widget.setChecked(controls.get(key, {}).get('value', False))
                w.presentation_timer.stop()
                w.render_matrix_to_screen()
            else:
                dirty = w.background.dirty
                same_source = all(self.state.get(k) == target.get(k) for k in
                                  ('geometry', 'limb', 'background_samples', 'hidden_background_samples'))
                same_source &= all(self.state['controls'].get(k) == target['controls'].get(k)
                                   for k in ('chk_background', 'combo_background_degree',
                                             'sl_background_grid', 'sl_background_radius',
                                             'combo_input_state', 'chk_nxt', 'sl_nxt_intensity', 'sl_nxt_colour'))
                restore_settings(w, target)
                if same_source:
                    w.background.dirty = dirty
                w.trigger_circle_redraw()
                w.background.overlay()
                w.dispatch_pipeline_request_if_auto()
            if stack is not None:
                self.move(stack, opposite)
                self.state = capture_settings(w)
                self.update_buttons()
            else:
                self.record(capture_settings(w))
        except (ValueError, TypeError, KeyError, MemoryError) as exc:
            self.error(exc)

    def backward(self):
        self.poll()
        if self.past:
            self.apply(self.past[-1], self.past, self.future)

    def forward(self):
        self.poll()
        if self.future:
            self.apply(self.future[-1], self.future, self.past)

    def store(self, label):
        self.poll()
        self.slots[label] = self.state
        self.update_buttons()

    def compare(self, label):
        self.poll()
        self.apply(self.slots[label])

    def soft_limb(self, *, smooth_start=False):
        if self.busy() or self.state is None:
            return
        self.poll()
        try:
            data = soft_limb_preset(self.window, self.state, smooth_start=smooth_start)
            self.apply(with_preset(self.window, self.state, data))
        except (ValueError, TypeError, KeyError) as exc:
            self.error(exc)

    def preset(self, save):
        if self.busy():
            return
        self.poll()
        pick = QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        path, _ = pick(self.window, 'Save filter preset' if save else 'Load filter preset',
                       '', 'EIP filter preset (*.json)')
        if not path:
            return
        try:
            if save:
                dest = Path(path)
                if dest.suffix.lower() != '.json':
                    dest = Path(path + '.json')
                    if dest.exists():
                        raise FileExistsError(f'Choose the existing file directly to replace it — {dest}')
                from core.export_paths import protect_source
                protect_source([dest], self.window.source_path)
                file = QSaveFile(str(dest))
                data = json.dumps(preset_for(self.window, self.state), indent=2, allow_nan=False).encode()
                if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
                    raise OSError(file.errorString())
            else:
                if Path(path).stat().st_size > 2 << 20:
                    raise ValueError('Preset exceeds 2 MiB')
                self.apply(with_preset(self.window, self.state, json.loads(Path(path).read_text('utf-8'))))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.error(exc)

    def save(self):
        if self.window._closing or self.state is None:
            return
        if self.writer:
            self.save_timer.start()
            return
        try:
            state = validate_settings(self.window, self.state)
        except (TypeError, ValueError):
            return
        self.writer = task = RecoveryWriter(self)
        task.path, task.source, task.state = self.recovery, self.original.path, deepcopy(state)
        task.finished.connect(self.saved)
        task.start()

    def saved(self):
        task, self.writer = self.writer, None
        task.deleteLater()
        if task.error:
            self.error('Automatic recovery save failed. ' + task.error)
        self.window._finish_close()

    def close(self):
        self.timer.stop()
        self.checkpoint.stop()
        self.save_timer.stop()
        if self.writer or self.task:
            return False
        if self.recovery:
            try:
                self.recovery.unlink(missing_ok=True)
            except OSError as exc:
                self.error(exc)
        return True

    def curves(self):
        if not self.busy():
            from .radial_editor import RadialEditor
            self.poll()
            try:
                params = self.window.collect_filter_parameters(None, unscaled=True)
                self.editor = RadialEditor(self.window, params)
            except (ValueError, TypeError, MemoryError) as exc:
                self.error(exc)
                return
            self.editor.finished.connect(self.curves_finished)
            self.editor.open()

    def curves_finished(self, result):
        self.editor.deleteLater()
        self.editor = None
        self.poll()

    def estimate_export(self):
        w = self.window
        if self.task or self.busy():
            return
        try:
            folder = str(Path(w.source_path).parent)
            source = w.full_raw_image
            params = w.collect_filter_parameters(source.shape, include_mask=False)
            engine = engine_for(w.filter_worker).snapshot(source, source)
            display = w.collect_display_parameters()
            crop = w.export_crop.selection
            background = (w.background.warmth_parameters(read_only=True)
                          if crop and display.get('neutral_grade') is not None else None)
            self.task = TaskThread(estimate_folder, engine, source, params, w.full_source_rgb is not None,
                w.combo_layers_format.currentData() if w.chk_export_layers.isChecked() else None,
                folder, crop, display, w.background.dirty,
                w.chk_prominences.isEnabled() and w.chk_prominences.isChecked(), background, parent=w)
            self.estimate.setEnabled(False)
            self.task.finished.connect(self.estimated)
            self.task.start()
        except (ValueError, TypeError, MemoryError) as exc:
            self.error(exc)

    def estimated(self):
        task, self.task = self.task, None
        self.estimate.setEnabled(True)
        task.deleteLater()
        if not self.window._closing:
            QMessageBox.information(self.window, 'Approximate export cost', estimate_html(task.error or task.result))
        self.window._finish_close()
