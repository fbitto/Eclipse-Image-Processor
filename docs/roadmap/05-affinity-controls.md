# 05 — Make Affinity support discoverable in export controls

[Roadmap and baseline](README.md) · v0.7.5 · Independent of 01–04

**Goal.** Let photographers identify the correct layered export for Photoshop or Affinity. Preserve the output files, setting values and processing behavior.

## Evidence and boundaries

The [native validation report](../validation.md#affinity-334-on-macos) covers Affinity 3.3.4 on macOS, RGB16 PSB stacks with up to 18 layers and 13 editable masks, two native save/reopen comparisons, a synthetic PSB over 2 GB and the standalone TIFF. It does not establish support for all versions, Windows editor behavior or Photoshop-specific adjustment groups. Exclude Affinity Photo 1.10.8. The JSX loader is Photoshop-specific. EIP does not write native Affinity documents.

## Implementation

1. Follow the repository UI skill when changing the PySide6 controls. Inspect `gui/app.py` around `chk_export_layers` and `combo_layers_format`, generated help in `gui/factories.py`, export summaries, estimates and accessibility labels. Keep the checkbox placement, default state, option order and data keys `psb` and `tiff`.
2. Use **Also export editable layers** for the checkbox, **PSB · Photoshop and Affinity (16-bit)** for the direct document and **TIFF layers + Photoshop script** for the folder. Check the narrowest supported panel. If the PSB label clips, use **PSB · Photoshop and Affinity** and keep bit depth in the tooltip.
3. Explain that PSB opens directly, expanding a parent exposes its mask, and **Save As** in Affinity creates an editable native copy. Point users who want the exact flat composition to the main TIFF. Describe the folder as separate TIFFs with a Photoshop JSX loader. Avoid implying script support or automatic launching in Affinity.
4. Preserve established control names for PSB presentation and exposure. Keep naming consistent across help, the README, the [PSB guide](../psb-export.md) and screenshots. Update references to the previous checkbox text. Avoid broad replacement of editor names in historical measurements or attribution.
5. Keep filename suffixes, projects, presets and the crop chooser unchanged. Route on stable item data so wording changes cannot affect the selected export format. No external editor dependency or exporter modification is required.

## Verification and handoff

- Run `PYTHONPATH=tests QT_QPA_PLATFORM=offscreen python -B -m unittest test_gui_interactions test_export_worker test_project_settings test_export_crop test_export_estimate`. Assert both choices yield the same export arguments as before and the distinction appears in English tooltips.
- Inspect Basic, Standard and Expert modes, keyboard navigation, disabled states, normal and narrow panels, light and dark environments where supported, and high DPI. Capture the controls with a real master. Ensure the UI still works with neither editor installed.
- Export both products. Verify the direct PSB, TIFF folder and JSX contents, main TIFF and JPEG. Follow the native editor procedure if the output contract changes.

Record the result, limitations and next action in the [session log](README.md#session-log). Send screenshots and checks to [06](06-release-readiness.md).

## Verification results

29 December 2026 · Python 3.14.11 · PySide6 6.12.0 · macOS 27.3.1 · Apple M4

[Standard mode with a real master and the format tooltip](../images/editable-layers.png) · [Native format menu at 2×](../images/editable-layer-formats.png)

- Inspected Basic, Standard and Expert at 1180 × 780 and the minimum 960 × 600. The sidebar stays 380 logical pixels wide. Both labels fit the 322-pixel text area without horizontal scrolling. The longest label measured 203 pixels offscreen at 1× and 196 on macOS at 2×. The native Fusion view kept the dark application theme in both light and dark system appearances.
- On macOS, Tab initially skipped the selector and focused **Save Settings Only**. With strong focus on the selector, Space toggled the checkbox, Tab reached the format choice and the arrow keys changed it in all six native checks. Both controls were disabled during export and enabled again afterward. The accessible descriptions distinguished direct PSB opening from the Photoshop-only script.
- The [version 5 settings](../settings.md#gui-snapshot) retain the original index and text for both formats. The selector still supplies `psb` and `tiff` to the crop chooser, estimates and export worker. Project files matched byte for byte before and after the change. A mismatched index and text failed validation without changing the selection.
- Exported both formats from the 5810 × 4587 reference FITS before and after the UI change. Used Standard mode, crop first at (2480, 1950, 1360, 1080), MGN at 67% opacity with a radial mask, grading off and 0 EV. The direct PSB had six layers, 25 channels and one mask. All channels matched the 14-file TIFF package, including its radial mask. Both stored composites matched the main RGB16 TIFF exactly. Decoded JPEGs, layer pixels, source pixels and validity matched across runs. The TIFF layer files differed only in sRGB profile creation times. The recipe and Photoshop JSX contained the corresponding file hashes, verified against each package.
- Repeated both exports with executable lookup and external launching blocked in the test process. All comparisons passed. The host still had both editors installed. No editor import changes were needed. See [04](04-validation-results.md#native-editor-checks-on-macos) for native results. Windows UI checks remain open for [06](06-release-readiness.md).
