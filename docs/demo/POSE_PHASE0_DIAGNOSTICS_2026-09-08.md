# Phase 0: From 21-Point Observations to Full Hand Pose—Freeze, Audit and Diagnostics

Date: 2026-09-08. Scope: independent experiments/diagnostics; no new solver, default-asset replacement or Demo/UI/production reconstruction/export changes.

## 1. Deliverables and Reading Order

Open the [interactive comparison](../../output/pose-phase0/index.html) and select a sample/model. Each route provides the same input skeleton, actual shaded mesh, structure without skin texture and actual SVG. Click images for full size or SVG.

Start with three pieces of evidence:

1. [Equal-scale open-hand SVG comparison](../../output/pose-phase0/visuals/open-svg.png): A full pose, B current default reconstruction, B existing structure-first reconstruction. Default palm damage is not explained by point error or twist.
2. [Shaded fist meshes](../../output/pose-phase0/visuals/fist-shaded.png): after structure-first reconstruction improves the palm, bent-finger pose differences remain.
3. [Same-scale fingertip axial-rotation detail](../../output/pose-phase0/visuals/twist-tip-4x.png): identical 21 points do not uniquely determine full surface pose.

Each sample's `comparison.png` contains the complete diagnostic sequence; B routes include surface-error heatmaps capped at 30 mm, with above-limit values retained in JSON. Full originals are 1024×1024; summary crops use the same pixel window for all three routes without independent resizing.

This round produced 20 sample/model records, 54 routes and 227 hashed assets in the summary index. **Some results are rejected by the original exporter or exceed the safe area; this does not mean 54 formal asset acceptances.**

## 2. Actual Workspace and Frozen Baseline

- Actual project: `D:/Code/COMP5615_F13_03`.
- Starting branch: `Kejia_Cao`; commit: `1471aa4dbe08ff02c8163bd3413355f4f8965ca6`; clean worktree/index, 5 commits ahead of remote tracking; one worktree.
- Applicable project/ancestor AGENTS.md files were checked; none found. Historical reports did not substitute for current-state inspection.
- No fetch, merge, push or history rewrite this round. Newly merged UI bytes are preserved.
- Default hand asset remains `opengameart-fps-arms-cc0-v1`; FPS v2 and Hands Rigged are experimental only.
- [freeze.json](../../output/pose-phase0/freeze.json) records branch, commit, initial status and SHA256 of 394 files; `frozen/` stores original bytes. Scope includes production sources, existing tests/golden baselines, validated native extraction, candidate originals and latest E_05 sample. Six large Windows release ZIP volumes were neither recopied nor touched.
- Additions are limited to `scripts/pose_phase0/`, `tests/test_pose_phase0.py`, this report and independent `output/pose-phase0/`. Old V2 golden baselines, E_05 samples and others' files are not overwritten.

`freeze.py --verify` checks both frozen copies and current originals, not just Git diffs. Output is Git-ignored: reproduction data must stay local or be archived separately; GitHub upload cannot be assumed.

## 3. Read-Only Audit of the Production Pipeline

### 3.1 Recognition → Storage

`src/cv_experiment/estimators/mediapipe.py` uses IMAGE mode, up to two hands and confidence threshold 0.3, producing 21 image points, 21 world points, metric reference and handedness information. It does not produce full bone rotations. Saved hand JSON lacks per-joint confidence and full local-axis records.

`schema3/adapters.py` builds source/reference palm bases, scales using wrist-to-middle MCP (point 9), converts to signer frame and anchors to body wrists. Hand assignment comes from detection; failure enters the default-data path.

`schema3/planar.py` applies shared image XY layout when body is default and both hands detected: median projected bone ratios, image wrist midpoint and default-world wrist midpoint. Image axes convert consistently, Z remains unchanged, and body wrists synchronize. `body.metadata.image_observations` retains original pixels, wrist relationships and layout mapping with `metric_calibrated=false`. This improves planar relationships, not calibrated true 3D lengths or occlusion solving.

Schema 3 saves 21 Vec3 per hand, 8 body points, statuses and metric `signer_world_v1`. **It does not save full parent-local rotations, axial rotations, canonical lengths or authored rest axes.** Save Reviewed Version retains observation metadata and adds review records; manual edits do not masquerade as new detections.

