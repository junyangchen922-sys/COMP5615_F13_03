# E_05 Structure-First Visual Sample

Date: 2026-09-08. Phase 4.5 visual acceptance **failed**; remaining Phase 5 expansion is paused. This round delivers a new E_05 sample for review while preserving reproducibility of old defaults, assets, and V2 golden baselines.

## Inspect the actual output first

![New E_05 sample](../../output/e05-visual-sample/E_05-new-large.png)

This enlarged crop comes from an SVG actually written by `export_svg_asset`, rasterized by the same Qt SVG renderer. No generated imagery, hand-retouching of an individual SVG, or letter-selected projection-control templates.

- [Target example, old result, new result enlarged](../../output/e05-visual-sample/E_05-reference-before-after.png)
- [Full hands at equal scale](../../output/e05-visual-sample/E_05-full-comparison.png)
- [Fingertip contact and folded-finger crops](../../output/e05-visual-sample/E_05-contact-comparison.png)
- [Actual SVG](../../output/e05-visual-sample/E_05-front/source/assets/bsl-e-static-both-front.svg)
- [Actual Manifest](../../output/e05-visual-sample/E_05-front/source/assets/manifest.json)

## 1. Criteria derived from the reference

| Region | Criterion from the hand-drawn target example | Application to E_05 |
|---|---|---|
| Silhouette | Continuous long lines; turns explain shape, without jaggies, notches, or mechanical joins | Fix metacarpal origins and default-forearm deformation before subunit vector corners |
| Fingertips | Smooth pad closures, tapered widths, naturally differing lengths | Preserve E points/lengths, unify transverse scale per finger, locally round projected corners |
| Finger separation | Visible front/back edges identify fingers; hidden parts do not show through | Generate structure lines from mesh-normal transitions and interpolated depth |
| Thumb base | Natural silhouette arc; internal lines only where structurally useful | Preserve pose/mesh; do not redraw the back of the hand as the reference palm |
| Wrist | Palm tapers naturally into wrist/short forearm; no line closing the cut model | For default body, cuff follows local palm frame; remove artificial wrist-opening boundary |
| Line selection | Few short joint cues, not across entire fingers; clean junction terminations | Separate texture/structure; retain short cues only on relatively straight fingers |

The reference depicts a different gesture, so neither its finger pose nor two-hand layout is copied. It is fitted only to artboard height in the triptych to show style; old/new results use identical coordinate crops and magnification.

## 2. Fixed conditions and four-layer diagnostics

Old/new E_05 use exactly the same frozen constrained pose and front camera. Every hand keypoint is unchanged, shoulder-width normalization is 737.5 SVG units/m, and both canvases are 512×512. Shared Bézier widths are silhouette 2.8 and texture 1.35; new structure lines use 1.8. Both are rasterized at 1536×1536 and identically cropped, without reducing the new image or changing angle.

Original Phase 4.5 512 px output remains unchanged in `output/phase45-visual-repair/after/`. This round's equal-scale old result rerenders the same old mesh with shared Bézier widths to avoid confusing line-width differences with shape improvements.

| Diagnostic layer | Old | New |
|---|---|---|
| Keypoints/skeleton | [Old skeleton](../../output/e05-visual-sample/original-skeleton.png) | [New skeleton](../../output/e05-visual-sample/sample-skeleton.png) |
| Shaded deformed model | [Old model](../../output/e05-visual-sample/original-shaded.png) | [New model](../../output/e05-visual-sample/sample-shaded.png) |
| Mesh aid | [Old mesh](../../output/e05-visual-sample/original-wire.png) | [New mesh](../../output/e05-visual-sample/sample-wire.png) |
| Silhouette/visible structure without palm lines | [Old outline](../../output/e05-visual-sample/original-outline.png) | [New structure](../../output/e05-visual-sample/sample-outline.png) |
| Final SVG | [Old line drawing](../../output/e05-visual-sample/E_05-front-before.svg) | [Official export](../../output/e05-visual-sample/E_05-front/source/assets/bsl-e-static-both-front.svg) |

