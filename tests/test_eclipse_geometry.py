"""Synthetic geometry and verified stack metadata, independent of user files."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zlib

import numpy as np
from PySide6.QtWidgets import QApplication
import tifffile

from core.eclipse_geometry import (coronahdr_context, fit_gap, limb_fraction, lunar_support,
                                   scaled_boundary, signed_distance)
from core.layer_engine import LayerEngine
from core.filters import larson_sekanina_residual
from core.prominences import prominence_layer, prominence_settings
from core.statistics_support import statistics_support
from gui.background_tasks import load_source
from gui.limb_controls import LimbControls


def fixture():
    y, x = np.ogrid[:211, :317]
    p = dict(sx=155, sy=106, sr=62, limb=dict(mode='contour', axes=[144, 99, 60, 49, 37]))
    r = limb_fraction(x-144, y-99, p)
    image = np.where(r > 1., 1 + .1*np.cos(x/5.), np.nan).astype(np.float32)
    image[:4, :] = np.nan
    image[13, 14] = np.inf
    return image, p


class EclipseGeometryTests(unittest.TestCase):
    def test_open_portable_coronahdr_json_resolves_verified_master(self):
        from core.project_settings import read_settings
        image, _ = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'demo_EIP_aesthetic.tiff'
            sidecar = Path(tmp)/'demo_EIP_settings.json'
            tifffile.imwrite(path, image)
            packed = np.packbits(np.isfinite(image)).tobytes()
            context = dict(coverage_bits=base64.b64encode(zlib.compress(packed)).decode(),
                           coverage_shape=list(image.shape), sun=[155, 106, 62], moon=[144, 99, 60])
            record = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), context=context)

            def save(name):
                sidecar.write_text(json.dumps(dict(format='coronahdr-eip', version=1,
                                                   filter_data={name: record})))

            save(path.name)
            source, controls = read_settings(sidecar, allow_companion=True)
            self.assertIsNone(controls)
            result = load_source(str(source), None, None)
            self.assertEqual(result['source_path'], str(path))
            self.assertEqual(result['circle'], context['sun'])
            np.testing.assert_array_equal(result['coverage'], np.isfinite(image))
            save('../' + path.name)
            with self.assertRaisesRegex(ValueError, 'names must match'):
                load_source(str(sidecar), None, None)
            record['sha256'] = '0'*64
            save(path.name)
            with self.assertRaisesRegex(ValueError, 'checksum'):
                load_source(str(sidecar), None, None)
            path.unlink()
            with self.assertRaisesRegex(FileNotFoundError, path.name):
                load_source(str(sidecar), None, None)

    def test_rotated_gap_is_independent_of_solar_disk(self):
        image, p = fixture()
        fit, contour = fit_gap(image)
        self.assertGreater(len(contour), 200)
        np.testing.assert_allclose(fit['ellipse'], p['limb']['axes'], atol=.8)
        self.assertLess(fit['ellipse_rms'], .5)
        self.assertGreater(fit['circle_rms'], 3.)
        observed = np.isfinite(image)
        engine = LayerEngine()
        _, target, stats = engine._observations(image, dict(p, statistics_exclude_lunar=True))
        np.testing.assert_array_equal(target, observed)
        np.testing.assert_array_equal(stats, observed)
        self.assertTrue(target[105, 207])
        changed = dict(p, limb=dict(mode='circle', axes=[144, 99, 66, 66, 0]))
        _, smaller, _ = engine._observations(image, changed)
        self.assertFalse(smaller[105, 207])
        self.assertTrue(target[105, 207])
        self.assertFalse(smaller[13, 14])

    def test_edge_gaps_and_non_lunar_shapes_are_rejected(self):
        image = np.ones((120, 160))
        image[20:40, :30] = np.nan
        image[60:91, 40:70] = np.nan
        image[30, 50] = np.nan
        self.assertEqual(fit_gap(image), ({}, None))

    def test_guard_does_not_change_targets_or_expand_dead_pixels(self):
        image, p = fixture()
        valid = np.isfinite(image)
        p.update(statistics_exclude_lunar=True, statistics_guard_px=3.)
        stats = statistics_support(image, p, valid)
        self.assertTrue(stats[13, 15])
        self.assertLess(stats.sum(), valid.sum())
        np.testing.assert_array_equal(lunar_support(valid, p), valid)
        d = signed_distance(~valid)
        self.assertLess(d[99, 144], -40)
        self.assertEqual(d[13, 14], 0)
        self.assertEqual(d[13, 15], 1)

    def test_manual_ellipse_and_preview_pixel_centres(self):
        image, p = fixture()
        p['limb'].update(mode='manual', axes=[144, 99, 60, 49, 90])
        m = lunar_support(np.ones_like(image, bool), p)
        self.assertFalse(m[155, 144])
        self.assertTrue(m[99, 200])
        preview = scaled_boundary(p['limb'], (200, 320), (100, 160))
        np.testing.assert_allclose(preview['axes'], [71.75, 49.25, 30, 24.5, 90])
        self.assertEqual(p['limb']['axes'][0], 144)

    def test_original_rgb_recovered_even_under_a_filter_circle(self):
        rgb = np.ones((96, 96, 3), np.float32)
        rgb[50, 69] = [9, 1, 1]
        rgb[50, 70] = np.nan
        p = dict(sx=1, sy=1, sr=5, limb=dict(mode='circle', axes=[50, 50, 20, 20, 0]))
        self.assertFalse(lunar_support(np.isfinite(rgb[..., 0]), p)[50, 69])
        _, alpha = prominence_layer(rgb, p, prominence_settings(rgb, p))
        self.assertGreater(alpha[50, 69], 0)
        self.assertEqual(alpha[50, 70], 0)

    def test_larson_uses_both_rotated_footprints_inside_solar_radius(self):
        image = np.ones((41, 41), np.float32)
        image[20, 25] = 4
        m = np.ones(image.shape, bool)
        def run():
            return larson_sekanina_residual(image, 20, 20, 10, angular_increment=90,
                                             valid=m, independent_limb=True)[20, 25]
        self.assertEqual(run(), 6.)
        for y in (15, 25):
            m[y, 20] = False
            self.assertEqual(run(), 0.)
            m[y, 20] = True

    def test_nrgf_default_uses_lunar_support_for_statistics_and_alpha(self):
        image, params = fixture()
        params.update(nrgf_enabled=True, nrgf_partial_annuli='ael_161')
        engine = LayerEngine()
        default = engine.layer(None, image, params, 'nrgf')
        explicit = engine.layer(None, image, dict(params, nrgf_rad=0), 'nrgf')
        for key in ('image', 'alpha'):
            np.testing.assert_array_equal(default[key], explicit[key])
        self.assertEqual(default['mapping']['inner_radius'], 0)
        self.assertGreater(default['alpha'][105, 207], 0)
        self.assertFalse(default['alpha'][~np.isfinite(image)].any())
        solar = engine.layer(None, image, dict(params, nrgf_rad=10), 'nrgf')
        self.assertEqual(solar['alpha'][105, 207], 0)
        self.assertEqual(solar['mapping']['inner_radius'], 1)

    def test_radial_lower_limit_does_not_replace_lunar_boundary(self):
        image, params = fixture()
        params.update(nrgf_enabled=True, nrgf_rad=8, nrgf_min_count=8,
                      nrgf_partial_annuli='ael_161', statistics_exclude_lunar=True)
        engine = LayerEngine()
        first = engine.layer(None, image, params, 'nrgf')
        self.assertGreater(first['alpha'][105, 207], 0)
        self.assertEqual(first['alpha'][99, 95], 0)
        changed = dict(params, nrgf_rad=10)
        self.assertEqual(engine.layer(None, image, changed, 'nrgf')['alpha'][105, 207], 0)
        clipped = dict(params, limb=dict(mode='manual', axes=[144, 99, 70, 60, 0]))
        self.assertEqual(engine.layer(None, image, clipped, 'nrgf')['alpha'][105, 207], 0)
        self.assertGreater(first['alpha'][105, 207], 0)

    def test_guard_and_ellipse_scale_from_native_not_preview(self):
        from core.pipeline import prepare_parameters
        from gui.limb_controls import LimbControls
        app = QApplication.instance() or QApplication([])
        image, _ = fixture()
        from core.eclipse_geometry import measure
        panel = LimbControls()
        panel.install(*measure(image, 'local.tiff', (155, 106, 62)))
        for shape in ((106, 159), image.shape):
            scale = np.sqrt(np.prod(shape)/image.size)
            p = prepare_parameters(dict(sx=155, sy=106, sr=62, statistics_guard_px=4),
                                   image.shape, (80, 120), shape)
            panel.add_parameters(p, shape)
            self.assertAlmostEqual(p['limb']['axes'][2], panel.boundary()['axes'][2]*scale)
            self.assertAlmostEqual(p['statistics_guard_px'], 4*scale)
            self.assertAlmostEqual(p['sr'], 62*scale)
        panel.close()
        app.processEvents()

    def test_lunar_edits_preserve_solar_grid_and_overlay_edits_only_repaint(self):
        from gui.app import EclipseProcessorApp
        from gui_wait import close_window
        from core.eclipse_geometry import measure
        app = QApplication.instance() or QApplication([])
        window = EclipseProcessorApp()
        try:
            image, _ = fixture()
            window.auto_calculate = False
            window.full_raw_image = window.raw_image = window.preview_image = image
            window.limb.install(*measure(image, 'local.tiff', (155, 106, 62)))
            self.assertFalse(window.limb.protect.isChecked())
            window.limb.protect.setChecked(True)
            state = window.limb.snapshot()
            window.limb.protect.setChecked(False)
            window.limb.restore(state)
            self.assertTrue(window.limb.inspect.isEnabled())
            window.combo_input_state.setCurrentIndex(window.combo_input_state.findData('nonlinear'))
            self.assertFalse(window.limb.protect.isChecked())
            self.assertFalse(window.limb.protect.isEnabled())
            window.background.base = image
            window.chk_background.blockSignals(True)
            window.chk_background.setChecked(True)
            window.chk_background.blockSignals(False)
            grid = [(32, 32), (87, 195)]
            window.background.points = grid.copy()
            revision = window._preview_revision
            window.limb.overlays['Moon'].toggle()
            self.assertEqual(window._preview_revision, revision)
            window.limb.mode.setCurrentIndex(window.limb.mode.findData('manual'))
            window.limb.fields[0].setValue(147.)
            self.assertGreater(window._preview_revision, revision)
            self.assertEqual(window.background.points, grid)
            window.presentation_timer.stop()
            window.background.base = None
        finally:
            close_window(window)

    def test_moving_limb_retains_source_and_changes_only_statistics(self):
        image, _ = fixture()
        swept = np.zeros_like(image, bool)
        swept[105, [80, 207]] = True
        def encode(a):
            return base64.b64encode(zlib.compress(np.packbits(a).tobytes())).decode()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'limb_scientific.tiff'
            tifffile.imwrite(path, image)
            limb = dict(version=1, swept_bits=encode(swept), swept_pixels=2)
            context = dict(coverage_shape=list(image.shape), coverage_bits=encode(~np.zeros_like(swept)),
                           moon=[144, 99, 60], sun=[155, 106, 62], margin=9., limb=limb)
            record = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), context=context)
            sidecar = Path(tmp)/'limb_settings.json'
            sidecar.write_text(json.dumps(dict(filter_data={path.name: record})))
            data = load_source(str(path), None, lambda _: (130, 102, 55))
            self.assertEqual(data['model']['metadata']['swept_pixels'], 2)
            np.testing.assert_array_equal(data['coverage'], ~swept)
            np.testing.assert_array_equal(data['full'][swept], image[swept])
            limb['swept_bits'] = 'broken'
            sidecar.write_text(json.dumps(dict(filter_data={path.name: record})))
            info, coverage = coronahdr_context(path, image.shape)
            self.assertIn('warning', info)
            self.assertIsNone(coverage)
            self.assertEqual(info['moon'], context['moon'])

    def test_verified_sidecar_and_optional_conservative_exclusion(self):
        app = QApplication.instance() or QApplication([])
        image, _ = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'scene_aesthetic.tiff'
            tifffile.imwrite(path, image)
            sidecar = Path(tmp)/'scene_settings.json'
            coverage = np.ones_like(image, bool)
            coverage[105, 207] = False
            packed = np.packbits(coverage).tobytes()
            context = dict(coverage_bits=base64.b64encode(zlib.compress(packed)).decode(),
                           coverage_shape=list(image.shape), sun=[155, 106, 62],
                           moon=[144, 99, 60], margin=9.)
            record = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), context=context)
            def save():
                sidecar.write_text(json.dumps(dict(settings=dict(lunar_margin=-2), filter_data={path.name: record})))
            save()
            data = load_source(str(path), None, lambda _: (130, 102, 55))
            self.assertEqual(data['circle'], context['sun'])
            panel = LimbControls()
            panel.install(data['model'], data['contour'], data['coverage'])
            p = dict(sx=155, sy=106, sr=62)
            panel.add_parameters(p, image.shape)
            self.assertEqual(p['limb']['mode'], 'contour')
            self.assertEqual(p['geometry_native']['metadata']['stacking_margin'], -2)
            self.assertTrue(np.isfinite(data['full'][105, 207]))
            self.assertFalse(p['statistics_mask'][105, 207])
            panel.mode.setCurrentIndex(panel.mode.findData('conservative'))
            self.assertEqual(panel.boundary()['axes'][2], 69.)
            panel.mode.setCurrentIndex(panel.mode.findData('manual'))
            panel.fields[0].setValue(140.25)
            saved = json.loads(json.dumps(panel.snapshot()))
            panel.install(data['model'], data['contour'], data['coverage'], saved)
            self.assertEqual(panel.boundary()['axes'][0], 140.25)
            panel.close()
            app.processEvents()
            for field, value in [('coverage_shape', [1, 1]), ('coverage_bits', 'broken')]:
                original = context[field]
                context[field] = value
                save()
                self.assertIn('warning', coronahdr_context(path, image.shape)[0])
                context[field] = original
            record['sha256'] = '0'*64
            save()
            self.assertIn('checksum', coronahdr_context(path, image.shape)[0]['warning'])
