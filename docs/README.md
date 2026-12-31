# Technical documentation

[Download v0.7.6 for macOS or Windows](https://github.com/fbitto/Eclipse-Image-Processor/releases/tag/v0.7.6) · [Release notes and project compatibility](release-notes-0.7.6.md)

## Development handoff

Start a new session with the [v0.7.5 roadmap and six task briefs](roadmap/README.md). The [long-term plan](roadmap/long-term/README.md) tracks six follow-up areas and distinguishes the existing features from proposed changes.

## Common tasks

- [Compare edits, reuse settings and edit radial opacity](processing.md#editing-and-saved-settings), [recover a session](settings.md#automatic-recovery) or [review performance measurements](performance-scheduling-results.md#development-build-measurements).

- [Open an image or a CoronaHDR companion](settings.md#opening-a-coronahdr-master) and [check the disk geometry](processing.md#solar-coordinates-and-the-lunar-boundary).
- [Choose a source crop or an export crop](../README.md#choose-what-to-crop) and [revise the working area](processing.md#source-crop).
- [Reopen a project](settings.md#reopen-a-project) or [locate a missing original](settings.md#relocating-a-missing-original).
- [Export editable layers for Photoshop or Affinity](psb-export.md#package-and-layers) and [diagnose a slow or failed job](processing.md#diagnosing-a-slow-or-failed-job).

## Current guides

| Guide | Scope |
| --- | --- |
| [Application README](../README.md) | Quick start, export and troubleshooting |
| [Setup and builds](setup.md) | Windows, macOS and Linux launch instructions and standalone builds |
| [Processing guide](processing.md) | Source crops, preview, geometry, tooltips, filter controls and session logs |
| [Scientific references and credits](credits.md) | Method citations, software sources and acknowledgments |
| [Revised normalization](revised-filter-normalization.md) | Optional contrast policy and radial-model corrections |
| [Bounded ACHF contrast](achf-bounded-contrast.md) | Independent contrast mapping and gain per AEL variant |
| [Source-relative Tangential](tangential-source-relative.md) | Source-based contrast reference and empirical noise floor |
| [WOW noise reduction](wow-noise-reduction.md) | Optional AEL guided suppression and faint-detail tradeoffs |
| [Experimental NoiseXTerminator](noisexterminator.md) | Windows setup, pre- and postprocessing, removed signal and limitations |
| [Color controls](processing.md#presentation) | Neutral color grade, sky samples and prominence controls |
| [Architecture](architecture.md) | Modules, working data, threads, cancellation and resolution handling |
| [Layer composition](layer-composition.md) | Independent filters, blend modes, controls and caches |
| [Background extraction](background-extraction.md) | Sky samples, robust plane fitting and slope subtraction |
| [Settings JSON](settings.md) | Version 5 projects, CoronaHDR companions, saved crops and source paths |
| [PSB export](psb-export.md) | Export crops, layer order, file verification and recovery |
| [AEL 1.6.1 parity](ael-parity-1.6.1.md) | Matched filter outputs and differences in ACHF and NRGF |
| [AEL NAFE](nafe-ael.md) | Fuzzy equalization, noise units, approximate preview and independent Overlay export |
| [AEL ACHF](achf-ael.md) | ISO 01, ISO 04 and Angular implementation |
| [Larson–Sekanina](larson-sekanina.md) | Rotational residual, Gain and Linear Light encoding |
| [Continuous RHEF](rhef-continuous.md) | Quantile interpolation and support rules |
| [Validation](validation.md) | Reproducible checks, [Photoshop 2027 mask tests](validation.md#photoshop-2027-and-radial-masks) and limits of the evidence |
| [macOS build](build-macos.md) / [Windows build](build-windows.md) | Platform packaging |
| [Third-party attribution](../ATTRIBUTIONS.md) | Copied/adapted code and retained licence notices |
| [Native scheduling measurements](performance-scheduling-results.md) | Filter memory, concurrency trials, PSB writing and crop previews |

## Design studies

[Per-filter radial strength](radial-strength-study.md) · [Interactive blend comparison](radial-strength.html) · [Reproduce the measurements](../scripts/research/study_radial_opacity.py)

## Release notes and earlier checks

Each report describes the build that was tested. Use the current guides above for supported settings and control names.

| Report | Scope |
| --- | --- |
| [v0.7.6 release notes](release-notes-0.7.6.md) | Source crops, radial contrast, lunar limb protection and natural prominences |
| [v0.7.5 release notes](release-notes-0.7.5.md) | Editing, recovery, radial masks, memory checks and [release status](roadmap/06-release-readiness.md) |
| [v0.7.4 release notes](release-notes-0.7.4.md) | Reversible crops, filter scheduling, PSB memory, diagnostics and NoiseXTerminator |
| [v0.7.3 release notes](release-notes-0.7.3.md) | Solar and lunar geometry, RGB alignment, gradient correction and preview feedback |
| [v0.7.2 release notes](release-notes-0.7.2.md) | AEL defaults, color grading, CPU and export changes, and migration advice |
| [v0.7.1 release notes](release-notes-0.7.1.md) | Basic starter, contrast mappings, color controls and UI changes |
| [Control levels](ui-levels-20261103.md) | Layout, Basic AEL filters and project compatibility |
| [P0/P1 acceptance, 2 November](p0-p1-acceptance-20261102.md) | Native Photoshop/exFAT, AEL parity and native-image support checks |
| [Prominence detail correction](prominence-detail-20261102.md) | Separate highlight curve, inward mask edge blend and Asinh comparison |
| [P2 native performance](p2-native-performance-20261102.md) | Measured adaptive ACHF cost, cancellation and Cocoa scheduling |
| [P3 release checks](p3-release-validation-20261102.md) | macOS app/DMG and legacy recipe/export smoke; Windows follow-up recorded separately |
| [Windows validation, 2 November](windows-validation-20261102.md) | Passing regression suite, packaged export/reopen, cross-drive loading, cancellation and native Photoshop checks |
| [Issue #3 response draft](issue-3-response-draft.md) | Item-by-item local review response; not posted |
| [Streamer-aware warmth, 2 November](streamer-warmth-20261102.md) | Enhanced streamer coverage, neutral-colour support and editable warmth masks |
| [Earlier warmth/status checks, 2 November](warmth-validation-20261102.md) | Historical linear-signal warmth and active preview-ready status fix |

## CPU handoff

[Baseline and AEL review](cpu-delivery-a.md) · [Memory](cpu-delivery-b.md) · [Preview and export](cpu-delivery-c.md) · [Compatibility](cpu-delivery-d.md) · [Optimization handoff](performance-optimization-handoff.md)

## Historical research and implementation reports

These documents retain their original measurements and design decisions. They can mention removed controls, sequential processing, previous defaults and export contracts that no longer apply.

- [AEL filter review](ael-filter-review.md): AEL 1.3.2 research.
- [External filter ideas, 19 October](external-filter-ideas-20261019.md).
- [Filter controls, 19 October](filter-controls-20261019.md).
- [Filter validation, 19 October](filter-validation-20261019.md).
- [GHS reference, 19 October](ghs-reference-20261019.md): retired presentation path.
- [Performance measurements, 21 October](performance-optimization-20261021.md).
- [Performance measurements, 1 November](performance-optimization-20261101.md).
- [Photoshop colour proposal](propuesta-color-atardecer-psb.md): design and earlier native checks.
- [PSB writer probe](psb-writer-probe.md): feasibility experiment using an installed AEL runtime.
- [Earlier native PSB measurements](psb-validation-history.md): previous transparent, black-backed and antialiased exports.

Screenshots may show earlier controls. Scientific references identify sources used during development.