[Old four-layer board](../../output/e05-visual-sample/original-diagnostic-board.png) / [new four-layer board](../../output/e05-visual-sample/sample-diagnostic-board.png). Order: skeleton top left, shaded model top right, texture-free structure bottom left, final lines bottom right. Shading diagnoses volume/deformation; final-line occlusion uses per-triangle barycentric depth interpolation.

## 3. Verified root causes

### 1. Metacarpal origins incorrectly collapsed onto the wrist

Asset metacarpal origins lie inside the palm; for example, the left index metacarpal bind origin is approximately `(0.0090, 0.0262, -0.0009)m`. Old mapping placed all metacarpal target origins at the wrist, exposing palm skin to inconsistent transforms. New configuration retains the origin in palm-local coordinates while aligning its tail with the original MCP. Input pose need not change.

### 2. Bone-length scaling also changed finger width

Old constrained retargeting uniformly scaled all three axes by each segment's length ratio. One E_05 little-finger segment reached approximately 2.03 times overall hand scale, changing adjacent transverse widths. New configuration separates axial length from cross section: lengths still fit original keypoints, while transverse size uses each finger chain's median scale. This reduces abrupt width changes without arbitrarily lengthening/shortening the skeleton.

### 3. Default-body elbow direction kinked the short forearm

E_05 explicitly has `body.data_status` set to `default`. The old short forearm followed the default elbow, conflicting with the positioned palm and creating a wrist notch. Only when body detection is default, the new configuration makes the display forearm follow the palm frame; body JSON, wrists, 42 hand points, and two-hand planar relations remain. Detected bodies retain actual forearm direction. Manifest labels this `palm-frame-for-default-body`, a display policy rather than true elbow reconstruction.

### 4. Skin texture had substituted for internal structure

Old rendering emphasized the combined two-hand silhouette and procedural palm lines without systematically exporting same-hand finger occlusion edges. Folded fingers had volume in shading but became indistinct bumps in line art.

New configuration extracts structure candidates from neighboring triangle orientation transitions, validates visibility against same/other-hand depth, and interpolates depth within each triangle rather than treating the whole face as average depth. Small-neighborhood sampling at grazing edges avoids rounding away valid boundaries. Short isolated grazing fragments are discarded; short structures connected to the silhouette and longer internal edges remain.

### 5. Qt preview did not execute clipPath

A minimal actual test found the installed Qt SVG renderer ignored `clipPath`: the supposedly hidden right half of a rectangle stayed black. This explains hidden silhouettes showing through despite clipPath in the previous round.

The sample writes visible vector fragments directly, without requiring preview clipping tags. Tests now inspect Qt-rendered pixels, not just SVG attributes. **Earlier claims that occlusion worked in final preview were insufficient; this round's actual image verification takes precedence.**

### 6. Final vector-corner treatment is strictly bounded

Local quadratic curves move corners by at most approximately 0.55 SVG units to reduce small projected-polygon corners. They do not cause wrist/proportion repairs and cannot fix wrong input poses or replace missing structure.

## 4. Visual changes and remaining issues

| Item | Observed change | Unresolved |
|---|---|---|
| Wrist | Side notches and transverse closing lines removed; smoother transitions on both hands | Default-body cuff is standardized display, not recovered real forearm pose |
| Fingertip contact | Small black crossings, looped internal lines, mechanical joins removed; tip relations preserved | Contact shape still follows monocular pose/mesh, not proof of true 3D contact |
| Folded fingers | Three visible boundaries on screen left explain folds without palm-line substitution | Pad volume/thumb base remain simplified; some joins remain stiff |
| Straight fingers | More consistent segment widths, rounder tip closures, no full-width seams | Some bases/sides remain straight; naturalness below the hand-drawn example |
| Texture | Few short joint cues retained; decorative long palm lines and closed nail loops removed | No authored creases; skin detail is not finished hand illustration |
| Strokes | Structure, silhouette, and texture controlled separately | Fair comparison precluded large width reductions; heavier than the reference |

