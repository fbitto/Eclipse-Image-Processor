"""The faster PSB route writes the same document as layer-by-layer add_layer and the TIFF folder route."""
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
from xml.sax.saxutils import unescape
import zlib

import numpy as np
from psd_tools import PSDImage
from psd_tools.compression import compress
from psd_tools.constants import Compression

from core.cancellation import ProcessingCancelled
from core.filters import FilterWorker
from core.layer_export import export_layer_package
from core.layer_package import build_layer_package
from core.memory import MemoryBudget
from core.parallelism import filter_budget, filter_cpu_budget
from core.presentation import psb_presentation_settings
from core.prominences import prominence_settings, prominence_layer
from core.psb_export import (_append_layer, _compress_plane, _write_merged_rgb, _zip_prediction_matches, add_layer, encode_layers,
                             export_psb_layers, export_psb_package, new_document, verify_psb_package)


def _document_bytes(doc):
    stream = io.BytesIO()
    doc._record.write(stream)
    return stream.getvalue()


def _recipe(doc):
    from psd_tools.constants import Resource
    xmp = doc._record.image_resources[Resource.XMP_METADATA].data.decode('utf-8')
    return json.loads(unescape(re.search('<eip:recipe>(.*)</eip:recipe>', xmp, re.S).group(1)))


