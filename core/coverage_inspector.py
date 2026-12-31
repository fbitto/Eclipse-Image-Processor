"""Read-only CoronaHDR diagnostics in working-image pixel centres."""
import base64
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import zlib

import numpy as np

from .cancellation import cancellation_scope, check_cancelled
from .eclipse_geometry import _circle
from .layer_engine import LayerEngine, requests
from .layer_export import branch_domain
from .memory import IMAGE_MEMORY
from .result_cache import mask_revisions


def _json(path):
    if path.stat().st_size > 64 << 20:
        raise ValueError('CoronaHDR metadata too large')
    return json.loads(path.read_text(encoding='utf-8'))


def _bits(encoded, size, digest=None):
    length = (size + 7) // 8
    decoder = zlib.decompressobj()
    raw = decoder.decompress(base64.b64decode(encoded, validate=True), length + 1)
    if len(raw) != length or not decoder.eof or decoder.unused_data:
        raise ValueError('Invalid CoronaHDR mask length')
    if digest and hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('CoronaHDR mask changed since opening')
    return np.unpackbits(np.frombuffer(raw, np.uint8), count=size).view(bool)


@dataclass
class History:
    """Counts, diversity and packed frame flags share the sparse working positions."""
    coverage: np.ndarray
    swept: np.ndarray | None
    frames: list
    track: dict
    mode: str
    counts: np.ndarray | None = None
    diversity: np.ndarray | None = None
    used: dict | None = None
    positions: np.ndarray | None = None
    warning: str = ''
    unresolved: np.ndarray | None = None

    def position(self, y, x):
        if self.used is None or not self.swept[y, x]:
            return None
        return self.positions.searchsorted(y*self.swept.shape[1]+x)

    def contributors(self, y, x):
        """Return frame indices in integration order, or None outside the sparse record."""
        i = self.position(y, x)
        if i is None:
            return None
        return [k for k, bits in self.used.items() if bits[i//8] & (128 >> int(i % 8))]


def read_history(original, crop):
    """Match the loaded master and its original packed masks before translating the crop."""
    path = Path(original.path)
    saved = _json(path.with_name(path.stem.rsplit('_', 1)[0] + '_settings.json'))
    record = saved['filter_data'][path.name]
    context = record['context']
    meta = original.metadata
    shape = original.mono.shape
    if (record['sha256'] != meta['sha256'] or context['coverage_shape'] != list(shape)
            or shape != (crop.original_height, crop.original_width)
            or context['moon'] != meta['moon'] or context['sun'] != meta['sun']):
        raise ValueError('CoronaHDR companion changed since opening')
    def mask(key, encoded):
        flat = _bits(encoded, original.mono.size, meta[key + '_sha256'])
        return crop.rect.cut(flat.reshape(shape)).copy()

    coverage = mask('coverage', context['coverage_bits'])
    history = History(coverage, None, [], {}, 'unspecified')
    limb = context.get('limb')
    if not isinstance(limb, dict) or limb.get('version') != 1:
        if 'swept_sha256' in meta:
            raise ValueError('Motion history changed since opening')
        history.warning = 'No supported motion history in this companion.'
        return history
    if 'unresolved_saturation_bits' in limb:
        try:
            flags = _bits(limb['unresolved_saturation_bits'], original.mono.size).reshape(shape)
            for start in range(0, shape[0], 128):
                check_cancelled()
                sl = slice(start, start+128)
                if (flags[sl] & np.isfinite(original.mono[sl])).any():
                    raise ValueError('Saturation flag on an observed pixel')
            history.unresolved = crop.rect.cut(flags).copy()
            del flags
        except (ValueError, TypeError, zlib.error):
            history.warning = 'Inconsistent saturation history ignored. '
    history.mode = str(limb.get('output', {}).get('weight_mode', 'unspecified'))[:60]
    frames = limb.get('frames', [])
    if not isinstance(frames, list) or len(frames) > 65535:
        raise ValueError('Invalid frame list')
    indices = set()
    for f in frames:
        index = f['index']
        if type(index) is not int or index < 0 or index in indices:
            raise ValueError('Invalid or duplicate frame index')
        indices.add(index)
        t = f.get('exposure_s')
        elapsed = f.get('exif_elapsed_s')
        if t is not None and (type(t) not in (int, float) or not np.isfinite(t) or t <= 0):
            raise ValueError('Invalid shutter time')
        if elapsed is not None and (type(elapsed) not in (int, float) or not np.isfinite(elapsed)):
            raise ValueError('Invalid elapsed time')
        history.frames.append((index, t, elapsed))
    for index, x, y, r in limb.get('track', []):
        if type(index) is not int or index not in indices or index in history.track:
            raise ValueError('Unmatched or duplicate lunar track')
        history.track[index] = crop.shift(original.canvas, _circle([x, y, r]))
    if 'swept_sha256' not in meta:
        history.warning += 'Moving-limb mask unavailable.'
        return history
    swept = _bits(limb['swept_bits'], original.mono.size, meta['swept_sha256']).reshape(shape)
    n = int(swept.sum())
    if (n != limb['swept_pixels'] or n != meta['swept_pixels']
            or limb.get('single_pixels') != meta.get('single_pixels')):
        raise ValueError('Swept pixel count mismatch')
    history.swept = crop.rect.cut(swept).copy()
    if not frames or not all('used_bits' in f for f in frames):
        history.warning += 'Individual contribution masks unavailable.'
        return history
    if n * len(frames) > 512 << 20:
        raise ValueError('Contribution masks exceed the inspection limit')
    # used_bits is indexed only over true swept positions on the original canvas.
    keep = np.zeros(shape, bool)
    crop.rect.cut(keep)[:] = True
    keep = keep[swept]
    counts = np.zeros(n, np.uint16)
    history.used = {}
    groups = {}
    for f in frames:
        check_cancelled()
        used = _bits(f['used_bits'], n)
        counts += used
        history.used[f['index']] = np.packbits(used[keep])
        if f.get('exposure_s') is not None:
            groups.setdefault(f['exposure_s'], []).append(f['index'])
    if (not counts.all() or ('single_pixels' in limb and
            np.count_nonzero(counts == 1) != limb['single_pixels'])):
        raise ValueError('Inconsistent CoronaHDR contributor counts')
    history.positions = np.flatnonzero(history.swept)
    dtype = np.uint8 if len(frames) <= 255 else np.uint16
    history.counts = counts[keep].astype(dtype)
    diversity = np.zeros(len(history.positions), dtype)
    for group in groups.values():
        union = np.zeros((len(diversity)+7)//8, np.uint8)
        for index in group:
            union |= history.used[index]
        diversity += np.unpackbits(union, count=len(diversity))
    history.diversity = diversity
    return history


@dataclass
class Inspection:
    history: History
    params: dict
    observed: np.ndarray
    valid: np.ndarray | None
    stats: np.ndarray | None
    positive: np.ndarray | None
    alpha: dict

    def support(self, key, region):
        """Eligibility at the model input and target, before neighbourhood/bin failures."""
        name, variant = key
        y, x = region
        step = y.step or 1
        p = self.params
        local = dict(p, sx=(p['sx']-x.start)/step, sy=(p['sy']-y.start)/step, sr=p['sr']/step)
        valid = self.valid[region]
        domain = branch_domain(valid.shape, local, name)
        ael = (name == 'achf' and variant != 'adaptive' or
               name == 'wow' and p.get('wow_mode') == 'ael_bilateral')
        if (ael or name == 'rhef' and p.get('rhef_mode') == 'continuous'
                or name == 'larson_sekanina' and p.get('larson_sekanina_mode') == 'log'):
            domain &= self.positive[region]
        stats = self.stats[region]
        targets = valid & domain
        if ael and not p.get('statistics_separate_ael'):
            targets &= stats
        # Tangential limits the output, while sampling the full statistical input.
        return (stats if name == 'tangential' else stats & domain), targets


def inspect(original, crop, source, params, engine, cancel):
    if crop.shape != source.shape or not np.isfinite([params[k] for k in ('sx','sy','sr')]).all() or params['sr'] <= 0:
        raise ValueError('Check the working image and solar geometry')
    n = original.mono.size
    sidecar = Path(original.path).with_name(Path(original.path).stem.rsplit('_', 1)[0] + '_settings.json')
    scratch = 5*n + 24*original.metadata.get('swept_pixels', 0) + 6*sidecar.stat().st_size
    scratch += source.size*(65 if params.get('statistics_exclude_bright') else 17)
    with cancellation_scope(cancel), IMAGE_MEMORY.pin(source), IMAGE_MEMORY.reserve(
            'CoronaHDR inspection', scratch + (80 << 20)):
        history = read_history(original, crop)
        check_cancelled()
        observed = np.isfinite(source)
        params = dict(params, valid_mask=observed)
        alpha = {}
        with mask_revisions(params):
            cached = engine.batch_storage(source, params, 1)[0] if engine else None
            if engine:
                for name, variant, settings, _ in requests(params):
                    layer = engine.layer(None, source, settings, name, variant, calculate=False)
                    if layer is not None:
                        alpha[name, variant] = layer['alpha']
        try:
            if cached is None and params.get('inner_limit') and params['_inner_limit'].zones is None:
                raise ValueError('Calculate a preview with Protect emission to inspect filter support.')
            prepared, valid, stats = cached or LayerEngine.prepare_observations(source, params)
            result = Inspection(history, params, observed, valid, stats, prepared > 0, alpha)
        except ValueError as error:
            # A failed statistical fit must not hide the underlying observation record.
            history.warning += f' Filter support unavailable. {error}'
            result = Inspection(history, params, observed, None, None, None, alpha)
        IMAGE_MEMORY.track(observed, result.valid, result.stats, result.positive, *vars(history).values(),
                           *(history.used or {}).values())
        return result


@dataclass
class Weights:
    counts: np.ndarray
    diversity: np.ndarray
    total: np.ndarray
    effective: np.ndarray
    largest: np.ndarray
    short_share: np.ndarray | None  # Fraction of total weight at exposures ≤4 ms.


def read_weights(folder, original, crop, history, cancel):
    """Stream one selected job in shutter groups. Never retain a frame cube."""
    from astropy.io import fits

    root = Path(folder)
    shape = original.mono.shape
    frames = history.frames
    if not frames or history.used is None:
        raise ValueError('Need per-frame contribution masks to verify the retained job')
    known_times = all(t is not None for _, t, _ in frames)
    with cancellation_scope(cancel), IMAGE_MEMORY.reserve(
            'CoronaHDR weights', (28 if known_times else 24)*crop.width*crop.height + 4*original.mono.size + (48 << 20)):
        digest = hashlib.sha256()
        with (root/'master.fits').open('rb') as master:
            while block := master.read(1 << 20):
                check_cancelled()
                digest.update(block)
        if digest.hexdigest() != original.metadata['sha256']:
            raise ValueError('The selected master does not match the open image')
        report = _json(root/'report.json')
        if (report['accepted_indices'] != [i for i, _, _ in frames] or
                any(report['inputs'][i]['metadata'].get('exposure_s') != t for i, t, _ in frames)):
            raise ValueError('Retained frame order or shutter times differ from the companion')
        del report
        counts = np.zeros(crop.shape, history.counts.dtype)
        diversity = np.zeros_like(counts)
        total, squares, largest = (np.zeros(crop.shape, np.float32) for _ in range(3))
        short = np.zeros_like(total) if known_times else None
        seen = np.zeros(crop.shape, bool)

        def plane(path):
            with fits.open(root/path, memmap=True, do_not_scale_image_data=True) as hdus:
                hdu = hdus[0]
                header = hdu.header
                if (hdu.shape != shape or header.get('BSCALE', 1) != 1
                        or header.get('BZERO', 0) != 0 or header['BITPIX'] not in (8, 16, 32, -32)):
                    raise ValueError(f'Unsupported weight or count plane in {path}')
                a = crop.rect.cut(hdu.data)
                for start in range(0, crop.height, 128):
                    check_cancelled()
                    sl = slice(start, start+128)
                    yield sl, a[sl]

        groups = {}
        for pos, (index, t, _) in enumerate(frames):
            groups.setdefault(t, []).append((pos, index))
        for t, group in groups.items():
            seen.fill(False)
            for pos, index in group:
                offset = 0
                expected = np.unpackbits(history.used[index], count=len(history.positions))
                for sl, block in plane(f'frame_{pos:03d}/weight.fits'):
                    if not np.isfinite(block).all() or np.any(block < 0):
                        raise ValueError('Invalid frame weights')
                    used = block > 0
                    subset = used[history.swept[sl]]
                    if not np.array_equal(expected[offset:offset+subset.size], subset):
                        raise ValueError('Frame weights disagree with the swept contribution mask')
                    offset += subset.size
                    counts[sl] += used
                    seen[sl] |= used
                    total[sl] += block
                    if short is not None and t <= .004:
                        short[sl] += block
                    squares[sl] += np.square(block, dtype=np.float32)
                    np.maximum(largest[sl], block, out=largest[sl])
            if t is not None:
                diversity += seen
        for sl, block in plane('contributions.fits'):
            if not np.array_equal(block, counts[sl]):
                raise ValueError('Retained contributor counts disagree with weights')
        for sl, block in plane('weight.fits'):
            if (not np.isfinite(squares[sl]).all() or not np.isfinite(block).all()
                    or not np.allclose(block, total[sl], rtol=2e-5, atol=0)):
                raise ValueError('Retained weight sum mismatch')
            valid = counts[sl] > 0
            if np.any(valid & (squares[sl] == 0)):
                raise ValueError('Weights too small to measure reliably')
            np.divide(largest[sl], total[sl], where=valid, out=largest[sl])
            np.divide(np.square(total[sl]), squares[sl], where=valid, out=squares[sl])
            if short is not None:
                np.divide(short[sl], total[sl], where=valid, out=short[sl])
        result = Weights(counts, diversity, total, squares, largest, short)
        IMAGE_MEMORY.track(*vars(result).values())
        return result
