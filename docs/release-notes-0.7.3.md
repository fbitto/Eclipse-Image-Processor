# Eclipse Image Processor v0.7.3

## Downloads

- **macOS on Apple Silicon** — Open the DMG and drag Eclipse Image Processor into Applications. The app is ad-hoc signed and has no Apple notarization.
- **Windows x64** — Run `Eclipse_Image_Processor.exe`. This unsigned executable includes its dependencies and may take a moment to unpack at startup.

## Changes

- Set solar coordinates independently of the lunar boundary. Use the observed gap, a fitted or manual ellipse, or a reference circle. EIP can read matching CoronaHDR metadata and account for frame coverage. Stacking margins are already included in the image.
- Review experimental emission protection in Expert mode. NRGF now defaults to a zero inner solar cutoff so the lunar boundary controls the inner edge. Saved explicit radii remain in effect.
- Reduce limb fringes with optional RGB channel alignment. Estimate offsets from the original linear RGB or adjust red and blue manually. Use the separate atmospheric color gradient control for broad directional casts. Both corrections start off.
- Follow filter calculations and native preview rendering with an animated corner indicator. Solar geometry fields show up to two decimals while retaining the underlying precision.
- Export JPEG previews with full-resolution color sampling to reduce bleeding at the limb.

## Opening projects

This release accepts EIP settings JSON version 5 only. Keep earlier projects with the app version that created them. To start again, open the original source image and save new settings. Keep matching CoronaHDR settings beside the source for metadata-dependent boundary options.
