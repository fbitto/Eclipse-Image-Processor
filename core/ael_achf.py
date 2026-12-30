"""AEL isotropic and angular ACHF variants. Copyright (c) 2026 Pere Guerra Serra.

Adapted from AEL filterbank.py and filters.py, classic 1.4.1 (17029c9) and unbiased 1.6.1 (13d946a4) (MIT; docs/third-party/AEL-MIT.txt).
Log-luminance radial spline or angular residual, outer Gaussian and AEL
MAD/tanh encoding. Missing/nonpositive samples never enter the operator.
"""
from .ael_edges import chain_profile, normalized_gaussian_fit
from .radial_continuous import radial_groups, sample_blocks
import cv2
import numpy as np
from scipy.interpolate import LSQUnivariateSpline
from types import SimpleNamespace
from .cancellation import check_cancelled
from .parallelism import filter_budget, filter_cpu_budget, map_in_threads

# The fitpack spline evaluation holds the GIL (about 16 ns per sample); evaluating it over
# chunks of rows of at most this many samples keeps every hold to a few milliseconds.
SPLINE_CHUNK_SAMPLES = 1 << 18
ANGULAR_WORKERS = 4

def _blur(a: np.ndarray, sigma: float) -> np.ndarray:
    k = int(2 * np.ceil(4.0 * sigma) + 1)
    return cv2.GaussianBlur(a, (k, k), sigmaX=sigma, sigmaY=sigma, borderType=cv2.BORDER_CONSTANT)


