"""L7.13 · Independent local correspondence in the archived EIP crop. No pixel corrections."""
import argparse
import csv
from itertools import combinations
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.research.study_limb_reliability import acquire, table
from scripts.research.study_emission_support import solar_fits


def frames(folder):
    rows = {}
    with (folder/'frames.csv').open() as stream:
        for row in csv.DictReader(stream):
            i = int(row['index'])
            if i < 0 or i in rows or not np.isfinite([float(row[k]) for k in ('time','x','y')]).all():
                raise ValueError('Invalid replay identity or track')
            for key in ('exposure','radius'):
                if key not in row or not 0 < float(row[key]) < np.inf:
                    raise ValueError('Invalid shutter time or radius')
            rows[i] = row
    if len(rows) < 3:
        raise ValueError('Need at least three replayed exposures')
    return rows


def sample(folder, index):
    with np.load(folder/f'sample_{index}.npz') as data:
        frame = dict(data)
    w, rgb = frame['w'], frame['rgb']
    if (w.ndim != 2 or rgb.shape != (*w.shape,3) or frame['sat'].shape != w.shape
            or frame['sat'].dtype != bool or not np.isfinite(w).all() or (w < 0).any()
            or ((w > 0) & ~np.isfinite(rgb).all(axis=2)).any()):
        raise ValueError('Invalid registered sample or contribution weight')
    return frame


def windows(a, valid, center, radii, *, broad=False):
    """Two staggered rings. Reject incomplete 96 px footprints before taking log contrast."""
    cx, cy = center
    patches = {}
    for ring, radius in enumerate(radii):
        for k in range(16):
            theta = (k+.25+ring*.5)*np.pi/8
            x, y = round(cx+radius*np.cos(theta)), round(cy+radius*np.sin(theta))
            if min(x, y, a.shape[1]-x, a.shape[0]-y) < 48:
                continue
            sl = np.s_[y-48:y+48, x-48:x+48]
            tile = a[sl]
            if not valid[sl].all() or not (np.isfinite(tile) & (tile > 0)).all():
                continue
            z = np.log(tile.astype('f4'))
            def smooth(sigma):
                return cv2.GaussianBlur(z, (0, 0), sigma)
            signal = smooth(3)-smooth(11) if broad else smooth(1.5)-smooth(5)
            if np.std(signal[12:-12, 12:-12]) > .001:
                patches[ring, k] = (x-cx, y-cy, np.clip(signal, -.06, .06))
    return patches


def locate(a, b):
    """Displacement of the feature from a to b, in native (x,y) pixels."""
    scores = cv2.matchTemplate(b, a[12:-12, 12:-12], cv2.TM_CCOEFF_NORMED)
    return refine_peak(scores)


def cross_check(a,b):
    """Compare local Fourier phase and gradient NCC without using either to seed the fit."""
    window = cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F)
    (dx,dy), response = cv2.phaseCorrelate(a.copy(), b.copy(), window)
    def gradient(z):
        return np.dstack((cv2.Sobel(z,-1,1,0), cv2.Sobel(z,-1,0,1)))
    peak = locate(gradient(a),gradient(b))
    return dict(phase_dx=dx, phase_dy=dy, response=response,
                gradient_dx=peak[0] if peak else None, gradient_dy=peak[1] if peak else None,
                gradient_ncc=peak[2] if peak else None)


def refine_peak(scores):
    if scores.shape != (25,25) or not np.isfinite(scores).all():
        return None
    _, peak, _, (x, y) = cv2.minMaxLoc(scores)
    if min(x, y, 24-x, 24-y) == 0:
        return None
    def refine(line, i):
        l, m, r = line[i-1:i+2].astype(float)
        return i-12+.5*(l-r)/(l-2*m+r) if 2*m > l+r else i-12
    dx, dy = refine(scores[y], x), refine(scores[:, x], y)
    other = scores.copy()
    other[max(0, y-4):y+5, max(0, x-4):x+5] = -1
    return dx, dy, peak, peak-float(other.max())


def similarity(xy, delta):
    """Robust complex similarity on patch centers relative to the adopted origin."""
    z = xy[:, 0]+1j*xy[:, 1]
    d = delta[:, 0]+1j*delta[:, 1]
    design = np.column_stack((np.ones(len(z)), z))
    weights = np.ones(len(z))
    for _ in range(8):
        t, slope = np.linalg.lstsq(design*weights[:, None], d*weights, rcond=None)[0]
        weights = 1/np.sqrt(1+(np.abs(t+slope*z-d)/.6)**2)
    return t, slope


