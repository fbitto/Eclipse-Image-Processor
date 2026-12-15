"""One lazily computed native emission map shared by preview and export."""
from threading import Lock

import cv2
import numpy as np

from . import ael_inner as ael
from .cancellation import check_cancelled
from .eclipse_geometry import lunar_support


class InnerLimit:
    def __init__(self, source, boundary, radius):
        self.source = source
        self.signature = dict(method='AEL 1.6.1', boundary=boundary, solar_radius=radius,
                              rgb=source.ndim == 3)
        self.lock = Lock()
        self.zones = None

    def __deepcopy__(self, memo):
        return self  # immutable source and geometry shared across job snapshots

    def _build(self):
        boundary = self.signature['boundary']
        cx, cy, a, b, angle = boundary['axes']
        radius = self.signature['solar_radius']
        half = int(np.ceil(max(a, b) + max(260, 160 * radius / 440.603 + 150))) + 3
        x, y = max(0, int(cx)-half), max(0, int(cy)-half)
        self.crop = np.s_[y:int(cy)+half, x:int(cx)+half]
        raw = self.source[self.crop]
        valid = np.isfinite(raw)
        if raw.ndim == 3:
            valid = valid.all(axis=2)
        mx, my = cx-x, cy-y
        if boundary['mode'] == 'contour':
            _, labels = cv2.connectedComponents((~valid).astype(np.uint8))
            label = labels[round(my), round(mx)]
            if not label:
                raise ValueError('Measured lunar gap missing from inner-limit source')
            inside = labels == label
        else:
            local = dict(boundary, axes=[mx, my, a, b, angle])
            inside = ~lunar_support(np.ones_like(valid), dict(limb=local))
        distance = cv2.distanceTransform((~inside).astype(np.uint8), cv2.DIST_L2, 5)
        distance[inside] = -1
        self.geometry = ael.EclipseGeometry(valid.shape, (mx, my), max(a, b), radius, distance)
        check_cancelled()
        zones = ael.inner_zones(raw, valid & ~inside, self.geometry)
        check_cancelled()
        # Subtract only detected emission, retaining any background correction.
        self.delta = np.zeros(valid.shape, np.float32)
        haze = (zones.classes == 7) & ~zones.core
        if raw.ndim == 3:
            self.delta[haze] = (zones.clean[haze] - raw[haze]) @ np.array(
                [.299, .587, .114], np.float32)
        zones.clean = None
        self.zones = zones

    def apply(self, prepared, valid):
        """Modify private H×W filter arrays only. Keep every native core pixel out."""
        with self.lock:
            if self.zones is None:
                self._build()
        check_cancelled()
        core, delta = self.zones.core, self.delta
        if prepared.shape == self.source.shape[:2]:
            valid[self.crop] &= ~core
            prepared[self.crop] += delta
        else:
            # Reduce on the full canvas to preserve subpixel alignment at crop edges.
            canvas = np.zeros(self.source.shape[:2], np.float32)
            size = prepared.shape[::-1]
            canvas[self.crop] = core
            valid &= cv2.resize(canvas, size, interpolation=cv2.INTER_AREA) == 0
            canvas[self.crop] = delta
            prepared += cv2.resize(canvas, size, interpolation=cv2.INTER_AREA)
        prepared[~valid] = np.nan

    def check(self, layer):
        pair = tuple(layer[k][self.crop].astype(np.float32)/65535 for k in ('image', 'alpha'))
        result = ael.inner_limit({'layer': pair}, self.zones.core, self.geometry,
                                 valid=self.zones.seen)['layers']['layer']
        measure = result['measure']
        measure['d50_per_sector'] = [float(v) if np.isfinite(v) else None
                                     for v in measure['d50_per_sector']]
        if not np.isfinite(result['measure']['d50_error_median_px']):
            result['measure']['d50_error_median_px'] = None
        return result


def diagnostics(engine, worker, source, params):
    """Report only matching native cached layers, never stale preview results."""
    from .layer_engine import requests
    layers = {}
    missing = []
    for name, variant, settings, _ in requests(params):
        layer = engine.layer(worker, source, settings, name, variant, calculate=False)
        key = variant or name
        if layer is None or 'inner_limit' not in layer['mapping']:
            missing.append(key)
        else:
            layers[key] = layer['mapping']['inner_limit']
    report = dict(layers=layers, pending=missing)
    if len(layers) > 1:
        report['between'] = ael.inner_limit_between(
            [(k, v['measure']['d50_per_sector']) for k, v in layers.items()])
    return report
