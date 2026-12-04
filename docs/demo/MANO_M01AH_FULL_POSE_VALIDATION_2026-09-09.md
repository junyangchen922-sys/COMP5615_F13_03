# M01-AH: HaMeR → MANO Complete-Pose Direct-Output Validation

2026-09-09. **Conclusion: some samples offer useful complete-pose initialization; open hands are clearer, but deep E/F bends and intersections still fail natural-hand acceptance. betas=0 preserves both main results and main defects.** No fair identical-pose comparison against other candidates was performed; neither general HaMeR superiority nor reversal of M01-A native failures is established.

![E pointing hand: photo, AH1, AH2, same view](../../output/mano-m01ah/gallery-v01/E_05/00_right/photo_comparison.png)

![E pointing hand: full equal-scale shading, AH1 above/AH2 below](../../output/mano-m01ah/visuals-v01/E_05/00_right/surface_comparison.png)

![F left: index/middle crossing and folds, AH1 above/AH2 below](../../output/mano-m01ah/visuals-v01/F_05/00_left/intersections.png)

[Full gallery: five hands, photos, actual crops, reprojections, three views, wireframes, crops](../../output/mano-m01ah/gallery-v01/index.html). Each clickable panel retains 900×900 originals; 3D crops use 2× magnification. Red marks actual intersecting triangles, not skin lines or contact repairs.

## Per-sample assessment

Left/right below are detector labels assisted by screen position; photos lack camera-mirroring metadata, so labels are not human-certified laterality truth.

| Sample | Gesture/palm-back | Surface result and severity | AH2 change |
|---|---|---|---|
| E right, pointing hand on screen left | Extended index, other fingers folded; reprojection broadly matches | Finger ownership readable, but inner middle/ring/little surfaces intersect; flexed joints show hard folds/corners affecting boundaries; naturalness fails | Overall action retained; folds remain |
| E left, open hand on screen right | Four open fingers, thumb, and palm broadly match | Among the clearest results; no self-intersection detected, not a guarantee. Tips/thumb/silhouette still deviate from photo | Open structure retained; fingertip projection changes about 2 px |
| F left, blue wristband on screen right | Index/middle extend toward other hand, ring/little fold down; thumb/some tips occluded | Index/middle sides penetrate, creating a false seam; thumb/ring also intersect. Boundaries are affected; not a clean asset. Tip depth/occlusion identity uncertain | Only one fewer intersecting pair; visible issues remain, not a repair |
| F right, screen left | Two fingers extend right, others bend; main groups match reprojection | Two extended fingers readable; thumb/ring/palm overlap retains sharp folds/penetration. Hidden-thumb correctness cannot be determined from photo | Essentially unchanged; standard shape does not remove intersections |
| open_A0 left, open palm on screen right | Five fingers open, palm matches | Readable, no detected self-intersection; 200×200 photo provides weak fine-detail/direction evidence. Other partially visible hand undetected, no invented result | Slight size/silhouette changes, main pose retained |

F-left finger ownership initially looked suspect; finger-colored reprojection shows that main extended/bent groups can explain the photo. Evidence does not confirm mistaking the other hand's finger as its own; this suspicion is not a proven root cause. Crops contain the neighboring hand and have limited resolution, retaining occlusion ambiguity. See gallery joint_projection/crop_evidence.

These are assistant image-inspection findings, **not user visual approval**. No evidence here establishes that severe penetration changed letter meaning, nor that two-hand contact is correct.

## Three separately localized layers

1. **Parameter transfer verified.** For all five hands, official HaMeR vertices and independent MANOLayer vertices with identical complete rotations/betas have maximum difference 0. The same defects already exist in official predicted meshes, not 21-point recovery or matrix transfer.
2. **Pose/surface naturalness remains limited.** Open hands are readable; deep-flexion sharp folds/intersections appear in all three views and wireframes, not lighting artifacts. No global old-style dorsal-bending error was found, but a few images cannot certify every axis, roll, or hidden joint. No vertex smoothing, reskinning, or per-sample betas changes.
3. **Gesture/contact evidence incomplete.** Main extended/bent groups are visible; unknown inter-hand depth, occluded thumbs, and contact surfaces lack truth. Independent per-hand cameras support individual reprojection, not credible two-hand 3D contact.

