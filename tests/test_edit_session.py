"""Project-level edits, comparison and crash recovery without source duplication."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication
import tifffile

from core.export_crop import ExportCrop
from core.project_settings import read_settings
from core.source_crop import SourceCrop
from gui.app import EclipseProcessorApp
from gui.edit_session import preset_for, with_preset
from gui.project_settings import capture_settings
from gui_wait import close_window, wait_for_gui
from test_source_crop import until


class EditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'image.tif'
        y, x = np.indices((240, 360))
        r = np.hypot(x-180, y-120)
        tifffile.imwrite(self.path, np.where(r > 30, .1+np.exp(-r/40), np.nan).astype(np.float32))
        self.w = w = EclipseProcessorApp()
        self.addCleanup(close_window, w)
        w.auto_calculate = False
        self.e = w.edits
        with patch('gui.app.prompt_on_open', return_value=False):
            w.open_file(str(self.path))
            wait_for_gui(w)
        self.assertIsNotNone(self.e.state, w.status_label.text())

    def test_radial_dialog_hover_and_tooltips_stay_in_the_dialog(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QHelpEvent

        self.w.show()
        self.e.curves()
        editor = self.e.editor
        try:
            # Entering the dialog itself also passes through the main window's filter.
            enter = QEvent(QEvent.Type.Enter)
            self.assertFalse(self.w.in_window_tooltips.eventFilter(editor, enter))
            self.assertFalse(editor.tips.eventFilter(editor, enter))
            self.assertIs(editor.window(), editor)
            for field in (editor.radius, editor.weight):
                self.assertEqual(field.lineEdit().toolTip(), field.toolTip())
            graph = editor.graph
            point = graph.rect().center()
            self.app.sendEvent(graph, QHelpEvent(QEvent.Type.ToolTip, point, graph.mapToGlobal(point)))
            self.assertIs(editor.tips.pending_widget, graph)
            self.assertIsNot(self.w.in_window_tooltips.pending_widget, graph)
            editor.tips._show_pending()
            self.assertTrue(editor.tips.panel.isVisible())
            self.assertEqual(editor.tips.label.text(), graph.toolTip())
        finally:
            editor.reject()

    def test_insert_samples_the_fitted_curve(self):
        from core.radial_profile import opacity_curve
        self.e.curves()
        editor = self.e.editor
        points = [[1., 1.], [2., .75], [4., .35], [6., .2]]
        editor.replace(points)
        editor.insert()
        self.assertEqual(editor.points[1][0], 1.5)
        self.assertAlmostEqual(editor.points[1][1], float(opacity_curve(points)(1.5)), delta=.00005)
        editor.reject()

    def test_edit_recall_and_cancel(self):
        e, w = self.e, self.w
        e.store('A')
        e.curves()
        d = e.editor
        d.weight.setValue(20)
        d.copy()
        d.layers.setCurrentIndex((d.layers.currentIndex()+1) % d.layers.count())
        d.paste.click()
        d.accept()
        e.store('B')
        self.assertEqual(len(w.radial_profiles), 2)
        e.compare('A')
        self.assertFalse(w.radial_profiles)
        e.compare('B')
        self.assertEqual(len(w.radial_profiles), 2)
        e.backward()
        self.assertFalse(w.radial_profiles)
        e.forward()
        self.assertEqual(len(w.radial_profiles), 2)
        e.curves()
        e.editor.reset()
        e.editor.reject()
        self.assertEqual(len(w.radial_profiles), 2)

    def test_radial_contrast_is_independent_and_survives_history_and_presets(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        e, w = self.e, self.w
        original = capture_settings(w)
        legacy = preset_for(w, original)
        e.store('A')
        e.curves()
        d = e.editor
        d.layers.setCurrentIndex(d.layers.findData('nrgf'))
        d.weight.setValue(70)
        d.kind.setCurrentIndex(1)
        self.assertEqual(d.weight.value(), 100)
        graph = d.graph
        QTest.mousePress(graph, Qt.MouseButton.LeftButton, pos=graph.point(1., 1.).toPoint())
        QTest.mouseMove(graph, graph.point(1., .4).toPoint())
        QTest.mouseRelease(graph, Qt.MouseButton.LeftButton, pos=graph.point(1., .4).toPoint())
        self.assertAlmostEqual(d.weight.value(), 40, delta=1)
        d.copy()
        d.layers.setCurrentIndex(d.layers.findData('fnrgf'))
        d.paste.click()
        d.bypass.click()
        d.layers.setCurrentIndex(d.layers.findData('ael_iso_01'))
        self.assertFalse(d.kind.isEnabled())
        self.assertEqual(d.kind.currentIndex(), 0)
        d.accept()
        e.store('B')
        state = capture_settings(w)
        self.assertEqual(w.radial_profiles['nrgf']['points'][0][1], .7)
        self.assertFalse(w.radial_contrast['fnrgf']['enabled'])
        self.assertEqual(w.radial_contrast['nrgf']['points'], w.radial_contrast['fnrgf']['points'])
        self.assertEqual(w.collect_filter_parameters(None, unscaled=True)['radial_contrast'], w.radial_contrast)
        self.assertNotIn('radial_contrast', with_preset(w, state, legacy))
        preset = preset_for(w, state)
        self.assertEqual(with_preset(w, original, preset)['radial_contrast'], w.radial_contrast)
        e.backward()
        self.assertFalse(w.radial_contrast)
        e.forward()
        self.assertEqual(w.radial_contrast, state['radial_contrast'])
        e.compare('A')
        self.assertFalse(w.radial_contrast)
        e.compare('B')
        e.curves()
        d = e.editor
        d.layers.setCurrentIndex(d.layers.findData('nrgf'))
        d.kind.setCurrentIndex(1)
        d.reset()
        self.assertNotIn('nrgf', w.radial_contrast)
        d.reject()
        self.assertEqual(w.radial_contrast, state['radial_contrast'])

    def test_lunar_transition_legacy_preset_history_and_project(self):
        from gui.project_settings import restore_settings
        w, e = self.w, self.e
        old = capture_settings(w)
        legacy = preset_for(w, old)
        self.assertNotIn('sl_limb_width', legacy['controls'])
        self.assertNotIn('sec_limb', old['sections'])
        e.store('A')
        w.sl_limb_width.setValue(25)
        e.poll()
        e.store('B')
        state = capture_settings(w)
        self.assertEqual(w.collect_filter_parameters(None, unscaled=True)['limb_width_px'], 2.5)
        self.assertNotIn('sl_limb_width', with_preset(w, state, legacy)['controls'])
        e.backward()
        self.assertEqual(w.sl_limb_width.value(), 0)
        e.forward()
        self.assertEqual(w.sl_limb_width.value(), 25)
        e.compare('A')
        self.assertEqual(w.sl_limb_width.value(), 0)
        e.compare('B')
        self.assertEqual(w.sl_limb_width.value(), 25)
        restore_settings(w, old)
        self.assertEqual(w.sl_limb_width.value(), 0)
        restore_settings(w, with_preset(w, capture_settings(w), preset_for(w, state)))
        self.assertEqual(w.sl_limb_width.value(), 25)
        w.limb.protect.setChecked(True)
        self.assertFalse(w.sl_limb_width.isEnabled())
        w.limb.protect.setChecked(False)
        self.assertTrue(w.sl_limb_width.isEnabled())
        self.assertEqual(w.sl_limb_width.value(), 25)

    def test_adaptive_fade_history_recovery_and_pre_option_settings(self):
        from gui.edit_session import soft_limb_preset
        from gui.project_settings import restore_settings
        w, e = self.w, self.e
        key = 'chk_fnrgf_adaptive_fade'
        box = w.chk_fnrgf_adaptive_fade
        w.ui_level.setCurrentIndex(w.ui_level.findData('expert'))
        w.combo_fnrgf_mode.setCurrentIndex(1)
        self.assertFalse(box.isEnabled())
        w.combo_fnrgf_mode.setCurrentIndex(0)
        w.sl_fnrgf_fade.setValue(0)
        self.assertFalse(box.isEnabled())
        w.sl_fnrgf_fade.setValue(240)
        self.assertTrue(box.isEnabled())
        e.enable_recovery(self.root)
        e.store('A')
        old = capture_settings(w)
        self.assertNotIn(key, old['controls'])
        box.click()
        e.store('B')
        after = capture_settings(w)
        self.assertTrue(w.collect_filter_parameters(None, unscaled=True)['fnrgf_adaptive_fade'])
        e.backward()
        self.assertFalse(box.isChecked())
        e.forward()
        self.assertTrue(box.isChecked())
        e.compare('A')
        self.assertFalse(box.isChecked())
        e.compare('B')
        self.assertTrue(box.isChecked())
        e.save()
        until(lambda: e.writer is None)
        self.assertEqual(read_settings(e.recovery)[1], after)
        self.assertNotIn(key, soft_limb_preset(w, after)['controls'])
        restore_settings(w, with_preset(w, after, preset_for(w, old)))
        self.assertFalse(box.isChecked())
        restore_settings(w, with_preset(w, old, preset_for(w, after)))
        self.assertTrue(box.isChecked())
        restore_settings(w, old)
        self.assertFalse(box.isChecked())

    def test_global_undo_redo_and_recovery(self):
        e, w = self.e, self.w
        e.enable_recovery(self.root)
        prior = w.sl_mgn_opacity.value()
        w.sl_mgn_opacity.setValue(prior+1)
        w.sl_limb_width.setValue(15)
        e.poll()
        e.backward()
        self.assertEqual(w.sl_mgn_opacity.value(), prior, w.status_label.text())
        e.forward()
        self.assertEqual(w.sl_mgn_opacity.value(), prior+1, w.status_label.text())
        e.save()
        until(lambda: e.writer is None)
        path, state = read_settings(e.recovery)
        self.assertEqual(path, self.path.resolve())
        self.assertEqual(state['controls']['sl_mgn_opacity']['value'], prior+1)
        self.assertEqual(state['controls']['sl_limb_width']['value'], 15)
        self.assertTrue(e.close())
        self.assertFalse(e.recovery.exists())

    def test_natural_prominence_history_recovery_and_preset(self):
        from gui.project_settings import restore_settings
        from core.layer_engine import engine_for
        w,e = self.w,self.e
        path = self.root/'rgb.tif'
        rgb = np.repeat(tifffile.imread(self.path)[...,None],3,axis=-1)
        rgb[115:125,211:218] = [1.,.12,.08]
        tifffile.imwrite(path,rgb,photometric='rgb')
        with patch('gui.app.prompt_on_open',return_value=False):
            w.open_file(str(path))
            wait_for_gui(w)
        e.enable_recovery(self.root)
        w.chk_prominences.setChecked(True)
        w.sl_prominence_saturation.setValue(85)
        e.store('A')
        before = capture_settings(w)
        self.assertNotIn('chk_natural_prominences',before['controls'])
        with patch.object(engine_for(w.filter_worker),'_calculate',side_effect=AssertionError('filter rerun')):
            w.chk_natural_prominences.click()
            e.store('B')
            after = capture_settings(w)
            self.assertTrue(after['controls']['chk_natural_prominences']['value'])
            self.assertEqual(w.sl_prominence_saturation.value(),85)
            e.backward()
            self.assertEqual(capture_settings(w),before)
            e.forward()
            self.assertEqual(capture_settings(w),after)
            e.compare('A')
            self.assertFalse(w.chk_natural_prominences.isChecked())
            e.compare('B')
            self.assertTrue(w.chk_natural_prominences.isChecked())
            wait_for_gui(w)
        e.save()
        until(lambda:e.writer is None)
        _,saved = read_settings(e.recovery)
        restore_settings(w,before)
        self.assertFalse(w.chk_natural_prominences.isChecked())
        restore_settings(w,saved)
        self.assertTrue(w.chk_natural_prominences.isChecked())
        preset = preset_for(w,after)
        w.sl_prominence_saturation.setValue(45)
        w.chk_natural_prominences.setChecked(False)
        restore_settings(w,with_preset(w,capture_settings(w),preset))
        self.assertTrue(w.chk_natural_prominences.isChecked())
        self.assertEqual(w.sl_prominence_saturation.value(),85)
        preset['controls'].pop('sl_prominence_saturation')
        with self.assertRaises(ValueError):
            with_preset(w,before,preset)

    def test_fine_tones_history_recovery_and_older_preset(self):
        from gui.project_settings import restore_settings
        w, e = self.w, self.e
        w.chk_prominences.setEnabled(True)
        w.chk_prominences.setChecked(True)
        w.chk_natural_prominences.click()
        e.enable_recovery(self.root)
        e.store('A')
        older = preset_for(w, capture_settings(w))
        self.assertNotIn('chk_prominence_fine_tones', older['controls'])
        w.chk_prominence_fine_tones.click()
        e.store('B')
        after = capture_settings(w)
        self.assertTrue(after['controls']['chk_prominence_fine_tones']['value'])
        e.backward()
        self.assertFalse(w.chk_prominence_fine_tones.isChecked())
        e.forward()
        self.assertTrue(w.chk_prominence_fine_tones.isChecked())
        e.compare('A')
        self.assertFalse(w.chk_prominence_fine_tones.isChecked())
        e.compare('B')
        self.assertTrue(w.chk_prominence_fine_tones.isChecked())
        e.save()
        until(lambda: e.writer is None)
        self.assertEqual(read_settings(e.recovery)[1], after)
        saved = preset_for(w, after)
        restore_settings(w, with_preset(w, after, older))
        self.assertFalse(w.chk_prominence_fine_tones.isChecked())
        restore_settings(w, with_preset(w, capture_settings(w), saved))
        self.assertTrue(w.chk_prominence_fine_tones.isChecked())

    def test_soft_limb_is_one_reversible_edit_in_basic(self):
        from PySide6.QtWidgets import QPushButton
        from gui.project_settings import restore_settings
        w, e = self.w, self.e
        w.export_crop.set_crop(ExportCrop(10, 5, 120, 80))
        w.radial_profiles = {'wow': dict(enabled=True, points=[[1., .8], [2., .9]])}
        w.radial_contrast = {'fnrgf': dict(enabled=True, points=[[1., .7], [2., 1.]])}
        e.store('A')
        before = capture_settings(w)
        menu = next(b.menu() for b in e.bar.findChildren(QPushButton) if b.text() == 'Presets')
        action = next(a for a in menu.actions() if a.text().startswith('Soft lunar limb'))
        action.trigger()
        e.store('B')
        after = capture_settings(w)
        self.assertEqual(after['ui_mode'], 'standard')
        for key in ('geometry', 'limb', 'export_crop', 'background_samples', 'auto_calculate'):
            self.assertEqual(after[key], before[key])
        p = w.collect_filter_parameters(None, unscaled=True)
        self.assertEqual({k for k in p if k.endswith('_enabled') and p[k]},
                         {'fnrgf_enabled', 'rhef_enabled'})
        self.assertFalse(any(v['enabled'] for v in p['achf_variants'].values()))
        self.assertEqual(p['limb_width_px'], 2.5)
        self.assertEqual(p['fnrgf_rmax'], 60)
        self.assertEqual(p['fnrgf_ord'], 3)
        self.assertEqual(p['fnrgf_seg'], 32)
        self.assertEqual(p['fnrgf_width_func'], 'std')
        self.assertEqual(p['fnrgf_radial_binning'], 'linear')
        self.assertEqual(p['fnrgf_bin_px'], round(p['sr']/20))
        self.assertEqual(p['rhef_bin_px'], 2.)
        self.assertEqual(p['fnrgf_fade'], 0)
        for key in ('fnrgf', 'rhef'):
            self.assertEqual(p[key+'_mode'], 'continuous')
            self.assertEqual(p[key+'_opacity'], 40)
            self.assertEqual(p[key+'_rad'], 10)
            points = [[1., .3], [1.2, 1.], [3., 1.]]
            if key == 'fnrgf':
                points.append([5.9, 0.])
            self.assertEqual(p['radial_profiles'][key], dict(enabled=True, points=points))
        self.assertEqual(p['radial_profiles']['wow'], before['radial_profiles']['wow'])
        self.assertEqual(p['radial_contrast']['fnrgf'], dict(before['radial_contrast']['fnrgf'], enabled=False))
        e.backward()
        self.assertEqual(capture_settings(w), before)
        e.forward()
        self.assertEqual(capture_settings(w), after)
        e.compare('A')
        self.assertEqual(capture_settings(w), before)
        e.compare('B')
        self.assertEqual(capture_settings(w), after)
        saved = preset_for(w, after)
        restore_settings(w, before)
        restore_settings(w, with_preset(w, before, saved))
        self.assertEqual(preset_for(w, capture_settings(w)), saved)

    def test_smooth_start_changes_only_solar_opacity_and_recovers(self):
        from PySide6.QtWidgets import QPushButton
        from core.radial_profile import opacity_curve
        w, e = self.w, self.e
        w.ui_level.setCurrentIndex(w.ui_level.findData('expert'))
        w.limb.mode.setCurrentIndex(w.limb.mode.findData('manual'))
        for field, value in zip(w.limb.fields, (175, 118, 32, 27, 38)):
            field.setValue(value)
        e.soft_limb()
        e.enable_recovery(self.root)
        e.store('A')
        initial = capture_settings(w)
        menu = next(b.menu() for b in e.bar.findChildren(QPushButton) if b.text() == 'Presets')
        next(a for a in menu.actions() if a.text().startswith('Smooth start')).trigger()
        e.store('B')
        current = capture_settings(w)
        self.assertEqual(dict(initial, radial_profiles=current['radial_profiles']), current)
        for key in ('fnrgf', 'rhef'):
            points = current['radial_profiles'][key]['points']
            self.assertEqual(points[:2], [[1., 0.], [1.05, .4]])
            self.assertEqual(points[2:], initial['radial_profiles'][key]['points'][1:])
            curve = opacity_curve(points)
            np.testing.assert_allclose(curve([.95, 1., 1.05, 1.2]), [0., 0., .4, 1.])
            self.assertEqual(curve(1., nu=1), 0.)
        e.backward()
        self.assertEqual(capture_settings(w), initial)
        e.forward()
        self.assertEqual(capture_settings(w), current)
        e.compare('A')
        self.assertEqual(capture_settings(w), initial)
        e.compare('B')
        self.assertEqual(capture_settings(w), current)
        e.save()
        until(lambda: e.writer is None)
        self.assertEqual(read_settings(e.recovery)[1], current)

    def test_soft_limb_preserves_expert_emission_protection(self):
        w, e = self.w, self.e
        w.ui_level.setCurrentIndex(w.ui_level.findData('expert'))
        w.limb.protect.setChecked(True)
        w.combo_rhef_mode.setCurrentIndex(w.combo_rhef_mode.findData('legacy'))
        e.poll()
        before = capture_settings(w)
        e.soft_limb()
        self.assertEqual(w.ui_level.currentData(), 'expert')
        self.assertEqual(w.combo_rhef_mode.currentData(), 'continuous')
        self.assertTrue(w.limb.protect.isChecked())
        self.assertFalse(w.sl_limb_width.isEnabled())
        e.soft_limb()
        e.backward()
        self.assertEqual(capture_settings(w), before)

    def test_soft_limb_ring_width_and_recovery(self):
        from gui.edit_session import soft_limb_preset
        w, e = self.w, self.e
        state = capture_settings(w)
        for radius, expected in (('2', 1), ('273.638', 14), ('354.909', 18), ('1050', 32)):
            state['geometry']['r'] = radius
            preset = soft_limb_preset(w, state)
            self.assertEqual(preset['controls']['sl_fnrgf_bin_px']['value'], expected)
        e.enable_recovery(self.root)
        e.soft_limb()
        e.save()
        until(lambda: e.writer is None)
        _, saved = read_settings(e.recovery)
        self.assertEqual(saved, capture_settings(w))

    def test_presets_exclude_geometry_and_crop_and_reject_extra_controls(self):
        e, w = self.e, self.w
        preset = preset_for(w, capture_settings(w))
        self.assertIn('sl_mgn_opacity', preset['controls'])
        self.assertNotIn('combo_input_state', preset['controls'])
        w.export_crop.set_crop(ExportCrop(10, 5, 120, 80))
        original = capture_settings(w)
        target = with_preset(w, original, preset)
        self.assertEqual(original['geometry'], target['geometry'])
        self.assertEqual(original['export_crop'], target['export_crop'])
        preset['controls']['chk_background'] = dict(kind='check', value=True)
        with self.assertRaises(ValueError):
            with_preset(w, original, preset)

    def test_preset_file_crosses_documents_but_slots_and_history_do_not(self):
        w, e = self.w, self.e
        e.curves()
        e.editor.weight.setValue(25)
        e.editor.accept()
        w.sl_mgn_opacity.setValue(38)
        e.store('A')
        recipe = preset_for(w, capture_settings(w))
        path = self.root / 'recipe.json'
        with patch('gui.edit_session.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            e.preset(True)
        other = self.root / 'other.tif'
        tifffile.imwrite(other, tifffile.imread(self.path)[:, :320])
        with patch('gui.app.prompt_on_open', return_value=False):
            w.open_file(str(other))
            wait_for_gui(w)
        self.assertFalse(e.slots or e.past or e.future)
        self.assertFalse(e.recall['A'].isEnabled())
        w.sl_mgn_opacity.setValue(15)
        w.export_crop.set_crop(ExportCrop(10, 5, 120, 80))
        e.store('B')
        before = capture_settings(w)
        with patch('gui.edit_session.QFileDialog.getOpenFileName', return_value=(str(path), '')):
            e.preset(False)
        loaded = capture_settings(w)
        self.assertEqual(preset_for(w, loaded), recipe)
        for key in ('geometry', 'export_crop', 'background_samples'):
            self.assertEqual(loaded[key], before[key])
        e.backward()
        self.assertEqual(capture_settings(w), before)
        e.forward()
        self.assertEqual(capture_settings(w), loaded)
        e.compare('B')
        self.assertEqual(capture_settings(w), before)
        e.backward()
        self.assertEqual(capture_settings(w), loaded)
        w.sl_mgn_opacity.setValue(22)
        e.poll()
        self.assertFalse(e.future or e.redo.isEnabled())

    def test_recovery_write_failure_preserves_previous_snapshot_and_retries(self):
        e, w = self.e, self.w
        e.enable_recovery(self.root)
        e.save()
        until(lambda: e.writer is None)
        previous = e.recovery.read_bytes()
        w.sl_mgn_opacity.setValue(37)
        e.poll()
        with patch('core.project_settings.os.replace', side_effect=OSError('disk full')):
            e.save()
            until(lambda: e.writer is None)
        self.assertIn('disk full', w.status_label.text())
        self.assertEqual(e.recovery.read_bytes(), previous)
        self.assertEqual(list(e.recovery.parent.iterdir()), [e.recovery])
        w.sl_mgn_opacity.setValue(38)
        e.save_timer.setInterval(10)
        e.poll()
        until(lambda: e.writer is None and e.recovery.read_bytes() != previous)
        self.assertEqual(read_settings(e.recovery)[1]['controls']['sl_mgn_opacity']['value'], 38)

    def test_automatic_recovery_round_trips_a_curve_and_skips_active_sessions(self):
        w, e = self.w, self.e
        e.enable_recovery(self.root)
        e.save_timer.setInterval(10)
        e.curves()
        e.editor.layers.setCurrentIndex(e.editor.layers.findData('nrgf'))
        e.editor.weight.setValue(25)
        e.editor.kind.setCurrentIndex(1)
        e.editor.weight.setValue(65)
        e.editor.accept()
        until(lambda: e.recovery.exists() and e.writer is None)
        _, saved = read_settings(e.recovery)
        self.assertEqual(saved['radial_profiles'], w.radial_profiles)
        self.assertEqual(saved['radial_contrast'], w.radial_contrast)
        with patch('gui.edit_session.psutil.pid_exists', return_value=True):
            e.enable_recovery(self.root)
        self.assertTrue(e.recover.isHidden())
        stale = e.recovery.with_name('23456-old.json')
        e.recovery.rename(stale)
        with patch('gui.edit_session.psutil.pid_exists', return_value=False):
            e.enable_recovery(self.root)
        self.assertFalse(e.recover.isHidden())
        w.radial_profiles = {}
        w.radial_contrast = {}
        e.recover.menu().actions()[0].trigger()
        wait_for_gui(w)
        self.assertEqual(saved['radial_profiles'], w.radial_profiles)
        self.assertEqual(saved['radial_contrast'], w.radial_contrast)
        self.assertFalse(e.past)

    def test_estimate_reports_both_crop_modes_without_writing(self):
        w, e = self.w, self.e
        w.export_crop.set_crop(ExportCrop(20, 20, 240, 150))
        files = list(self.root.iterdir())
        with patch('gui.edit_session.QFileDialog.getExistingDirectory') as picker, \
                patch('gui.edit_session.QMessageBox.information') as message:
            e.estimate.click()
            until(lambda: e.task is None)
            picker.assert_not_called()
        report = message.call_args.args[-1]
        self.assertIn(str(self.root), report)
        for field in ('Crop first', 'Process full image', 'workspace', 'Disk', 'time'):
            self.assertIn(field, report)
        self.assertEqual(files, list(self.root.iterdir()))

    def test_undo_source_crop_preserves_original(self):
        w, e = self.w, self.e
        original = w.original
        crop = SourceCrop(80, 40, 200, 160, 360, 240)
        w.edit_source_crop()
        w._source_dialog.controls.set_crop(crop.rect)
        w._source_dialog.accept()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, crop)
        e.backward()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, original.canvas, w.status_label.text())
        self.assertIs(w.original, original)
        e.forward()
        wait_for_gui(w)
        self.assertEqual(w.source_crop, crop, w.status_label.text())
