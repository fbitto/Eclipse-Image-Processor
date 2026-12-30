# Build the macOS application

From the repository root, with `.venv` already created:

```bash
.venv/bin/python -m pip install -r requirements.txt -r requirements-build.txt
.venv/bin/python scripts/build_macos.py
```

To also create a drag-to-install disk image:

```bash
.venv/bin/python scripts/build_macos.py --dmg
```

The application is written to `dist/Eclipse Image Processor.app`. Open it from Finder or copy it to Applications. It bundles Python, dependencies and the icon, so no development environment is required to run it.

`dist/Eclipse Image Processor.dmg` contains the app and an Applications shortcut. Open the DMG and drag the app onto that shortcut to install it.

The build script sets both macOS bundle version fields from `config.APP_VERSION` and verifies the ad-hoc signature. The [GitHub workflow](../.github/workflows/build.yml) uses macOS 15, Python 3.14 and arm64 for the distribution DMG. It does not perform Developer ID signing or Apple notarization. Track actual artifacts and launch checks in the [release checklist](roadmap/06-release-readiness.md).

The bundle uses the supplied `assets/Eclipse_Image_Processor.icns` directly for Finder and the Dock. The matching `assets/Eclipse_Image_Processor.png` is bundled for Qt windows and the menu-bar icon; it avoids dependence on a Qt ICNS decoder. In source runs, QApplication uses that PNG for the application icon. Intermediate files and PyInstaller configuration go into `build/macos`; both `build/` and `dist/` are ignored by Git.

The target architecture follows the build interpreter: use an arm64 Python and dependencies for Apple Silicon, or x86_64 for Intel. Rebuilding replaces previous build outputs. A version/source change requires a fresh build; existing app bundles are not updated automatically.

Use Python 3.14 or later with platform-compatible dependencies. Consult the [technical index](README.md) and [validation record](validation.md) for current scope. Packaging and native app/legacy-recipe/export smoke checks were rerun on 2 November; see [P3 evidence and release limits](p3-release-validation-20261102.md).