M01-A manual motions differ from these predictions, so intersection counts cannot rank them. HaMeR bending distributions may avoid certain native extremes but do not repair the underlying model; no new cross-model or pose-matched ranking.

## Data flow, laterality, camera, and mean pose

Executed: photo → MediaPipe boxes/handedness → official ViTDetDataset → official HaMeR → full MANO rotation matrices/betas/camera → MANOLayer → mesh. **No production HaMeR 21-point adapter or 21-point fitting.** Extracted joints serve only colored diagnostics and angle statistics, never solver feedback.

- Head 6D rotations are converted and saved as `global_orient=(1,3,3)`, `hand_pose=(15,3,3)`, and 10 betas. Native parent-local rotations, bind offsets, pose correctives, and all LBS weights participate.
- Mean parameters initialize the head; final matrices entering MANOLayer **do not add mean again**. Transfer to M01-A axis-angle loader explicitly uses `use_pca=false, flat_hand_mean=true`.
- raw_vertices include root rotation but not camera translation; camera is added only during projection. Weak-perspective `[s,tx,ty]` is not joint rotation or MANO translation.
- Official left-hand route flips input, predicts with right MANO, then mirrors output X once and reverses triangle winding. No right rotations sent directly to MANO_LEFT; this is the official mirrored-right route, not revalidation of independent left-model shape.
- Saves original size, bbox, center, expansion factor 2, 256 crop, actual 192×256 network input, crop affine/inverse. Left mirroring uses `W-1-x`.
- Main reprojection uses crop perspective followed by exact inverse affine. Official crop-to-full camera is also saved, but its approximation differs slightly for depth-varying vertices; the formulas are not identical.
- Original-image projection is not repositioned. Separate 3D display removes global rotation jointly: AH1/AH2 share beta=0 wrist reference, camera, 0.125 parallel scale, and 900-square canvas. AH2 tip shifts from shape replacement are not realigned away.
- Units retained, following M01-A's usual meter convention; source asset has no explicit SI metadata. Millimeters below use that convention, not measured subject size.

## Standard shape and intersections: counts do not establish success

| Sample | AH1→AH2 surface RMS / maximum (mm) | Max fingertip projection change (px) | Self-intersecting face pairs AH1→AH2 |
|---|---:|---:|---:|
| E right | 0.893 / 1.302 | 1.993 | 147 → 148 |
| E left | 1.047 / 1.500 | 2.117 | 0 → 0 |
| F left | 0.443 / 0.735 | 1.026 | 152 → 151 |
| F right | 0.611 / 0.895 | 1.665 | 71 → 71 |
| A0 left | 1.810 / 2.715 | 2.190 | 0 → 0 |

Counts are triangle **pairs**, not collision points, millimeters, or visual severity. Every pair passes independent M01-A strict edge/face crossing checks. Shared vertices excluded; box/cell tolerance=0, plane tolerance 1e-7 native units, barycentric boundary exclusion 1e-6. Coplanarity, containment, and adjacent folds may be missed; no penetration volume or inter-hand checks. Region names use dominant original skin weights and are approximate at boundaries.

Numbers and crops show AH2 does not consistently reduce penetration, only a few pair relations change. 152→151 is not a visual improvement. Predicted AH1 shape has limited effect in these samples; zeroing preserves both naturalness and main errors.

## Execution and recovery checks

