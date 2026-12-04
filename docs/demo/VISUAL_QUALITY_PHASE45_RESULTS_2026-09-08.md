# Phase 4.5 Visual Quality Repair Results

- **Date:** 2026-09-08
- **Scope:** B_05, E_05, F_05, M_05; front, oblique, back; fixed pose, camera, canvas, scale and line widths
- **Implementation:** complete
- **Automated checks:** passed (desktop Demo 580 passed, 1 skipped; core360 passed, 1 skipped, 4 subtests passed)
- **Visual acceptance:** explicitly rejected by the user; subsequent E_05 sample: `E05_STRUCTURE_FIRST_VISUAL_SAMPLE_2026-09-08.md`
- **Publication:** `publication_ready=false`

## 1. Acceptance Criteria and Fixed Conditions

Implementation and visual acceptance are separate. Passing tests, in-bounds detail points or more lines cannot independently prove visual quality.

Before/after use identical frozen B_05/E_05/F_05/M_05 poses, 512×512 canvas, 3.5 outline width and 1.5 internal-detail width. Each has front, oblique and back views, without camera/scale/width changes to hide defects.

The user's hand-drawn target was found and copied to `output/phase45-visual-repair/reference-user-example.png`. It is a style reference only: clear natural contours, a few useful joint/palm lines and clean contacts. Matching its quality is not claimed.

## 2. Causes and Repairs

### 2.1 Missing E Front Details

The old contour mask passes all triangles to `fillPoly` together. Overlap interacts with even-odd filling and creates false mesh holes. E front incorrectly loses65, 234 of 158, 511 true-union left pixels and 45, 260 of 120, 965 right pixels, primarily explaining valid detail dropping from about 20 lines to 5.

The new surface-detail path fills triangles individually into a true projected union, using only small closing/light Gaussian processing for pixel gaps, not smoothing to reshape fingers. Old V2 procedural behavior stays reproducible.

### 2.2 Wrong-Finger Snapping and Line Clusters

Previously the mesh was posed first, then detail curves found nearest surfaces. Contact/overlap could snap curves to neighboring fingers/surfaces, producing jumps and tiny clusters.

Curves now establish triangle/barycentric anchors in bind pose and follow skinning. Finger curves are restricted to their anatomical region; palm/wrist curves likewise. Anchors cache by asset, side and detail config for stability and less repeated work.

### 2.3 Local Orientation and Same-Hand Occlusion

Whole-palm orientation only estimates overall front/back; it cannot describe bent-finger local orientation or prove3D visibility for lines inside a2D hand mask.

Each curve now passes global orientation, local triangle normal, same-hand depth, inset safe-mask and minimum-length filters. Only its longest continuous valid fragment remains, reducing duplicates, isolated fragments and contact clusters. Traceable procedural fallback applies only when fewer than three surface details survive.

### 2.4 Two-Hand Occlusion

Previously contours/details hidden by the other hand were not removed. Separate depth maps now determine local per-pixel order in overlap; whole-hand mean depth is used only for near-equal-depth deterministic ties. F/M interleaving no longer requires one whole-hand layer order.

Original rendering contours remain closed for Bézier, quality checks and old baselines. Per-hand visible-region SVG `clipPath` hides inter-hand occlusion lines; manifests record `local-depth-v1`, `depth_inferred=true`, occlusion statistics and per-hand fallback. This is presentation order inferred from model/camera, not recovered true monocular depth.

## 3. Four-Sample Results

