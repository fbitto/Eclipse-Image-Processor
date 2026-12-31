"""Development profiling must leave filter output, buffer lifetimes and cancellation intact."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import tifffile

from core.ael_nafe import nafe
from core.ael_wow import wow_edge_aware
from core.cancellation import ProcessingCancelled
from core.parallelism import filter_budget
from core.progress import progress_scope
from scripts.research.filter_buffers import peaks, trace_arrays


class BufferTraceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'trace.jsonl'
        self.image = np.random.default_rng(42).random((93, 107), dtype=np.float32)
        self.image[:2] = np.nan
        self.valid = np.isfinite(self.image)

    def trace(self):
        return trace_arrays(self.path, {'full': self.image, 'view': self.image[1:]},
                            {'valid_mask': self.valid})

    def events(self):
        return [json.loads(line) for line in self.path.read_text().splitlines()]

    def test_fft_storage_lifetime_and_serial_parity(self):
        with filter_budget(1):
            expected, _ = nafe(self.image, self.valid, .15, n=9)
        with filter_budget(4), self.trace():
            result, info = nafe(self.image, self.valid, .15, n=9)
        np.testing.assert_array_equal(result, expected)
        events = self.events()
        inputs = self.image.nbytes + self.valid.nbytes
        self.assertEqual(next(e['live'] for e in events if e['event']=='start'), inputs)
        self.assertEqual(events[-1]['live'], inputs + result.nbytes)
        spectra = [e for e in events if e.get('name') == 'conv.spectrum' and e['event']=='add']
        self.assertEqual(len(spectra), info['convolutions']+1)
        self.assertTrue(all(e['threads'] == 4//info['level_workers'] for e in spectra[1:]))
        self.assertTrue(any(e.get('name') == 'level.response' and e['event']=='alias' for e in events))
        stages = peaks(events)
        self.assertEqual(max(s['live'] for s in stages.values()), events[-1]['peak'])
        for stage in stages.values():
            self.assertEqual(sum(stage['buffers'].values()), stage['live'])
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            peaks(events[:-1])
        with self.assertRaisesRegex(ValueError, 'Inconsistent'):
            peaks([dict(events[0], live=-1)])
        with self.assertRaises(FileExistsError), self.trace():
            self.fail('Trace files must not be overwritten')

    def test_benchmark_caps_workers_and_hashes_the_same_native_crop(self):
        # Initialize CPU settings before the first SciPy FFT, as the application does.
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'benchmark_layers.py'
        source = self.path.with_suffix('.tif')
        tifffile.imwrite(source, self.image)
        for layer in ('nafe', 'wow'):
            hashes = []
            args = [sys.executable, '-X', 'utf8', '-B', str(script), str(source),
                    '--circle', '51', '45', '6', '--crop-first', '7', '6', '89', '81',
                    '--layers', layer, '--curve-edit', layer, '--wow-noise', '0']
            for extra in ([], ['--workers', '1', '--trace-arrays', str(self.path.with_suffix('.'+layer))]):
                lines = subprocess.check_output(args + extra, encoding='utf-8').splitlines()
                row = json.loads(next(s[7:] for s in lines if s.startswith('RESULT ')))
                self.assertEqual(row['shape'], [81, 89])
                self.assertGreaterEqual(row['rss_peak'], max(row['rss_start'], row['rss_end']))
                self.assertEqual((row['reserved_end'], row['pins_end']), (0, 0))
                if extra and layer == 'nafe':
                    self.assertTrue(any('1 level worker(s)' in s for s in lines))
                curve = json.loads(next(s[6:] for s in lines if s.startswith('CURVE ')))
                hashes.append([curve['hash']] + [s for s in lines if s.startswith(('HASH ', 'FINAL '))])
            self.assertEqual(len(hashes[0]), 3)
            self.assertEqual(*hashes)
        np.testing.assert_array_equal(tifffile.imread(source), self.image)

    def test_wow_preserves_progress_and_releases_probes_on_cancellation(self):
        def cancel(done, total, detail):
            if done == 2:
                raise ProcessingCancelled()
        with progress_scope(cancel), self.assertRaises(ProcessingCancelled), self.trace():
            wow_edge_aware(self.image, self.valid, n_scales=2)
        self.assertIsNone(sys.monitoring.get_tool(sys.monitoring.PROFILER_ID))
        self.assertEqual(self.events()[-1]['event'], 'end')
        self.assertIn('WOW scale 1/2: range weights', peaks(self.events()))

    def test_guided_wow_reused_planes_count_once(self):
        with filter_budget(1):
            expected = wow_edge_aware(self.image, self.valid, n_scales=2, noise_reduction=3)
        with filter_budget(2), self.trace():
            actual = wow_edge_aware(self.image, self.valid, n_scales=2, noise_reduction=3)
        np.testing.assert_array_equal(actual, expected)
        events = self.events()
        self.assertEqual(events[-1]['live'], self.image.nbytes + self.valid.nbytes + actual.nbytes)
        aliases = {e['name'] for e in events if e['event']=='alias'}
        self.assertTrue({'wow_edge_aware.g', 'wow_edge_aware.w', 'wow_edge_aware.wp'} <= aliases)
        self.assertIn('WOW scale 2/2: whitening', peaks(events))
