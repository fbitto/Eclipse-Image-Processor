"""Advisory native export costs. Never calculate a layer or reserve memory."""
import shutil
import tempfile

import numpy as np

from .diagnostics import size
from .export_crop import assembly_bytes, compact_psb
from .layer_engine import plan_tasks, requests
from .layer_scheduler import select, serial_peak
from .parallelism import CPU_CORES, layer_workers
from .radial_profile import active_profile
from .result_cache import mask_revisions

# Reference seconds per 26.65 MP when this session has no comparable sample.
_REFERENCE_PIXELS = 26_650_000
_SECONDS = dict(nafe=108, wow=51, ael_iso_01=21, nrgf=10, rhef=4,
                ael_iso_04=7, mgn=6, tangential=5, fnrgf=2, ael_angular_4=2)


def _schedule(tasks, durations, workers, room, assembly=0):
    """Simulate completion events with the live scheduler's admission rules.

    Room stays fixed for the projection. If even a serial job cannot fit,
    model the minimum viable budget and report the shortfall separately.
    """
    queue = list(tasks)
    room = max(room, serial_peak(queue, assembly)[0])
    active = {}
    elapsed = peak = retained = 0
    while queue or active:
        busy = sum(t.scratch for t in active)
        ready = select(queue, workers - len(active), room - retained - busy,
                       CPU_CORES, active, assembly)
        for task in ready:
            retained += task.output
            active[task] = elapsed + durations[task.label]
        labels = {t.label for t in ready}
        queue = [t for t in queue if t.label not in labels]
        peak = max(peak, retained + sum(t.scratch for t in active))
        elapsed = min(active.values())
        active = {t: end for t, end in active.items() if end > elapsed}
    return max(peak, retained + assembly), elapsed


def _disk_bytes(output, rgb, layers, filters, masks, *, linear, post, correction,
                prominences, grades, dark):
    """Uncompressed output allowance and additional temporary space, in bytes."""
    # Presented RGB16, preview JPEG, optional float32 sources + validity.
    final = 9 + (5 + 12 * rgb if linear or layers else 0) + 8 * prominences
    temporary = 0
    if layers:
        # Input reference, base, possible edge fade and enabled presentation layers.
        count = filters + 3 + rgb + post + grades + dark + prominences
        masks += grades + prominences
        # Each layer has at most RGBA16 plus an optional user mask.
        channels = 8 * count + 2 * masks
        final += channels + 6
        if layers == 'psb':
            # Opaque black backing and optional native adjustment group. During
            # staging, a spooled copy can coexist with the entire written PSB.
            channels += 8 + 64 * correction
            final += 8 + 64 * correction
            temporary = channels
        else:
            final += 1 + 6 * prominences  # VALID and optional corona composite.
    return int(1.1 * output * final) + (2 << 20), int(1.1 * output * temporary)


def forecast(*args, **kwargs):
    """Return the advisory text without allocating filter or disk workspace."""
    return export_plan(*args, **kwargs)[0]


