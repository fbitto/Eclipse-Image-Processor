"""Compare an EIP masked PSB with two native Photoshop renders of that file.

Pass the EIP TIFF as the only argument. See docs/validation.md for the companion
JSX probe and filename conventions. No Photoshop installation is needed here.
"""
import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np
import tifffile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.psb_stream import check_composite, read_document


def check_layers(doc, report):
    """Photoshop reports opacity as a percentage and layers in top-down order.

    The JSX probe traverses in reverse so the rows follow the PSB record order.
    """
    with report.open(encoding='utf-8', newline='') as stream:
        rows = list(csv.reader(stream, delimiter='\t'))
    if not rows or len(rows[0]) != 4:
        raise ValueError(f'No Photoshop inventory in {report}: {rows[:1]}')
    version, width, height, count = rows[0]
    if (int(width), int(height), int(count)) != (doc.width, doc.height, len(doc)):
        raise ValueError('Photoshop canvas or layer count differs from PSB')
    masks = []
    for layer, row in zip(doc, rows[1:-1], strict=True):
        name, mode, opacity, visible, masked = row
        blend = layer.blend_mode.name
        native_mode = {'COLOR': 'COLORBLEND', 'LINEAR_LIGHT': 'LINEARLIGHT'}.get(blend, blend)
        expected = (layer.name, 'BlendMode.' + native_mode, layer.opacity,
                    str(layer.visible).lower(), str(layer.has_mask()).lower())
        actual = (name, mode, round(float(opacity) * 255 / 100), visible, masked)
        if actual != expected:
            raise ValueError(f'Layer mismatch: {actual} vs {expected}')
        if layer.has_mask() and layer.visible and layer.opacity:
            masks.append(name)
    if len(rows[-1]) != 2 or rows[-1][0] != 'TOGGLED' or rows[-1][1] not in masks:
        raise ValueError('No confirmed visible mask toggle')
    return dict(photoshop=version, layers=len(doc), visible_masks=len(masks), toggled=rows[-1][1])


def differences(reference, actual):
    """Absolute per-channel RGB16 errors with a bounded 65536-bin histogram."""
    if (reference.shape != actual.shape or reference.ndim != 3 or reference.shape[-1] != 3
            or any(a.dtype.kind != 'u' or a.itemsize != 2 for a in (reference, actual))):
        raise ValueError('Both inputs must be matching RGB16 images')
    hist = np.zeros(65536, dtype=np.int64)
    changed = 0
    for start in range(0, len(reference), 64):
        rows = slice(start, start + 64)
        delta = np.abs(np.subtract(reference[rows], actual[rows], dtype=np.int32))
        changed += int(np.any(delta, axis=2).sum())
        hist += np.bincount(delta.ravel(), minlength=len(hist))
    return dict(mean=float(hist @ np.arange(len(hist)) / reference.size),
                p99=int(np.searchsorted(hist.cumsum(), .99 * reference.size)),
                maximum=int(np.flatnonzero(hist)[-1]), changed_pixels=changed)


def compare(path):
    def sibling(suffix):
        return path.with_name(path.stem + suffix)

    reference = tifffile.imread(path)
    doc = read_document(sibling('_PS_layers.psb'), reference.shape[:2])
    check_composite(doc._record.image_data.data, reference, 64)
    result = check_layers(doc, sibling('_layers.tsv'))
    native = tifffile.memmap(sibling('_native.tif'), mode='r')
    disabled = tifffile.memmap(sibling('_disabled.tif'), mode='r')
    result.update(shape=reference.shape, recomposition=differences(reference, native),
                  mask_effect=differences(native, disabled))
    if not result['mask_effect']['changed_pixels']:
        raise ValueError('Disabling the mask changed no pixels')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tiff', type=Path)
    print(json.dumps(compare(parser.parse_args().tiff), indent=2))
