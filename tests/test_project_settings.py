"""Round-trip actual GUI controls through exported JSON and original source loading."""
from gui_wait import wait_for_gui, close_window

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import tifffile
from PySide6.QtWidgets import QApplication

from core.project_settings import VERSION, read_settings,write_settings
from gui.app import EclipseProcessorApp
from gui.project_settings import capture_settings,restore_settings


class ProjectSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def test_layer_format_keeps_version_five_selector_records(self):
        w = EclipseProcessorApp()
        self.addCleanup(close_window, w)
        w.auto_calculate = False
        combo = w.combo_layers_format
        for index, (key, text) in enumerate((('psb', 'Photoshop · PSB (16-bit layers)'),
                                             ('tiff', 'TIFF layers + Photoshop script'))):
            combo.setCurrentIndex(index)
            settings = capture_settings(w)
            record = settings['controls']['combo_layers_format']
            self.assertEqual(record, dict(kind='combo', value=index, text=text))
            combo.setCurrentIndex(1 - index)
            restore_settings(w, settings)
            self.assertEqual(combo.currentData(), key)
            record['value'] = 1 - index
            with self.assertRaisesRegex(ValueError, 'combo_layers_format'):
                restore_settings(w, settings)
            self.assertEqual(combo.currentData(), key)

    def test_export_crop_settings_round_trip_and_old_settings_clear_crop(self):
        from core.export_crop import ExportCrop
        w = EclipseProcessorApp()
        try:
            w.auto_calculate = False
            w.full_raw_image = w.raw_image = w.preview_image = np.ones((64, 96), np.float32)
            w.txt_x.setText('48')
            w.txt_y.setText('32')
            w.txt_r.setText('10')
            legacy = capture_settings(w)
            crop = ExportCrop(8, 7, 80, 46, 'first')
            w.export_crop.restore((64, 96), crop)
            saved = json.loads(json.dumps(capture_settings(w)))
            restore_settings(w, legacy)
            self.assertIsNone(w.export_crop.selection)
            restore_settings(w, saved)
            self.assertEqual(w.export_crop.selection, crop)
            with self.assertRaises(ValueError):
                restore_settings(w, saved, source_shape=(32, 32))
            self.assertEqual(w.export_crop.selection, crop)
        finally:
            close_window(w)

    def test_ael_161_options_round_trip_independently(self):
        w = EclipseProcessorApp()
        try:
            w.auto_calculate = False
            w.full_raw_image = w.raw_image = w.preview_image = np.ones((64, 96), np.float32)
            w.txt_x.setText('48')
            w.txt_y.setText('32')
            w.txt_r.setText('10')
            w.ui_level.setCurrentIndex(w.ui_level.findData('expert'))
            iso = w.achf_ael_controls['ael_iso_04']['edges']
            other = w.achf_ael_controls['ael_iso_01']['edges']
            self.assertEqual(iso.currentData(), 'unbiased')
            self.assertEqual(other.currentData(), 'unbiased')
            self.assertEqual(w.combo_nrgf_partial_annuli.currentData(), 'ael_161')
            other.setCurrentIndex(0)
            saved = json.loads(json.dumps(capture_settings(w)))
            iso.setCurrentIndex(0)
            w.combo_nrgf_partial_annuli.setCurrentIndex(0)
            restore_settings(w, saved)
            params = w.collect_filter_parameters((64, 96))
            self.assertEqual(params['nrgf_partial_annuli'], 'ael_161')
            self.assertEqual(params['achf_variants']['ael_iso_04']['edges'], 'unbiased')
            self.assertNotIn('edges', params['achf_variants']['ael_iso_01'])
            del saved['controls']['achf_ael_controls.ael_iso_04.edges']
            restore_settings(w, saved)
            self.assertEqual(iso.currentData(), 'classic')
            from gui.project_settings import reset_filter_defaults
            reset_filter_defaults(w)
            self.assertEqual(iso.currentData(), 'unbiased')
            self.assertEqual(other.currentData(), 'unbiased')
        finally:
            close_window(w)

    def test_rgb_edge_protection_round_trip_and_legacy_default(self):
        w = EclipseProcessorApp()
        try:
            w.auto_calculate = False
            w.chk_rgb_alignment.setChecked(True)
            w.chk_rgb_protect_edge.setChecked(True)
            saved = json.loads(json.dumps(capture_settings(w)))
            w.reset_corona_colour()
            self.assertFalse(w.chk_rgb_protect_edge.isChecked())
            restore_settings(w, saved)
            self.assertTrue(w.chk_rgb_protect_edge.isChecked())
            del saved['controls']['chk_rgb_protect_edge']
            restore_settings(w, saved)
            self.assertFalse(w.chk_rgb_protect_edge.isChecked())
        finally:
            close_window(w)

    def test_reject_v4_before_loading_source(self):
        fixture = Path(__file__).parent / 'fixtures' / 'legacy_v4.json'
        with self.assertRaisesRegex(ValueError, 'version'):
            read_settings(fixture)

    def test_neutral_grade_restores_values_and_ignores_retired_controls(self):
        w = EclipseProcessorApp()
        w.auto_calculate = False
        try:
            legacy = capture_settings(w)
            legacy['controls'].update(
                chk_calibrate_colour=dict(kind='check', value=True),
                chk_reduce_green_sky=dict(kind='check', value=True),
                sl_general_warmth=dict(kind='slider', value=67),
            )
            for name in ('chk_neutral_grade', 'sl_corona_temperature', 'sl_sky_temperature', 'sl_sky_level'):
                legacy['controls'].pop(name)
            w.chk_neutral_grade.setChecked(True)
            w.sl_corona_temperature.setValue(-25)
            w.sl_sky_temperature.setValue(50)
            w.sl_sky_level.setValue(80)
            saved = capture_settings(w)
            self.assertFalse(w.sl_sky_level.parameter_row.isHidden())
            restore_settings(w, legacy)
            self.assertTrue(w.chk_neutral_grade.isChecked())
            self.assertNotIn('chk_calibrate_colour', capture_settings(w)['controls'])
            self.assertNotIn('sl_general_warmth', capture_settings(w)['controls'])
            self.assertNotIn('chk_reduce_green_sky', capture_settings(w)['controls'])
            w.chk_neutral_grade.setChecked(False)
            self.assertTrue(w.sl_sky_level.parameter_row.isHidden())
            self.assertEqual(w.sl_sky_level.value(), 100)
            restore_settings(w, saved)
            self.assertEqual(capture_settings(w), saved)
        finally:
            close_window(w)

    def test_sky_grid_defaults_and_legacy_limits(self):
        w = EclipseProcessorApp()
        try:
            radius, grid = w.sl_background_radius, w.sl_background_grid
            self.assertEqual((radius.value(), radius.maximum()), (30,60))
            self.assertEqual((grid.minimum(), grid.value(), grid.maximum()), (5,5,25))
            saved = capture_settings(w)
            saved['controls']['sl_background_radius']['value'] = 85
            saved['controls']['sl_background_grid']['value'] = 32
            saved['background_samples'] = [[10,20],[30,40]]
            restore_settings(w,saved)
            self.assertEqual((radius.value(), grid.value()), (60,25))
            self.assertEqual(capture_settings(w)['background_samples'], saved['background_samples'])
        finally:
            close_window(w)

    def test_neutral_grade_automatically_populates_only_an_empty_sky_grid(self):
        from core.background import sample_grid
        w = EclipseProcessorApp()
        try:
            w.full_raw_image = np.ones((120, 160), np.float32)
            w.full_source_rgb = np.repeat(w.full_raw_image[..., None], 3, axis=-1)
            for key, value in zip(('x','y','r'), (80, 60, 9)):
                getattr(w, 'txt_'+key).setText(str(value))
            w.chk_neutral_grade.setChecked(False)
            self.assertIsNone(w.background.warmth_parameters()['points'])
            w.chk_neutral_grade.setChecked(True)
            snapshot = w.background.warmth_parameters()
            expected = sample_grid(w.full_raw_image.shape, snapshot['geometry'],
                                   snapshot['radius'], snapshot['grid'])
            self.assertGreaterEqual(len(expected), 6)
            self.assertEqual(snapshot['points'], expected)
            self.assertEqual(capture_settings(w)['background_samples'], [list(p) for p in expected])
            edited = expected[1:]
            w.background.points = edited
            self.assertEqual(w.background.warmth_parameters()['points'], edited)
            w.background.points = []
            self.assertEqual(w.background.warmth_parameters()['points'], expected)
        finally:
            close_window(w)

    def test_dse_controls_round_trip_and_older_recipes_bypass(self):
        from copy import deepcopy
        w = EclipseProcessorApp(); w.auto_calculate = False
        try:
            w.sl_dark_structure_amount.setValue(40)
            w.sl_dark_structure_layers.setValue(7)
            w.sl_dark_structure_iterations.setValue(2)
            saved = capture_settings(w)
            w.sl_dark_structure_amount.setValue(0)
            restore_settings(w, saved)
            options = w.collect_display_parameters()['dark_structure']
            self.assertEqual((options['amount'], options['layers'], options['iterations']), (.4, 7, 2))
            older = deepcopy(saved)
            for name in ('sl_dark_structure_amount', 'sl_dark_structure_layers', 'sl_dark_structure_iterations'):
                older['controls'].pop(name)
            restore_settings(w, older)
            self.assertEqual(w.sl_dark_structure_amount.value(), 0)
            self.assertEqual(w.sl_dark_structure_layers.value(), 8)
            self.assertEqual(w.sl_dark_structure_iterations.value(), 1)
        finally:
            close_window(w)

    def test_experimental_ael_support_is_optional_and_defaults_off_in_old_recipes(self):
        from copy import deepcopy
        w=EclipseProcessorApp();w.auto_calculate=False
        try:
            w.full_raw_image=w.raw_image=w.preview_image=np.ones((32,48),np.float32)
            self.assertFalse(w.chk_statistics_separate_ael.isChecked())
            w.chk_statistics_separate_ael.setChecked(True);saved=capture_settings(w)
            self.assertTrue(w.collect_filter_parameters((32,48))['statistics_separate_ael'])
            w.chk_statistics_separate_ael.setChecked(False);restore_settings(w,saved)
            self.assertTrue(w.chk_statistics_separate_ael.isChecked())
            older=deepcopy(saved);older['controls'].pop('chk_statistics_separate_ael')
            restore_settings(w,older)
            self.assertFalse(w.chk_statistics_separate_ael.isChecked())
        finally:close_window(w)

    def test_log_larson_mode_round_trips_and_old_recipes_remain_linear(self):
        from copy import deepcopy
        w=EclipseProcessorApp();w.auto_calculate=False
        try:
            self.assertEqual(w.combo_larson_input.currentData(),'linear')
            w.combo_larson_input.setCurrentIndex(1);saved=capture_settings(w)
            w.combo_larson_input.setCurrentIndex(0);restore_settings(w,saved)
            self.assertEqual(w.combo_larson_input.currentData(),'log')
            older=deepcopy(saved);older['controls'].pop('combo_larson_input')
            restore_settings(w,older)
            self.assertEqual(w.combo_larson_input.currentData(),'linear')
        finally:close_window(w)

    def test_retired_achf_background_control_is_ignored_in_existing_recipes(self):
        w=EclipseProcessorApp();w.auto_calculate=False
        try:
            saved=capture_settings(w)
            self.assertNotIn('sl_achf_background',saved['controls'])
            saved['controls']['sl_achf_background']=dict(kind='slider',value=17)
            restore_settings(w,saved)
            self.assertNotIn('sl_achf_background',capture_settings(w)['controls'])
            w.full_raw_image=w.raw_image=w.preview_image=np.ones((32,48),np.float32)
            self.assertEqual(w.collect_filter_parameters((32,48))['achf_background'],100)
        finally:close_window(w)

    def test_larson_nearby_delta_round_trip_and_older_recipes_default_off(self):
        from copy import deepcopy
        from gui.filter_controls import collect_controls
        from core.pipeline import prepare_parameters
        w=EclipseProcessorApp();w.auto_calculate=False
        w.ui_level.setCurrentIndex(1)
        try:
            w.txt_x.setText('24');w.txt_y.setText('16');w.txt_r.setText('5')
            w.sec_larson_sekanina.chk_active.setChecked(True)
            slider=w.sl_larson_sekanina_nearby_delta
            self.assertEqual(slider.value(),0)
            self.assertFalse(slider.parameter_row.isHidden())
            with patch.object(w,'dispatch_pipeline_request_if_auto') as dispatch:
                slider.setValue(50)
                dispatch.reset_mock()
                slider.sliderReleased.emit()
                dispatch.assert_called_once()
            parameters=collect_controls(w)
            self.assertEqual(parameters['larson_sekanina_nearby_delta'],.5)
            parameters.update(sx=24.,sy=16.,sr=5.)
            self.assertEqual(prepare_parameters(parameters,(64,96),(32,48),(64,96))['larson_sekanina_nearby_delta'],.5)
            saved=capture_settings(w)
            slider.setValue(0)
            restore_settings(w,saved)
            self.assertEqual(capture_settings(w),saved)
            older=deepcopy(saved);older['controls'].pop('sl_larson_sekanina_nearby_delta')
            restore_settings(w,older)
            self.assertEqual(slider.value(),0)
        finally:close_window(w)

    def test_save_settings_only_writes_reloadable_json_without_processing(self):
        w=EclipseProcessorApp()
        try:
            w.auto_calculate=False
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);source=root/'source.tif';destination=root/'adjustments.json'
                tifffile.imwrite(source,np.ones((32,48),np.float32))
                w.source_path=str(source)
                w.full_raw_image=np.ones((32,48),np.float32)
                w.raw_image=w.preview_image=w.full_raw_image
                w.txt_x.setText('24');w.txt_y.setText('16');w.txt_r.setText('5')
                w.sl_mgn_opacity.setValue(73)
                with patch('gui.app.QFileDialog.getSaveFileName',return_value=(str(destination),'')), \
                     patch.object(w,'export_image_action',side_effect=AssertionError('Image export called')), \
                     patch.object(w.filter_worker,'_process_pipeline',side_effect=AssertionError('Filter calculated')):
                    w.btn_save_settings.click()
                self.assertTrue(destination.is_file(),w.status_label.text())
                loaded_source,settings=read_settings(destination)
                self.assertEqual(loaded_source,source.resolve())
                self.assertEqual(settings,capture_settings(w))
                self.assertEqual({p.name for p in root.iterdir()},{'source.tif','adjustments.json'})
                with patch('gui.app.QFileDialog.getSaveFileName',return_value=('','')):
                    w.save_settings_action()
                self.assertEqual({p.name for p in root.iterdir()},{'source.tif','adjustments.json'})
        finally:
            close_window(w)

    def test_only_current_file_version_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.tif';source.touch()
            path=write_settings(root/'output.tif',source,{}, {}, {})
            data=json.loads(path.read_text())
            self.assertEqual(data['version'],VERSION)
            self.assertEqual(VERSION,5)
            for version in (1,2,3,4,VERSION+1,None,True,'4',4.0):
                data['version']=version;path.write_text(json.dumps(data))
                with self.subTest(version=version),self.assertRaisesRegex(ValueError,'version'):
                    read_settings(path)

    def test_retired_controls_are_rejected_without_changing_current_settings(self):
        from copy import deepcopy
        w=EclipseProcessorApp()
        try:
            w.txt_x.setText('20');w.txt_y.setText('20');w.txt_r.setText('10')
            saved=capture_settings(w)
            for name in ('chk_export_achf_ael','sl_blend','sl_mgn_str','combo_stretch_mode'):
                settings=deepcopy(saved)
                settings['controls'][name]=dict(kind='check',value=True)
                with self.subTest(control=name),self.assertRaises(ValueError):restore_settings(w,settings)
                self.assertEqual(capture_settings(w),saved)
        finally:close_window(w)

    def test_actual_export_then_open_json_restores_all_settings(self):
        windows=[]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);source=root/'original.tif';output=root/'processed.session.tif'
                with np.load(Path(__file__).parent/'fixtures/ael_achf_iso04.npz') as f:
                    image=f['image']
                tifffile.imwrite(source,image)
                w=EclipseProcessorApp();windows.append(w);w.auto_calculate=False
                # Exercise Standard defaults on this small upstream filter fixture.
                w.ui_level.setCurrentIndex(1)
                with patch('gui.app.QFileDialog.getOpenFileName',return_value=(str(source),'')):
                    w.load_image_action();wait_for_gui(w)
                self.assertEqual(w.source_path,str(source),w.status_label.text())
                for name in ('fnrgf','rhef','mgn','wow','tangential','larson_sekanina','achf'):
                    self.assertEqual(getattr(w,'sl_'+name+'_opacity').value(),10 if name in ('wow','achf','tangential') else 75 if name=='larson_sekanina' else 20)
                for variant,controls in w.achf_ael_controls.items():
                    self.assertEqual(controls['opacity'].value(),10)
                w.chk_advanced.setChecked(True)
                w.combo_input_state.setCurrentIndex(0)
                w.chk_verify_preview.setChecked(True)
                w.sl_psb_exposure.setValue(125)
                w.sec_mgn.chk_active.setChecked(True)
                w.sec_mgn.toggle_expanded()
                w.sl_mgn_opacity.setValue(62)
                w.sl_mgn_sigmas[0].setValue(175)
                w.sl_wow_denoise[0].setValue(13)
                w.sl_wow_denoise[1].setValue(27)
                for index,controls in enumerate(w.achf_ael_controls.values()):
                    controls['opacity'].setValue(41+index)
                    controls['outer_sigma'].setValue(21+index)
                    controls['enabled'].setChecked(index!=1)
                w.combo_achf_variant.setCurrentIndex(3)
                w.chk_export_layers.setChecked(False)
                w.btn_psb_preview.setChecked(False)
                expected=capture_settings(w)
                with patch('gui.app.QFileDialog.getSaveFileName',return_value=(str(output),'')):
                    w.export_image_action()
                    thread=w._export_thread
                    self.assertIsNotNone(thread)
                    self.assertTrue(thread.wait(30000))
                    self.assertIsNone(thread.error,thread.error)
                    self.app.processEvents()
                settings_file=root/'processed.session.json'
                self.assertTrue(settings_file.is_file())
                document=json.loads(settings_file.read_text(encoding='utf-8'))
                self.assertEqual(document['settings'],expected)
                self.assertNotIn('valid_mask',document['parameters'])
                self.assertNotIn('statistics_mask',document['parameters'])
                restored=EclipseProcessorApp();windows.append(restored)
                with patch('gui.app.QFileDialog.getOpenFileName',return_value=(str(settings_file),'')), \
                     patch.object(restored,'detect_lunar_limb',side_effect=AssertionError('Saved geometry was recalculated')):
                    restored.load_image_action();wait_for_gui(restored)
                self.assertEqual(Path(restored.source_path).resolve(),source.resolve(),restored.status_label.text())
                self.assertEqual(capture_settings(restored),expected,restored.status_label.text())
                np.testing.assert_array_equal(restored.full_raw_image,w.full_raw_image)
                from core.result_cache import parameter_signature
                self.assertEqual(parameter_signature(restored.collect_filter_parameters(restored.full_raw_image.shape)),
                                 parameter_signature(w.collect_filter_parameters(w.full_raw_image.shape)))
        finally:
            for window in windows:close_window(window)

    def test_windows_relative_separators_and_explicit_relocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'images').mkdir();source=root/'images'/'original.tif';source.touch()
            path=write_settings(root/'settings.json',source,dict(controls={}),{}, {})
            data=json.loads(path.read_text());data['source']='C:\\old\\original.tif'
            data['source_relative']='images\\original.tif';path.write_text(json.dumps(data))
            loaded,_=read_settings(path);self.assertEqual(loaded,source.resolve())
            relocated=root/'replacement.tif';relocated.touch()
            loaded,_=read_settings(path,source_override=relocated)
            self.assertEqual(loaded,relocated.resolve())
            with self.assertRaisesRegex(FileNotFoundError,'absent-replacement'):
                read_settings(path,source_override=root/'absent-replacement.tif')
            with self.assertRaisesRegex(ValueError,'not another JSON'):
                read_settings(path,source_override=path)

    def test_missing_source_dialog_loads_relocated_original_without_rewriting_json(self):
        w=EclipseProcessorApp();w.auto_calculate=False
        try:
            w.txt_x.setText('24.25');w.txt_y.setText('16.5');w.txt_r.setText('5.25')
            w.chk_neutral_grade.setChecked(False)
            w.sl_mgn_opacity.setValue(73);settings=capture_settings(w)
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);missing=root/'old'/'original.tif';source=root/'relocated.tif'
                image=np.arange(32*48,dtype=np.float32).reshape(32,48)+1;tifffile.imwrite(source,image)
                path=write_settings(root/'recipe.json',missing,settings,{},{});before=path.read_bytes()
                w.sl_mgn_opacity.setValue(12)
                with patch('gui.app.QFileDialog.getOpenFileName',side_effect=[(str(path),''),(str(source),'')]) as dialog:
                    w.load_image_action();wait_for_gui(w)
                self.assertEqual(dialog.call_count,2)
                self.assertIn('Locate original image',dialog.call_args.args[1])
                self.assertEqual(Path(w.source_path).resolve(),source.resolve(),w.status_label.text())
                np.testing.assert_array_equal(w.full_raw_image,image)
                self.assertEqual(capture_settings(w),settings)
                self.assertEqual(path.read_bytes(),before)
                updated=write_settings(root/'resaved.json',w.source_path,capture_settings(w),{}, {})
                self.assertEqual(read_settings(updated)[0],source.resolve())
        finally:close_window(w)

    def test_cancel_missing_source_dialog_preserves_current_state_and_invalid_recipe_does_not_prompt(self):
        w=EclipseProcessorApp();w.auto_calculate=False
        try:
            current=np.ones((32,48),np.float32);w.full_raw_image=w.raw_image=w.preview_image=current
            w.txt_x.setText('24');w.txt_y.setText('16');w.txt_r.setText('5')
            settings=capture_settings(w);revision=w._preview_revision;status=w.status_label.text()
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);path=write_settings(root/'missing.json',root/'absent.tif',settings,{}, {})
                with patch('gui.app.QFileDialog.getOpenFileName',side_effect=[(str(path),''),('','')]), \
                     patch.object(w.filter_worker,'cancel') as cancel:
                    w.load_image_action();cancel.assert_not_called()
                self.assertIs(w.full_raw_image,current)
                self.assertEqual(capture_settings(w),settings)
                self.assertEqual(w._preview_revision,revision)
                self.assertEqual(w.status_label.text(),status)
                bad=json.loads(path.read_text());bad['settings']={};path.write_text(json.dumps(bad))
                with patch('gui.app.QFileDialog.getOpenFileName',return_value=(str(path),'')) as dialog:
                    w.load_image_action()
                self.assertEqual(dialog.call_count,1)
                self.assertIs(w.full_raw_image,current)
                self.assertEqual(capture_settings(w),settings)
        finally:close_window(w)

    def test_relative_source_survives_moving_project_and_missing_source_is_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=root/'old';old.mkdir()
            source=old/'input.tif';source.write_bytes(b'fixture')
            path=write_settings(old/'output.tif',source,dict(controls={}),{}, {})
            moved=root/'moved';shutil.copytree(old,moved)
            resolved,_=read_settings(moved/path.name)
            self.assertEqual(resolved,(moved/'input.tif').resolve())
            source.unlink();(moved/'input.tif').unlink()
            with self.assertRaisesRegex(FileNotFoundError,'Original image not found'):
                read_settings(moved/path.name)

    def test_invalid_json_is_not_treated_as_an_image_and_failed_write_preserves_settings(self):
        w=EclipseProcessorApp();w.auto_calculate=False
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);path=root/'bad.json';path.write_text('{}')
                with patch('gui.app.QFileDialog.getOpenFileName',return_value=(str(path),'')):
                    w.load_image_action();wait_for_gui(w)
                self.assertIsNone(w.full_raw_image)
                self.assertIn('supported',w.status_label.text())
                source=root/'source.tif';source.write_bytes(b'fixture')
                path=write_settings(root/'out.tif',source,{}, {}, {})
                before=path.read_bytes()
                with self.assertRaises(ValueError):
                    write_settings(root/'out.tif',source,dict(bad=float('nan')),{}, {})
                self.assertEqual(path.read_bytes(),before)
                self.assertFalse(list(root.glob('*.tmp')))
        finally:close_window(w)