- Actual 2.69 GB checkpoint fully hashed and used for GPU inference. Embedded MANO template, shape/pose correctives, regressor, weights, and parents match external M01-A right model with zero differences.
- Five hands × two routes passed complete JSON save/restore, finiteness, same pose, expected betas, mirroring, and winding checks; CPU reconstruction without HaMeR has max absolute difference 8.94e-8 native units.
- M01-A smplx.MANO axis-angle versus matrix entry max difference 4.47e-8; repeated identical CPU input is bitwise equal. Official crop projection of original 21 diagnostic points has 0 px error.
- Final organized entry reinferred E right; comparison with main full predictions is saved in `final-v01/verification.json`.
- RTX 5070: main load 9.345 s; first forward 0.271 s, next four 0.0386 / 0.0394 / 0.0392 / 0.0412 s. Not end-to-end: excludes detection, loading, file validation, replay checks, and rendering.
- Per hand, 18 fixed-camera diagnostic renders across two variants take approximately 1.69–2.20 s, plus intersection checks. Official photo rendering was not separately timed; file timestamps are not performance measurements.
- New-directory Ruff passed; 1066 protected M01-A files matched bytewise, existing tracked diff empty, default FPS v1 actually loaded. Sandbox-induced Git deletions were not treated as real: authorized full reads showed normal state without permission/link changes.

No generation API, weight download, training, default UI/model/solver/SVG change, commit, or push; no UI launch or UI-acceptance claim.

## Assets, provenance, and local recovery boundaries

| Component | Local location/version | SHA-256 |
|---|---|---|
| HaMeR code | `D:/Code/third_party/hamer`, `3a01849f4148352e9260b69bf28b65d1671a4905`, clean | File-level records in final manifest |
| checkpoint | `_DATA/hamer_ckpts/checkpoints/hamer.ckpt`，2689536166 bytes | `e5cc06f294d88a92dee24e603480aab04de532b49f0e08200804ee7d90e16f53` |
| Original config | `_DATA/hamer_ckpts/model_config.yaml` | `0e5eeb82752e47dfd01db8e13ccc4c5eba9bf83f53da8285523b8d3e87247aa3` |
| MANO_RIGHT | HaMeR data directory and `D:/Code/mano_v1_2/mano_v1_2/models` files match | `45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767` |

Effective config, mean, detector, licenses, input hashes, and package versions are in `real-v01/audit.json`, each input.json, and final manifest. HaMeR MIT code and restricted local MANO licensing remain separate; weights/photos/meshes are not assumed redistributable. M01-A licensing/provenance conclusions stand.

Inputs: existing `BSL-Fingerspelling-Dataset/test/E/E- (2).JPG`, `F/F- (2).JPG`, and old CV `BSL/train/A/A0.jpg`. E/F hands are independent; no generated photos. Other candidates with colored keypoint overlays were excluded as nonclean inputs. Open and deep E/F bends are covered; a clear isolated unoccluded deeply bent single-finger photo is missing, limiting generalization, not these five-hand findings.

Started on `experiment/mano-m01a-native-validation`; independent branch **`experiment/mano-m01ah-full-pose`**; HEAD remains **`c7370d90029ed2509c54544700c212d378a3cddd`**. New `scripts/mano_m01ah/` and report are uncommitted. Existing uncommitted `scripts/mano_m01a/` and M01-A report remain unchanged.

`output/mano-m01ah/` is ignored; photo copies, network inputs, complete parameters, derived meshes, images, and failed launches remain local. Models/weights are external. **No off-machine backup or remote protection; current HEAD does not contain this experiment.** `final-v01/manifest.json` records code/output hashes but cannot replace files. Commands/new-machine setup: [experiment README](../../scripts/mano_m01ah/README.md).

## Minimal next step and stop

A small **complete HaMeR initialization + constrained editing** trial is worthwhile because it retains full local rotations without guessing from points, and open/main action groups are usable here. Evidence cannot replace the entire 21-point soft-observation route; its editor can provide later correction targets, but not become this direct experiment's compression stage.

Minimum next scope: preserve E-right/F-left full parameters and compare constrained edits around identified finger splay, distal direction, and inner-flexion surfaces, with E-left open as regression. First test whether small action-preserving pose adjustments improve intersections, rather than presuming weight repair. Add one clear isolated deep-bend photo to examine occlusion ambiguity.

**Stop at M01-AH. Direct parameter transfer/reproduction passed; natural hand shape and gesture detail await visual acceptance. No automatic M01-B, UI, two-hand contact, or production integration.**