class PlaneCompressionTests(unittest.TestCase):
    def test_staged_plane_reads_and_compresses_only_the_requested_native_rows(self):
        from core.export_crop import ExportCrop
        from core.psb_stream import RowPlane

        source = np.arange(577 * 337, dtype=np.uint16).reshape(577, 337)[:, ::2]
        with tempfile.TemporaryDirectory() as tmp:
            plane = RowPlane.stage(tmp, source)
            np.testing.assert_array_equal(plane[4:2], source[4:2])
            np.testing.assert_array_equal(plane[-8:, :3][:], source[-8:, :3])
            with self.assertRaises(ValueError):
                plane[:, ::2]
            crop = ExportCrop(37, 19, 51, 451)
            for expected, stored in ((source, plane), (crop.cut(source), crop.cut(plane))):
                np.testing.assert_array_equal(stored[131:309], expected[131:309])
                self.assertEqual(_compress_plane(stored), _compress_plane(expected))
                self.assertTrue(_zip_prediction_matches(_compress_plane(expected), stored))
            next(Path(tmp).iterdir()).write_bytes(b'truncated')
            with self.assertRaisesRegex(ValueError, 'Truncated'):
                plane[:128]

    def test_large_disk_backed_planes_use_bounded_worker_scratch(self):
        from core.psb_export import _scratch_bytes, _workers
        plane = 10242 * 7169 * 2
        with filter_budget(10), patch('core.parallelism.physical_memory_bytes', return_value=24 << 30):
            self.assertEqual(_workers(_scratch_bytes(plane)), 5)
            self.assertEqual(_workers(_scratch_bytes(plane, spool=True)), 10)
            self.assertEqual(_workers(_scratch_bytes(plane, verify=True)), 10)
        with filter_budget(10), patch('core.parallelism.physical_memory_bytes', return_value=2 << 30):
            self.assertEqual(_workers(_scratch_bytes(plane, verify=True)), 4)

    def test_repeated_channels_read_once_and_reject_same_length_damage(self):
        from core.psb_export import _check_channel_group
        from core.psb_stream import DiskChannel, FileSlice
        plane = np.random.default_rng(42).integers(65536, size=(101, 79), dtype=np.uint16)
        encoded = _compress_plane(plane)
        starts = []

        class CountedSlice(FileSlice):
            def blocks(self, chunk):
                starts.append(self.start)
                yield from super().blocks(chunk)

        with tempfile.TemporaryDirectory() as tmp, patch('core.psb_export.VERIFY_INPUT_BYTES', 521), \
                patch('core.psb_export.VERIFY_BLOCK_BYTES', 2 * plane.strides[0]):
            path = Path(tmp)/'channels'
            path.write_bytes(encoded * 3)
            group = [(f'channel {i}', DiskChannel(Compression.ZIP_WITH_PREDICTION,
                      CountedSlice(path, i * len(encoded), len(encoded))), plane) for i in range(3)]
            with patch('core.psb_export._zip_prediction_matches', wraps=_zip_prediction_matches) as decode:
                _check_channel_group(group)
                self.assertEqual(decode.call_count, 1)
            self.assertEqual(starts, [0, len(encoded), 2 * len(encoded)])
            path.write_bytes(encoded * 2 + encoded[:-1] + bytes([encoded[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, 'channel 2'):
                _check_channel_group(group)

    def test_cancellation_releases_open_channel_before_cleanup(self):
        from core.psb_stream import FileSlice
        closed = []

        class Interrupted(FileSlice):
            def blocks(self, chunk):
                try:
                    yield _compress_plane(np.zeros((80, 90), np.uint16))
                finally:
                    closed.append(True)

        with patch('core.psb_export.VERIFY_BLOCK_BYTES', 180), \
                patch('core.psb_export.check_cancelled', side_effect=[None, ProcessingCancelled]):
            try:
                _zip_prediction_matches(Interrupted(None, 0, 100), np.zeros((80, 90), np.uint16))
            except ProcessingCancelled:
                self.assertEqual(closed, [True])
            else:
                self.fail('Expected cancellation during verification')

    def test_compressed_plane_is_psd_tools_zip_with_prediction(self):
        rng = np.random.default_rng(7)
        planes = [rng.integers(0, 65536, size, dtype=np.uint16) for size in ((1, 1), (1, 9), (9, 1), (37, 53))]
        planes += [np.zeros((5, 6), np.uint16), np.full((5, 6), 65535, np.uint16),
                   np.tile(np.array([0, 65535], np.uint16), (4, 5))]
        planes.append(rng.integers(0, 65536, (64, 40), dtype=np.uint16)[:, ::2])   # a strided view
        for plane in planes:
            h, w = plane.shape
            expected = compress(np.ascontiguousarray(plane).astype('>u2').tobytes(),
                                Compression.ZIP_WITH_PREDICTION, w, h, 16, 2)
            with self.subTest(shape=plane.shape):
                self.assertEqual(_compress_plane(plane), expected)
                self.assertTrue(_zip_prediction_matches(expected, plane))

    def test_prediction_with_partial_last_block_is_byte_identical(self):
        plane = np.random.default_rng(42).integers(65536, size=(213, 203), dtype=np.uint16)
        expected = _compress_plane(plane)
        with patch('core.psb_export.VERIFY_INPUT_BYTES', 7 * plane.strides[0]):
            self.assertEqual(_compress_plane(plane), expected)

    def test_short_long_corrupt_or_different_streams_do_not_match(self):
        plane = np.arange(48*31, dtype=np.uint16).reshape(48, 31)*37
        data = _compress_plane(plane)
        changed = plane.copy()
        changed[30, 7] += 1
        self.assertFalse(_zip_prediction_matches(data, changed))
        self.assertFalse(_zip_prediction_matches(data[:-6], plane))
        self.assertFalse(_zip_prediction_matches(data+b'extra', plane))
        self.assertFalse(_zip_prediction_matches(data[:10]+b'\x00'*8+data[18:], plane))
        longer = zlib.compress(np.zeros((49, 31), '>u2'))
        self.assertFalse(_zip_prediction_matches(longer, np.zeros((48, 31), np.uint16)))


class MergedRGBTests(unittest.TestCase):
    def test_strided_crop_is_planar_big_endian_with_partial_last_block(self):
        source = np.random.default_rng(42).integers(65536, size=(9, 23, 3), dtype=np.uint16)
        crop = source[1:8, 3:21:2]
        expected = np.ascontiguousarray(crop.transpose(2, 0, 1), dtype='>u2').tobytes()
        for limit in (1, 3 * crop.shape[1] * 2, 4096):
            stream = io.BytesIO()
            with self.subTest(limit=limit), patch('core.psb_export.VERIFY_INPUT_BYTES', limit):
                _write_merged_rgb(stream, crop)
                self.assertEqual(stream.getvalue(), expected)

    def test_merged_write_stops_between_row_blocks(self):
        stream = io.BytesIO()
        with patch('core.psb_export.VERIFY_INPUT_BYTES', 8), \
                patch('core.psb_export.check_cancelled', side_effect=[None, ProcessingCancelled]):
            with self.assertRaises(ProcessingCancelled):
                _write_merged_rgb(stream, np.zeros((5, 2, 3), np.uint16))
        self.assertEqual(stream.tell(), 8)

    def test_merged_write_rejects_short_write(self):
        class ShortWriter:
            def write(self, data):
                return len(data) - 1

        with self.assertRaisesRegex(OSError, 'Incomplete write'):
            _write_merged_rgb(ShortWriter(), np.zeros((1, 1, 3), np.uint16))


class ParallelEncodingTests(unittest.TestCase):
    def _specs(self):
        rng = np.random.default_rng(3)
        shape = (40, 56)
        grey = rng.integers(0, 65536, shape, dtype=np.uint16)
        alpha = rng.integers(0, 65536, shape, dtype=np.uint16)
        rgb = rng.integers(0, 65536, (*shape, 3), dtype=np.uint16)
        zeros = np.zeros(shape, np.uint16)
        return shape, [
            dict(name='00_BACKGROUND_Black', rgb=(zeros,)*3, alpha=None, mode='normal', opacity=1., visible=True),
            dict(name='grey', rgb=(grey,)*3, alpha=alpha, mode='overlay', opacity=.5, visible=True),
            dict(name='same grey, copied', rgb=(grey.copy(),)*3, alpha=alpha.copy(), mode='multiply',
                 opacity=0., visible=False),
            dict(name='colour', rgb=tuple(rgb[..., c] for c in range(3)), alpha=None, mode='color',
                 opacity=1., visible=True),
            dict(name='edge', rgb=(zeros,)*3, alpha=alpha, mode='normal', opacity=1., visible=True)]

    def test_document_is_identical_to_adding_layers_one_by_one_with_any_thread_count(self):
        from core.color_correction import _mask
        shape, specs = self._specs()
        mask = np.arange(np.prod(shape), dtype=np.uint16).reshape(shape)
        specs[1]['mask'] = mask
        specs[2]['mask'] = mask.copy()
        specs[3]['mask'] = specs[1]['alpha']
        reference = new_document(shape[1], shape[0])
        for spec in specs:
            layer = add_layer(reference, spec['name'], np.dstack(spec['rgb']), spec['alpha'],
                              mode=spec['mode'], opacity=spec['opacity'], visible=spec['visible'])
            if 'mask' in spec:
                _mask(layer, spec['mask'])
        expected = _document_bytes(reference)
        for workers in (1, 8):
            doc = new_document(shape[1], shape[0])
            with filter_budget(workers):
                encoded, counts = encode_layers(doc, specs)
            for spec, channels in zip(specs, encoded):
                _append_layer(doc, spec['name'], spec['mode'], spec['opacity'], spec['visible'], channels)
            with self.subTest(workers=workers):
                self.assertEqual(_document_bytes(doc), expected)
                self.assertEqual(counts['planes'], 23)
                # The three editable masks add only one distinct plane.
                self.assertEqual(counts['compressed'], 8)


class MemoryRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        yy, xx = np.mgrid[:64, :80]
        corona = np.exp(-np.hypot(xx-40, yy-32)/10)
        self.source = (1 + corona + .001*np.sin(xx)).astype(np.float32)
        self.source[30:35, 38:43] = np.nan
        self.rgb = np.stack([self.source*1.1, self.source, self.source*.8], axis=-1).astype(np.float32)
        self.params = dict(sx=40., sy=32., sr=8., tangential_enabled=True, tangential_str=25,
                           tangential_arc=10, tangential_gain=2., mgn_enabled=True, mgn_str=10, mgn_gam=32,
                           valid_mask=np.isfinite(self.source))
        self.display = psb_presentation_settings(self.source, self.params['valid_mask'], rgb=self.rgb,
                                                 params=self.params)

    def tearDown(self):
        self.tmp.cleanup()

    def test_spooled_channels_radial_masks_and_tiff_round_trip(self):
        points = [[1., 1.], [1.9841, .7452], [3.95, .342], [5.75, .2]]
        self.params['radial_profiles'] = {name:dict(enabled=True, points=points)
                                          for name in ('mgn', 'tangential')}
        self.params.update(nrgf_enabled=True, radial_contrast=dict(nrgf=dict(enabled=True, points=points)))
        folder, old, new, package, _ = self._both('corona radial · 日食')
        spooled = self.root/'spooled.psb'
        with patch.object(PSDImage, 'open', side_effect=AssertionError('full document read')):
            export_psb_layers(package, spooled, disk_backed=True)
        self._assert_same_psb(new, spooled)
        self._assert_same_psb(old, spooled)
        masked = [layer for layer in package.layers if layer.mask is not None]
        self.assertEqual(len(masked), 2)
        import tifffile
        for layer in masked:
            np.testing.assert_array_equal(tifffile.imread(folder/layer.record['mask_file']), layer.mask)
            self.assertEqual(layer.alpha[32, 40], 0)
            self.assertEqual(layer.mask[32, 40], 65535)
        self.assertFalse(list(self.root.glob('.psb-planes-*')))

    def test_spool_failure_removes_partial_output(self):
        package = build_layer_package(FilterWorker(), self.source, self.params, self.display,
                                      'eclipse.tif', rgb=self.rgb)
        with patch('core.psb_export._write_merged_rgb', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                export_psb_layers(package, self.root/'failed.psb', disk_backed=True)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_psb_worker_limit_and_separate_verify_reservation(self):
        from core.psb_export import _workspace
        package = build_layer_package(FilterWorker(), self.source, self.params, self.display,
                                      'eclipse.tif', rgb=self.rgb)
        memory = MemoryBudget(limit=100 * self.source.size)
        with filter_budget(10):
            with _workspace(memory, package, False):
                self.assertGreaterEqual(filter_cpu_budget(), 1)
                self.assertLess(filter_cpu_budget(), 10)
                self.assertLessEqual(memory.reserved, memory.limit)
            self.assertEqual(memory.reserved, 0)
            self.assertEqual(filter_cpu_budget(), 10)
            with _workspace(memory, package, False, written=32 * self.source.size):
                self.assertEqual(filter_cpu_budget(), 1)
        self.assertEqual(memory.reserved, 0)

    def test_verification_denied_removes_temporary_and_releases_budget(self):
        package = build_layer_package(FilterWorker(), self.source, self.params, self.display,
                                      'eclipse.tif', rgb=self.rgb)
        memory = MemoryBudget(limit=200 * self.source.size)
        from core.psb_export import _write_document
        def write_then_lose_headroom(*args):
            _write_document(*args)
            memory.limit = 1
        with patch('core.psb_export._write_document', side_effect=write_then_lose_headroom):
            with self.assertRaisesRegex(MemoryError, 'PSB verification'):
                export_psb_layers(package, self.root/'blocked.psb', memory=memory)
        self.assertEqual(memory.reserved, 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def _both(self, name, prominences=None, color_correction=False):
        folder = self.root/f'{name}_layers'
        export_layer_package(FilterWorker(), self.source, self.params, self.display, 'eclipse.tif', folder,
                             rgb=self.rgb, colour_report=dict(method='none'), prominences=prominences)
        old = self.root/f'{name}_folder.psb'
        export_psb_package(folder, old, color_correction=color_correction)
        package = build_layer_package(FilterWorker(), self.source, self.params, self.display, 'eclipse.tif',
                                      rgb=self.rgb, colour_report=dict(method='none'), prominences=prominences)
        new = self.root/f'{name}_memory.psb'
        report = export_psb_layers(package, new, color_correction=color_correction)
        return folder, old, new, package, report

    def _assert_same_psb(self, old, new):
        a, b = PSDImage.open(old), PSDImage.open(new)
        self.assertEqual(len(a), len(b))
        self.assertEqual(a._record.image_data.data, b._record.image_data.data)
        layers_a = [layer for layer in a.descendants()]
        layers_b = [layer for layer in b.descendants()]
        self.assertEqual(len(layers_a), len(layers_b))
        for x, y in zip(layers_a, layers_b):
            self.assertEqual((x.name, x.blend_mode, x.opacity, x.visible), (y.name, y.blend_mode, y.opacity, y.visible))
            self.assertEqual([int(i.id) for i in x._record.channel_info], [int(i.id) for i in y._record.channel_info])
            self.assertEqual([c.data for c in x._channels], [c.data for c in y._channels], x.name)
        ra, rb = _recipe(a), _recipe(b)
        for provenance in (ra, rb):
            provenance['recipe'].pop('layer_sha256', None)
            for row in provenance['recipe']['layers']:
                row.pop('sha256')
            # The generated sRGB profile carries its creation time (to the second), on both routes.
            if provenance.get('color_correction'):
                provenance['color_correction'].pop('profile_sha256')
        self.assertEqual(ra, rb)

    def test_memory_route_writes_the_folder_route_psb_without_layer_files(self):
        folder, old, new, package, report = self._both('plain')
        self._assert_same_psb(old, new)
        self.assertEqual(len(report['layers']), len(package.layers))
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         sorted(['plain_layers', 'plain_folder.psb', 'plain_memory.psb']))
        recipe = _recipe(PSDImage.open(new))['recipe']
        self.assertIn('computed in memory', recipe['layer_sha256'])
        self.assertTrue(all(re.fullmatch('[0-9a-f]{64}', row['sha256']) for row in recipe['layers']))
        for row, layer in zip(json.loads((folder/'recipe.json').read_text())['layers'], package.layers):
            self.assertEqual(row['file'], layer.record['file'])

    def test_prominence_mask_and_color_correction_match_the_folder_route(self):
        p = dict(self.params)
        settings = prominence_settings(self.rgb, p, -2.)
        image, mask = prominence_layer(self.rgb, p, settings)
        _, old, new, package, report = self._both('corrected', (image, mask, settings), color_correction=True)
        self._assert_same_psb(old, new)
        spooled = self.root/'correction-spooled.psb'
        export_psb_layers(package, spooled, color_correction=True, disk_backed=True)
        self._assert_same_psb(new, spooled)
        self.assertIsNotNone(report['color_correction'])
        self.assertIsNotNone(package.layers[-1].mask)

    def test_verification_rejects_a_changed_channel(self):
        _, _, new, package, _ = self._both('checked')
        doc = PSDImage.open(new)
        layer = doc[2]
        changed = package.layers[1].rgb[0].copy()
        changed[5, 5] ^= 1
        layer._channels[1].data = _compress_plane(changed)
        layer._record.channel_info[1].length = len(layer._channels[1].data)+2
        damaged = self.root/'damaged.psb'
        with damaged.open('wb') as stream:
            doc._record.write(stream)
        with self.assertRaisesRegex(ValueError, 'PSB pixel mismatch'):
            verify_psb_package(damaged, package)

    def test_raw_composite_matches_reference_and_rejects_damaged_tail(self):
        _, _, new, package, _ = self._both('merged')
        image = PSDImage.open(new)._record.image_data
        self.assertEqual(image.compression, Compression.RAW)
        self.assertEqual(image.data, np.ascontiguousarray(package.combined.transpose(2, 0, 1),
                                                         dtype='>u2').tobytes())
        data = new.read_bytes()
        damaged = self.root/'damaged.psb'
        for tail in (data[:-1], data + b'x'):
            damaged.write_bytes(tail)
            with self.assertRaisesRegex(ValueError, 'merged RGB length'):
                verify_psb_package(damaged, package)
        damaged.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        with patch('core.psb_export.VERIFY_INPUT_BYTES', 1024):
            with self.assertRaisesRegex(ValueError, 'merged channel mismatch: 2'):
                verify_psb_package(damaged, package)


if __name__ == '__main__':
    unittest.main()