This round provides no evidence that replacing the model is a prerequisite to progress. Mapping/rendering fixes removed several major defects. Remaining weaknesses need individual shaded-model/line-art assessment, not blanket attribution to low-quality assets.

If additional resources are needed, prioritize **semantic curves** on existing topology: hand side, palm/back label, purpose, triangle/barycentric anchors, priority, and visibility conditions, scoped to asset version/topology hash. A replacement model would require complete fingers/thumb base, continuous wrist, redistribution rights, bound skeleton, stable finger-chain mapping, skin weights, and bent-finger/thumb-opposition deformation tests. This sample adds neither hand-authored curves nor a new model download dependency.

## 5. Limited side-effect checks

E oblique, F front, and M front were checked only after achieving the E-front changes above.

[Equal-scale full side-effect comparison](../../output/e05-visual-sample/scoped-regression-comparison.png)

- **E oblique:** wrist improvement also holds and tip-contact relations remain. Finger separation in the narrow side view of the open hand still needs visual assessment.
- **F front:** old wrist closures and some extra contact crossings decrease; extended-finger relations remain. New internal structure is more complex than E, with long base boundaries, not evidence of accepted style.
- **M front:** fewer penetrating silhouettes between foreground fingers and background hand, better wrist transition. Intermittent internal boundaries remain; visual consistency is not ready for batch enablement.

Side-effect checks led to fixes for tiny wrist fragments and duplicate structure clipping. Old defaults remain; new configuration requires explicit `structure-first-v1`. Different samples/cameras produce images, but only these four views were verified, not every letter/angle.

## 6. Actual integration and reproduction

New production modules:

- `illustration_fidelity.py`: independent structure-first sample configuration, including corrected retargeting, standardized wrists, structure/texture layers, and Qt-compatible vector output.
- `surface_structure.py`: per-triangle depth, surface contour chains, and visible structure boundaries.
- `asset_manifest.py`: official export supports explicit sample configuration/fixed asset version with traceable Manifest.

Run at repository root:

```powershell
.\.venv\Scripts\python.exe scripts\build_e05_visual_sample.py
```

The script reconstructs the same constrained pose from project `illustration_golden/v2` data. E/F/M skeletons/cameras match frozen snapshots and old-mesh maximum vertex difference is 0. Reproduction needs no output-directory pickle. It calls the official transactional exporter; display images read the returned SVG.

Sample source files are automated fixtures with `review.scope` set to `automated-visual-fixture-only`; this satisfies existing software export gates, **not user or sign-language adviser approval**. Manifest adviser status is pending, `publication_ready=false`, color `currentColor`. Source hashes, camera, model version, retarget method, default-body wrist policy, vector clipping method, and SVG hashes are recorded.

## 7. Engineering checks (not visual acceptance)

New regressions cover retained metacarpal origins, unchanged gestures, aligned endpoints, true intersecting-triangle depth, actual Qt visible fragments, texture-free structure, and source invariance through official export. New/Manifest-targeted checks: 14 passed. Full desktop tests: **585 passed, 1 skipped**, no JUnit failures/errors; skipped case requires an explicit real-model environment. Ruff and product-source Pyright passed.

Both full runs emitted Windows Qt/COM `0x8001010d` and VTK cleanup diagnostics, continued, and exited 0. Their cause remains undiagnosed; manual GUI stability is not established. Targeted SVG/Qt-pixel visibility regressions passed. [Full log](../../output/e05-visual-sample/pytest.log) / [JUnit](../../output/e05-visual-sample/pytest-results.xml).

Exact depth improves visibility at a cost: preparation took approximately 1.4–1.7 seconds, substantially above the prior simplified projection pipeline. This is single-run preparation time, not a rigorous comparative benchmark or complete UI operation. Depth accuracy was not reduced to match old timings.

**Delivery status:** sample code and actual SVG delivered; Phase 4.5 still fails visual acceptance; new sample awaits user image review; Phase 5 expansion remains paused.
