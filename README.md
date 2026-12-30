# Eclipse Image Processor

**Francisco Bitto** · [**Release v0.7.5**](https://github.com/fbitto/Eclipse-Image-Processor/releases/tag/v0.7.5) · [Documentation](docs/README.md) · [MIT license](LICENSE)

Eclipse Image Processor (EIP) brings out faint streamers and fine structure in photographs of the solar corona. Start with a stacked image, blend independent filter layers and export a 16-bit TIFF or an editable PSB for Photoshop or Affinity.

| Download v0.7.5 | Get started |
| --- | --- |
| [**macOS · Apple Silicon**](https://github.com/fbitto/Eclipse-Image-Processor/releases/download/v0.7.5/Eclipse-Image-Processor-0.7.5-macOS-arm64.dmg) | Open the DMG and drag the app into Applications. The app has an ad-hoc signature and no Apple notarization. |
| [**Windows · x64**](https://github.com/fbitto/Eclipse-Image-Processor/releases/download/v0.7.5/Eclipse_Image_Processor.exe) | Run the standalone EXE. It is unsigned and unpacks its dependencies at startup. |

[Run EIP](#run-from-a-terminal) · [First image](#process-an-image) · [Cropping](#choose-what-to-crop) · [Export](#settings-and-export) · [Troubleshooting](#troubleshooting) · [Papers](#scientific-papers) · [Credits](#software-credits)

| View Original | Six Basic layers and a neutral color grade |
| :---: | :---: |
| [![Prepared eclipse image with a bright halo around the Moon](docs/images/0.7.4/original.png)](docs/images/0.7.4/original.png) | [![Same frame showing fine rays, long diagonal streamers and a pink prominence on the left limb](docs/images/0.7.4/processed.png)](docs/images/0.7.4/processed.png) |

*Two Fit previews of the same 4,000 × 2,800 pixel area of a CoronaHDR FITS master at +0.70 EV. Follow the long streamer toward the upper left. Open either image for a larger view.*

**[New in v0.7.5](docs/release-notes-0.7.5.md)** · Vary a filter’s strength with distance from the Sun, compare two edits, recover an interrupted session and estimate memory and disk space before exporting. Large editable PSBs can use temporary files when RAM is tight.

## Run from a terminal

With Git and [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, run these commands on Windows, macOS or Linux.

```bash
git clone https://github.com/fbitto/Eclipse-Image-Processor.git
cd Eclipse-Image-Processor
uv run --python 3.14 main.py
```

If you already have the source, run just the last command from the project folder. On first launch, uv downloads Python and dependencies as needed.

[Platform-specific setup and standalone builds](docs/setup.md)

## Process an image

Start with a linear master to preserve faint detail and highlights. If you have bracketed exposures, combine them first with [CoronaHDR](https://github.com/fbitto/CoronaHDR) or [Agentic Eclipse Library](https://github.com/PeterWar/Agentic-Eclipse-Library). Keep the matching CoronaHDR `_settings.json` beside the image. You can [open the companion JSON directly](docs/settings.md#opening-a-coronahdr-master) when it identifies a single matching master.

1. Choose **Open Image / Settings** or drag in a single-page TIFF, FITS, XISF, PNG, JPEG or BMP. In **Prepare Image**, select a working area or choose **Use Full Image**. Set **Input type** to **Linear** or **Non-linear (stretched)** to match the source.
2. Enable **Disk overlay**. Check the yellow solar center and radius, then check the lunar boundary separately. A small centering error can produce a ring. [Geometry guide](docs/processing.md#solar-coordinates-and-the-lunar-boundary)
3. In **Basic**, switch one layer off with **Active** and turn it back on. Adjust **Opacity** to see how much it contributes. Each filter starts from the same prepared image.
4. Use **Fit** for quick edits. At **100%**, wait for native processing to finish and inspect the limb, streamers and sky. **View Original** bypasses the filters and grade. Source preparation and the selected presentation can still affect the comparison.

![Basic mode with a solar center marker, lunar boundary and the six active filter cards beside the corona](docs/images/0.7.4/geometry.png)

*The [Basic starter](docs/processing.md#basic-starting-preset) uses NRGF and NAFE at 40% opacity each. ACHF ISO 04, ACHF Angular, guided WOW and Tangential Detail each contribute at 10% opacity.*

**Standard** exposes all filters. **Expert** adds numerical settings. Save your project before switching back to Basic because it disables some filters. Hover for help with units, double-click a parameter slider to reset it, or type a value and press Enter.

<details>
<summary>Inside Expert mode · Reading the NAFE controls</summary>

![NAFE panel showing the AEL original method, 40% opacity, automatic noise sigma and a 129 × 129 native-pixel window](docs/images/0.7.4/nafe.png)

**Opacity** blends the finished layer. **Window** sets the neighborhood used to calculate it. With **Automatic noise sigma**, EIP estimates noise from the outer part of the image. Compare faint rays and sky grain at 100% before increasing opacity. [NAFE controls and units](docs/nafe-ael.md)

</details>

## Choose what to crop

| Prepare Image | Edit Source Crop |
| :---: | :---: |
| [![Grayscale source preview with a yellow 4,000 × 2,800 selection on the original 5,810 × 4,587 master](docs/images/0.7.4/prepare.png)](docs/images/0.7.4/prepare.png) | [![Revised filtered view with a yellow working rectangle around the dashed blue export frame](docs/images/0.7.4/revision.png)](docs/images/0.7.4/revision.png) |

**Source crop** defines the working image. Here, selecting 4,000 × 2,800 pixels from the 5,810 × 4,587 original reduces the pixel count by 58%. EIP keeps the decoded original in RAM, so total memory savings vary. **Preview brightness** helps you find the faint outer corona without changing the saved image.

**Edit Source Crop** keeps the filtered result in place while you drag. Pause for a new approximate preview. The yellow frame marks the proposed working area and the dashed blue frame marks the export crop. Choose **Restore Full Image** to start again from the entire original. [Source crop controls](docs/processing.md#source-crop)

**Crop for export** trims just the files you produce. If you move the working area so it no longer contains the export frame, EIP pauses the export crop and uses the whole working image. [Restore a paused crop](docs/settings.md#crop-and-sky-sample-coordinates)

![Export dialog for a 3,200 × 2,000 crop comparing full-image and crop-first assembly memory estimates](docs/images/0.7.4/choice.png)

For the same 3,200 × 2,000 output, the dialog offers two ways to process the 4,000 × 2,800 working image.

- **Process the full working image, then crop** preserves the full-frame rendering. Use it for matching details or a crop away from the Sun.
- **Crop first, then calculate filters** reduces the filter workspace. Include both disk centers and enough sky. Contrast, radial detail and edges can change.

The two memory figures in the screenshot cover assembly alone. Use **Estimate…** to compare both processing modes, including filter workspace and temporary disk space. For a large master, try **Crop first** and check the limb and sky at 100% before exporting. [Export crop options](docs/psb-export.md#crop-for-export)

## Presentation

Under **Appearance**, adjust **Exposure (EV)** and use **Neutral color grade** to tune the corona and sky independently. On linear RGB images, try **RGB channel alignment** for narrow colored fringes or **Atmospheric color gradient** for a broad color cast. Check each adjustment at 100%.

Keep **Preview PSB presentation** enabled to see the tone curve used for export. The float32 working sources preserve the data before this display adjustment.

[Filter and blend modes](docs/processing.md#filters-and-blending) · [Color corrections](docs/processing.md#correct-limb-fringes-and-coronal-color) · [Prominences](docs/processing.md#color-layers-and-original-prominences)

**Expert** also offers optional [NoiseXTerminator preprocessing and postprocessing](docs/noisexterminator.md). Both passes start off and require a separate local RC-Astro installation and license.

### Dark Structure Enhancement (DSE)

In Standard or Expert, increase **Dark structures (DSE)** gradually and check for noise along the limb and in the sky. [DSE controls and credits](docs/processing.md#dark-structure-enhancement-dse)

## Settings and export

Choose **Set A** before making changes and **Set B** afterward. Switch between **A** and **B** to compare the results. **Undo** and **Redo** keep up to 60 edits for the open image. Use [Presets](docs/processing.md#editing-and-saved-settings) to reuse filter settings on another master. After an interruption, look for [Recover…](docs/settings.md#automatic-recovery) on the next launch.

Use [**Radial opacity…**](docs/processing.md#radial-opacity) to adjust a layer near the limb without changing its strength across the entire corona. **Show mask** previews the curve. The PSB stores it as an editable layer mask.

![Radial opacity editor for ACHF ISO 04 with a control point near two solar radii](docs/images/radial-opacity.png)

**Save Settings Only** writes an [EIP version 5 project](docs/settings.md) with the source path, crop selections, sky samples and adjustments. Keep the original image and any matching CoronaHDR metadata. Reopen the project JSON with **Open Image / Settings**. Keep an earlier copy if you use v0.7.4, which rejects projects containing the new radial curves, even when bypassed.

Choose **Export Final Image** and select a TIFF destination. EIP writes a native-resolution 16-bit RGB TIFF, a JPEG preview, settings JSON and a `_sources/` folder with float32 working images and a validity mask. All image products use the selected output bounds.

For editable layers, leave **Also export editable layers** checked and choose a format.

| Format | How to open it |
| --- | --- |
| **PSB · Photoshop and Affinity (16-bit)** | Open the file ending in `_PS_layers.psb` directly in Photoshop or Affinity. This is the default. |
| **TIFF layers + Photoshop script** | Open the separate TIFFs individually or run `Load_layers_Photoshop.jsx` in Photoshop to assemble the stack. |

**Affinity 3.3.4 on macOS** opened a graded `_PS_layers.psb` directly with 18 layers and 13 editable masks. Expand a filter in **Layers** to edit its mask. Use **File → Save As** to keep an editable `.af` copy, or open the main TIFF for EIP’s exact flattened image. [Affinity compatibility tests](docs/validation.md#affinity-334-on-macos)

![Illustrated 16-bit Photoshop layer stack with enhancement layers highlighted and the exported composite beside it](docs/images/Photoshop_Layers.png)

*Photoshop example from a separate 2,750 × 2,084 export. Read from the bottom up. The six highlighted layers add detail above the display base. Color, edge treatment and prominences sit above them.*

When prominences are enabled, EIP also exports a separate image and mask. Photoshop can produce slight differences when it blends the layers again. [PSB export details](docs/psb-export.md)

## Troubleshooting

![Color-coded session log showing scheduler updates, memory samples, completed filter timings and preview status](docs/images/0.7.4/log.png)

*In this preview, NAFE took about 31 seconds, WOW 13 seconds and NRGF 8 seconds. Their work overlapped. Read the wall time to see how long the job took.*

- **Unexpected rings or fine detail** — Compare with the original at 100%, toggle one layer at a time and recheck the disk geometry. [How to check a feature](docs/processing.md#challenge-a-suspicious-feature)
- **Slow or failed export** — Open **Log** to see which filters are waiting, memory shortfalls, disk space and errors. Long jobs report resource usage every 15 seconds. [Read the memory figures](docs/processing.md#diagnosing-a-slow-or-failed-job) before deciding whether to crop.
- **Reporting a problem** — Use **Save Log…** before closing EIP. Review the log for local file paths, then include relevant lines and steps to reproduce in a [GitHub issue](https://github.com/fbitto/Eclipse-Image-Processor/issues).

## Algorithm credits, scientific references and acknowledgments

### Scientific papers

These papers describe the methods behind the controls. The [full bibliography](docs/credits.md#scientific-methods) explains how EIP and the Agentic Eclipse Library (AEL) adapt them. Enhancement changes local contrast and can amplify noise. Keep the linear master for brightness measurements.

| Method | What to look for | Original paper |
| --- | --- | --- |
| NRGF | Structure across a steep radial falloff in brightness | [Morgan, Habbal & Woo (2006)](https://doi.org/10.1007/s11207-006-0113-6) |
| FNRGF | Broad changes around the Sun modeled with Fourier terms | [Druckmüllerová, Morgan & Habbal (2011)](https://doi.org/10.1088/0004-637X/737/2/88) |
| RHEF and Upsilon | Contrast from pixel ranks within annuli and redistribution of tones | [Gilly & Cranmer (2025)](https://doi.org/10.1007/s11207-025-02578-x) |
| NAFE | Local detail with a noise-dependent response | [Druckmüller (2013)](https://doi.org/10.1088/0067-0049/207/2/25) |
| MGN | Fine rays and large-scale structure at several Gaussian scales | [Morgan & Druckmüller (2014)](https://doi.org/10.1007/s11207-014-0523-9) |
| WOW | Wavelet detail balanced across positions and scales | [Auchère et al. (2023)](https://doi.org/10.1051/0004-6361/202245345) |
| Adaptive ACHF | Local high-pass detail with a variable kernel | [Druckmüller, Rušin & Minarovjech (2006), §4.2](https://cygnus.ta3.sk/caosp/Eedition/FullTexts/vol36no3/pp131-148.pdf) |
| Larson–Sekanina | Differences between nearby angles around the solar center | [Larson & Sekanina (1984)](https://articles.adsabs.harvard.edu/pdf/1984AJ.....89..571L) |

### Software credits

**Pere Guerra Serra’s [Agentic Eclipse Library](https://github.com/PeterWar/Agentic-Eclipse-Library)** supplies MIT-licensed code copied and adapted for NRGF, continuous RHEF, NAFE, guided WOW, ACHF ISO 01, ISO 04 and Angular, the presentation curve and the 16-bit PSB writer. Credit Guerra Serra for the ISO and Angular variants. The 2006 paper describes the variable-kernel approach behind adaptive ACHF. [Component versions and local changes](ATTRIBUTIONS.md#agentic-eclipse-library-ael) · [AEL license](docs/third-party/AEL-MIT.txt)

- The **SunPy community** provided numerical references for MGN, FNRGF, RHEF and Upsilon through [sunkit-image](https://github.com/sunpy/sunkit-image). The [watroo](https://github.com/frederic-auchere/wavelets) library by **Frédéric Auchère and contributors** supplies the standard and bilateral WOW backend.
- **Samuli Vuorinen’s [eclipsetools](https://github.com/naavis/eclipsetools)** supplied the percentile-based RGB gain calculation adapted for the export API. The GUI’s neutral grade samples the sky and inner corona separately. [MIT notice](docs/third-party/eclipsetools-MIT.txt)
- **Laurent Voillot’s [Eclipse_HDR](https://github.com/LaurentVoillot/Eclipse_HDR)** informed Tangential Detail. EIP’s DSE draws on PixInsight’s DarkStructureEnhance by **Carlos Sonnenstein and Oriol Lehmkuhl**. [Additional credits and comparisons](docs/credits.md#other-processing-and-presentation-credits)

### Citing a processed image

Credit the photographer and the tools used to build the master. Cite **Francisco Bitto, [Eclipse Image Processor](https://github.com/fbitto/Eclipse-Image-Processor)** with the version or commit you ran, the relevant papers and any upstream implementations you used. Record the active variants and keep the settings JSON with the original. [Citation guide](docs/credits.md#how-to-cite-a-workflow) · [Third-party notices](ATTRIBUTIONS.md)

## Development

Install [the dependencies](requirements.txt) in a Python 3.14 environment and run the test suite from the repository root.

```bash
python -m unittest discover -s tests -v
```

[Architecture](docs/architecture.md) · [Technical documentation](docs/README.md) · [Build instructions](docs/setup.md#build-a-standalone-application)
