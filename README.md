# Eclipse Image Processor

**Version 0.7.1 · Francisco Bitto**
[Source and issues](https://github.com/fbitto/Eclipse-Image-Processor) · [Release notes](docs/release-notes-0.7.1.md) · [MIT license](LICENSE)

A Python/PySide6 desktop application for enhancing solar-eclipse corona images. Preview, full-resolution verification and export share independent filter layers and Photoshop blend modes. These are visualization products, not calibrated brightness measurements.

> **Preferred pipeline:** We recommend [Agentic Eclipse Library (AEL)](https://github.com/PeterWar/Agentic-Eclipse-Library), by **Pere Guerra Serra**, for eclipse calibration, stacking and coronal processing. For a desktop workflow, [CoronaHDR](https://github.com/fbitto/CoronaHDR), by Francisco Bitto, creates linear HDR masters from bracketed eclipse photographs, and Eclipse Image Processor provides further visual enhancement. This application includes adapted AEL filters, presentation and PSB export code; see [full attribution](ATTRIBUTIONS.md).

![Eclipse Image Processor in Basic mode showing a corona preview and available filters](docs/images/basic-overview.png)

*Earlier Basic-mode layout with a fast, approximate preview. The current Basic starter includes NRGF and Tangential; FNRGF is available but starts off.*

![Eclipse Image Processor in Expert mode showing NAFE noise and support controls](docs/images/expert-nafe.png)

*Expert mode with NAFE enabled and its noise and support controls expanded. Fast preview is approximate; export calculates at native resolution.*

## Run from a terminal

Run the block for your operating system from the folder where you want to put the source. The commands use **uv** to select Python 3.14 and install the dependencies declared inside `main.py`. The first run may download Python and packages. If you already have the source and uv, change to your existing project folder and run only `uv run --python 3.14 main.py`. [uv script guide](https://docs.astral.sh/uv/guides/scripts/)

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

Use the [macOS build instructions](docs/build-macos.md) when you need an `.app` or DMG.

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

The app's dependency lists are in `main.py` and `requirements.txt`. Keep them synchronized. The PSB writer relies on the pinned psd-tools version.

## Build a standalone application

Build on the target operating system. PyInstaller does not cross-compile these packages. The source-launch commands above use a separate uv script environment. The build commands below create a local `.venv` and install the runtime and build dependencies into it.

**macOS (Terminal):**

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-build.txt
.venv/bin/python scripts/build_macos.py --dmg
```

Output: `dist/Eclipse Image Processor.app` and `.dmg`. Omit `--dmg` for just the app. The build uses `assets/Eclipse_Image_Processor.icns` for Finder/Dock and the matching PNG for Qt and the menu-bar icon. Architecture follows the Python interpreter. See [macOS build details](docs/build-macos.md).

**Windows (PowerShell):**

```powershell
uv venv --python 3.14 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt -r requirements-build.txt
.\.venv\Scripts\python.exe scripts/build_windows.py
```

Output: `dist\Eclipse Image Processor\Eclipse Image Processor.exe`. Distribute the **whole application folder**, including `_internal`. The build embeds `assets/Eclipse_Image_Processor.ico` and version metadata; Qt uses that ICO for the window/taskbar and the matching PNG for the notification-area icon. See [Windows build details](docs/build-windows.md).

The menu-bar/notification-area icon appears when the desktop supports a system tray. Local builds are unsigned or ad-hoc signed; public signing/notarization is a separate release step. Both builders use `config.APP_VERSION` and include third-party license notices. Rebuild to update an existing package's icon or version.

## Process an image

1. **Open Image / Settings:** use the button or drag a single TIFF, FITS, XISF, PNG, JPEG, BMP or settings JSON onto the app. Dropping a file when an image is open asks for confirmation before replacing it; **No** is the default. TIFF input must be a single-page mono or RGB(A) image; multi-page/volume layouts are rejected. Images must be at least 4 × 4 pixels. Under **Preparation**, declare **Input type** as **Linear** or **Non-linear (stretched)**. Linear is the default; there is no automatic detection. Prefer original linear data. This declaration does not undo stretching.
2. **Check disk geometry:** inspect the red circle and adjust Center X, Center Y and Radius in original-image pixels. Use **Auto-detect Lunar Disk** or Ctrl-click / Command-click to move the center. A missing-data boundary can be larger than the physical Moon. The adjacent **Disk overlay** button shows or hides the red circle and cross without recalculating the image; both are visible when opening an image.
3. **Choose Controls and Appearance:** the selector near the status area offers Basic (the default), Standard and Expert. Basic limits filters and controls; entering it disables excluded filters without clearing their numeric settings. Start with **Exposure (EV)**, then use **Neutral color grade** directly below it for RGB. Corona and sky temperatures start centered. Double-click Exposure to restore 0 EV.
4. **Activate and adjust layers:** expand a filter section to edit its controls, and check **Active** to include it. Expanding the section alone does not activate it. Use **Opacity** to mix its layer with the composition; changes recompose cached layers after a short pause. Larson–Sekanina additionally exposes **Gain**, which scales its signed detail before Linear Light clipping.
5. **Choose ACHF variants:** each variant has a separate card with its own **Active** checkbox and opacity. Several can be active together. Basic offers ISO 04 and Angular; Standard and Expert also offer Adaptive and ISO 01.
6. **Inspect detail:** use **Fit**, **50%**, **100%** or **200%** above the image. See the viewing instructions below.
7. **Save:** choose **Save Settings Only** for a JSON, or **Export Final Image** for the full-resolution presented RGB16 TIFF, JPEG, settings JSON and float32 working-source package. Enable **Also export editable Photoshop layers** to add a layered PSB or TIFF package.

### Inspecting the image

Beside the status box, **Copy** puts the full current message on the clipboard, even when it is clipped on screen. **Log** opens a separate window with timestamped status messages that update as you work. It keeps the last 1,000 lines for the current app session.

**Fit** uses the fast preview, at most 1500 pixels on its longest side. **50%** calculates filters at half the original width and height (one quarter of the pixels), with a separate preview cache. **100%** and **200%** request native filter calculations in the background when needed; subsequent zooming and panning reuse the rendered pixels. Percentages refer to physical screen pixels, including Retina displays. At 200%, pixels are enlarged without smoothing. The 50% cache is never used as a full-resolution export result. The first native calculation can take time; pending views are labelled until ready.

At 50%, 100% or 200%, drag, scroll or use arrow keys to pan. While editing sky samples, use middle-drag for panning. Ctrl-click / Command-click moves the disk center. Returning to Fit restores fast numerical editing unless **Full-resolution preview** is checked.

Fast preview, native verification and export share normalization levels measured on the native working image, including background correction. Fast filters remain approximate, but resizing does not independently choose a different brightness window. RGB color and the neutral grade appear in both preview modes.

**View Original** bypasses enhancement filters, Neutral color grade, and the separate original-prominence layer. Enabled background equalization, legacy warmth or green reduction, and the selected presentation still apply. Turn **Preview PSB presentation** off to inspect the un-stretched view. Exposure controls presented TIFF/JPEG and layer-export presentation; this toggle changes only the viewport.

**Background Gradient** is optional and off by default. On linear inputs, enable **Equalize background gradient**, choose a coronal exclusion radius and review **Show / edit sky samples**. The radius defaults to 3 disk radii and goes up to 6. The candidate grid defaults to 5 samples per row and goes up to 25. Green squares are sky samples, and the dashed yellow circle excludes the corona and lunar disk. Left-click adds a sample, right-click removes a nearby one, and middle-drag pans while editing. Changing radius or grid density regenerates samples. In manual mode, press Calculate to apply changes.

**Background model** selects **Plane (degree 1)**, the default, or **Quadratic (degree 2)** for smooth curvature. Changing the model keeps your sky samples and updates the preview when automatic calculation is enabled. The correction robustly fits each RGB channel (or mono) to native patch medians, requiring at least 6 samples for a plane or 12 for a quadratic surface, distributed over both axes. It subtracts spatial variation only, preserving the fitted mean sky level; it does not make the sky black or subtract a constant colour cast. Original source arrays remain available when disabled. Enhancement, color grading and export use the corrected working input. The model and sample positions are saved in JSON; they are regenerated for a new image. NaNs and explicit missing-data masks remain excluded; finite zeros are measurements. Sky samples containing faint corona can bias either fitted model: inspect and edit them. Method references: [Siril background extraction](https://siril.readthedocs.io/en/stable/processing/background.html) and [Seti Astro ABE](https://github.com/setiastro/setiastrosuitepro/blob/main/src/setiastro/saspro/abe.py).

Standard/Expert first-load opacities are NRGF and NAFE 40%; WOW, Tangential and all ACHF variants 10%; FNRGF, MGN and RHEF 20%; and Larson–Sekanina 75% with Gain 25%. Basic uses the six-layer starter below.

**Filter Statistics & Normalization** sits directly after **Background Gradient**, before **Radial Enhancement**. The group is hidden in Basic and retains its values. Standard shows **Filter normalization**; Expert also shows AEL support separation, lunar/bright statistical exclusions, lunar guard, bright-limb percentile and annulus radius. These exclusions control filter estimation/support; they do not replace the missing-data mask.

**Filter normalization** offers the original **Compatible** path and an optional **Revised (experimental)** path for ACHF, Tangential and continuous FNRGF. Revised reduces demonstrated ring/normalization artifacts and preserves the tested detail signs, while changing contrast. Recipes retain their saved choice; older recipes without the selector use Compatible. Per-filter Bounded or Source-relative mappings override the global policy for those layers. See [method, validation and limits](docs/revised-filter-normalization.md).

In Standard/Expert, Tangential offers **Contrast: Source-relative (experimental)** below Opacity. It restores outer visibility using a source-continuum/noise reference and bounded signed contrast; noise becomes more visible too. Existing recipes keep their prior mapping. See [method and validation](docs/tangential-source-relative.md).

AEL ACHF cards offer optional **Bounded signed contrast** and a Detail contrast slider below Opacity: up to 2× for ISO01 and 4× for ISO04/Angular. Weak detail and noise become more visible while strong detail is compressed more gradually. Standard/Expert retain the original default mappings; Basic starts ISO04/Angular at Bounded contrast 3. See [validation and preview limits](docs/achf-bounded-contrast.md).

AEL edge-aware WOW also offers **Noise reduction** (0–5, default 0; Basic starter 3). Start at 1 and compare native detail: stronger suppression reduces sky grain but can remove faint corona. This control is available in Basic mode; other WOW backends retain their existing denoise thresholds. See [method and validation](docs/wow-noise-reduction.md).

The first direct image load in Standard or Expert enables FNRGF, MGN, AEL guided edge-aware WOW, ACHF ISO 04 and ACHF Angular. Other filters start disabled/excluded. Later direct image loads preserve all filter edits and activation states; a JSON load restores its own settings and leaves omitted filters disabled. See the [complete defaults table](docs/layer-composition.md#layer-order-and-initial-controls).

### Basic starting preset

The first direct image load in Basic enables these six independent layers:

| Layer | Starting settings | Opacity |
| --- | --- | ---: |
| NAFE | AEL original; automatic sigma, window 129 | 40% |
| NRGF | AEL radial normalization; prepared default parameters | 40% |
| WOW | AEL guided edge-aware; eight scales, Noise reduction 3 | 10% |
| Tangential | Source-relative; gain 1, angular sigma 3° | 10% |
| ACHF ISO 04 | Bounded signed; Detail contrast 3 | 10% |
| ACHF Angular | Bounded signed; Detail contrast 3 | 10% |

Experimental AEL support separation is enabled. FNRGF and MGN remain available but off. RHEF, ISO01, adaptive ACHF and Larson–Sekanina are excluded in Basic. Basic retains simple opacity controls plus the available NAFE method, WOW noise reduction and bounded ACHF contrast controls; use Standard/Expert for further numerical adjustments.

The starter applies once after first-image initialization. Later direct loads preserve filter edits; changing control levels does not reapply it. Saved recipes restore their own settings, with omitted filters disabled. Disk geometry is detected for each image; Full-resolution preview remains a separate viewing choice.

This preset was visually selected on one master, accepting slight background noise and a visible but acceptable limb ring. Inspect native detail and boundaries on other images. Small images may lack support for eight-scale WOW noise reduction: reduce scales in Expert or set Noise reduction to 0 if its support error appears.

### Dark Structure Enhancement (DSE)

In **Standard** or **Expert**, **Appearance → Dark structures (DSE)** selectively darkens features below a B3-wavelet-smoothed background. The amount starts at **0**. Set it above zero to reveal **DSE layers** and **DSE iterations**. Their values are retained when hidden. All DSE controls are hidden in Basic. More layers include broader structures, and more iterations repeat darkening with the same mask. Layer scale uses native pixels, with approximate scale adaptation in fast preview.

DSE runs after colour appearance and before edge antialiasing and the separate original-prominence layer. Missing samples are excluded from smoothing. It affects preview and presented TIFF/JPEG exports; Photoshop export includes a **Dark structures (DSE)** Normal snapshot layer that can be hidden to reveal the underlying composition. View Original bypasses DSE. Review native-resolution dark edges and noise before exporting: this is a visual enhancement, not a photometric measurement.

The implementation is inspired by **DarkStructureEnhance v1.1 (2009)** for PixInsight: original algorithm by **Carlos Sonnenstein (PTeam)**, JavaScript/PixInsight implementation by **Oriol Lehmkuhl (PTeam)**. The Python implementation in [`core/dark_structure.py`](core/dark_structure.py) approximates the multiscale-mask and masked-midtones approach; its mask cleanup does not reproduce PixInsight's deringing and recursive noise reduction, and numerical parity is not claimed.

### Editing and saved settings

**Reset Filter Settings**, to the right of the Controls selector, asks for confirmation before restoring the selected mode's filter defaults, including hidden parameters, opacity, active filters and statistical settings. It recalculates image-dependent defaults using the current image and disk radius. Geometry, background correction, Appearance (including DSE) and export settings remain unchanged. Save custom settings first if you want to keep them.

Settings JSON version 4 records the current controls. Only schema version 4 is accepted. Earlier v4 control layouts are supported: the old Advanced flag maps to Standard or Expert, and unspecified input defaults to Linear. Larson–Sekanina Gain is stored separately from opacity.

New projects and filter resets use anchored NRGF. Older v4 recipes without the partial-annulus selector reopen with legacy chaining. Both modes are available in Expert.

**Auto Calculate** waits 650 ms after numerical edits. Turn it off to edit several parameters, then use the manual calculation button. Disabling and re-enabling an unchanged filter reuses its cached layer. Native verification layers are reused for export while the source and filter settings match. Independent filters run in parallel within CPU and memory limits.

The numeric fields are editable. Double-click a slider to restore its default. The mouse wheel scrolls the panel without changing values. Hover for an English tooltip; **Controls** near the top selects Basic, Standard or Expert. The app opens in Basic mode. Basic offers NRGF, NAFE, FNRGF, MGN, AEL edge-aware WOW, Tangential, ACHF ISO 04 and ACHF Angular with opacity controls. It disables other filters while retaining numeric settings; returning to Standard or Expert does not enable them again. Standard offers all filters with common controls; Expert reveals all parameters.

### Before and after

| Before enhancement | With filter layers |
| --- | --- |
| <img src="docs/images/before.png" alt="Corona before filter enhancement" width="400" height="400"> | <img src="docs/images/after.png" alt="Corona enhanced with independent filter layers" width="400" height="400"> |

*The red circle is the application's disk-geometry overlay; it is not included in exported images.*

## Filters and blending

Every filter starts from the **shared working mono input**, including optional background correction, rather than the output of another filter. Layers are blended in the following order over the AEL-style presentation base by default. The viewport can also inspect the un-stretched composition using the same filter layers.

| Layer | Blend mode | Main use |
| --- | --- | --- |
| NRGF | Multiply | Continuous annular normalization adapted from AEL; median/MAD or mean/STD statistics. |
| NAFE (AEL) | Overlay | Noise-adaptive fuzzy equalization of linear HDR; AEL original or optional limb-aware experimental response. Enabled in the Basic starter; disabled in Standard/Expert first-load defaults. Expert exposes noise/window controls. |
| FNRGF | Multiply | Fourier radial normalization; check radial bounds, angular order and reference geometry. |
| RHEF | Overlay | Radial histogram equalization; compatible or continuous mode, with Upsilon redistribution. |
| MGN | Overlay | Local contrast at six Gaussian scales plus a global gamma component. |
| WOW | Overlay | Wavelet contrast with optional noise suppression and edge-aware processing. |
| Tangential Detail | Overlay | Angular-blur residuals around the reference center. |
| Larson–Sekanina | Linear Light | Signed rotational detail; radial increment fixed at zero. |
| ACHF | Overlay | Adaptive, ISO 01, ISO 04 and Angular detail layers. |

MGN defaults to sigmas **1.25, 2.5, 5, 10, 20 and 40 original-image pixels**, weights 1, gamma 3.2, k 0.7, h 0.7 and truncation 3. The sliders always show original-image units; only the internal preview sigmas are reduced; unresolved bands below 0.5 target pixels are omitted. Other controls labelled **preview px** scale up for native processing; angular values remain in degrees.

ACHF cards independently enable any combination of variants. Each retains its own settings and opacity. All active ACHF variants are automatically included in layer export; inactive ones are omitted. Angular's default angular sigma is a parameter, not part of its name.

Filter opacity sliders use a 1.5 power curve for finer adjustment at low opacity: halfway along the track gives about 35%. Displayed, typed and saved values remain actual percentages; keyboard arrows adjust by one percentage point.

Each filter has its own **Opacity**; there is no global Reveal slider. Increase enhancement cautiously: more contrast can reveal noise and processing artifacts as well as structure.

Current guides: [technical documentation index](docs/README.md), [layer composition and cache](docs/layer-composition.md), [continuous RHEF](docs/rhef-continuous.md), [Larson–Sekanina](docs/larson-sekanina.md), [AEL ACHF](docs/achf-ael.md), [AEL NAFE](docs/nafe-ael.md), and [validation evidence and limits](docs/validation.md). Historical CPU measurements are indexed separately.

## Presentation

**Appearance** starts with Exposure and Neutral color grade, followed by Dark structures (DSE) where available and the original-prominence controls. The prominence preview selector sits below its adjustments. **Preview PSB presentation** and its scale readout are together at the bottom of Appearance, above Export.

**Preview PSB presentation** starts enabled and remains usable when layer export is off. The presentation uses per-channel Asinh strength 10 and a shared 0.9 highlight shoulder, following AEL 1.3.3. EIP estimates the automatic scale from P99.5 of positive native luminance outside 1.2 lunar radii.

**Exposure (EV)** adjusts the presentation from −6 to +6 stops. Double-click the slider to restore 0 EV. The value is saved in JSON and affects presented TIFF/JPEG and layer export. Switch presentation off to inspect the un-stretched working composition in the viewport; exports remain presented. Native verification is authoritative; reduced preview is approximate.

With **Neutral color grade** off, **General warmth** sets the baseline for the whole image, including both sky and corona. **Corona warmth** follows, adding extra warmth to the enhanced corona and streamers while protecting sampled sky color; both warmth controls default to 0 and use a red/orange tint. **Reduce green sky**, off by default, suppresses excess green above the red/blue average only in supported sky. Its **Green reduction (%)** slider ranges from 0 to 100% and defaults to 75%; 0 bypasses the correction and 100% removes the measured excess where the sky mask is fully active; soft coverage blends the correction. It is SCNR-inspired, not a PixInsight SCNR implementation. Processing applies General warmth first, then extra Corona warmth, then sky green reduction.

**Neutral color grade** is on by default for RGB images in **Appearance**. The grade uses saved samples from **Preparation → Background Gradient** and generates a grid if none are saved. If the regular grid cannot support a fit, it retries at 25 samples per row using the same exclusion radius and preserves the saved points and grid setting. It uses sky patches and the inner corona to establish separate neutral color references. Center **Corona temperature** and **Sky temperature** for neutral. Move Corona temperature toward cool or warm, and Sky temperature toward blue or sunset gold. **Sky level** adjusts the estimated sky from 60% to 140%, with 100% as the baseline. The legacy warmth and green controls are hidden while this mode is active and reappear with their values when it is off. Native preview and export use the same presentation operation. PSB export includes separate editable Sky grade and Corona grade layers. Recipes save the mode and slider settings.

Start low and inspect the sky and inner corona. The mask-dependent Corona warmth and Reduce green sky controls require RGB and at least six usable sky patches spread across the image; General warmth requires RGB but no sky fit. Review sky samples in Preparation → Background Gradient, even if equalization is off. All three adjustments are shared by preview and export and have editable masks in Photoshop layers; new fields in older settings default to 0/off. Original prominences use their own color controls.

The PSB contains a hidden **Scaled input preview (16-bit)**, storing the working RGB (including enabled background correction) or mono input divided by its recorded storage scale. Negative values clip in this 16-bit reference; floating working-source and validity files preserve numerical mono input information. This quantized preview is not a recoverable linear master. Use the companion float32 working sources and validity for numerical data. See [presentation and export details](docs/psb-export.md).

**Original prominences and chromosphere** optionally creates a dark image from the originally loaded RGB, before background extraction, filters or color grading. Its independent **Prominences (EV)** exposure runs from 0 to +5 in Basic and Standard modes and −3 to +5 in Expert mode (new-session default 0), relative to the original red limb highlights. Negative values in older recipes remain active, with a notice in Basic or Standard mode until you edit them. Expert **Prominence contrast** runs from 0.5 to 2.0 (default 1.0), adjusting the separate soft highlight curve without changing the mask. Preview the image on black or its mask with the selector below it. In composition view it appears whether PSB presentation is on or off; presented TIFF/JPEG include the selected prominence layer.

![Expert mode showing original prominences and chromosphere blended with the enhanced corona, alongside prominence controls](docs/images/prominence-support.png)

*Original prominences and chromosphere blended into the corona at 50% preview, with independent exposure, contrast, saturation and edge-softness controls.*

The automatic mask selects red excess with soft transitions and an outer fade from 1.3 to 1.5 lunar radii. Its colour score discounts yellow/orange continuum so a warm corona does not become a dark ring when the low-exposure layer is blended. It does not exclude the lunar disk geometrically: observed pixels inside the fitted circle remain available, and original dark lunar signal stays faint. Review it for noise, colour casts and correct geometry; this is an editable presentation selection, not a physical separation of emissions. Monochrome input cannot supply original red prominences. Saturated colour or pixels already removed from the loaded HDR cannot be recovered by lowering exposure.

**Prominence edge softness (px)** adjusts the inward mask feather from 0–20 native image pixels (default 3). Increase it to soften the blend boundary; 0 disables feathering. Large values can make prominences appear fainter, and local feature thickness limits the effective width. It preserves image detail and protects thin chromosphere features without expanding the selection. Use **Preview prominence mask** to inspect it. Preview and exports use the same mask.

## Settings and export

**Save Settings Only** writes the current controls and source-image reference to a JSON without calculating filters or writing images. **Open Image / Settings** reloads that JSON and restores the original image and adjustments. Relative and absolute source paths are stored, so the image and JSON can move together while preserving their folder layout. Forward-slash paths and older Windows backslash paths are supported. If neither saved path resolves, **Locate original image** lets you select the relocated original. Cancelling leaves the current image and adjustments unchanged. Choose the original image or an identical copy, not its rendered export; pixels and caches are not embedded. Loading does not rewrite the JSON. Use **Save Settings Only** or a new export to record the new source location. Only current version-4 settings files are supported.

For image export, choose a TIFF destination. The application writes:

- `<name>.tif` (or `.tiff`): full-resolution RGB16 composition using the PSB presentation and exposure. This is an enhanced composition, not a photometric linear master.
- `<name>_preview.jpg`: the same presented composition at 8-bit JPEG precision.
- `<name>.json`: reloadable processing settings.
- `<name>_sources/`: float32 working mono/RGB in source units, validity mask and preprocessing receipt. No presentation curve, normalization or display ICC is applied.
- Optionally, `<name>_PS_layers.psb`, or a TIFF layer directory with `Load_layers_Photoshop.jsx`, reference composite and recipe.
- With prominences enabled, `<name>_prominences/PROMINENCES.tif` (RGB16 on black) and `PROMINENCES_MASK.tif` (16-bit). Photoshop export also includes an unmasked original-colour layer with an editable mask, above the corona and optional Color Correction group. If a requested product already exists, the whole bundle uses a new numbered stem.

The default Photoshop format is **PSB, 16-bit layers**. Open it directly in Photoshop; layer names, modes, opacities and transparency are retained. The bottom **00_BACKGROUND_Black** layer fills missing regions visually; hide it to reveal transparency. Original layer masks remain intact. The TIFF alternative includes a Photoshop import script.

![Exported 16-bit PSB open in Photoshop with the background, base, Multiply, Overlay and Color layers visible](docs/images/Photoshop_Layers.png)

*Editable PSB layers in Photoshop, with separate blend modes and a black background.*

The progress bar advances by export stages, not estimated time. Long filters or PSB verification may remain at one stage for a while. The console reports calculation times and, after completion, whether processing is idle or another update is pending. Layered exports use one available numbered stem for every companion, preserving previous bundles. GUI exports always include working sources and choose one unused stem for the full bundle.

The PSB is verified before publication. Its cached composition matches the main presented TIFF; Photoshop can round 16-bit blending slightly when recomputing layers. Display exports include an sRGB profile. The optional **Add Color Correction to PSB (sRGB)** group is rendered only in Photoshop; disable it when comparing with the application TIFF. See [PSB validation and limits](docs/psb-export.md).

## Input, color and limitations

- RGB is retained for color presentation; filters use float32 luminance (`0.299 R + 0.587 G + 0.114 B`). Nonfinite values and zero-alpha pixels are missing data. Not all source metadata is preserved.
- Lunar/statistical exclusions differ from missing-data masks. Verify the center, radius and bright-limb exclusions before trusting radial enhancement.
- **General warmth** and **Corona warmth** add an artistic sunset tint (0–100) to RGB preview and exports. Both default to 0 and are saved with the project. General warmth sets the baseline; Corona warmth adds masked coronal tint. Original source arrays remain unchanged.
- **Prominence saturation (%)** softens intense reds; default 65%, with 100% preserving source saturation. Use Prominences (EV) to reduce brightness independently. The mask is unchanged.
- PSB and final display images use a black backdrop. Filter layers retain transparency. Display products are not linear masters or scientific brightness measurements.
- Fast preview and native processing can differ because resampling changes noise and local statistics. Full-resolution verification is authoritative; it does not establish astrophysical reality or eliminate filter artifacts.

## Development

Historical Windows 11 validation on 2 November 2026 passed **429 tests**, packaged full-resolution export and recipe reopening, cross-drive source loading, and cancellation/close during export. Native Photoshop 2026 recomposition closely matched the application TIFF with Color Correction off. See the [Windows validation report](docs/windows-validation-20261102.md) for measurements and limits; this predates the current Basic starter and recent layout changes and is not a public-release acceptance claim.

```bash
python -m unittest discover -s tests -v
```

`main.py` initializes CPU threading before NumPy imports. Numerical filters live in `core/`, Qt controls in `gui/`, synthetic checks and fixtures in `tests/`, and [current technical guides and historical reports](docs/README.md) in `docs/`. Run `scripts/validate_real_image.py --help` for the real-data validation utility. Test fixtures and third-party license notices must remain in the repository. Build outputs, caches and local astronomical data are ignored.

## Algorithm credits, scientific references and acknowledgments

Eclipse Image Processor is developed by Francisco Bitto. Its enhancement tools build on the scientific work and software projects credited below. Credit for an algorithm belongs to its original authors; the application adds its own interface, parameter handling, masking, blending and export workflow. Please cite the relevant methods as well as this application when publishing processed images. Copied/adapted third-party code retains its original authorship; see [third-party attributions](ATTRIBUTIONS.md).

NRGF, guided WOW, all three AEL ACHF variants and global continuous RHEF are verified against current AEL 1.4.1 (17029c9, checked 2 November 2026), with matched parameters. Application recipes and optional support extensions remain distinct from AEL defaults; see [current acceptance evidence](docs/p0-p1-acceptance-20261102.md). Presentation and PSB source origins remain as credited below.

**AEL credit:** Pere Guerra Serra (2026), *Agentic Eclipse Library*, versions 1.3.3–1.4.2, with component-specific origins recorded in the attribution; the most recent addition is NAFE from 1.4.2. This application includes code copied and adapted for NRGF, NAFE, AEL guided edge-aware WOW, ACHF ISO 01/ISO 04/Angular, the presentation tone curve and the low-level 16-bit PSB writer, under the MIT license. See [full attribution](ATTRIBUTIONS.md).

### Software and implementation sources

| Project / authors | Contribution to this application |
| --- | --- |
| [sunkit-image](https://github.com/sunpy/sunkit-image), the SunPy community and contributors | Numerical implementation reference for MGN, FNRGF, RHEF and Upsilon, particularly version 0.6.0. The array implementations here follow the documented conventions with application-specific masks, mappings and layer encoding. SunPy and sunkit-image are reference projects, not application runtime dependencies. See their [documentation](https://docs.sunpy.org/projects/sunkit-image/en/stable/) and [license](https://github.com/sunpy/sunkit-image/blob/main/LICENSE). |
| [watroo / wavelets](https://github.com/frederic-auchere/wavelets), Frédéric Auchère and contributors | Direct runtime backend for standard and bilateral WOW, B3-spline à trous decomposition and wavelet noise tools; pinned to `watroo==0.0.4`. The explicit-mask path is an application-specific normalized-starlet variant, not an identical implementation. See the upstream [MIT license](https://github.com/frederic-auchere/wavelets/blob/master/LICENSE.rst). |
| [tse-tools / eclipsetools](https://github.com/naavis/eclipsetools), Samuli Vuorinen (`naavis`) | The optional RGB gain-only neutralization derives its P1/P99 span estimates from `color_calibrate` at [revision `14ae3f7`](https://github.com/naavis/eclipsetools/blob/14ae3f7d823d0ac66688a32bf27d0c4b9b8a0391/src/eclipsetools/commands/utils.py), adding explicit nonfinite-data handling and application integration. The current version applies gains only, omitting upstream background subtraction and pedestal shifts. Copyright © 2025 Samuli Vuorinen; the [MIT notice is retained locally](docs/third-party/eclipsetools-MIT.txt). The upstream package is not required at runtime. |
| [Agentic Eclipse Library (AEL)](https://github.com/PeterWar/Agentic-Eclipse-Library), **Pere Guerra Serra** (`PeterWar` / Peter War) | **Source code copied and adapted from AEL 1.3.3** for ACHF **ISO 01, ISO 04 and Angular** in `core/ael_achf.py`: radial log-profile fitting, Gaussian/support routines, angular/polar processing and MAD/tanh layer encoding. NAFE (`core/ael_nafe.py`) copies and adapts the AEL 1.4.2 operator and residual-noise estimator. NRGF (`core/nrgf.py`) adapts AEL through 1.4.1; guided edge-aware WOW (`core/ael_wow.py`) and ACHF are verified through current 1.4.1. Global continuous RHEF (`core/radial_continuous.py`) now adapts current AEL reference arithmetic; its numerical API retains the independent float64 path. The presentation tone curve (`core/presentation.py`) follows 1.3.3. The production PSB writer in `core/psb_export.py` copies and adapts AEL’s low-level 16-bit document/layer routines. The research probe directly imports the installed AEL writer. Copyright © 2026 Pere Guerra Serra, MIT; [full attribution](ATTRIBUTIONS.md) and [retained license](docs/third-party/AEL-MIT.txt). Earlier research on continuous RHEF used AEL 1.3.2 as a reference; see [historical comparison](docs/ael-filter-review.md). The adapted ACHF and PSB code is bundled; the upstream package is not required for the application, but is required by the opt-in PSB probe. |
| [EclipseForgeHDR](https://github.com/naugustin77/EclipseForgeHDR), `naugustin77` and contributors | Source-available research reference, reviewed at [revision `8d68626`](https://github.com/naugustin77/EclipseForgeHDR/tree/8d68626077bff056c8b8773a210b0226325b8699). Comparative reference for support-aware radial models and native-layer preview architecture. The new continuous FNRGF and verification workflow are independently implemented; no upstream source is bundled. See the [research notes](docs/external-filter-ideas-20261019.md) and [implementation checks](docs/filter-controls-20261019.md). |
| [Eclipse_HDR](https://github.com/LaurentVoillot/Eclipse_HDR), Laurent Voillot | Reviewed at [revision `1d5b9b1`](https://github.com/LaurentVoillot/Eclipse_HDR/tree/1d5b9b10ce0320ad7a331fab65763d50fd3827c0). Comparative reference for radial-model continuity, tangential angular detail, processing masks and optional RHEF noise confidence. The application implements these ideas independently and does not bundle the upstream GPL scripts; see the [research notes](docs/external-filter-ideas-20261019.md). |

### Scientific methods

| Method | Original scientific reference and relationship to this application |
| --- | --- |
| FNRGF | **Hana Druckmüllerová, Huw Morgan and Shadia Rifai Habbal (2011)**, *Enhancing Coronal Structures with the Fourier Normalizing-radial-graded Filter*, The Astrophysical Journal **737**, 88. [DOI: 10.1088/0004-637X/737/2/88](https://doi.org/10.1088/0004-637X/737/2/88). Fourier radial normalization; numerical conventions also informed by [sunkit-image FNRGF](https://docs.sunpy.org/projects/sunkit-image/en/stable/api/sunkit_image.radial.fnrgf.html), which also cites Hana Druckmüllerová’s doctoral thesis, [*Application of Adaptive Filters in Processing of Solar Corona Images*](https://www.vut.cz/studenti/zav-prace?zp_id=69016). |
| MGN | **Huw Morgan and Miloslav Druckmüller (2014)**, *Multi-scale Gaussian normalization for solar image processing*, Solar Physics **289**, 2945–2955. [DOI: 10.1007/s11207-014-0523-9](https://doi.org/10.1007/s11207-014-0523-9); [author preprint](https://arxiv.org/abs/1403.6613). Scientific basis of the multiscale Gaussian normalization core. |
| WOW | **Frédéric Auchère, Elie Soubrié, Gabriel Pelouze and Éric Buchlin (2023)**, *Image enhancement with wavelet-optimized whitening*, Astronomy & Astrophysics **670**, A66. [DOI: 10.1051/0004-6361/202245345](https://doi.org/10.1051/0004-6361/202245345); [open-access paper](https://www.aanda.org/articles/aa/full_html/2023/02/aa45345-22/aa45345-22.html); [author preprint](https://arxiv.org/abs/2212.10134). Scientific basis of standard/bilateral whitening and significance-based denoising supplied by watroo. |
| RHEF and Upsilon | **Chris R. Gilly and Steven R. Cranmer (2025)**, *Visualization of High Dynamic Range Solar Imagery and the Radial Histogram Equalizing Filter*, Solar Physics **300**, 174. [DOI: 10.1007/s11207-025-02578-x](https://doi.org/10.1007/s11207-025-02578-x); [author preprint](https://arxiv.org/abs/2511.02798). Credit for radial histogram equalization and the Upsilon redistribution function. The compatible mode follows sunkit-image's ranking/branch conventions; the continuous mode adds AEL-inspired interpolation (see the continuous RHEF notes). |
| Larson–Sekanina | **S. M. Larson and Z. Sekanina (1984)**, *Coma morphology and dust-emission pattern of periodic Comet Halley. I. High-resolution images taken at Mount Wilson in 1910*, The Astronomical Journal **89**, 571–578. [DOI: 10.1086/113551](https://doi.org/10.1086/113551); [original paper via NASA ADS](https://articles.adsabs.harvard.edu/pdf/1984AJ.....89..571L). Credit for the radial/rotational shift-difference method. This application implements a symmetric signed-difference operator for solar-corona enhancement, with its own sampling, support masks, gain control and Photoshop layer encoding; it does not reproduce PixInsight-specific extensions. |
| ACHF / adaptive circular high-pass | **Miloslav Druckmüller, Vojtech Rušin and Milan Minarovjech (2006)**, *A new numerical method of total solar eclipse photography processing*, Contributions of the Astronomical Observatory Skalnaté Pleso **36**, 131–148. [Original paper](https://www.astro.sk/caosp/Eedition/FullTexts/vol36no3/pp131-148.pdf), §4.2, equation (7). The adaptive variant independently implements variable-kernel principles with its own symmetric acceptance, gain and background parameters; it does not reproduce Corona 3.0. The separate AEL ISO 01, ISO 04 and Angular variants contain code copied and adapted from Pere Guerra Serra’s AEL implementation, as credited above. |
| NRGF | **Huw Morgan, Shadia Rifai Habbal and Richard Woo (2006)**, *The Depiction of Coronal Structure in White Light Images*, Solar Physics **236**, 263–272. [DOI: 10.1007/s11207-006-0113-6](https://doi.org/10.1007/s11207-006-0113-6); [author preprint](https://arxiv.org/abs/astro-ph/0602174). Foundational radial-normalization reference used in the research review; the application exposes NRGF as an independent Multiply layer. |

### Other processing and presentation credits

- **Gaussian filtering, histogram ranking, Asinh presentation** are established image-processing techniques. Their application-specific composition and controls are implemented here using NumPy and SciPy; no single new scientific authorship is claimed for these standard operations.
- **Dark Structure Enhancement (DSE):** inspired by PixInsight's *DarkStructureEnhance v1.1*, copyright © 2009 **Carlos Sonnenstein and Oriol Lehmkuhl (PTeam)**. Credit to Sonnenstein for the original algorithm and Lehmkuhl for the JavaScript/PixInsight implementation. This application's Python approximation uses B3 multiscale mask extraction and masked midtones darkening, with different support handling and simplified mask cleanup. The original script is GPLv3; it is not bundled with this application.
- **Tangential Detail:** credit to Laurent Voillot’s Eclipse_HDR for the angular-blur residual approach studied during implementation; the support normalization, periodic sampling, threshold and radial blend here are independently implemented.
- **Color/Overlay compositing:** the reference layer reconstruction uses the nonseparable `SetLum` / `ClipColor` and Overlay blending conventions documented in [W3C Compositing and Blending Level 1](https://www.w3.org/TR/compositing-1/). The Photoshop JSX applies native blend modes; Adobe Photoshop is a separate product.

### Supporting open-source libraries

Thanks to the maintainers and contributors of [Python](https://github.com/python/cpython), [Qt / PySide6](https://code.qt.io/cgit/pyside/pyside-setup.git/), [NumPy](https://github.com/numpy/numpy), [SciPy](https://github.com/scipy/scipy), [OpenCV](https://github.com/opencv/opencv), [Pillow](https://github.com/python-pillow/Pillow), [Astropy](https://github.com/astropy/astropy), [xisf](https://pypi.org/project/xisf/) [tifffile](https://github.com/cgohlke/tifffile) and [psd-tools](https://github.com/psd-tools/psd-tools) (PSB structures and verification, MIT). Their roles are summarized under Install and launch. The optional camera-noise development script also uses [rawpy](https://github.com/letmaik/rawpy).

Each upstream project retains its own copyright and license. Scientific citations and acknowledgments supplement those notices; this repository's MIT license does not relicense its dependencies. Reference comparisons and independent adaptations do not imply endorsement or identical numerical output.

## Support, citation and license

Report reproducible problems through [GitHub Issues](https://github.com/fbitto/Eclipse-Image-Processor/issues), including Python and dependency versions, operating system, filter settings and terminal errors.

When citing the software, identify Francisco Bitto, *Eclipse Image Processor*, **v0.7.1** (or the exact release/commit used) and the repository URL. Include the relevant scientific-method citations above for the filters used.

Licensed under the [MIT License](LICENSE).
