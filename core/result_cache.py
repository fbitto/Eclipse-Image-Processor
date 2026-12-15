"""In-process numerical result signatures, including every array-valued mask."""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import numpy as np


_revisions = ContextVar('mask_revisions', default=None)


def array_revision(array):
    """Hash C-order bytes directly. Only strided arrays need a temporary."""
    revisions = _revisions.get()
    if revisions is not None and id(array) in revisions:
        return revisions[id(array)]
    return hashlib.sha256(np.ascontiguousarray(array)).digest()


@contextmanager
def mask_revisions(params):
    """Reuse revisions only during one immutable job, including its helpers."""
    masks = [params.get(k) for k in ('valid_mask', 'statistics_mask')]
    token = _revisions.set({id(a): array_revision(a) for a in masks if isinstance(a, np.ndarray)})
    try:
        yield
    finally:
        _revisions.reset(token)


def parameter_signature(parameters):
    digest = hashlib.sha256(b'pipeline-v3')
    for key, value in sorted(parameters.items()):
        if key == '_inner_limit':
            continue  # runtime object, identified by the public inner_limit signature
        digest.update(key.encode())
        if isinstance(value, np.ndarray):
            digest.update(str((value.shape, value.dtype.str)).encode())
            digest.update(array_revision(value))
        else:
            digest.update(json.dumps(value, sort_keys=True, allow_nan=False).encode())
    return digest.hexdigest()
