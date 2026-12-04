# Hands Rigged Candidate Hand Model Comparison Results

Date: 2026-09-08. **Conclusion C: with original shapes preserved and a shared skeleton/pipeline, replacing default FPS Arms is not recommended.** Acquisition, native inspection, independent adaptation, actual SVG export, and comparison are complete; acquisition is no longer blocked. This conclusion applies to these conditions, not every possible use of the asset.

## Actual E_05 results first

Left: latest structure-first FPS Arms; right: Hands Rigged. Same skeleton, camera, canvas, scale, line widths, and crop.

![E_05 full equal-scale comparison](../../output/hands-rigged-comparison/visual-comparison/E_05-front-actual-qt-comparison.png)

[Full image](../../output/hands-rigged-comparison/visual-comparison/E_05-front-actual-qt-comparison.png) / [without skin details](../../output/hands-rigged-comparison/visual-comparison/E_05-front-outline-comparison.png). Actual official `export_svg_asset` SVGs rendered by current Qt; no manually modified paths or generated images.

The candidate has fuller pads and richer surface relief but does not consistently yield clearer lines. E-front folded fingers retain broken internal boundaries/fragments; tip contact is not clearly better. Native forearms are longer, hence longer wrist extensions; no candidate-only shrinking/cropping of geometry to beautify results.

### Equal-magnification crops

![Fingertip contact, both sides 2×](../../output/hands-rigged-comparison/visual-comparison/E_05-front-fingertip-2x.png)

![Folded fingers, both sides 2×](../../output/hands-rigged-comparison/visual-comparison/E_05-front-folded-2x.png)

[Palm/wrist at equal magnification](../../output/hands-rigged-comparison/visual-comparison/E_05-front-palm-wrist-2x.png). Full 1536×1536 PNGs remain; crops use identical rectangles/magnification.

### Four-layer diagnostics

![Candidate four-layer diagnostic](../../output/hands-rigged-comparison/visual-comparison/E_05-front-candidate-four-layers.png)

Order: identical input skeleton top left; same-camera Blender shading top right; silhouette/visible structure without skin details bottom left; actual final SVG bottom right.

[FPS board](../../output/hands-rigged-comparison/visual-comparison/E_05-front-fps-four-layers.png) / [Hands Rigged board](../../output/hands-rigged-comparison/visual-comparison/E_05-front-candidate-four-layers.png) / [Blender shaded comparison](../../output/hands-rigged-comparison/visual-comparison/E_05-front-blender-clay-comparison.png). Final shading uses identical neutral material/lights and precisely matched SVG orthographic cameras; early overexposed diagnostics remain but do not inform this judgment.

**Distinguishable stages:** folded fingers have continuous volume in candidate shading but short intermittent boundaries in lines. This cannot all be blamed on face count or missing palm lines. Conversely, replacing the skin mesh does not automatically naturalize keypoint-constrained finger lengths; model replacement cannot replace pose review.

## Results across poses

| Sample | Specific change | Remaining/new issue | Judgment |
|---|---|---|---|
| E front | Fuller pads, richer finger-base surfaces | Broken fold boundaries/fragments; little tip-contact advantage | Local volume changes, no major line improvement |
| E oblique | Some smoother finger sides | Short fragments near folds/thumb; longer native forearm accentuates wrist differences | Inconsistent improvement |
| F front | Some more continuous silhouettes; fewer old terminal fragments | Complex interleaved internal boundaries; contact not clearly easier to read | Insufficient reason to replace |
| M front | Gentler local thickness variation on extended fingers | More conspicuous long crossings behind wrist; intermittent internals | Visual regression |
| Open hand | Rounder native tips/pads, original left/right shapes preserved | Final lines remain outline diagrams, below target structural illustration | Richer local geometry |
| Fist preset | Joint volume retained, no overall collapse from lost weights | Retargeted local twist differs from native pose; SVG fragments remain | Native shape alone does not ensure final quality |

- [E oblique full lines](../../output/hands-rigged-comparison/visual-comparison/E_05-oblique-actual-qt-comparison.png) / [candidate layers](../../output/hands-rigged-comparison/visual-comparison/E_05-oblique-candidate-four-layers.png)
- [F front full lines](../../output/hands-rigged-comparison/visual-comparison/F_05-front-actual-qt-comparison.png) / [candidate layers](../../output/hands-rigged-comparison/visual-comparison/F_05-front-candidate-four-layers.png)
- [M front full lines](../../output/hands-rigged-comparison/visual-comparison/M_05-front-actual-qt-comparison.png) / [candidate layers](../../output/hands-rigged-comparison/visual-comparison/M_05-front-candidate-four-layers.png)
- [Open lines](../../output/hands-rigged-comparison/visual-comparison/open-svg-comparison.png) / [open shading](../../output/hands-rigged-comparison/visual-comparison/open-clay-comparison.png)
- [Fist lines](../../output/hands-rigged-comparison/visual-comparison/fist-svg-comparison.png) / [fist shading](../../output/hands-rigged-comparison/visual-comparison/fist-clay-comparison.png)