def gaussian(a: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur with zero borders; large sigmas are computed on a decimated grid (fast, accurate
    for smooth backgrounds).  Input must be finite."""
    a = np.ascontiguousarray(a, dtype=np.float32)
    if sigma <= 0:
        return a.copy()
    if sigma < 12:
        return _blur(a, sigma)
    f = int(2 ** np.floor(np.log2(sigma / 4.0)))
    h, w = a.shape
    H, W = -(-h // f) * f, -(-w // f) * f
    p = np.zeros((H, W), np.float32)
    p[:h, :w] = a
    small = p.reshape(H // f, f, W // f, f).mean(axis=(1, 3))
    s_small = np.sqrt(max(sigma ** 2 - (f ** 2 - 1) / 12.0, 1e-6)) / f
    small = _blur(small, s_small)
    big = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)
    return big[:h, :w]


def normalized_gaussian(img: np.ndarray, valid: np.ndarray | None, sigma: float,
                        min_support: float = 0.25, return_support: bool = False):
    """Normalised-convolution Gaussian: mean of the *observed* pixels around each pixel.

    ``NaN`` where the local fraction of data (``G*m``) is below ``min_support`` or where the pixel
    itself has no data.
    """
    a = np.asarray(img, dtype=np.float32)
    m = np.isfinite(a) if valid is None else (valid.astype(bool) & np.isfinite(a))
    out = gaussian(np.where(m, a, 0.0), sigma)
    den = gaussian(m, sigma)
    out /= np.maximum(den, 1e-12)
    out[~(m & (den >= min_support))] = np.nan
    return (out, den) if return_support else out


def radial_log_residual(luminance, valid, geometry, statistics=None, *, revised=False, edges='classic'):
    """Subtract a smooth cubic spline in ln r BEFORE isotropic high-pass.

    Ring medians are observations for a smooth fit, never a stepwise image to
    subtract. An off-centre Moon or a rectangular boundary cannot introduce a
    discontinuity in this profile. Bias from partial coverage can remain. No output is produced outside observed data.

    The spline is evaluated over chunks of rows (same values), with a
    cancellation point between chunks, so the GUI thread never waits long.
    """
    if edges == 'unbiased':
        revised = False  # The AEL chain uses mean log radii even with a local display curve.
    a = np.asarray(luminance, np.float32)
    m = valid & np.isfinite(a) & (a>0)
    r = geometry.radius_map()
    m &= r>0
    observed=m
    if statistics is not None:m=m & np.asarray(statistics,bool)
    if m.sum()<64: raise ValueError('not enough positive observed pixels for radial profile')
    cnt, cuts, pos = radial_groups(r, m, 1.)
    bins = np.flatnonzero(cnt >= 12)
    if len(bins) < 8:
        raise ValueError('radial spline needs at least eight populated annuli')
    values = np.log(a.ravel()[pos])
    radii = r.ravel()
    med = np.empty(len(bins), np.float32)
    lr = np.empty(len(bins))
    for j, i in enumerate(bins):
        check_cancelled()
        sl = slice(cuts[i], cuts[i+1])
        med[j] = np.median(values[sl])
        # Compatibility uses the mean log radius in stable pixel order.
        logs = np.log(radii[pos[sl]].astype(np.float64))
        lr[j] = np.median(logs) if revised else np.mean(logs)
    chain = {}
    if edges == 'unbiased':
        bins, med, lr, chain = chain_profile(values, pos, a.shape[1], geometry, cuts, bins, med, lr)
        centre = float(np.median(med))
        med = med.astype(np.float64) - centre
    elif edges != 'classic':
        raise ValueError('Unknown ACHF edge algorithm')
    candidates=np.log(geometry.sun_radius_px*np.array([1.03,1.06,1.10,1.15,1.22,1.32,1.45,1.65,1.95,2.4,3,3.8,4.8,6]))
    knots=[v for v in candidates if lr[3]<v<lr[-4]]
    # Avoid overparameterised/singular splines on small images, preserving a
    # smooth cubic (never falling back to unsmoothed ring medians).
    while True:
        try:
            fit=LSQUnivariateSpline(lr,med,knots,w=np.sqrt(cnt[bins]),k=3)
            break
        except ValueError:
            if not knots: raise
            knots=knots[::2] if len(knots)>1 else []
    low, high = np.exp(lr[0]), np.exp(lr[-1])
    if revised:
        # Fit representatives are not support boundaries.
        low = float(np.min(radii[pos[cuts[bins[0]]:cuts[bins[0]+1]]]))
        high = float(np.max(radii[pos[cuts[bins[-1]]:cuts[bins[-1]+1]]]))
    del pos, values
    out=np.empty(a.shape,np.float32)
    rows=max(1,SPLINE_CHUNK_SAMPLES//max(1,a.shape[1]))
    for y0 in range(0,a.shape[0],rows):
        check_cancelled()
        y1=min(a.shape[0],y0+rows)
        mm = m[y0:y1]
        if statistics is not None:
            rings = np.floor(r[y0:y1]).astype(int)
            supported = (rings < len(cnt)) & (cnt[np.minimum(rings, len(cnt)-1)] >= 12)
            mm = mm | (observed[y0:y1] & supported)
        ln=np.zeros(mm.shape,np.float32); ln[mm]=np.log(a[y0:y1][mm])
        profile=fit(np.log(np.clip(r[y0:y1],low,high)))
        if edges == 'unbiased':
            ln = ln.astype(np.float64) - centre
        out[y0:y1]=np.where(mm,ln-profile,np.nan)
    return out,dict(method='cubic spline in ln r fitted to annular log-luminance medians',
                    knots_rsun=(np.exp(knots)/geometry.sun_radius_px).tolist(),
                    revised=revised,**chain,annuli=len(bins),fit_rms=float(np.sqrt(np.mean((med-fit(lr))**2))))


def achf_isotropic(luminance, valid, geometry, *, sigmas=(1,2,4,8,16), outer_sigma=1.5, statistics=None, revised=False, edges='classic', shared_profile=None):
    """Mean over the bands of (residual - normalised Gaussian).

    Up to two means run concurrently. Accumulate in band order to keep
    the serial floating-point result.
    """
    check_cancelled()
    def profile():
        return radial_log_residual(luminance, valid, geometry, statistics=statistics,
                                   revised=revised, edges=edges)

    residual, info = profile() if shared_profile is None else shared_profile((edges, revised), profile)
    gaussian_mean = normalized_gaussian_fit if edges == 'unbiased' else normalized_gaussian
    m=np.isfinite(residual)
    detail=np.zeros(residual.shape,np.float32)
    # Unbiased fits use the worker budget within one scale at a time.
    sigmas = list(sigmas)
    in_flight = 2 if edges == 'classic' and filter_cpu_budget() >= 2 else 1
    per_scale = max(1, filter_cpu_budget() // in_flight)
    def smooth(s):
        check_cancelled()
        with filter_budget(per_scale):
            return gaussian_mean(residual,m,s,min_support=.01)
    for first in range(0, len(sigmas), in_flight):
        group = sigmas[first:first+in_flight]
        for mean in map_in_threads(smooth,group,workers=in_flight):
            detail += (residual-mean)/len(sigmas)
            del mean
    check_cancelled()
    if outer_sigma:
        detail=gaussian_mean(detail,m,outer_sigma,min_support=.01)
    detail[~m]=np.nan
    return detail,dict(**info,sigmas_px=list(sigmas),outer_sigma_px=outer_sigma)


def display_detail(detail, valid, *, noise_floor=1e-5, scale_region=None, statistics=None):
    good=valid & np.isfinite(detail)
    if not good.any(): raise ValueError('filter produced no observed values')
    samples=good if statistics is None else good & np.asarray(statistics,bool)
    if not samples.any():raise ValueError('No supported display statistics')
    sel=samples if scale_region is None or (samples & scale_region).sum()<1000 else samples & scale_region
    median=float(np.median(detail[sel]))
    scale=max(float(1.4826*np.median(np.abs(detail[sel]-median))),noise_floor)
    return np.where(good,.5+.5*np.tanh(detail/(2.5*scale)),np.nan).astype(np.float32),dict(scale=scale,tanh=2.5)


def display_detail_rings(detail, valid, geometry, *, width_px=2., min_count=50, smooth=3, noise_floor=1e-5, sparse_spread=False, statistics=None):
    """Map signed detail to a display layer with a level and a spread measured ring by ring (issue #9, Edu).

    Median and 1.4826·MAD in annuli of ``width_px`` around the Sun (each with at least ``min_count`` pixels),
    averaged over ``smooth`` consecutive annuli and interpolated linearly in r: continuous curves, no ring staircase.
    Beyond the first and last populated annulus, the end value. Then ``0.5 + 0.5·tanh((detail - level) / (2.5·spread))``.
    sparse_spread enables a nonzero-deviation fallback for thresholded non-AEL detail;
    the default AEL display policy is unchanged.
    It keeps the high-pass detail next to the limb from saturating when one global spread is dominated by the faint
    outer field, and it equalises the contrast across radius, which is a presentation choice, as in an NRGF."""
    good=valid & np.isfinite(detail)
    if not good.any(): raise ValueError('filter produced no observed values')
    samples=good if statistics is None else good & np.asarray(statistics,bool)
    if not samples.any():raise ValueError("No supported ring display statistics")
    r=geometry.radius_map()
    cnt, cuts, pos = radial_groups(r, samples, width_px)
    sel = np.flatnonzero(cnt >= min_count)
    if len(sel)<3:                                       # too few populated annuli (a narrow wedge of data): the
        if sparse_spread:
            selected=detail[samples]
            nonzero=np.abs(selected-np.median(selected))
            nonzero=nonzero[nonzero > 0]
            if nonzero.size and np.median(np.abs(selected-np.median(selected))) == 0:
                noise_floor=max(noise_floor,float(np.median(nonzero)))
        out,info=display_detail(detail,valid,noise_floor=noise_floor,statistics=statistics)
        return out,dict(info,display='one spread for the whole image (fewer than three populated annuli)')
    radii, values = r.ravel(), detail.ravel()
    rm = np.empty(len(sel))
    med=[];mad=[]
    for index,i in enumerate(sel):
        if index % 128 == 0: check_cancelled()
        ids = pos[cuts[i]:cuts[i+1]]
        # Match the sequential float64 additions of weighted bincount.
        rm[index] = np.cumsum(radii[ids], dtype=np.float64)[-1] / cnt[i]
        seg = values[ids].astype(np.float64)
        md = np.median(seg)
        spread=1.4826*np.median(np.abs(seg-md))
        if sparse_spread and spread == 0:
            nonzero=np.abs(seg-md)
            nonzero=nonzero[nonzero > 0]
            spread=float(np.median(nonzero)) if nonzero.size else 0.
        med.append(md); mad.append(spread)
    del ids, pos
    med,mad=np.array(med),np.array(mad)
    if smooth>1:
        ker=np.ones(smooth); norm=np.convolve(np.ones(len(med)),ker,'same')
        med=np.convolve(med,ker,'same')/norm; mad=np.convolve(mad,ker,'same')/norm
    out = np.empty(detail.shape, np.float32)
    for rows in sample_blocks(len(r), 256):
        level = np.interp(r[rows], rm, med).astype(np.float32)
        spread = np.maximum(np.interp(r[rows], rm, mad), noise_floor).astype(np.float32)
        out[rows] = np.where(good[rows], .5+.5*np.tanh((detail[rows]-level)/(np.float32(2.5)*spread)), np.nan)
    return out,dict(display='level and spread per ring',ring_width_px=width_px,ring_min_count=min_count,
                    ring_smooth_annuli=smooth,display_annuli=int(len(sel)),tanh=2.5)


def signed_detail_layer(detail, valid, scale, gain=1., *, curve='tanh'):
    """Fixed, zero-centered display in stated detail units; no fitted annular levels/spreads."""
    if not np.isfinite([scale,gain]).all() or scale<=0 or not 0<=gain<=5:
        raise ValueError('Signed detail needs a positive scale and gain in [0,5]')
    if np.ndim(detail)!=2 or not np.size(detail) or np.shape(valid)!=np.shape(detail):
        raise ValueError('Signed detail requires nonempty matching 2D data and validity')
    if curve not in ('tanh','algebraic'):raise ValueError('Unknown signed detail curve')
    good=np.asarray(valid,bool)&np.isfinite(detail)
    if curve=='algebraic':
        numerator=gain*np.where(good,detail,0).astype(float)
        encoded=np.where(good,.5+.5*numerator/np.hypot(2.5*scale,numerator),np.nan).astype(np.float32)
        return encoded,dict(display='bounded signed algebraic contrast',center=0.,scale=float(scale),denominator=2.5,gain=float(gain),gain_inside_curve=True,formula='0.5 + 0.5*z/hypot(1,z); z=gain*detail/(2.5*scale)')
    encoded = np.multiply(gain, detail, dtype=float)
    encoded /= 2.5*scale
    np.tanh(encoded, out=encoded)
    encoded *= .5
    encoded += .5
    encoded[~good] = np.nan
    return encoded.astype(np.float32),dict(display='signed fixed-scale detail',center=0.,scale=float(scale),tanh=2.5,gain=float(gain),gain_inside_tanh=True)


BOUNDED_CONTRAST_LIMITS = {'ael_iso_01':2., 'ael_iso_04':4., 'ael_angular_4':4.}


AEL_PRESETS = {
    'ael_iso_01': dict(sigmas=(2.,4.,8.,16.,32.), outer_sigma=3., strength=100),
    'ael_iso_04': dict(sigmas=(1.,2.,4.,8.,16.), outer_sigma=1.5, strength=100),
    'ael_angular_4': dict(angular_sigma=1., outer_sigma=4., strength=100),
}


def ael_achf_layer(image, cx, cy, radius, valid=None, scale=1.,
                   variant='ael_iso_04', parameters=None, statistics=None, revised=False, *, shared_profile=None):
    """AEL encoded Overlay layer; scales are native pixels times target/full scale."""
    a = np.asarray(image, dtype=np.float32)
    if a.ndim != 2 or not a.size:
        raise ValueError('AEL ACHF needs a nonempty 2D image')
    if not np.isfinite([cx, cy, radius, scale]).all() or radius <= 0 or scale <= 0:
        raise ValueError('AEL ACHF needs finite geometry and positive radius/scale')
    mask = np.isfinite(a) & (a > 0)
    if valid is not None:
        valid = np.asarray(valid, dtype=bool)
        if valid.shape != a.shape:
            raise ValueError('AEL ACHF validity must match image')
        mask &= valid
    if statistics is not None and np.shape(statistics)!=a.shape:
        raise ValueError("AEL statistics mask must match image")
    if variant not in AEL_PRESETS:
        raise ValueError('Unknown AEL ACHF variant')
    settings = dict(AEL_PRESETS[variant])
    settings.update(parameters or {})
    encoding=settings.get('encoding','normalization')
    if encoding not in ('normalization','bounded'):raise ValueError('Unknown AEL ACHF contrast mapping')
    contrast=settings.get('contrast',BOUNDED_CONTRAST_LIMITS[variant])
    if encoding=='bounded' and (not np.isfinite(contrast) or not 1<=contrast<=BOUNDED_CONTRAST_LIMITS[variant]):
        raise ValueError(f'Bounded {variant} contrast must be in [1,{BOUNDED_CONTRAST_LIMITS[variant]:g}]')
    edges = settings.get('edges', 'classic') if variant != 'ael_angular_4' else 'classic'
    profile_revised = edges == 'classic' and (revised or encoding == 'bounded')
    outer = float(settings['outer_sigma'])
    if not np.isfinite(outer) or not 0 <= outer <= 64:
        raise ValueError('AEL outer sigma must be in [0,64] native pixels')
    def radial_geometry():
        y = (np.arange(a.shape[0], dtype=float)-cy)[:, None]
        x = (np.arange(a.shape[1], dtype=float)-cx)[None, :]
        r = np.hypot(x, y).astype(np.float32)
        return SimpleNamespace(sun_xy=(cx,cy), sun_radius_px=radius, radius_map=lambda: r)

    if variant == 'ael_angular_4':
        angular = float(settings['angular_sigma'])
        if not np.isfinite(angular) or not .1 <= angular <= 30:
            raise ValueError('AEL angular sigma must be in [0.1,30] degrees')
        logged = np.where(mask,np.log(np.maximum(a,1e-30)),np.nan)
        detail = angular_highpass(logged,mask,cx,cy,radius,angular)
        del logged
        if outer:
            detail = normalized_gaussian(detail,np.isfinite(detail),outer*scale,min_support=.01)
        info = dict(angular_sigma=angular, native_outer_sigma=outer)
    else:
        geometry = radial_geometry()
        sigmas = np.asarray(settings['sigmas'],dtype=float)
        if sigmas.shape != (5,) or not np.isfinite(sigmas).all() or np.any(sigmas<=0) or np.any(sigmas>128):
            raise ValueError('AEL isotropic needs five positive sigmas, at most 128 native pixels')
        target_sigmas=scale*sigmas
        resolved=np.ones(len(sigmas),bool) if scale >= 1 else target_sigmas >= .5
        detail, info = achf_isotropic(a, mask, geometry,
                                     sigmas=tuple(target_sigmas[resolved]), outer_sigma=outer*scale,statistics=statistics,revised=profile_revised,edges=edges,
                                     shared_profile=shared_profile)
        info['omitted_sigmas_px']=target_sigmas[~resolved].tolist()
        info.update(native_sigmas=sigmas.tolist(), native_outer_sigma=outer)
    if encoding=='bounded':
        layer,display=signed_detail_layer(detail,mask,.05,float(contrast),curve='algebraic')
        display.update(scale_units='natural-log intensity contrast',operator_revision='EIP bounded AEL ACHF 2026-11-08',radial_profile='AEL chain' if edges == 'unbiased' else 'revised' if variant!='ael_angular_4' else 'not used')
    elif revised:
        layer,display=signed_detail_layer(detail,mask,.05)
        display['scale_units']='natural-log intensity contrast'
    else:
        if variant == 'ael_angular_4':
            geometry = radial_geometry()
        layer, display = display_detail_rings(detail, mask, geometry, width_px=2.*scale,statistics=statistics)
    version, commit = '1.4.1', '17029c9284748c087adcd0d40241f7e3faf8d778'
    if edges == 'unbiased':
        version, commit = '1.6.1', '13d946a4bdc28e4944c6a3ed5fc36fefcc5f7153'
        info['edges'] = edges
    return layer, dict(info, **display, variant=variant, target_scale=scale, upstream_version=version, upstream_commit=commit,
                       support_mode='experimental statistics separation' if statistics is not None else 'compatibility')


def apply_ael_achf(image, strength, cx, cy, radius, valid=None, scale=1.,
                   variant='ael_iso_04', parameters=None, revised=False):
    """Blend AEL's Overlay in normalized input units; preserve excluded samples."""
    a = np.asarray(image, dtype=np.float32)
    if not np.isfinite(strength) or not 0 <= strength <= 100:
        raise ValueError('AEL ACHF strength must be in [0, 100]')
    if strength == 0:
        return a.copy()
    layer, _ = ael_achf_layer(a, cx, cy, radius, valid, scale, variant, parameters,revised=revised)
    use = np.isfinite(layer)
    low, high = float(a[use].min()), float(a[use].max())
    if high == low:
        return a.copy()
    base = (a[use]-low)/(high-low)
    blend = np.where(base <= .5, 2*base*layer[use],
                     1-2*(1-base)*(1-layer[use]))
    result = a.copy()
    result[use] = a[use]+strength/100*(blend-base)*(high-low)
    return result


def angular_highpass(image, mask, cx, cy, radius, sigma_deg):
    """AEL's linear polar angular residual, tiled to bound temporary memory.

    PA sampling, complete bilinear support and inverse mapping follow AEL 1.3.3.
    The strips of 64 radii and of 128 image rows are independent and run on
    helper threads; each strip makes the same calls as before, so the result is
    the same, bit for bit.
    """
    from scipy.ndimage import gaussian_filter1d
    h, w = image.shape
    r0 = .5*radius
    r1 = float(np.hypot(max(cx,w-cx),max(cy,h-cy)))
    nr = int(round(r1-r0))+1
    na = int(np.ceil(2*np.pi*r1/1.5))
    if nr < 2 or max(nr,na) >= 32767:
        raise ValueError('AEL angular polar grid is too small or exceeds OpenCV limits')
    radii = np.linspace(r0,r1,nr)
    pa = (np.arange(na)+.5)*(360/na)
    direction = np.radians((-pa)%360)
    ux,uy = np.sin(direction),-np.cos(direction)
    signal = np.where(mask,image,0).astype(np.float32)
    support = mask.astype(np.float32)
    pad = min(4, na)
    values = np.empty((nr, na + 2*pad), np.float32)
    polar = values[:, pad:-pad]
    workers = min(ANGULAR_WORKERS, filter_cpu_budget())
    sigma = sigma_deg/(360/na)
    def remap(values, weights, x, y):
        kw = dict(borderMode=cv2.BORDER_CONSTANT,borderValue=0.)
        observed = cv2.remap(weights,x,y,cv2.INTER_LINEAR,**kw)
        samples = cv2.remap(values,x,y,cv2.INTER_LINEAR,**kw)
        return np.where(observed>=.9999,samples,np.nan).astype(np.float32)
    def forward(first):
        check_cancelled()
        rs = radii[first:first+64,None]
        x = (cx+rs*ux).astype(np.float32)
        y = (cy+rs*uy).astype(np.float32)
        samples = remap(signal,support,x,y)
        ok = np.isfinite(samples)
        num = gaussian_filter1d(np.where(ok,samples,0),sigma,axis=1,mode='wrap')
        den = gaussian_filter1d(ok.astype(np.float32),sigma,axis=1,mode='wrap')
        smooth = np.where(ok & (den>=.3),num/np.maximum(den,1e-12),np.nan)
        polar[first:first+len(rs)] = samples-smooth
    map_in_threads(forward, range(0,nr,64), workers)
    del signal, support
    check_cancelled()
    # Wrap the angular seam in place and keep the original bilinear support.
    values[:, :pad] = polar[:, -pad:]
    values[:, -pad:] = polar[:, :pad]
    weights = np.empty_like(values)
    for first in range(0, nr, 64):
        check_cancelled()
        rows = values[first:first+64]
        weights[first:first+64] = np.isfinite(rows)
        np.nan_to_num(rows, copy=False)
    output = np.full(image.shape,np.nan,np.float32)
    def inverse(first):
        check_cancelled()
        y = (np.arange(first,min(h,first+128))-cy)[:,None]
        x = (np.arange(w)-cx)[None,:]
        r = np.hypot(x,y)
        pa = (-np.degrees(np.arctan2(x,-y)))%360
        ri = ((r-r0)/(r1-r0)*(nr-1)).astype(np.float32)
        ci = (pa/(360/na)-.5+4).astype(np.float32)
        output[first:first+len(y)] = remap(values,weights,ci,ri)
    map_in_threads(inverse, range(0,h,128), workers)
    check_cancelled()
    output[~mask] = np.nan
    return output
