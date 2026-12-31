"""L7.25 offline angular witnesses. No production masks or camera pixel alignment."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d, map_coordinates, median_filter
from scipy.signal import find_peaks

from scripts.research.study_elliptical_limb import MASTERS, ROOT, real, table
from scripts.research.study_emission_confidence import emission


OUT = ROOT/'l725'
ANGLE = np.arange(0., 360., .25)
# Candidate clock readings from the eclipse study. Include both one-hour alternatives.
EPOCHS = dict(A=('20260812182902Bh', '20260812183002Bh', '20260812183102Bh'),
              J=('20260812184102Bh', '20260812194102Bh'),
              Sony=('20260812182902Bh', '20260812192902Bh'),
              EcMov=('20240408174222Th', '20240408174242Ch'))


def ribbon(a, center, radii, sign):
    """First column +x, increasing toward solar north in the GONG FITS array."""
    theta = np.deg2rad(ANGLE)
    x, y = center
    r = np.asarray(radii)[:, None]
    return map_coordinates(a, [y+sign*r*np.sin(theta), x+r*np.cos(theta)],
                           output=np.float64, order=1, mode='constant', cval=np.nan)


def gong(path):
    """GONG haf normalized counts. Require a fitted disk even if nominal WCS is present."""
    from astropy.io import fits
    a, header = fits.getdata(path, 1, header=True)
    identity = header['DATE-OBS'].replace('-', '').replace(':', '').replace('T', '')
    site = {'BB': 'B', 'TD': 'T', 'CT': 'C'}.get(header['SITENAME'])
    if (not site or path.name != f'{identity}{site}h.fits.fz'
            or header['IMTYPE'] != 'H-ALPHA' or not np.isclose(header['WAVELNTH'], 6562.808)
            or not np.isfinite(header['SOLAR-P']) or a.shape != (2048, 2048)
            or header['RADIUS'] != 900 or header.get('CROTA2', 0.) != 0
            or (header['CTYPE1'], header['CTYPE2']) not in
            (('HPLN-TAN', 'HPLT-TAN'), ('GONGX', 'GONGY'))):
        raise ValueError(f'Unqualified disk or timestamp in {path.name}')
    center = header['CRPIX1']-1, header['CRPIX2']-1
    r = header['RADIUS']*np.arange(1015, 1105)/1000.
    strip = ribbon(a, center, r, 1)
    if not np.isfinite(strip).all():
        raise ValueError('Incomplete reference annulus')
    excess = strip-median_filter(strip, size=(1, 81), mode='wrap')
    excess[abs(excess) <= 8*np.finfo(float).eps*np.max(abs(strip))] = 0.
    return excess, header['SOLAR-P']


def peaks(signal):
    """Distinct quarter-degree peaks on the circle, strongest first."""
    if signal.shape != ANGLE.shape or not np.isfinite(signal).all():
        raise ValueError('Expected one finite sample per angular bin')
    z = gaussian_filter1d(signal, 2, mode='wrap')
    mid = np.median(z)
    limit = max(.05*z.max(), mid+5*1.4826*np.median(abs(z-mid)))
    ids = find_peaks(np.tile(z, 3), height=limit, distance=20)[0]
    ids = ids[(ids >= len(z)) & (ids < 2*len(z))]-len(z)
    return ANGLE[ids[np.argsort(-z[ids])]]


def distance(a, b):
    return abs((a-b+180) % 360-180)


def compare(camera, reference, rotation=None, parity=1):
    """Hold out both principal regions. Rank against all rotations of the remaining peaks."""
    if not len(camera) or not len(reference):
        return dict(rotation=np.nan, main=np.nan, held=0, percentile=np.nan, matches='')
    if rotation is None:
        rotation = reference[0]-parity*camera[0]
    x = parity*camera[distance(camera, camera[0]) > 18]
    y = reference[distance(reference, reference[0]) > 18]
    result = dict(rotation=rotation % 360, main=distance(parity*camera[0]+rotation, reference[0]),
                  held=0, percentile=np.nan, matches='')
    if not len(x) or not len(y):
        return result

    # Peaks within each list are separated by at least 5°, so 2° matches are unique.
    def score(shifts):
        offsets = distance(x[:, None]+shifts, y[:, None, None])
        return offsets.min(axis=0)

    delta = score(rotation)[:, 0]
    matched = delta <= 2
    null = np.maximum(0., 1-score(ANGLE)/2).sum(axis=0)
    actual = np.maximum(0., 1-delta/2).sum()
    result.update(held=matched.sum(), percentile=100*np.mean(null < actual),
                  matches=' '.join(f'{v%360:.2f}' for v in x[matched]+rotation))
    return result


def orientation(arcs, solar_p, level=.5, site=(41+49/60, -(3+11.1/60)), parity=1):
    """Apparent Sun-minus-Moon direction minus measured camera motion in degrees."""
    from astropy.coordinates import get_body, EarthLocation
    from astropy.time import Time
    from astropy.utils import iers
    times = Time(['2026-08-12T18:25:00', '2026-08-12T18:35:00'])
    location = EarthLocation.from_geodetic(site[1], site[0])
    with iers.conf.set_temp('auto_download', False), iers.conf.set_temp('auto_max_age', None):
        sun, moon = [get_body(name, times, location) for name in ('sun', 'moon')]
        angle = sun.position_angle(moon).radian
        separation = sun.separation(moon).arcsec
    # Position angle is measured north through east. FITS +x points west.
    dx = np.diff(separation*np.sin(angle))[0]
    dy = -np.diff(separation*np.cos(angle))[0]
    selected = arcs[(arcs['level']==level) & (abs(arcs['seconds']-73786)<=600)]
    if len(selected) != 7:
        raise ValueError('Expected seven partial-phase limb pairs')
    vx, vy = np.polyfit(selected['seconds'], np.column_stack((selected['dx'], -selected['dy'])), 1)[0]
    return np.degrees(np.arctan2(dy, dx)-parity*np.arctan2(vy, vx))-solar_p


def profile(red, geometry):
    x, y, radius = geometry
    samples = ribbon(red, (x, y), radius*np.arange(450, 600)/500., -1)
    if not np.isfinite(samples).all():
        raise ValueError('Incomplete camera annulus')
    return samples


def balance(rgb, p):
    y, x = np.ogrid[:len(rgb), :rgb.shape[1]]
    r = np.hypot(x-p['sx'], y-p['sy'])/p['sr']
    use = (r>1.2) & (r<1.5) & p['statistics_mask'] & np.isfinite(rgb).all(2) & (rgb > 0).all(2)
    if not use.any():
        raise ValueError('Missing color reference')
    patch = rgb[use]
    return np.median(patch/patch[:, 1:2], axis=0)


def study(folder):
    archive = ROOT/'l713-20261230'
    arcs = np.genfromtxt(archive/'arcs.csv', names=True, delimiter=',')
    fitted = np.genfromtxt(archive/'A/geometry.csv', names=True, delimiter=',')
    results, manifest = [], []
    for key in MASTERS:
        _, p, _, rgb = real(key)
        centers = dict(shared=(p['sx'], p['sy'], p['sr']))
        if key == 'A':
            baseline, = fitted[(fitted['level'] == .5) & (fitted['degree'] == 1)
                               & (fitted['omitted'] == -1) & (fitted['seconds'] == 0)]
            centers['partial'] = tuple(baseline[a] for a in ('sx', 'sy', 'sr'))
            for axis in ('sx', 'sy', 'sr'):
                for label, func in [('min', np.argmin), ('max', np.argmax)]:
                    row = fitted[func(fitted[axis])]
                    candidate = tuple(row[a] for a in ('sx', 'sy', 'sr'))
                    if candidate not in centers.values():
                        centers[axis+label] = candidate
        cameras = {}
        for variant, data in [('original', rgb), ('balanced', rgb/balance(rgb, p))]:
            red = emission(data, p)
            for name, geometry in centers.items():
                samples = profile(red, geometry)
                cameras[variant, name] = peaks(samples.sum(0))
                if name in ('partial', 'shared'):
                    np.save(OUT/f'{key}-{variant}-{name}.npy', samples)
        for tag in EPOCHS[key]:
            path = folder/(tag+'.fits.fz')
            excess, pa = gong(path)
            ref = peaks(excess.mean(0))
            np.save(OUT/(tag+'.npy'), excess)
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            manifest.append(dict(key=key, archive=tag, sha256=digest, peaks=' '.join(map(str, ref))))
            offsets = {('anchor', 1): None, ('anchor', -1): None}
            if key == 'A':
                offsets['independent', 1] = orientation(arcs, pa)
                offsets['reflected', -1] = orientation(arcs, pa, parity=-1)
                for label, site in [('north', (40+39.9/60, 3+17.7/60)),
                                    ('south', (42+15.8/60, -(7+14.2/60)))]:
                    for level in (.3, .5, .7):
                        offsets[label+str(level), 1] = orientation(arcs, pa, level, site)
            for (method, name), camera in cameras.items():
                for (label, parity), offset in offsets.items():
                    result = compare(camera, ref, offset, parity)
                    results.append(dict(key=key, archive=tag, method=method, geometry=name,
                                        alignment=label, parity=parity, peaks=' '.join(map(str, camera)), **result))
    table(OUT/'references.csv', manifest)
    table(OUT/'associations.csv', results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='Local NSO/GONG haf FITS archive')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    study(args.folder)
