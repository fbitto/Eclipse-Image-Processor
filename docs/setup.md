# Run and build Eclipse Image Processor

[Back to Eclipse Image Processor](../README.md)

## Run from a terminal

From the root of this checkout, run `uv run --python 3.14 main.py`. The download commands below follow the public repository’s main branch. Packaged releases and other branches may have different controls.

For a fresh copy, run the block for your operating system from the folder where you want to put the source. The commands use **uv** to select Python 3.14 and install the dependencies declared inside `main.py`. The first run may download Python and packages. [uv script guide](https://docs.astral.sh/uv/guides/scripts/)

### Windows (PowerShell)

Run this block in PowerShell. It uses WinGet to install Git and uv if either command is missing.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        winget install --id Git.Git --exact
        if ($LASTEXITCODE -ne 0) { throw 'Git installation failed.' }
    }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        winget install --id astral-sh.uv --exact
        if ($LASTEXITCODE -ne 0) { throw 'uv installation failed.' }
    }
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') +
        ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    git clone https://github.com/fbitto/Eclipse-Image-Processor.git
    if ($LASTEXITCODE -ne 0) { throw 'Clone failed. If you already have the source, open that folder and run uv there.' }
    Set-Location .\Eclipse-Image-Processor
    uv run --python 3.14 main.py
}
```

This route does not need `Activate.ps1` or a change to PowerShell's execution policy. If WinGet is unavailable, choose another Windows installation method from the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).

### macOS (Terminal)

Use Terminal in your Mac’s native architecture. This block downloads the source archive and installs uv if needed:

```bash
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" sh
  export PATH="$HOME/.local/bin:$PATH"
fi

(
  set -e
  if [ -e Eclipse-Image-Processor-main ] || [ -L Eclipse-Image-Processor-main ]; then
    printf '%s\n' 'The source folder already exists. Open it and run uv there.'
    exit 1
  fi
  archive="$(mktemp -t eclipse-image-processor)"
  trap 'rm -f "$archive"' EXIT
  curl -fL https://github.com/fbitto/Eclipse-Image-Processor/archive/refs/heads/main.zip -o "$archive"
  ditto -x -k "$archive" .
  cd Eclipse-Image-Processor-main
  uv run --python 3.14 main.py
)
```

Use the [macOS build instructions](build-macos.md) when you need an `.app` or DMG.

### Linux (desktop terminal)

Open a terminal in a graphical desktop session. The PySide6 wheels require **glibc 2.34 or newer on x86-64** or **glibc 2.39 or newer on ARM64**. You can check your system with `getconf GNU_LIBC_VERSION`. These wheels target glibc-based distributions. [PySide6 wheel files](https://pypi.org/project/PySide6/6.11.2/#files)

On **Ubuntu or Debian**, run this block to install the desktop dependencies and launch the app:

```bash
(
  set -e
  sudo apt update
  sudo apt install git curl libgl1 libegl1 libx11-xcb1 libxcb-cursor0 \
    libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 \
    libxcb-xkb1 libxkbcommon-x11-0

  if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" sh
    export PATH="$HOME/.local/bin:$PATH"
  fi

  git clone https://github.com/fbitto/Eclipse-Image-Processor.git
  cd Eclipse-Image-Processor
  uv run --python 3.14 main.py
)
```

On other distributions, replace the `apt` commands with the equivalent packages from your system package manager. If Qt reports that it found the `xcb` plugin but could not load it, run `QT_DEBUG_PLUGINS=1 uv run --python 3.14 main.py` from the project folder to identify the missing library. [Qt for Linux runtime requirements](https://doc.qt.io/qt-6/linux-requirements.html)

The app's dependency lists are in `main.py` and `requirements.txt`. Keep them synchronized. EIP uses `psutil` for available memory and CPU diagnostics. The PSB writer relies on the pinned `psd-tools` version. [NoiseXTerminator](noisexterminator.md) requires a separate RC-Astro installation only if you enable it.

## Build a standalone application

Build on the target operating system. PyInstaller does not cross-compile these packages. The source-launch commands above use a separate uv script environment. The build commands below create a local `.venv` and install the runtime and build dependencies into it.

**macOS (Terminal):**

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-build.txt
.venv/bin/python scripts/build_macos.py --dmg
```

Output: `dist/Eclipse Image Processor.app` and `.dmg`. Omit `--dmg` for just the app. The build uses `assets/Eclipse_Image_Processor.icns` for Finder/Dock and the matching PNG for Qt and the menu-bar icon. Architecture follows the Python interpreter. See [macOS build details](build-macos.md).

**Windows (PowerShell):**

```powershell
uv venv --python 3.14 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt -r requirements-build.txt
.\.venv\Scripts\python.exe scripts/build_windows.py
```

The build produces `dist\Eclipse_Image_Processor.exe`. Distribute this single executable. The build embeds `assets/Eclipse_Image_Processor.ico` and version metadata; Qt uses that ICO for the window/taskbar and the matching PNG for the notification-area icon. See [Windows build details](build-windows.md).

The menu-bar/notification-area icon appears when the desktop supports a system tray. Local builds are unsigned or ad-hoc signed; public signing/notarization is a separate release step. Both builders use `config.APP_VERSION` and include third-party license notices. Rebuild to update an existing package's icon or version.

## Check a local build

Run `python -m unittest discover -s tests -v` from the repository root with the project environment activated. See [validation](validation.md) for headless checks.

In the built app, open an image, apply a source crop and save a [version 5 project](settings.md). Reopen it and check the framing and disk overlay. Select a smaller [export crop](psb-export.md#crop-for-export), export a TIFF and check its dimensions, bit depth and companion JPEG. Open **Log** to review stage timings and any warnings. Use **Save Log…** before closing the session if you need a copy.