def check_pair(left, right):
    matches = []
    for key in sorted(left.keys() & right.keys()):
        x, y, a = left[key]
        b = right[key][2]
        forward, reverse = locate(a, b), locate(b, a)
        if forward is None or reverse is None:
            continue
        dx, dy, score, margin = forward
        closure = np.hypot(dx+reverse[0], dy+reverse[1])
        good = min(score, reverse[2]) >= .45 and min(margin, reverse[3]) >= .025 and closure <= .75
        matches.append(dict(ring=key[0], sector=key[1], x=x, y=y, dx=dx, dy=dy,
                            ncc=score, margin=margin, reverse=closure, good=good, **cross_check(a,b)))
    used = [m for m in matches if m['good']]
    row = dict(common=len(left.keys() & right.keys()), interior=len(matches), good=len(used),
               dx=None, dy=None, angle=None, ppm=None, residual=None, held=None, split=None,
               gain=None, consistent=False)
    train = np.array([m['sector'] % 2 == 0 for m in used], bool)
    xy = np.array([[m['x'], m['y']] for m in used])
    delta = np.array([[m['dx'], m['dy']] for m in used])
    if min(train.sum(), (~train).sum()) < 4:
        return row, matches
    for part in (train, ~train):
        if len({m['sector']//4 for m, keep in zip(used, part) if keep}) < 3:
            return row, matches
    z = xy[:, 0]+1j*xy[:, 1]
    d = delta[:, 0]+1j*delta[:, 1]
    t, s = similarity(xy, delta)
    a, b = similarity(xy[train], delta[train])
    c, e = similarity(xy[~train], delta[~train])
    held = np.median(np.abs(np.where(train, c+e*z, a+b*z)-d))
    split = abs(a-c)+abs(b-e)*np.median(abs(z))
    row.update(dx=t.real, dy=t.imag, angle=np.angle(1+s, deg=True), ppm=(abs(1+s)-1)*1e6,
               residual=np.median(abs(t+s*z-d)), held=held, split=split,
               gain=np.median(abs(d))-held, consistent=held <= 1 and split <= 1)
    return row, matches


def pairs(rows):
    groups = {}
    for i, row in rows.items():
        groups.setdefault(row['exposure'], []).append(i)
    for indices in groups.values():
        for start in range(0, len(indices)-1, 3):
            yield from combinations(indices[start:start+3], 2)
        for start in range(2, len(indices)-1, 6):
            yield indices[start], indices[start+1]


def registration(folder, output=None):
    output = output or folder
    rows = frames(folder)
    results, local, cycles = [], [], []
    for name in ('green', 'broad', 'before', 'red', 'blue'):
        patches = {}
        for i, row in rows.items():
            f = sample(folder, i)
            valid = (f['w'] > 0) & ~f['sat']
            a = f['green'] if name == 'before' else f['rgb'][..., {'red':0, 'blue':2}.get(name, 1)]
            center = np.array(a.shape[::-1])/2
            radius = float(next(iter(rows.values()))['radius'])
            patches[i] = windows(a, valid, center, (radius+78, radius+138), broad=name == 'broad')
        fitted = {}
        for i, j in pairs(rows):
            fit, tiles = check_pair(patches[i], patches[j])
            meta = dict(channel=name, i=i, j=j, shutter=rows[i]['exposure'],
                        seconds=float(rows[j]['time'])-float(rows[i]['time']),
                        prior_pair=rows[j]['pair'] == str(i))
            results.append(dict(**meta, **fit))
            local.extend(dict(**meta, **m) for m in tiles)
            if fit['dx'] is not None:
                fitted[i,j] = fit
        for (i,j), first in fitted.items():
            for k in rows:
                if (j,k) not in fitted or (i,k) not in fitted:
                    continue
                second, direct = fitted[j,k], fitted[i,k]
                def transform(row):
                    return (complex(row['dx'], row['dy']),
                            (1+row['ppm']/1e6)*np.exp(1j*np.radians(row['angle'])))
                a,b = transform(first)
                c,d = transform(second)
                e,f = transform(direct)
                cycles.append(dict(channel=name, i=i, j=j, k=k, center=abs(c+d*a-e),
                                   worst=abs(c+d*a-e)+radius*abs(d*b-f),
                                   consistent=all(x['consistent'] for x in (first, second, direct))))
        print(name, len(fitted), 'fits', flush=True)
    table(output/'registration.csv', results)
    if local:
        table(output/'patches.csv', local)
    if cycles:
        table(output/'cycles.csv', cycles)


def texture(image, valid, sigmas):
    """No log discontinuities at missing samples. Suppress extreme gradients."""
    good = valid & np.isfinite(image) & (image > 0)
    z = np.log(np.where(good, image, 1.)).astype('f4')
    def blur(sigma):
        def smooth(x):
            return cv2.GaussianBlur(x, (0, 0), sigma)
        return smooth(z)/np.maximum(smooth(good.astype('f4')), 1.e-6)
    return np.clip(blur(sigmas[0])-blur(sigmas[1]), -.04, .04), good


def pooled(a, b, use, radius):
    """Pool log texture over eight sectors. Fit unscreened peaks for sensitivity only."""
    span = 12
    y, x = np.ogrid[:a.shape[0], :a.shape[1]]
    cy, cx = np.array(a.shape)/2
    distance = np.hypot(y-cy, x-cx)-radius
    interior = cv2.erode(use.astype('u1'), np.ones((2*span+1, 2*span+1), 'u1'),
                         borderType=cv2.BORDER_CONSTANT, borderValue=0)
    keep = (distance >= 45) & (distance < 170) & (interior > 0) & (x%5 == 0) & (y%5 == 0)
    y, x = np.nonzero(keep)
    sector = (np.arctan2(y-cy, x-cx)*4/np.pi % 8).astype(int)
    signals = []
    for k in range(8):
        mask = sector == k
        if mask.sum() < 150:
            continue
        yy, xx = y[mask], x[mask]
        source = a[yy, xx]
        if source.std() < .001:
            continue
        source = (source-source.mean())/source.std()
        # One search row at a time to avoid a 625-sample cube per position.
        scores = []
        for dy in range(-span, span+1):
            t = b[yy+dy, xx+np.arange(-span, span+1)[:, None]]
            scores.append((t @ source)/len(xx)/np.maximum(t.std(axis=1), 1.e-7))
        signals.append((k, xx.mean()-cx, yy.mean()-cy, np.array(scores)))
    if len(signals) < 6:
        return None
    full = refine_peak(np.mean([m[-1] for m in signals], axis=0))
    if full is None:
        return None
    dx, dy, ncc, margin = full
    halves = [refine_peak(np.mean([s for k,x,y,s in signals if k%2 == side], axis=0)) for side in (0,1)]
    split = np.linalg.norm(np.subtract(halves[0][:2], halves[1][:2])) if all(halves) else None
    local = [(x,y,*peak[:2]) for k,x,y,s in signals if (peak := refine_peak(s)) is not None]
    row = dict(dx=dx, dy=dy, ncc=ncc, margin=margin, sectors=len(signals),
               interior=len(local), split=split, angle=None, ppm=None, residual=None)
    if len(local) >= 6:
        xy = np.array(local)
        t, slope = similarity(xy[:,:2], xy[:,2:])
        error = abs(t+slope*(xy[:,0]+1j*xy[:,1])-(xy[:,2]+1j*xy[:,3]))
        row.update(angle=np.angle(1+slope, deg=True), ppm=(abs(1+slope)-1)*1.e6, residual=np.median(error))
    return row


def sensitivity(folder):
    rows = frames(folder)
    radius = float(next(iter(rows.values()))['radius'])
    estimates, cycles = [], []
    for name, sigmas in [('fine', (1.2, 6)), ('broad', (3, 12))]:
        seen = {}
        for i,j in pairs(rows):
            a,b = (sample(folder,k) for k in (i,j))
            left, u = texture(a['rgb'][...,1], (a['w'] > 0) & ~a['sat'], sigmas)
            right, v = texture(b['rgb'][...,1], (b['w'] > 0) & ~b['sat'], sigmas)
            f = pooled(left, right, u & v, radius)
            if f is None:
                continue
            rev = pooled(right, left, u & v, radius)
            reverse = np.hypot(f['dx']+rev['dx'], f['dy']+rev['dy']) if rev else None
            seen[i,j] = complex(f['dx'], f['dy'])
            estimates.append(dict(band=name, i=i, j=j, shutter=rows[i]['exposure'],
                                  prior=rows[j]['pair']==str(i), reverse=reverse, **f))
        for i,j in seen:
            for k in rows:
                if (j,k) in seen and (i,k) in seen:
                    cycles.append(dict(band=name, i=i, j=j, k=k,
                                       error=abs(seen[i,j]+seen[j,k]-seen[i,k])))
    if estimates:
        table(folder/'pooled.csv', estimates)
    if cycles:
        table(folder/'closure.csv', cycles)


def missing_control(folder, center, radius, output):
    """Repeat the narrow L7.11 search with masked log smoothing on exactly the same ring."""
    from scipy.ndimage import gaussian_filter
    rows = frames(folder)
    results = []
    for j,row in rows.items():
        if not row['pair']:
            continue
        i = int(row['pair'])
        planes = []
        for k in (i,j):
            f = sample(folder,k)
            g = f['rgb'][...,1]
            good = (f['w'] > 0) & (g > 0)
            log = np.log(np.where(good, g, 1.).astype(float))
            def smooth(sigma):
                return gaussian_filter(log,sigma)/np.maximum(gaussian_filter(good.astype(float),sigma),1.e-9)
            planes.append((good,smooth(1.2)-smooth(6)))
        (u,a),(v,b) = planes
        y,x = np.ogrid[:a.shape[0],:a.shape[1]]
        distance = np.hypot(x-center[0],y-center[1])-radius
        use = u & v & (distance > 45) & (distance < 170)
        y,x = np.nonzero(cv2.erode(use.astype('u1'),np.ones((13,13),'u1'),
                                  borderType=cv2.BORDER_CONSTANT,borderValue=0))
        if len(y) < 5000:
            continue
        source = a[y,x]
        source = (source-source.mean())/max(source.std(),1.e-10)
        def ncc(dy,dx):
            target = b[y+dy,x+dx]
            return np.mean(target*source)/max(target.std(),1.e-10)
        score,dx,dy = max((ncc(iy,ix),ix,iy) for ix in range(-3,4) for iy in range(-3,4))
        results.append(dict(i=i,j=j,original=row['score'],normalized=score,
                            original_edge=max(abs(float(row[k])) for k in ('dx','dy'))==3,
                            normalized_edge=max(abs(dx),abs(dy))==3,dx=dx,dy=dy))
    if results:
        table(output/'missing.csv',results)


def solar(folder, partial, origin):
    track = np.genfromtxt(folder/'frames.csv', names=True, delimiter=',')
    arcs = np.genfromtxt(partial, names=True, delimiter=',')
    rows = []
    matrices = []
    for i in track['index']:
        with np.load(folder/f'sample_{int(i)}.npz') as data:
            matrices.append(data['matrix'][:2, :2][::-1, ::-1])
    centers = np.column_stack((track['x'], track['y']))
    for baseline in solar_fits(arcs, track, origin):
        if not baseline['window']:
            continue
        selected = arcs[(arcs['level'] == baseline['level']) & (abs(arcs['seconds']-origin) <= 600)]
        for omit in [-1, *range(len(selected))]:
            subset = selected if omit < 0 else np.delete(selected, omit)
            fit = np.polynomial.polynomial.polyfit(subset['seconds']-origin,
                    np.column_stack((subset['dx'], subset['dy'])), baseline['degree'])
            for seconds in (-1, 0, 1):
                offsets = np.polynomial.polynomial.polyval(track['time']+seconds, fit).T
                points = centers+np.einsum('ijk,ik->ij', matrices, offsets)
                x, y = np.median(points, axis=0)
                rows.append(dict(level=baseline['level'], degree=baseline['degree'], omitted=omit,
                                 seconds=seconds, sx=x, sy=y, sr=np.median(subset['radius']),
                                 scatter=np.median(np.linalg.norm(points-[x,y], axis=1))))
    table(folder/'geometry.csv', rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--acquire', nargs=3, type=Path, metavar=('COMPANION', 'JOB', 'LIGHTS'))
    parser.add_argument('--partial', type=Path)
    parser.add_argument('--origin', type=int)
    args = parser.parse_args()
    if bool(args.partial) != (args.origin is not None):
        parser.error('Supply --partial and --origin together')
    if args.acquire:
        path, job, lights = args.acquire
        acquire(path, args.folder, job, lights, save_samples=True)
    registration(args.folder)
    sensitivity(args.folder)
    if args.partial:
        solar(args.folder, args.partial, args.origin)
