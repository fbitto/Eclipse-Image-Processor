# Build the Windows application

Build on Windows using Python 3.14 or later and a matching set of binary dependencies. From the repository root in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
.venv\Scripts\python.exe scripts/build_windows.py
```

The output is `dist\Eclipse_Image_Processor.exe`. Distribute this single executable; Python and runtime dependencies are bundled inside it. It extracts dependencies to a temporary folder at launch, which adds startup time. No installer or Start-menu shortcut is generated.

The build embeds `assets/Eclipse_Image_Processor.ico` in the executable for Explorer and shortcuts. Qt loads the bundled ICO for the window and taskbar, with a matching PNG fallback. The notification-area icon uses `assets/Eclipse_Image_Processor.png` when a system tray is available. The stable Windows AppUserModelID is set before QApplication starts.

`scripts/build_windows.py` generates `build/windows/version_info.txt` from `config.APP_VERSION`, including file/product versions and author metadata, and passes it to PyInstaller. There is no version file to maintain manually. The builder also bundles the runtime icons, attribution file and retained third-party licenses. Work files, generated spec, caches and version resource stay under `build/windows`; final output goes under `dist`.

The [GitHub workflow](../.github/workflows/build.yml) uses Windows 2025 and x64 Python 3.14 for the distribution executable. It checks the product version against `config.APP_VERSION`, records the SHA-256 digest and checks that the versioned window opens and closes cleanly. The executable is unsigned. Record packaged Windows launch and export checks separately from editor compatibility in the [release checklist](roadmap/06-release-readiness.md).

Rebuilding replaces the previous output. Existing pinned shortcuts may retain a cached icon; recreate the shortcut if it still shows an older icon after replacing the application. Source runs use the same Qt icon resources but do not replace the Python executable's Explorer icon.

Consult the [technical index](README.md) and [validation record](validation.md) for current scope.
