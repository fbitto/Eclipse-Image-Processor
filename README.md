# Eclipse Image Processor

**Francisco Bitto** · [Documentation](docs/README.md) · [MIT license](LICENSE)

Eclipse Image Processor (EIP) brings out detail in photographs of the solar corona. Combine independent filter layers, inspect the result at full resolution, and export a 16-bit TIFF or an editable Photoshop document.

[Run the app](#run-from-a-terminal) · [Process an image](#process-an-image) · [Crop](#choose-what-to-crop) · [Export](#settings-and-export) · [Troubleshooting](#troubleshooting)

This guide covers the current source tree. The [v0.7.3 release notes](docs/release-notes-0.7.3.md) describe the last tagged build. Newer features include reversible source crops, a separate export crop, lower-memory PSB writing, session diagnostics and expanded tooltips.

| View Original | Six filters and color grade |
| --- | --- |
| <img src="docs/images/before.png" alt="The working input with a bright halo around the lunar disk" width="400" height="400"> | <img src="docs/images/after.png" alt="The same view with radial streamers and fine detail visible against a blue sky" width="400" height="400"> |

*The same crop at 0 EV, before and after applying the six Basic filters and the color grade.*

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

1. Choose **Open Image / Settings** or drag in a single-page TIFF, FITS, XISF, PNG, JPEG or BMP. In **Prepare Image**, draw a [source crop](docs/processing.md#source-crop) or choose **Use Full Image**. Set **Input type** to **Linear** or **Non-linear (stretched)** to match the source.
2. Enable **Disk overlay**. Check the yellow solar center and radius, then check the lunar boundary separately. A small centering error can produce a ring. [Geometry guide](docs/processing.md#solar-coordinates-and-the-lunar-boundary)
3. **Basic** starts with [six active layers](docs/processing.md#basic-starting-preset) on the first direct image load. Toggle **Active** to compare filters and adjust **Opacity** to blend them. **Standard** exposes all filters and **Expert** adds detailed settings. Save your settings before switching back to Basic because it disables some filters.
4. Use **Fit** for quick edits. At **100%**, wait for native processing to finish and inspect the limb, streamers and sky. **View Original** shows the prepared working image with filters and grading bypassed. Background correction and the selected presentation can still affect the comparison.

Hover over a control for help with its effects and units. Double-click a parameter slider to reset it, or type a value and press Enter. See the [processing guide](docs/processing.md) for preview modes and filter settings.

![Basic mode with six active layers](docs/images/basic-overview.png)

## Choose what to crop

| Goal | Action |
| --- | --- |
| Reduce memory use throughout processing | Choose a **source crop** in **Prepare Image**. EIP works on the selected pixels and keeps the decoded original available for later edits. |
| Revise the working area | Open **Edit Source Crop**. The previous filtered view stays visible while you drag. Pause for a new preview or choose **Restore Full Image**. |
| Export a detail with the same full-frame rendering | Enable **Crop for export** and choose **Process the full working image, then crop** at export time. This also works for a detail away from the Sun. |
| Reduce filter memory for one export | Choose **Crop first, then calculate filters**. Include both disk centers and enough sky. Contrast, color and edge detail can change. |

You can use both crops together. The source rectangle uses the original image as its reference. The export rectangle uses the working image. If a source edit pauses the export crop, EIP exports the whole working image until you restore or replace the selection. [Source crop controls](docs/processing.md#source-crop) · [Export crop options](docs/psb-export.md#crop-for-export)

## Presentation

Under **Appearance**, adjust **Exposure (EV)** and use **Neutral color grade** to tune the corona and sky independently. On linear RGB images, try **RGB channel alignment** for narrow colored fringes or **Atmospheric color gradient** for a broad color cast. Check each adjustment at 100%.

Keep **Preview PSB presentation** enabled to see the tone curve used for export. The float32 working sources preserve the data before this display adjustment.

[Filter and blend modes](docs/processing.md#filters-and-blending) · [Color corrections](docs/processing.md#correct-limb-fringes-and-coronal-color) · [Prominences](docs/processing.md#color-layers-and-original-prominences)

**Expert** also offers optional [NoiseXTerminator preprocessing and postprocessing](docs/noisexterminator.md). Both passes start off and require a separate local RC-Astro installation and license.

### Dark Structure Enhancement (DSE)

In Standard or Expert, increase **Dark structures (DSE)** gradually and check for noise along the limb and in the sky. [DSE controls and credits](docs/processing.md#dark-structure-enhancement-dse)

## Settings and export

**Save Settings Only** writes an [EIP version 5 project](docs/settings.md) with the source path, crop selections, sky samples and adjustments. Keep the original image and any matching CoronaHDR metadata. Reopen the project JSON with **Open Image / Settings**. Earlier EIP settings require the application version that wrote them.

Choose **Export Final Image** and select a TIFF destination. EIP writes a native-resolution 16-bit RGB TIFF, a JPEG preview, settings JSON and a `_sources/` folder with float32 working images and a validity mask. All image products use the selected output bounds.

For Photoshop, enable **Also export editable Photoshop layers** and select a format.

| Format | How to open it |
| --- | --- |
| **Photoshop · PSB (16-bit layers)** | Open `_PS_layers.psb` directly in Photoshop. |
| **TIFF layers + Photoshop script** | Run `Load_layers_Photoshop.jsx` from the exported layer folder in Photoshop. |

When prominences are enabled, EIP also exports a separate image and mask. Photoshop can produce slight differences when it blends the layers again. [PSB export details](docs/psb-export.md)

## Troubleshooting

- **Unexpected rings or fine detail** — Compare with the original at 100%, toggle one layer at a time and recheck the disk geometry. [How to check a feature](docs/processing.md#challenge-a-suspicious-feature)
- **Slow or failed export** — Open **Log** to see which filters are waiting, memory shortfalls, disk space and errors. Long jobs report resource usage every 15 seconds. [Read the memory figures](docs/processing.md#diagnosing-a-slow-or-failed-job) before deciding whether to crop.
- **Reporting a problem** — Use **Save Log…** before closing EIP. Review the log for local file paths, then include relevant lines and steps to reproduce in a [GitHub issue](https://github.com/fbitto/Eclipse-Image-Processor/issues).

## Development

Install [the dependencies](requirements.txt) in a Python 3.14 environment and run the test suite from the repository root.

```bash
python -m unittest discover -s tests -v
```

[Architecture](docs/architecture.md) · [Technical documentation](docs/README.md) · [Build instructions](docs/setup.md#build-a-standalone-application)

## Algorithm credits, scientific references and acknowledgments

EIP includes MIT-licensed code adapted from Pere Guerra Serra’s **Agentic Eclipse Library**. When publishing results, cite Francisco Bitto, *Eclipse Image Processor*, the version or commit used, the [repository](https://github.com/fbitto/Eclipse-Image-Processor) and the methods you applied.

[Scientific references and software credits](docs/credits.md) · [Third-party attributions and licenses](ATTRIBUTIONS.md)
