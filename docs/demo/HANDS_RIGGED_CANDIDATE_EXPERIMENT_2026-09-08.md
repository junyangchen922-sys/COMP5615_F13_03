# Hands Rigged Candidate Experiment: Acquisition Blocker and Completed Checks

> Later status: the user supplied the original package; the candidate experiment is complete, conclusion C. Refer to [actual comparison results](HANDS_RIGGED_CANDIDATE_RESULTS_2026-09-08.md). The pre-acquisition record is retained below.

Date: 2026-09-08. **Decision D: cannot judge yet.** This is not a negative model-quality verdict: without original Hands Rigged files, native deformation, adaptation, and visual comparison cannot be assessed. FPS Arms visual refinement and remaining Phase 5 expansion are paused; default asset unchanged.

## Current image evidence: frozen latest baseline

![Latest FPS structure-first E_05 baseline](../../output/hands-rigged-comparison/E_05-frozen-fps-large.png)

This is the current Qt rendering of an actual `export_svg_asset` SVG, a repeated export of the latest E_05 structure-first sample, **not Hands Rigged output or a new visual improvement**.

- [E front four-layer diagnostic](../../output/hands-rigged-comparison/fps-reproduction/E_05-front-diagnostic-board.png)
- [E oblique four-layer diagnostic](../../output/hands-rigged-comparison/fps-reproduction/E_05-oblique-diagnostic-board.png)
- [F front four-layer diagnostic](../../output/hands-rigged-comparison/fps-reproduction/F_05-front-diagnostic-board.png)
- [M front four-layer diagnostic](../../output/hands-rigged-comparison/fps-reproduction/M_05-front-diagnostic-board.png)
- [Actual E SVG](../../output/hands-rigged-comparison/fps-reproduction/E_05-front/source/assets/bsl-e-static-both-front.svg) / [Manifest](../../output/hands-rigged-comparison/fps-reproduction/E_05-front/source/assets/manifest.json)
- [Four-case browser SVG / Qt comparison](../../output/hands-rigged-comparison/preview.html)

Four-layer order: skeleton top left, shaded hand top right, silhouette/structure without skin details bottom left, final lines bottom right. Separate wireframes and layer SVG/PNGs share the directory. Shading reuses the sample's per-face diagnostic, not native Blender rendering.

## 1. Acquisition status and user steps

Searched project, candidate-output directories, Downloads, and Desktop; no Hands Rigged file found. Existing FPS Arms/Low Poly Arms are different assets.

Opened and verified:

