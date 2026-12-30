"""Replay the roadmap 04 admission boundaries without allocating a large image."""
from contextlib import redirect_stdout
from io import StringIO
from itertools import product
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from core.export import export_images
from core.export_crop import ExportCrop, assembly_bytes
from core.export_estimate import export_plan
from core.layer_engine import LayerEngine, plan_tasks, requests
from core.layer_scheduler import serial_peak
from core.memory import MemoryBudget
from core.parallelism import filter_budget
from scripts.validate_large_export import filter_parameters, measure_export


class LargeExportTests(unittest.TestCase):
    def test_crop_first_fits_two_gib_with_staging_and_keeps_native_radius(self):
        image = np.broadcast_to(np.float32(0.), (7169, 10242))
        circle = (5428.26, 3512.81, 465.985)
        params = filter_parameters(circle, image.shape, (1049, 1500), 'compatible')
        crop = ExportCrop(3380, 1977, 4096, 3072, 'first')
        engine = LayerEngine(MemoryBudget(limit=2 << 30))
        with patch('core.export_estimate.shutil.disk_usage') as disk:
            disk.return_value.free = 8 << 30
            _, staged, warning = export_plan(engine, image, params, True, 'psb', '.', crop,
                                             grades=2, prominences=True, grade_radius=circle[2])
            self.assertEqual(staged, 40 * crop.width * crop.height)
            self.assertFalse(warning)
        source = crop.cut(image)
        settings = crop.parameters(params)
        self.assertEqual(settings['sr'], circle[2])
        # A clipped outer annulus is safe up to the shorter side.
        def claim(radius):
            return plan_tasks(source, [('fnrgf', None, dict(settings, sr=radius))])[0].scratch
        self.assertEqual(claim(circle[2]), claim(512.))
        self.assertLess(claim(512.), claim(512.01))

    def test_assembly_refusal_also_reports_the_cold_nafe_deficit(self):
        mono = np.broadcast_to(np.float32(0.), (7169, 10242))
        rgb = np.broadcast_to(mono[..., None], (*mono.shape, 3))
        params = filter_parameters((5428.26, 3512.81, 465.985), mono.shape, (1049, 1500))
        memory = MemoryBudget(limit=(3 << 30) + 4)
        engine = LayerEngine(memory)
        with tempfile.TemporaryDirectory() as folder, patch('core.export_estimate.shutil.disk_usage') as disk, \
                patch.object(engine, '_dispatch') as dispatch:
            disk.return_value.free = 64 << 30
            with self.assertRaises(MemoryError) as refusal:
                export_images(mono, params, {}, str(Path(folder)/'out.tif'), 'in.tif', source_rgb=rgb,
                              export_layers=True, layers_format='psb', layer_cache=engine)
            self.assertIn('short by ~3.67 GiB', str(refusal.exception))
            self.assertIn('NAFE sets the minimum of 6.67 GiB', str(refusal.exception))
            self.assertIn('Output alone', str(refusal.exception))
            self.assertEqual(list(Path(folder).iterdir()), [])
            dispatch.assert_not_called()
        self.assertFalse(memory.pins)
        self.assertEqual(memory.reserved, 0)

    def test_measurement_excludes_input_and_reports_on_failure(self):
        memory = MemoryBudget(limit=100)
        tracked = np.zeros(13, np.uint8)
        memory.track(tracked)
        output = StringIO()
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(output):
            source = Path(folder) / 'synthetic.tif'
            source.write_bytes(b'input')
            spool = Path(folder) / '.eclipse-planes-test'
            spool.mkdir()
            with memory.reserve('filter', 40), self.assertRaisesRegex(OSError, 'disk full'):
                with measure_export(memory, source):
                    (spool / 'plane').write_bytes(b'123')
                    raise OSError('disk full')
        peaks = json.loads(output.getvalue().split('SAMPLED_PEAK_BYTES ')[1])
        self.assertEqual(peaks['reserved'], 40)
        self.assertEqual(peaks['tracked_plus_reserved'], 53)
        self.assertEqual(peaks['destination'], 3)
        self.assertGreater(peaks['rss'], 0)
        self.assertEqual(memory.reserved, 0)

    def test_cold_ten_filter_admission_with_and_without_disk(self):
        for mode in ('revised', 'compatible'):
            with self.subTest(normalization=mode):
                self.check_admission(mode)

    def check_admission(self, mode):
        gib = 1 << 30
        image = np.broadcast_to(np.float32(0.), (7169, 10242))
        circle = (5428.26, 3512.81, 465.985)
        params = filter_parameters(circle, image.shape, (1049, 1500), mode)
        pending = [(name, variant, settings) for name, variant, settings, _ in requests(params)]
        self.assertEqual(len(pending), 10)
        self.assertEqual(len(params['radial_profiles']), 10)
        # Represent the loaded RGB, mono and validity allocation without touching 1.16 GiB.
        loaded = np.broadcast_to(np.uint8(0), (17 * image.size,))
        for ram, graded, staging in product((16, 24, 32, 64), (False, True), (False, True)):
            with self.subTest(ram=ram, graded=graded, staging=staging), filter_budget(10), \
                    patch('core.layer_engine.CPU_CORES', 10), patch('core.export_estimate.CPU_CORES', 10), \
                    patch('core.parallelism.CPU_CORES', 10), \
                    patch('core.memory.physical_memory_bytes', return_value=ram*gib), \
                    patch('core.parallelism.physical_memory_bytes', return_value=ram*gib), \
                    patch('core.memory.psutil.virtual_memory') as system, \
                    patch('core.export_estimate.shutil.disk_usage') as disk:
                # The smaller disk fits the bundle and codec spool, but not the cold pairs.
                disk.return_value.free = (64 if staging else 30 if graded else 25) * gib
                memory = MemoryBudget()
                memory.arrays[id(loaded)] = loaded
                engine = LayerEngine(memory)
                tasks = plan_tasks(image, pending)
                options = dict(grades=2 if graded else 0, prominences=graded, grade_radius=circle[2])
                assembly = assembly_bytes(image.size, True, True, compact=True, masks=10, **options)
                queue = [t.staged() for t in tasks] if staging else tasks
                peak, label = serial_peak(queue, assembly)
                peak += 6 * image.size
                if staging:
                    expected, hundredths = 'NAFE', 742
                elif mode == 'compatible':
                    expected, hundredths = 'MGN', 885
                elif graded:
                    expected, hundredths = 'Output assembly', 867
                else:
                    expected, hundredths = 'TANGENTIAL', 825
                self.assertEqual(label, expected)
                fit = (peak * 10 + 8) // 9
                self.assertEqual((100 * fit + gib - 1) // gib, hundredths)
                for available in (fit - 1, fit, 9*gib, (ram - 2)*gib):
                    system.return_value.available = available
                    use_disk = staging and (ram == 16 or available <= 9*gib)
                    levels = 1 if available <= 9*gib else {16: 2, 24: 3, 32: 5, 64: 6}[ram]
                    with self.subTest(available=available):
                        self.check_dispatch(engine, image, params, options, assembly, use_disk,
                                            0 if available < fit else levels)

    def check_dispatch(self, engine, image, params, options, assembly, use_disk, levels):
        report, staged, warning = export_plan(engine, image, params, True, 'psb', '.', snapshot=False, **options)
        self.assertNotIn('Disk space may be short', report)
        self.assertEqual('Image budget short' in report, not levels)
        self.assertEqual(bool(warning), not levels)
        self.assertEqual(staged, 40 * image.size if use_disk else 0)
        engine.staging = 'unused' if staged else None
        # Run the real scheduler and all claims. Replace only the numerical layer calls.
        started = {}

        def layer(worker, source, settings, name, variant, calculate=True):
            if calculate:
                started[variant or name] = settings
                self.assertLessEqual(engine.memory.used, engine.memory._current_limit())

        with patch.object(engine, 'layer', layer), redirect_stdout(StringIO()):
            if not levels:
                with self.assertRaisesRegex(MemoryError, r'Shortfall 1\.00 B'):
                    engine.prepare(None, image, params, assembly=assembly)
                self.assertFalse(started)
            else:
                self.assertEqual(engine.prepare(None, image, params, assembly=assembly), 10)
                self.assertEqual(set(started), set(params['radial_profiles']))
                self.assertEqual(started['nafe']['_nafe_level_workers'], levels)
        self.assertFalse(engine.memory.pins)
        self.assertEqual(engine.memory.reserved, 0)
