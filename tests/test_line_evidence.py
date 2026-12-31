import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from scripts.research.study_line_evidence import ANGLE, compare, gong, peaks, ribbon


class LineEvidenceTests(unittest.TestCase):
    def test_peak_across_seam(self):
        signal = np.zeros_like(ANGLE)
        signal[[0, -1, 200]] = [1., .9, .8]
        np.testing.assert_array_equal(peaks(signal), [0., 50.])
        self.assertEqual(len(peaks(np.ones_like(signal))), 0)
        signal[100] = np.nan
        with self.assertRaises(ValueError):
            peaks(signal)

    def test_orientation_and_parity(self):
        sky = np.zeros((11, 11))
        sky[2, 5] = 1.
        for sign, expected in ((-1, 90.), (1, 270.)):
            self.assertEqual(ANGLE[ribbon(sky, (5, 5), [3], sign).argmax()], expected)
        camera = np.array([359., 1., 50., 123.])
        ref = (camera+31) % 360
        aligned = compare(camera, ref)
        self.assertEqual(aligned['rotation'], 31.)
        self.assertEqual(aligned['held'], 2)
        self.assertGreater(aligned['percentile'], 99.)
        self.assertEqual(compare(camera, ref, parity=-1)['held'], 0)
        self.assertEqual(compare(camera, ref, rotation=34.)['held'], 0)

    def test_no_secondary_evidence(self):
        for camera in ([], [20.], [20., 38.]):
            result = compare(np.array(camera), np.array([110., 150.]))
            self.assertEqual(result['held'], 0)
            self.assertTrue(np.isnan(result['percentile']))

    @patch('astropy.io.fits.getdata')
    def test_reject_bad_disk_and_wrong_archive(self, data):
        header = dict(IMTYPE='H-ALPHA', WAVELNTH=6562.808, RADIUS=900, SITENAME='BB',
                      CRPIX1=1024.5, CRPIX2=1024.5, CTYPE1='HPLN-TAN', CTYPE2='HPLT-TAN',
                      **{'DATE-OBS': '2026-08-12T18:30:02', 'SOLAR-P': 15.})
        data.return_value = np.broadcast_to(1., (2048, 2048)), header
        name = Path('20260812183002Bh.fits.fz')
        self.assertFalse(gong(name)[0].any())
        with self.assertRaises(ValueError):
            gong(Path('20260812183002Th.fits.fz'))
        header['RADIUS'] = 0
        with self.assertRaises(ValueError):
            gong(name)
