"""Verify the offline comparison without requiring a Photoshop installation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import tifffile

from core.layer_package import LayerPackage, PackageLayer
from core.psb_export import export_psb_layers
from scripts.research.compare_photoshop_masks import compare, differences


class PhotoshopProbeTests(unittest.TestCase):
    def test_histogram_uses_signed_differences_and_counts_pixels(self):
        image = np.zeros((65, 20, 3), dtype=np.uint16)
        changed = image.copy()
        changed[-1, 0] = [1, 65535, 18]
        result = differences(image, changed)
        self.assertEqual(result['maximum'], 65535)
        self.assertEqual(result['p99'], 0)
        self.assertEqual(result['changed_pixels'], 1)
        self.assertAlmostEqual(result['mean'], 65554 / image.size)
        self.assertEqual(differences(changed, image), result)
        with self.assertRaises(ValueError):
            differences(image, image.astype(np.uint8))

    def test_mask_and_layer_inventory_are_checked_against_the_export(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plane = np.arange(256, dtype=np.uint16).reshape(16, 16)
            rgb = np.stack([plane] * 3, axis=-1)
            record = dict(name='Detail', mode='Overlay', opacity_255=102,
                          visible=True, mask_file='mask.tif')
            layer = PackageLayer(record, (plane,) * 3, None, plane)
            package = LayerPackage(plane.shape, [layer], rgb, dict(layers=[record], shape=plane.shape))
            export_psb_layers(package, root / 'test_PS_layers.psb')
            for name in ('test', 'test_native', 'test_disabled'):
                tifffile.imwrite(root / (name + '.tif'), rgb, photometric='rgb')
            report = root / 'test_layers.tsv'
            rows = ('28.1.0\t16\t16\t2\n00_BACKGROUND_Black\tBlendMode.NORMAL\t100\ttrue\tfalse\n'
                    'Detail\tBlendMode.OVERLAY\t40\ttrue\ttrue\nTOGGLED\tDetail\n')
            report.write_text(rows, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'changed no pixels'):
                compare(root / 'test.tif')
            tifffile.imwrite(root / 'test_disabled.tif', rgb + 1, photometric='rgb')
            result = compare(root / 'test.tif')
            self.assertEqual(result['visible_masks'], 1)
            self.assertEqual(result['recomposition']['maximum'], 0)
            self.assertEqual(result['mask_effect']['changed_pixels'], 256)
            for change in ('39\ttrue\ttrue', '40\tfalse\ttrue', '40\ttrue\tfalse'):
                report.write_text(rows.replace('40\ttrue\ttrue', change), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'Layer mismatch'):
                    compare(root / 'test.tif')
