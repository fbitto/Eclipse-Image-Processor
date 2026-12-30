"""Source identity, failed writes and unsupported TIFF encodings."""
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy as np
import tifffile

from core.export import export_images
from core.cancellation import ProcessingCancelled, cancellation_scope
from core.export_paths import export_paths, protect_source, available_export_path
from core.project_settings import write_settings
from gui.background_tasks import load_source


class ExportSafetyTests(unittest.TestCase):
    def test_staged_plane_failure_leaves_the_previous_bundle_and_cache_intact(self):
        from core.filters import FilterWorker
        from core.layer_engine import LayerEngine
        from core.memory import MemoryBudget
        from core.psb_stream import RowPlane

        mono = np.linspace(.1, 1, 128 * 1025, dtype=np.float32).reshape(1025, 128)
        rgb = np.repeat(mono[..., None], 3, axis=2)
        params = dict(sx=64., sy=512., sr=12., mgn_enabled=True, mgn_str=10, mgn_gam=32)
        engine = LayerEngine(MemoryBudget(limit=128 << 20))
        cached = engine.layer(FilterWorker(), mono, params, 'mgn')
        params.update(nrgf_enabled=True, nrgf_str=100)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'final.tif'
            target.write_bytes(b'previous')
            stage = RowPlane.stage
            for failure in (ProcessingCancelled(), OSError('disk full')):
                def interrupt(directory, plane):
                    stage(directory, plane)
                    raise failure
                with patch('core.export_estimate.export_plan', return_value=('', 4 * mono.size, '')), \
                        patch.object(RowPlane, 'stage', side_effect=interrupt), \
                        self.assertRaises(type(failure)):
                    export_images(mono, params, {}, str(target), 'source.fits', source_rgb=rgb,
                                  export_layers=True, layers_format='psb', layer_cache=engine)
                self.assertIs(engine.layer(None, mono, params, 'mgn', calculate=False), cached)
                self.assertIsNone(engine.layer(None, mono, params, 'nrgf', calculate=False))
                self.assertEqual(engine.memory.reserved, 0)
                self.assertFalse(engine.memory.pins)
                self.assertEqual(list(Path(tmp).iterdir()), [target])
                self.assertEqual(target.read_bytes(), b'previous')

    def test_psb_cancel_during_filters_encoding_and_verification_preserves_bundle(self):
        from core import psb_export
        from core.layer_engine import LayerEngine
        from core.memory import MemoryBudget

        image = np.linspace(.1, 1, 128 * 1025, dtype=np.float32).reshape(1025, 128)
        rgb = np.repeat(image[..., None], 3, axis=2)
        params = dict(sx=64., sy=512., sr=12., mgn_enabled=True, mgn_str=10, mgn_gam=32)
        for owner, name in ((LayerEngine, '_calculate'), (psb_export, '_compress_plane'),
                            (psb_export, '_check_channel_group')):
            with self.subTest(stage=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / 'final.tif'
                existing = {target: b'old TIFF', root / 'final_PS_layers.psb': b'old PSB'}
                for path, data in existing.items():
                    path.write_bytes(data)
                engine = LayerEngine(MemoryBudget(limit=128 << 20))
                cancel = Event()
                original = getattr(owner, name)

                def interrupt(*args, **kwargs):
                    result = original(*args, **kwargs)
                    cancel.set()
                    return result

                with patch.object(owner, name, interrupt), cancellation_scope(cancel, check_at_exit=False):
                    with self.assertRaises(ProcessingCancelled):
                        export_images(image, params, {}, str(target), 'source.fits', source_rgb=rgb,
                                      export_layers=True, layers_format='psb', layer_cache=engine)
                self.assertTrue(cancel.is_set())
                self.assertFalse(engine.memory.pins)
                self.assertEqual(engine.memory.reserved, 0)
                self.assertEqual({p: p.read_bytes() for p in root.iterdir()}, existing)

    def test_layered_exports_use_one_new_stem_for_every_product(self):
        image=np.arange(80,dtype=np.float32).reshape(8,10)/80
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);target=root/'final.tif'
            target.write_bytes(b'old tiff')
            (root/'final_PS_layers.psb').write_bytes(b'old psb')
            # A companion-only collision also reserves the entire next stem.
            (root/'final_2_preview.jpg').write_bytes(b'old jpeg')
            with patch('core.psb_export.export_psb_layers') as psb:
                def publish(package,path,**kwargs):Path(path).write_bytes(b'new psb')
                psb.side_effect=publish
                message=export_images(image,{}, {},str(target),'source.fits',processed=image,
                    export_layers=True,layers_format='psb',project_settings={})
            self.assertIn('final_3.tif',message)
            for name in ('final_3.tif','final_3_preview.jpg','final_3.json','final_3_PS_layers.psb'):
                self.assertTrue((root/name).is_file(),name)
            self.assertEqual(target.read_bytes(),b'old tiff')
            self.assertEqual((root/'final_PS_layers.psb').read_bytes(),b'old psb')
            self.assertEqual((root/'final_2_preview.jpg').read_bytes(),b'old jpeg')
            package=root/'another_PS_layers';package.mkdir()
            self.assertEqual(available_export_path(root/'another.tif',layers_format='tiff'),root/'another_2.tif')

    def test_layer_destination_alias_of_source_is_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'input.fits';source.write_bytes(b'original')
            (root/'output_PS_layers.psb').symlink_to(source)
            with self.assertRaisesRegex(ValueError,'original image'):
                export_images(np.ones((8,10)),{}, {},str(root/'output.tif'),str(source),
                    export_layers=True,layers_format='psb')
            self.assertEqual(source.read_bytes(),b'original')

    def test_multi_page_volume_and_too_small_tiffs_fail_before_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cases=[('pages',np.zeros((6,8,2),np.float32),{},'Multi-page'),
                   ('volume',np.zeros((2,8,10),np.float32),dict(volumetric=True,photometric='minisblack'),'layout'),
                   ('small',np.zeros((8,2),np.float32),{},'at least')]
            for name,image,options,message in cases:
                path=root/(name+'.tif');tifffile.imwrite(path,image,**options)
                with self.subTest(name=name),patch('gui.background_tasks.cv2.imread') as fallback,patch('gui.app.EclipseProcessorApp.detect_lunar_limb') as detect:
                    with self.assertRaisesRegex(ValueError,message):load_source(str(path),None,detect)
                    detect.assert_not_called();fallback.assert_not_called()

    def test_single_page_mono_alpha_and_planar_rgb_are_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            mono_alpha=np.stack([np.ones((8,10)),np.ones((8,10))],-1).astype(np.float32)
            mono_alpha[0,0,1]=0
            path=root/'alpha.tif'
            tifffile.imwrite(path,mono_alpha,photometric='minisblack',extrasamples=['unassalpha'])
            loaded=load_source(str(path),(5,4,1),None)
            self.assertTrue(np.isnan(loaded['full'][0,0]))
            for width in (4,10):
                path=root/f'planar_{width}.tif'
                tifffile.imwrite(path,np.ones((3,8,width),np.float32),photometric='rgb',planarconfig='separate')
                self.assertEqual(load_source(str(path),(2,4,1),None)['rgb'].shape,(8,width,3))

    def test_source_aliases_and_companions_are_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'source.tif'
            source.write_bytes(b'original')
            symbolic = root/'symbolic.tif'
            symbolic.symlink_to(source)
            hard = root/'hard.tif'
            os.link(source, hard)
            for target in (source, root/'..'/root.name/'source.tif', symbolic, hard):
                with self.subTest(target=target), self.assertRaisesRegex(ValueError, 'original image'):
                    export_images(np.ones((4, 4)), {}, {}, str(target), str(source))
            companion = root/'final_preview.jpg'
            companion.symlink_to(source)
            with self.assertRaises(ValueError):
                protect_source(export_paths(root/'final.tif'), source)
            settings = root/'recipe.json'
            settings.symlink_to(source)
            with self.assertRaises(ValueError):
                write_settings(settings, source, {}, {}, {})
            self.assertEqual(source.read_bytes(), b'original')

    def test_failed_writes_preserve_existing_files_and_clean_temporaries(self):
        image = np.ones((8, 10), np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root/'final.tif'
            jpeg = root/'final_preview.jpg'
            def partial(path, *args, **kwargs):
                Path(path).write_bytes(b'partial')
                raise OSError('disk full')
            cases = [('core.export.tifffile.imwrite', dict(side_effect=partial)),
                     ('core.export.Image.Image.save', dict(side_effect=partial)),
                     ('core.export_paths.os.replace', dict(side_effect=OSError('replace failed')))]
            for name, behavior in cases:
                target.write_bytes(b'previous tiff')
                jpeg.write_bytes(b'previous jpeg')
                with self.subTest(name=name, behavior=behavior), patch(name, **behavior):
                    with self.assertRaises(OSError):
                        export_images(image, {}, {}, str(target), 'source.fits', processed=image)
                self.assertEqual(target.read_bytes(), b'previous tiff')
                self.assertEqual(jpeg.read_bytes(), b'previous jpeg')
                self.assertEqual(set(root.iterdir()), {target, jpeg})

    def test_mid_publication_failure_restores_replaced_files(self):
        image = np.ones((8, 10), np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'final.tif'
            jpeg = target.with_name('final_preview.jpg')
            target.write_bytes(b'old TIFF')
            jpeg.write_bytes(b'old JPEG')
            replace = os.replace

            def fail_second(source, destination):
                if destination == jpeg:
                    raise OSError('JPEG publication failed')
                return replace(source, destination)

            with patch('core.export_paths.os.replace', side_effect=fail_second):
                with self.assertRaisesRegex(OSError, 'JPEG publication failed'):
                    export_images(image, {}, {}, str(target), 'source.fits')
            self.assertEqual(target.read_bytes(), b'old TIFF')
            self.assertEqual(jpeg.read_bytes(), b'old JPEG')
            self.assertEqual(set(Path(tmp).iterdir()), {target, jpeg})

    def test_late_failure_or_cancellation_publishes_no_companions(self):
        image = np.ones((8, 10), np.float32)
        for outcome in ('write failure', 'cancel', 'collision'):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root/'final.tif'
                companion = root/'final_sources'
                cancel = Event()

                def progress(_, label):
                    if label == 'Writing JPEG':
                        if outcome == 'cancel':
                            cancel.set()
                        elif outcome == 'collision':
                            companion.mkdir()

                def save(*args, **kwargs):
                    if outcome == 'write failure':
                        raise OSError('JPEG write failed')

                expected = {'write failure': OSError, 'cancel': ProcessingCancelled,
                            'collision': FileExistsError}[outcome]
                with cancellation_scope(cancel, check_at_exit=False), patch('core.export.Image.Image.save', side_effect=save):
                    with self.assertRaises(expected):
                        export_images(image, {}, {}, str(target), 'source.fits',
                                      export_linear=True, progress=progress)
                self.assertEqual(set(root.iterdir()), {companion} if outcome == 'collision' else set())

    def test_failed_rollback_retains_and_reports_recovery_copy(self):
        image = np.ones((8, 10), np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root/'final.tif'
            jpeg = root/'final_preview.jpg'
            target.write_bytes(b'old TIFF')
            jpeg.write_bytes(b'old JPEG')
            replace = os.replace

            def fail_publication_and_restore(source, destination):
                if destination == jpeg or source.parent.name.startswith('.eclipse-recovery-'):
                    raise OSError('simulated failure')
                return replace(source, destination)

            with patch('core.export_paths.os.replace', side_effect=fail_publication_and_restore):
                with self.assertRaisesRegex(OSError, 'recovery copies in') as error:
                    export_images(image, {}, {}, str(target), 'source.fits')
            recovery, = root.glob('.eclipse-recovery-*')
            self.assertIn(str(recovery), str(error.exception))
            self.assertEqual((recovery/target.name).read_bytes(), b'old TIFF')
            self.assertEqual(jpeg.read_bytes(), b'old JPEG')

    def test_unsupported_tiff_photometric_does_not_fall_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            for photometric in ('miniswhite', 'palette'):
                path = Path(tmp)/(photometric+'.tif')
                options = dict(colormap=np.zeros((3, 256), np.uint16)) if photometric == 'palette' else {}
                tifffile.imwrite(path, np.arange(16, dtype=np.uint8).reshape(4, 4),
                                 photometric=photometric, **options)
                with patch('gui.background_tasks.cv2.imread') as fallback:
                    with self.assertRaisesRegex(ValueError, 'Unsupported TIFF photometric'):
                        load_source(str(path), (2, 2, 1), None)
                    fallback.assert_not_called()

    def test_supported_tiffs_preserve_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            for photometric, shape in [('minisblack', (4, 5)), ('rgb', (4, 5, 3))]:
                image = np.ones(shape, np.float32)
                image[0, 0] = np.nan
                path = Path(tmp)/(photometric+'.tif')
                tifffile.imwrite(path, image, photometric=photometric)
                result = load_source(str(path), (2, 2, 1), None)
                self.assertTrue(np.isnan(result['full'][0, 0]))
                np.testing.assert_allclose(result['full'][1:], 1)
