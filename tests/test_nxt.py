import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import subprocess
import sys
from threading import Event, Timer
import unittest
from unittest.mock import patch

import numpy as np

from core import nxt


class NxtTests(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((96, 128))
        rgb = np.stack((x - 5, y + 1, y + x), axis=-1).astype('f')
        rgb[10, 95] = np.nan
        full = rgb.mean(axis=-1)
        coverage = x > 10
        self.base = dict(rgb=rgb, full=full, preview=full[::2, ::2], coverage=coverage,
                         model=dict(metadata=dict(moon=[48, 48, 10], filter_margin=4)))
        self.boundary = dict(axes=[48, 48, 10, 10, 0], mode='circle')
        self.cancel = Event()

    def prepare(self, intensity=0., colour=.1):
        return nxt.prepare(self.base, intensity, colour, self.boundary, None, self.cancel)

    def test_exact_bypass_and_missing_executable(self):
        with patch('core.nxt.shutil.which', return_value=None):
            self.assertIs(self.prepare(0, 0), self.base)
            with self.assertRaisesRegex(ValueError, 'rc-astro'):
                self.prepare()

    def test_windows_discovery_and_override(self):
        path = r'C:\Program Files\José\rc-astro.exe'
        with patch.object(sys, 'platform', 'win32'), patch.dict(os.environ, EIP_RC_ASTRO=''), \
                patch('PySide6.QtCore.QSettings') as preferences, patch('core.nxt.shutil.which', return_value=path) as which:
            preferences.return_value.value.return_value = ''
            self.assertEqual(nxt.executable(), path)
            which.assert_called_with('rc-astro.exe')
            preferences.return_value.value.return_value = path
            self.assertEqual(nxt.executable(), path)
            which.assert_called_with(path)
            os.environ['EIP_RC_ASTRO'] = r'D:\RC\rc-astro.exe'
            nxt.executable()
            which.assert_called_with(os.environ['EIP_RC_ASTRO'])

    def test_normalization_and_protection(self):
        self.base['rgb'][75, 110, 0] = -20
        original = self.base['rgb'].copy()

        def run(image, intensity, colour, cancel):
            self.assertTrue(np.isfinite(image).all())
            self.assertEqual(image.min(), 0)
            self.assertEqual(image.max(), 1)
            self.assertEqual(image[48, 60].sum(), 0)
            return image * .5, {}

        with patch('core.nxt.invoke', side_effect=run):
            result = self.prepare()
        np.testing.assert_array_equal(original, self.base['rgb'])
        self.assertIs(result['linear_baseline'][1], self.base['rgb'])
        np.testing.assert_array_equal(result['rgb'][:, :19], original[:, :19])
        np.testing.assert_array_equal(result['rgb'][48, 26:71], original[48, 26:71])
        np.testing.assert_array_equal(result['rgb'][10, 95], original[10, 95])
        np.testing.assert_allclose(result['rgb'][75, 110], (original[75, 110]-20)/2)
        self.assertEqual(result['preview'].shape, (48, 64))

    def fake(self, body):
        # Launch a real child with the platform's Python, including on Windows.
        real = subprocess.Popen
        def start(args, **kwargs):
            self.assertEqual(args[2], 'nxt')
            self.assertEqual(args[args.index('--dc')+1], '0.1')
            self.assertEqual(args[args.index('--di')+1], '0.0')
            self.folder = Path(args[-1]).parent
            script = """import sys
src,dst=sys.argv[1:]
""" + body
            return real([sys.executable, '-c', script, args[3], args[-1]], **kwargs)
        with patch('core.nxt.executable', return_value='fake'), patch('core.nxt.subprocess.Popen', start):
            try:
                return self.prepare()
            finally:
                self.assertFalse(self.folder.exists())

    def test_fake_cli_and_invalid_output(self):
        complete = """print('{"event":"status","phase":"complete"}')"""
        result = self.fake("import shutil;shutil.copy(src,dst)\n"+complete)
        np.testing.assert_allclose(result['rgb'], self.base['rgb'], atol=3e-5)
        with self.assertRaisesRegex(ValueError, 'canvas'):
            self.fake("import tifffile as t;t.imwrite(dst,t.imread(src)[:8])\n"+complete)
        with self.assertRaisesRegex(ValueError, 'invalid normalized'):
            self.fake("import tifffile as t;t.imwrite(dst,t.imread(src)*float('nan'))\n"+complete)
        with self.assertRaisesRegex(ValueError, 'licence'):
            self.fake("""print('{"event":"error","message":"license expired"}')""")

    def test_cancellation_reaps_process_and_partial_output(self):
        timer = Timer(.2, self.cancel.set)
        timer.start()
        try:
            with self.assertRaisesRegex(ValueError, 'cancelled'):
                self.fake("import time;open(dst,'wb').close();time.sleep(30)")
        finally:
            timer.cancel()


class NxtGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from gui.app import EclipseProcessorApp
        from gui_wait import close_window
        from core.eclipse_geometry import measure
        from core.linear_export import split_source_channels
        w = self.w = EclipseProcessorApp()
        self.addCleanup(close_window, w)
        w.auto_calculate = False
        rgb = np.ones((160, 200, 3), 'f')
        rgb[50:60] *= 2
        full, rgb = split_source_channels(rgb)
        model, contour, coverage = measure(full, 'synthetic.tif', (100, 80, 20))
        w.limb.install(model, contour, coverage)
        w.full_raw_image = full
        w.original_source_rgb = w.full_source_rgb = rgb
        w.preview_image = w.raw_image = w.processed_image = full
        w.txt_x.setText('100')
        w.txt_y.setText('80')
        w.txt_r.setText('20')
        w.background.reset_source(dict(full=full, rgb=rgb, preview=full, model=model), None)
        w.chk_nxt.setChecked(True)

    def test_native_reuse_change_and_bypass(self):
        from gui_wait import wait_for_gui
        w = self.w
        with patch('core.nxt.invoke', side_effect=lambda image, *args: (image*.9, {})) as cli:
            with patch.object(w, 'dispatch_pipeline_request'):
                w.background.start()
                # Reproduce the geometry preview timer firing during preparation.
                w.render_matrix_to_screen()
                self.assertEqual(w.background.thread.args[1:], w.background.fit_parameters())
                wait_for_gui(w)
            self.assertFalse(w.background.dirty, w.status_label.text())
            self.assertTrue(w.btn_nxt_diff.isEnabled())
            self.assertIs(w.background.linear_baseline[1], w.original_source_rgb)
            self.assertNotEqual(w.full_source_rgb[0, 0, 0], w.original_source_rgb[0, 0, 0])
            self.assertEqual(cli.call_count, 1)
            w.sl_wow_noise_reduction.setValue(2)
            self.assertFalse(w.background.dirty)
            w.sl_nxt_colour.setValue(20)
            self.assertTrue(w.background.dirty)
            w.chk_nxt.setChecked(False)
            with patch.object(w, 'dispatch_pipeline_request'):
                w.background.start()
                wait_for_gui(w)
            self.assertIs(w.full_source_rgb, w.original_source_rgb)
            self.assertIsNone(w.background.linear_baseline)
            self.assertEqual(cli.call_count, 1)

    def test_failure_blocks_export_and_nonlinear_input(self):
        from gui_wait import wait_for_gui
        w = self.w
        with patch('core.nxt.invoke', side_effect=ValueError('missing NXT model')) as cli, \
                patch('gui.app.QFileDialog.getSaveFileName') as save:
            w.export_image_action()
            wait_for_gui(w)
            self.assertTrue(w.background.dirty)
            self.assertFalse(w.background.export_pending)
            self.assertIn('missing NXT model', w.status_label.text())
            w.combo_input_state.setCurrentIndex(w.combo_input_state.findData('nonlinear'))
            w.export_image_action()
            self.assertIn('linear RGB', w.status_label.text())
            self.assertEqual(cli.call_count, 1)
            save.assert_not_called()

    def test_project_and_legacy_bypass(self):
        from gui.project_settings import capture_settings, restore_settings
        w = self.w
        w.sl_nxt_intensity.setValue(5)
        recipe = capture_settings(w)
        w.chk_nxt.setChecked(False)
        restore_settings(w, recipe)
        self.assertTrue(w.chk_nxt.isChecked())
        self.assertEqual(w.sl_nxt_intensity.value(), 5)
        recipe['sections'].pop('sec_nxt')
        for key in ('chk_nxt', 'sl_nxt_intensity', 'sl_nxt_colour'):
            recipe['controls'].pop(key)
        restore_settings(w, recipe)
        self.assertFalse(w.chk_nxt.isChecked())
        self.assertEqual(w.sl_nxt_intensity.value(), 50)

    def test_dual_controls_and_older_pre_only_settings(self):
        from gui.project_settings import capture_settings, restore_settings
        w = self.w
        self.assertFalse(w.chk_nxt_post.isChecked())
        for slider in (w.sl_nxt_intensity, w.sl_nxt_colour, w.sl_nxt_post_intensity, w.sl_nxt_post_colour):
            self.assertEqual(slider.value(), 50)
        w.sl_nxt_colour.setValue(17)
        w.chk_nxt_post.setChecked(True)
        w.sl_nxt_post_intensity.setValue(38)
        recipe = capture_settings(w)
        w.chk_nxt_post.setChecked(False)
        restore_settings(w, recipe)
        self.assertEqual(w.collect_display_parameters()['nxt_post'], dict(intensity=.38, colour=.5))
        self.assertEqual(w.sl_nxt_colour.value(), 17)
        for key in ('chk_nxt_post', 'sl_nxt_post_intensity', 'sl_nxt_post_colour'):
            recipe['controls'].pop(key)
        restore_settings(w, recipe)
        self.assertNotIn('nxt_post', w.collect_display_parameters())
        self.assertEqual(w.sl_nxt_colour.value(), 17)

    def test_installation_button_reports_probe(self):
        from gui.nxt_controls import test_cli
        from PySide6.QtTest import QTest
        w = self.w
        with patch('core.nxt.invoke', return_value=(None, {'device': 'cpu'})) as cli:
            test_cli(w)
            self.assertTrue(w.nxt_test_thread.wait(3000))
            QTest.qWait(20)
            self.assertIsNone(w.nxt_test_thread)
            self.assertIn('ready', w.nxt_status.text())
            self.assertEqual(cli.call_args.args[0].shape, (512, 512, 3))

    def test_preview_modes(self):
        from gui_wait import wait_for_gui
        w = self.w
        with patch('core.nxt.invoke', side_effect=lambda image, *args: (image*.9, {})) as cli, \
                patch.object(w, 'dispatch_pipeline_request'), patch('core.layer_engine.requests', return_value=[]):
            for pre, post in ((False, False), (False, True), (True, False), (True, True)):
                run_pre = pre and not w.chk_nxt.isChecked()
                w.chk_nxt.setChecked(pre)
                w.chk_nxt_post.setChecked(post)
                cli.reset_mock()
                if w.background.dirty:
                    w.background.start()
                else:
                    w.render_matrix_to_screen()
                wait_for_gui(w)
                self.assertEqual(cli.call_count, int(run_pre) + int(post), w.status_label.text())
                self.assertEqual(w.btn_nxt_post_diff.isEnabled(), post, w.status_label.text())
                self.assertEqual(w.btn_nxt_diff.isEnabled(), pre)
                w.render_matrix_to_screen()
                wait_for_gui(w)
                self.assertEqual(cli.call_count, int(run_pre) + int(post))


class PostProcessingTests(unittest.TestCase):
    def setUp(self):
        self.rgb = np.random.default_rng(42).uniform(.05, .95, (128, 160, 3)).astype('f')
        self.source = self.rgb.mean(axis=-1)
        self.params = dict(sx=80, sy=64, sr=18)
        self.settings = dict(intensity=.5, colour=.5)

    def test_guard_cache_and_cancel(self):
        valid = np.ones(self.source.shape, bool)
        valid[:, :20] = False
        params = dict(self.params, statistics_mask=valid)
        args = (self.rgb, self.source, params, self.settings)
        with patch('core.nxt.invoke', side_effect=lambda image, *args: (image*.5, {})) as cli:
            processed, cache = nxt.postprocess(*args)
            np.testing.assert_array_equal(processed[:, :28], self.rgb[:, :28])
            np.testing.assert_array_equal(processed[64, 80], self.rgb[64, 80])
            np.testing.assert_allclose(processed[0, 159], self.rgb[0, 159]*.5)
            self.assertIs(nxt.postprocess(*args, previous=cache)[0], processed)
            self.assertEqual(cli.call_count, 1)
            valid[:10] = False
            nxt.postprocess(*args, previous=cache)
            self.assertEqual(cli.call_count, 2)
            cancel = Event()
            cancel.set()
            with self.assertRaisesRegex(ValueError, 'cancelled'):
                nxt.postprocess(*args, cancel=cancel)

    def test_native_coverage_is_protected_in_reduced_preview(self):
        from core.image_data import recipe_parameters
        coverage = np.ones((256, 320), bool)
        coverage[:, :60] = False
        params = dict(self.params, _nxt_coverage=coverage, geometry_native={'shape': coverage.shape})
        self.assertNotIn('_nxt_coverage', recipe_parameters(params))
        with patch('core.nxt.invoke', side_effect=lambda image, *args: (image*.5, {})):
            result, _ = nxt.postprocess(self.rgb, self.source, params, self.settings)
            np.testing.assert_array_equal(result[:, :34], self.rgb[:, :34])

    def test_flat_and_layered_exports(self):
        import tempfile
        import tifffile
        from core.export import export_images
        from PIL import Image
        display = dict(nxt_post=self.settings)
        with tempfile.TemporaryDirectory() as folder, patch('core.nxt.invoke',
                side_effect=lambda image, *args: (image*.8, {})) as cli:
            results = []
            for fmt in ('flat', 'tiff', 'psb'):
                path = Path(folder)/(fmt+'.tif')
                export_images(self.source, self.params, display, str(path), 'synthetic.fits',
                              source_rgb=self.rgb, export_layers=fmt!='flat',
                              layers_format='psb' if fmt=='psb' else 'tiff')
                results.append(tifffile.imread(path))
                self.assertEqual(results[-1].dtype, np.uint16)
                self.assertEqual(results[-1].shape, self.rgb.shape)
                with Image.open(Path(folder)/(fmt+'_preview.jpg')) as jpeg:
                    self.assertEqual(jpeg.size, self.source.shape[::-1])
            self.assertEqual(cli.call_count, 3)
            for result in results[1:]:
                np.testing.assert_allclose(results[0], result, atol=2)
            recipe = (Path(folder)/'tiff_PS_layers/recipe.json').read_text(encoding='utf-8')
            self.assertIn('NXT Postprocessing', recipe)
            cli.side_effect = ValueError('NXT failed')
            path = Path(folder)/'failed.tif'
            with self.assertRaisesRegex(ValueError, 'NXT failed'):
                export_images(self.source, self.params, display, str(path), 'synthetic.fits', source_rgb=self.rgb)
            self.assertFalse(path.exists())
