"""Optional linear and enhanced RGB NoiseXTerminator passes. Never edit the master."""
import json
from contextlib import nullcontext
from threading import Event
from typing import NamedTuple
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import cv2
import numpy as np
import tifffile

from .cancellation import check_cancelled
from .eclipse_geometry import lunar_support
from .image_data import resize_observed
from .linear_export import split_source_channels
from .memory import IMAGE_MEMORY


def executable():
    # A project must never be able to specify a program to run.
    selected = os.environ.get('EIP_RC_ASTRO')
    if not selected:
        from PySide6.QtCore import QSettings
        selected = QSettings('Eclipse Image Processor', 'NXT').value('executable', '')
    name = 'rc-astro.exe' if os.sys.platform == 'win32' else 'rc-astro'
    path = shutil.which(selected or name)
    if os.sys.platform == 'win32' and path and Path(path).suffix.lower() != '.exe':
        path = None
    if not path and not selected and os.sys.platform == 'darwin':
        path = shutil.which('/usr/local/bin/rc-astro')
    if not path:
        raise ValueError('NXT requires rc-astro. Use Browse, PATH or EIP_RC_ASTRO to locate the executable.')
    return path


def invoke(image, intensity, colour, cancel):
    """Send finite normalized float32 H×W×3 RGB. Only retain safe diagnostics."""
    with tempfile.TemporaryDirectory(prefix='eip-nxt-') as folder:
        src, dst = (Path(folder)/name for name in ('input.tif', 'output.tif'))
        tifffile.imwrite(src, image, photometric='rgb')
        args = [executable(), '--json', 'nxt', str(src), '--ml-version', '3.1',
                '--di', str(intensity), '--dc', str(colour), '--iterations', '1',
                '--depth', '32F', '-o', str(dst)]
        if cancel.is_set():
            raise ValueError('NXT cancelled')
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        with subprocess.Popen(args, creationflags=flags, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            try:
                while True:
                    check_cancelled()
                    if cancel.is_set():
                        raise ValueError('NXT cancelled')
                    try:
                        output, _ = proc.communicate(timeout=.2)
                        break
                    except subprocess.TimeoutExpired:
                        continue
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        info = dict(model='3.1', iterations=1, intensity=intensity, colour=colour)
        failure = None
        complete = False
        for line in output.decode('utf8', errors='replace').splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get('topic') == 'device':
                info['device'] = event.get('device')
            if event.get('topic') == 'version':
                info['cli'] = event.get('cliVersion')
            if event.get('event') == 'error':
                message = str(event.get('message', '')).lower()
                failure = ('Check the NXT licence' if 'licen' in message else
                           'Check the installed NXT 3.1 model' if 'model' in message else
                           'Check the CLI, licence, model and compute device')
            if event.get('phase') == 'complete':
                complete = True
        if proc.returncode or failure or not complete or not dst.is_file():
            raise ValueError('NXT failed. ' + (failure or 'Check rc-astro, licence and model 3.1'))
        with tifffile.TiffFile(dst) as tif:
            page = tif.pages[0]
            if (len(tif.pages) != 1 or page.shape != image.shape or page.dtype != np.float32
                    or page.photometric != tifffile.PHOTOMETRIC.RGB
                    or page.tags.valueof('Orientation', 1) != 1):
                raise ValueError('Invalid NXT RGB32F canvas or orientation')
            result = page.asarray()
        if not np.isfinite(result).all() or result.min() < 0 or result.max() > 1:
            raise ValueError('NXT returned invalid normalized samples')
        return result, info


def prepare(baseline, intensity, colour, boundary, protection, cancel):
    """Return a separate working source and retain pre-NXT arrays for float export."""
    if not intensity and not colour:
        return baseline
    rgb = baseline['rgb']
    if rgb is None:
        raise ValueError('NXT requires linear RGB')
    if not (0 <= intensity <= 1 and 0 <= colour <= 1):
        raise ValueError('Invalid NXT strength')
    with IMAGE_MEMORY.reserve('NXT preparation', baseline['full'].size * 88):
        valid = np.isfinite(rgb).all(axis=2)
        valid = lunar_support(valid, dict(limb=boundary))
        coverage = baseline.get('coverage')
        if coverage is not None:
            valid &= coverage
        meta = baseline.get('model', {}).get('metadata', {})
        if meta.get('moon'):
            x, y, radius = meta['moon']
            valid = lunar_support(valid, dict(sx=x, sy=y, sr=radius), meta.get('filter_margin') or 0)
        if protection is not None:
            protection.apply(baseline['full'].copy(), valid)
        processed, info = _denoise(rgb, valid, intensity, colour, cancel)
        mono, _ = split_source_channels(processed)
        preview = resize_observed(mono, baseline['preview'].shape[::-1])
        return dict(baseline, full=mono, rgb=processed, preview=preview,
                    nxt=info, linear_baseline=(baseline['full'], rgb))


def _denoise(rgb, valid, intensity, colour, cancel, scale=1.):
    """Blend normalized float32 RGB on supported pixels, distances in native pixels."""
    if not valid.any():
        raise ValueError('No eligible corona for NXT')
    # CLI cannot accept NaN. Zeros are temporary, never delivered into holes.
    image = np.zeros_like(rgb, dtype=np.float32, order='C')
    low = min(0., float(np.min(rgb, where=valid[..., None], initial=0.)))
    high = float(np.max(rgb, where=valid[..., None], initial=0.))
    if high <= 0 or not np.isfinite(high-low):
        raise ValueError('NXT needs positive finite signal')
    np.subtract(rgb, low, out=image, where=valid[..., None])
    image /= high-low
    output, info = invoke(image, intensity, colour, cancel)
    del image
    check_cancelled()
    if cancel.is_set():
        raise ValueError('NXT cancelled')
    output *= high-low
    output += low
    # Suppress the strongest placeholder effects. This cannot guarantee isolation.
    distance = cv2.distanceTransform(valid.astype('uint8'), cv2.DIST_L2, 5)
    weight = np.clip((distance*scale-8)/24, 0, 1)
    if not weight.any():
        raise ValueError('Too little supported corona for NXT')
    processed = rgb.copy()
    for first in range(0, len(rgb), 128):
        check_cancelled()
        sl = slice(first, first+128)
        use = weight[sl] > 0
        before = rgb[sl][use]
        processed[sl][use] = before + weight[sl][use, None]*(output[sl][use]-before)
    info.update(normalization=[low, high], guard_px=8, feather_px=24)
    return processed, info


class PostResult(NamedTuple):
    key: tuple
    valid: np.ndarray
    before: np.ndarray
    after: np.ndarray
    report: dict


def postprocess(rgb, source, params, settings, cancel=None, previous=None, *, workspace_reserved=False):
    """Denoise the enhanced H×W×3 composite before appearance adjustments."""
    intensity, colour = settings['intensity'], settings['colour']
    if not (0 <= intensity <= 1 and 0 <= colour <= 1):
        raise ValueError('Invalid NXT strength')
    if not intensity and not colour:
        return rgb, None
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError('NXT postprocessing requires RGB')
    cancel = cancel or Event()
    check_cancelled()
    if cancel.is_set():
        raise ValueError('NXT cancelled')
    # Compact PSB assembly already holds this workspace on its engine's budget.
    with nullcontext() if workspace_reserved else IMAGE_MEMORY.reserve('NXT postprocessing', source.size * 88):
        valid = np.isfinite(source) & np.isfinite(rgb).all(axis=2)
        valid &= params.get('valid_mask', True)
        coverage = params.get('_nxt_coverage', params.get('statistics_mask'))
        if coverage is not None:
            if coverage.shape != source.shape:
                coverage = cv2.resize(coverage.astype(np.float32), source.shape[::-1],
                                      interpolation=cv2.INTER_AREA) >= 1.
            valid &= coverage
        valid = lunar_support(valid, params)
        model = params.get('geometry_native', {})
        scale = model.get('shape', source.shape)[0] / source.shape[0]
        meta = model.get('metadata', {})
        if meta.get('moon'):
            x, y, radius = meta['moon']
            valid = lunar_support(valid, dict(sx=x/scale, sy=y/scale, sr=radius/scale),
                                  (meta.get('filter_margin') or 0)/scale)
        protection = params.get('_inner_limit')
        if protection is not None:
            protection.apply(source.copy(), valid)
        key = (intensity, colour, scale)
        if (previous is not None and previous.key == key and np.array_equal(previous.valid, valid)
                and np.array_equal(previous.before, rgb, equal_nan=True)):
            return previous.after, previous
        result, info = _denoise(rgb, valid, intensity, colour, cancel, scale)
        return result, PostResult(key, valid, rgb, result, info)


def test_installation(cancel):
    """Exercise the licensed model on a synthetic gradient without opening user files."""
    ramp = np.linspace(.05, .95, 512, dtype=np.float32)
    image = np.broadcast_to(ramp[None, :, None], (512, 512, 3)).copy()
    _, info = invoke(image, .5, .5, cancel)
    return 'NXT 3.1 ready · ' + str(info.get('device') or executable())