def export_plan(engine, source, params, rgb, layers, folder, crop=None, post=False, *,
             cold=False, correction=False, snapshot=True, linear=True,
             prominences=False, grades=0, dark=False, calibrate=False, grade_radius=None):
    """Return the forecast, staging bytes and extra warning for pending filters."""
    if crop:
        crop.validate(source.shape)
    first = crop and crop.mode == 'first'
    if first:
        source = crop.cut(source)
        params = crop.prepare(params, source)
    elif snapshot and not cold and 'valid_mask' not in params:
        params = dict(params, valid_mask=np.isfinite(source))
    pixels = source.size
    output = crop.width * crop.height if crop else pixels
    filters = requests(params)
    pending = []
    masks = 0
    with mask_revisions(params):
        for name, variant, settings, _ in filters:
            masks += int(active_profile(settings, variant or name) is not None)
            if first or cold or engine.layer(None, source, settings, name, variant, False) is None:
                pending.append((name, variant, settings))
        _, shared = engine.batch_storage(source, params, len(pending), cold=bool(first or cold))

    tasks = plan_tasks(source, pending)
    durations = {}
    measured = 0
    for task in tasks:
        seconds = engine.history.estimate(task.name, task.variant, task.settings, pixels)
        if seconds is None:
            seconds = _SECONDS.get(task.variant or task.name, 8) * pixels / _REFERENCE_PIXELS
        else:
            measured += 1
        durations[task.label] = seconds

    with engine.memory.lock:
        room = max(0, engine.memory._current_limit() - engine.memory.used)
    # The export worker has already charged its snapshot when it logs a forecast.
    copy = pixels * (source.itemsize + 1) if snapshot else 0
    workers = layer_workers(source, len(tasks)) if tasks else 1
    psb = layers == 'psb'
    compact = compact_psb(source.shape, rgb, layers, post=post, dark=dark,
                          correction=correction, calibrate=calibrate)
    options = dict(compact=compact, masks=masks if layers else 0, grades=grades,
                   prominences=prominences, dark=dark, calibrate=calibrate,
                   correction=correction, grade_radius=grade_radius)
    retained = sum(task.output for task in tasks)
    from .limb_protection import protection_bytes
    protection = protection_bytes(source.shape, params)
    regular = protection + assembly_bytes(pixels, rgb, psb, post, room=float('inf'), **options)
    assembly = protection + assembly_bytes(pixels, rgb, psb, post, room=room-copy-shared-retained-protection, **options)
    if correction and not compact:
        assembly += 128 * output
    final, temporary = _disk_bytes(output, rgb, layers, len(filters), masks, linear=linear,
                                   post=post, correction=correction, prominences=prominences,
                                   grades=grades, dark=dark)
    staged = 0
    warnings = []
    try:
        free = shutil.disk_usage(folder).free
        volume = f'{size(free)} free'
        if assembly < regular and retained and final + temporary + retained <= free:
            staged = retained
            temporary += staged
            tasks = [task.staged() for task in tasks]
        if final + temporary > free:
            warnings.append(f'Disk space may be short by ~{size(final + temporary - free)}')
    except OSError:
        volume = 'free space unknown'
    disk = final + temporary
    peak, filter_time = _schedule(tasks, durations, workers, room - copy - shared, assembly)
    workspace = copy + shared + peak
    shortage = ''
    if workspace > room:
        minimum, stage = serial_peak(tasks, assembly)
        warning = f'Image budget short by ~{size(workspace-room)}'
        if tasks:
            shortage = f'{warning} · {stage} sets the minimum of {size(copy + shared + minimum)}'
        warnings.append(shortage or warning)

    # Full-frame composition still runs on the working image when trimming
    # after filters. File writing and verification scale with output area.
    # Editable masks still need to be evaluated on a cache hit.
    presentation = 3 + (.4 * masks if layers else 0)
    io = (presentation * pixels + (17 if psb else 9 if layers else 1) * output) / _REFERENCE_PIXELS
    low = max(1, round((filter_time + io) * .8))
    high = max(low + 1, round((sum(durations.values()) + io) * 1.5))
    if tasks:
        basis = f'{measured}/{len(tasks)} filters timed this session'
        if measured < len(tasks):
            basis += f' · {len(tasks)-measured} reference'
    else:
        basis = 'No filter calculations needed'
    profile_label = 'radial profile' if masks == 1 else 'radial profiles'
    lines = [
        f'{len(filters)-len(tasks)}/{len(filters)} filters cached · {masks} {profile_label}',
        f'Estimated time ~{low}–{high} s',
        basis,
        f'Peak workspace +{size(workspace)} · {size(room)} available',
        f'Disk allowance ~{size(disk)} · {volume}',
    ]
    if temporary:
        lines.append(f'Uncompressed ~{size(final)} · Temp ~{size(temporary)}')
    if staged:
        lines.append(f'Temporary filter planes use {size(staged)} of that space.')
    if post:
        # Both RGB32F files exist before trimming or spooling PSB channels.
        nxt_files = 24 * pixels
        lines.append(f'NXT uses ~{size(nxt_files)} for temporary RGB files. External process memory is excluded.')
        try:
            free = shutil.disk_usage(tempfile.gettempdir()).free
            if free < nxt_files:
                warnings.append(f'NXT temporary space may be short by ~{size(nxt_files-free)}')
        except OSError:
            warnings.append('NXT temporary space unknown')
    if post or cold:
        lines.append('Time excludes background preparation and external processing.')
    lines.extend('Warning — ' + warning for warning in warnings)
    return '\n'.join(lines), staged, shortage