| Sample | Front details (before→after, left/right) | Main improvement | Remaining defects/regression checks |
|---|---:|---|---|
| B_05 | 7/9 → 8/9 | Front structure largely preserved; false mask holes repaired; traceable visibility metadata | Both front hands use fallback, showing insufficient mesh semantic details; oblique/back details decrease under local visibility and need sparsity review |
| E_05 | 1/4 → 8/8 | Transverse joint details restored; hidden contact lines clipped; neither hand falls back | Added diagonal/transverse lines need style review; low-detail model still limits contours |
| F_05 | 2/8 → 6/5 | Fewer duplicate/hidden contact lines; local depth handles1, 791 overlap pixels | Complex contact deformation and unnatural contours remain; fewer right details need review for lost necessary cues |
| M_05 | 4/7 → 8/7 | Clearer interleaving; 4, 130 left and 827 right pixels separately occluded, proving whole-hand ordering insufficient | Long vertical/segmented internal lines need removal or authored palm resources; outline corners remain obvious |

Other detail counts: B oblique9/9→3/3, back6/7→5/4; E oblique10/6→7/8, back1/9→12/5; F oblique3/7→8/3, back2/7→7/3; M oblique8/6→6/7, back3/1→5/1. These diagnose filtering, not visual acceptance.

No shrinking, camera changes or wholesale detail deletion were used to manufacture clean results. Local filtering reduces some oblique/back details, a potential visual regression requiring manual review.

## 4. Performance

Under identical conditions, median projection times change from approximately 327.66–399.32 ms to 102.28–222.74 ms. Added orientation/occlusion checks do not slow the whole path because cached bind anchors avoid repeated nearest-surface searches.

After-change front/oblique/back timings: B103.72/102.28/102.37 ms, E203.23/203.21/222.74 ms, F214.11/211.84/206.74 ms, M201.98/205.60/210.39 ms. These frozen-sample Windows measurements are not universal end-to-end export times.

## 5. Diagnostic Output

Each sample/view records candidate semantic curves, bind snapping faces/regions, global/local orientation filtering, same-hand occlusion, mask/length filtering, retained fragments, overlap/hidden pixels and per-hand fallback.

Comparison outputs:

- `output/phase45-visual-repair/before-after-all-views.png`
- `output/phase45-visual-repair/contact-crops-E-F-M.png`
- `output/phase45-visual-repair/phase45-comparison.json`
- `output/phase45-visual-repair/before/`
- `output/phase45-visual-repair/after/`

## 6. Current Quality Ceiling

`crease_curves.json` lacks artist-authored palm, joint and wrist creases; procedural details only approximate semantic locations. Pronounced contour corners, widths and contact shapes mainly reflect CC0 FPS Arms mesh/retarget deformation, not merely curve smoothing. Reaching the user's publication-quality example requires at least a better redistributable sign-pose hand model or authored crease resources for the current model.

Feasible mask, snapping, visibility, occlusion and fragment improvements on current resources are implemented. `currentColor`, `publication_ready=false` and old V2 golden reproducibility remain.

## 7. Automated and Manual Acceptance

Checks cover real E_05 anatomical snapping, local depth/visibility, overlap/hidden pixels, SVG `clipPath`, manifest presentation metadata, closed Bézier contours, contour quality, export, preview, desktop/core flows. Desktop580 passed, 1 skipped; core360 passed, 1 skipped, 4 subtests passed; Ruff, Pyright and `git diff --check` pass. Skips need explicitly configured real models/images and are not algorithm regressions.

Still requires manual confirmation:

1. E/F/M contacts are easier to understand without losing visible finger edges;
2. Front/oblique/back local-orientation filtering preserves necessary joint lines;
3. Retained palm/joint lines clarify shape without misleading long lines/clusters;
4. B front procedural fallback style is acceptable;
5. All four contours/proportions meet this stage's quality bar;
6. Relative to the hand-drawn target, whether current model quality permits Phase 5 or requires model/authored-crease replacement/additions first.


## Additional Qt SVG Preview Validation

Later E_05 diagnosis confirms current Qt preview ignores clipPath. Thus this report's integrated occlusion tags do not mean hidden lines disappear in actual previews. New structure-first-v1 writes visible vector fragments directly and adds Qt pixel regressions. Original results remain traceable; Phase 4.5 visual acceptance fails.
