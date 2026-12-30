# 06 — Regression testing and v0.7.5 release preparation

[Roadmap and baseline](README.md) · v0.7.5 · After the preceding briefs

Use the [04 validation matrix](04-validation-results.md) for the tested canvas sizes, crops and editor results. Both full 10,242 × 7,169 synthetic runs passed on the 24 GiB Mac. A real master at that size remains unverified.

The [05 screenshots and checks](05-affinity-controls.md#verification-results) cover the updated export controls, keyboard access, version 5 compatibility and both output formats on macOS. Check the same controls in the packaged Windows application.

**Goal.** Produce a traceable candidate with tested artifacts, honest compatibility notes and a clear separation between local work, GitHub builds and publication.

## Prepare the candidate

1. Reconcile all five prior briefs. List verified paths, open evidence gaps and any feature deliberately left on the general path. Verify all required untracked modules, tests, documentation and images are included in the candidate. Keep private data, generated binaries and local logs out of the commit.
2. Review the version in `config.py`, entry-point text, packaging metadata, version assertions in `tests/test_gui_interactions.py` and build tests. Bump the application to **0.7.5** during release preparation only. Preserve project format version 5 unless a separate migration is approved. Leave historical versioned assets and notes intact.
3. Draft `docs/release-notes-0.7.5.md` and update README links, documentation index, credits and platform notes. Explain tested limits, optional radial fields in version 5, earlier readers, local recovery, export estimates and editor differences. Verify all published claims and links. Keep development features clearly distinguished from available downloads until release.
4. In a clean environment with Python 3.14 and declared dependencies, run the complete suite and record the actual counts, failures and skips. Exercise fresh launch, legacy project open, CoronaHDR companion recognition, source crop revision, both export modes, cached edits, undo/redo, A/B, presets, recovery, radial masks, cancellation and reopening. Include invalid files, disk shortage and Unicode paths. Recheck the amber spinner and progress bar and 15-second diagnostics.
5. Check fresh and cached runs from 04, standalone TIFF/JPEG and float outputs, direct PSB and TIFF folder, metadata and cancellation safety. Keep native Windows application checks distinct from Photoshop and Affinity editor checks.

## GitHub builds and release boundary

- Use the repository’s `.github/workflows/build.yml` on GitHub Actions for both deliverables. It currently uses manual dispatch, macOS 15 arm64, Windows 2025 x64 and Python 3.14. It builds and uploads artifacts. Run regression tests separately unless the workflow has gained a test job.
- With authorization to sync and build, commit only reviewed changes, push the intended ref, dispatch the workflow on that ref and verify the run’s head SHA equals the candidate. Monitor both jobs. Check the downloaded `Eclipse Image Processor.dmg` and `Eclipse_Image_Processor.exe`, architecture, app version, launch, packaged resources and hashes. Use GitHub-built binaries for distribution.
- Preserve the signing and notarization disclosures applicable to the actual binaries. Record workflow URL, exact SHA, hashes, smoke-test results and release blockers. Do not mark missing platform evidence as passed. If code changes after a build, rebuild both artifacts from the revised candidate.
- Only publish when the user requests it. Confirm the tag points to the tested commit, attach the verified assets, check release links and verify the downloadable files. If a candidate fails, keep the existing release available and document remediation.

## Verification and handoff

```bash
git status --short --branch
git diff --check
QT_QPA_PLATFORM=offscreen python -B -m unittest discover -s tests -v
```

Record **local checks**, **candidate pushed**, **GitHub builds**, **packaged smoke tests** and **published** as separate milestones with evidence. Stop at the last authorized milestone. Report outstanding issues and which release claims they affect.

Record the result, limitations and next action in the [session log](README.md#session-log). Review the [long-term plan](long-term/README.md) once the candidate is stable.

## Local candidate checks

30 December 2026 · [Release notes](../release-notes-0.7.5.md) · [Candidate 23c7217](https://github.com/fbitto/Eclipse-Image-Processor/commit/23c721704a1fe8da040aa7dc62a4727e345ecaab) is based on `8c933a5dc1d8b9ca63fe0b95b30e74667f250a9c` (v0.7.4).

| Milestone | Evidence |
| --- | --- |
| Local checks | [Crop-first revision](#crop-first-revision) passed 829 tests on macOS. Earlier checks passed 802 after the assembly fix, [807](#radial-filter-revision), [809](#achf-iso-revision), [812](#fnrgf-and-mgn-revision), [814](#rhef-wow-and-angular-revision), [822](#staged-export-revision) and [825](#pressure-diagnostics-revision). Native source launch and file checks below. |
| Candidate pushed | Verified on `candidate/v0.7.5` at `23c7217`. Remote `main` stayed at `8c933a5`. |
| GitHub builds | [Run 52706453552](https://github.com/fbitto/Eclipse-Image-Processor/actions/runs/52706453552) succeeded on both runners. [Downloaded package hashes](#verified-github-packages) matched the build logs. |
| Packaged smoke tests | The downloaded Mac app painted its main window. The Windows runner opened and closed the versioned window. Both packages passed architecture, version and resource checks. Windows exports and editor checks remain open. |
| Published | [v0.7.5 release page](https://github.com/fbitto/Eclipse-Image-Processor/releases/tag/v0.7.5) · [Publication checks](#publication-checks) |

### What the candidate includes

- [01](../performance-scheduling-results.md#memory-admission-under-pressure) tracks shared image storage and checks live headroom. [02](../performance-scheduling-results.md#incremental-output-admission) admitted the cold ten-filter batch at 5423.4 MiB in the pressure replay. Before the changes in 04, graded assembly plus the retained results required 6557.3 MiB. An export can stop safely even when the filters alone would fit.
- [03](../performance-scheduling-results.md#compact-psb-options) verified DSE, NXT postprocessing, TSE calibration and Photoshop Color Correction separately. RGB PSB working images of at least 1024 rows can use compact assembly with at most one of these four options. Combinations, mono, shorter working canvases and TIFF layer folders retain general assembly. External memory use, including GPU allocations, remains outside EIP’s estimate.
- [04](04-validation-results.md) verified the smaller master and crops. The [full-size synthetic replays](04-validation-results.md#full-size-staged-exports) completed with the automatic limits. Plain and graded PSBs passed all 70 and 85 channel checks respectively. Both stored composites matched the corresponding RGB16 TIFF exactly. The original Windows NAFE report remains unresolved.
- [05](05-affinity-controls.md#verification-results) verified format choices and keyboard access. The earlier native editor checks apply to ordinary RGB16 PSBs on macOS. The Affinity mask toggle on the real master and the large synthetic import remain open. Do not extrapolate to Windows or Photoshop adjustment groups.

### Source inventory and environment

An isolated directory was populated from the working files listed by `git ls-files -co --exclude-standard`, including untracked files. A clean checkout of the base tag omits the following additions.

| Area | Include before committing |
| --- | --- |
| Runtime | `core/export_estimate.py`, `core/filter_history.py`, `core/psb_stream.py`, `core/radial_profile.py`, `gui/edit_session.py`, `gui/job_progress.py`, `gui/radial_editor.py` |
| New tests | `tests/test_edit_session.py`, `tests/test_export_estimate.py`, `tests/test_large_export.py`, `tests/test_photoshop_probe.py`, `tests/test_radial_profile.py` |
| Validation tools | `scripts/benchmark_psb.py`, `scripts/validate_large_export.py` and the Photoshop mask probe, comparison script and radial study under `scripts/research/` |
| Guides and evidence | This roadmap and its long-term briefs, draft release notes, radial study and HTML comparison, plus `radial-opacity.png`, `editable-layers.png` and `editable-layer-formats.png` in `docs/images/` |

Review tracked edits alongside these files. Exclude local images, outputs, recovery JSON, test logs, build directories, virtual environments and caches. The temporary test copies stayed outside the checkout. The release workflow needs the runtime modules in the pushed ref.

The initial 06 inventory contained 365 files, including 208 Python files and 37 untracked files. That initial copy predates the subsequent [04 filter changes](04-validation-results.md#native-radial-filter-results). The source fingerprint was `b0b3de600a17e05f983dcab1a1293c61e212338ad5bc241006fc91366906462f`. To reproduce it, select Python and `.yml` files, everything under `assets/` and `tests/`, and files whose names start with `requirements`. Sort the repository-relative paths as Python `PurePosixPath` objects. For each file feed the UTF-8 path, a zero byte and the binary SHA-256 digest of its contents into one SHA-256 hash.

The test host was a 10-core Apple M4 Mac with 24 GiB RAM and macOS 27.3.1. A separate CPython 3.14.11 virtual environment installed only the dependencies from `requirements.txt` and their dependencies using the offline uv cache. All 25 packages passed `uv pip check`. The eleven direct requirements agreed with the script metadata in `main.py`.

| Library | Version | Library | Version |
| --- | --- | --- | --- |
| Astropy | 8.0.3 | NumPy | 2.5.5 |
| OpenCV | 5.1.0.95 | Pillow | 13.0.0 |
| psd-tools | 1.26.0 | psutil | 7.2.2 |
| PySide6 | 6.12.1 | SciPy | 1.18.1 |
| tifffile | 2026.12.12 | watroo | 0.0.4 |
| xisf | 1.1 | | |

### Application checks

- The native entry point launched under Cocoa at 2× with the correct icon and v0.7.5 title. A controlled export worker exercised the actual timers. The amber corner spinner gave way to the progress bar after three seconds. The 15-second diagnostics reported CPU, memory and progress. **Cancel export** returned the window to idle. The separate export tests exercised real filter, compression and verification cancellation.
- A separate copy of the v0.7.4 tag wrote a version 5 project with a Unicode source path and crop. The candidate restored identical settings. The old application reopened the candidate's plain version 5 save and rejected the radial field. The candidate rejected a version 4 project, malformed JSON and an invalid TIFF without replacing the open image.
- A/B recall, Undo, Redo, a source crop change and reversal, preset save/load and a radial edit were exercised together. A test process exited after the automatic snapshot finished, without normal window cleanup. **Recover…** in a new process restored the settings, crop and curve. These checks used an isolated recovery folder.
- The suite injected disk exhaustion during temporary PSB and companion writes, tested partial publication rollback and exercised Unicode TIFF folder and PSB paths. Packaging tests substituted build commands and checked both macOS version keys, Windows file and product versions, icons and attribution resources. They do not establish packaged behavior.

### Reference exports

The [04 reconstruction](04-large-image-validation.md#reconstruct-the-reference) started from the CoronaHDR settings file and found its paired 5810 × 4587 RGB master automatically. The source had 97.3941% finite observations and 78.3513% statistics coverage. The test used `core.export.export_images`, automatic admission, ten radial curves, float sources and filenames containing Japanese characters.

The first run produced both full PSBs and the small trim. The subsequent TIFF folder and standalone export passed preflight but stopped during composition. All six paths completed using a separate 2048 × 1536 working image. The [general assembly investigation](../performance-scheduling-results.md#general-export-assembly) reproduced the extra reservation with a fixed budget, corrected its lifetime and compared 18 pairs. The application still checks available RAM at each stage.

The revised run used one fresh process and preserved the full working canvas throughout. The last four outputs used the rectangle (2144, 1718, 2048, 1536). The last row changed only the MGN curve at 2 R from 0.72 to 0.15. RSS and outstanding reservations are independent peaks sampled approximately every 15 ms during export.

| Output | Filters calculated | Peak RSS MiB | Peak reserved MiB | PSB layers / masks | PSB bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full plain PSB | 10 | 6939.9 | 7127.2 | 15 / 10 | 1,520,259,164 |
| Full graded PSB with prominences | 0 | 7009.1 | 4778.2 | 18 / 13 | 1,790,690,150 |
| Plain PSB trim | 0 | 5299.5 | 3761.6 | 15 / 10 | 201,024,702 |
| TIFF folder and Photoshop script | 0 | 5835.9 | 5337.3 | — | — |
| Standalone TIFF and JPEG | 0 | 5111.9 | 5286.5 | — | — |
| Standalone after radial edit | 0 | 5017.0 | 5286.5 | — | — |

- All three PSBs matched their RGB16 TIFFs exactly. The 225 compressed channels, stored composites, layer metadata and decoded JPEGs matched the initial run. The XMP recipes recorded a change from four to eight NAFE level workers. All other recipe fields matched. The graded pixel digest matched [04](04-validation-results.md#artifact-checks). Both prominence files matched the initial pair, which was also recomputed from original RGB.
- The trimmed PSB matched the TIFF folder across all 70 channels, masks, blend settings and merged image. The folder included the JSX mask loader. The plain trim, TIFF folder and standalone TIFF matched the same rectangle of the full plain TIFF. The radial edit changed the standalone pixels without recalculating any filter.
- Each output included ten radial profiles in the TIFF metadata, an RGB JPEG at output size and matching ICC profiles within the bundle. Float32 luminance and RGB matched the source or its crop with missing samples set to zero. Validity matched finite observations. Each call preserved the source hashes, released all pins and reservations and left no staging files.

### Radial filter revision

The [first 04 follow-up](04-validation-results.md#native-radial-filter-results) changed runtime code after the clean-copy checks. Its fingerprint using the inventory method above is `e20c7f270d25dd82c8d6432b88ac3af1e74ba831807f39dadceff4d5e90700a0`. In the existing macOS Python 3.14.11 environment the 175 focused tests and all 807 discovery tests passed with no failures, errors or skips. A second isolated copy of all 365 files used a fresh Python 3.14.11 environment with the 25 packages above. The offline dependency check passed and all 807 tests passed again with no failures, errors or skips. The [graded reference replay](04-validation-results.md#graded-real-master-after-the-changes) used the development environment. The previous manual UI and editor checks predate the filter changes.

### ACHF ISO revision

The [second 04 follow-up](04-validation-results.md#native-achf-iso-results) has source fingerprint `1d656a23d83cbf6f1bbb2bf48b4abd61ad1ee4b40381741d5a61828038077711`. The development environment passed 211 focused tests and the [graded real export](04-validation-results.md#graded-real-master-with-both-iso-changes). A clean copy of all 365 files with the same 25-package environment described above passed `uv pip check` and all 809 discovery tests without failures, errors or skips. Manual UI and native editor results predate both filter revisions. The changes are local and uncommitted.

### FNRGF and MGN revision

The [third 04 follow-up](04-validation-results.md#legacy-fnrgf-and-masked-mgn-results) has source fingerprint `2621ed42efa24df02d411426af21e05fa36f84dcbda900411641df208e1eb623`. The development environment passed 234 focused tests and the [graded real export](04-validation-results.md#graded-real-master-after-fnrgf-and-mgn). The isolated copy of all 365 files used a fresh Python 3.14.11 environment with the 25 packages above. The offline dependency check and all 812 discovery tests passed without failures, errors or skips. Both environments passed 252 additional numerical comparisons against the preceding revision. Manual UI and native editor results predate these filter changes. The candidate remains local and uncommitted.

### RHEF, WOW and Angular revision

The [fourth 04 follow-up](04-validation-results.md#continuous-rhef-guided-wow-and-angular-achf) has source fingerprint `c899003f3b794710bb46f51c04609004d57363285ef70de3e33da88654bba4cf`. The development environment passed 281 focused tests. The isolated 365-file copy used a fresh Python 3.14.11 environment with the 25 packages above. The offline dependency check and all 814 discovery tests passed without failures, errors or skips. Both environments matched the preceding revision in 154 additional numerical comparisons. The [ten-filter batch](04-validation-results.md#full-size-ten-filter-batch) passed separately from the writer. Complete exports at 10242 × 7169 were still pending at this checkpoint. The manual UI and editor checks predate the filter changes. There was no commit or build.

### Staged export revision

The [assembly and staging changes](04-validation-results.md#assembly-under-pressure) have source fingerprint `1841c0c603c225cc012500493a9333e7206cf4678f3479c1a47eedcb56d437a5`. The isolated 365-file copy used Python 3.14.11 with the 25 packages above. The offline dependency check passed. All 822 discovery tests passed without failures, errors or skips. The development environment passed 208 focused tests. The [staged FITS comparison](04-validation-results.md#cold-graded-fits-with-staged-filters) matched the regular reference after correcting the layout of planar RGB. The offscreen project check reopened the synthetic source and restored the filter settings, radial curves and export selection. Photoshop 2027 opened both full-size exports and the [native mask checks](../validation.md#large-synthetic-exports) passed.

### Pressure diagnostics revision

The [replay and memory warning revision](04-validation-results.md#reproducible-pressure-checks) has fingerprint `38a47e94b6c48e3736f76b50e0de819d8aff71751126f274c31576e447394a88`. All 150 focused tests passed. The isolated 366-file copy used a fresh Python 3.14.11 environment with the 25 packages above. The offline dependency check and 825 discovery tests passed without failures, errors or skips. The script now records peak claims and disk use directly. The latest full-size run intentionally kept live pressure checks and refused before dispatch. The earlier completed PSBs and editor results predate this change. Windows hardware, the PowerShell instructions and a full-size Affinity import still need verification.

### Local inventory audit

The working inventory still contained 366 files. Recomputing the [source fingerprint](#source-inventory-and-environment) matched the [pressure diagnostics revision](#pressure-diagnostics-revision). The inventory had no case-insensitive or Unicode normalization collisions, reserved Windows device names, forbidden Windows filename characters or trailing spaces or periods. The longest relative path was 80 characters. The eleven runtime requirements matched the inline metadata. All three new guide images passed PNG integrity checks. A local Markdown scan found no missing relative link targets or unresolved heading anchors in the guides, roadmap, README or attribution file.

The workflow still requires manual dispatch. The available Windows virtual machine was powered off and configured for ARM with 12 GiB. It cannot establish native x64 behavior at 16, 32 or 64 GiB. No virtual machine was started. No package or distribution milestone has been completed.

### Crop-first revision

30 December 2026 · The [Compatible normalization](04-validation-results.md#compatible-normalization-under-pressure) and [crop-first changes](04-validation-results.md#crop-first-on-the-73-megapixel-master) have source fingerprint `750fc93bf9ea61129703c6b6c7009d155ed889e6beefce5bff0a1778b9a37131`. The development environment passed 268 focused tests. The isolated copy included all 366 inventory files, including 209 Python files. Python 3.14.11 with the 25 declared and transitive packages above passed all 829 discovery tests without failures, errors or skips. The fingerprint matched after the run. The two expected tracebacks exercised a simulated write failure and invalid WOW scales.

Automatic admission passed the [5450 × 4000 crop](04-validation-results.md#larger-crop-with-automatic-admission) of the 73-megapixel synthetic master. The 4096 × 3072 diagnostic replay also passed with 2 GiB of additional image workspace. These are source runs on the 24 GiB Mac. The native editor results predate these crop changes. No commit, build or publication was performed.

### Verified GitHub packages

30 December 2026 · The approved branch, local commit and [workflow run](https://github.com/fbitto/Eclipse-Image-Processor/actions/runs/52706453552) all referenced `23c721704a1fe8da040aa7dc62a4727e345ecaab`. Both builders used PyInstaller 6.22.3 and Python 3.14.11. The workflow now records package hashes and tests the Windows executable after upload. The workflow change accounts for the new [source fingerprint](#source-inventory-and-environment) of `57596366c104e9129a1ad7d1f4edeb2a42e7c99b571afc45423ace8086545787`. A clean `git archive` of the commit passed the offline dependency check and all 829 discovery tests on the 24 GiB M4 Mac without failures, errors or skips.

Both artifact ZIP files matched GitHub's reported byte counts and SHA-256 digests. Each contained exactly the expected file. The extracted files independently matched these job log hashes.

| Package | Bytes | SHA-256 |
| --- | ---: | --- |
| [Eclipse Image Processor.dmg](https://github.com/fbitto/Eclipse-Image-Processor/actions/runs/52706453552/artifacts/18220934568) | 128,953,347 | `252334f8c5fc9f8d061dd1553d19bff0186e3b97c3eef15af7ccb8559ee457d1` |
| [Eclipse_Image_Processor.exe](https://github.com/fbitto/Eclipse-Image-Processor/actions/runs/52706453552/artifacts/18222861459) | 170,590,824 | `765e3e76d09a2f4b97fa7645613bedf1d14f89015b398577e083f74aac98f948` |

- [macOS 15 arm64](https://github.com/fbitto/Eclipse-Image-Processor/actions/runs/52706453552/job/163117954963) built the disk image. Local verification covered the DMG checksum, Applications shortcut, arm64 Mach-O executable, both 0.7.5 bundle versions and the deep, strict ad-hoc signature check. Launching from the read-only volume on macOS 27.3.1 produced a 1180 × 780 main-window paint in Qt's Cocoa diagnostics. The harness then stopped its test process and the volume was unmounted. This build has no Developer ID signature or notarization.
- [Windows Server 2025 x64](https://github.com/fbitto/Eclipse-Image-Processor/actions/runs/52706453552/job/163117955422) launched the packaged executable. The runner verified the v0.7.5 window title, requested a normal close and checked for exit code zero. The downloaded file is a PE32+ x64 GUI application with file and product versions 0.7.5 and no certificate entry. It is unsigned.
- Both packages contained the seven new runtime modules, application entry point, export engine, NAFE, psd-tools and watroo. The native icons, PNG, license, attribution file and both third-party notices matched the candidate after allowing for text line endings. Local copies are in the ignored `artifacts/v0.7.5-52706453552/` directory.
- GitHub reported that checkout and upload actions targeting Node.js 20 ran under Node.js 24. Both succeeded. Review their versions before a future build.

### Publication checks

The release tag `v0.7.5` points to the exact GitHub Actions commit `23c721704a1fe8da040aa7dc62a4727e345ecaab`. The documentation update on `main` follows that commit. The installer names match the [README](../../README.md) and [release notes](../release-notes-0.7.5.md). GitHub reported matching sizes and SHA-256 digests for both uploaded files. The DMG retains the versioned naming convention of v0.7.4. The Windows executable keeps its original name.

GitHub published [v0.7.5](https://github.com/fbitto/Eclipse-Image-Processor/releases/tag/v0.7.5) on 30 December 2026 at 08:14 UTC. The public Latest link resolved to this release with HTTP 200. Neither the draft nor the prerelease flag was set. Downloading both files without authentication through the README links reproduced the exact bytes and SHA-256 digests of the verified GitHub Actions packages. Both [v0.7.4 files](https://github.com/fbitto/Eclipse-Image-Processor/releases/tag/v0.7.4) remained available.

### Remaining decisions

Limit the full-size result to the [tested synthetic recipes](04-validation-results.md#full-size-staged-exports) on macOS. Use the [crop-first replay](04-validation-results.md#synthetic-ten-filter-replay) for the intended workflow. The Windows launch check leaves interactive export controls, hardware capacity, NAFE processing and editor compatibility unverified. A real 73-megapixel source and full-size Affinity check also remain open. Rebuild and retest both packages if application code changes.

The [long-term plan](long-term/README.md) remains in sequence. Measure retained storage and compatibility in L1 and filter peaks in L2 before calibrating estimates in L3. Recovery, comparisons and radial changes in L4–L6 remain proposals.
