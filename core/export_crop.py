"""Export-only rectangles in native pixel edges. Right and bottom are exclusive."""
from dataclasses import asdict, dataclass
from math import ceil

import numpy as np

# At this size the 1024² exposure sample occupies at most a quarter of the
# frame. The 2048² prominence sample needs twice this area for its allowance.
MIN_STRIP_PIXELS = 4 * 1024**2


@dataclass(frozen=True)
class ExportCrop:
    x: int
    y: int
    width: int
    height: int
    mode: str = 'full'

    def __post_init__(self):
        if (any(type(n) is not int for n in self.bounds) or min(self.x, self.y) < 0
                or min(self.width, self.height) < 1 or self.mode not in ('full', 'first')):
            raise ValueError('Invalid export crop')

    @property
    def bounds(self):
        return self.x, self.y, self.width, self.height

    @classmethod
    def read(cls, record):
        if not isinstance(record, dict):
            raise ValueError('Invalid export crop')
        try:
            return cls(**record)
        except TypeError as exc:
            raise ValueError('Invalid export crop') from exc

    def validate(self, shape):
        if self.x + self.width > shape[1] or self.y + self.height > shape[0]:
            raise ValueError('Export crop extends outside the source image')

    def cut(self, array):
        if array is None:
            return None
        self.validate(array.shape)
        return array[self.y:self.y+self.height, self.x:self.x+self.width]

    def boundary(self, limb):
        x, y, *axes = limb['axes']
        return dict(limb, axes=[x-self.x, y-self.y, *axes])

    def parameters(self, params):
        result = dict(params)
        if 'sx' in params:
            result.update(sx=params['sx']-self.x, sy=params['sy']-self.y)
        if params.get('limb'):
            result['limb'] = self.boundary(params['limb'])
        for key in ('valid_mask', 'statistics_mask', '_nxt_coverage'):
            if params.get(key) is not None:
                result[key] = self.cut(params[key])
        if params.get('geometry_native'):
            model = dict(params['geometry_native'], shape=[self.height, self.width])
            for name in ('metadata', 'fit'):
                if name in model:
                    model[name] = dict(model[name])
            # NXT derives native scale and its safety mask from this model.
            for container, keys in ((model, ('reference', 'solar_reference')),
                                    (model.get('metadata', {}), ('sun', 'moon')),
                                    (model.get('fit', {}), ('circle', 'ellipse'))):
                for key in keys:
                    if container.get(key):
                        x, y, *radii = container[key]
                        container[key] = [x-self.x, y-self.y, *radii]
            result['geometry_native'] = model
        if params.get('inner_limit'):
            info = params['inner_limit']
            result['inner_limit'] = dict(info, boundary=self.boundary(info['boundary']))
        return result

    def prepare(self, params, source):
        """Keep native filter scales. Never rescale a crop as a smaller preview."""
        p = self.parameters(params)
        centers = [(p['sx'], p['sy'])] if 'sx' in p else []
        if p.get('limb'):
            centers.append(p['limb']['axes'][:2])
        if any(not (0 <= round(x) < self.width and 0 <= round(y) < self.height)
               for x, y in centers):
            raise ValueError('Crop first needs the solar and lunar centers. Enlarge the crop or process the full image.')
        if p.get('_inner_limit') is not None:
            from .inner_limit import InnerLimit
            info = p['inner_limit']
            p['_inner_limit'] = InnerLimit(self.cut(p['_inner_limit'].source),
                                           info['boundary'], info['solar_radius'])
        valid = np.isfinite(source)
        if p.get('valid_mask') is not None:
            valid &= p['valid_mask']
        if not valid.any():
            raise ValueError('No observed pixels in this crop. Enlarge the crop or process the full image.')
        p['valid_mask'] = valid
        return p

    def background(self, background, original_shape=None):
        if not background:
            return background
        result = dict(background)
        if 'geometry' in result:
            x, y, r = result['geometry']
            result['geometry'] = (x-self.x, y-self.y, r)
        if result.get('points') is not None:
            from .background import default_sky_grid, sample_grid
            if (original_shape is not None and 'grid' in background and
                    list(map(tuple, result['points'])) == sample_grid(original_shape,
                        background['geometry'], background['radius'], background['grid'])):
                # A regular grid follows the processing canvas. Manual edits
                # are retained verbatim wherever their samples fit.
                if result['grid'] == default_sky_grid(False):
                    result['grid'] = default_sky_grid(True)
                result['points'] = sample_grid((self.height, self.width), result['geometry'],
                                               result['radius'], result['grid'])
                return result
            result['points'] = [(x-self.x, y-self.y) for x, y in result['points']
                                if self.x <= x < self.x+self.width and self.y <= y < self.y+self.height]
        return result

    def export_background(self, background, original_shape, *, neutral_grade):
        """Check the same sky samples during estimation and crop-first export."""
        result = self.background(background, original_shape)
        if neutral_grade and len((result or {}).get('points') or []) < 6:
            raise ValueError('Neutral color grade requires at least six sky samples in the crop. Enlarge the crop or process the full image.')
        return result

    def recipe(self, recipe):
        recipe.update(shape=[self.height, self.width], export_crop=asdict(self),
                      parameters=self.parameters(recipe['parameters']))


