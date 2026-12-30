# Algorithm credits, scientific references and acknowledgments

[Back to Eclipse Image Processor](../README.md)

[Citing a workflow](#how-to-cite-a-workflow) · [Software sources](#software-and-implementation-sources) · [Papers by method](#scientific-methods) · [Other credits](#other-processing-and-presentation-credits)

## How to cite a workflow

**Francisco Bitto** develops Eclipse Image Processor. EIP provides the desktop interface, geometry and crop handling, filter composition, project settings and export workflow. The scientific methods and software implementations have their own authors.

1. Credit the photographer or observing team, the data source and the calibration and stacking software. Record the eclipse date and location when known.
2. Cite Bitto, Francisco. *[Eclipse Image Processor](https://github.com/fbitto/Eclipse-Image-Processor)*. Include the version you ran, or the commit ID for an unreleased checkout.
3. Name the active variants and cite the papers below that apply to them. Include the implementation source when using adapted code. For AEL, use [Pere Guerra Serra’s software citation](../ATTRIBUTIONS.md#citation) and the component versions listed in the [attribution record](../ATTRIBUTIONS.md#agentic-eclipse-library-ael).
4. Retain the original master and the [settings JSON](settings.md). Record the working area, export mode, any radial opacity curves and edits made after export. Check the JSON for local paths before sharing it.

For example, the README’s [Basic comparison](../README.md#process-an-image) uses a CoronaHDR FITS master, a 4,000 × 2,800 working area and a PSB preview at +0.70 EV. The grade uses corona temperature +12, sky temperature −42 and sky level 95%. The six layers include AEL’s multi-anchor NRGF, original NAFE, guided WOW, ISO 04 and Angular ACHF, plus EIP’s source-relative Tangential Detail. The adaptive ACHF variant was off.

## Software and implementation sources

### Agentic Eclipse Library

**Pere Guerra Serra (2026), [Agentic Eclipse Library](https://github.com/PeterWar/Agentic-Eclipse-Library)**, also credited as Peter War or PeterWar. EIP bundles code copied and adapted from several AEL releases under the [MIT license](third-party/AEL-MIT.txt). Copyright © 2026 Pere Guerra Serra. The upstream Python package is only needed for the optional [historical PSB probe](psb-writer-probe.md).

| EIP component | AEL source and scope | EIP integration |
| --- | --- | --- |
| [ACHF ISO 01, ISO 04 and Angular](achf-ael.md) | 1.3.3 filter and polar routines, classic checks against 1.4.1, 1.6.1 chained radial fit and unbiased edges | Tiled angular evaluation, per-variant settings and optional bounded contrast |
| [NRGF](../core/nrgf.py) | 1.4.1 shared-angle statistics and 1.6.1 multi-anchor correction | Independent Multiply layer and selectable partial-ring handling |
| [Continuous RHEF](rhef-continuous.md) | 1.4.1 global quantile interpolation and inversion | Adjustable ring width and support, plus an independent float64 numerical path |
| [NAFE](nafe-ael.md) | 1.4.2 fuzzy equalization and residual-noise estimate | Memory-aware level scheduling, cancellation and an optional limb-aware response |
| [Guided WOW](wow-noise-reduction.md) | Edge-aware starlet implementation verified through 1.4.1 | Optional per-band noise suppression and layer controls |
| [Inner limit](../core/ael_inner.py) | 1.6.1 zone classification and gates L and D | Separate solar coordinates and lunar boundary |
| [PSB presentation and writer](psb-export.md) | 1.3.3 Asinh tone curve and low-level RGB16 document and layer routines | Automatic scale, parallel plane encoding, streamed merged image and staged verification |

See the [component history and source revisions](../ATTRIBUTIONS.md), [earlier AEL 1.3.2 research](ael-filter-review.md) and [1.6.1 comparison](ael-parity-1.6.1.md).

### Other software and research references

| Project / authors | Contribution to this application |
| --- | --- |
| [sunkit-image](https://github.com/sunpy/sunkit-image), the SunPy community and contributors | Numerical implementation reference for MGN, FNRGF, RHEF and Upsilon, including the 0.7.0 numerical reference for MGN. The array implementations here follow the documented conventions with application-specific masks, mappings and layer encoding. SunPy and sunkit-image are reference projects, not application runtime dependencies. See their [documentation](https://docs.sunpy.org/projects/sunkit-image/en/stable/) and [license](https://github.com/sunpy/sunkit-image/blob/main/LICENSE). |
| [watroo / wavelets](https://github.com/frederic-auchere/wavelets), Frédéric Auchère and contributors | Direct runtime backend for standard and bilateral WOW, B3-spline à trous decomposition and wavelet noise tools; pinned to `watroo==0.0.4`. The explicit-mask path is an application-specific normalized-starlet variant, not an identical implementation. See the upstream [MIT license](https://github.com/frederic-auchere/wavelets/blob/master/LICENSE.rst). |
| [tse-tools / eclipsetools](https://github.com/naavis/eclipsetools), Samuli Vuorinen (`naavis`) | The export API’s [gain-only RGB helper](../core/colour.py) derives its P1/P99 span estimates from `color_calibrate` at [revision `14ae3f7`](https://github.com/naavis/eclipsetools/blob/14ae3f7d823d0ac66688a32bf27d0c4b9b8a0391/src/eclipsetools/commands/utils.py), adding explicit nonfinite-data handling and application integration. The helper omits upstream background subtraction and pedestal shifts. The GUI’s **Neutral color grade** uses a separate sky and inner-corona sampling method. Copyright © 2025 Samuli Vuorinen; the [MIT notice is retained locally](third-party/eclipsetools-MIT.txt). The upstream package is not required at runtime. |
| [EclipseForgeHDR](https://github.com/naugustin77/EclipseForgeHDR), `naugustin77` and contributors | Source-available research reference, reviewed at [revision `8d68626`](https://github.com/naugustin77/EclipseForgeHDR/tree/8d68626077bff056c8b8773a210b0226325b8699). Comparative reference for support-aware radial models and native-layer preview architecture. The new continuous FNRGF and verification workflow are independently implemented; no upstream source is bundled. See the [research notes](external-filter-ideas-20261019.md) and [implementation checks](filter-controls-20261019.md). |
| [Eclipse_HDR](https://github.com/LaurentVoillot/Eclipse_HDR), Laurent Voillot | Reviewed at [revision `1d5b9b1`](https://github.com/LaurentVoillot/Eclipse_HDR/tree/1d5b9b10ce0320ad7a331fab65763d50fd3827c0). Comparative reference for radial-model continuity, tangential angular detail, processing masks and optional RHEF noise confidence. The application implements these ideas independently and does not bundle the upstream GPL scripts; see the [research notes](external-filter-ideas-20261019.md). |

## Scientific methods

The links below lead to the journal articles, author manuscripts or original scans. Each entry describes which part of the method carries over to EIP. Filter variants, masking, blending and display choices can all affect the final pixels.

### NRGF

Huw Morgan, Shadia Rifai Habbal and Richard Woo (2006). [*The Depiction of Coronal Structure in White-Light Images*](https://doi.org/10.1007/s11207-006-0113-6). *Solar Physics* **236**, 263–272. [Author preprint](https://arxiv.org/abs/astro-ph/0602174)

The normalizing radial graded filter compares brightness at similar distances from the Sun to reveal structure across a steep radial gradient. EIP’s [NRGF layer](../core/nrgf.py) uses robust radial statistics. The AEL multi-anchor option addresses incomplete rings, which can occur near the edges of a crop.

### FNRGF

Hana Druckmüllerová, Huw Morgan and Shadia R. Habbal (2011). [*Enhancing Coronal Structures with the Fourier Normalizing-Radial-Graded Filter*](https://doi.org/10.1088/0004-637X/737/2/88). *The Astrophysical Journal* **737**, 88. [Author-hosted article](https://project.ifa.hawaii.edu/solarwindsherpas/wp-content/uploads/sites/2/2017/07/Druckmu%CC%88llerova%CC%81_2011_ApJ_737_88_small.pdf)

Fourier terms describe how the brightness distribution varies with angle around each ring. EIP draws on [sunkit-image’s conventions](https://docs.sunpy.org/projects/sunkit-image/en/stable/api/sunkit_image.radial.fnrgf.html) and offers [continuous radial interpolation](revised-filter-normalization.md). For further background see Druckmüllerová’s doctoral thesis, [*Application of Adaptive Filters in Processing of Solar Corona Images*](https://www.vut.cz/studenti/zav-prace?zp_id=69016).

### RHEF and Upsilon

Chris R. Gilly and Steven R. Cranmer (2025). [*Visualization of High Dynamic Range Solar Imagery and the Radial Histogram Equalizing Filter*](https://doi.org/10.1007/s11207-025-02578-x). *Solar Physics* **300**, 174. [Author preprint](https://arxiv.org/abs/2511.02798)

RHEF ranks intensities in radial bins. Upsilon redistributes the resulting tones. EIP’s compatible implementation follows sunkit-image ranking conventions. Its [continuous mode](rhef-continuous.md) uses AEL’s interpolation between neighboring distributions.

### NAFE

Miloslav Druckmüller (2013). [*A Noise Adaptive Fuzzy Equalization Method for Processing Solar Extreme Ultraviolet Images*](https://doi.org/10.1088/0067-0049/207/2/25). *The Astrophysical Journal Supplement Series* **207**, 25, equations 11–14.

The paper describes local intensity comparisons that account for noise in solar EUV images. EIP applies [AEL’s implementation](nafe-ael.md) to a prepared linear master. The automatic estimate depends on image content. A different crop can change the estimate even where the two frames overlap. The limb-aware response is an EIP extension.

### MGN

Huw Morgan and Miloslav Druckmüller (2014). [*Multi-Scale Gaussian Normalization for Solar Image Processing*](https://doi.org/10.1007/s11207-014-0523-9). *Solar Physics* **289**, 2945–2955. [Author preprint](https://arxiv.org/abs/1403.6613)

MGN combines local contrast measured at several Gaussian scales. The EIP numerical reference is sunkit-image 0.7.0. EIP scales the Gaussian widths for previews and accounts for missing pixels in the [masked calculation](../core/filters.py).

### WOW

Frédéric Auchère, Elie Soubrié, Gabriel Pelouze and Éric Buchlin (2023). [*Image enhancement with wavelet-optimized whitening*](https://doi.org/10.1051/0004-6361/202245345). *Astronomy & Astrophysics* **670**, A66. [Open-access article](https://www.aanda.org/articles/aa/full_html/2023/02/aa45345-22/aa45345-22.html) · [Author preprint](https://arxiv.org/abs/2212.10134)

WOW balances wavelet detail across locations and scales. Standard and bilateral modes draw on watroo. The Basic starter uses AEL’s guided edge-aware implementation. EIP adds [optional noise suppression](wow-noise-reduction.md) to that variant.

### Adaptive ACHF

Miloslav Druckmüller, Vojtech Rušin and Milan Minarovjech (2006). [*A new numerical method of total solar eclipse photography processing*](https://cygnus.ta3.sk/caosp/Eedition/FullTexts/vol36no3/pp131-148.pdf). *Contributions of the Astronomical Observatory Skalnaté Pleso* **36**, 131–148, §4.2, equation (7).

The adaptive circular high-pass variant draws on the paper’s variable-kernel convolution. EIP implements its own symmetric acceptance and gain handling. The separate [ISO 01, ISO 04 and Angular variants](achf-ael.md) use code adapted from Pere Guerra Serra’s AEL. Credit those implementations when using them.

### Larson–Sekanina

S. M. Larson and Z. Sekanina (1984). [*Coma morphology and dust-emission pattern of periodic Comet Halley. I. High-resolution images taken at Mount Wilson in 1910*](https://doi.org/10.1086/113551). *The Astronomical Journal* **89**, 571–578. [Original paper via NASA ADS](https://articles.adsabs.harvard.edu/pdf/1984AJ.....89..571L)

Originally developed for comet imagery, this shift-difference technique emphasizes angular structure. EIP’s [rotational detail operator](larson-sekanina.md) takes symmetric differences around the solar center with zero radial shift. It encodes the signed response for a Linear Light layer.

## Other processing and presentation credits

- **Radial opacity** uses SciPy’s shape-preserving cubic interpolator (`PchipInterpolator`). EIP adds the endpoint behavior and converts the [layer curves](processing.md#radial-opacity) into 16-bit masks. The underlying filter algorithms retain their individual credits.
- **NoiseXTerminator** is an optional RC-Astro tool. EIP calls a separately installed and licensed copy for [preprocessing or postprocessing](noisexterminator.md).
- **Gaussian filtering, histogram ranking, Asinh presentation** are established image-processing techniques. Their application-specific composition and controls are implemented here using NumPy and SciPy; no single new scientific authorship is claimed for these standard operations.
- **Dark Structure Enhancement (DSE):** inspired by PixInsight's *DarkStructureEnhance v1.1*, copyright © 2009 **Carlos Sonnenstein and Oriol Lehmkuhl (PTeam)**. Credit to Sonnenstein for the original algorithm and Lehmkuhl for the JavaScript/PixInsight implementation. This application's Python approximation uses B3 multiscale mask extraction and masked midtones darkening, with different support handling and simplified mask cleanup. The original script is GPLv3; it is not bundled with this application.
- **Tangential Detail:** credit to Laurent Voillot’s Eclipse_HDR for the angular-blur residual approach studied during implementation; the support normalization, periodic sampling, threshold and radial blend here are independently implemented.
- **Color/Overlay compositing:** the reference layer reconstruction uses the nonseparable `SetLum` / `ClipColor` and Overlay blending conventions documented in [W3C Compositing and Blending Level 1](https://www.w3.org/TR/compositing-1/). The Photoshop JSX applies native blend modes; Adobe Photoshop is a separate product.

## Supporting open-source libraries

Thanks to the maintainers and contributors of [Python](https://github.com/python/cpython), [Qt / PySide6](https://code.qt.io/cgit/pyside/pyside-setup.git/), [NumPy](https://github.com/numpy/numpy), [SciPy](https://github.com/scipy/scipy), [OpenCV](https://github.com/opencv/opencv), [Pillow](https://github.com/python-pillow/Pillow), [psutil](https://github.com/giampaolo/psutil) (resource monitoring), [Astropy](https://github.com/astropy/astropy), [xisf](https://pypi.org/project/xisf/), [tifffile](https://github.com/cgohlke/tifffile) and [psd-tools](https://github.com/psd-tools/psd-tools) (PSB structures and verification, MIT). The optional camera-noise development script also uses [rawpy](https://github.com/letmaik/rawpy).

Each upstream project retains its own copyright and license. Scientific citations and acknowledgments supplement those notices; this repository's MIT license does not relicense its dependencies. Reference comparisons and independent adaptations do not imply endorsement or identical numerical output.