### 3.2 UI Point Editing

`joint_editor.py` move_to / move_by and dragging translate the selected point and descendants; wrist movement translates the whole hand. The segment to the selected point's parent can change direction/length; subtree translation is not anatomically constrained rotation solving. Undo, reset, hand operations and signals follow existing UI paths.

`main_window.py`, `editor_panel.py` and widgets provide point selection, XYZ, depth and camera interaction. Existing checks mainly address finite values, bounds and degeneracy, not anatomical plausibility. All entries/events remain unchanged; diagnostics are not integrated into the UI.

### 3.3 Pose Reconstruction: Distinguish Two Existing Routes

`retarget_pose` in `pose_retarget.py`:

- Builds a palm frame from points 0, 5, 9, 17 and estimates hand scale from wrist→9 relative to bind pose.
- Rotates rest axes by the palm, then aligns them to target segments by shortest arc; endpoints specify direction, while this construction implicitly chooses unobserved axial rotation.
- Constructs per-segment transforms, not a full-pose parameterization with common fixed lengths and parent-child joint constraints.
- Metacarpal-start index fixes already exist, mapping thumb metacarpal to point 1; the default route still puts each metacarpal target root at the wrist, erasing distinct native palm bind starts. This differs from an index-mapping error.
- Production rigs mainly store parent/head/tail, not Blender-authored local axes. Frames inferred only from endpoints are not native bone axes.

`retarget_fidelity` in `illustration_fidelity.py` is the existing optional structure-first route:

- Preserves native metacarpal-start offsets under the whole-palm transform.
- Separates axial length adjustment from transverse width scale; widths use related-chain scale statistics so longer bones do not automatically thicken fingers.
- When body detection fails, short forearms follow the palm direction.
- Still recovers segment directions mainly from point connections, not unobservable native roll, and adapts observed bone lengths rather than enforcing one fixed standard shape for all inputs.

Existing `retarget_pose_constrained` / pose_constraints support some old experiments, not proof that the default UI uses a full constrained solver. `SvgExportDialog` still defaults to the standard asset/route; structure-first remains optional.

### 3.4 Skinning → Structure → SVG

`mesh_deform.linear_blend_skin` applies global 4×4 skinning matrices and full weights to the bind mesh. Matrices are temporary runtime data, not authoritative poses in production JSON. A preserves native full matrices and passes them directly here.

`line_art_renderer` standardizes display by shoulder width; this experiment fixes shoulder width to 295 SVG units, viewBox 512×512 and shoulder-center anchor (256, 160). Cameras set projection; A/B do not independently change cameras, scale or fingers.

`surface_structure` and structure-first rendering handle depth and intra-/inter-hand visibility. Outer contours, visible structure and skin details have distinct sources. Existing fixes output visible fragments directly as vectors, avoiding Qt-unsupported clipPath; these are reused.

`asset_manifest` / export records camera, asset version, source, style and review, with safe-area/reviewed-input checks. Drawable low-level SVG does not mean a successful formal export transaction. All outputs retain `currentColor`, `publication_ready=false` and unchanged safe-area checks.

## 4. A/B/C Experiment Design

### A: Direct Native Full-Pose Drive

Source: validated SparrowHawk Hands Rigged original and Blender full poses. Candidate license, author and provenance are frozen; original .blend SHA256: `6cca25beb3f48460f977f1e47f76612eb87900b64b71cc8b4627d52e54561f40`; original ZIP SHA256: `f268b9875c757fa6b3c62114f2c5ab1bdb6ff88b581df36b18ff529cc354804a`.

`extract_native.py` retains native controls, constraints and Multires, extracting 22 full transforms per hand, hierarchy, native rest axes, vertices and weights. Each mesh has 69, 825 vertices/139, 456 triangles; no sculpting or geometry replacement.

A full matrices go directly to LBS and independent projection. **A is never compressed to 21 points and reconstructed.** 21 points are extracted only for B observations, skeleton display and shared projection layout.

### B: Same 21 Points, Two Existing Reconstructions

21-point definition: wrist=hand.head; each finger uses first phalanx head and first/second/third phalanx tails. Thumb endpoints are equally explicit.

