"""Export-only rectangles in native pixel edges. Right and bottom are exclusive."""
from dataclasses import asdict, dataclass

import numpy as np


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
            from .background import sample_grid
            if (original_shape is not None and 'grid' in background and
                    list(map(tuple, result['points'])) == sample_grid(original_shape,
                        background['geometry'], background['radius'], background['grid'])):
                # A regular grid follows the processing canvas. Manual edits
                # are retained verbatim wherever their samples fit.
                result['points'] = sample_grid((self.height, self.width), result['geometry'],
                                               result['radius'], result['grid'])
                return result
            result['points'] = [(x-self.x, y-self.y) for x, y in result['points']
                                if self.x <= x < self.x+self.width and self.y <= y < self.y+self.height]
        return result

    def recipe(self, recipe):
        recipe.update(shape=[self.height, self.width], export_crop=asdict(self),
                      parameters=self.parameters(recipe['parameters']))


def assembly_bytes(pixels, rgb, psb, post=False):
    """Output assembly only. Filter and codec workspaces are admitted separately."""
    return pixels * ((208 if rgb else 128) + (8 * (5 + int(post)) if psb else 0))
