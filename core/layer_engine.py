"""Independent linear-input layers and Photoshop-style display composition.

Sources are immutable arrays owned by a job. Two source identities (fast/native)
are retained, with one cached result per filter/ACHF variant. Pixel/geometry edits
invalidate the affected signatures; visibility, opacity and display never do.
"""
from collections import OrderedDict
from contextlib import nullcontext
from contextvars import ContextVar
from threading import RLock
import time
import numpy as np

from .cancellation import ProcessingCancelled, check_cancelled
from .parallelism import CPU_CORES, layer_workers, filter_cpu_budget
from .image_data import observed_image
from .result_cache import mask_revisions, parameter_signature
from .memory import IMAGE_MEMORY
from .limb_protection import fnrgf_limb_mask, protected_alpha, protection_bytes
from .filter_history import FilterHistory
from .presentation import normalized_base
from .layer_scheduler import Task, dispatch, serial_peak
from .diagnostics import filter_memory, log, size, timing

# AEL author's personal stack, with Tangential in the structure-detail layers.
STACK_ORDER = ('nrgf', 'fnrgf', 'rhef', 'mgn', 'achf', 'wow', 'nafe', 'tangential', 'larson_sekanina')
ORDER = tuple(name for name in STACK_ORDER if name != 'achf')
# Start expensive native layers early. Composition always follows STACK_ORDER.
COSTS = dict(nafe=12, wow=11, ael_iso_01=10, nrgf=9, rhef=8, ael_iso_04=7,
             adaptive=6, mgn=5, tangential=4, fnrgf=3, ael_angular_4=2, larson_sekanina=1)
VARIANTS = ('adaptive', 'ael_iso_01', 'ael_iso_04', 'ael_angular_4')
LABELS = dict(adaptive='ACHF_ADAPTIVE', ael_iso_01='ACHF_AEL_ISO_01',
              ael_iso_04='ACHF_AEL_ISO_04', ael_angular_4='ACHF_AEL_ANGULAR')


def requests(params):
    """Ordered active layers; the family checkbox gates ACHF inclusion flags."""
    result = []
    for name in STACK_ORDER:
        if name != 'achf':
            if params.get(name+'_enabled', False):
                result.append((name, None, params, True))
            continue
        if not params.get('achf_enabled', False):
            continue
        for variant in VARIANTS:
            settings = dict(params.get('achf_variants', {}).get(variant, {}))
            enabled = settings.get('enabled', variant == 'adaptive')
            if not enabled:
                continue
            p=dict(params,achf_variant=variant,achf_enabled=True)
            if variant == 'adaptive':
                p['achf_str']=params.get('achf_adaptive_strength',params.get('achf_str',10))
            else:
                from .ael_achf import AEL_PRESETS
                preset=dict(AEL_PRESETS[variant]); preset.update(settings)
                p.update(achf_str=preset['strength'],achf_ael_parameters=preset)
            p['achf_opacity']=settings.get('opacity',params.get('achf_opacity',50))
            result.append(('achf',variant,p,enabled))
    return result


def opacity(name, params, enabled=True):
    value=float(params.get(name+'_opacity',40 if name == 'nrgf' else 50)) / 100
    if not np.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('Layer opacity must be between 0 and 100 percent')
    return round(value*255)/255 if enabled and params.get(name+'_str',100) != 0 else 0.


def blend(base, image, alpha, mode, amount):
    from .layer_export import overlay, linear_light
    if mode == 'Multiply':
        weight=alpha*amount
        return base*(1-weight)+(base*image)*weight
    return (linear_light if mode == 'Linear Light' else overlay)(base,image,alpha,amount)


def display_base(source, params, display):
    from .presentation import quantize_u16
    valid=params.get('valid_mask')
    observed=source if valid is None else np.where(valid,source,np.nan)
    if display.get('mode') == 'ael_presentation':
        from .presentation import ael_tone_map
        return quantize_u16(ael_tone_map(observed,np.isfinite(observed),display))
    return quantize_u16(normalized_base(observed,display))


def colour_display(rgb, source, display):
    """Quantized RGB Color samples for the explicitly supplied base recipe."""
    from .colour import colour_layer
    from .presentation import quantize_u16, u16_to_unit
    if display.get('mode') == 'ael_presentation':
        from .presentation import ael_tone_map
        return u16_to_unit(quantize_u16(ael_tone_map(rgb,np.isfinite(source) & np.isfinite(rgb).all(axis=-1),display)))
    return u16_to_unit(quantize_u16(colour_layer(rgb,source,display)))


# Per-pixel working estimates include NumPy temporaries and native workspaces.
# The shared preparation and uint16 output pairs are reserved separately.
SCRATCH_BPP = {'fnrgf': 208, 'rhef': 208, 'wow': 320, 'mgn': 256}
_batch = ContextVar('layer_batch', default=None)


def _native_radial_geometry(source, params):
    h, w = source.shape
    return (4_000_000 <= source.size <= np.iinfo(np.uint32).max
            and max(h, w) <= 2 * min(h, w)
            and 0 <= params.get('sx', -1) < w and 0 <= params.get('sy', -1) < h)