- B_default: existing `retarget_pose`.
- B_structure: existing `retarget_fidelity`, preserving previously implemented metacarpal starts, width/length separation and forearm behavior.

Both share A's structure-first downstream projection, occlusion and line modules to isolate reconstruction. Thus **B_default denotes the default reconstruction algorithm, not every default Demo rendering setting**. Independent/production structure-first SVG byte equivalence under matching conditions was validated with FPS open hand.

### C: Contract Reserved Only

The [C contract](../../output/pose-phase0/C-contract.json) separates raw observations, manual targets and latent full pose; outputs root SE3, parent-local rotations, derived global matrices, asset version and residual/constraint/ambiguity diagnostics. A truth/sample labels are forbidden as future runtime lookup inputs. **C is not implemented this round.**

### Samples and Evidence Levels

| Input type | Samples | Question addressed |
| --- | --- | --- |
| Hands native synthetic | Open, 25°/45°/65° bends (fist), opposition, side view, index distal roll 30° | What full-pose information is lost through 21-point reconstruction |
| Synthetic contact stress | contact-E/F/M, point pairs 8/8, 11/10, 0/6 | Existing behavior when hands approach/intersect |
| Real-photo observations | E_05, F_05, M_05 frozen golden source JSON | Both reconstructions on identical real observations, without full-pose truth |
| FPS compatibility | Open, fist, opposition, contact-F and real E/F/M | Full-pose interface compatibility with another bound asset |

Synthetic contact-E/F/M use native poses/root translation to bring selected **bone points** together. They are not claimed to reproduce photographed signs, and coincident bones are not valid skin contact. Real E/F/M are separate; without independent native full poses, A=null and rotation/surface truth errors=null. B outputs cannot be renamed A.

FPS v2 receives the same Hands full matrices by bone name, plus identical Hands 21 points/layout. FPS bind proportions differ and palm_thumb is absent. This is cross-asset compatibility, **not native Blender FPS pose truth**, and cannot rank model quality.

## 5. Fixed Conditions and Native-Mechanism Validation

Native extraction standardizes wrist→middle MCP to 0.085 m while retaining left/right shape differences. Synthetic shoulders are ±0.2 m, y=0.55, with scale 737.5 SVG units/m. Manifests record cameras, root placements, inputs and point mapping. Side view changes only that test's camera, equally for A/B.

A's maximum deviation from Blender evaluated mesh is **0.0001514 mm**, below tolerance 0.002 mm. Original original/open/fist vertices, faces, weights and matrices exactly match previously validated extraction; see [native-preservation.json](../../output/pose-phase0/native-preservation.json). This supports intact native matrix/baking transfer for these samples, not absence of anatomical/intersection defects in original poses.

All mm values are standardized model coordinates, not submillimeter accuracy on real people from monocular recognition.

## 6. Diagnostic Methods and Limits

- **Keypoints:** RMS, p50/p95/p99, max and per-point errors for identically defined 21 endpoints.
- **Lengths/connections:** per-bone A/B length, change ratio, head/tail offsets and parent-child gaps; correct lengths alone do not prove correct connections.
- **Full rotations:** polar decomposition separates scale/shear from SO(3), recording global/parent-local differences. Hands uses authored rest axes; FPS explicitly uses endpoint-derived axes.
- **Axial rotation:** relative quaternion swing-twist around A-transformed bone-local +Y; degenerate 180° cases are undefined, not forced to zero.
- **Surface differences:** all corresponding vertices' RMS/quantiles/max, maximum vertex ID and A/B world locations; also area-weighted corresponding face-center errors and symmetric nearest-surface distance from 512 deterministic area samples per direction. Correspondence measures material displacement; nearest-surface distance may underestimate sliding. They are not interchangeable.
- **Intersection/contact:** VTK triangle-boundary tests record inter-hand and maximum-weight-partitioned cross-finger self-intersections, excluding shared-vertex neighbors. No penetration volume/depth; contact and crossing are not reliably separated and coplanarity may be missed. Partitions omit same-finger folds, palm/finger crossings and some region boundaries. Open wrists prevent reliable signed-inside classification. Counts cannot be directly compared across mesh densities.
- **Visible outputs:** actual VTK shaded meshes, skeletons, skin-detail-free structure SVGs and final SVGs with identical detail policy. No new palm resources or detail-count substitutes for diagnosis.

