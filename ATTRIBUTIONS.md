# Third-party code and implementation attributions

Eclipse Image Processor 0.7.2 is developed by Francisco Bitto. Third-party implementation authors retain credit and copyright for their contributions. The application's MIT license does not replace the notices retained for those components. Scientific-method references and other software acknowledgments are listed in the [README credits](README.md#algorithm-credits-scientific-references-and-acknowledgments).

## Agentic Eclipse Library (AEL)

- **Author:** Pere Guerra Serra (`PeterWar` / Peter War).
- **Project:** [Agentic Eclipse Library](https://github.com/PeterWar/Agentic-Eclipse-Library).
- **Most recent AEL source used:** AEL **1.6.1**, for multi-anchor NRGF and unbiased ACHF ISO 01 and ISO 04. Component-specific origins are retained below.
- **Original source version used for the bundled filter ports, tone curve and PSB writer:** AEL 1.3.3, confirmed from the installed runtime metadata (`pyproject.toml`). This identifies the source used, not a claim about the latest upstream release.
- **Updated WOW operator and ACHF display:** AEL 1.3.5, commit `9a391b6ab5ec325efb98ea8d9e18d14ff54de9b6` (2026-10-28); other ports retain their stated source versions.
- **Optional bounded ACHF contrast:** local EIP algebraic display extension over the attributed AEL operators; not an upstream AEL release or a new spatial filter. See [method and qualification](docs/achf-bounded-contrast.md).
- **Experimental inner limit** in [core/ael_inner.py](core/ael_inner.py) adapts AEL 1.6.1 `zones.py` and gates L and D from `gates.py` at revision 13d946a4, Copyright (c) 2026 Pere Guerra Serra, [MIT](docs/third-party/AEL-MIT.txt). EIP uses the selected lunar boundary for classification and gate L. Gate D uses the independent solar coordinates.
- **AEL 1.6.1 algorithms:** [revision 13d946a4](https://github.com/PeterWar/Agentic-Eclipse-Library/tree/13d946a4bdc28e4944c6a3ed5fc36fefcc5f7153), Copyright (c) 2026 Pere Guerra Serra, MIT. [core/ael_edges.py](core/ael_edges.py) and [core/ael_achf.py](core/ael_achf.py) adapt the local polynomial Gaussian means from `filters.py` and the chained radial fit from `filterbank.py`. [core/nrgf.py](core/nrgf.py) adapts the multiple-anchor correction from `radial.py`. Local changes include bounded working buffers, cancellation checks, display options and project integration.
- **Updated NRGF partial-annulus statistics:** AEL 1.4.1 `radial.py`, commit `17029c9284748c087adcd0d40241f7e3faf8d778` (2026-10-31), including shared-angle chaining and its cut-corona regression control.
- **NAFE operator and residual-noise estimator:** AEL 1.4.2 `filters.py` (`nafe_neighbourhood`, `nafe`) and `filterbank.py` (`nafe_noise_sigma`), from the installed plugin 1.1.6 runtime. Local changes add validation, stable input-unit scaling, cooperative cancellation, bounded two-level concurrency with shared FFT budgets and independent-layer integration.
- **Copyright:** Copyright (c) 2026 Pere Guerra Serra.
- **License:** MIT. The original full copyright, permission and disclaimer text is retained in [docs/third-party/AEL-MIT.txt](docs/third-party/AEL-MIT.txt).

### Citation

**Pere Guerra Serra (2026). Agentic Eclipse Library, versions 1.3.3–1.6.1 (component-specific sources listed above).**

The NRGF, global continuous RHEF, NAFE, AEL guided WOW, ACHF ISO 01/ISO 04/Angular implementations, presentation tone curve and low-level 16-bit PSB writer in this application contain code copied and adapted from this work. Original authorship and copyright remain with Pere Guerra Serra. The code is used under the MIT license, whose full notice is retained in this repository.

### Copied and adapted ACHF implementation

[core/ael_achf.py](core/ael_achf.py) contains code copied and adapted from AEL. It is not an independently developed replacement for AEL's implementation. This includes the **ISO 01**, **ISO 04** and **Angular** variants.

| AEL source | Functionality used in this application |
| --- | --- |
| `ael/filterbank.py` — `radial_log_residual`, `achf_isotropic`, `display_detail` | Smooth radial spline fitted to log-luminance, multiscale isotropic Gaussian residuals, and MAD/tanh layer encoding. |
| `ael/filters.py` — `_blur`, `gaussian`, `normalized_gaussian`, `tangential_highpass` | Observed-support Gaussian filtering, wide-support approximation, and angular high-pass processing. |
| `ael/polar.py` — linear polar/inverse mapping and observed-support remapping; `ael/geometry.py` — position-angle conventions | Angular sampling, complete bilinear-support checks, inverse mapping and position-angle conventions, adapted into the tiled angular implementation. |

Local adaptations include cooperative cancellation, tiled angular processing, editable per-variant settings, native/preview scaling, validation, and integration with this application's Overlay preview and export workflow. These adaptations do not transfer authorship of the upstream implementation to this project.

The AEL-derived ACHF code is included in the application. The upstream Python package is not needed to run these variants. Synthetic fixtures in `tests/fixtures/ael_achf_*.npz` were generated from AEL 1.3.3 to verify equivalence; their provenance is documented in [the fixture notes](tests/fixtures/ael_achf_iso04.md).

### Additional bundled AEL adaptations

- [core/ael_nafe.py](core/ael_nafe.py) copies and adapts AEL 1.4.2 `filters.py` fuzzy neighbourhood equalization and `filterbank.py` residual-noise estimation. Local adaptations provide validation, stable input-unit scaling, cooperative cancellation, bounded parallel levels and independent-layer integration. The optional EIP limb-aware response reuses the AEL-derived radial log-profile helper from `core/ael_achf.py`; it is a local experimental extension, not upstream NAFE. Frozen upstream fixtures and their provenance are documented in [the NAFE oracle notes](tests/fixtures/ael_nafe_142.md).

- [core/radial_continuous.py](core/radial_continuous.py) adapts AEL 1.4.1 (17029c9) global radial quantile interpolation/inversion for the application reference-precision path. The independent float64 numerical path and custom support/quantile controls remain local extensions. Synthetic reference fixtures retain upstream attribution. ACHF ISO/angular operators are also verified against that revision.

- [core/nrgf.py](core/nrgf.py) adapts AEL `radial.py` continuous annular statistics/interpolation through 1.4.1, including shared-angle chaining for partial annuli, and uses AEL-derived MAD/tanh display encoding. The numerical API retains the historical observed-annulus default; application layers select chaining.
- [core/ael_wow.py](core/ael_wow.py) adapts AEL `filters.py` / `filterbank.py`, verified through 1.4.1 (17029c9): radial log-luminance residuals, observed symmetric starlet pairs, noise regularization and detail encoding.
- [core/presentation.py](core/presentation.py) follows AEL 1.3.3 `ael.develop.tone_map` for Asinh strength 10 and its shared 0.9 highlight shoulder. Automatic P99.5 scale selection, EV controls and the mono-base/Color composition are local application choices. Processing in threaded row strips and the cache of 16-bit bases are local performance changes with identical results.

These bundled adaptations retain AEL authorship and the MIT notice above. The upstream AEL package is not a runtime dependency. Standard/Edge-aware WOW continue to use watroo or the application's explicit-support path; they are distinct from the AEL mode.

### PSB exporter and research probe

[scripts/research/probe_psb_writer.py](scripts/research/probe_psb_writer.py) directly imports the installed **AEL `ael.photoshop` module** for `new_document`, `add_layer`, `save`, and `verify`. The 16-bit layer-writing implementation used by that experiment belongs to AEL/Pere Guerra Serra. The probe adds test layers, assigns additional blend-mode identifiers, and performs separate structural/pixel checks.

The production exporter [core/psb_export.py](core/psb_export.py) contains code copied and adapted from AEL 1.3.3: `_psd`, `new_document`, `add_layer` (its layer-record construction, now in `_append_layer`, is shared with the batch encoder `encode_layers`) and `_to_lr16`. These 16-bit document and layer-writing routines are credited to Pere Guerra Serra under the retained MIT notice. Local additions include merged-image compatibility, supported blend modes, embedded recipe metadata, parallel compression of each distinct plane (byte-identical to `add_layer`), in-memory layer packages, parallel verification and publication without overwriting an existing destination. This is an AEL-derived writer, not an independent reimplementation.

The application bundles the adapted code and requires **psd-tools 1.26.0**, not an upstream AEL installation. Only the historical probe requires an explicitly supplied AEL runtime path. See [the original probe report](docs/psb-writer-probe.md) and [production validation](docs/psb-export.md).

[psd-tools](https://github.com/psd-tools/psd-tools), by its contributors, provides the PSD/PSB structures, compression and reader used by this exporter (MIT license).

### Earlier research references

The earlier study of continuous radial statistics and RHEF used AEL 1.3.2, revision [`5629b37071ec87a32f3cf37b5ce6dfcc8b02ada1`](https://github.com/PeterWar/Agentic-Eclipse-Library/tree/5629b37071ec87a32f3cf37b5ce6dfcc8b02ada1), as a reference. Its historical notes describe that research stage; the explicit copied/adapted-code attribution above describes the later ACHF implementation.

## Other credited components

See the [README software and scientific credits](README.md#algorithm-credits-scientific-references-and-acknowledgments), including sunkit-image, watroo, tse-tools/eclipsetools, EclipseForgeHDR, Eclipse_HDR. The tse-tools/eclipsetools MIT notice is retained in [docs/third-party/eclipsetools-MIT.txt](docs/third-party/eclipsetools-MIT.txt).

The export API’s [neutralize_tse helper](core/colour.py) derives P1/P99 channel-span sampling from Samuli Vuorinen’s tse-tools/eclipsetools `color_calibrate` (revision `14ae3f7d823d0ac66688a32bf27d0c4b9b8a0391`). The current local adaptation applies multiplicative gains and one shared highlight scale; it deliberately omits the upstream per-channel background subtraction and additive pedestal shift to avoid brightness-dependent colour changes. Nonpositive samples are clipped only in the display copy; original input is preserved.

The optional noise-reduction gate in `core/ael_wow.py` is an EIP extension to the attributed AEL guided WOW port. Its empirical per-band MAD estimates, coefficient significance weighting and original-response display anchor are local additions, not an upstream AEL feature. Existing AEL authorship and license notices remain unchanged.

Optional revised normalization (8 November 2026) adds EIP signed-detail encoding and local ACHF profile endpoint/statistic corrections to the attributed AEL port. Continuous FNRGF cell-centering, curvature-preserving smoothing and cubic interpolation are local extensions. These revisions are not represented as upstream AEL behavior; Compatible retains the existing implementation and all original MIT notices.
