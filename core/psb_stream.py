"""Bounded I/O for the RGB16 PSB layout emitted by EIP (psd-tools 1.26)."""
from pathlib import Path
import struct

import numpy as np

from .cancellation import check_cancelled


class RowPlane:
    """Read-only uint16 image for consecutive row reads and export crops."""
    dtype = np.dtype(np.uint16)

    def __init__(self, shape, read, top=0, left=0):
        self.shape, self.read = shape, read
        self.top, self.left = top, left

    def __len__(self):
        return self.shape[0]

    def __getitem__(self, rows):
        if isinstance(rows, tuple):
            rows, columns = rows
            y, bottom, dy = rows.indices(self.shape[0])
            x, right, dx = columns.indices(self.shape[1])
            if dy != 1 or dx != 1:
                raise ValueError('PSB crops require consecutive rows and columns')
            shape = (max(0, bottom - y), max(0, right - x))
            return RowPlane(shape, self.read, self.top + y, self.left + x)
        first, last, step = rows.indices(len(self))
        if step != 1:
            raise ValueError('PSB planes require consecutive rows')
        if first >= last or not self.shape[1]:
            return np.empty((max(0, last-first), self.shape[1]), self.dtype)
        return self.read(self.top + first, self.top + last, self.left, self.shape[1])

    @classmethod
    def stage(cls, directory, plane):
        """Store an exact filter plane. Close every handle before Windows cleanup."""
        import tempfile
        height, stride = plane.shape
        if plane.dtype != cls.dtype:
            raise ValueError('Expected a uint16 filter plane')
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as stream:
            path = stream.name
            for start in range(0, height, 128):
                check_cancelled()
                block = np.ascontiguousarray(plane[start:start+128])
                if stream.write(memoryview(block).cast('B')) != block.nbytes:
                    raise OSError('Incomplete filter plane write')

        def read(first, last, left, width):
            result = np.empty((last-first, width), np.uint16)
            with open(path, 'rb') as stream:
                # A narrow crop must never pull in a full-width canvas.
                for offset in range(0, len(result), len(result) if width == stride else 1):
                    check_cancelled()
                    stream.seek(2 * ((first + offset) * stride + left))
                    block = result if width == stride else result[offset]
                    if stream.readinto(block) != block.nbytes:
                        raise ValueError('Truncated staged filter plane')
            return result
        return cls(plane.shape, read)


class FileSlice:
    """Immutable address in a staged document or a compressed spool file."""

    def __init__(self, path, start, length):
        self.path, self.start, self.length = path, start, length

    def __len__(self):
        return self.length

    def blocks(self, chunk=4 << 20):
        with open(self.path, 'rb') as stream:
            stream.seek(self.start)
            remaining = self.length
            while remaining:
                check_cancelled()
                data = stream.read(min(chunk, remaining))
                if not data:
                    raise ValueError('Truncated PSB channel')
                remaining -= len(data)
                yield data


class DiskChannel:
    """ChannelData protocol used by psd-tools when computing and writing Lr16."""

    def __init__(self, compression, data):
        self.compression = compression
        self.data = data

    @property
    def _length(self):
        return 2 + len(self.data)

    def write(self, fp, **kwargs):
        fp.write(struct.pack('>H', int(self.compression)))
        for block in self.data.blocks():
            if fp.write(block) != len(block):
                raise OSError('Incomplete PSB channel write')
        return self._length


def read_document(path, shape):
    """Parse metadata only. Validate section sizes before exposing channel offsets."""
    from psd_tools import PSDImage
    from psd_tools.constants import Compression, Tag
    from psd_tools.psd import PSD
    from psd_tools.psd.header import FileHeader
    from psd_tools.psd.color_mode_data import ColorModeData
    from psd_tools.psd.image_resources import ImageResources
    from psd_tools.psd.layer_and_mask import ChannelDataList, ChannelImageData, LayerRecords
    from psd_tools.psd.tagged_blocks import TaggedBlocks

    path = Path(path)
    size = path.stat().st_size
    with path.open('rb') as stream:
        def read(fmt):
            n = struct.calcsize('>'+fmt)
            data = stream.read(n)
            if len(data) != n:
                raise ValueError('Truncated PSB metadata')
            return struct.unpack('>'+fmt, data)

        header = FileHeader.read(stream)
        if (header.version, header.depth, header.height, header.width) != (2, 16, *shape):
            raise ValueError('PSB header does not match the package')
        record = PSD(header=header, color_mode_data=ColorModeData.read(stream),
                     image_resources=ImageResources.read(stream))
        length, = read('Q')
        end = stream.tell()+length
        # The writer emits empty standard layer info, an empty global mask,
        # then one 64-bit-length Lr16 block, padded to four bytes.
        standard, global_mask, tag, lr_size = read('QI8sQ')
        lr_end = stream.tell()+lr_size
        if (standard or global_mask or tag != b'8BIMLr16' or end > size or
                lr_end + (-lr_size % 4) != end):
            raise ValueError('Unexpected PSB layer section')
        count, = read('h')
        if count <= 0:
            raise ValueError('Invalid PSB layer count')
        records = LayerRecords.read(stream, count, version=2)
        channels = ChannelImageData()
        for layer in records:
            group = ChannelDataList()
            for info in layer.channel_info:
                check_cancelled()
                if info.length < 2 or stream.tell()+info.length > lr_end:
                    raise ValueError('Invalid PSB channel length')
                compression = Compression(read('H')[0])
                block = FileSlice(path, stream.tell(), info.length-2)
                group.append(DiskChannel(compression, block))
                stream.seek(len(block), 1)
            channels.append(group)
        if stream.tell() != lr_end:
            raise ValueError('PSB layer channel extent mismatch')
        blocks = TaggedBlocks()
        blocks.set_data(Tag.LAYER_16, layer_count=count, layer_records=records,
                        channel_image_data=channels)
        record.layer_and_mask_information.tagged_blocks = blocks
        stream.seek(end)
        if read('H')[0] != Compression.RAW or stream.tell()+6*shape[0]*shape[1] != size:
            raise ValueError('PSB merged RGB length or compression mismatch')
        record.image_data.data = FileSlice(path, stream.tell(), size-stream.tell())
    return PSDImage(record)


def check_composite(data, expected, rows):
    """Compare planar big-endian samples against interleaved uint16 RGB."""
    h, w = expected.shape[:2]
    with open(data.path, 'rb') as stream:
        stream.seek(data.start)
        for k in range(3):
            for first in range(0, h, rows):
                check_cancelled()
                target = expected[first:first+rows, :, k]
                raw = stream.read(target.size*2)
                if len(raw) != target.size*2 or not np.array_equal(
                        np.frombuffer(raw, '>u2').reshape(target.shape), target):
                    raise ValueError(f'PSB merged channel mismatch: {k}')