## 7. Results and Root-Cause Classification

Surface RMS below is the arithmetic mean of each hand's all-corresponding-vertex RMS; maximum is the larger hand maximum, not pooled inter-hand statistics.

| Hands sample | B_default surface RMS mm | B_structure surface RMS mm | B_structure surface max mm |
| --- | ---: | ---: | ---: |
| Open | 13.719 | 0.000020 | 0.000053 |
| Flexion 25° | 13.721 | 0.137 | 0.719 |
| Flexion 45° | 13.723 | 0.280 | 1.421 |
| Fist 65° | 13.702 | 0.884 | 4.780 |
| Thumb opposition | 13.673 | 0.000030 | 0.000139 |
| Side view (45° flexion) | 13.723 | 0.280 | 1.421 |
| Distal roll 30° | 13.733 | 0.607 | 4.144 |

Full per-bone/per-hand statistics: [diagnostics-summary.json](../../output/pose-phase0/diagnostics-summary.json) and per-route `errors.json`.

### 7.1 Confirmed: Default Metacarpal Placement Is Wrong Without Requiring Twist

Open B_default has maximum 21-point error about 0.000073 mm but surface RMS 13.719 mm and max displacement 55.784 mm. palm_index root moves about 53.98 mm and other roots about 51 mm, with almost unchanged lengths/twist. Maximum surface location: left vertex 621, A approximately (-0.134127, 0.408901, -0.009551) m, B (-0.117740, 0.355584, -0.010366) m.

Pointwise fitting misses inconsistency between palm bind starts and per-bone transforms. Preserving original metacarpal roots in structure-first reconstruction nearly restores open A. This is reconstruction error, not native model quality or something to hide with uniform smoothing.

### 7.2 Confirmed: 21 Points Leave Axial Rotation Unobservable, but This Is Not Every Problem

open and twist30 differ at most 0.0000257 mm left/0.0000396 mm right in its 21 points, while native index-distal rotation differs by 30°. B_structure loses that roll, reaching 4.144 mm maximum surface deviation; see [observability.json](../../output/pose-phase0/observability.json).

For fist B_structure, full rotation differences are about 34.73° at index distal and 21.32° at pinky distal, with maximum surface error 4.78 mm despite nearly exact endpoints. Full poses, priors and ambiguity records are needed; single-frame 21 points do not uniquely recover all rotations.

Tested thumb opposition is close to native A under B_structure, so this round also does not support “roll causes obvious errors in every pose”.

### 7.3 Confirmed: Native Geometry/Contact Problems Can Precede Reconstruction

Native A contact-F already has 3, 733 inter-hand intersecting triangle pairs, versus B_structure 3, 739 and B_default 3, 932. A deliberately stresses contact; all intersections cannot be counted as reconstruction additions. Native open/fist also show some localized cross-finger diagnostics; assess shaded meshes and detection limitations rather than using counts as anatomical verdicts.

LBS/Blender numerical equivalence rules out lost full matrices within this test tolerance, but does not prove adequate LBS volume preservation for every future large-angle motion.

### 7.4 Confirmed: Independent Line-Drawing Failure

Hands side-view A_full fails existing Bézier preflight: `right-bezier-contour-001`, closed=true, intersections=0, fit error 0.751006 above original 0.75. Failure on native full A cannot be attributed to 21-point reconstruction.

The first failure log is retained and the threshold unchanged. Only on this exception, an independent diagnostic serializer writes `structure-diagnostic.svg` / `final-diagnostic.svg` with `phase0_diagnostic_only=true`, original failure reason and `publication_ready=false`. Manifest/page label them explicitly; **they are not normal final.svg or publishable assets**.

### 7.5 Real E/F/M: Visible Defects Are Not Measured Recognition Ground-Truth Errors

Hands B_default exceeds the fixed safe area for all real E/F/M; B_structure does not. Clipping flags remain without shrinking to conceal errors; formal app export rejects out-of-safe-area assets.

Real F/M inter-hand pairs: Hands B_default 1, 822/3, 246, B_structure 1, 461/2, 415. FPS count trends differ. These locate overlap, not establish better accuracy or model superiority.

