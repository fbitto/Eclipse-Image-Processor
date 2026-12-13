# Upstream update notes

## Release changes

- New projects and filter resets select **Multi-anchor chain (AEL 1.6.1)** for NRGF and **Unbiased (AEL 1.6.1)** for both isotropic ACHF variants. Older projects without edge settings retain Classic. Explicit selections in saved recipes retain their meaning. Older recipes without the selector reopen with legacy chaining. Settings remain at schema version 4.
- The macOS builder verifies the signature of the finished app in both build modes. Disk-image builds also verify the staged app copy. See the [v0.7.2 package checks](release-notes-0.7.2.md#validation-and-limits).

## NRGF comparison

The existing first-anchor implementation agrees with AEL 1.5.0 on AEL's off-center Moon fixture in the complete-annulus measurement region. A second synthetic test masks a bright angular sector from radii 201 to 230 px, between complete annuli. With 2 px annuli and a 12-sample minimum, the 255–310 px comparison against observed-only NRGF gave a median absolute error of 0.08858 for both EIP chain modes and 0.00000286 for AEL 1.5.0. The respective maxima were 0.17559 and 0.00036. The [AEL 1.6.1 update](ael-parity-1.6.1.md) implements this correction. [AEL annulus correction](https://github.com/PeterWar/Agentic-Eclipse-Library/commit/b7e96fe)

## Limb protection prototype

Read-only experiments used AEL 1.5.0 at runtime. No upstream code was bundled. The synthetic 1000 × 1000 known-truth scene passed the classification checks. NRGF and MGN each had 6,141 finite samples inside the classified core without the protection mask and zero with it. Both retained all 494 samples in the synthetic pocket of corona.

Native-pixel map crops were also generated for two RGB TIFFs and one monochrome TIFF. The RGB files gave identical class counts, so they provide limited independent validation. The monochrome detector reported its expected lack of colour-based emission classification. The maps used measured lunar circles as provisional solar geometry. Full-resolution processing with independently established geometry, tests for false bands at protected boundaries and preview/export agreement are still required before adding an app control. [AEL inner-limit method](https://github.com/PeterWar/Agentic-Eclipse-Library/blob/9ea4844/docs/INNER_LIMIT.md)

## Guided WOW experiment

The whitening-floor prototype used the same decomposition, masks and per-band MAD estimates as EIP's current gate. It changed only how each band's estimated noise attenuates detail. Across three noise seeds on one synthetic scene, the tested floor strengths showed no consistent advantage in recovered injected streamer contrast at comparable sky RMS. A native 2880 × 2880 TIFF check at four scales gave sky RMS 1.550 for the existing gate and 1.541 for the floor, with similar visible fine structure in the inspected limb crop. Runtime was 4.73 s and 4.84 s respectively. Peak process memory, including image loading, was 2,336 MiB and 2,346 MiB. The existing controls are sufficient for this evidence. [AEL guided-WOW whitening floor](https://github.com/PeterWar/Agentic-Eclipse-Library/commit/be32ef8)

Local diagnostic maps, scripts, the native WOW comparison and the synthetic sweep are in the ignored `artifacts/upstream-update-probe/` directory.
