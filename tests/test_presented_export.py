"""Presented display exports and separate full-precision working sources."""
from pathlib import Path
import tempfile
import unittest
import numpy as np
import tifffile
from PIL import Image
from psd_tools import PSDImage
from psd_tools.constants import BlendMode, Resource
from core.export import export_images

class PresentedExportTests(unittest.TestCase):
    def test_author_stack_order_matches_preview_tiff_and_psb(self):
        from unittest.mock import patch
        from core.colour import set_luminosity
        from core.filters import FilterWorker
        from core.layer_engine import LayerEngine, engine_for, requests
        from core.layer_export import to_u16
        from gui.background_tasks import render_snapshot

        expected = [
            ('nrgf', None, 'NRGF_Multiply'),
            ('fnrgf', None, 'FNRGF_Multiply'),
            ('rhef', None, 'RHEF_Overlay'),
            ('mgn', None, 'MGN_Overlay'),
            ('achf', 'adaptive', 'ACHF_ADAPTIVE_Overlay'),
            ('achf', 'ael_iso_01', 'ACHF_AEL_ISO_01_Overlay'),
            ('achf', 'ael_iso_04', 'ACHF_AEL_ISO_04_Overlay'),
            ('achf', 'ael_angular_4', 'ACHF_AEL_ANGULAR_Overlay'),
            ('wow', None, 'WOW_Overlay'),
            ('nafe', None, 'NAFE_Overlay'),
            ('tangential', None, 'TANGENTIAL_Overlay'),
            ('larson_sekanina', None, 'LARSON_SEKANINA_LinearLight'),
        ]
        source = np.linspace(.01, 1., 64 * 48).reshape(48, 64)
        rgb = source[..., None] * np.array([1., .85, .7])
        params = dict(sx=32, sy=24, sr=5, **{name+'_enabled': True for name, _, _ in expected})
        params['achf_variants'] = {variant: {'enabled': True} for _, variant, _ in expected if variant}
        layers = {}
        for index, (name, variant, label) in enumerate(expected):
            mode = label.rsplit('_', 1)[-1].replace('LinearLight', 'Linear Light')
            layers[name, variant] = dict(image=np.full(source.shape, 17000 + 3200*index, np.uint16),
                                         alpha=np.full(source.shape, 65535, np.uint16), mode=mode, mapping={})

        def layer(engine, worker, source, params, name, variant, calculate=True):
            return layers[name, variant]

        worker = FilterWorker()
        with tempfile.TemporaryDirectory() as tmp, patch.object(LayerEngine, 'layer', layer):
            for disabled in (set(), {'fnrgf', 'ael_iso_01', 'wow'}):
                with self.subTest(disabled=disabled):
                    settings = dict(params, **{name+'_enabled': False for name in disabled if name != 'ael_iso_01'})
                    if 'ael_iso_01' in disabled:
                        settings['achf_variants'] = dict(params['achf_variants'], ael_iso_01={'enabled': False})
                    active = [(name, variant, label) for name, variant, label in expected
                              if name not in disabled and variant not in disabled]
                    self.assertEqual([(name, variant) for name, variant, *_ in requests(settings)],
                                     [(name, variant) for name, variant, _ in active])
                    job = dict(source=source, source_identity=source, params=settings, display={},
                               engine=engine_for(worker), worker=worker, rgb=rgb, colour_cache=None,
                               preview_cache=None, set_luminosity=set_luminosity, psb_preview=True,
                               psb_params=settings, psb_exposure_ev=0., native=False)
                    target = Path(tmp)/('partial.tif' if disabled else 'all.tif')
                    preview = render_snapshot(job)[0]
                    export_images(source, settings, {}, str(target), 'camera.tif',
                                  source_rgb=rgb, export_layers=True, layers_format='psb')
                    doc = PSDImage.open(target.with_name(target.stem+'_PS_layers.psb'))
                    self.assertEqual([layer.name for layer in doc][3:3+len(active)],
                                     [f"{i:02d}_{label}" for i, (_, _, label) in enumerate(active, 3)])
                    planes = doc._record.image_data.get_data(doc._record.header)
                    merged = np.stack([np.frombuffer(p, dtype='>u2').reshape(source.shape) for p in planes], axis=-1)
                    tiff = tifffile.imread(target)
                    np.testing.assert_array_equal(tiff, to_u16(preview))
                    np.testing.assert_array_equal(tiff, merged)

    def test_dse_preview_matches_tiff_and_psb_with_missing_samples(self):
        from core.colour import set_luminosity
        from core.filters import FilterWorker
        from core.layer_engine import engine_for
        from core.layer_export import to_u16
        from gui.background_tasks import render_snapshot
        y, x = np.indices((48, 64))
        source = .3 - .15*np.exp(-((x-32)/3.)**2)
        source[:3] = np.nan
        params = dict(sx=32, sy=24, sr=5)
        display = dict(dark_structure=dict(amount=.4, layers=3, iterations=2,
                                          native_shape=list(source.shape)))
        worker = FilterWorker()
        engine = engine_for(worker)
        job = dict(source=source, source_identity=source, params=params, display=display,
                   engine=engine, worker=worker, rgb=None, colour_cache=None, preview_cache=None,
                   set_luminosity=set_luminosity, psb_preview=True, psb_params=params,
                   psb_exposure_ev=0., native=False)
        with tempfile.TemporaryDirectory() as tmp:
            for colour in (False, True):
                with self.subTest(rgb=colour):
                    rgb = source[..., None]*np.array([1., .85, .7]) if colour else None
                    job.update(rgb=rgb, calibrate=False)
                    preview = render_snapshot(job)[0]
                    target = Path(tmp)/f'dse_{colour}.tif'
                    export_images(source, params, display, str(target), 'camera.fits',
                                  source_rgb=rgb, export_layers=True, layers_format='psb')
                    presented = tifffile.imread(target)
                    expected = preview if colour else np.repeat(preview[..., None], 3, axis=-1)
                    np.testing.assert_array_equal(presented, to_u16(expected))
                    doc = PSDImage.open(target.with_name(target.stem+'_PS_layers.psb'))
                    self.assertEqual(len([layer for layer in doc if layer.name == 'Dark structures (DSE)']), 1)
                    planes = doc._record.image_data.get_data(doc._record.header)
                    merged = np.stack([np.frombuffer(p, dtype='>u2').reshape(source.shape) for p in planes], axis=-1)
                    np.testing.assert_array_equal(presented, merged)
                    with Image.open(target.with_name(target.stem+'_preview.jpg')) as jpeg:
                        self.assertLess(np.mean(abs(np.asarray(jpeg).astype(float)-expected*255)), 3.)
                    job['show_original'] = True
                    bypass = render_snapshot(job)[0]
                    self.assertTrue(np.all(bypass[24, 32] > preview[24, 32]))
                    job['show_original'] = False

    def test_warmth_preview_matches_rgb16_tiff_psb_and_jpeg(self):
        from core.colour import neutralize_tse, set_luminosity
        from core.filters import FilterWorker
        from core.layer_engine import engine_for
        from core.layer_export import to_u16
        from gui.background_tasks import render_snapshot
        y,x = np.indices((120,160))
        radius = np.hypot(x-80,y-60)
        signal = .5*np.maximum(1-radius/40,0)**2
        rgb = np.array([.04,.08,.1]) + signal[...,None]
        source = rgb @ np.array([.299,.587,.114])
        params = dict(sx=80,sy=60,sr=5)
        background = dict(geometry=(80,60,5),radius=6.,grid=16,points=None)
        worker = FilterWorker();engine = engine_for(worker)
        reference = None
        with tempfile.TemporaryDirectory() as tmp:
            for amount in (0.,.5,1.):
                with self.subTest(warmth=amount):
                    job = dict(source=source,source_identity=source,params=params,display={},
                               engine=engine,worker=worker,rgb=rgb,colour_cache=None,preview_cache=None,
                               calibrate=True,white=1.,neutralize=neutralize_tse,set_luminosity=set_luminosity,
                               warmth=amount,warmth_background=background,psb_preview=True,
                               psb_params=params,psb_exposure_ev=0.,native=False)
                    preview = render_snapshot(job)[0]
                    target = Path(tmp)/f'warm{amount}.tif'
                    export_images(source,params,{},str(target),'camera.tif',source_rgb=rgb,
                                  calibrate_colour=True,white=1.,warmth=amount,warmth_background=background,
                                  export_layers=True,layers_format='psb')
                    presented = tifffile.imread(target)
                    self.assertEqual(presented.shape,rgb.shape)
                    self.assertEqual(presented.dtype,np.uint16)
                    np.testing.assert_array_equal(presented,to_u16(preview))
                    doc = PSDImage.open(target.with_name(target.stem+'_PS_layers.psb'))
                    current = doc[1]._channels[1].get_data(160,120,16,2)
                    if reference is None:reference = current
                    self.assertEqual(reference,current)
                    warm_layers = [layer for layer in doc if layer.name == 'Warmth - enhanced corona']
                    self.assertEqual(len(warm_layers),int(amount>0))
                    if warm_layers:self.assertTrue(warm_layers[0].has_mask())
                    planes = doc._record.image_data.get_data(doc._record.header)
                    merged = np.stack([np.frombuffer(p,dtype='>u2').reshape(source.shape) for p in planes],axis=-1)
                    np.testing.assert_array_equal(presented,merged)
                    with Image.open(target.with_name(target.stem+'_preview.jpg')) as jpeg:
                        self.assertEqual(jpeg.size,(160,120))
                        self.assertLess(np.mean(abs(np.asarray(jpeg).astype(float)-preview*255)),3.)

    def test_neutral_grade_native_preview_and_editable_psb_match_tiff(self):
        from core.background import sample_grid
        from core.colour import set_luminosity
        from core.filters import FilterWorker
        from core.layer_engine import engine_for
        from core.layer_export import to_u16
        from gui.background_tasks import render_snapshot
        y, x = np.indices((120, 160))
        r = np.hypot(x-80, y-60)
        signal = .18 * np.maximum(1-r/36, 0.)**2
        rgb = (np.array([.016, .025, .02]) + signal[..., None]*[1., .84, .61]).astype(np.float32)
        gap = ((x-78)/8)**2 + ((y-60)/5)**2 <= 1
        rgb[gap] = np.nan
        source = rgb @ np.array([.299, .587, .114], np.float32)
        params = dict(sx=80, sy=60, sr=9)
        geometry = (80,60,9)
        points = sample_grid(source.shape, geometry, 4., 10)
        background = dict(geometry=geometry, radius=4., grid=10, points=points)
        grade = dict(sky_temperature=-.7, corona_temperature=.35, sky_level=.8,
                     rgb_offsets=[.25, -.6, -.05, .92],
                     atmospheric_gradient=dict(strength=.75, angle=20))
        display = dict(neutral_grade=grade)
        worker = FilterWorker()
        job = dict(source=source, source_identity=source, params=params, display=display,
                   engine=engine_for(worker), worker=worker, rgb=rgb, colour_cache=None, preview_cache=None,
                   set_luminosity=set_luminosity, psb_preview=True, psb_params=params,
                   psb_exposure_ev=0., native=False, calibrate=False, warmth_background=background)
        neutral = render_snapshot(dict(job, display=dict(neutral_grade=dict(
            sky_temperature=0., corona_temperature=0., sky_level=1.))))
        self.assertIsNone(neutral[-1])
        self.assertLess(float(np.ptp(neutral[0][15,15])), .02)
        preview, *_, error = render_snapshot(job)
        self.assertIsNone(error)
        self.assertGreater(preview[15,15,2], preview[15,15,0])
        golden = render_snapshot(dict(job, display=dict(neutral_grade=dict(grade, sky_temperature=1.))))
        self.assertIsNone(golden[-1])
        red, green, blue = golden[0][15,15]
        self.assertGreater(red, green)
        self.assertLess(red / green, 1.3)
        self.assertLess(blue / green, .6)
        self.assertTrue(np.all(preview[gap] == 0))
        from core.neutral_grade import grade_layers
        guide = rgb.copy()
        guide[60, 88] = 0
        for _, (_, alpha) in grade_layers(preview, guide, grade, background):
            self.assertFalse(alpha[gap].any())
            self.assertEqual(alpha[60, 88], 0)
            self.assertEqual(alpha[60, 87], 65535)
            self.assertEqual(alpha[60, 89], 65535)
        missing = render_snapshot(dict(job, warmth_background=dict(background, points=[])))
        self.assertIn('exclusion radius', missing[-1])
        from unittest.mock import patch
        from core.background import fit_background
        with patch('core.neutral_grade.fit_background',
                   side_effect=[ValueError('Too few uncontaminated sky samples remain'), fit_background(
                       rgb, geometry, 4., 25, sample_grid(source.shape, geometry, 4., 25))]) as fit:
            self.assertIsNone(render_snapshot(job)[-1])
            self.assertEqual(fit.call_count, 2)
            self.assertGreater(len(fit.call_args.args[4]), len(points))
        with patch('core.neutral_grade.fit_background', side_effect=ValueError('Too few sky samples')) as fit:
            self.assertIn('Too few sky samples',
                render_snapshot(dict(job, warmth_background=dict(background, points=points[1:])))[-1])
            fit.assert_called_once()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'grade.tif'
            export_images(source, params, display, str(target), 'camera.fits', source_rgb=rgb,
                warmth_background=background, export_layers=True, layers_format='psb')
            tif = tifffile.imread(target)
            np.testing.assert_array_equal(tif, to_u16(preview))
            doc = PSDImage.open(Path(tmp)/'grade_PS_layers.psb')
            layers = [layer for layer in doc if layer.name in ('Sky grade', 'Corona grade')]
            self.assertEqual([layer.name for layer in layers], ['Sky grade', 'Corona grade'])
            for layer in layers:
                self.assertEqual(layer.blend_mode, BlendMode.LINEAR_LIGHT)
                self.assertTrue(layer.has_mask())
            planes = doc._record.image_data.get_data(doc._record.header)
            merged = np.stack([np.frombuffer(plane, dtype='>u2').reshape(source.shape) for plane in planes], axis=-1)
            np.testing.assert_array_equal(tif, merged)
            with Image.open(Path(tmp)/'grade_preview.jpg') as preview_jpeg:
                from PIL import JpegImagePlugin
                self.assertEqual(JpegImagePlugin.get_sampling(preview_jpeg), 0)
                self.assertEqual(preview_jpeg.size, (160,120))
                jpeg_pixels = np.asarray(preview_jpeg)
            tiff_target = target.with_name('tiff-layers.tif')
            export_images(source, params, display, str(tiff_target), 'camera.fits', source_rgb=rgb,
                          warmth_background=background, export_layers=True, layers_format='tiff')
            np.testing.assert_array_equal(tif, tifffile.imread(tiff_target))
            np.testing.assert_array_equal(tif, tifffile.imread(
                target.parent/'tiff-layers_PS_layers'/'REFERENCE_COMBINED.tif'))
            with Image.open(target.parent/'tiff-layers_preview.jpg') as tiff_jpeg:
                np.testing.assert_array_equal(jpeg_pixels, np.asarray(tiff_jpeg))

    def test_hdr_tiff_matches_psb_pixels_has_profile_and_keeps_float_sources(self):
        y,x=np.indices((96,128));r=np.hypot(x-64,y-48)
        a=(1e6/(np.maximum(r,1)/12)**4).astype('f4')
        a[48,64]=1e12;a[0,0]=np.nan;a[8,8]=-7
        p=dict(sx=64,sy=48,sr=12)
        before=a.copy()
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'out.tif'
            progress = []
            export_images(a,p,{},str(target),'camera.fits',export_layers=True,layers_format='psb',
                          input_state='linear', progress=lambda *event: progress.append(event))
            values, labels = zip(*progress)
            self.assertEqual(list(values), sorted(values))
            self.assertEqual(values.count(100), 1)
            self.assertEqual(progress[-1], (100, 'Export complete'))
            self.assertIn('compressing PSB planes', labels)
            self.assertIn('verifying PSB channels', labels)
            image=tifffile.imread(target)
            self.assertEqual(image.shape,(*a.shape,3));self.assertEqual(image.dtype,np.uint16)
            self.assertGreater(np.median(image[(r>14.4)&np.isfinite(a)])/65535,.02)
            with tifffile.TiffFile(target) as tif:
                self.assertEqual(tif.pages[0].tags[34675].value[16:20],b'RGB ')
            with Image.open(Path(tmp)/'out_preview.jpg') as jpeg:
                self.assertEqual(jpeg.info['icc_profile'][16:20],b'RGB ')
            doc=PSDImage.open(Path(tmp)/'out_PS_layers.psb')
            self.assertEqual(doc.image_resources.get_data(Resource.ICC_PROFILE)[16:20],b'RGB ')
            planes=doc._record.image_data.get_data(doc._record.header)
            merged=np.stack([np.frombuffer(plane,dtype='>u2').reshape(a.shape) for plane in planes],axis=-1)
            np.testing.assert_array_equal(image,merged)
            self.assertIn('16-bit',doc[1].name)
            sources=Path(tmp)/'out_sources'
            restored=tifffile.imread(sources/'camera_LINEAR_L_float32.tif')
            np.testing.assert_array_equal(restored,np.nan_to_num(a))
            self.assertEqual(restored.dtype,np.float32);self.assertEqual(restored[8,8],-7)
            mask=tifffile.imread(sources/'camera_VALID.tif')
            self.assertEqual(mask[0,0],0);self.assertEqual(mask[8,8],255)
            with tifffile.TiffFile(sources/'camera_LINEAR_L_float32.tif') as tif:
                self.assertNotIn(34675,tif.pages[0].tags)
        np.testing.assert_array_equal(a,before)

if __name__=='__main__':unittest.main()
