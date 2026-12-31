"""Portable masks, native statistics and verified optional job weights."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
import weakref
import zlib

from astropy.io import fits
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from core.cancellation import ProcessingCancelled
from core.coverage_inspector import inspect, read_history, read_weights
from core.layer_engine import LayerEngine
from core.memory import IMAGE_MEMORY
from core.source_crop import SourceCrop
from gui.background_tasks import decode_source, prepare_source
from gui_wait import check_inspector_tooltips, close_window


def pack(values):
    return base64.b64encode(zlib.compress(np.packbits(values).tobytes())).decode()


class CoverageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        path = self.root/'example_EIP_aesthetic.fits'
        self.sidecar = path.with_name('example_EIP_settings.json')
        y, x = np.ogrid[:95, :113]
        image = np.where(np.hypot((x-55)/20, (y-47)/17) <= 1, np.nan, 1.).astype('f4')
        image[47, 79] = -1
        fits.writeto(path, image)
        self.coverage = np.ones(image.shape, bool)
        self.coverage[:3] = False
        swept = np.zeros_like(self.coverage)
        swept[47, [5, 76, 77, 78, 110]] = True
        self.weights = np.ones((3, *image.shape), 'f4')
        self.weights[:, ~np.isfinite(image)] = 0
        self.weights[:, swept] = [[0, 0, 1, 4, 1], [1, 3, 1, 1, 0], [1, 0, 0, 1, 0]]
        self.frames = [dict(index=i, exposure_s=t, used_bits=pack(w[swept] > 0))
                       for i, t, w in zip((2, 0, 1), (.1, .1, 1.), self.weights)]
        self.limb = dict(version=1, frames=self.frames, swept_bits=pack(swept),
                         swept_pixels=5, single_pixels=2, track=[[0, 52, 48, 21], [2, 55, 47, 19]])
        self.context = dict(moon=[55, 47, 20], sun=[54, 46, 24],
                            coverage_bits=pack(self.coverage), coverage_shape=list(image.shape), limb=self.limb)
        self.record = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), context=self.context)
        self.saved = dict(format='coronahdr-eip', version=1, filter_data={path.name: self.record})
        self.save()
        self.original = decode_source(str(path))
        self.crop = SourceCrop(10, 4, 80, 84, 113, 95)
        self.source, _, mask = self.original.inputs(self.crop)
        self.params = dict(sx=44, sy=42, sr=24, limb=dict(mode='contour', axes=[45, 43, 20, 17, 0]),
                           statistics_mask=mask, fnrgf_rad=10, fnrgf_rmax=30, nrgf_rad=0,
                           rhef_rad=10, rhef_mode='continuous', wow_mode='ael_bilateral')

    def save(self):
        self.sidecar.write_text(json.dumps(self.saved))

    def test_motion_crop_duplicates_and_missing_tracks(self):
        h = read_history(self.original, self.crop)
        self.assertEqual(h.track, {0: [42, 44, 21], 2: [45, 43, 19]})
        np.testing.assert_array_equal(h.counts, [1, 2, 3])
        np.testing.assert_array_equal(h.diversity, [1, 1, 2])
        self.assertEqual(h.contributors(43, 66), [0])
        self.assertEqual(h.contributors(43, 68), [2, 0, 1])
        self.assertIsNone(h.contributors(43, 69))
        self.assertTrue(h.coverage[43, 66])
        self.assertFalse(self.params['statistics_mask'][43, 66])

    def test_saturation_is_optional_cropped_and_checked_against_observations(self):
        self.assertIsNone(read_history(self.original, self.crop).unresolved)
        flags = np.zeros_like(self.coverage)
        flags[47, 55] = True
        self.limb['unresolved_saturation_bits'] = pack(flags)
        self.save()
        h = read_history(self.original, self.crop)
        np.testing.assert_array_equal(h.unresolved, self.crop.rect.cut(flags))
        flags[0, 0] = True
        for invalid in (pack(flags), 'bad!'):
            self.limb['unresolved_saturation_bits'] = invalid
            self.save()
            h = read_history(self.original, self.crop)
            self.assertIsNone(h.unresolved)
            self.assertIn('ignored', h.warning)
            np.testing.assert_array_equal(h.counts, [1, 2, 3])

    def test_absence_does_not_invent_zero_contributions(self):
        self.frames[2]['exposure_s'] = None
        self.save()
        h = read_history(self.original, self.crop)
        self.assertEqual(h.diversity[h.position(43, 68)], 1)
        del self.frames[1]['used_bits']
        self.save()
        h = read_history(self.original, self.crop)
        self.assertIsNone(h.counts)
        self.assertIsNone(h.contributors(43, 68))
        self.assertEqual(h.swept.sum(), 3)
        del self.context['limb']
        self.save()
        older = decode_source(self.original.path)
        h = read_history(older, older.canvas)
        self.assertIsNone(h.swept)
        np.testing.assert_array_equal(h.coverage, self.coverage)

    def test_reject_inconsistent_masks_tracks_and_associations(self):
        for obj, key, invalid in [(self.frames[0], 'used_bits', pack(np.ones(9, bool))),
                                  (self.limb, 'single_pixels', 0), (self.frames[0], 'index', 1),
                                  (self.limb, 'track', [[9, 0, 0, 2]]),
                                  (self.limb, 'track', [[0, 0, 0, float('nan')]]),
                                  (self.context, 'coverage_bits', pack(~self.coverage)),
                                  (self.record, 'sha256', '0'*64)]:
            with self.subTest(key=key):
                before, obj[key] = obj[key], invalid
                self.save()
                with self.assertRaises(ValueError):
                    read_history(self.original, self.crop)
                obj[key] = before

    def test_support_uses_native_masks_and_never_computes_a_layer(self):
        missing = dict(self.params, statistics_mask=np.zeros(self.crop.shape, bool))
        invalid = inspect(self.original, self.crop, self.source, missing, None, Event())
        self.assertIsNone(invalid.stats)
        self.assertEqual(invalid.history.counts[2], 3)
        engine = LayerEngine()
        self.params.update(nrgf_enabled=True)
        data = inspect(self.original, self.crop, self.source, self.params, engine, Event())
        self.assertEqual(len(engine.sources), 0)
        self.assertFalse(data.alpha)
        region = np.s_[43:44, 66:70]
        for name, variant, samples, targets in [
                ('nrgf', None, [0,0,0,1], [1,1,1,1]),
                ('fnrgf', None, [0,0,0,1], [0,0,1,1]),
                ('rhef', None, [0,0,0,0], [0,0,1,0]),
                ('wow', None, [0,0,0,0], [0,0,0,0]),
                ('achf','adaptive', [0,0,0,1], [1,1,1,1]),
                ('achf','ael_iso_01', [0,0,0,0], [0,0,0,0])]:
            stats, output = data.support((name, variant), region)
            np.testing.assert_array_equal(stats[0], samples)
            np.testing.assert_array_equal(output[0], targets)
        data.params['statistics_separate_ael'] = True
        np.testing.assert_array_equal(data.support(('wow', None), region)[1][0], [1,1,1,0])
        params = dict(self.params, valid_mask=np.isfinite(self.source))
        layer = engine.layer(None, self.source, params, 'nrgf')
        cached = inspect(self.original, self.crop, self.source, self.params, engine, Event())
        self.assertIs(cached.alpha['nrgf', None], layer['alpha'])
        self.params['nrgf_rad'] = 11
        changed = inspect(self.original, self.crop, self.source, self.params, engine, Event())
        self.assertFalse(changed.alpha)

    def write_job(self):
        root = self.root
        (root/'master.fits').write_bytes(Path(self.original.path).read_bytes())
        report = dict(accepted_indices=[2, 0, 1], inputs=[dict(metadata=dict(exposure_s=f['exposure_s']))
                        for f in sorted(self.frames, key=lambda f: f['index'])])
        (root/'report.json').write_text(json.dumps(report))
        for i, a in enumerate(self.weights):
            folder = root/f'frame_{i:03d}'
            folder.mkdir()
            fits.writeto(folder/'weight.fits', a)
        fits.writeto(root/'weight.fits', self.weights.sum(axis=0))
        fits.writeto(root/'contributions.fits', (self.weights > 0).sum(axis=0).astype('u1'))
        return report

    def test_short_share_includes_threshold_and_requires_known_shutters(self):
        for frame, exposure in zip(self.frames, (.004, .00401, .001)):
            frame['exposure_s'] = exposure
        self.save()
        report = self.write_job()
        history = read_history(self.original, self.crop)
        args = self.root, self.original, self.crop, history, Event()
        result = read_weights(*args)
        np.testing.assert_allclose(result.short_share[43, 66:70], [0, .5, 5/6, 2/3])
        self.assertEqual(result.short_share[43, 45], 0)
        history.frames[0] = (2, None, None)
        report['inputs'][2]['metadata']['exposure_s'] = None
        (self.root/'report.json').write_text(json.dumps(report))
        self.assertIsNone(read_weights(*args).short_share)

    def test_verified_job_maps_and_failure_cleanup(self):
        root = self.root
        report = self.write_job()
        history = read_history(self.original, self.crop)
        args = root, self.original, self.crop, history, Event()
        result = read_weights(*args)
        np.testing.assert_array_equal(result.counts[43, 66:70], [1,2,3,3])
        np.testing.assert_array_equal(result.diversity[43, 66:70], [1,1,2,2])
        np.testing.assert_allclose(result.effective[43, 66:70], [1,2,2,3])
        np.testing.assert_allclose(result.largest[43, 66:70], [1,.5,2/3,1/3])
        self.assertEqual(result.total[43, 45], 0)
        report['accepted_indices'].reverse()
        (root/'report.json').write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'order'):
            read_weights(*args)
        report['accepted_indices'].reverse()
        (root/'report.json').write_text(json.dumps(report))
        self.weights[0, 47, 76] = 1
        fits.writeto(root/'frame_000'/'weight.fits', self.weights[0], overwrite=True)
        with self.assertRaisesRegex(ValueError, 'swept'):
            read_weights(*args)
        (root/'master.fits').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'match'):
            read_weights(*args)
        args[-1].set()
        with self.assertRaises(ProcessingCancelled):
            read_weights(*args)
        self.assertEqual(IMAGE_MEMORY.reserved, 0)

    def test_dialog_is_read_only_and_close_waits_for_worker(self):
        from gui.app import EclipseProcessorApp
        app = QApplication.instance() or QApplication([])
        window = EclipseProcessorApp()
        try:
            window.auto_calculate = False
            loaded = prepare_source(self.original, self.crop, None, None)
            window.full_raw_image = window.raw_image = window.preview_image = self.source
            window.original, window.source_crop = self.original, self.crop
            window.limb.install(loaded['model'], loaded['contour'], loaded['coverage'])
            for k, v in zip('xyr', loaded['circle']):
                getattr(window, 'txt_'+k).setText(str(v))
            before = window.limb.snapshot()
            revision = window._preview_revision
            pixels = self.source.copy()
            flags = np.zeros_like(self.coverage)
            flags[47, 55] = True
            self.limb['unresolved_saturation_bits'] = pack(flags)
            self.save()
            window.limb.inspect_coverage.click()
            dialog = window._coverage_dialog
            self.assertTrue(dialog.thread.wait(5000))
            QTest.qWait(20)
            self.assertIsNotNone(dialog.data, dialog.status.text())
            check_inspector_tooltips(self, dialog)
            for i in range(dialog.mode.count()):
                dialog.mode.setCurrentIndex(i)
                dialog.grab()
            dialog.mode.setCurrentIndex(dialog.mode.findData('unresolved'))
            dialog.probe(45, 43)
            self.assertIn('unresolved saturation', dialog.readout.text())
            colours = dialog.colours(np.s_[43:44, 44:46])
            np.testing.assert_array_equal(colours[0], [[0, 0, 0], [238, 166, 70]])
            dialog.mode.setCurrentIndex(dialog.mode.findData('frame'))
            colours = dialog.colours(np.s_[43:44:1, 66:69:1])
            np.testing.assert_array_equal(colours[0, 0], [174, 87, 50])
            np.testing.assert_array_equal(colours[0, 1], [35, 155, 151])
            dialog.frame.setCurrentIndex(1)
            dialog.layer.setCurrentIndex(1)
            dialog.probe(66, 43)
            self.assertIn('Original · 76, 47', dialog.readout.text())
            self.assertIn('Selected exposure contributed', dialog.readout.text())
            self.write_job()
            dialog.start_job(read_weights, self.root, self.original, self.crop, dialog.data.history)
            self.assertTrue(dialog.thread.wait(5000))
            QTest.qWait(20)
            dialog.mode.setCurrentIndex(dialog.mode.findData('short_share'))
            dialog.probe(66, 43)
            self.assertIn('Weight at ≤4 ms 0.0%', dialog.readout.text())
            from gui.coverage_inspector import RAMP
            np.testing.assert_array_equal(dialog.colours(np.s_[43:44, 66:67])[0, 0], RAMP[0])
            np.testing.assert_array_equal(dialog.colours(np.s_[43:44, 45:46])[0, 0], 0)
            released = weakref.ref(dialog.data.history.counts)
            dialog.reject()
            QTest.qWait(20)
            self.assertIsNone(released())
            self.assertIsNone(window._coverage_dialog)
            self.assertEqual(window.limb.snapshot(), before)
            self.assertEqual(window._preview_revision, revision)
            np.testing.assert_array_equal(self.source, pixels)
            window.limb.inspect_coverage.click()
            window.close()
            deadline = time.monotonic()+5
            while window._coverage_dialog is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(.005)
            self.assertIsNone(window._coverage_dialog)
        finally:
            close_window(window)