Each auxiliary case also retains 2× tip/fold/palm-wrist crops and FPS layer boards in the [visual evidence directory](../../output/hands-rigged-comparison/visual-comparison/). Open/fist are `TEST/OPEN` and `TEST/FIST` deformation fixtures, not human-approved BSL letters.

## Native model versus runtime: preservation and remaining differences

### Native shape and left/right differences

[Originally saved pose](../../output/hands-rigged-comparison/native-validation-final/clay-original-front.png) / [native open](../../output/hands-rigged-comparison/native-validation-final/clay-open-front.png) / [native fist oblique](../../output/hands-rigged-comparison/native-validation-final/clay-fist-oblique.png). Blender evaluates original modifiers/constraints first, then displays meshes with shared diagnostic lighting.

The author describes a more feminine left and masculine right hand; their shapes were not unified. Normalized lateral extents are approximately 109.68 mm left and 111.20 mm right. After mirrored alignment, dense-vertex nearest-neighbor surface differences have median about 0.895 mm and p95 about 2.142 mm. These include local design and sampling differences; subdivision indices are not assumed to correspond exactly, nor are these sex-classification criteria. The hands share a general style but are not exact mirrors; palm/thumb-base differences deserve human review.

No zero-area faces, non-boundary non-manifold edges, isolated points, or unweighted vertices were found. Native open/bent presets retain pad/joint volume; thumb opposition shows strong palm-base contraction and folds. No exhaustive whole-surface/all-pose self-intersection proof was performed; no intersection-free claim.

### Native mechanism inspection

| Item | Actual finding | Treatment |
|---|---|---|
| Mesh | 1102 base vertices, 1090 polygons per hand | No sculpting or proportion unification |
| Multires | Author's level-3 Multires precedes Armature | Evaluated/retained original level 3, no added subdivision |
| Runtime surface | 69825 vertices, 139456 triangles per hand | Original surface retained for first comparison |
| Skeleton | 22 deform bones and 4 finger-control helpers per hand | All 44 deform bones retained; helper effects verified through native evaluation |
| Thumb | Extra palm bone `Bone.021` versus FPS contract | Mapped to `palm_thumb`, without merging weights into wrist |
| Constraints | Finger Copy Rotation; IK without targets | Copy Rotation evaluated; invalid native IK state explicitly recorded |
| Drivers/correctives | No drivers or shape keys; single-segment B-Bones | No such mechanism silently removed |
| Armature | Linear skinning; Preserve Volume false | Same linear skinning |
| Weights | Up to 8 on base vertices, 11 after level-3 evaluation | All valid weights retained, not truncated to 4 |
| Units/coordinates | Metric, scale_length=1; objects rotated/translated | World transforms applied, orthogonal per-hand coordinates; only wrist-to-middle-MCP normalized to 0.085m |
| External dependencies | No external libraries; embedded text contains instructions | Original inspected with automatic scripts disabled |

Full hierarchy, rest/pose matrices, constraints, weights, units, and object transforms: [native audit](../../output/hands-rigged-comparison/hands-rigged-native/audit.json). Canonical transforms/per-bone mapping: [extraction](../../output/hands-rigged-comparison/native-validation-final/extraction.json).

### Two kinds of fidelity must remain distinct

1. **Complete Blender-evaluated bone matrices:** maximum runtime-LBS versus native vertex difference approximately 0.000152 mm. Original level-3 surface, full weights, and effective controls can be preserved equivalently; final degradation is not caused by dropping an essential modifier.
2. **Retargeting only from the same 21 points:** open hands largely reproduce native shape; fist maximum surface deviation is about 4.05 mm left, 4.78 mm right, RMS 0.81/0.96 mm. Maxima occur at vertices mainly driven by distal index bones. This supports local axial-twist reconstruction error: identical bone endpoints do not uniquely determine skin rotation, and direction matching does not fully recover it.

