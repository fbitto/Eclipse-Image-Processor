"""Presentation-only channel registration and directional colour correction."""
import unittest

import numpy as np

from core.corona_colour import align_channels, balance_corona
from core.neutral_grade import grade_layers
from core.background import sample_grid


class CoronaColourTests(unittest.TestCase):
    def test_native_offsets_scale_and_do_not_fill_gaps(self):
        y, x = np.indices((24, 28), dtype=np.float32)
        guide = np.stack((x, y+x, y), axis=-1)
        guide[10, 10] = np.nan
        original = guide.copy()
        align_channels(guide, [1, 0, 0, -2], .5, .25)
        np.testing.assert_array_equal(guide[..., 1], original[..., 1])
        np.testing.assert_array_equal(np.isfinite(guide), np.isfinite(original))
        self.assertEqual(guide[6, 8, 0], 7.5)
        self.assertEqual(guide[6, 8, 2], 6.5)
        self.assertEqual(guide[10, 11, 0], 11)
        self.assertEqual(guide[9, 10, 2], 9)
        self.assertEqual(guide[0, 0, 0], 0)
        with self.assertRaises(ValueError):
            align_channels(guide, [np.nan, 0, 0, 0], 1, 1)

    def test_alignment_protects_native_edge_without_moving_gaps(self):
        y, x = np.indices((30, 30), dtype=np.float32)
        original = np.stack((x+1, y+1, x+2), axis=-1)
        original[:, :10] = np.nan
        for scale in (1., .5):
            guide = original.copy()
            align_channels(guide, [-1, 0, 1, 0], scale, scale, protect_edge=True)
            np.testing.assert_array_equal(guide[:, :10+int(2*scale)], original[:, :10+int(2*scale)])
            np.testing.assert_array_equal(guide[..., 1], original[..., 1])
            np.testing.assert_array_equal(guide[:, 15, 0], original[:, 15, 0]+scale)
            np.testing.assert_array_equal(guide[:, 15, 2], original[:, 15, 2]-scale)
            if scale == 1:
                self.assertEqual(guide[10, 12, 0], original[10, 12, 0]+.5)

    def test_fit_removes_only_the_selected_axis_and_preserves_outer_sky(self):
        y, x = (np.indices((260, 260))-130)/40
        r = np.hypot(x, y)
        sky = np.full((*r.shape, 3), .05)
        for angle in (0, 45, 90, -45):
            t = np.deg2rad(angle)
            h = x*np.sin(t)+y*np.cos(t)
            cross = x*np.cos(t)-y*np.sin(t)
            image = sky + np.stack((np.exp(.04*h+.02*cross), np.ones_like(y),
                                    np.exp(-.05*h)), axis=-1)
            image[r < 1] = np.nan
            orig = image.copy()
            balance_corona(image, lambda i,j,cols: sky[i:j, cols], 130, 130, 40, dict(strength=1, angle=angle))
            inner = (r >= 1) & (r <= 2)
            np.testing.assert_allclose(image[..., 0][inner], .05+np.exp(.02*cross[inner]), atol=.002)
            np.testing.assert_allclose(image[..., 2][inner], 1.05, atol=.002)
            np.testing.assert_array_equal(image[..., 1], orig[..., 1])
            np.testing.assert_array_equal(image[r >= 3], orig[r >= 3])

    def test_saturated_highlights_preserve_intended_luminance(self):
        from core.neutral_grade import _limit_highlights
        block = np.full((1, 2, 3), .5, np.float32)
        sky = np.zeros_like(block)
        corona = np.array([[[1.5, -.4, -.4], [.2, -.1, -.1]]], np.float32)
        before = block + corona
        _limit_highlights(block, sky, corona)
        after = block + corona
        weights = [.2126, .7152, .0722]
        np.testing.assert_allclose(after @ weights, before @ weights, atol=1e-6)
        np.testing.assert_array_equal(after[0, 1], before[0, 1])
        self.assertLessEqual(after.max(), 1.)

    def test_sparse_fit_and_bypass(self):
        a = np.ones((100, 100, 3))
        none = lambda i,j,cols: np.zeros_like(a[i:j, cols])
        balance_corona(a, none, 0, 0, 200, dict(strength=0, angle=25))
        np.testing.assert_array_equal(a, 1)
        for settings in (dict(strength=1, angle=0), dict(strength=np.nan, angle=0)):
            with self.assertRaises(ValueError):
                balance_corona(a, none, 0, 0, 200, settings)

    def test_disabled_grade_options_are_exact_and_guide_is_private(self):
        y, x = np.indices((240, 280))
        r = np.hypot(x-140, y-120)
        guide = np.repeat((.1+np.maximum(1-r/80, 0)**2)[..., None], 3, axis=2)
        guide[r < 18] = np.nan
        original = guide.copy()
        geometry = (140, 120, 22)
        bg = dict(geometry=geometry, radius=4., grid=10, points=sample_grid(r.shape, geometry, 4., 10))
        grade = dict(sky_temperature=0, corona_temperature=0, sky_level=1)
        def run(**options):
            return grade_layers(np.nan_to_num(guide), guide, dict(grade, **options), bg)
        from core.parallelism import filter_budget
        with filter_budget(1):
            base = run()
        with filter_budget(4):
            bypass = run(rgb_offsets=[0]*4, atmospheric_gradient=dict(strength=0, angle=10))
        for (_, a), (_, b) in zip(base, bypass):
            for i, j in zip(a, b):
                np.testing.assert_array_equal(i, j)
        run(rgb_offsets=[.25, -.6, -.05, .92], atmospheric_gradient=dict(strength=.8, angle=0))
        np.testing.assert_array_equal(guide, original)

    def test_estimate_shifts_outside_masked_oval(self):
        from core.corona_colour import estimate_offsets
        y, x = np.indices((240, 240))-120

        def texture(dx, dy):
            return np.exp(.22*np.sin((x+dx)/5)+.18*np.cos((y+dy)/4))

        image = np.stack((1.3*texture(.3, -.6), texture(0, 0), .8*texture(-.1, .9)), -1)
        image[(x/75)**2+(y/65)**2 < 1] = np.nan
        image[120:130, 195:215] = np.inf
        original = image.copy()
        result = estimate_offsets(image, [120, 120, 75, 65, 0])
        np.testing.assert_allclose(result, [.3, -.6, -.1, .9], atol=.04)
        np.testing.assert_array_equal(image, original)

    def test_estimate_requires_coverage_and_texture(self):
        from core.corona_colour import estimate_offsets
        image = np.ones((240, 240, 3))
        with self.assertRaisesRegex(ValueError, 'detail'):
            estimate_offsets(image, [120, 120, 75, 65, 20])
        with self.assertRaisesRegex(ValueError, 'coverage'):
            estimate_offsets(image, [0, 0, 75, 65, 20])
