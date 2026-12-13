"""Numerical and workspace checks for CPU delivery C."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy.ndimage import map_coordinates
import tifffile

from core.filters import FilterWorker
from core.layer_engine import LayerEngine
from core.layer_package import _write_layer_tiff, export_layered_package
from core.parallelism import filter_budget
from core.tangential import tangential_detail


class SignedTangentialTests(unittest.TestCase):
    def test_float64_seam_reference_and_masked_limb(self):
        y, x = np.indices((257, 257), dtype=float) - 128
        radius = np.hypot(x, y)
        valid = radius >= 30
        image = 1. + 1.e-8 * np.cos(13 * np.arctan2(y, x))
        image[~valid] = np.nan
        # The positive x axis has angle zero. At an integer radius the
        # Cartesian target is exactly the first polar sample of its ring.
        count = 4 * int(np.ceil(2*np.pi*radius.max()/4))
        sigma = 6 * count / 360
        half = int(3*sigma + .5)
        offsets = np.arange(-half, half+1)
        weights = np.exp(-.5 * (offsets/sigma)**2)
        weights /= weights.sum()
        theta = offsets * 2*np.pi/count
        detail = tangential_detail(image, 128, 128, 30, arc_sigma_deg=6, gain=2.,
                                   fade_px=8, detail_only=True)
        self.assertTrue(np.isnan(detail[~valid]).all())
        self.assertEqual(detail[128, 158], 0.)
        for r, fade in ((34, .5), (80, 1.)):
            samples = map_coordinates(image, [128+r*np.sin(theta), 128+r*np.cos(theta)],
                                      order=1, prefilter=False)
            expected = 2*fade*(image[128, 128+r] - weights @ samples)
            self.assertGreater(abs(expected), 1.e-9)
            self.assertAlmostEqual(detail[128, 128+r], expected, delta=5.e-15)
        reconstructed = tangential_detail(image, 128, 128, 30, arc_sigma_deg=6, gain=2.)
        self.assertEqual(reconstructed[128, 208], 1.)
        np.testing.assert_allclose(detail[127, 160:245], detail[129, 160:245], atol=5e-15)

    def test_uniform_fields_are_neutral_in_both_display_modes(self):
        source = np.full((128, 128), .3, np.float32)
        source[24:30, 11:22] = np.nan
        for mode in ('compatible', 'revised'):
            params = dict(sx=64, sy=64, sr=10, tangential_str=100, normalization_mode=mode)
            layer = LayerEngine().layer(FilterWorker(), source, params, 'tangential')
            np.testing.assert_array_equal(layer['image'], 32768)
            np.testing.assert_array_equal(layer['alpha'][~np.isfinite(source)], 0)

    def test_no_nested_fft_workers_and_exact_tile_parity(self):
        from scipy.fft import rfft, irfft
        source = np.random.default_rng(42).random((300, 400))
        results = []
        with patch('core.tangential.rfft', wraps=rfft) as forward, \
             patch('core.tangential.irfft', wraps=irfft) as inverse:
            for n in (1, 4):
                with filter_budget(n):
                    results.append(tangential_detail(source, 200, 150, 30, 12, detail_only=True))
            for op in (forward, inverse):
                self.assertTrue(op.called)
                self.assertTrue(all(call.kwargs['workers'] == 1 for call in op.call_args_list))
        np.testing.assert_array_equal(*results)


class StripTests(unittest.TestCase):
    def test_odd_last_strip_strided_rgb_and_unassociated_alpha(self):
        data = np.random.default_rng(5).integers(65536, size=(327, 601, 4), dtype=np.uint16)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'layer.tif'
            for count in (3, 4):
                with filter_budget(2):
                    _write_layer_tiff(path, [data[..., c] for c in range(3)],
                                      data[..., 3] if count == 4 else None, None)
                with tifffile.TiffFile(path) as tif:
                    page = tif.pages[0]
                    self.assertLess(page.rowsperstrip, len(data))
                    self.assertEqual(tuple(page.extrasamples), (2,) if count == 4 else ())
                    np.testing.assert_array_equal(page.asarray(), data[..., :count])

    def test_strip_failure_removes_staging_and_keeps_previous_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = root / 'previous.tif'
            saved.write_bytes(b'previous')
            source = np.ones((256, 512), np.float32)
            with patch('core.layer_package.zlib.compress', side_effect=OSError('disk error')):
                with self.assertRaisesRegex(OSError, 'disk error'):
                    export_layered_package(FilterWorker(), source, dict(sx=200, sy=100, sr=10),
                                           {}, 'source.tif', root/'layers')
            self.assertEqual(list(root.iterdir()), [saved])
            self.assertEqual(saved.read_bytes(), b'previous')
