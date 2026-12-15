# Eclipse Image Processor

**Francisco Bitto · Source checkout** · [Source and issues](https://github.com/fbitto/Eclipse-Image-Processor) · [v0.7.2 release notes](docs/release-notes-0.7.2.md) · [MIT license](LICENSE)

Eclipse Image Processor (EIP) is a Python/PySide6 desktop application for enhancing the solar corona in eclipse images. Combine radial and local contrast filters, check fine structure against the original exposure, and export a 16-bit TIFF or editable Photoshop layers.

[Run the app](#run-from-a-terminal) · [Process an image](#process-an-image) · [Check geometry](#solar-coordinates-and-the-lunar-boundary) · [Correct color](#correct-limb-fringes-and-coronal-color) · [Check a suspicious feature](#challenge-a-suspicious-feature) · [Export](#settings-and-export)

> **Project compatibility.** This checkout accepts only EIP settings JSON version 5. Keep earlier projects and their original application version together. To recreate an older project here, open its source image, review the solar and lunar geometry, then save new settings.

> **Start with a linear master.** If the highlights are clipped, lowering exposure cannot bring them back. For calibration and stacking we recommend [Agentic Eclipse Library (AEL)](https://github.com/PeterWar/Agentic-Eclipse-Library) by Pere Guerra Serra. [CoronaHDR](https://github.com/fbitto/CoronaHDR) by Francisco Bitto offers a desktop route from bracketed exposures to a linear HDR master. Eclipse Image Processor bundles adapted AEL code for enhancement and export. [Full attribution](ATTRIBUTIONS.md)

![Basic mode with the eclipse in Fit view and all six starter layers active](docs/images/basic-overview.png)

*The six Basic layers are active. The blue sky comes from the color grade. For this example, Corona temperature is +20, Sky temperature is −75 and Sky level is 78%.*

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
2. **Check disk geometry.** Turn on **Disk overlay**. The yellow solar reference sets radial distances. Adjust Center X, Center Y and Radius in native pixels or Ctrl-click / Command-click to move the solar center. Check the [lunar boundary](#solar-coordinates-and-the-lunar-boundary) separately. **Auto-detect Lunar Disk** re-estimates the disk and resets the boundary to Automatic.

3. **Choose your control level before you edit.** Basic starts with six layers. Standard exposes all filters. Expert adds detailed settings. Switching back to Basic forces AEL edge-aware WOW and median/MAD NRGF and disables RHEF, Larson–Sekanina, Adaptive ACHF and ISO 01. Switching back to Expert won’t undo those changes. Save your settings first. For RGB, start in **Appearance** with **Exposure (EV)** and **Neutral color grade**. Double-click Exposure to restore 0 EV.
4. **Activate and adjust layers:** expand a filter section to edit its controls, and check **Active** to include it. Expanding the section alone does not activate it. Use **Opacity** to mix its layer with the composition; changes recompose cached layers after a short pause. Larson–Sekanina additionally exposes **Gain**, which scales its signed detail before Linear Light clipping.
5. **Choose ACHF variants:** each variant has a separate card with its own **Active** checkbox and opacity. Several can be active together. Basic offers ISO 04 and Angular; Standard and Expert also offer Adaptive and ISO 01.
6. **Inspect detail at native resolution.** Enable **Full-resolution preview** and zoom to **100%**. Compare the inner limb, faint streamers and outer sky. A small centering error can produce a convincing ring.
7. **Check color on linear RGB.** Under **Appearance → Neutral color grade**, try **RGB channel alignment** for narrow colored edges and **Atmospheric color gradient** for a broad cast. [Test each correction separately](#correct-limb-fringes-and-coronal-color).
8. **Save your work.** Choose **Save Settings Only** for a JSON or **Export Final Image** for a full-resolution RGB16 TIFF, JPEG, settings JSON and float32 working sources. Enable **Also export editable Photoshop layers** to add a layered PSB or TIFF package.

![Expert mode at 100% zoom with the upper left limb and NAFE controls for automatic noise estimation and a 129 × 129 pixel window](docs/images/expert-nafe.png)

*Expert mode at 100%. The NAFE panel shows the settings behind the 40% layer. Check the fine rays against the grain in the outer sky before increasing opacity.*

### Inspecting the image

An amber ring spins in the lower-right corner while preview filters run. At 50%, 100%, 200% and in **Full-resolution preview**, it also spins while EIP renders the calculated layers. It stays out of exports.

Beside the status box, **Copy** puts the full current message on the clipboard, even when it is clipped on screen. **Log** opens a separate window with timestamped status messages that update as you work. It keeps the last 1,000 lines for the current app session.

**Fit** normally calculates on a preview up to 1,500 pixels on its longest side. Check **Full-resolution preview** to calculate at native resolution while fitting the result to the window. **50%** always calculates at half the original width and height, even with that box checked. **100%** and **200%** request native calculations. Wait for the view to be ready. At 100%, one image pixel occupies one physical screen pixel. At 200%, the same pixel occupies a 2 × 2 block. Zooming in adds no new evidence.

At 50%, 100% or 200%, drag, scroll or use arrow keys to pan. While editing sky samples, use middle-drag for panning. Ctrl-click / Command-click moves the disk center. Returning to Fit restores fast numerical editing unless **Full-resolution preview** is checked.

Fast preview, native verification and export share normalization levels measured on the native working image, including background correction. Fast filters remain approximate, but resizing does not independently choose a different brightness window. RGB color and the neutral grade appear in both preview modes.

**View Original** bypasses the filters, Dark Structure Enhancement, Neutral color grade and the separate prominence layer. Background equalization and the selected presentation can still affect what you see. Switch off **Preview PSB presentation** to inspect the working composition without that stretch. Export still uses the presentation and exposure.

### Solar coordinates and the lunar boundary

| Overlay | What to check | Where EIP uses it |
| --- | --- | --- |
| Yellow solar circle and cross | Solar center and radius R | Radial filters, sky exclusion and coronal color sampling |
| Blue Moon circle | Reference lunar center and radius | Circular boundary and automatic fallback |
| White contour | Edge of missing data in the stack | Observed boundary for corona filters |
| Cyan ellipse | Oval fitted to the gap or selected boundary approximation | Elliptical limits and the geometry used to estimate RGB offsets |

**Automatic boundary** follows the actual missing pixels when EIP finds a closed, disk-like gap. Its fitted ellipse describes the stacked gap. A moving Moon and different frame masks can give that gap a different shape from the Moon in a single exposure. If there is no reliable gap, EIP uses the reference Moon circle. Review both references before processing a cropped or off-centre image.

**Expert** lets you toggle the yellow solar reference, blue Moon reference, white measured contour and cyan ellipse independently. Choose **Fitted ellipse** or enter a **Manual ellipse** with its own centre, semiaxes in native pixels and clockwise angle from the horizontal. Equal semiaxes make a circle. These choices constrain the corona layers. The original RGB remains available to **Prominences** even inside a filter boundary. Explicit inner and outer radii on individual filters still use solar coordinates. NRGF defaults to 0 R so the selected lunar boundary alone limits the inner edge. Positive values add a solar cutoff for both ring statistics and layer visibility. Saved projects retain their explicit radius.

For CoronaHDR files ending in `_aesthetic` or `_scientific`, keep the matching `_settings.json` beside the image. EIP checks the file hash and canvas, then imports the Sun and Moon references. Identical references are a shared estimate. The stack already includes the stacking margin. For example, if you used −2 px to retain more prominence data, leave that adjustment in the stack. Applying it again in EIP would move the boundary twice. **CoronaHDR conservative circle** adds only the separate filter margin, when supplied. The coverage checkbox limits statistical sampling to positions covered by at least half the accepted frames. Missing, invalid or mismatched metadata is ignored for direct image loads.

In Expert mode, **Protect emission (experimental)** uses linear RGB to mask probable chromosphere, prominences, bright beads and the limb in corona filters. Mono can detect only the rim and bright beads. This option starts off. After a native calculation, use **Inspect inner limit** to review the colour map and filter warnings. Original RGB remains available for presentation. Check the limb at 100% before export. [Validation and limitations](docs/ael-parity-1.6.1.md#eip-native-emission-protection)

The optional **Lunar guard** adds a statistics exclusion in native pixels. The default is zero. No mode fills unavailable data. The controls and reference geometry travel with version 5 projects. Reopen with the original source and matching CoronaHDR settings when using coverage or the conservative margin.

### Sky samples and background equalization

**Neutral color grade** uses sky samples even with equalization off. Check the sample positions before adjusting coronal color. Avoid streamers, bright stars and the edge of the frame.

**Background Gradient** equalization is optional and off by default. On linear inputs, enable **Equalize background gradient**, choose a coronal exclusion radius and review **Show / edit sky samples**. The radius defaults to 3 disk radii and goes up to 6. The candidate grid defaults to 5 samples per row and goes up to 25. Green squares are sky samples, and the dashed yellow circle excludes the corona and lunar disk. Left-click adds a sample, right-click removes a nearby one, and middle-drag pans while editing. Changing radius or grid density regenerates samples. In manual mode, press Calculate to apply changes.

**Background model** selects **Plane (degree 1)**, the default, or **Quadratic (degree 2)** for smooth curvature. Changing the model keeps your sky samples and updates the preview when automatic calculation is enabled. The correction robustly fits each RGB channel (or mono) to native patch medians, requiring at least 6 samples for a plane or 12 for a quadratic surface, distributed over both axes. It subtracts spatial variation only, preserving the fitted mean sky level; it does not make the sky black or subtract a constant colour cast. Original source arrays remain available when disabled. Enhancement, color grading and export use the corrected working input. The model and sample positions are saved in JSON; they are regenerated for a new image. NaNs and explicit missing-data masks remain excluded; finite zeros are measurements. Sky samples containing faint corona can bias either fitted model: inspect and edit them. Method references: [Siril background extraction](https://siril.readthedocs.io/en/stable/processing/background.html) and [Seti Astro ABE](https://github.com/setiastro/setiastrosuitepro/blob/main/src/setiastro/saspro/abe.py).

### Filter statistics and starting values

Standard/Expert first-load opacities are NRGF and NAFE 40%; WOW, Tangential and all ACHF variants 10%; FNRGF, MGN and RHEF 20%; and Larson–Sekanina 75% with Gain 25%. Basic uses the six-layer starter below.

**Filter Statistics & Normalization** sits directly after **Background Gradient**, before **Radial Enhancement**. The group is hidden in Basic and retains its values. Standard shows **Filter normalization**; Expert also shows AEL support separation, lunar/bright statistical exclusions, lunar guard, bright-limb percentile and annulus radius. These exclusions control filter estimation/support; they do not replace the missing-data mask.

**Filter normalization** offers the original **Compatible** path and an optional **Revised (experimental)** path for ACHF, Tangential and continuous FNRGF. Revised reduces demonstrated ring/normalization artifacts and preserves the tested detail signs, while changing contrast. Recipes retain their saved choice; older recipes without the selector use Compatible. Per-filter Bounded or Source-relative mappings override the global policy for those layers. See [method, validation and limits](docs/revised-filter-normalization.md).

In Standard/Expert, Tangential offers **Contrast: Source-relative (experimental)** below Opacity. It restores outer visibility using a source-continuum/noise reference and bounded signed contrast; noise becomes more visible too. Existing recipes keep their prior mapping. See [method and validation](docs/tangential-source-relative.md).

AEL ACHF cards offer optional **Bounded signed contrast** and a Detail contrast slider below Opacity: up to 2× for ISO01 and 4× for ISO04/Angular. Weak detail and noise become more visible while strong detail is compressed more gradually. Standard/Expert retain the original default mappings; Basic starts ISO04/Angular at Bounded contrast 3. See [validation and preview limits](docs/achf-bounded-contrast.md).

AEL edge-aware WOW also offers **Noise reduction** (0–5, default 0; Basic starter 3). Start at 1 and compare native detail: stronger suppression reduces sky grain but can remove faint corona. This control is available in Basic mode; other WOW backends retain their existing denoise thresholds. See [method and validation](docs/wow-noise-reduction.md).

On the first direct load in Standard or Expert, FNRGF, MGN, AEL guided WOW, ACHF ISO 04 and ACHF Angular start enabled. Loading another image directly keeps your filter choices. Opening a settings JSON restores its saved choices. See the [complete defaults table](docs/layer-composition.md#layer-order-and-initial-controls).

### Basic starting preset

On the first direct image load, Basic enables these six layers. Here they are in blend order, from bottom to top.

| Layer | Starting settings | Opacity |
| --- | --- | ---: |
| NRGF | AEL 1.6.1 multi-anchor chain, median/MAD | 40% |
| ACHF ISO 04 | AEL 1.6.1 Unbiased edges, Bounded signed contrast 3 | 10% |
| ACHF Angular | Bounded signed, Detail contrast 3 | 10% |
| WOW | AEL guided edge-aware, eight scales, Noise reduction 3 | 10% |
| NAFE | AEL original, automatic sigma, window 129 | 40% |
| Tangential | Source-relative, gain 1, angular sigma 3° | 10% |

Experimental AEL support separation is enabled. FNRGF and MGN remain available but off. RHEF, ISO01, adaptive ACHF and Larson–Sekanina are excluded in Basic. Basic retains simple opacity controls plus the available NAFE method, WOW noise reduction and bounded ACHF contrast controls; use Standard/Expert for further numerical adjustments.

The starter applies once after first-image initialization. Later direct loads preserve filter edits; changing control levels does not reapply it. Saved recipes restore their own settings, with omitted filters disabled. Disk geometry is detected for each image; Full-resolution preview remains a separate viewing choice.

**Don’t defend a setting just because it shipped.** The original visual review used one master and accepted some sky noise and a visible limb ring. The radial and edge algorithms have since changed. Judge the result on your image.

If WOW reports too few samples, each scale needs 64 fully supported pixels for noise reduction. Reduce the number of scales in Expert or set **Noise reduction** to 0. A 550 × 417 reduction of our test image triggered this error. The 2750 × 2084 source exported with the Basic settings unchanged.

### Dark Structure Enhancement (DSE)

In **Standard** or **Expert**, **Appearance → Dark structures (DSE)** selectively darkens features below a B3-wavelet-smoothed background. The amount starts at **0**. Set it above zero to reveal **DSE layers** and **DSE iterations**. Their values are retained when hidden. All DSE controls are hidden in Basic. More layers include broader structures, and more iterations repeat darkening with the same mask. Layer scale uses native pixels, with approximate scale adaptation in fast preview.

DSE runs after colour appearance and before edge antialiasing and the separate original-prominence layer. Missing samples are excluded from smoothing. It affects preview and presented TIFF/JPEG exports; Photoshop export includes a **Dark structures (DSE)** Normal snapshot layer that can be hidden to reveal the underlying composition. View Original bypasses DSE. Review native-resolution dark edges and noise before exporting: this is a visual enhancement, not a photometric measurement.

The implementation is inspired by **DarkStructureEnhance v1.1 (2009)** for PixInsight: original algorithm by **Carlos Sonnenstein (PTeam)**, JavaScript/PixInsight implementation by **Oriol Lehmkuhl (PTeam)**. The Python implementation in [`core/dark_structure.py`](core/dark_structure.py) approximates the multiscale-mask and masked-midtones approach; its mask cleanup does not reproduce PixInsight's deringing and recursive noise reduction, and numerical parity is not claimed.

### Editing and saved settings

**Reset Filter Settings**, to the right of the Controls selector, asks for confirmation before restoring the selected mode's filter defaults, including hidden parameters, opacity, active filters and statistical settings. It recalculates image-dependent defaults using the current image and disk radius. Geometry, background correction, Appearance (including DSE) and export settings remain unchanged. Save custom settings first if you want to keep them.

Settings JSON version 5 records the independent geometries and filter controls. Earlier JSON versions are rejected.

**New projects and resets use AEL 1.6.1 multi-anchor NRGF and Unbiased edges for ACHF ISO 01 and ISO 04.** To compare the algorithms, open Expert and change one selector at a time.

| NRGF · Multi-anchor | ACHF ISO 04 · Unbiased |
| --- | --- |
| ![Expert NRGF panel with Median / MAD and the AEL 1.6.1 multi-anchor chain selected](docs/images/nrgf-multi-anchor.png) | ![Expert ACHF ISO 04 panel with Bounded signed contrast at 3 and AEL 1.6.1 Unbiased edges](docs/images/achf-unbiased.png) |

**Expect a CPU cost.** On one 2750 × 2084 eclipse image under concurrent load on an Apple silicon Mac, NRGF took about 2.5 seconds, ISO 04 about 25 seconds and ISO 01 about 100 seconds. ISO 01 starts off. If you need quicker edits, try Classic edges and check the limb again. [Measurements and test conditions](docs/ael-parity-1.6.1.md)

**Auto Calculate** waits 650 ms after numerical edits. Turn it off to edit several parameters, then use the manual calculation button. Disabling and re-enabling an unchanged filter reuses its cached layer. Native verification layers are reused for export while the source and filter settings match. Independent filters run in parallel within CPU and memory limits.

The numeric fields are editable. Double-click a slider to restore its default. The mouse wheel scrolls the panel without changing values. Hover for an English tooltip; **Controls** near the top selects Basic, Standard or Expert. The app opens in Basic mode. Basic offers NRGF, NAFE, FNRGF, MGN, AEL edge-aware WOW, Tangential, ACHF ISO 04 and ACHF Angular with opacity controls. It disables other filters while retaining numeric settings; returning to Standard or Expert does not enable them again. Standard offers all filters with common controls; Expert reveals all parameters.

### Challenge a suspicious feature

1. **Can you see it at 100%?** Wait for native processing. If the feature appears only in Fit or 50%, check what resampling did to the noise and fine detail.
2. **Which layer put it there?** Save a JSON, then turn off one active layer at a time. Keep exposure fixed. If a band appears only with one layer, inspect that layer’s mask and settings before calling it solar structure.
3. **Does it follow the geometry?** For a suspicious arc, move the reference center a few pixels and recalculate. An arc that moves with the fitted circle deserves skepticism. Restore the saved geometry afterward.
4. **Can you reproduce it independently?** Check another exposure or a separately processed stack when available. Running two filters on the same pixels gives you two views of the same evidence.

### Before and after

| View Original | Six filters and color grade |
| --- | --- |
| <img src="docs/images/before.png" alt="The working input with a bright halo around the lunar disk" width="400" height="400"> | <img src="docs/images/after.png" alt="The same view with radial streamers and fine detail visible against a blue sky" width="400" height="400"> |

*Same native-resolution crop, same 0 EV exposure and same Asinh presentation. View Original bypasses both the filters and the neutral color grade. The separate prominence layer and disk overlay are off in both views.*

## Filters and blending

Every filter reads the same working mono input, including any background correction. **Blend order matters.** A layer that finishes first on the CPU gets no special priority. The application composites active layers from bottom to top in this order, starting over the presentation base.

| Layer | Blend mode | Main use |
| --- | --- | --- |
| NRGF | Multiply | Normalize radial brightness and spread. Multi-anchor uses every complete ring and interpolates corrections across gaps. |
| FNRGF | Multiply | Fourier radial normalization; check radial bounds, angular order and reference geometry. |
| RHEF | Overlay | Radial histogram equalization; compatible or continuous mode, with Upsilon redistribution. |
| MGN | Overlay | Local contrast at six Gaussian scales plus a global gamma component. |
| ACHF | Overlay | Active variants blend in order from Adaptive to ISO 01, ISO 04 and Angular. The two ISO variants default to Unbiased edges. |
| WOW | Overlay | Wavelet contrast with optional noise suppression and edge-aware processing. |
| NAFE (AEL) | Overlay | Noise-adaptive fuzzy equalization of linear HDR; AEL original or optional limb-aware experimental response. Enabled in the Basic starter; disabled in Standard/Expert first-load defaults. Expert exposes noise/window controls. |
| Tangential Detail | Overlay | Angular-blur residuals around the reference center. |
| Larson–Sekanina | Linear Light | Signed rotational detail; radial increment fixed at zero. |

MGN uses six Gaussian scales of **1.25, 2.5, 5, 10, 20 and 40 original-image pixels**. Each weight starts at 1, with gamma 3.2, k 0.7, h 0.7 and truncation 3. A preview scale below 0.5 target pixels contributes zero but still counts in the divisor. With one of six equally weighted bands skipped, the local component is 5/6 as strong as it would be if you removed that band. [Numerical checks](docs/cpu-delivery-d.md)

ACHF cards independently enable any combination of variants. Each retains its own settings and opacity. All active ACHF variants are automatically included in layer export; inactive ones are omitted. Angular's default angular sigma is a parameter, not part of its name.

Filter opacity sliders use a 1.5 power curve for finer adjustment at low opacity: halfway along the track gives about 35%. Displayed, typed and saved values remain actual percentages; keyboard arrows adjust by one percentage point.

Each filter has its own **Opacity**; there is no global Reveal slider. Increase enhancement cautiously: more contrast can reveal noise and processing artifacts as well as structure.

Current guides: [technical documentation index](docs/README.md), [layer composition and cache](docs/layer-composition.md), [continuous RHEF](docs/rhef-continuous.md), [Larson–Sekanina](docs/larson-sekanina.md), [AEL ACHF](docs/achf-ael.md), [AEL NAFE](docs/nafe-ael.md), and [validation evidence and limits](docs/validation.md). Historical CPU measurements are indexed separately.

## Presentation

**Appearance** starts with Exposure and Neutral color grade, followed by Dark structures (DSE) where available and the original-prominence controls. The prominence preview selector sits below its adjustments. **Preview PSB presentation** and its scale readout are together at the bottom of Appearance, above Export.

**Preview PSB presentation** starts enabled and works even when layer export is off. The presentation uses per-channel Asinh strength 10 and a shared 0.9 highlight shoulder, following AEL 1.3.3. EIP sets the automatic scale from the 99.5th percentile of positive samples outside 1.2 reference disk radii at native resolution. For RGB, this step weights the channels as `0.25 R + 0.50 G + 0.25 B`. The filter input uses different weights, listed under [Input, color and limitations](#input-color-and-limitations).

**Exposure (EV)** adjusts the presentation from −6 to +6 stops. Double-click the slider to restore 0 EV. The value is saved in JSON and affects presented TIFF/JPEG and layer export. Switch presentation off to inspect the un-stretched working composition in the viewport; exports remain presented. Native verification is authoritative; reduced preview is approximate.

**Neutral color grade** is on by default for RGB images in **Appearance**. The grade uses saved samples from **Preparation → Background Gradient** and generates a grid if none are saved. If the regular grid cannot support a fit, it retries at 25 samples per row using the same exclusion radius and preserves the saved points and grid setting. It uses sky patches and the inner corona to establish separate neutral color references. The grade covers all observed pixels with positive luminance, including recovered light inside the solar reference circle. The original prominence layer is applied afterward. Center **Corona temperature** and **Sky temperature** for neutral. Move Corona temperature toward cool or warm, and Sky temperature toward blue or sunset gold. **Sky level** adjusts the estimated sky from 60% to 140%, with 100% as the baseline. Turn the grade off to use the working image’s color in the selected presentation. Native preview and export use the same presentation operation. PSB export includes separate editable Sky grade and Corona grade layers. Recipes save the mode and slider settings.

### Correct limb fringes and coronal color

Open **Appearance → Neutral color grade** with **Input type** set to **Linear** for an unstretched RGB source. Both corrections start off. They affect the color grade in preview and export. The filter inputs, missing pixels, float32 working sources and separate original prominence layer stay unchanged.

| What you see | First check |
| --- | --- |
| A narrow blue or yellow edge along the Moon | Check the lunar boundary, then try **RGB channel alignment**. |
| A blue upper corona and yellow lower corona, or another broad color difference | Review sky samples, then try **Atmospheric color gradient**. |
| A bright or dark ring visible even with the grade off | Check the solar center, lunar boundary and individual filter layers. |
| Uneven sky brightness well outside the corona | Review [background equalization](#sky-samples-and-background-equalization). |

#### Align red and blue to green

1. Enable **Full-resolution preview** and inspect the limb at **100%**. Save any manual offsets you want to keep.
2. Enable **RGB channel alignment** and click **Estimate from image**. A successful estimate replaces all four offsets. Run it again after changing the lunar boundary. EIP saves the values in the project.
3. Compare opposite sides of the limb. Fine-tune the offsets in native pixels from −5 to +5 in 0.01 px steps. Positive X moves right and positive Y moves down. For example, entering `0.25` for **Red X** moves red a quarter pixel right. Enter `0` to remove that shift.

The estimator samples detail in the original RGB 7–25 native pixels outside the selected ellipse or circle. For an observed contour it uses the fitted ellipse. It skips missing patches and accounts for broad color trends. It keeps existing values if coverage or texture is insufficient, the fit is poor, alternating sectors disagree by more than 0.3 px, or any component exceeds 2 px.

A single shift per channel can leave residual fringes when alignment varies across the frame. Where interpolation would cross missing data, EIP keeps the original channel value. No shift can restore detail lost during stacking.

#### Reduce a directional color cast

1. Check the yellow solar center and radius, then review **Preparation → Background Gradient** sky samples.
2. Enable **Atmospheric color gradient**. Choose **Axis** along the direction of color change. Use 0° for top to bottom or ±90° for left to right. Positive angles tilt the lower end to the right. EIP estimates the sign of the cast.
3. Start with low **Strength** and increase it while comparing opposite sides of the corona. At 0% the correction is off. At 100% EIP applies the full estimate within its correction limits.

EIP fits red/green and blue/green trends in the sky-subtracted corona between 1.15 and 1.65 solar radii. The correction fades from 2 to 3 solar radii. A directional trend alone cannot identify its physical cause. Reduce Strength if genuine color differences start to disappear.

**Check each result independently.** Toggle one correction at a time with the same exposure and zoom. **View Original** bypasses the entire grade and several other layers. When either correction pushes highlights beyond the display range, EIP reduces saturation to preserve brightness. Check bright regions in the exported TIFF as well as the JPEG.

### Color layers and original prominences

The PSB contains a hidden **Scaled input preview (16-bit)**, storing the working RGB (including enabled background correction) or mono input divided by its recorded storage scale. Negative values clip in this 16-bit reference; floating working-source and validity files preserve numerical mono input information. This quantized preview is not a recoverable linear master. Use the companion float32 working sources and validity for numerical data. See [presentation and export details](docs/psb-export.md).

**Original prominences and chromosphere** optionally creates a dark image from the originally loaded RGB, before background extraction, filters or color grading. Its independent **Prominences (EV)** exposure runs from 0 to +5 in Basic and Standard modes and −3 to +5 in Expert mode (new-session default 0), relative to the original red limb highlights. Negative values in older recipes remain active, with a notice in Basic or Standard mode until you edit them. Expert **Prominence contrast** runs from 0.5 to 2.0 (default 1.0), adjusting the separate soft highlight curve without changing the mask. Preview the image on black or its mask with the selector below it. In composition view it appears whether PSB presentation is on or off; presented TIFF/JPEG include the selected prominence layer.

![A red prominence on the left lunar limb at 200% zoom beside the Expert prominence controls](docs/images/prominence-support.png)

*At 200% zoom, the PSB preview shows a red prominence on the left lunar limb. Overall exposure is 0 EV. The prominence layer uses +5 EV, contrast 1.85, saturation 38% and edge softness 13.2 px.*

The automatic mask selects red excess with soft transitions and an outer fade from 1.3 to 1.5 lunar radii. Its colour score discounts yellow/orange continuum so a warm corona does not become a dark ring when the low-exposure layer is blended. It does not exclude the lunar disk geometrically: observed pixels inside the fitted circle remain available, and original dark lunar signal stays faint. Review it for noise, colour casts and correct geometry; this is an editable presentation selection, not a physical separation of emissions. Monochrome input cannot supply original red prominences. Saturated colour or pixels already removed from the loaded HDR cannot be recovered by lowering exposure.

**Prominence edge softness (px)** adjusts the inward mask feather from 0–20 native image pixels (default 3). Increase it to soften the blend boundary; 0 disables feathering. Large values can make prominences appear fainter, and local feature thickness limits the effective width. It preserves image detail and protects thin chromosphere features without expanding the selection. Use **Preview prominence mask** to inspect it. Preview and exports use the same mask.

## Settings and export

**Save Settings Only** writes the current controls and source-image reference to a JSON without calculating filters or writing images. **Open Image / Settings** reloads that JSON and restores the original image and adjustments. Relative and absolute source paths are stored, so the image and JSON can move together while preserving their folder layout. Forward-slash paths and older Windows backslash paths are supported. If neither saved path resolves, **Locate original image** lets you select the relocated original. Cancelling leaves the current image and adjustments unchanged. Choose the original image or an identical copy, not its rendered export; pixels and caches are not embedded. Loading does not rewrite the JSON. Use **Save Settings Only** or a new export to record the new source location. Only version 5 settings files are supported.

For image export, choose a TIFF destination. The application writes:

- `<name>.tif` (or `.tiff`): full-resolution RGB16 composition using the PSB presentation and exposure. This is an enhanced composition, not a photometric linear master.
- `<name>_preview.jpg`: the same presented composition at 8-bit JPEG precision with full-resolution color (4:4:4) to reduce color bleeding along the limb.
- `<name>.json`: reloadable processing settings.
- `<name>_sources/`: float32 working mono/RGB in source units, validity mask and preprocessing receipt. No presentation curve, normalization or display ICC is applied.
- Optionally, `<name>_PS_layers.psb`, or a TIFF layer directory with `Load_layers_Photoshop.jsx`, reference composite and recipe.
- With prominences enabled, `<name>_prominences/PROMINENCES.tif` (RGB16 on black) and `PROMINENCES_MASK.tif` (16-bit). Photoshop export also includes an unmasked original-colour layer with an editable mask, above the corona and its color grade.

The default Photoshop format is **PSB, 16-bit layers**. Open it directly in Photoshop; layer names, modes, opacities and transparency are retained. The bottom **00_BACKGROUND_Black** layer fills missing regions visually; hide it to reveal transparency. Original layer masks remain intact. The TIFF alternative includes a Photoshop import script.

![Diagram of a 14-layer RGB16 PSB with its composite, six enhancement filters, blend modes, opacities and hidden input preview](docs/images/Photoshop_Layers.png)

*This diagram shows the composite and layer records from an actual PSB export. Read the stack from the bottom up. The six highlighted filter layers sit between the display base and RGB color. Layer names are shortened and opacities rounded.*

The progress bar counts stages. A slow filter or PSB verification can hold it at one percentage for a while. Check **Log** for recent status messages and the terminal for timings. You can cancel until publication begins. If a requested companion already exists, the GUI chooses a free stem such as `eclipse_2` for the whole bundle. It refuses to overwrite the loaded source.

**Don’t promise a pixel-perfect Photoshop recomposition.** The app checks the PSB before publication and stores a composite matching the presented TIFF. Photoshop can produce a different result when it blends the layers again. In a 16-bit Linear Light test at full opacity, midgray 32768 left Photoshop’s control ramp unchanged. The CPU renderer added one code at every level below white. [Ramp test](docs/cpu-delivery-d.md) · [PSB validation](docs/psb-export.md)

## Input, color and limitations

- RGB is retained for color presentation; filters use float32 luminance (`0.299 R + 0.587 G + 0.114 B`). Nonfinite values and zero-alpha pixels are missing data. Not all source metadata is preserved.
- Lunar/statistical exclusions differ from missing-data masks. Verify the center, radius and bright-limb exclusions before trusting radial enhancement.
- **Prominence saturation (%)** softens intense reds; default 65%, with 100% preserving source saturation. Use Prominences (EV) to reduce brightness independently. The mask is unchanged.
- PSB and final display images use a black backdrop. Filter layers retain transparency. Display products are not linear masters or scientific brightness measurements.
- Fast preview and native processing can differ because resampling changes noise and local statistics. Full-resolution verification is authoritative; it does not establish astrophysical reality or eliminate filter artifacts.

## Development

The macOS offscreen Qt run on 15 December 2026 passed **629 tests**. A separate linear RGB FITS check confirmed that the 5414 × 2903 RGB16 TIFF matched the native presented preview pixel for pixel and that the saved project restored the estimated offsets. The [Windows 11 report](docs/windows-validation-20261102.md) covers an earlier build.

Run the suite from the repository root in an environment with `requirements.txt` installed.

```bash
python -m unittest discover -s tests -v
```

`main.py` initializes CPU threading before NumPy imports. Numerical filters live in `core/`, Qt controls in `gui/`, synthetic checks and fixtures in `tests/`, and [current technical guides and historical reports](docs/README.md) in `docs/`. Run `scripts/validate_real_image.py --help` for the real-data validation utility. Test fixtures and third-party license notices must remain in the repository. Build outputs, caches and local astronomical data are ignored.

## Algorithm credits, scientific references and acknowledgments

Eclipse Image Processor is developed by Francisco Bitto. Its enhancement tools build on the scientific work and software projects credited below. Credit for an algorithm belongs to its original authors; the application adds its own interface, parameter handling, masking, blending and export workflow. Please cite the relevant methods as well as this application when publishing processed images. Copied/adapted third-party code retains its original authorship; see [third-party attributions](ATTRIBUTIONS.md).

**What actually matched AEL?** With identical masks, geometry, scales and display settings, multi-anchor NRGF and Unbiased ISO 01 and ISO 04 matched [AEL 1.6.1](https://github.com/PeterWar/Agentic-Eclipse-Library/tree/13d946a4) pixel for pixel on one native eclipse TIFF. The Basic starter uses Bounded signed contrast for ISO 04. To compare AEL’s ring display, select Compatible normalization and Follow filter normalization. The application’s masks, display choices and layer stack can change the final image. [Reproducible comparison](docs/ael-parity-1.6.1.md) · [Earlier 1.4.1 checks](docs/p0-p1-acceptance-20261102.md)

**AEL credit** goes to Pere Guerra Serra (2026), *Agentic Eclipse Library*. The application includes copied and adapted MIT-licensed code from versions 1.3.3 through 1.6.1. See [component origins and local changes](ATTRIBUTIONS.md).

### Software and implementation sources

| Project / authors | Contribution to this application |
| --- | --- |
| [sunkit-image](https://github.com/sunpy/sunkit-image), the SunPy community and contributors | Numerical implementation reference for MGN, FNRGF, RHEF and Upsilon, including the 0.7.0 numerical reference for MGN. The array implementations here follow the documented conventions with application-specific masks, mappings and layer encoding. SunPy and sunkit-image are reference projects, not application runtime dependencies. See their [documentation](https://docs.sunpy.org/projects/sunkit-image/en/stable/) and [license](https://github.com/sunpy/sunkit-image/blob/main/LICENSE). |
| [watroo / wavelets](https://github.com/frederic-auchere/wavelets), Frédéric Auchère and contributors | Direct runtime backend for standard and bilateral WOW, B3-spline à trous decomposition and wavelet noise tools; pinned to `watroo==0.0.4`. The explicit-mask path is an application-specific normalized-starlet variant, not an identical implementation. See the upstream [MIT license](https://github.com/frederic-auchere/wavelets/blob/master/LICENSE.rst). |
| [tse-tools / eclipsetools](https://github.com/naavis/eclipsetools), Samuli Vuorinen (`naavis`) | The export API’s [gain-only RGB helper](core/colour.py) derives its P1/P99 span estimates from `color_calibrate` at [revision `14ae3f7`](https://github.com/naavis/eclipsetools/blob/14ae3f7d823d0ac66688a32bf27d0c4b9b8a0391/src/eclipsetools/commands/utils.py), adding explicit nonfinite-data handling and application integration. The helper omits upstream background subtraction and pedestal shifts. The GUI’s **Neutral color grade** uses a separate sky and inner-corona sampling method. Copyright © 2025 Samuli Vuorinen; the [MIT notice is retained locally](docs/third-party/eclipsetools-MIT.txt). The upstream package is not required at runtime. |
| [Agentic Eclipse Library (AEL)](https://github.com/PeterWar/Agentic-Eclipse-Library), **Pere Guerra Serra** (`PeterWar` / Peter War) | **Source code copied and adapted from AEL 1.3.3** for ACHF **ISO 01, ISO 04 and Angular** in `core/ael_achf.py`: radial log-profile fitting, Gaussian/support routines, angular/polar processing and MAD/tanh layer encoding. NAFE (`core/ael_nafe.py`) copies and adapts the AEL 1.4.2 operator and residual-noise estimator. AEL 1.6.1 supplies the multi-anchor NRGF correction in `core/nrgf.py` and the chained radial fit and quadratic edge means in `core/ael_achf.py` and `core/ael_edges.py`. Guided edge-aware WOW in `core/ael_wow.py` was verified against AEL 1.4.1. Global continuous RHEF (`core/radial_continuous.py`) adapts AEL 1.4.1 reference arithmetic. Its numerical API retains the independent float64 path. The presentation tone curve (`core/presentation.py`) follows 1.3.3. The production PSB writer in `core/psb_export.py` copies and adapts AEL’s low-level 16-bit document/layer routines. The research probe directly imports the installed AEL writer. Copyright © 2026 Pere Guerra Serra, MIT; [full attribution](ATTRIBUTIONS.md) and [retained license](docs/third-party/AEL-MIT.txt). Earlier research on continuous RHEF used AEL 1.3.2 as a reference; see [historical comparison](docs/ael-filter-review.md). The adapted ACHF and PSB code is bundled; the upstream package is not required for the application, but is required by the opt-in PSB probe. |
| [EclipseForgeHDR](https://github.com/naugustin77/EclipseForgeHDR), `naugustin77` and contributors | Source-available research reference, reviewed at [revision `8d68626`](https://github.com/naugustin77/EclipseForgeHDR/tree/8d68626077bff056c8b8773a210b0226325b8699). Comparative reference for support-aware radial models and native-layer preview architecture. The new continuous FNRGF and verification workflow are independently implemented; no upstream source is bundled. See the [research notes](docs/external-filter-ideas-20261019.md) and [implementation checks](docs/filter-controls-20261019.md). |
| [Eclipse_HDR](https://github.com/LaurentVoillot/Eclipse_HDR), Laurent Voillot | Reviewed at [revision `1d5b9b1`](https://github.com/LaurentVoillot/Eclipse_HDR/tree/1d5b9b10ce0320ad7a331fab65763d50fd3827c0). Comparative reference for radial-model continuity, tangential angular detail, processing masks and optional RHEF noise confidence. The application implements these ideas independently and does not bundle the upstream GPL scripts; see the [research notes](docs/external-filter-ideas-20261019.md). |

### Scientific methods

| Method | Original scientific reference and relationship to this application |
| --- | --- |
| FNRGF | **Hana Druckmüllerová, Huw Morgan and Shadia Rifai Habbal (2011)**, *Enhancing Coronal Structures with the Fourier Normalizing-radial-graded Filter*, The Astrophysical Journal **737**, 88. [DOI: 10.1088/0004-637X/737/2/88](https://doi.org/10.1088/0004-637X/737/2/88). Fourier radial normalization; numerical conventions also informed by [sunkit-image FNRGF](https://docs.sunpy.org/projects/sunkit-image/en/stable/api/sunkit_image.radial.fnrgf.html), which also cites Hana Druckmüllerová’s doctoral thesis, [*Application of Adaptive Filters in Processing of Solar Corona Images*](https://www.vut.cz/studenti/zav-prace?zp_id=69016). |
| NAFE | **Miloslav Druckmüller (2013)**, [*A Noise Adaptive Fuzzy Equalization Method for Processing Solar Extreme Ultraviolet Images*](https://doi.org/10.1088/0067-0049/207/2/25), The Astrophysical Journal Supplement Series **207**, 25. Equations 11–14 describe the method. [The bundled implementation](core/ael_nafe.py) adapts Pere Guerra Serra’s AEL 1.4.2 operator and noise estimator. The limb-aware response is an Eclipse Image Processor extension. |
| MGN | **Huw Morgan and Miloslav Druckmüller (2014)**, *Multi-scale Gaussian normalization for solar image processing*, Solar Physics **289**, 2945–2955. [DOI: 10.1007/s11207-014-0523-9](https://doi.org/10.1007/s11207-014-0523-9); [author preprint](https://arxiv.org/abs/1403.6613). Scientific basis of the multiscale Gaussian normalization core. |
| WOW | **Frédéric Auchère, Elie Soubrié, Gabriel Pelouze and Éric Buchlin (2023)**, *Image enhancement with wavelet-optimized whitening*, Astronomy & Astrophysics **670**, A66. [DOI: 10.1051/0004-6361/202245345](https://doi.org/10.1051/0004-6361/202245345); [open-access paper](https://www.aanda.org/articles/aa/full_html/2023/02/aa45345-22/aa45345-22.html); [author preprint](https://arxiv.org/abs/2212.10134). Scientific basis of standard/bilateral whitening and significance-based denoising supplied by watroo. |
| RHEF and Upsilon | **Chris R. Gilly and Steven R. Cranmer (2025)**, *Visualization of High Dynamic Range Solar Imagery and the Radial Histogram Equalizing Filter*, Solar Physics **300**, 174. [DOI: 10.1007/s11207-025-02578-x](https://doi.org/10.1007/s11207-025-02578-x); [author preprint](https://arxiv.org/abs/2511.02798). Credit for radial histogram equalization and the Upsilon redistribution function. The compatible mode follows sunkit-image's ranking/branch conventions; the continuous mode uses interpolation adapted from AEL 1.4.1 for reference precision. |
| Larson–Sekanina | **S. M. Larson and Z. Sekanina (1984)**, *Coma morphology and dust-emission pattern of periodic Comet Halley. I. High-resolution images taken at Mount Wilson in 1910*, The Astronomical Journal **89**, 571–578. [DOI: 10.1086/113551](https://doi.org/10.1086/113551); [original paper via NASA ADS](https://articles.adsabs.harvard.edu/pdf/1984AJ.....89..571L). Credit for the radial/rotational shift-difference method. This application implements a symmetric signed-difference operator for solar-corona enhancement, with its own sampling, support masks, gain control and Photoshop layer encoding; it does not reproduce PixInsight-specific extensions. |
| ACHF / adaptive circular high-pass | **Miloslav Druckmüller, Vojtech Rušin and Milan Minarovjech (2006)**, *A new numerical method of total solar eclipse photography processing*, Contributions of the Astronomical Observatory Skalnaté Pleso **36**, 131–148. [Original paper](https://www.astro.sk/caosp/Eedition/FullTexts/vol36no3/pp131-148.pdf), §4.2, equation (7). The adaptive variant independently implements variable-kernel principles with its own symmetric acceptance, gain and background parameters; it does not reproduce Corona 3.0. The separate AEL ISO 01, ISO 04 and Angular variants contain code copied and adapted from Pere Guerra Serra’s AEL implementation, as credited above. |
| NRGF | **Huw Morgan, Shadia Rifai Habbal and Richard Woo (2006)**, *The Depiction of Coronal Structure in White Light Images*, Solar Physics **236**, 263–272. [DOI: 10.1007/s11207-006-0113-6](https://doi.org/10.1007/s11207-006-0113-6); [author preprint](https://arxiv.org/abs/astro-ph/0602174). Foundational radial-normalization reference used in the research review; the application exposes NRGF as an independent Multiply layer. |

### Other processing and presentation credits

- **Gaussian filtering, histogram ranking, Asinh presentation** are established image-processing techniques. Their application-specific composition and controls are implemented here using NumPy and SciPy; no single new scientific authorship is claimed for these standard operations.
- **Dark Structure Enhancement (DSE):** inspired by PixInsight's *DarkStructureEnhance v1.1*, copyright © 2009 **Carlos Sonnenstein and Oriol Lehmkuhl (PTeam)**. Credit to Sonnenstein for the original algorithm and Lehmkuhl for the JavaScript/PixInsight implementation. This application's Python approximation uses B3 multiscale mask extraction and masked midtones darkening, with different support handling and simplified mask cleanup. The original script is GPLv3; it is not bundled with this application.
- **Tangential Detail:** credit to Laurent Voillot’s Eclipse_HDR for the angular-blur residual approach studied during implementation; the support normalization, periodic sampling, threshold and radial blend here are independently implemented.
- **Color/Overlay compositing:** the reference layer reconstruction uses the nonseparable `SetLum` / `ClipColor` and Overlay blending conventions documented in [W3C Compositing and Blending Level 1](https://www.w3.org/TR/compositing-1/). The Photoshop JSX applies native blend modes; Adobe Photoshop is a separate product.

### Supporting open-source libraries

Thanks to the maintainers and contributors of [Python](https://github.com/python/cpython), [Qt / PySide6](https://code.qt.io/cgit/pyside/pyside-setup.git/), [NumPy](https://github.com/numpy/numpy), [SciPy](https://github.com/scipy/scipy), [OpenCV](https://github.com/opencv/opencv), [Pillow](https://github.com/python-pillow/Pillow), [Astropy](https://github.com/astropy/astropy), [xisf](https://pypi.org/project/xisf/), [tifffile](https://github.com/cgohlke/tifffile) and [psd-tools](https://github.com/psd-tools/psd-tools) (PSB structures and verification, MIT). Their roles are summarized under Install and launch. The optional camera-noise development script also uses [rawpy](https://github.com/letmaik/rawpy).

Each upstream project retains its own copyright and license. Scientific citations and acknowledgments supplement those notices; this repository's MIT license does not relicense its dependencies. Reference comparisons and independent adaptations do not imply endorsement or identical numerical output.

## Support, citation and license

Report reproducible problems through [GitHub Issues](https://github.com/fbitto/Eclipse-Image-Processor/issues), including Python and dependency versions, operating system, filter settings and terminal errors.

When citing the software, identify Francisco Bitto, *Eclipse Image Processor*, **v0.7.2** (or the exact release/commit used) and the repository URL. Include the relevant scientific-method citations above for the filters used.

Licensed under the [MIT License](LICENSE).
