import unittest
import numpy as np
from core.filters import fnrgf_normalize, FilterWorker


class FNRGFTests(unittest.TestCase):
    def test_irregular_edges_preserve_empty_bins_and_stable_order(self):
        from core.radial_continuous import radial_groups

        r = np.array([[1., 8., 2., np.nan, 3.], [1.5, 1., 6., 3., np.inf]])
        mask = np.ones(r.shape, bool)
        mask[0, 4] = False
        edges = np.array([1., 2., 2.5, 3., 6., 8., 8.5, 10.])
        counts, cuts, positions = radial_groups(r, mask, edges=edges, block_size=3)
        np.testing.assert_array_equal(counts, [3, 1, 0, 1, 1, 1, 0])
        np.testing.assert_array_equal(cuts, [0, 3, 4, 4, 5, 6, 7, 7])
        np.testing.assert_array_equal(positions, [0, 5, 6, 2, 8, 7, 1])

    def test_distinct_statistics_and_targets_across_bin_edges(self):
        angles = np.tile((np.arange(8)+.5)*np.pi/4, (6, 1))
        radii = np.broadcast_to(np.array([1., 1.5, 1.5, 3., 3., 5.])[:, None], angles.shape)
        image = np.broadcast_to(np.array([1., 2., 6., 10., 14., 15.])[:, None], angles.shape)
        samples = np.ones(angles.shape, bool)
        samples[:, 0] = False
        targets = ~samples
        actual = fnrgf_normalize(image, radii, angles, [1., 2., 3., 5.], order=2, segments=8,
                                 sample_valid=samples, target_valid=targets,
                                 mean_attenuation_range=(1., 1.), std_attenuation_range=(1., 1.))
        self.assertTrue(np.isnan(actual[samples]).all())
        np.testing.assert_allclose(actual[:, 0], [np.nan, -1., 1., -1., 1., np.nan])

    def test_partial_annuli_fit_observed_sectors_without_zero_padding(self):
        phi=(np.arange(64)+.5)*2*np.pi/64
        mean=10+2*np.cos(phi)+.5*np.sin(2*phi)
        width=2+.2*np.cos(phi)
        image=np.stack([mean-width,mean+width])
        angles=np.broadcast_to(phi,image.shape);radii=np.full(image.shape,1.5)
        kw=dict(order=6,segments=64,mean_attenuation_range=(1,1),std_attenuation_range=(1,1))
        full=fnrgf_normalize(image,radii,angles,[1,2],**kw)
        for count in (32,8):
            valid=np.broadcast_to(np.arange(64)<count,image.shape)
            for scale in (1e-25,1.,1e25):
                with self.subTest(sectors=count,scale=scale):
                    partial=fnrgf_normalize(np.where(valid,image*scale,np.nan),radii,angles,[1,2],**kw)
                    np.testing.assert_allclose(partial[valid],full[valid],atol=1e-9)
                    self.assertTrue(np.isnan(partial[~valid]).all())
        sparse=np.where(np.broadcast_to(np.arange(64)<2,image.shape),image,np.nan)
        self.assertTrue(np.isnan(fnrgf_normalize(sparse,radii,angles,[1,2],**kw)).all())

    def test_width_floor_bounds_high_order_amplification_in_input_units(self):
        n = 64
        phi = (np.arange(n) + .5) * 2 * np.pi / n
        widths = np.random.default_rng(7).lognormal(-2, 2, n)
        image = np.stack([100 - widths, 100 + widths])
        angles = np.broadcast_to(phi, image.shape)
        radii = np.full(image.shape, 1.5)
        for order in (20, 21, 22):
            kwargs = dict(order=order, segments=n, width_floor_fraction=.05)
            out = fnrgf_normalize(image, radii, angles, [1, 2], **kwargs)
            self.assertTrue(np.isfinite(out).all())
            # Fourier mean is constant here: attenuation[1] = 1 - 1/order.
            numerator = image - 100 * (1 - 1 / order)
            bound = np.abs(numerator) / (.05 * np.median(widths))
            self.assertTrue(np.all(np.abs(out) <= bound + 1e-8))
            scaled = fnrgf_normalize(image * 65535, radii, angles, [1, 2], **kwargs)
            np.testing.assert_allclose(scaled, out, rtol=1e-9, atol=1e-8)

    def test_direct_reference_and_angular_width(self):
        # One complete annulus, with controlled mean and width in each sector.
        n, order = 16, 3
        phi = (np.arange(n)+.5)*2*np.pi/n
        mean = 10+2*np.cos(phi)
        width = 2+.8*np.sin(phi)
        image = np.stack([mean-width, mean+width])
        angles = np.broadcast_to(phi, image.shape)
        radii = np.full(image.shape, 1.5)
        attenuation = np.linspace(1, 0, order+1)
        profiles = []
        for values in (mean, width):
            profile = np.full(n, values.mean()*attenuation[1])
            for k in range(1, order+1):
                ak = 2/n*np.sum(values*np.cos(k*phi))*attenuation[k]
                bk = 2/n*np.sum(values*np.sin(k*phi))*attenuation[k]
                profile += ak*np.cos(k*phi)+bk*np.sin(k*phi)
            profiles.append(profile)
        expected = (image-profiles[0])/profiles[1]
        actual = fnrgf_normalize(image, radii, angles, [1,2], order=order, segments=n)
        np.testing.assert_allclose(actual, expected, atol=1e-12)
        self.assertGreater(np.ptp(profiles[1]), .5)

    def test_cutoff_all_coefficients(self):
        a = np.arange(32).reshape(2,16)
        theta = np.broadcast_to((np.arange(16)+.5)*2*np.pi/16, a.shape)
        out = fnrgf_normalize(a, np.full(a.shape,1.5), theta, [1,2], order=3, segments=16, cutoff=4)
        np.testing.assert_allclose(out, a)
        partial=np.where(np.broadcast_to(np.arange(16)<2,a.shape),a,np.nan)
        out=fnrgf_normalize(partial,np.full(a.shape,1.5),theta,[1,2],order=3,segments=16,cutoff=4)
        np.testing.assert_array_equal(out,partial)

    def test_domain_and_local_limb_protection(self):
        yy,xx = np.indices((101,101))
        r = np.hypot(xx-50,yy-50)/20
        a = (100+xx+yy*.3).astype(np.float32)
        worker = FilterWorker()
        args = (a,100,3,16,0,10,20,4,50,50,20)
        out = worker.run_fnrgf_native(*args)
        masked = worker.run_fnrgf_native(*args,apply_mask=100)
        outside = (r <= 1) | (r >= 2)
        np.testing.assert_array_equal(out[outside],a[outside])
        np.testing.assert_array_equal(masked[r>=1.05],out[r>=1.05])
        self.assertTrue(np.isfinite(out).all())

    def test_core_fill_and_invalid_sampling(self):
        a=np.ones((3,3))
        out=fnrgf_normalize(a,a,np.zeros_like(a),[1,2],order=1,segments=4)
        self.assertTrue(np.isnan(out).all())
        with self.assertRaises(ValueError):
            fnrgf_normalize(a,a,a,[1,2],order=3,segments=4)


if __name__ == '__main__':
    unittest.main()
