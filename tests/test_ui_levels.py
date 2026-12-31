"""Control placement, AEL Basic restrictions and current-project compatibility."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from copy import deepcopy
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication,QLabel,QMessageBox
from gui.app import EclipseProcessorApp
from gui.project_settings import capture_settings,restore_settings,validate_settings
from gui_wait import close_window,wait_for_gui


class UILevelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.w=EclipseProcessorApp();self.w.auto_calculate=False
        self.w.txt_r.setText('12')

    def tearDown(self):close_window(self.w)

    def test_copy_status_reads_the_current_full_message(self):
        w = self.w
        message = 'Status: Neutral color grade unavailable — Too few uncontaminated sky samples remain'
        w.status_label.setText(message)
        w.btn_copy_status.click()
        self.assertEqual(self.app.clipboard().text(), message)
        w.status_label.setText('Status: Ready')
        w.btn_copy_status.click()
        self.assertEqual(self.app.clipboard().text(), 'Status: Ready')

    def test_appearance_order_and_inactive_dse_details(self):
        w = self.w
        layout = w.appearance_layout
        ordered = (
            w.sl_psb_exposure.parameter_row, w.btn_psb_preview, w.lbl_psb_presentation,
            w.chk_neutral_grade,
            w.sl_corona_temperature.parameter_row, w.sl_sky_temperature.parameter_row,
            w.sl_sky_level.parameter_row, w.sl_dark_structure_amount.parameter_row,
            w.sl_dark_structure_layers.parameter_row, w.sl_dark_structure_iterations.parameter_row,
            w.prominence_layout.parentWidget().parentWidget(),
        )
        positions = [layout.indexOf(widget) for widget in ordered]
        self.assertEqual(positions, sorted(set(positions)))
        self.assertGreaterEqual(positions[0], 0)
        layout = w.prominence_layout
        ordered = (
            w.sl_prominence_exposure.parameter_row,
            w.sl_prominence_contrast.parameter_row, w.sl_prominence_saturation.parameter_row,
            w.sl_prominence_edge_softness.parameter_row, w.prominence_view,
        )
        positions = [layout.indexOf(widget) for widget in ordered]
        self.assertEqual(positions, sorted(set(positions)))
        self.assertGreaterEqual(positions[0], 0)
        self.assertEqual(w.chk_prominences.text(), 'Active')
        w.ui_level.setCurrentIndex(1)
        self.assertFalse(w.sl_dark_structure_amount.isHidden())
        self.assertTrue(w.sl_dark_structure_layers.isHidden())
        self.assertTrue(w.sl_dark_structure_iterations.isHidden())
        w.sl_dark_structure_amount.setValue(20)
        self.assertFalse(w.sl_dark_structure_layers.isHidden())
        self.assertFalse(w.sl_dark_structure_iterations.isHidden())
        w.sl_dark_structure_layers.setValue(6)
        w.sl_dark_structure_amount.setValue(0)
        self.assertTrue(w.sl_dark_structure_layers.isHidden())
        self.assertTrue(w.sl_dark_structure_iterations.isHidden())
        self.assertEqual(w.sl_dark_structure_layers.value(), 6)

    def test_status_log_keeps_entries_and_updates_while_open(self):
        w = self.w
        self.assertFalse(w.status_log_window.isVisible())
        first = 'Status: Neutral color grade unavailable — Too few uncontaminated sky samples remain'
        w.status_label.setText(first)
        w.status_label.setText(first)
        w.btn_status_log.click()
        self.assertTrue(w.status_log_window.isVisible())
        self.assertFalse(w.status_log_window.isModal())
        self.assertTrue(w.status_log.isReadOnly())
        w.status_label.setText('Status: Preview ready')
        log = w.status_log.toPlainText()
        self.assertEqual(log.count(first), 1)
        self.assertRegex(log, r'\[\d{2}:\d{2}:\d{2}\] Status: Preview ready')
        w.status_log_window.close()
        w.btn_status_log.click()
        self.assertEqual(w.status_log.toPlainText(), log)

    def test_reset_filters_button_placement_and_cancel(self):
        w = self.w
        row = w.ui_level.parentWidget().layout().itemAt(1).layout()
        self.assertEqual(row.indexOf(w.btn_reset_filters), row.indexOf(w.ui_level)+1)
        w.sl_nafe_opacity.setValue(77)
        before = capture_settings(w)
        with patch('gui.app.QMessageBox.question', return_value=QMessageBox.StandardButton.No) as question:
            w.btn_reset_filters.click()
        self.assertEqual(capture_settings(w), before)
        self.assertIn('Are you sure', question.call_args.args[2])
        self.assertEqual(question.call_args.args[-1], QMessageBox.StandardButton.No)

    def test_confirmed_reset_uses_mode_defaults_and_keeps_other_settings(self):
        w = self.w
        w.full_raw_image = w.raw_image = w.preview_image = np.ones((64,80), np.float32)
        w.txt_x.setText('40'); w.txt_y.setText('32')
        for level in (0, 1, 2):
            w.ui_level.setCurrentIndex(level)
            w.sl_nafe_opacity.setValue(77)
            w.sl_limb_width.setValue(25)
            w.sec_fnrgf.chk_active.setChecked(True)
            w.sl_dark_structure_amount.setValue(30)
            w.sl_psb_exposure.setValue(120)
            w.combo_normalization_mode.setCurrentIndex(1)
            w.chk_statistics_bright.setChecked(True)
            geometry = tuple(field.text() for field in (w.txt_x, w.txt_y, w.txt_r))
            revision = w._preview_revision
            with patch('gui.app.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), \
                 patch.object(w, 'dispatch_pipeline_request_if_auto', wraps=w.dispatch_pipeline_request_if_auto), \
                 patch.object(w, 'render_matrix_to_screen'):
                w.btn_reset_filters.click()
                self.assertEqual(w._preview_revision, revision+1)
            self.assertEqual(w.sl_nafe_opacity.value(), 40)
            self.assertEqual(w.sl_limb_width.value(), 0)
            self.assertEqual(w.combo_normalization_mode.currentIndex(), 0)
            self.assertFalse(w.chk_statistics_bright.isChecked())
            self.assertEqual(w.sec_nrgf.is_filter_active(), level == 0)
            self.assertEqual(w.sec_fnrgf.is_filter_active(), level != 0)
            self.assertEqual(w.sl_dark_structure_amount.value(), 30)
            self.assertEqual(w.sl_psb_exposure.value(), 120)
            self.assertEqual(tuple(field.text() for field in (w.txt_x,w.txt_y,w.txt_r)), geometry)
            self.assertEqual(w.ui_level.currentIndex(), level)
            self.assertFalse(w.auto_calculate)

    def test_dse_is_hidden_only_in_basic_and_retains_settings(self):
        w = self.w
        w.sl_dark_structure_amount.setValue(40)
        for level in (0, 1, 2, 0):
            w.ui_level.setCurrentIndex(level)
            for slider in (w.sl_dark_structure_amount, w.sl_dark_structure_layers,
                           w.sl_dark_structure_iterations):
                self.assertEqual(slider.parameter_row.isHidden(), level == 0)
                self.assertEqual(slider.isHidden(), level == 0)
            self.assertEqual(w.sl_dark_structure_amount.value(), 40)

    def test_layout_and_two_declared_input_types(self):
        w=self.w
        self.assertEqual([w.combo_input_state.itemData(i) for i in range(w.combo_input_state.count())],['linear','nonlinear'])
        self.assertEqual(w.combo_input_state.currentData(),'linear')
        self.assertEqual(w.ui_level.currentData(),'basic')
        self.assertTrue(w.chk_advanced.isHidden())
        layout=w.appearance_layout
        self.assertLess(layout.indexOf(w.chk_neutral_grade),layout.indexOf(w.sl_sky_level.parameter_row))
        self.assertLess(layout.indexOf(w.sl_psb_exposure.parameter_row),layout.indexOf(w.chk_neutral_grade))
        self.assertEqual(w.sl_corona_temperature.title_label.text(),'Corona temperature')
        self.assertIsInstance(w.sl_corona_temperature.title_label,QLabel)
        self.assertIsNot(w.chk_verify_preview.parentWidget(),w.status_label.parentWidget())
        self.assertIs(w.combo_input_state.parentWidget(),w.preparation_layout.parentWidget())
        self.assertIs(w.combo_normalization_mode.parentWidget(),w.filter_settings_layout.parentWidget())
        self.assertFalse(w.sec_geo.isAncestorOf(w.combo_normalization_mode))
        for widget in (w.chk_statistics_separate_ael,w.chk_statistics_lunar,
                       w.chk_statistics_bright,w.sl_statistics_guard.parameter_row,
                       w.sl_statistics_percentile.parameter_row,w.sl_statistics_outer.parameter_row):
            self.assertIs(widget.parentWidget(),w.filter_settings_layout.parentWidget())
        for level in (1,2,0):
            w.ui_level.setCurrentIndex(level)
            self.assertEqual(w.filter_settings_layout.parentWidget().parentWidget().isHidden(),level==0)

    def test_basic_uses_ael_preserves_on_off_and_disables_excluded_filters_once(self):
        w=self.w
        w.ui_level.setCurrentIndex(1)
        for name in ('fnrgf','rhef','tangential','larson_sekanina','mgn'):
            getattr(w,'sec_'+name).chk_active.setChecked(True)
        w.sec_nrgf.chk_active.setChecked(False);w.sec_wow.chk_active.setChecked(True)
        w.achf_ael_controls['ael_iso_04']['enabled'].setChecked(True)
        w.achf_ael_controls['ael_angular_4']['enabled'].setChecked(False)
        w.achf_ael_controls['ael_iso_01']['enabled'].setChecked(True)
        w.chk_achf_adaptive.setChecked(True)
        w.sl_mgn_sigmas[0].setValue(175)
        w.combo_wow_bilateral.setCurrentIndex(1)
        w.combo_nrgf_statistics.setCurrentIndex(1)
        with patch.object(w,'dispatch_pipeline_request_if_auto') as dispatch:
            w.ui_level.setCurrentIndex(0)
            dispatch.assert_called_once()
        self.assertFalse(w.sec_nrgf.is_filter_active())
        self.assertTrue(w.sec_mgn.is_filter_active());self.assertTrue(w.sec_wow.is_filter_active())
        self.assertEqual(w.combo_wow_bilateral.currentIndex(),2)
        self.assertEqual(w.combo_nrgf_statistics.currentIndex(),0)
        self.assertTrue(w.achf_ael_controls['ael_iso_04']['enabled'].isChecked())
        self.assertFalse(w.achf_ael_controls['ael_angular_4']['enabled'].isChecked())
        for name in ('rhef','larson_sekanina'):
            self.assertFalse(getattr(w,'sec_'+name).is_filter_active())
            self.assertTrue(getattr(w,'sec_'+name).isHidden())
        self.assertFalse(w.chk_achf_adaptive.isChecked())
        self.assertFalse(w.achf_ael_controls['ael_iso_01']['enabled'].isChecked())
        self.assertFalse(w.achf_cards['ael_iso_04'].isHidden())
        self.assertFalse(w.achf_cards['ael_angular_4'].isHidden())
        self.assertTrue(w.achf_cards['adaptive'].isHidden())
        self.assertTrue(w.sl_mgn_sigmas[0].parameter_row.isHidden())
        w.ui_level.setCurrentIndex(1)
        self.assertTrue(w.sec_fnrgf.is_filter_active())
        self.assertEqual(w.sl_mgn_sigmas[0].value(),175)

    def test_cards_share_canonical_inclusion_and_opacity(self):
        w=self.w
        w.achf_cards['ael_iso_04'].chk_active.setChecked(True)
        self.assertTrue(w.sec_achf.is_filter_active())
        self.assertTrue(w.achf_ael_controls['ael_iso_04']['enabled'].isChecked())
        w.achf_cards['ael_iso_04'].chk_active.setChecked(False)
        self.assertFalse(w.sec_achf.is_filter_active())
        self.assertTrue(w.achf_cards['ael_iso_04'].isAncestorOf(
            w.achf_ael_controls['ael_iso_04']['opacity'].parameter_row))

    def test_level_round_trip_and_legacy_input_mapping(self):
        w=self.w
        for mode in ('basic','standard','expert'):
            w.ui_level.setCurrentIndex(w.ui_level.findData(mode))
            saved=capture_settings(w)
            restore_settings(w,saved)
            self.assertEqual(capture_settings(w),saved)
        for index,text,expected in [(0,'Input: linearity unspecified','linear'),
                                    (1,'Input: linear','linear'),(2,'Input: already stretched / nonlinear','nonlinear')]:
            old=deepcopy(saved);old.pop('ui_mode')
            old['controls']['combo_input_state']=dict(kind='combo',value=index,text=text)
            old['controls']['chk_advanced']['value']=False
            restore_settings(w,old)
            self.assertEqual(w.combo_input_state.currentData(),expected)
            self.assertEqual(w.ui_level.currentData(),'standard')
            self.assertNotIn('ui_mode',old)
        old['controls']['chk_advanced']['value']=True
        restore_settings(w,old)
        self.assertEqual(w.ui_level.currentData(),'expert')

    def test_loading_basic_enforces_restrictions_after_all_saved_values(self):
        w=self.w
        saved=capture_settings(w);saved['ui_mode']='basic'
        saved['sections']['sec_fnrgf']['active']=True
        saved['controls']['combo_wow_bilateral']=dict(kind='combo',value=1,text=w.combo_wow_bilateral.itemText(1))
        restore_settings(w,saved)
        self.assertTrue(w.sec_fnrgf.is_filter_active())
        self.assertEqual(w.combo_wow_bilateral.currentIndex(),2)
        bad=deepcopy(saved);bad['ui_mode']='automatic'
        with self.assertRaises(ValueError):validate_settings(w,bad)

    def test_first_basic_image_uses_reviewed_six_layer_defaults(self):
        from pathlib import Path
        import tempfile,tifffile
        w=self.w
        w.ui_level.setCurrentIndex(0)
        image=np.linspace(.01,1.,64*80,dtype=np.float32).reshape(64,80)
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'linear.tif'
            tifffile.imwrite(source,image)
            with patch('gui.app.QFileDialog.getOpenFileName',return_value=(str(source),'')), \
                 patch.object(w,'detect_lunar_limb',return_value=(40,32,8)):
                w.load_image_action();wait_for_gui(w)
        self.assertEqual(w.ui_level.currentData(),'basic')
        params=w.collect_filter_parameters(w.full_raw_image.shape)
        self.assertTrue(params['nrgf_enabled'])
        self.assertEqual(params['nrgf_opacity'],40)
        self.assertFalse(params['fnrgf_enabled'])
        self.assertEqual(params['fnrgf_mode'],'legacy')
        self.assertEqual(params['fnrgf_opacity'],15)
        self.assertEqual(params['fnrgf_rad'],10)
        self.assertEqual(params['fnrgf_rmax'],126)
        self.assertEqual(params['fnrgf_bin_px'],2)
        self.assertEqual(params['fnrgf_ord'],16)
        self.assertEqual(params['fnrgf_seg'],64)
        for name in ('nafe','wow','tangential'):
            self.assertTrue(params[name+'_enabled'])
        for name in ('mgn','fnrgf','rhef','larson_sekanina'):
            self.assertFalse(params[name+'_enabled'])
        self.assertEqual(params['tangential_encoding'],'source_relative')
        self.assertEqual(params['nafe_method'],'ael')
        self.assertEqual(params['nafe_opacity'],40)
        self.assertEqual(params['tangential_opacity'],10)
        self.assertEqual(params['wow_opacity'],10)
        self.assertFalse(w.sec_fnrgf.isHidden())
        self.assertFalse(w.sec_tangential.isHidden())
        self.assertTrue(w.sl_fnrgf_ord.parameter_row.isHidden())
        self.assertEqual(params['wow_noise_reduction'],3)
        self.assertTrue(params['statistics_separate_ael'])
        for variant in ('ael_iso_04','ael_angular_4'):
            controls=params['achf_variants'][variant]
            self.assertTrue(controls['enabled'])
            self.assertEqual(controls['encoding'],'bounded')
            self.assertEqual(controls['contrast'],3)
            self.assertEqual(controls['opacity'],10)
        saved=capture_settings(w)
        w.ui_level.setCurrentIndex(2)
        w.ui_level.setCurrentIndex(0)
        self.assertEqual(capture_settings(w),saved)
        restore_settings(w,saved)
        self.assertEqual(capture_settings(w),saved)
        self.assertEqual(params['wow_mode'],'ael_bilateral')
        self.assertFalse(params['achf_variants']['adaptive']['enabled'])
        self.assertFalse(params['achf_variants']['ael_iso_01']['enabled'])