![Fist: native matrices versus keypoint retargeting](../../output/hands-rigged-comparison/visual-comparison/fist-native-runtime-comparison.png)

[Equal-magnification crop](../../output/hands-rigged-comparison/visual-comparison/fist-native-runtime-2x.png) / [open native/runtime](../../output/hands-rigged-comparison/visual-comparison/open-native-runtime-comparison.png) / [final numbers](../../output/hands-rigged-comparison/native-equivalence-final.json). Same camera, input endpoints, and display location. The fist preset uses 65° four-finger control flexion and fixed-length thumb opposition; it is a deformation stress test, not a uniquely correct real fist.

One explicit technical difference remains: runtime fixes bind-pose triangulation, while Blender recalculates diagonals for posed nonplanar quads; 22 left and 34 right triangle-index rows change in fist. Vertex fidelity remains valid, but triangles are not identical in every pose. Native diagnostics use native posed triangulation.

## Fairness and implementation scope

Frozen baseline is the latest structure-first sample in `output/e05-visual-sample/`, not early output with metacarpal mapping or Qt clipPath defects.

Only minimal general changes required for the candidate:

- Loader accepts 1–32 valid weight slots; original 4-weight assets retain their calculation.
- Optional `palm_thumb → keypoint 1` mapping reuses corrected metacarpal origins.
- Skinning documentation updated; computation remains existing multislot linear skinning.

After shared-code changes, an independent `comparison-pipeline-v2` snapshot was created and **both sides re-exported**. Four FPS SVGs remain byte-identical to the latest sample. Old freeze, sample, and V2 golden files were not overwritten.

Source JSON hashes, cameras, and scale are automatically equal across groups; no candidate-specific contact refit. Canvas 512×512, shoulder scale 737.5, silhouette/structure/detail widths 2.8/1.8/1.35, output 1536×1536. Both use palm-frame forearms for default body. The candidate's longer native forearms are an asset difference, not camera scaling.

Export structure without skin details first, then final SVG with the same short-joint-cue strategy. Candidate anchors are recalculated on its topology, not copied FPS face IDs. Neither has authored creases, as both manifests state; fallback flags are false for every hand in four primary views. No extra palm lines were added to compensate for unsatisfactory shape.

## Browser, Qt, and traceable output

All 8 actual SVGs were rendered in installed Edge's isolated headless mode and compared to Qt at 1536×1536. Binary line IoU approximately 0.984–0.995; no unmatched line pixels beyond a 1-pixel neighborhood, consistent with edge antialiasing differences. Screenshots were inspected; no recurring clipPath-related penetrating-line discrepancy.

A parent webpage `color:#174e79` test on E produced 26730 line pixels exactly RGB(23, 78, 121), confirming `currentColor` inheritance.

- [Edge / Qt record](../../output/hands-rigged-comparison/browser-check/report.json)
- [Actual browser E enlargement](../../output/hands-rigged-comparison/browser-check/E_05-candidate-browser-large.png)
- [CSS inheritance screenshot](../../output/hands-rigged-comparison/browser-check/currentColor-inheritance.png)
- [Actual candidate E SVG](../../output/hands-rigged-comparison/candidate-runtime/E_05-front/source/assets/bsl-e-static-both-front.svg)
- [Official candidate E Manifest](../../output/hands-rigged-comparison/candidate-runtime/E_05-front/source/assets/manifest.json)
- [Experiment Manifest](../../output/hands-rigged-comparison/experiment-manifest.json)
- [Candidate asset Manifest: license, source hash, canonical transforms, mapping, native equivalence](../../hand-assets/blendswap-hands-rigged-cc0-candidate-v1/asset_manifest.json)

This verifies browser/Qt engines, not renewed manual acceptance of the whole Windows Demo. No repackaging or default-asset switch in Run-Demo.cmd.

## Acquisition and license

Used user-supplied `D:/Edge下载/Hands Rigged.zip`, retaining the archive. Purchase cost **0**.

