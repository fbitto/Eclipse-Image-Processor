"""Original-canvas pixel edges and immutable inputs for reversible working crops."""
from dataclasses import dataclass, asdict
import numpy as np

from .export_crop import ExportCrop


@dataclass(frozen=True)
class SourceCrop:
    x: int
    y: int
    width: int
    height: int
    original_width: int
    original_height: int

    def __post_init__(self):
        if (any(type(n) is not int for n in asdict(self).values()) or
                min(self.width, self.height) < 4):
            raise ValueError('Source crop must contain at least 4 × 4 native pixels')
        self.rect.validate((self.original_height, self.original_width))

    @property
    def rect(self):
        return ExportCrop(self.x, self.y, self.width, self.height)

    @property
    def shape(self):
        return (self.height, self.width)

    @property
    def entire(self):
        return self.shape == (self.original_height, self.original_width)

    @classmethod
    def read(cls, record, shape=None):
        if not isinstance(record, dict):
            raise ValueError('Invalid source crop')
        try:
            crop = cls(**record)
        except TypeError as exc:
            raise ValueError('Invalid source crop') from exc
        if shape is not None and tuple(shape) != (crop.original_height, crop.original_width):
            raise ValueError('The saved source crop belongs to a different original image size')
        return crop

    def shift(self, previous, point):
        x, y, *other = point
        return [x+previous.x-self.x, y+previous.y-self.y, *other]

    def export_frame(self, project):
        """Recover the export rectangle in original pixel edges, even while paused."""
        if 'paused_export_crop' in project:
            frame = ExportCrop.read(project['paused_export_crop'])
            frame.validate((self.original_height, self.original_width))
            if 'export_crop' in project or self.local_export(frame) is not None:
                raise ValueError('Inconsistent paused export crop')
            return frame
        if 'export_crop' in project:
            local = ExportCrop.read(project['export_crop'])
            local.validate(self.shape)
            return ExportCrop(self.x+local.x, self.y+local.y, local.width, local.height, local.mode)
        return None

    def local_export(self, frame):
        """Only a strictly smaller, fully contained frame needs a second crop."""
        x, y = frame.x-self.x, frame.y-self.y
        if (x < 0 or y < 0 or x+frame.width > self.width or y+frame.height > self.height
                or frame.bounds == self.rect.bounds):
            return None
        return ExportCrop(x, y, frame.width, frame.height, frame.mode)


@dataclass(frozen=True, eq=False)
class Original:
    path: str
    mono: np.ndarray
    rgb: np.ndarray | None
    white: float | None
    header: dict
    metadata: dict
    coverage: np.ndarray | None
    thumbnail: np.ndarray
    dtype: np.dtype
    channels: int
    thumbnail_stride: int = 1

    @property
    def canvas(self):
        h, w = self.mono.shape
        return SourceCrop(0, 0, w, h, w, h)

    def inputs(self, crop):
        if (crop.original_height, crop.original_width) != self.mono.shape:
            raise ValueError('Source crop does not match the original')
        return tuple(crop.rect.cut(a) for a in (self.mono, self.rgb, self.coverage))