- [Author page](https://blendswap.com/blend/22269): Hands Rigged, SparrowHawk; labeled CC0, 8.83 MB, Blender 2.7x / Cycles.
- [Exact download entry](https://blendswap.com/blend/22269/download): requires login and shows Sign in to download.
- Author says left is more feminine, right more masculine, with finger-control bones but separate thumb handling; independent bone posing, no textures. Left/right design differences require inspection and are not automatically strengths or defects.

Please complete:

1. Sign in at [login](https://blendswap.com/login); otherwise [register](https://blendswap.com/register) free and confirm email.
2. Open the download entry and download the free Blender file. Do not purchase assets.
3. Save the original archive or `.blend` under `C:/Users/ADMIN/Downloads/`, retain it, and provide its path. No account/password needed.

Web license recorded; **internal license, original file hash, actual mesh, and skeleton are unverified**. Corresponding fields are null; webpage/FPS hashes are not passed off as candidate hashes. [Provenance](../../output/hands-rigged-comparison/candidate-provenance.json). Budget used: 0.

## 2. Frozen fair-comparison conditions

Read and followed the [E_05 sample document](E05_STRUCTURE_FIRST_VISUAL_SAMPLE_2026-09-08.md). Saved the old sample, relevant generator source, FPS v2 asset, and default selector: 156 files; additionally recorded 32 old V2 golden hashes.

[Frozen inventory](../../output/hands-rigged-comparison/frozen-baseline/snapshot.json) / [frozen directory](../../output/hands-rigged-comparison/frozen-baseline/)

The entry reads already-constrained source JSON and sample-report camera, without resolving contact for the candidate. Both groups share skeleton, shoulder scale 737.5, 512×512 canvas, 1536×1536 Qt rasterization, and widths outer 2.8 / structure 1.8 / detail 1.35.

Retain original metacarpal origins, separate axial/transverse scaling, palm-frame short forearms for default body, and directly exported visible fragments. No clipPath reintroduced.

Export requires explicit asset version, rejects existing run directories, and validates frozen/golden files. Shared production-source drift stops execution, requiring an explicit new baseline for both sides.

## 3. Actual reproduction and timing

| Sample | Re-export byte-identical to latest baseline SVG | Single actual export time |
|---|---|---:|
| E_05 front | Yes | 1937.58 ms |
| E_05 oblique | Yes | 1979.98 ms |
| F_05 front | Yes | 1935.84 ms |
| M_05 front | Yes | 1745.40 ms |

[Run record](../../output/hands-rigged-comparison/fps-reproduction/run.json) includes frozen-source hashes, camera, scale, SVG hashes, Manifest paths, and detail diagnostics. These are single end-to-end export timings, not comparable to earlier preparation-only measurements. No candidate timing exists, so replacement performance is unknown.

Actual Qt rendering completed, with currentColor present and clipPath absent. Browser tooling reported no available browser, so **browser display verification is incomplete**; a real SVG/Qt comparison page is prepared, without substituting static checks for browser execution.

## 4. Native inspection tools and adaptation boundaries

Added a [read-only native Blender audit](../../scripts/blender/audit_native_hand_rig.py), recording objects/parents/world matrices, units, hierarchy/bind/current pose, deform flags, B-Bones, modifiers including preserve-volume, constraints, driver expressions/variables, weights, shape keys, external dependencies, and embedded text. Original SHA-256 is computed after reading.

Tool self-check on existing FPS source loaded successfully in Blender 5.2.1: 50 bones, 20 bone constraints, no drivers, Armature preserve-volume false. This proves recording capability, **not Hands Rigged inspection**. [Self-check](../../output/hands-rigged-comparison/tool-check-fps-native-v2/audit.json). An initial Blender Vector JSON serialization error was fixed and rerun; failed output remains traceable.

Audit reads with `--disable-autoexec` and does not execute embedded scripts. Script-dependent candidates require separate code/dependency inspection and explicit unexecuted-driver status; resulting degradation must not be called a model defect. No automatic sculpting, subdivision, modifier application, or posing; manifoldness does not imply no intersections.

Existing FPS converter hardcodes object names, 42 runtime bones, and mappings. `structure-first-v1` also uses these canonical names and LBS. Lossless Hands Rigged conversion is not yet established. After obtaining files:

1. Confirm hand/thumb mapping from native controls; save native open/fist renders and deformed meshes.
2. Preserve original left/right shapes, recording only units, coordinate transforms, and overall normalization; no model-specific posing.
3. Check whether control constraints reduce equivalently to deform transforms; identify B-Bones, preserve-volume, corrective shape keys, etc. Do not silently discard them.
4. Create an independent candidate version with actual license, source hash, conversion settings, and mapping. No fabricated asset was created, nor was a generic exporter called a converter.
5. Candidate topology cannot reuse FPS face IDs, curve anchors, or wrist indices. Native semantic regions, wrist opening, and compatible details are needed; explicitly record missing resources and first compare shapes without skin detail.

## 5. Repeatable entry points

At repository root:

```powershell
# First freeze; subsequent runs only verify, without overwriting
.\.venv\Scripts\python.exe scripts\prepare_hands_rigged_comparison.py

# Actually re-export the latest FPS sample; output directory must not exist
.\.venv\Scripts\python.exe scripts\prepare_hands_rigged_comparison.py `
  --asset-version opengameart-fps-arms-cc0-v2 `
  --output output/hands-rigged-comparison/fps-reproduction-next

# Audit after receiving the original; replace the path below with the actual download
& '.\output\tools\blender-5.2.1-windows-x64\blender.exe' `
  --background --factory-startup --disable-autoexec 'C:\path\to\original.blend' `
  --python-exit-code 1 --python scripts/blender/audit_native_hand_rig.py `
  -- --output output/hands-rigged-comparison/hands-rigged-native
```

After actual conversion and asset-contract validation, the same exporter uses the candidate's independent `--asset-version` without changing active_asset. No candidate converter can yet run; inspect the real skeleton before mapping.

## 6. Checks and missing evidence

- All 4 actual exports match latest-baseline SVG hashes and retain skeleton/scale.
- Integrity checks passed for 156 frozen and 32 old V2 golden files; default asset unchanged.
- `test_illustration_fidelity.py`: 5 passed, covering metacarpal/skeleton preservation, true depth, Qt vectors, structure/texture separation, and official-export provenance. [JUnit](../../output/hands-rigged-comparison/targeted-tests.xml).
- Both new scripts passed Ruff; Blender audit passed its existing-file self-check. No production changes or unrelated full-test reruns.

Still missing: candidate file/license/hash; native left/right shape inspection; native/adapted open/fist deformation; candidate E/F/M SVG/Manifest; equal-scale/equal-magnification comparisons; browser checks; candidate timing. No evidence yet of more natural basic shape, so no extra palm lines.

**Conclusion D. Acquisition is the concrete blocker; runtime mechanism compatibility remains unverified, not proven incompatible.** Continue once files arrive. Visual acceptance has not passed; no default switch; publication_ready=false, currentColor, and old V2 baseline remain.
