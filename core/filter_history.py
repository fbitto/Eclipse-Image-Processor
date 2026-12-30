"""Bounded in-memory timings shared by a window and its export snapshots."""
from collections import deque
from statistics import median
from threading import Lock


def _key(name, variant, settings):
    # Keep algorithms and expensive options separate. Do not retain source
    # identities, arrays, geometry, masks, display edits or project details.
    options = {
        'nafe': ('method', 'window', 'sigma', 'noise_multiple', 'level_step'),
        'wow': ('mode', 'scales', 'noise_reduction'),
        'rhef': ('mode', 'bin_px'),
        'fnrgf': ('mode', 'ord', 'seg', 'bin_px'),
        'nrgf': ('bin_px', 'partial_annuli'),
        'mgn': ('sigmas',),
    }
    if name == 'achf':
        settings = settings.get('achf_ael_parameters', {})
        keys = ('edges', 'sigmas', 'outer_sigma')
    else:
        keys = (name + '_' + option for option in options.get(name, ()))
    return name, variant, tuple(str(settings.get(k)) for k in keys)


class FilterHistory:
    def __init__(self):
        self._samples = deque(maxlen=128)
        self._lock = Lock()

    def record(self, name, variant, settings, pixels, seconds):
        sample = (_key(name, variant, settings), pixels, seconds)
        with self._lock:
            self._samples.append(sample)

    def estimate(self, name, variant, settings, pixels):
        """Scale up to five comparable timings. Never extrapolate a tiny preview."""
        key = _key(name, variant, settings)
        times = []
        with self._lock:
            for other, count, seconds in reversed(self._samples):
                if key == other and pixels <= 2 * count and count <= 2 * pixels:
                    times.append(seconds * pixels / count)
                    if len(times) == 5:
                        break
        return median(times) if times else None
