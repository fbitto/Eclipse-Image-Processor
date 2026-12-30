"""Dark-structure enhancement inspired by PixInsight's DarkStructureEnhance.

Independent approximation of the multiscale-mask/midtones approach described
by Carlos Sonnenstein and Oriol Lehmkuhl's DSE v1.1 (2009), not a parity port.
"""
import operator

import numpy as np
from scipy.ndimage import convolve1d

from .cancellation import check_cancelled


def _b3_smooth(image, layers, valid=None):
    """Undecimated B3 residual; reflect spatial edges, never mix RGB channels."""
    result = image.copy()
    for level in range(layers):
        check_cancelled()
        step = 2 ** level
        kernel = np.zeros(4 * step + 1)
        kernel[::step] = np.array([1, 4, 6, 4, 1]) / 16
        support = None if valid is None else valid.astype(float)
        if support is not None:
            result = np.where(valid if result.ndim == 2 else valid[..., None], result, 0.)
        for axis in (0, 1):
            result = convolve1d(result, kernel, axis=axis, mode="reflect")
            if support is not None:
                support = convolve1d(support, kernel, axis=axis, mode="reflect")
        if support is not None:
            denominator = support if result.ndim == 2 else support[..., None]
            result = np.divide(result, denominator, out=np.zeros_like(result), where=denominator > 0)
    return result


def dark_structure_enhance(image, amount=0.4, layers=8, iterations=1, *, valid=None):
    """Return ``(enhanced, mask)`` as float64 arrays without changing input.

    Input: finite, nonempty H×W grayscale or H×W×3 RGB display image in [0, 1].
    No automatic stretch or normalization of the input. Integer camera data
    must first be scaled to [0, 1]; this is a display effect, not calibration.
    ``layers`` (1–12) sets the B3 residual scale in native pixels. ``amount``
    (0–0.99) maps to midtones balance 0.5 + amount/2; zero is exact bypass.
    ``iterations`` (1–10) reuses one fixed H×W mask in [0, 1]. Optional H×W
    ``valid`` excludes missing samples from smoothing and enhancement; their
    original values are retained and their enhancement mask is zero.
    """
    source = np.asarray(image)
    if source.dtype.kind not in "uif":
        raise ValueError("image must contain real numeric samples")
    source = np.asarray(source, dtype=np.float64)
    if (source.ndim not in (2, 3) or not source.size
            or (source.ndim == 3 and source.shape[2] != 3)):
        raise ValueError("image must be finite grayscale or RGB data in [0, 1]")
    if valid is not None:
        valid = np.asarray(valid, dtype=bool)
        if valid.shape != source.shape[:2]:
            raise ValueError("valid must match the image canvas")
    for first in range(0, len(source), 128):
        check_cancelled()
        rows = slice(first, first + 128)
        samples = source[rows] if valid is None else source[rows][valid[rows]]
        if not np.isfinite(samples).all() or np.any(samples < 0) or np.any(samples > 1):
            raise ValueError("observed samples must be finite and in [0, 1]")
    del samples
    try:
        layers = operator.index(layers)
        iterations = operator.index(iterations)
        amount = float(amount)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("invalid enhancement parameters") from error
    if not 1 <= layers <= 12 or not 1 <= iterations <= 10:
        raise ValueError("layers must be 1–12 and iterations must be 1–10")
    if not np.isfinite(amount) or not 0 <= amount <= 0.99:
        raise ValueError("amount must be in [0, 0.99]")

    # B3 needs full spatial support, but each channel is independent.
    planes = source[..., None] if source.ndim == 2 else source
    mask = np.zeros(source.shape[:2], np.float64)
    for plane in np.moveaxis(planes, -1, 0):
        residual = _b3_smooth(plane, layers, valid)
        np.subtract(residual, plane, out=residual, where=True if valid is None else valid)
        np.maximum(residual, 0, out=residual)
        mask += residual
        del residual
    mask /= planes.shape[-1]
    if valid is not None:
        mask[~valid] = 0
    peak = mask.max()
    if peak > 0:
        mask /= peak
    # shortcut: B3 cleanup approximates DSE's deringing/recursive noise reduction;
    # use PixInsight reference outputs before claiming pixel-level compatibility.
    mask = np.clip(_b3_smooth(mask, 1, valid), 0, 1)
    if valid is not None:
        mask[~valid] = 0
    weight = mask if source.ndim == 2 else mask[..., None]
    result = source.copy()
    midtones = 0.5 + amount / 2
    if amount:
        for first in range(0, len(source), 128):
            rows = slice(first, first + 128)
            block = result[rows]
            if valid is not None:
                missing = ~valid[rows]
                block[missing] = 0
            for _ in range(iterations):
                check_cancelled()
                darkened = ((midtones - 1) * block
                            / ((2 * midtones - 1) * block - midtones))
                block += weight[rows] * (darkened - block)
            if valid is not None:
                block[missing] = source[rows][missing]
    return result, mask


def presentation_dark_structure(image, valid, settings):
    """Shared preview/export effect with dyadic native-pixel scale adaptation."""
    options = settings.get('dark_structure', {})
    native_shape = options.get('native_shape', image.shape[:2])
    scale = float(np.sqrt(np.prod(image.shape[:2]) / np.prod(native_shape)))
    layers = int(np.clip(options.get('layers', 8) + np.floor(np.log2(scale) + .5), 1, 12))
    return dark_structure_enhance(image, amount=options.get('amount', 0.),
                                  layers=layers, iterations=options.get('iterations', 1), valid=valid)
