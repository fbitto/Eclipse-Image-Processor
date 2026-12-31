"""Native-coordinate crop parity, file alignment and export isolation."""
import json
from itertools import product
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

    def write(self, name, crop=None, fmt='tiff', display=None, **kwargs):
        export_images(self.a, self.p, display or {}, str(self.root/(name+'.tif')), 'input.fits',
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

    def test_general_export_fits_its_assembly_estimate_with_cached_filters(self):
        from core.export_crop import assembly_bytes
        from core.filters import FilterWorker
        from core.memory import MemoryBudget

        self.p['radial_profiles'] = {'mgn': dict(enabled=True, points=[[1., .9], [4., .1]])}
        expected = self.write('reference', self.crop, 'psb')
        for fmt in (None, 'tiff', 'psb'):
            with self.subTest(fmt=fmt):
                memory = MemoryBudget(limit=1 << 30)
                engine = LayerEngine(memory)
                engine.prepare(FilterWorker(), self.a, self.p)
                memory.track(self.rgb, self.p['valid_mask'], self.p['statistics_mask'])
                cost = assembly_bytes(self.a.size, True, fmt == 'psb', masks=int(bool(fmt)))
                memory.limit = memory.used + cost - 1
                with self.assertRaisesRegex(MemoryError, r'Export needs.*Shortfall 1\.00 B'):
                    self.write('refused', self.crop, fmt, layer_cache=engine)
                memory.limit += 1
                with patch.object(engine, '_calculate', side_effect=AssertionError('Recalculated a filter')):
                    result = self.write(str(fmt), self.crop, fmt, layer_cache=engine)
                np.testing.assert_array_equal(result, expected)
                self.assertEqual(memory.reserved, 0)
                self.assertFalse(memory.pins)
                self.assertFalse(list(self.root.glob('refused*')))

    def test_general_export_rechecks_live_headroom_after_composition(self):
        from core.export_crop import assembly_bytes
        from core.memory import MemoryBudget

        with patch('core.memory.physical_memory_bytes', return_value=2 << 30):
            memory = MemoryBudget()
        engine = LayerEngine(memory)
        render = engine.render
        preview = 512 << 10
        # Float64 base and RGB, float32 luminance and uint16 edge coverage.
        remaining = assembly_bytes(self.a.size, True, False) - (8 + 24 + 4 + 2) * self.a.size

        def pressure(*args, **kwargs):
            image = render(*args, **kwargs)
            self.assertEqual(memory.reserved, preview)
            stats.return_value.available = ((remaining + preview) * 10 - 1) // 9
            return image

        with patch('core.memory.psutil.virtual_memory') as stats, patch.object(engine, 'render', pressure):
            stats.return_value.available = 1 << 30
            with memory.reserve('Preview', preview):
                with self.assertRaisesRegex(MemoryError, r'Export assembly.*Shortfall 1\.00 B'):
                    self.write('late', fmt=None, layer_cache=engine, export_linear=True)
                self.assertEqual(memory.reserved, preview)
        self.assertFalse(memory.pins)
        self.assertEqual(memory.reserved, 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_prepared_rgb_matches_float_route_with_limited_workspace(self):
        from core.filters import FilterWorker
        from core.memory import MemoryBudget
        from core.parallelism import filter_cpu_budget

        # Cover the 1024-row boundary and a partial last strip. Include both
        # invalid pixels and negative input values in the RGB reference.
        self.a = np.tile(self.a, (11, 2))[:-7]
        self.rgb = np.stack((self.a, self.a * .9, self.a - 1.1), axis=-1)
        self.p.update(sx=128., sy=510., sr=60., valid_mask=np.isfinite(self.a),
                      statistics_mask=np.isfinite(self.a),
                      radial_profiles={'mgn': dict(enabled=True, points=[[1., .9], [4., .1]])})
        memory = MemoryBudget(limit=1 << 30)
        engine = LayerEngine(memory)
        engine.prepare(FilterWorker(), self.a, self.p)
        memory.track(self.rgb)
        with patch('core.export.compact_psb', return_value=False):
            expected = self.write('floating', fmt='psb', layer_cache=engine)
        engine.sources[id(self.a)][1].pop(('display_edge', None), None)
        memory.limit = memory.used + 205 * self.a.size
        threads = filter_cpu_budget()
        with patch.object(engine, '_calculate', side_effect=AssertionError('Recalculated a filter')):
            result = self.write('compact', fmt='psb', layer_cache=engine)
        self.assertEqual(filter_cpu_budget(), threads)
        self.assertEqual(memory.reserved, 0)
        np.testing.assert_array_equal(result, expected)
        cold = LayerEngine(MemoryBudget(limit=1 << 30))
        # Exercise the disk route on the same small fixture as both references.
        with patch('core.export_crop.MIN_STRIP_PIXELS', 1), \
                patch('core.export_estimate.export_plan', return_value=('', 4 * self.a.size, '')):
            staged = self.write('staged', fmt='psb', layer_cache=cold)
        self.assertFalse(cold.sources)
        self.assertFalse(list(self.root.glob('.eclipse-*')))
        np.testing.assert_array_equal(staged, expected)
        docs = [PSDImage.open(self.root / (name + '_PS_layers.psb'))
                for name in ('floating', 'compact', 'staged')]
        for a, b, c in zip(*docs, strict=True):
            self.assertEqual(a.name, b.name)
            self.assertEqual(a.name, c.name)
            for left, right, disk in zip(a._channels, b._channels, c._channels, strict=True):
                self.assertEqual(left.data, right.data)
                self.assertEqual(left.data, disk.data)

    def test_cancel_prepared_rgb_releases_assembly_budget_and_worker_limit(self):
        from core.cancellation import ProcessingCancelled
        from core.memory import MemoryBudget
        from core.parallelism import filter_budget, filter_cpu_budget

        self.a = np.tile(self.a, (11, 1))
        self.rgb = np.tile(self.rgb, (11, 1, 1))
        self.p = dict(sx=64., sy=510., sr=60.)
        engine = LayerEngine(MemoryBudget(limit=100 << 20))

        def cancel(*args, **kwargs):
            self.assertTrue(kwargs['rgb16'])
            self.assertEqual(filter_cpu_budget(), 1)
            self.assertGreater(engine.memory.reserved, 0)
            raise ProcessingCancelled()

        with filter_budget(4), patch('core.layer_package.set_luminosity', side_effect=cancel):
            with self.assertRaises(ProcessingCancelled):
                self.write('cancel', fmt='psb', layer_cache=engine)
            self.assertEqual(filter_cpu_budget(), 4)
        self.assertEqual(engine.memory.reserved, 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_compact_legacy_warmth_and_late_prominence_cancellation(self):
        from core.cancellation import ProcessingCancelled
        from core.memory import MemoryBudget
        from core.warmth import blend_warmth

        self.a = np.tile(self.a, (11, 1))
        self.rgb = np.tile(self.rgb, (11, 1, 1))
        self.p = dict(sx=64., sy=528., sr=10.)
        options = dict(general_warmth=.25, warmth=.4, reduce_green_sky=True,
                       warmth_background=dict(geometry=(64., 528., 10.), radius=2., grid=15),
                       export_prominences=True, original_rgb=self.rgb)
        with patch('core.export.compact_psb', return_value=False):
            expected = self.write('reference', fmt='psb', **options)
        engine = LayerEngine(MemoryBudget(limit=100 << 20))
        with patch('core.layer_package.blend_warmth', wraps=blend_warmth) as blend:
            result = self.write('warm', fmt='psb', layer_cache=engine, **options)
        self.assertTrue(blend.called)
        self.assertTrue(all(call.kwargs['in_place'] for call in blend.call_args_list))
        np.testing.assert_array_equal(result, expected)

        # A late cancellation must discard even the already verified staged PSB.
        published = set(self.root.iterdir())
        with patch('core.prominences.prominence_tiff', side_effect=ProcessingCancelled):
            with self.assertRaises(ProcessingCancelled):
                self.write('cancel', fmt='psb', layer_cache=engine, **options)
        self.assertEqual(engine.memory.reserved, 0)
        self.assertEqual(set(self.root.iterdir()), published)

    def test_strip_assembly_exact_fit_and_cancellation(self):
        from core.cancellation import ProcessingCancelled
        from core.memory import MemoryBudget
        from core.parallelism import filter_budget, filter_cpu_budget

        self.a = np.tile(self.a, (11, 32))[:1025]
        self.rgb = np.stack((self.a, self.a * .9, self.a - 1.1), axis=-1)
        self.p = {}
        crop = ExportCrop(18, 19, 151, 123)
        memory = MemoryBudget(limit=1 << 30)
        engine = LayerEngine(memory)
        memory.track(self.a, self.rgb)
        memory.limit = memory.used + 58 * self.a.size - 1
        with self.assertRaisesRegex(MemoryError, r'Export needs.*Shortfall 1\.00 B'):
            self.write('refused', crop, 'psb', layer_cache=engine)
        memory.limit += 1
        self.write('fit', crop, 'psb', layer_cache=engine)
        self.assertFalse(memory.pins)
        self.assertEqual(memory.reserved, 0)
        published = set(self.root.iterdir())
        memory.limit = memory.used + 58 * self.a.size
        with filter_budget(4), patch('core.layer_package.set_luminosity', side_effect=ProcessingCancelled):
            with self.assertRaises(ProcessingCancelled):
                self.write('cancel', crop, 'psb', layer_cache=engine)
            self.assertEqual(filter_cpu_budget(), 4)
        self.assertEqual(set(self.root.iterdir()), published)
        self.assertFalse(memory.pins)
        self.assertEqual(memory.reserved, 0)

    @patch('core.export_crop.MIN_STRIP_PIXELS', 1)
    @patch('core.nxt.invoke', new=lambda image, *args: (image * .95, {'model': 'test'}))
    def test_compact_grade_and_prominences_match_all_channels_in_both_crop_modes(self):
        from core.background import sample_grid
        from core.memory import MemoryBudget
        from core.export import _prepare_rgb
        from core.layer_package import _strip_composite

        y, x = np.indices((1096, 320))
        geometry = (160.25, 543.5, 37.)
        radius = np.hypot(x-geometry[0], y-geometry[1])
        self.a = (.12 + np.maximum(1 - radius / 125, 0)**2).astype(np.float32)
        self.a[radius < 36] = np.nan
        self.rgb = np.stack((self.a, self.a * .95, self.a * .85), axis=-1)
        original = self.rgb.copy()
        original[(radius > 37) & (radius < 40)] = [1., .15, .12]
        self.p = dict(self.p, sx=geometry[0], sy=geometry[1], sr=geometry[2],
                      valid_mask=np.isfinite(self.a), statistics_mask=np.isfinite(self.a),
                      radial_profiles={'mgn': dict(enabled=True, points=[[1., .7], [3., .15]])})
        bg = dict(geometry=geometry, radius=3., grid=15,
                  points=sample_grid(self.a.shape, geometry, 3., 15))
        grade = dict(sky_temperature=-.46, sky_level=.79, corona_temperature=.22,
                     rgb_offsets=[.33, -.15, -.22, .15], rgb_protect_edge=True,
                     atmospheric_gradient=dict(strength=.3, angle=10))
        common = dict(display=dict(neutral_grade=grade), warmth_background=bg,
                      original_rgb=original, export_prominences=True, prominence_saturation=.4,
                      prominence_contrast=1.25, prominence_edge_softness=10.)
        inputs = [a.copy() for a in (self.a, self.rgb, original)]
        cases = dict(plain={}, strips={},
                     dark=dict(display=dict(neutral_grade=grade, dark_structure=dict(amount=.4, layers=3, iterations=2))),
                     post=dict(display=dict(neutral_grade=grade, nxt_post=dict(intensity=.4, colour=.2))),
                     tse=dict(calibrate_colour=True, white=None), correction=dict(color_correction=True))
        for mode, option in product(('native', 'full', 'first'), cases):
            options = common | cases[option]
            crop = None if mode == 'native' else ExportCrop(9, 20, 248, 1047, mode)
            before, after = mode + option + '_old', mode + option + '_new'
            with patch('core.export.compact_psb', return_value=False):
                expected = self.write(before, crop, 'psb', **options)
            memory = MemoryBudget(limit=1 << 30)
            prepare_layers = LayerEngine.prepare
            def after_filters(engine, worker, source, params, *, assembly=0):
                result = prepare_layers(engine, worker, source, params, assembly=assembly)
                if option == 'strips' and result:
                    extra = max(0, 223 * 124 - source.size // 10)
                    self.assertEqual(assembly, 68 * source.size + 256 * extra)
                    # The small fixture also needs the separate codec allowance.
                    memory.limit = memory.used + assembly + (16 << 20)
                return result
            with patch('core.export._prepare_rgb', wraps=_prepare_rgb) as prepare, \
                    patch.object(LayerEngine, 'prepare', after_filters), \
                    patch('core.layer_package._strip_composite', wraps=_strip_composite) as render, \
                    patch('core.nxt.IMAGE_MEMORY') as global_memory:
                result = self.write(after, crop, 'psb', layer_cache=LayerEngine(memory), **options)
            prepare.assert_called_once()
            self.assertEqual(render.called, option == 'strips')
            global_memory.reserve.assert_not_called()
            self.assertEqual(memory.reserved, 0)
            np.testing.assert_array_equal(result, expected)
            with tifffile.TiffFile(self.root / (before + '.tif')) as left, \
                    tifffile.TiffFile(self.root / (after + '.tif')) as right:
                self.assertEqual(json.loads(left.pages[0].description), json.loads(right.pages[0].description))
            with Image.open(self.root / (before + '_preview.jpg')) as left, \
                    Image.open(self.root / (after + '_preview.jpg')) as right:
                np.testing.assert_array_equal(np.asarray(left), np.asarray(right))
            for name in ('PROMINENCES.tif', 'PROMINENCES_MASK.tif'):
                planes = [tifffile.imread(self.root/(stem + '_prominences')/name)
                          for stem in (before, after)]
                self.assertTrue(planes[0].any())
                np.testing.assert_array_equal(*planes)
            docs = [PSDImage.open(self.root/(stem + '_PS_layers.psb')) for stem in (before, after)]
            self.assertEqual(sum(layer.has_mask() for layer in docs[1]), 4)
            for a, b in zip(*(doc.descendants() for doc in docs), strict=True):
                self.assertEqual((a.name, a.blend_mode, a.opacity, a.visible, a.bbox),
                                 (b.name, b.blend_mode, b.opacity, b.visible, b.bbox))
                if a.has_mask():
                    self.assertEqual(a.mask.bbox, b.mask.bbox)
                for left, right in zip(a._channels, b._channels, strict=True):
                    self.assertEqual(left.data, right.data)
            for current, saved in zip((self.a, self.rgb, original), inputs):
                np.testing.assert_array_equal(current, saved)

    def test_compact_snapshot_failures_discard_staging_and_release_claims(self):
        from core.cancellation import ProcessingCancelled
        from core.memory import MemoryBudget
        self.a = np.tile(self.a, (11, 1))
        self.rgb = np.tile(self.rgb, (11, 1, 1))
        self.p = dict(sx=64., sy=528., sr=10.)
        inputs = self.a.copy(), self.rgb.copy()
        memory = MemoryBudget(limit=100 << 20)
        cases = (
            ('core.presentation_edges.finish_presentation', dict(display=dict(dark_structure=dict(amount=.4, layers=2)))),
            ('core.layer_package.colour_layers', dict(display=dict(nxt_post=dict(intensity=.4, colour=.2)))),
            ('core.export._prepare_rgb', dict(calibrate_colour=True, white=None)),
            ('core.psb_export._write_merged_rgb', dict(color_correction=True)),
        )
        for (target, options), error in product(cases, (ProcessingCancelled, OSError)):
            with self.subTest(target=target, error=error), \
                    patch('core.nxt.invoke', side_effect=lambda image, *args: (image * .95, {})), \
                    patch(target, side_effect=error) as interrupted:
                with self.assertRaises(error):
                    self.write('failed', fmt='psb', layer_cache=LayerEngine(memory), **options)
                self.assertTrue(interrupted.called)
                self.assertEqual(memory.reserved, 0)
                self.assertFalse(memory.pins)
                self.assertEqual(list(self.root.iterdir()), [])
                for actual, saved in zip((self.a, self.rgb), inputs):
                    np.testing.assert_array_equal(actual, saved)

    def test_smooth_radial_mask_matches_native_coordinates_in_both_crop_modes(self):
        from scipy.interpolate import CubicHermiteSpline
        # Equal secants through the interior knot give a known slope of -0.2.
        points = [[1., 1.], [2., .8], [5., .2]]
        self.p['radial_profiles'] = dict(mgn=dict(enabled=True, points=points))
        y, x = np.indices(self.a.shape)
        r = np.hypot(x-self.p['sx'], y-self.p['sy']) / self.p['sr']
        fit = CubicHermiteSpline([1, 2, 5], [1., .8, .2], [0., -.2, 0.])
        expected = np.rint(65535*fit(np.clip(self.crop.cut(r), 1, 5))).astype(np.uint16)
        for mode in ('first', 'full'):
            with self.subTest(mode=mode):
                crop = ExportCrop(*self.crop.bounds, mode=mode)
                self.write(mode, crop, 'psb')
                doc = PSDImage.open(self.root/(mode+'_PS_layers.psb'))
                layer = next(layer for layer in doc if 'MGN' in layer.name)
                channel = next(ch for info, ch in zip(layer._record.channel_info, layer._channels)
                               if int(info.id) == -2)
                stored = channel.get_data(crop.width, crop.height, 16, 2)
                np.testing.assert_array_equal(np.frombuffer(stored, '>u2').reshape(expected.shape), expected)

    def test_lunar_transition_changes_alpha_only_and_keeps_editable_mask(self):
        self.p.update(limb=dict(mode='manual', axes=[63.4,47.5,13.,10.,32.]), mgn_str=100,
                      radial_profiles=dict(mgn=dict(enabled=True, points=[[1., .7], [5., .3]])))
        original = self.rgb.copy()
        original[44:49, 76:82] = [3., .15, .12]
        options = dict(original_rgb=original, export_prominences=True, prominence_edge_softness=2.)
        for mode in ('first', 'full'):
            crop = ExportCrop(*self.crop.bounds, mode=mode)
            self.p['limb_width_px'] = 0
            before = self.write(mode+'off', crop, **options)
            self.p['limb_width_px'] = 2.5
            after = self.write(mode+'on', crop, **options)
            self.assertTrue((before != after).any())
            np.testing.assert_array_equal(after, self.write(mode+'psb', crop, 'psb', **options))
            for name in ('PROMINENCES.tif', 'PROMINENCES_MASK.tif'):
                off, on = [tifffile.imread(self.root/(mode+s+'_prominences')/name) for s in ('off','on')]
                self.assertTrue(off.any())
                np.testing.assert_array_equal(off, on)
            def read(suffix):
                folder = self.root/(mode+suffix+'_PS_layers')
                return tifffile.imread(next(folder.glob('*MGN*Overlay.tif')))
            old, new = read('off'), read('on')
            np.testing.assert_array_equal(old[..., :3], new[..., :3])
            self.assertTrue((new[..., 3] < old[..., 3]).any())
            self.assertTrue((new[..., 3] <= old[..., 3]).all())
            doc = PSDImage.open(self.root/(mode+'psb_PS_layers.psb'))
            layer = next(layer for layer in doc if 'MGN' in layer.name)
            for info, channel in zip(layer._record.channel_info, layer._channels):
                if int(info.id) in (-1, -2):
                    stored = channel.get_data(crop.width, crop.height, 16, 2)
                    expected = new[..., 3] if int(info.id) == -1 else tifffile.imread(
                        next((self.root/(mode+'off_PS_layers')).glob('*RADIAL_MASK.tif')))
                    np.testing.assert_array_equal(np.frombuffer(stored, '>u2').reshape(expected.shape), expected)

    def test_contrast_in_both_crop_modes_changes_only_filter_pixels(self):
        from core.radial_profile import layer_mask, mask_rows
        points = [[1., .15], [2., .9], [4., .4]]
        self.p.update(nrgf_enabled=True, mgn_enabled=False, nrgf_opacity=40,
                      radial_profiles=dict(nrgf=dict(enabled=True, points=[[1., .7], [5., .3]])))
        weights = self.crop.cut(mask_rows(self.p, points, 128, 0, 96))/65535.
        mask = self.crop.cut(layer_mask(self.p, 'nrgf', self.a.shape))
        for mode in ('first', 'full'):
            crop = ExportCrop(*self.crop.bounds, mode=mode)
            self.p.pop('radial_contrast', None)
            old = self.write(mode+'old', crop)
            self.p['radial_contrast'] = dict(nrgf=dict(enabled=True, points=points))
            new = self.write(mode, crop)
            self.assertTrue(np.any(new != old))
            baseline = tifffile.imread(next((self.root/(mode+'old_PS_layers')).glob('*NRGF_Multiply.tif')))
            expected = np.rint((.5+weights*(baseline[..., 0]/65535.-.5))*65535).astype(np.uint16)
            pixels = tifffile.imread(next((self.root/(mode+'_PS_layers')).glob('*NRGF_Multiply.tif')))
            np.testing.assert_array_equal(pixels[..., 0], expected)
            np.testing.assert_array_equal(pixels[..., 3], baseline[..., 3])
            self.write(mode+'psb', crop, 'psb')
            doc = PSDImage.open(self.root/(mode+'psb_PS_layers.psb'))
            layer = next(layer for layer in doc if 'NRGF' in layer.name)
            for info, channel in zip(layer._record.channel_info, layer._channels, strict=True):
                raw = channel.get_data(crop.width, crop.height, 16, 2)
                plane = {-2:mask, -1:baseline[..., 3]}.get(int(info.id), expected)
                np.testing.assert_array_equal(np.frombuffer(raw, '>u2').reshape(mask.shape), plane)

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

    def test_crop_first_uses_more_default_sky_points_without_changing_original(self):
        from core.background import sample_grid
        crop = ExportCrop(9, 13, 91, 73, 'first')
        geometry = (64.25, 48.25, 10.)
        points = sample_grid(self.a.shape, geometry, 2, 5)
        source = dict(geometry=geometry, grid=5, radius=2, points=points)
        local = crop.export_background(source, self.a.shape, neutral_grade=True)
        self.assertEqual(local['grid'], 15)
        self.assertEqual(local['points'], sample_grid((73, 91), (55.25, 35.25, 10.), 2, 15))
        self.assertGreater(len(local['points']), len(points))
        self.assertEqual(source['grid'], 5)
        manual = crop.background(dict(source, points=[(20, 20)]), self.a.shape)
        self.assertEqual(manual['points'], [(11, 7)])
        self.assertEqual(manual['grid'], 5)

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