Original candidate-contact point separations are about E 15.09, F 5.39 and M 9.08 px; 2D proximity is not exact 3D skin contact. The recognizer was not rerun and no real full A fabricated. Quantitative recognition-error evaluation needs independent labels, trustworthy pose records or controlled capture.

## 8. Validation and Runtime Costs

- Six new diagnostic tests plus existing candidate-rig/structure-first checks: **15 passed, 20.47 seconds**; see `final-tests.log`.
- Coverage: endpoint-preserving roll counterexample, scale/rotation separation, parent-child gaps, known surface displacement/max location, triangle intersection/separation, prohibition on A invoking reconstructors, and native equivalence.
- Ruff passed. Production expectations, golden data and thresholds were unchanged.
- Twelve open/side-view rerun SVGs match original bytes, including diagnostic-only failure branches; see `reproducibility.json`. This establishes same-machine/environment reproduction, not cross-VTK/Qt pixel identity.
- All 394 frozen/current originals passed verification. Original UI, V2 golden baselines and default asset selection are unchanged.
- Synthetic route timings include projection, shading and SVG output, excluding subsequent full error/collision statistics; not pure solve time. Hands A/B_default/B_structure medians: 14.012 / 14.235 / 13.972 s; FPS: about 2.056 / 2.100 / 2.057 s. Real routes were not separately timed. Mesh sizes/diagnostic outputs differ from one product export.
- Environment: Python 3.11.15, NumPy 1.26.4, VTK 9.5.2, PyVista 0.46.5, PySide 6 6.11.2, Blender 5.2.1 LTS. Full versions/Blender hash: `environment.json`.

These are not complete manual UI acceptance or final line-art quality proof. UI was unchanged; full import/drag/video interaction acceptance was not repeated.

## 9. Future Modules and Order (Not Implemented This Round)

1. **Observations/targets:** estimator/base, adapters, serialization and reviewed_output should separate raw 2D/3D observations, confidence, manual targets and final poses, preserving provenance/shared hand coordinates. Unknown true errors stay unknown.
2. **Standard rig contract:** a new hand_asset version should save authored rest axes, hierarchy, canonical lengths, handedness mapping and units. Fix interpretable palm roots/lengths before fitting; do not arbitrarily stretch bones to personal points.
3. **Independent full-pose C:** explicit root SE3 + parent-local rotations, soft observations, length/joint-range/continuity constraints and priors/uncertainty for unobservable roll. Planar two-hand contact needs confidence; ambiguous monocular depth is not strong truth. Test poses must not become product templates.
4. **Full-pose storage/edit bridge:** save solve state/version/fallback, interpret 21-point edits as target updates, retain camera/user workflow, and trace failures without silently selecting default poses.
5. **Deformation validation:** compare A/B/C rotations, connections, surfaces and volume/collision under identical conditions before concluding skinning limitations. Palm lines cannot hide shape issues while data/reconstruction remain incorrect.
6. **Line validation:** separately address fit-preflight/final-visible-fragment mismatch, contact structure and safe-area issues. Preserve direct visible vectors/currentColor; do not mislabel rendering failures as solving errors.

Stop at Phase 0. These are future module directions, not completed implementation, integration or visual acceptance.

## 10. Reproduction and Storage

See the [experiment README](../../scripts/pose_phase0/README.md). `run.py` requires a nonexistent output directory; native extraction also refuses overwrites. Manifests record cameras, inputs, matrix paths, assets, clipping, failures/fallbacks, parameters and script hashes. The summary links actual SVGs, not hand-retouched drawings.

Main directories:

- `output/pose-phase0/frozen/`: baseline original bytes.
- `output/pose-phase0/native/`: native full poses, local axes and Blender-evaluated meshes.
- `output/pose-phase0/hands/`, `hands-continuation/`: main Hands experiments; initial failure remnants retained separately, excluded from completed samples.
- `output/pose-phase0/fps-compatibility/`: FPS compatibility.
- `output/pose-phase0/replay-verification/`: open/side reruns.
- `output/pose-phase0/experiment-code/`: delivered experiment source/test/document snapshot.

Final status: **experimental tools implemented and relevant automated checks passed; real pose truth and final visual quality need independent evidence/manual inspection. Defaults remain frozen; C is not implemented.**
