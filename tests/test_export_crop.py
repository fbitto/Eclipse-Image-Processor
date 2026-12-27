"""Native-coordinate crop parity, file alignment and export isolation."""
import json
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from psd_tools import PSDImage
import tifffile
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QRadioButton, QWidget

from core.export import export_images
from core.export_crop import ExportCrop
from core.layer_engine import LayerEngine
from gui.export_crop import CropControls
from gui.export_worker import ExportThread
from gui.image_view import ImageView


class CropTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        y, x = np.indices((96, 128))
        self.a = (1 + np.exp(-np.hypot(x-64, y-48)/15) + .001*np.sin(x)).astype(np.float32)
        self.a[45:52, 61:68] = np.nan
        self.rgb = np.stack((self.a, self.a*.9, self.a*.8), axis=-1)
        self.p = dict(sx=64.25, sy=48.25, sr=10., valid_mask=np.isfinite(self.a),
                      statistics_mask=x>12, mgn_enabled=True, mgn_str=10, mgn_gam=32)
        self.crop = ExportCrop(9, 13, 91, 73)

    def write(self, name, crop=None, fmt='tiff', **kwargs):
        export_images(self.a, self.p, {}, str(self.root/(name+'.tif')), 'input.fits',
                      source_rgb=self.rgb, export_layers=bool(fmt), layers_format=fmt or 'tiff',
                      project_settings={}, crop=crop, **kwargs)
        return tifffile.imread(self.root/(name+'.tif'))

    def test_exact_slice_all_tiffs_and_settings(self):
        c = self.crop
        options = dict(original_rgb=self.rgb, export_prominences=True)
        reference = self.write('ref', **options)
        result = self.write('cut', c, **options)
        np.testing.assert_array_equal(result, c.cut(reference))
        for path in self.root.glob('cut*/*.tif'):
            original = self.root/path.parent.name.replace('cut', 'ref')/path.name
            np.testing.assert_array_equal(tifffile.imread(path), c.cut(tifffile.imread(original)), str(path))
        with Image.open(self.root/'cut_preview.jpg') as image:
            image.load()
            self.assertEqual(image.size, (91, 73))
        recipe = json.loads((self.root/'cut_PS_layers/recipe.json').read_text())
        self.assertEqual(recipe['shape'], [73, 91])
        self.assertEqual(recipe['parameters']['sx'], 55.25)
        settings = json.loads((self.root/'cut.json').read_text())
        self.assertEqual(ExportCrop.read(settings['settings']['export_crop']), c)
        self.assertEqual(settings['parameters']['sx'], 64.25)

    def test_psb_masks_and_composite(self):
        ref = self.write('ref', None, 'psb', color_correction=True)
        result = self.write('cut', self.crop, 'psb', color_correction=True)
        np.testing.assert_array_equal(result, self.crop.cut(ref))
        full, cut = [PSDImage.open(self.root/(n+'_PS_layers.psb')) for n in ('ref', 'cut')]
        self.assertEqual(cut.size, (91, 73))
        for a, b in zip(full.descendants(), cut.descendants(), strict=True):
            self.assertEqual(a.name, b.name)
            if a.has_mask():
                np.testing.assert_array_equal(b.numpy('mask'), self.crop.cut(a.numpy('mask')))
            if a.kind == 'pixel':
                np.testing.assert_array_equal(b.numpy(), self.crop.cut(a.numpy()))

    def test_first_matches_independent_native_crop_and_never_takes_full_snapshot(self):
        c = ExportCrop(*self.crop.bounds, mode='first')
        engine = LayerEngine()
        request = dict(source=self.a, source_rgb=self.rgb, parameters=self.p, display={},
                       file_path=str(self.root/'first.tif'), original_path='input.fits', crop=c)
        thread = ExportThread(request, snapshot_engine=engine)
        with patch.object(engine, 'copy_for_export', wraps=engine.copy_for_export) as copy:
            thread.run()
        self.assertIsNone(thread.error)
        self.assertEqual(copy.call_args.args[0].shape, (73, 91))
        self.assertFalse(engine.sources)
        self.assertEqual(engine.memory.reserved, 0)
        params = dict(self.p, sx=55.25, sy=35.25, valid_mask=c.cut(self.p['valid_mask']),
                      statistics_mask=c.cut(self.p['statistics_mask']))
        export_images(c.cut(self.a).copy(), params, {}, str(self.root/'local.tif'), 'input.fits',
                      source_rgb=c.cut(self.rgb).copy())
        np.testing.assert_array_equal(tifffile.imread(self.root/'first.tif'),
                                      tifffile.imread(self.root/'local.tif'))

    def test_first_recipe_and_auto_sky_grid_use_local_coordinates(self):
        from core.background import sample_grid
        c = ExportCrop(*self.crop.bounds, mode='first')
        geometry = (64.25, 48.25, 10.)
        points = sample_grid(self.a.shape, geometry, 2, 8)
        local = c.background(dict(points=points, geometry=geometry, radius=2, grid=8), self.a.shape)
        self.assertEqual(local['points'], sample_grid((73, 91), (55.25, 35.25, 10.), 2, 8))
        self.write('local', c)
        recipe = json.loads((self.root/'local_PS_layers/recipe.json').read_text())
        self.assertEqual(ExportCrop.read(recipe['export_crop']), c)
        self.assertEqual(recipe['parameters']['sx'], 55.25)
        self.assertEqual(recipe['shape'], [73, 91])

    def test_limits_geometry_and_samples(self):
        c = self.crop
        limb = dict(axes=[62., 49., 10., 9., 30.])
        model = dict(shape=list(self.a.shape), metadata=dict(moon=[65, 50, 9]))
        p = c.prepare(dict(self.p, limb=limb, geometry_native=model,
                           _nxt_coverage=self.p['statistics_mask']), c.cut(self.a))
        self.assertEqual(p['geometry_native']['metadata']['moon'], [56, 37, 9])
        self.assertEqual(p['geometry_native']['shape'], [73, 91])
        self.assertEqual(model['metadata']['moon'], [65, 50, 9])
        self.assertEqual(p['limb']['axes'], [53., 36., 10., 9., 30.])
        self.assertEqual(p['_nxt_coverage'].shape, (73, 91))
        self.assertEqual(c.background(dict(points=[(0,0), (12,15), (100,15)]))['points'], [(3,2)])
        for bad in (ExportCrop(0,0,20,20,'first'), ExportCrop(10,10,120,90)):
            with self.assertRaises(ValueError):
                self.write('bad', bad)
        self.assertFalse(list(self.root.iterdir()))


class CropViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_native_coordinate_editors_fit_five_digits_with_application_theme(self):
        from config import LIGHTROOM_QSS
        previous = self.app.styleSheet()
        self.addCleanup(self.app.setStyleSheet, previous)
        self.app.setStyleSheet(LIGHTROOM_QSS)
        host = QWidget()
        toolbar = QHBoxLayout(host)
        view = ImageView(host)
        controls = CropControls(view, toolbar)
        self.addCleanup(controls.close)
        self.addCleanup(host.close)
        controls.resize(820, 70)
        controls.restore((7169, 10242), ExportCrop(0, 100, 10242, 6000))
        self.app.processEvents()
        for field in controls.fields:
            editor = field.lineEdit()
            self.assertTrue(editor.isVisible())
            self.assertGreater(editor.width(), editor.fontMetrics().horizontalAdvance('10242'))
        self.assertEqual(controls.fields[2].text(), '10242')

    def test_draw_move_resize_zoom_and_prompt(self):
        host = QWidget()
        view = ImageView(host)
        toolbar = QHBoxLayout()
        controls = CropControls(view, toolbar)
        controls.restore((400,600))
        view.resize(602,402)
        image = np.zeros((400,600), np.uint8)
        view.set_images(image, image, 600, 400)
        controls.toggle.click()
        def drag(a,b):
            QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=QPoint(*a))
            QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=QPoint(*b))
        drag((21,41),(521,341))
        self.assertEqual(controls.selection.bounds, (20,40,500,300))
        drag((100,100),(110,105))
        drag((531,346),(501,301))
        self.assertEqual(controls.selection.bounds, (30,45,470,255))
        for zoom in (.5, 1, 2, None):
            view.set_zoom(zoom)
            view.grab()
            self.assertEqual(controls.selection.bounds, (30,45,470,255))
        view.set_circle_parameters(299.5,199.5,20)
        controls.center()
        self.assertEqual(controls.selection.x, 65)
        option_tips = []
        def select_first():
            dialog = self.app.activeModalWidget()
            option_tips.extend(option.toolTip() for option in dialog.findChildren(QRadioButton))
            dialog.findChildren(QRadioButton)[1].click()
            dialog.accept()
        QTimer.singleShot(0, select_first)
        self.assertEqual(controls.choose(host, True, True, False).mode, 'first')
        self.assertIn('statistics', option_tips[0])
        self.assertIn('memory', option_tips[1])
        QTimer.singleShot(0, lambda: self.app.activeModalWidget().accept())
        self.assertEqual(controls.choose(host, True, True, False).mode, 'full')
        QTimer.singleShot(0, lambda: self.app.activeModalWidget().reject())
        self.assertIsNone(controls.choose(host, True, True, False))
        controls.reset()
        self.assertIsNone(controls.selection)
        controls.close()
        host.close()
