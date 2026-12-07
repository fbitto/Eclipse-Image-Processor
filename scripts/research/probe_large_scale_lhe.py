"""Mask-aware tiled CLAHE experiment on an existing display TIFF, not PixInsight parity."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.colour import set_luminosity


def lhe(image, valid, radius, amount=.25, contrast=1.5, bins=1024):
    """Float display luminance in [0,1]; masked histograms, interpolated tile maps.

    shortcut: square tiles of width 2*radius approximate a local neighborhood;
    use a sliding-window implementation to compare directly with PixInsight.
    Empty tiles use an identity mapping; missing samples never enter histograms.
    """
    a = np.asarray(image, dtype=np.float32)
    valid = np.asarray(valid, bool)
    if (a.ndim != 2 or valid.shape != a.shape or not a.size
            or not np.isfinite(a[valid]).all() or np.any(a[valid] < 0)
            or np.any(a[valid] > 1) or not isinstance(radius, int) or radius < 1
            or not 0 <= amount <= 1 or not np.isfinite(contrast) or contrast < 1):
        raise ValueError('Invalid display image, support or CLAHE parameters')
    if amount == 0:
        return a.copy()
    h, w = a.shape
    width = 2*radius
    ys = list(range(0, h, width)); xs = list(range(0, w, width))
    maps = np.empty((len(ys), len(xs), bins), np.float32)
    identity = np.linspace(0, 1, bins)
    indices = np.minimum((np.where(valid, a, 0)*(bins-1)).astype(np.int32), bins-1)
    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            values = indices[y:y+width, x:x+width][valid[y:y+width, x:x+width]]
            if not values.size or np.ptp(values) == 0:
                maps[iy, ix] = identity
                continue
            hist = np.bincount(values, minlength=bins).astype(float)
            limit = max(1., contrast*values.size/bins)
            clipped = np.minimum(hist, limit)
            clipped += (values.size-clipped.sum())/bins
            cdf = np.cumsum(clipped)
            maps[iy, ix] = (cdf-cdf[0])/(cdf[-1]-cdf[0])
    # Partial edge tiles use their actual centers; no padded radiance samples.
    cy = np.array([(y+min(y+width,h)-1)/2 for y in ys])
    cx = np.array([(x+min(x+width,w)-1)/2 for x in xs])
    fy = np.interp(np.arange(h), cy, np.arange(len(cy)))
    fx = np.interp(np.arange(w), cx, np.arange(len(cx)))
    x0 = fx.astype(int); x1 = np.minimum(x0+1,len(cx)-1); wx = fx-x0
    result = a.copy()
    for y in range(h):
        y0 = int(fy[y]); y1 = min(y0+1,len(cy)-1); wy = fy[y]-y0
        b = indices[y]; next_bin = np.minimum(b+1,bins-1)
        fraction = np.where(valid[y], a[y], 0)*(bins-1)-b
        def lookup(iy, ix):
            return (1-fraction)*maps[iy,ix,b]+fraction*maps[iy,ix,next_bin]
        top = (1-wx)*lookup(y0,x0)+wx*lookup(y0,x1)
        bottom = (1-wx)*lookup(y1,x0)+wx*lookup(y1,x1)
        enhanced = (1-wy)*top+wy*bottom
        result[y] = np.where(valid[y], a[y]+amount*(enhanced-a[y]), a[y])
    return result


def check():
    rng = np.random.default_rng(42)
    a = rng.random((96,128), dtype=np.float32)
    valid = np.ones(a.shape,bool); valid[20:40,30:55] = False
    bad = a.copy(); bad[~valid] = np.nan
    other = a.copy(); other[~valid] = 1e20
    result = lhe(bad,valid,16)
    np.testing.assert_array_equal(result[valid],lhe(other,valid,16)[valid])
    assert np.isnan(result[~valid]).all()
    np.testing.assert_array_equal(lhe(a,valid,16,amount=0),a)
    np.testing.assert_allclose(lhe(np.full(a.shape,.4),valid,16),.4,atol=1e-7)
    assert np.isfinite(result[valid]).all() and result[valid].min() >= 0 and result[valid].max() <= 1
    x = np.linspace(.2,.5,512)[None,:]
    flat = np.broadcast_to(x,(512,512)).copy().astype('f4')
    noisy = np.clip(flat+rng.normal(0,.002,flat.shape),0,1).astype('f4')
    support = np.ones(flat.shape,bool)
    return [dict(radius=r,noise_response_ratio=float(np.std(lhe(noisy,support,r)-lhe(flat,support,r))/np.std(noisy-flat)),
                 gradient_RMS_change=float(np.sqrt(np.mean((lhe(flat,support,r)-flat)**2)))) for r in (64,128,256)]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',type=Path,required=True)
    parser.add_argument('--valid',type=Path,required=True)
    parser.add_argument('--recipe',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    synthetic = check()
    args.out.mkdir(parents=True,exist_ok=False)
    before = digest(args.image)
    with tifffile.TiffFile(args.image) as tif:
        tag = tif.pages[0].tags.get(34675)
        profile = None if tag is None else tag.value
        rgb = tif.asarray().astype(np.float32)/65535.
    valid = tifffile.imread(args.valid)>0
    assert rgb.shape == (*valid.shape,3)
    settings = json.loads(args.recipe.read_text())['settings']
    cx,cy,r = (float(settings['geometry'][k]) for k in ('x','y','r'))
    lum = rgb@np.array([.30,.59,.11],np.float32)
    h,w = lum.shape
    crops = [(int(cx+r-128),int(cy-256),'inner-limb'),
             (int(cx+2*r),int(cy-256),'streamers'),(w-600,80,'sky')]
    panels = [Image.new('RGB',(1400,225),(20,20,20)),Image.new('RGB',(2048,3*550),(20,20,20))]
    rows = []
    yy,xx = np.ogrid[:h,:w]; distance = np.hypot(xx-cx,yy-cy)
    corona = valid&(distance>1.2*r)&(distance<4*r)
    sky = valid&(distance>5*r)
    for col,radius in enumerate((0,64,128,256)):
        start = time.monotonic()
        enhanced = lum if radius == 0 else lhe(lum,valid,radius)
        output = rgb if radius == 0 else set_luminosity(rgb,enhanced)
        output[~valid] = rgb[~valid]
        assert np.isfinite(output).all() and output.min() >= 0 and output.max() <= 1
        np.testing.assert_array_equal(output[~valid],rgb[~valid])
        label = 'baseline' if radius == 0 else f'LHE radius {radius}'
        if radius:
            tifffile.imwrite(args.out/f'lhe-radius-{radius}.tif',np.rint(output*65535).astype('u2'),
                             photometric='rgb',metadata=None,iccprofile=profile)
        view = Image.fromarray(np.rint(output*255).astype('u1'))
        thumb = view.copy(); thumb.thumbnail((350,410))
        panels[0].paste(thumb,(350*col,35))
        ImageDraw.Draw(panels[0]).text((350*col+8,8),label,fill='white')
        for row,(x,y,name) in enumerate(crops):
            x=max(0,min(x,w-512)); y=max(0,min(y,h-512))
            panels[1].paste(view.crop((x,y,x+512,y+512)),(col*512,row*550+30))
            ImageDraw.Draw(panels[1]).text((col*512+8,row*550+8),f'{label} - {name} (100%)',fill='white')
        high = enhanced-gaussian_filter(enhanced,1.)
        base_high = lum-gaussian_filter(lum,1.)
        broad = gaussian_filter(enhanced,8.)-gaussian_filter(enhanced,64.)
        base_broad = gaussian_filter(lum,8.)-gaussian_filter(lum,64.)
        rows.append(dict(radius=radius,corona_bandpass_ratio=float(np.std(broad[corona])/np.std(base_broad[corona])),seconds=time.monotonic()-start,
            corona_RMS_change=float(np.sqrt(np.mean((enhanced[corona]-lum[corona])**2))),
            sky_highpass_ratio=float(np.std(high[sky])/np.std(base_high[sky])),
            mean_luminance_change=float(np.mean(enhanced[valid]-lum[valid]))))
        if radius:
            with tifffile.TiffFile(args.out/f'lhe-radius-{radius}.tif') as tif:
                assert tif.pages[0].shape == rgb.shape and tif.pages[0].dtype == np.uint16
                assert (tif.pages[0].tags[34675].value if profile is not None else None) == profile
        print(rows[-1],flush=True)
    panels[0].save(args.out/'full-comparison.jpg',quality=95)
    panels[1].save(args.out/'native-crops.jpg',quality=95)
    assert digest(args.image)==before
    report=dict(input=str(args.image),input_sha256=before,source_unchanged=True,
        baseline_recipe=str(args.recipe),validity=str(args.valid),ICC_preserved=profile is not None,amount=.25,contrast_limit=1.5,
        histogram_bins=1024,method='masked square-tile CLAHE; width=2*radius; bilinear CDF interpolation; luminance only',
        limits='Not PixInsight sliding circular-window LHE. Existing finished presentation, including its prominence/edge treatment. No independent astrophysical truth.',
        synthetic=synthetic,measurements=rows)
    (args.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
