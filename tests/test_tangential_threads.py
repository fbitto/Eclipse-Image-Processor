"""Tangential detail with radial tiles on threads gives the same result bit for bit."""
import unittest
from threading import Event
from unittest.mock import patch

import numpy as np

from core.cancellation import ProcessingCancelled, cancellation_scope
from core.parallelism import filter_budget
from core.radial_continuous import sample_blocks
from core.tangential import tangential_detail


class ThreadedTangentialTests(unittest.TestCase):
    def test_projection_blocks_preserve_excluded_targets_and_tile_seams(self):
        y, x = np.indices((287, 351))
        image = np.sin(x / 8.) + np.cos(y / 5.)
        image[:9] = np.nan
        valid = np.isfinite(image)
        valid[139:147, 300:308] = False  # Crosses the periodic seam and radius 128.
        options = dict(valid=valid, target_valid=np.isfinite(image), detail_only=True,
                       outer_radius=8., fade_px=4.)
        expected = tangential_detail(image, 175, 143, 23., **options)
        self.assertTrue(np.isfinite(expected[143, 303]))
        with patch('core.tangential.sample_blocks', lambda n, block_size=262144:
                   sample_blocks(n, min(293, block_size))):
            actual = tangential_detail(image, 175, 143, 23., **options)
        np.testing.assert_array_equal(actual, expected)

    def test_cancel_before_projecting_a_polar_tile(self):
        image = np.arange(64**2).reshape(64, 64)
        stop = Event()
        def project(size):
            stop.set()
            return sample_blocks(size)

        with cancellation_scope(stop, check_at_exit=False), \
                patch('core.tangential.sample_blocks', project), \
                self.assertRaises(ProcessingCancelled):
            tangential_detail(image, 32, 32, 8, fade_px=0.)

    def test_any_thread_count_gives_the_same_detail(self):
        rng = np.random.default_rng(17)
        yy, xx = np.indices((520, 610), dtype=float)
        cx, cy, radius = 300.4, 251.7, 45.
        r = np.hypot(xx-cx, yy-cy)
        image = (1 + 800*(np.maximum(r, 1)/radius)**-3) * np.exp(.04*rng.standard_normal(r.shape))
        image[r < radius] = np.nan
        image[:12] = np.nan
        for arc in (3., 20.):                                  # direct and FFT angular kernels
            results = []
            for workers in (1, 8):
                with filter_budget(workers):
                    results.append(tangential_detail(image, cx, cy, radius, arc_sigma_deg=arc, gain=2.,
                                                     denoise=.5, outer_radius=8.))
            with self.subTest(arc=arc):
                np.testing.assert_array_equal(results[1], results[0])


if __name__ == '__main__':
    unittest.main()
