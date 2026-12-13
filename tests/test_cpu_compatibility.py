"""Numerical policies retained for existing recipes after the CPU refactor."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np
from scipy.interpolate import CubicSpline

from core.continuous_fnrgf import continuous_fnrgf
from core.filter_settings import MGNSettings
from core.filters import mgn_normalize
from core.layer_export import linear_light, to_u16
from core.pipeline import prepare_parameters


class CompatibilityTests(unittest.TestCase):
    def test_numeric_and_export_imports_do_not_load_qt(self):
        subprocess.run([sys.executable, '-c', '''
import sys
import core.export
from core.filters import NumericalFilters
from core.layer_engine import LayerEngine
import numpy as np
a = np.arange(1024, dtype=np.float32).reshape(32, 32)
p = dict(sx=16, sy=16, sr=4, mgn_enabled=True, mgn_gam=32, mgn_str=100)
assert np.isfinite(LayerEngine().render(NumericalFilters(), a, p, {})).all()
assert "PySide6" not in sys.modules
'''], cwd=Path(__file__).resolve().parents[1], check=True)

    def test_cubic_end_half_bins_on_steep_profile(self):
        radii = np.broadcast_to(np.arange(20.125, 60, .25)[:, None], (160, 128))
        angles = np.broadcast_to((np.arange(128)+.5)*2*np.pi/128, radii.shape)
        image = (radii/20)**-5 * (1 + .015*np.cos(7*angles))

        def evaluate():
            return continuous_fnrgf(image, radii, angles, np.arange(20., 61., 4.),
                                    order=3, segments=16, smooth_px=0, revised=True)

        def clamp(nodes, values, axis):
            spline = CubicSpline(nodes, values, axis=axis)
            return lambda r: spline(np.clip(r, nodes[0], nodes[-1]))

        original = evaluate()
        with patch('scipy.interpolate.CubicSpline', side_effect=clamp):
            alternate = evaluate()
        interior = (radii >= 22) & (radii <= 58)
        np.testing.assert_array_equal(original[interior], alternate[interior])
        for edge in (radii < 22, radii > 58):
            self.assertLess(abs(np.median(original[edge])), .15)
            self.assertGreater(abs(np.median(alternate[edge])), .8)

    def test_mgn_zero_weight_preview_retains_six_band_divisor(self):
        p = prepare_parameters(dict(sx=128, sy=128, sr=30), (256, 256), (64, 64), (64, 64))
        settings = MGNSettings.from_parameters(p)
        self.assertEqual(settings.weights, (0., 1., 1., 1., 1., 1.))
        y, x = np.indices((64, 64))
        image = 1 + .1*np.sin(x*.45) + .01*np.cos(y*.28)
        local = mgn_normalize(image, sigma=settings.sigmas, weights=settings.weights, h=0.)
        remaining = mgn_normalize(image, sigma=settings.sigmas[1:], h=0.)
        np.testing.assert_allclose(local, remaining*(5/6), rtol=2e-7, atol=1e-8)

    def test_json_band_lists_are_detached_and_half_pixel_is_resolved(self):
        params = dict(mgn_sigmas=[1., 2.], mgn_weights=[.5, 1.5])
        settings = MGNSettings.from_parameters(params)
        params['mgn_sigmas'][1] = 9.
        params['mgn_weights'][1] = 0.
        self.assertEqual(settings.scaled_bands(.25), dict(
            mgn_sigmas=(.25, .5), mgn_weights=(0., 1.5), mgn_omitted_sigmas_px=[.25]))

    def test_midgray_linear_light_preserves_existing_cpu_rounding(self):
        base = np.arange(65536, dtype=np.int32)
        neutral = to_u16(np.array([.5]))[0]
        self.assertEqual(neutral, 32768)
        for opacity in (0., 1.):
            actual = to_u16(linear_light(base/65535, neutral/65535, 1., opacity))
            np.testing.assert_array_equal(actual, np.minimum(base + int(opacity), 65535))
