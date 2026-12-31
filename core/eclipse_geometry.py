"""Solar coordinates are independent of the occultation and detector coverage.

All measurements are in native pixel centres. Ellipses use semiaxes, with
degrees clockwise from +x in image coordinates. A stack gap is not a physical
measurement of the Moon. Coverage is a statistics mask, never an RGB cutout.
"""
import base64
import hashlib
import json
from pathlib import Path
import zlib

import cv2
import numpy as np
from scipy.optimize import least_squares


def _circle(values):
    if not isinstance(values, (tuple, list)) or len(values) != 3:
        raise ValueError('Expected disk centre and radius')
    x, y, r = map(float, values)
    if not np.isfinite([x, y, r]).all() or r <= 0:
        raise ValueError('Invalid reference disk')
    return [x, y, r]


def companion_image(sidecar):
    """Resolve only a single adjacent master with the expected CoronaHDR name."""
    sidecar = Path(sidecar)
    if sidecar.stat().st_size > 64*1024**2:
        raise ValueError('CoronaHDR settings too large')
    data = json.loads(sidecar.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('format') != 'coronahdr-eip':
        raise ValueError('Expected a CoronaHDR EIP companion or an EIP settings file')
    if type(data.get('version')) is not int or data['version'] != 1:
        raise ValueError('Unsupported CoronaHDR EIP companion version')
    records = data.get('filter_data')
    if not isinstance(records, dict) or len(records) != 1:
        raise ValueError('Open the desired CoronaHDR FITS or TIFF image directly')
    name = next(iter(records))
    prefix = sidecar.name.removesuffix('_settings.json')
    image = Path(name)
    if (not sidecar.name.endswith('_settings.json') or image.name != name
            or image.stem not in (prefix + '_aesthetic', prefix + '_scientific')
            or image.suffix.lower() not in ('.fits', '.fit', '.fts', '.tiff', '.tif')):
        raise ValueError('CoronaHDR image and settings names must match. Open the image directly.')
    source = sidecar.with_name(name)
    if not source.is_file() or source.is_symlink():
        raise FileNotFoundError(f'Keep {name} beside {sidecar.name} and open it again')
    return source


def coronahdr_context(path, shape):
    """Read only the file-specific, hash-matched CoronaHDR filter context."""
    path = Path(path)
    stem, _, kind = path.stem.rpartition('_')
    if kind not in ('aesthetic', 'scientific'):
        return {}, None
    sidecar = path.with_name(stem + '_settings.json')
    if not sidecar.is_file():
        return {}, None
    try:
        if sidecar.stat().st_size > 64*1024**2:
            raise ValueError('settings too large')
        data = json.loads(sidecar.read_text(encoding='utf-8'))
        record = data['filter_data'][path.name]
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != record['sha256']:
            raise ValueError('source checksum mismatch')
        context = record['context']
        if list(shape) != context['coverage_shape']:
            raise ValueError('coverage canvas mismatch')
        count = shape[0]*shape[1]
        size = (count+7)//8
        decoder = zlib.decompressobj()
        packed = decoder.decompress(base64.b64decode(context['coverage_bits'], validate=True), size+1)
        if len(packed) != size or not decoder.eof or decoder.unused_data:
            raise ValueError('invalid coverage length')
        coverage = np.unpackbits(np.frombuffer(packed, np.uint8), count=count).reshape(shape).view(bool)
        if not coverage.any():
            raise ValueError('empty coverage')
        margin = context.get('margin')
        if margin is not None and (not np.isfinite(float(margin)) or float(margin) < 0):
            raise ValueError('invalid filter margin')
        stacking = data.get('settings', {}).get('lunar_margin')
        if type(stacking) is not int:
            stacking = None
        info = dict(sha256=digest, sun=_circle(context['sun']), moon=_circle(context['moon']),
                    stacking_margin=stacking, filter_margin=None if margin is None else float(margin),
                    coverage_sha256=hashlib.sha256(packed).hexdigest(),
                    covered=int(coverage.sum()))
        limb = context.get('limb')
        if isinstance(limb, dict) and limb.get('version') == 1 and 'swept_bits' in limb:
            try:
                decoder = zlib.decompressobj()
                raw = decoder.decompress(base64.b64decode(limb['swept_bits'], validate=True), size+1)
                if len(raw) != size or not decoder.eof or decoder.unused_data:
                    raise ValueError('invalid moving-limb length')
                swept = np.unpackbits(np.frombuffer(raw, np.uint8), count=count).reshape(shape).view(bool)
                pixels = int(swept.sum())
                if pixels != limb.get('swept_pixels') or not (coverage & ~swept).any():
                    raise ValueError('inconsistent moving-limb mask')
                # Only statistics change. Keep RGB for the original prominence layer.
                coverage &= ~swept
                info.update(swept_pixels=pixels, swept_sha256=hashlib.sha256(raw).hexdigest())
                single = limb.get('single_pixels')
                if type(single) is int and 0 <= single <= pixels:
                    info['single_pixels'] = single
            except (ValueError, TypeError, zlib.error) as error:
                info['warning'] = f'Moving-limb mask ignored ({error})'
        coverage.setflags(write=False)
        return info, None if coverage.all() else coverage
    except (OSError, KeyError, TypeError, ValueError, OverflowError, zlib.error, AttributeError) as error:
        return {'warning': f'CoronaHDR settings ignored ({error})'}, None


def _residual(q, points):
    dx, dy = (points - q[:2]).T
    radius = q[2]
    if len(q) == 5:
        theta = np.arctan2(dy, dx) - q[4]
        radius = 1 / np.hypot(np.cos(theta)/radius, np.sin(theta)/q[3])
    return np.hypot(dx, dy) - radius


def fit_gap(image, moon=None):
    """Return a closed disk-like missing component and robust fits, or no fit."""
    h, w = image.shape
    missing = (~np.isfinite(image)).astype(np.uint8)
    if not missing.any():
        return {}, None
    contours, _ = cv2.findContours(missing, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    minimum = np.pi * max(4., min(h, w)*.02)**2
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(contour)
        if area < minimum:
            break
        x, y, width, height = cv2.boundingRect(contour)
        if not x or not y or x+width >= w or y+height >= h or len(contour) < 12:
            continue
        # A partial stack crop can leave a closed detector hole elsewhere.
        if moon is not None and cv2.pointPolygonTest(contour, tuple(moon[:2]), False) < 0:
            continue
        if min(width, height) < .7*max(width, height):
            continue
        (cx, cy), (minor, major), angle = cv2.fitEllipse(contour)
        if not (0 < .7*major <= minor and 0 <= cx < w-.5 and 0 <= cy < h-.5):
            continue
        if not missing[round(cy), round(cx)]:
            continue
        points = contour[:, 0].astype(float)
        # Each sector must be represented. Avoid accepting a narrow arc
        # closed along a missing sensor edge as a complete lunar boundary.
        theta = np.arctan2(points[:, 1]-cy, points[:, 0]-cx)
        if not np.histogram(theta, bins=24, range=(-np.pi, np.pi))[0].all():
            continue
        initial = [cx, cy, major/2, minor/2, np.deg2rad(angle+90)]
        def fit(start):
            return least_squares(_residual, start, args=(points,), loss='soft_l1', max_nfev=40).x
        circle = fit([cx, cy, np.sqrt(area/np.pi)])
        ellipse = fit(initial)
        if ellipse[3] > ellipse[2]:
            ellipse[2], ellipse[3] = ellipse[3], ellipse[2]
            ellipse[4] += np.pi/2
        rms = float(np.sqrt(np.mean(_residual(ellipse, points)**2)))
        if not np.isfinite(ellipse).all() or ellipse[3] <= 0 or rms > max(1., .035*ellipse[3]):
            continue
        ellipse[4] = np.rad2deg(ellipse[4]) % 180
        return dict(circle=circle.tolist(), ellipse=ellipse.tolist(), ellipse_rms=rms,
                    circle_rms=float(np.sqrt(np.mean(_residual(circle, points)**2)))), contour[:, 0]
    # A missing outer frame can hide a separate gap from RETR_EXTERNAL.
    # Only a verified stack reference can identify the nested component.
    if moon is not None:
        mx, my, radius = moon
        seed = round(mx), round(my)
        if 0 <= seed[0] < w and 0 <= seed[1] < h and missing[seed[1], seed[0]]:
            _, _, _, (x, y, width, height) = cv2.floodFill(missing, None, seed, 2, flags=8)
            if (0 < x < x+width < w and 0 < y < y+height < h and
                    radius < min(width, height) and max(width, height) < 3*radius):
                x, y = x-1, y-1
                fit, points = fit_gap(image[y:y+height+2, x:x+width+2])
                if fit and cv2.pointPolygonTest(points, (mx-x, my-y), False) >= 0:
                    for key in ('circle', 'ellipse'):
                        fit[key][0] += x
                        fit[key][1] += y
                    return dict(fit, nested=True), points + np.array([x, y], np.int32)
    return {}, None


def measure(image, path, fallback, header=None, *, context=None):
    info, coverage = coronahdr_context(path, image.shape) if context is None else context
    fits, contour = fit_gap(image, info.get('moon'))
    estimate = fits.get('circle') or info.get('moon')
    if estimate is None:
        estimate = list(fallback(image) if callable(fallback) else fallback)
        _circle(estimate)
    reference = info.get('moon', estimate)
    sun = info.get('sun', estimate)
    model = dict(reference=reference, solar_reference=sun, fit=fits, metadata=info,
                 shape=list(image.shape), header=header or {})
    return model, contour, coverage


def restored_model(saved, measured):
    """Reuse saved references, but require matching coverage and remeasure the gap."""
    prior = saved.get('model')
    if prior is None:
        return None
    if not isinstance(prior, dict) or prior.get('shape') != measured['shape']:
        raise ValueError('Saved geometry belongs to a different canvas')
    meta = measured['metadata']
    old_meta = prior.get('metadata', {})
    if not isinstance(old_meta, dict):
        raise ValueError('Invalid saved geometry metadata')
    if saved['coverage'] and (not meta.get('coverage_sha256') or
                              old_meta.get('coverage_sha256') != meta['coverage_sha256']):
        raise ValueError('Matching CoronaHDR coverage is required for this project')
    if saved['coverage'] and old_meta.get('swept_sha256') != meta.get('swept_sha256'):
        raise ValueError('Matching CoronaHDR moving-limb data is required for this project')
    if saved['mode'] == 'conservative' and (meta.get('filter_margin') is None or
                                           meta['filter_margin'] != old_meta.get('filter_margin')):
        raise ValueError('Matching CoronaHDR filter margin is required for this project')
    if saved['mode'] in ('contour', 'ellipse') and not measured['fit']:
        raise ValueError('Saved lunar boundary is unavailable')
    if (saved['mode'] == 'auto' and bool(prior.get('fit')) != bool(measured['fit'])
            and not measured['fit'].get('nested')):
        raise ValueError('The measured lunar boundary differs from the saved source')
    return dict(measured, reference=_circle(prior.get('reference')),
                solar_reference=_circle(prior.get('solar_reference')))


def scaled_boundary(boundary, full_shape, target_shape):
    """Scale native pixel centres exactly, with the same radius convention as the Sun."""
    x, y, a, b, angle = boundary['axes']
    sy, sx = (new/old for new, old in zip(target_shape, full_shape))
    scale = float(np.sqrt(sx*sy))
    return dict(boundary, axes=[(x+.5)*sx-.5, (y+.5)*sy-.5, a*scale, b*scale, angle])


def limb_fraction(dx, dy, params):
    """Normalized lunar coordinates for emission sampling, never solar annuli."""
    if not params.get('limb'):
        return np.hypot(dx, dy)/params['sr']
    _, _, a, b, angle = params['limb']['axes']
    c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    return np.hypot((dx*c+dy*s)/a, (dy*c-dx*s)/b)


def limb_reference(params):
    limb = params.get('limb')
    if not limb:
        return params['sx'], params['sy'], params['sr']
    cx, cy, a, b, _ = limb['axes']
    return cx, cy, float(np.sqrt(a*b))


def signed_distance(inside):
    """H×W bool to float32 signed distance in px, zero at inner boundary pixels."""
    m = np.asarray(inside, np.uint8)
    outer = cv2.distanceTransform(1-m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    inner = cv2.distanceTransform(m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return outer - np.maximum(inner-1, 0)


def lunar_support(observed, params, guard=0.):
    """Observed targets outside the selected boundary. Guard is statistics-only."""
    limb = params.get('limb')
    if not limb:
        y, x = np.ogrid[:observed.shape[0], :observed.shape[1]]
        return observed & (np.hypot(x-params['sx'], y-params['sy']) > params['sr']+guard)
    contour = limb['mode'] == 'contour'
    if contour and not guard:
        return observed
    region = lunar_region(observed, params, guard)
    if region is None:
        return observed
    sl, inside = region
    result = observed.copy()
    result[sl] &= signed_distance(inside) > guard if guard else ~inside
    return result


def lunar_region(observed, params, guard=0.):
    """Return a local slice and its lunar interior, excluding unrelated missing pixels."""
    limb = params['limb']
    cx, cy, a, b, _ = limb['axes']
    pad = max(a, b)*1.2 + guard + 3
    h, w = observed.shape
    x0, x1 = max(0, int(cx-pad)), min(w, int(cx+pad)+1)
    y0, y1 = max(0, int(cy-pad)), min(h, int(cy+pad)+1)
    if x0 >= x1 or y0 >= y1:
        return None
    sl = np.s_[y0:y1, x0:x1]
    if limb['mode'] == 'contour':
        # Remember only the connected gap. A bad pixel elsewhere gets no guard.
        _, labels = cv2.connectedComponents((~observed[sl]).astype(np.uint8))
        if not (x0 <= round(cx) < x1 and y0 <= round(cy) < y1):
            return None
        label = labels[round(cy)-y0, round(cx)-x0]
        if not label:
            return None
        inside = labels == label
    else:
        y, x = np.ogrid[y0:y1, x0:x1]
        dx, dy = x-cx, y-cy
        inside = limb_fraction(dx, dy, params) <= 1
    return sl, inside