- Author/current page: [SparrowHawk / Hands Rigged](https://blendswap.com/blend/22269), labeled CC0.
- Internal `92895 - LICENSE.html` explicitly states Creative Commons Zero 1.0, using old site ID #92895 and title Human Hands with armature; description matches the current page. Original license, both IDs, and titles remain without rewriting/discarding history.
- ZIP SHA-256：`f268b9875c757fa6b3c62114f2c5ab1bdb6ff88b581df36b18ff529cc354804a`
- BLEND SHA-256：`6cca25beb3f48460f977f1e47f76612eb87900b64b71cc8b4627d52e54561f40`
- License SHA-256: `13d381276fe54080f53de4bafc4973b21f39863b1c2c6f05b05253a56732a5f1`

[Provenance](../../output/hands-rigged-comparison/candidate-provenance.json) / [retained original license](../../output/hand-model-candidates/blendswap-hands-rigged/extracted/92895%20-%20LICENSE.html).

## Engineering checks and timing

Single local official-SVG export times below include preparation/write, exclude separately generated Blender shading, and are not repeated-sampling benchmarks.

| Sample | Latest FPS pipeline | Hands Rigged | Ratio |
|---|---:|---:|---:|
| E front | 1.962 s | 14.617 s | 7.45× |
| E oblique | 1.969 s | 14.636 s | 7.43× |
| F front | 1.968 s | 16.898 s | 8.58× |
| M front | 1.948 s | 14.052 s | 7.21× |

The author's level-3 surface has about 10.3 times current FPS v2's 13548 triangles per hand, with more weight slots. First-round shape preservation precluded lowering native levels, decimation, or candidate-only pose adjustment.

Reconversion from final native extraction passed the contract and reproduced left/right meshes including all weights, skeleton, mapping, and semantic-region files byte-for-byte. [Reproduction check](../../output/hands-rigged-comparison/repro-check.json).

**36 relevant regressions passed**: loading/hashes, actual full-weight deformation contributions, weight-slot bounds, extra thumb metacarpal, skeleton invariance, retargeting, Qt visible fragments, official export. Affected product Pyright: 0 errors/0 warnings; experiment scripts/new tests passed Ruff. No unrelated full expansion suite.

[JUnit](../../output/hands-rigged-comparison/candidate-tests.xml) / [FPS run](../../output/hands-rigged-comparison/fps-shared-pipeline/run.json) / [candidate run](../../output/hands-rigged-comparison/candidate-runtime/run.json). 156 new pipeline snapshots and 32 old V2 golden files verified; default selector unchanged.

## Reproduction entry

Run all commands from repository root. Preserve originals/existing results; reruns use new output directories.

```powershell
# 1. Native audit (actual original file required)
& '.\output\tools\blender-5.2.1-windows-x64\blender.exe' `
  --background --factory-startup --disable-autoexec `
  'output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend' `
  --python-exit-code 1 --python scripts/blender/audit_native_hand_rig.py `
  -- --output output/hands-rigged-comparison/native-audit-repeat

# 2. Preserve original Multires/weights and generate native pose data
& '.\output\tools\blender-5.2.1-windows-x64\blender.exe' `
  --background --factory-startup --disable-autoexec `
  'output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend' `
  --python-exit-code 1 --python scripts/blender/extract_hands_rigged.py `
  -- output/hands-rigged-comparison/native-repeat

# 3. Package another independent candidate version; do not change active_asset
.\.venv\Scripts\python.exe scripts/build_hands_rigged_candidate.py `
  --extracted output/hands-rigged-comparison/native-repeat `
  --output hand-assets/blendswap-hands-rigged-cc0-repeat-v1

# 4. Actual export using frozen skeleton and shared camera
.\.venv\Scripts\python.exe scripts/prepare_hands_rigged_comparison.py `
  --snapshot-name comparison-pipeline-v2 `
  --asset-version blendswap-hands-rigged-cc0-repeat-v1 `
  --output output/hands-rigged-comparison/candidate-repeat
```

Additional entries: `check_hands_rigged_deformation.py` creates shared open/fist tests and letter meshes; `render_hands_rigged_comparison.py` renders Blender with exact SVG camera; `check_hands_rigged_browser.py` compares Edge/Qt; `build_hands_rigged_visual_report.py` assembles actual evidence. Defaults correspond to this experiment; some reject existing output.

## Decision and next-step boundaries

Choose **C**, not A: no substantial cross-pose image improvement and clearly higher rendering cost. Nor assert B-style inability to preserve native mechanisms: equivalent native surface/full skinning was demonstrated. Bottlenecks span keypoint-to-rotation reconstruction, geometry-to-structure expression, and input-constrained contact; replacement alone cannot solve them.

Retain candidate and all comparisons for human inspection. If research continues, evidence favors bone-axis twist recovery and structural-boundary continuity, not more palm lines or an immediate default-model switch. These extensions are not implemented this round.

**Separate statuses: adaptation/comparison code complete; related checks passed; visual results still require user image acceptance.** Retain publication_ready=false, currentColor, old V2; no default switch; FPS visual refinement and remaining Phase 5 stay paused.