def _scratch_bytes(name, source, params):
    # Native measurements include float intermediates and layer encoding.
    # Retain conservative defaults for legacy operators and parallel MGN scales.
    if name == 'rhef' and params.get('rhef_mode') == 'continuous':
        from .radial_continuous import scratch_bytes
        if (source.size >= 4_000_000 and params.get('rhef_bin_px') == 2.
                and params.get('rhef_quantiles', 257) == 257):
            # Monotonic radial distance spans at most the image diagonal.
            bins = int(np.ceil(np.hypot(*source.shape) / 2)) + 1
            bounded = _native_radial_geometry(source, params) and not params.get('rhef_noise_confidence')
            return scratch_bytes(source.size, table_bytes=bins * 257 * 8, bounded=bounded)
        return scratch_bytes(source.size)
    if (name == 'fnrgf' and params.get('fnrgf_mode') == 'continuous'
            and source.size >= 4_000_000 and params.get('fnrgf_ord', 6) <= 6):
        return 144 * source.size
    if (name == 'fnrgf' and params.get('fnrgf_mode') == 'legacy'
            and source.size >= 4_000_000 and params.get('fnrgf_ord') == 3
            and params.get('fnrgf_seg') == 32 and params.get('fnrgf_nbins', 0) >= 100
            and params.get('fnrgf_radial_binning', 'linear') == 'linear'
            and params.get('fnrgf_rmax') == 60):
        table = 64 * 32 * params['fnrgf_nbins']
        outer = 6 * params.get('sr', np.inf)
        if _native_radial_geometry(source, params) and outer <= min(source.shape):
            # At 100+ linear bins even the outermost ring occupies under
            # 1/8 of this canvas. Clipping it at a crop edge only removes
            # samples. The worker cap keeps all concurrent fits under 1/8.
            return 72 * source.size + (64 << 20) + table * 5 // 4
        if outer <= min(source.shape)/2:
            return (112 * source.size + table) * 5 // 4
    if name == 'nrgf' and params.get('nrgf_partial_annuli') == 'ael_161' and source.size >= 4_000_000:
        # The measured two-pixel rings use 26 B/sample for sorted data
        # and residuals, plus two 8-byte run vectors, masks and output.
        # Allow for block scratch, spline coefficients and angular cells.
        if (_native_radial_geometry(source, params)
                and params.get('nrgf_bin_px', 2.) * params.get('nrgf_scale', 1.) == 2.):
            return 72 * source.size + (64 << 20)
        return 154 * source.size * 5 // 4
    if name == 'mgn' and source.size * 5 * 8 > 256 * 1024**2:
        from .filter_settings import MGNSettings, MGN
        from .masked_filters import MGN_ROWS
        settings = MGNSettings.from_parameters(params)
        if (_native_radial_geometry(source, params) and settings.sigmas == MGN.sigmas
                and settings.truncate == MGN.truncate):
            # One scale at a time. Both blurs need their full halo.
            halo = 2 * int(max(settings.sigmas) * settings.truncate + .5)
            strip = min(source.shape[0], MGN_ROWS + 2*halo) * source.shape[1]
            fit = 32 * source.size + 72 * strip
            return max(56 * source.size, fit) * 5 // 4 + (32 << 20)
        return 112 * source.size * 5 // 4
    # Ring encoding follows the filter. Allow 64 B/px plus 25% for
    # radii, masks, detail, row-major indices and strip scratch.
    normalization = params.get('normalization_mode', 'compatible')
    ring_display = 80 * source.size if normalization == 'compatible' else 0
    if name == 'achf' and params.get('achf_variant') == 'ael_angular_4':
        # The polar grid grows quadratically with the most distant corner.
        h, w = source.shape
        x, y = params['sx'], params['sy']
        farthest = np.hypot(max(x, w-x), max(y, h-y))
        columns = int(np.ceil(2*np.pi*farthest/1.5)) + 8
        polar_cells = (int(np.ceil(farthest)) + 1) * columns
        settings = params.get('achf_ael_parameters', {})
        if (_native_radial_geometry(source, params) and params.get('achf_ael_scale', 1.) == 1.
                and normalization in ('revised', 'compatible')
                and settings.get('encoding', 'normalization') == 'normalization'
                and settings.get('angular_sigma') == 1. and settings.get('outer_sigma') == 4.):
            from .ael_achf import ANGULAR_WORKERS
            # Two padded float32 polar planes and either forward or inverse strips.
            strips = ANGULAR_WORKERS * max(64 * columns * 40, 128 * w * 56)
            polar = 24 * source.size + 8 * polar_cells + strips
            return max(ring_display, max(56 * source.size, polar) * 5 // 4 + (64 << 20))
        return max(112 * source.size, 48 * source.size + 16 * polar_cells)
    if name == 'wow' and params.get('wow_mode') == 'ael_bilateral':
        from .ael_wow import scratch_bytes
        return scratch_bytes(source.shape, params)
    if name == 'nafe':
        from .ael_nafe import scratch_bytes
        return scratch_bytes(source.shape, params, params.get('_nafe_level_workers', 2))
    if name == 'achf' and params.get('achf_ael_parameters', {}).get('edges') == 'unbiased':
        from .ael_achf import AEL_PRESETS
        variant = params.get('achf_variant')
        settings = params['achf_ael_parameters']
        if (source.size >= 4_000_000 and variant in ('ael_iso_01', 'ael_iso_04')
                and tuple(settings.get('sigmas', ())) == AEL_PRESETS[variant]['sigmas']
                and settings.get('outer_sigma') == AEL_PRESETS[variant]['outer_sigma']):
            if (_native_radial_geometry(source, params)
                    and params.get('achf_ael_scale', 1.) == 1.
                    and normalization in ('revised', 'compatible')
                    and settings.get('encoding', 'normalization') == 'normalization'):
                from .ael_edges import native_fit_bytes
                return max(ring_display, native_fit_bytes(source.shape, max(settings['sigmas']), CPU_CORES))
            # Retain the previous allowance outside the measured native route.
            halo = int(8 * max(settings['sigmas']))
            workspace = 56 * 1024**2 + 32 * (256 + halo) * (512 + halo)
            floor = 124 if variant == 'ael_iso_01' else 132
            model = 112 * source.size + min(8, CPU_CORES) * workspace
            return max(floor * source.size, model) * 5 // 4
        # Float64 edge moments and 6x6 systems live alongside the full-image buffers.
        return 192 * source.size + 224 * min(source.size, 131072) + 768 * min(source.size, 32768)
    if name == 'tangential':
        from .tangential import scratch_bytes
        bounded = (_native_radial_geometry(source, params)
                   and (normalization == 'revised' or
                        (normalization == 'compatible' and params.get('nrgf_scale', 1.) == 1.))
                   and params.get('tangential_encoding', 'normalization') == 'normalization'
                   and not params.get('tangential_denoise', 0.))
        scratch = scratch_bytes(source.shape, params['sx'], params['sy'], bounded=bounded)
        return max(ring_display, scratch)
    return SCRATCH_BPP.get(name, 192) * source.size


def plan_tasks(source, pending):
    """Build the same priority order and memory choices for scheduling and estimates."""
    # Longest first: the slowest layer never starts last behind short ones.
    pending.sort(key=lambda item: -COSTS.get(item[1] or item[0], 1))
    tasks = []
    for name, variant, settings in pending:
        levels = ()
        native_nafe = False
        if name == 'nafe':
            from .ael_nafe import NATIVE_PIXELS, preferred_workers, scratch_bytes
            native_nafe = source.size >= NATIVE_PIXELS
            maximum = preferred_workers(source.shape, settings)
            levels = tuple(scratch_bytes(source.shape, settings, n) for n in range(1, maximum+1))
        scratch = levels[-1] if levels else _scratch_bytes(name, source, settings)
        tasks.append(Task(name, variant, settings, LABELS.get(variant, name.upper()), scratch, levels,
                          output=4 * source.size, native_nafe=native_nafe))
    return tasks


class LayerEngine:
    def __init__(self, memory=IMAGE_MEMORY, *, history=None):
        self.history = history if history is not None else FilterHistory()
        self.sources=OrderedDict()
        self._preparation_lock = RLock()
        self.staging = None
        self.memory = memory
        self._lock = memory.lock
        with self._lock:
            memory.caches.add(self)

    def evict_inactive(self, needed):
        with self._lock:
            for key in list(self.sources):
                if self.memory.used + needed <= self.memory.limit:
                    break
                if not self.memory.pins[key]:
                    del self.sources[key]

    def copy_for_export(self, source):
        with self.memory.pin(source), self.memory.reserve('Export snapshot', source.nbytes):
            copied = source.copy()
            self.memory.track(copied)
            return copied

    def clear(self):
        with self._lock:
            self.sources.clear()

    def snapshot(self, source, copied_source):
        """Share immutable layer arrays with an isolated export-worker cache."""
        result=LayerEngine(self.memory, history=self.history)
        self.memory.track(source, copied_source)
        with self._lock:
            cached=self.sources.get(id(source))
            if cached is not None:
                result.sources[id(copied_source)]=(copied_source,dict(cached[1]))
        return result

    def absorb(self, snapshot, copied_source, original_source):
        """Retain completed export layers for the unchanged source on the GUI thread."""
        with snapshot._lock:
            cached=snapshot.sources.get(id(copied_source))
            additions=dict(cached[1]) if cached is not None else {}
        if additions:
            with self._lock:
                self._entries(original_source).update(additions)

    def _entries(self, source):
        with self._lock:
            identity=id(source)
            if identity not in self.sources:
                self.sources[identity]=(source,{})
                self.memory.track(source)
            while len(self.sources) > 2:
                victim = next((k for k in self.sources if k != identity and not self.memory.pins[k]), None)
                if victim is None:
                    break
                del self.sources[victim]
            self.sources.move_to_end(identity)
            return self.sources[identity][1]

    def edge_alpha(self, source, params):
        """Cache display-only edge coverage independently of filter and colour edits."""
        from .presentation_edges import black_edge_alpha
        scale=params.get('nrgf_scale',1.)
        signature=parameter_signature(dict(valid=params.get('valid_mask'),scale=scale,
                                            geometry={k:params.get(k) for k in ('sx','sy','sr','limb')}))
        entries=self._entries(source)
        slot=('display_edge',None)
        with self._lock:
            cached=entries.get(slot)
        if cached is not None and cached[0]==signature:
            return cached[1]
        with self.memory.pin(source, params.get('valid_mask')), self.memory.reserve(
                'Edge coverage', source.size * 48):
            alpha=black_edge_alpha(source,params.get('valid_mask'),scale,params)
            self.memory.track(alpha)
        check_cancelled()
        with self._lock:
            entries[slot]=(signature,alpha)
        return alpha

    def layer(self, worker, source, params, name, variant=None, calculate=True):
        # A key contains only this filter's controls and shared spatial/support data.
        shared=('sx','sy','sr','limb','inner_limit','spatial_scale','valid_mask','statistics_mask')
        controls={k:v for k,v in params.items() if
                  k in shared or k.startswith('statistics_') or
                  (k.startswith(name+'_') and not k.endswith(('_enabled','_opacity')))}
        if name=='achf' or name=='tangential' and params.get('tangential_encoding','normalization')=='normalization' or name=='fnrgf' and params.get('fnrgf_mode')=='continuous':
            controls['normalization_mode']=params.get('normalization_mode','compatible')
        for key in ('achf_variants','achf_adaptive_strength','achf_variant','fnrgf_adaptive_fade'):
            controls.pop(key,None)
        if name == 'achf':
            if variant == 'adaptive':
                controls.pop('achf_ael_parameters',None)
                controls.pop('achf_background',None)
            controls['variant']=variant
            if variant != 'adaptive':
                settings=dict(params.get('achf_ael_parameters',{}))
                settings.pop('opacity',None); settings.pop('enabled',None)
                if settings.get('encoding','normalization')=='normalization':
                    settings.pop('encoding',None);settings.pop('contrast',None)
                elif settings.get('encoding')=='bounded':
                    controls.pop('normalization_mode',None)
                controls={'settings':settings, 'strength':params['achf_str'],
                          **{k:v for k,v in controls.items() if not k.startswith('achf_')}}
                controls['achf_ael_scale']=params.get('achf_ael_scale',1.)
        if name == 'tangential' or (name == 'achf' and variant == 'adaptive'):
            controls['encoding_scale']=params.get('nrgf_scale',1.)
            if controls.get('normalization_mode') == 'revised':
                limits = params.get('layer_display', {}).get('normalization_range')
                if limits is not None:
                    controls['native_normalization_range'] = np.asarray(limits)
        signature=parameter_signature(controls)
        slot=(name,variant)
        with self._lock:
            entries = self._entries(source) if calculate else self.sources.get(id(source), (None, {}))[1]
            cached=entries.get(slot)
        if cached is not None and cached[0] == signature:
            return cached[1]
        if not calculate:
            return None
        started=time.perf_counter()
        batch = _batch.get()
        in_batch = batch is not None and batch[:2] == (self, id(source))
        # Direct layer calls need admission too. Batch helpers inherit their
        # reservation via copy_context and must not reserve a second time.
        pin = nullcontext() if in_batch else self.memory.pin(
            source, params.get('valid_mask'), params.get('statistics_mask'))
        reservation = nullcontext() if in_batch else self.memory.reserve(
            name.upper(), _scratch_bytes(name, source, params) + 10 * source.size)
        with pin, reservation:
            label = LABELS.get(variant, name.upper())
            scratch = params.get('_admitted_scratch') if in_batch else None
            if scratch is None:
                scratch = _scratch_bytes(name, source, params)
            log('FILTER', f'{label} started | {source.shape[1]} × {source.shape[0]} | '
                f'{filter_cpu_budget()} CPU threads | Estimated scratch {size(scratch)}')
            try:
                with filter_memory(label, scratch):
                    value = self._calculate(worker, source, params, name, variant)
            except ProcessingCancelled:
                log('CANCEL', f'{label} cancelled after {time.perf_counter()-started:.3f} s')
                raise
            except Exception:
                log('ERROR', f'{label} failed after {time.perf_counter()-started:.3f} s')
                raise
            if self.staging is not None:
                from .psb_stream import RowPlane
                for key in ('image', 'alpha'):
                    value[key] = RowPlane.stage(self.staging, value[key])
            else:
                (batch[2] if in_batch else self.memory).track(value['image'], value['alpha'])
                self._share_alpha(entries, value)
        check_cancelled()
        with self._lock:
            entries[slot]=(signature,value)
        elapsed = time.perf_counter() - started
        self.history.record(name, variant, params, source.size, elapsed)
        durations=value.get('timings',{})
        detail=(f" (filter {durations['filter']:.3f}s, encoding {durations['encoding']:.3f}s)" if durations else '')
        timing(f'[FILTER: {LABELS.get(variant,name.upper())}] Calculated in {elapsed:.3f}s{detail}')
        return value

    def _share_alpha(self, entries, value):
        # Charge before sharing. Never hold the memory lock during comparisons.
        with self._lock:
            alphas = {id(layer['alpha']): layer['alpha'] for (key, _), (_, layer) in entries.items()
                      if key in STACK_ORDER}
        for alpha in alphas.values():
            if alpha.flags.writeable or value['alpha'].flags.writeable:
                continue
            for start in range(0, len(alpha), 128):
                check_cancelled()
                rows = slice(start, start + 128)
                if not np.array_equal(alpha[rows], value['alpha'][rows]):
                    break
            else:
                value['alpha'] = alpha
                return

    @staticmethod
    def _observation_signature(params):
        controls = {k: v for k, v in params.items()
                    if k in ('sx', 'sy', 'sr', 'limb', 'inner_limit', 'valid_mask') or k.startswith('statistics_')}
        return parameter_signature(controls)

    def batch_storage(self, source, params, count, *, cold=False):
        """Return held observations and additional preparation bytes."""
        cached = None
        if count and not cold:
            signature = self._observation_signature(params)
            with self._lock:
                entries = self.sources.get(id(source), (None, {}))[1]
                entry = entries.get(('observations', None))
                if entry is not None and entry[0] == signature:
                    cached = entry[1]
        shared = 6 * source.size if count and cached is None else 0
        return cached, shared

    @staticmethod
    def prepare_observations(source, params):
        """Build private native or preview observations without touching layer caches."""
        from .statistics_support import statistics_support
        prepared, valid = observed_image(source, params.get('valid_mask'), dtype=np.float32)
        if params.get('valid_mask') is not None:
            valid = valid.copy()
        if params.get('limb'):
            from .eclipse_geometry import lunar_support
            valid = lunar_support(valid, params)
            if not valid.any():
                raise ValueError('Lunar boundary excludes all observations')
            prepared[~valid] = np.nan
        if params.get('inner_limit'):
            params['_inner_limit'].apply(prepared, valid)
        statistics = statistics_support(prepared, params, valid)
        if np.array_equal(statistics, valid):
            statistics = valid
        arrays = (prepared, valid, statistics)
        for array in arrays:
            array.setflags(write=False)
        check_cancelled()
        return arrays

    def _observations(self, source, params):
        """One immutable float32 canvas and masks per source/support revision."""
        signature = self._observation_signature(params)
        entries = self._entries(source)
        slot = ('observations', None)
        with self._lock:
            cached = entries.get(slot)
            if cached is not None and cached[0] == signature:
                return cached[1]
        arrays = self.prepare_observations(source, params)
        with self._lock:
            batch = _batch.get()
            account = batch[2] if batch and batch[:2] == (self, id(source)) else self.memory
            account.track(*arrays)
            entries[slot] = (signature, arrays)
        return arrays

    def _calculate(self, worker, source, params, name, variant):
        from .pipeline import apply_filter
        from .layer_export import branch_domain, neutral_layer, linear_detail_layer
        normalization=params.get('normalization_mode','compatible')
        if normalization not in ('compatible','revised'):raise ValueError('Unknown filter normalization')
        revised=normalization=='revised'
        batch = _batch.get()
        held = batch[3] if batch and batch[:2] == (self, id(source)) else None
        if held is None:
            with self._preparation_lock:
                held = self._observations(source, params)
        prepared, valid, statistics = held
        p=dict(params,valid_mask=valid)
        if not statistics.all():
            p["statistics_mask"]=statistics
        else:
            p.pop("statistics_mask",None)
        for family in (*ORDER,'achf'):
            p[family+'_enabled']=family == name
        p[name+'_str']=100
        p['fnrgf_apply_mask']=0
        p['statistics_targets']=True
        if name in ('fnrgf', 'rhef'):
            p['operator_output']=True
        if name == 'tangential':
            p['tangential_gain']=1.
            p['tangential_detail_only']=True
        if name == 'achf' and variant == 'adaptive':
            p['achf_boost']=10
            p['achf_background']=0
        filter_start=time.perf_counter()
        ael=name == 'achf' and variant != 'adaptive'
        ael_wow=name == 'wow' and p.get('wow_mode') == 'ael_bilateral'
        separate_ael=p.get('statistics_separate_ael',False)
        # _observations already restricts immutable statistics to valid pixels.
        ael_support=valid if separate_ael else statistics
        if name == 'nrgf':
            from .nrgf import nrgf_layer
            values, mapping = nrgf_layer(prepared, p, valid & statistics,targets=valid)
        elif name == 'nafe':
            from .ael_nafe import nafe_layer
            values, mapping = nafe_layer(prepared,p,statistics,targets=valid)
        elif ael_wow:
            from .ael_wow import ael_wow_layer
            values, mapping = ael_wow_layer(prepared,p,ael_support,statistics=statistics if separate_ael else None)
        elif ael:
            from .ael_achf import ael_achf_layer
            values,mapping=ael_achf_layer(prepared,p['sx'],p['sy'],p['sr'],ael_support,
                p.get('achf_ael_scale',1.),variant,p.get('achf_ael_parameters'),
                statistics=statistics if separate_ael else None,revised=revised,
                shared_profile=p.get("_shared_iso_profile"))
        elif name == 'larson_sekanina':
            from .filters import larson_sekanina_residual
            values=larson_sekanina_residual(prepared,p['sx'],p['sy'],p['sr'],
                p.get('larson_sekanina_radial',0.),p.get('larson_sekanina_angular',3.),valid & statistics,
                nearby_delta=p.get('larson_sekanina_nearby_delta',0.),target_valid=valid,
                input_mode=p.get('larson_sekanina_mode','linear'), independent_limb=bool(p.get('limb')))
        else:
            filtered=apply_filter(worker,prepared,p,process_label='INDEPENDENT '+name.upper(),
                                  verbose=False, prepared_input=True)
            values=(filtered-float(p.get('achf_background',10))/100*prepared if name == 'achf' else filtered)
        filter_seconds=time.perf_counter()-filter_start
        encoding_start=time.perf_counter()
        domain=valid.copy() if name == 'nafe' else branch_domain(source.shape,p,name) & valid
        model_targets = not (ael or ael_wow) or separate_ael
        if not model_targets:
            domain &= statistics
        domain &= np.isfinite(values)
        if ael or ael_wow or (name == 'rhef' and p.get('rhef_mode') == 'continuous'):
            domain &= (prepared>0) & np.isfinite(values)
        if name == 'larson_sekanina' and p.get('larson_sekanina_mode') == 'log':
            domain &= prepared>0
        mode='Multiply' if name in ('nrgf', 'fnrgf') else 'Linear Light' if name == 'larson_sekanina' else 'Overlay'
        if name=='tangential' and params.get('tangential_encoding','normalization') not in ('normalization','source_relative'):
            raise ValueError('Unknown Tangential contrast mapping')
        if name=='tangential' and params.get('tangential_encoding')=='source_relative':
            from .tangential_encoding import source_relative_detail
            image,mapping=source_relative_detail(values,prepared,valid & statistics,domain,params['sx'],params['sy'],params['sr'],gain=float(params.get('tangential_gain',1.)))
            image=np.where(domain,image,.5)
        elif revised and (name in ('tangential','achf') and not ael):
            from .ael_achf import signed_detail_layer
            limits=params.get('layer_display',{}).get('normalization_range')
            if limits is not None and (len(limits)!=2 or not np.isfinite(limits).all() or limits[1]<limits[0]):
                raise ValueError('Signed detail needs a finite ordered native normalization range')
            reference_range=float(limits[1]-limits[0]) if limits is not None else float(np.ptp(prepared[valid].astype(float)))
            gain=float(params.get('tangential_gain',1.) if name=='tangential' else params.get('achf_boost',20)/10)
            image,mapping=signed_detail_layer(values,domain,max(reference_range*.01,np.finfo(np.float32).tiny),gain)
            image=np.where(domain,image,.5)
            mapping.update(scale_units='working linear intensity',reference='native normalization range' if limits is not None else 'observed input range')
        elif revised and name=='fnrgf' and p.get('fnrgf_mode')=='continuous':
            from .ael_achf import signed_detail_layer
            image,mapping=signed_detail_layer(values,domain,1.)
            image=np.where(domain,image,1.)
            mapping.update(scale_units='dimensionless FNRGF contrast',radial_interpolation='cubic; bounded to populated model runs',constant=bool(np.ptp(values[domain])==0) if domain.any() else True)
        elif name == 'nrgf':
            image=np.where(domain, values, 1.)
        elif ael or ael_wow or name in ('rhef', 'nafe'):
            image=np.where(domain,values,.5)
            if name == 'rhef':
                mapping=dict(encoding='Upsilon-curved ranks; no display renormalization')
                if p.get('rhef_mode') == 'continuous':
                    mapping.update(upstream_version='1.4.1',
                        upstream_commit='17029c9284748c087adcd0d40241f7e3faf8d778',
                        operator='global radial quantiles; AEL reference precision',
                        extensions='custom quantiles, targets, confidence; application Overlay blend')
        elif name == 'larson_sekanina':
            if p.get('larson_sekanina_mode','linear') == 'log':
                image=np.where(domain,.5+.5*values,.5)
                mapping=dict(center=0.,scale=1.,input='log luminance',units='dimensionless',formula='0.5 + D/2')
            else:
                image,mapping=linear_detail_layer(values,domain,np.ptp(prepared[domain & statistics]) if (domain & statistics).any() else 0.,statistics)
                mapping['input']='linear luminance; supported statistical input span'
        elif name == 'tangential' or (name == 'achf' and variant == 'adaptive'):
            from types import SimpleNamespace
            from .ael_achf import display_detail_rings
            yy,xx=np.ogrid[:source.shape[0],:source.shape[1]]
            radii=np.hypot(xx-params['sx'],yy-params['sy'])
            good=domain & np.isfinite(values)
            if (good & statistics).any():
                floor=float(max(float(np.max(np.abs(values[good & statistics])))*np.finfo(np.float32).eps, np.finfo(np.float32).tiny))
                image,mapping=display_detail_rings(values,good,SimpleNamespace(radius_map=lambda:radii),
                    width_px=2*params.get('nrgf_scale',1.),noise_floor=floor,sparse_spread=True,statistics=statistics)
                gain=float(params.get('tangential_gain',1.) if name == 'tangential' else params.get('achf_boost',20)/10)
                if not np.isfinite(gain) or not 0 <= gain <= 5:
                    raise ValueError('Detail gain must lie in [0, 5]')
                image=np.where(good,.5+gain*(image-.5),.5)
                mapping=dict(mapping,gain=gain,sparse_spread=True,constant=bool(np.ptp(values[good])==0))
            else:
                image=np.full(source.shape,.5)
                mapping=dict(constant=True)
        else:
            image,mapping=neutral_layer(values,domain,statistics)
        if name == 'mgn' or (name == 'wow' and not ael_wow):
            mapping=dict(mapping,edges='observed support; no mirrored/replicated samples',
                         backend='normalized Gaussian' if name=='mgn' else 'normalized B3; local bilateral variance; erf significance')
        if name == "mgn" and p.get("mgn_omitted_sigmas_px"):
            mapping=dict(mapping,omitted_sigmas_px=p["mgn_omitted_sigmas_px"],resolution="approximate preview; unresolved bands omitted")
        if mode == 'Multiply' and mapping.get('constant',False):
            image=np.ones_like(image)
        strength=float(params.get(name+'_str',100))/100
        maximum=2 if name == 'larson_sekanina' else 1
        if not np.isfinite(strength) or not 0 <= strength <= maximum:
            raise ValueError(f'Filter gain/strength must be between 0 and {100*maximum} percent')
        # Strength changes encoded contrast, opacity independently controls blending.
        image=(1+(image-1)*strength if mode == 'Multiply' else .5+(image-.5)*strength)
        alpha=domain.astype(float)
        if name == 'rhef' and params.get('rhef_noise_confidence', 0.) > 0:
            from .statistics_support import radial_confidence
            yy,xx=np.ogrid[:source.shape[0],:source.shape[1]]
            radii=np.hypot(xx-params['sx'],yy-params['sy'])
            alpha*=radial_confidence(prepared,radii,params.get('rhef_bin_px',1.),
                                     valid & statistics,params['rhef_noise_confidence'],target_valid=valid)
        if name == 'fnrgf' and params.get('fnrgf_mode', 'legacy') == 'continuous' and params.get('fnrgf_fade',0.) > 0:
            yy,xx=np.ogrid[:source.shape[0],:source.shape[1]]
            radii=np.hypot(xx-params['sx'],yy-params['sy'])
            ramp=np.clip(np.minimum(radii-params['fnrgf_rad']/10*params['sr'],
                params.get('fnrgf_rmax',30)/10*params['sr']-radii)/params['fnrgf_fade'],0,1)
            alpha*=ramp*ramp*(3-2*ramp)
        if name == 'fnrgf' and params.get('fnrgf_apply_mask',0):
            yy,xx=np.ogrid[:source.shape[0],:source.shape[1]]
            alpha *= fnrgf_limb_mask(np.hypot(xx-params['sx'], yy-params['sy']), params)
        if revised and (name=='achf' and (not ael or p.get('achf_ael_parameters',{}).get('encoding','normalization')=='normalization') or name=='tangential' and params.get('tangential_encoding','normalization')=='normalization' or name=='fnrgf' and p.get('fnrgf_mode')=='continuous'):
            mapping=dict(mapping,normalization_revision='EIP revised 2026-11-08',compatibility='original implementation remains available')
        from .presentation import quantize_u16
        result=dict(image=quantize_u16(image),alpha=quantize_u16(alpha),mode=mode,mapping=mapping)
        protection = params.get('_inner_limit')
        if protection is not None and source.shape == protection.source.shape[:2]:
            mapping['inner_limit'] = protection.check(result)
        result['image'].setflags(write=False)
        result['alpha'].setflags(write=False)
        result["timings"]=dict(filter=filter_seconds,encoding=time.perf_counter()-encoding_start)
        return result

    def prepare(self, worker, source, params, *, assembly=0):
        """Calculate only cache misses concurrently; never blend in finish order."""
        check_cancelled()
        with self.memory.pin(source, params.get('valid_mask'), params.get('statistics_mask')), mask_revisions(params):
            return self._prepare(worker, source, params, assembly)

    def _prepare(self, worker, source, params, assembly):
        pending = []
        cached = []
        for name, variant, settings, _ in requests(params):
            if self.layer(worker, source, settings, name, variant, calculate=False) is None:
                pending.append((name, variant, settings))
            else:
                cached.append(LABELS.get(variant, name.upper()))
        if cached:
            log('FILTER', 'Reusing cached layers: ' + ', '.join(cached))
        if not pending:
            return 0
        # Both ISO requests in this batch have the same source, geometry and
        # masks. Only the spline mode can differ. Never retain it across jobs.
        iso = [p for name, variant, p in pending
               if name == 'achf' and variant in ('ael_iso_01', 'ael_iso_04')]
        if len(iso) == 2:
            profiles = {}
            lock = RLock()

            def shared_profile(key, calculate):
                with lock:
                    check_cancelled()
                    if key not in profiles:
                        profiles[key] = calculate()
                    return profiles[key]

            for p in iso:
                p['_shared_iso_profile'] = shared_profile
        tasks = plan_tasks(source, pending)
        if self.staging is not None:
            tasks = [task.staged() for task in tasks]
        held, shared = self.batch_storage(source, params, len(tasks))
        outputs = sum(t.output for t in tasks)
        minimum, stage = serial_peak(tasks, assembly)
        label = stage + ' filter batch' if stage != 'Output assembly' else stage
        log('MEMORY', f'{label} | First queued {tasks[0].label} | Preparation {size(shared)} | '
            f'{len(tasks)} pending outputs {size(outputs)} | Serial peak {size(minimum)} | '
            f'Assembly {size(assembly)}')
        workers = layer_workers(source, len(tasks))
        with self.memory.reserve_layers(label, shared, minimum) as batch:
            # Keep matching observations alive if another job replaces the cache entry.
            token = _batch.set((self, id(source), batch, held))
            try:
                return self._dispatch(worker, source, tasks, workers, batch, assembly)
            finally:
                _batch.reset(token)

    def _dispatch(self, worker, source, tasks, workers, batch, assembly):
        log('FILTER', f'{len(tasks)} layers to calculate | Up to {workers} concurrent workers')
        print(f'[FILTERS] Calculating {len(tasks)} layers at {source.shape[1]}×{source.shape[0]}; up to {workers} in parallel')

        def calculate(task):
            settings = dict(task.settings, _admitted_scratch=task.scratch)
            self.layer(worker, source, settings, task.name, task.variant)

        return dispatch(tasks, workers, CPU_CORES, batch, calculate, assembly)

    def render(self, worker, source, params, display, calculate=True, base=None):
        if source is None or np.ndim(source) != 2 or not np.size(source):
            raise ValueError('Layer composition needs a nonempty 2D image')
        with self.memory.pin(source, base, params.get('valid_mask'), params.get('statistics_mask')), \
             mask_revisions(params):
            # Filters finish before we allocate the composition workspace. Keep
            # their cached outputs pinned and charged across the handoff.
            workspace = source.size * 40 + protection_bytes(source.shape, params)
            if calculate:
                computed = self.prepare(worker, source, params, assembly=workspace)
                if not computed and requests(params):
                    print('[FUSION] Reusing calculated layers; no filters recalculated')
            with self.memory.reserve('Layer composition', workspace):
                result = self._render(worker, source, params, display, calculate, base)
                self.memory.track(result)
                return result

    def _render(self, worker, source, params, display, calculate, base):
        from .presentation import row_strips, u16_to_unit
        from .parallelism import map_in_threads
        if base is None:
            base=u16_to_unit(display_base(source,params,display))
        reveal=float(display.get('blend',1.))
        if not np.isfinite(reveal) or not 0 <= reveal <= 1:
            raise ValueError('Reveal must be between zero and one')
        from .radial_profile import active_profile, contrast_plane, mask_rows
        layers=[]
        has_contrast = False
        for name,variant,p,enabled in requests(params):
            check_cancelled()
            amount=round(opacity(name,p,enabled)*reveal*255)/255
            # Enabled layers are calculated even at zero opacity, so raising it
            # later only blends. Cached-only display need not read an invisible layer.
            if not amount and not calculate:
                continue
            layer=self.layer(worker,source,p,name,variant,calculate)
            if layer is None:
                return None
            if amount:
                image = contrast_plane(p, variant or name, layer['image'])
                has_contrast |= image is not layer['image']
                alpha = protected_alpha(source, p, name, layer['alpha'], self.memory, layer['image'])
                layers.append((image,alpha,layer['mode'],amount,active_profile(p, variant or name)))
        # Every blend works per pixel: fixed row strips on helper threads, each strip
        # blending the layers in order, give the same values bit for bit.
        base=np.asarray(base)
        if any(np.shape(image)!=base.shape or np.shape(alpha)!=base.shape for image,alpha,_,_,_ in layers):
            # Mismatched canvases: whole-frame blending, with the same result or error as before.
            result=base.copy()
            for image,alpha,mode,amount,points in layers:
                coverage = alpha[:].astype(float)/65535
                if points:
                    coverage *= mask_rows(params, points, base.shape[1], 0, len(base))/65535
                result=blend(result,image[:].astype(float)/65535,coverage,mode,amount)
            return result.astype(np.float32)
        result=np.empty(base.shape,np.float32)
        def strip(bounds):
            check_cancelled()
            y0,y1=bounds
            part=base[y0:y1].copy()
            for image,alpha,mode,amount,points in layers:
                coverage = alpha[y0:y1].astype(float)/65535
                if points:
                    coverage *= mask_rows(params, points, base.shape[1], y0, y1)/65535
                part=blend(part,image[y0:y1].astype(float)/65535,coverage,mode,amount)
            result[y0:y1]=part
        # Keep the temporary radial distance/interpolation arrays bounded on
        # wide masters. Uniform curves take exactly the original strip path.
        if has_contrast or any(layer[-1] for layer in layers):
            rows = min(256, max(1, 262144 // base.shape[1]))
            map_in_threads(strip, row_strips(base.shape[0], rows))
        else:
            map_in_threads(strip, row_strips(base.shape[0]))
        return result


def engine_for(worker):
    engine=getattr(worker,'layer_engine',None)
    if not isinstance(engine,LayerEngine):
        engine=LayerEngine()
        worker.layer_engine=engine
    return engine