def compact_psb(shape, rgb, layers, *, post=False, dark=False, correction=False, calibrate=False):
    """The bounded RGB16 path needs at least four 256-row strips."""
    return (layers == 'psb' and rgb and shape[0] >= 1024
            and sum(map(bool, (post, dark, correction, calibrate))) <= 1)


def prepared_rgb_bytes(pixels, prominences, calibrate=False):
    """Planes already tracked when compact PSB assembly starts, including edge coverage."""
    # Original prominences retain unmasked RGB16 and a separate mask16.
    return pixels * (16 + 8 * bool(prominences) + 12 * bool(calibrate))


def assembly_bytes(pixels, rgb, psb, post=False, *, compact=False, masks=0, grades=0, prominences=False,
                   dark=False, calibrate=False, correction=False, room=0, grade_radius=None):
    """Prefer regular assembly if it fits. Zero room requests the minimum."""
    mask_bytes = 2 * pixels * (masks if psb else int(bool(masks)))
    if compact:
        # 16 B/px for prepared planes and edge coverage, plus 128 B/px for
        # reference, layer alphas, two float64 RGB canvases and bounded row work.
        # Grading uses a private float32 guide and fitting/strip scratch.
        # Allow RGB16 + mask16 per layer, even if the two grades share a mask.
        grading = 24 + 8 * grades if grades else 0
        # NXT's 88 B/px or single-channel B3 scratch fits alongside the 24 B/px
        # composite and 11 B/px reference/coverage within the 128 B/px stage.
        snapshot = 8 * (bool(post) + bool(dark))
        # Full-resolution correction masks coexist with retained RGB16 composites.
        workspace = 128 + grading + snapshot + 48 * bool(correction)
        regular = prepared_rgb_bytes(pixels, prominences, calibrate) + pixels * workspace + mask_bytes
        neutral = grades == 2 and grade_radius is not None and 0 < grade_radius <= pixels**.5
        if (regular > room and pixels >= MIN_STRIP_PIXELS * (2 if prominences else 1)
                and not any((post, dark, calibrate, correction)) and (not grades or neutral)):
            # Mono fusion holds 18 B/px (edge, base, colour, unit) plus 40 scratch.
            # Assembly retains prepared planes (16), reference + validity (9),
            # TIFF + JPEG (9), row scratch (6), optional shared-mask grades (14)
            # and original prominences with a pre-prominence RGB16 merge (14).
            fusion = 58 + 8 * bool(prominences)
            assembly = 40 + 14 * bool(grades) + 14 * bool(prominences)
            strips = pixels * max(fusion, assembly)
            if neutral:
                # Cropping keeps the solar radius. Above the included tenth
                # of the frame, charge the full gradient fit workspace per
                # extra pixel (RGB, coordinates, sorting and sector samples).
                fit = (ceil(6 * grade_radius) + 1) * (ceil(3.3 * grade_radius) + 1)
                strips += 256 * max(0, fit - pixels // 10)
            return min(regular, strips)
        return regular
    return pixels * ((208 if rgb else 128) + (8 * (5 + int(post)) if psb else 0)) + mask_bytes
