# Rigged Hand Line-Art SVG Export V2 Development Plan

**Document status:** Proposed for implementation\
**Architecture version:** V2\
**Applicable baseline:** Current local `Kejia_Cao` worktree\
**Supersedes:** V1's direct generation of formal SVG contours from 21 landmarks\
**Final pipeline:** reviewed 3D skeleton → pose validation/retargeting → rigged hand mesh → camera policy → visible line extraction → standardized SVG + Manifest

## 1. Decision Summary

Final SVGs must be2D hand illustrations close to the customer's reference, with complete palms, fingers, gaps, wrists, necessary joint lines and palm creases,
never displaying skeleton bone connections or landmarks as formal artwork.

The3D skeleton remains necessary to determine finger poses, drive the rig, preserve hand placement, validate joints and provide interpretable review evidence.
Formal graphics come from skinned surface contours and semantic crease curves.

Users may freely inspect camera views; initial formal exports use reviewed views snapped to `front`,
`three-quarter-left` or `three-quarter-right`. Future `free-export` uses the same interface without rewriting SVG,
Manifest or reviewed-data contracts.

## 2. Goals and Boundaries

### 2.1 Goals

- Clear, consistent static sign-language line art resembling the reference;
- Left/right hands, two hands, wrists and short forearm contours;
- Arbitrary3D camera rotation, but formal export restricted to reviewed angles;
- Rigged-mesh silhouettes rather than skeleton polylines;
- Visibility clipping for finger/inter-hand occlusion;
- Unified ViewBox, `currentColor`, accessibility and auditable Manifest;
- CPU preview/export without generative models or cloud services;
- Interfaces for future arbitrary views, animation keyframes and tweening.

### 2.2 Excluded

- Video input, keyframe extraction or video output;
- Motion arrows, ghosts, trajectories or captions;
- Photorealistic skin, textures or personal identity;
- Exact skin-surface recovery from monocular photos;
- Automatic recognition of the user-entered letter;
- Publication from unreviewed arbitrary angles;
- Meshes, MANO parameters or third-party assets without explicit licensing/redistribution rights.

## 3. Treatment of Existing Implementation

### 3.1 Retain

- Schema 3.0, image-plane two-hand relationships and 50-joint editing;
- Reviewed-only export gate;
- `CameraSnapshot` and free VTK camera;
- `0 0 512 512` ViewBox, shoulder-width reference and safe area;
- SVG `currentColor`, title/desc/metadata validation;
- Naming, Manifest, SHA-256 and transactional writes;
- Preview/Export UI, PyInstaller QtSvg configuration and smoke probe.

### 3.2 Downgrade to Diagnostics

Current `hand-line-art-mvp-v2` landmark contours remain only as `Skeleton Outline Debug` for retarget alignment, projection tests and
diagnosis. Missing meshes must produce explicit errors, never silent formal export of debug outlines.

### 3.3 Replace

- Formal renderer consumes visible mesh lines, not projected landmarks;
- Safe area uses final stroke bounds;
- Upgrade `style.profile` to the mesh line-art version;
- Formal SVG contains no joint, bone or wireframe elements.

## 4. Target Architecture

```text
Reviewed Schema 3.0
  ├─ body + hand joints ─> PoseValidator ─> validation report
  └──────────────────────> PoseRetargeter ─> bone transforms
                                              │
                                  RiggedHandAsset
                            mesh + rig + weights + creases
                                              │
                                       MeshDeformer
                                              │ posed surfaces
CameraSnapshot ─> ViewPolicy ─> export camera │
                                              v
                                  VisibleLineArtRenderer
                         silhouette + crease + occlusion
                                              │ 2D paths
                                              v
                               LayoutNormalizer / SVG writer
                                              │
                                  SVG + assets/manifest.json
```

Skeleton defines pose but is not a visible SVG path; mesh supplies continuous skin; ViewPolicy restricts only formal export angles;
renderer does not read Qt controls, and SVG writer performs no 3D inference.

## 5. Camera Policy

| Policy | Purpose | Behavior | Formal asset |
|---|---|---|---|
| `free-preview` | User inspection | Current arbitrary camera | No |
| `approved-presets` | Initial export | Snap to nearest reviewed profile | Yes |
| `free-export` | Future extension | Current arbitrary camera | Initially disabled |

Initial profiles:

| Profile | Yaw | Pitch | Roll |
|---|---:|---:|---:|
| `front` | 0° | 0° | 0° |
| `three-quarter-left` | -30° | 0° | 0° |
| `three-quarter-right` | +30° | 0° | 0° |

Angles use signer-world/orthographic camera, not window zoom/pan. ViewPolicy selects nearest profiles by quaternion angular distance.
Back views, high pitch and extreme roll remain freely previewable, but initial formal export must reject them to prevent unreviewed assets.

Manifest saves requested/exported orientation, view profile, angular difference and `snapped`. Future `free-export`
changes only policy and acceptance scope.

## 6. Rigged Hand Asset Contract

```text
hand-assets/<asset-version>/
├─ left_hand.npz
├─ right_hand.npz
├─ rig.json
├─ joint_mapping.json
├─ crease_curves.json
├─ material_profile.json
├─ LICENSE.txt
└─ asset_manifest.json
```

Asset Manifest must record version, hashes, units, coordinate system, vertex/face counts, license/SPDX, source, modifications and redistribution rights.
Incomplete licensing excludes assets from Windows packages.

Runtime NPZ permits only four numeric arrays: vertices, faces, joint_indices and joint_weights,
read using allow_pickle=False. Each vertex has at most four influencing bones, with weights embedded in its hand's
NPZ. Blender/FBX/glTF are offline authoring formats, not Windows runtime resources.

Geometry requirements:

- Separate left/right assets; no negative-scale mirroring in production;
- Fixed manifold topology and consistent normals;
- Recommended5k–20k triangles per hand;
- Sufficient joint edge loops;
- Natural wrist/short-forearm interface;
- Semantic crease IDs bound to surface barycentric coordinates;
- Independently versionable mesh, rig, weights and creases.

## 7. Skeleton Validation and Rig Mapping

### 7.1 PoseValidator

Before formal retargeting, check:

- Count/IDs of 21 points, finite values and handedness;
- Nonzero segment lengths/proportions;
- MCP/PIP/DIP flexion, abduction and twist;
- Definable palm normal;
- Hand/body wrist consistency;
- Inter-hand distance, contact and obvious intersections;
- Image-plane observations vs3D projection;
- Shared image-plane placement when Body is default.

Results are `pass`, `warning` or `fail`. Fail blocks export; warnings appear in UI/Manifest. Validator never silently changes
reviewed data.

### 7.2 PoseRetargeter

Map21 points to wrist/thumb/index/middle/ring/pinky chains. Use wrist, index MCP, middle MCP and pinky MCP
for a palm frame; align palm first, then solve per-finger local quaternions. Tip sets final-segment direction without adding a skin bone.

Retargeter must:

- Preserve standard rig lengths against noisy mesh stretching;
- Drive bone rotations from directions/relative angles;
- Use swing-twist decomposition/joint limits;
- Apply separate handedness rules;
- Derive wrist/short forearm direction from Body wrist/elbow;
- Keep both hands in one signer-world transform;
- Report target/actual directions and errors.

Use neutral twist with warning when estimation is unstable. Suggested publication thresholds: major-segment angular error≤5°, fingertip error
≤3% palm width.

### 7.3 MeshDeformer

LBS may establish the pipeline, but the interface must support DQS. For MCP/thumb-root/wrist
volume collapse, use DQS or corrective blend shapes before publication. Identical skeleton, asset and version must deterministically yield
identical vertices.

## 8. Line Generation

### 8.1 Outer Contours

Compute posed triangle orientation in camera space; shared edges between opposite-facing adjacent faces become silhouette candidates, then project and
connect ordered polylines. Open edges are allowed only at the short-forearm cut.

### 8.2 Occlusion

Clip lines hidden by self, other hand or forearm using offscreen depth buffers or equivalent CPU structures. Test both hands together,
not separately rendered overlays. Stable contact tolerance prevents floating-point flicker/breaks.

### 8.3 Finger Gaps and Internal Lines

Formal line art includes only:

1. `outer-contour`: visible outer silhouette;
2. `finger-separation`: visible boundaries between adjacent fingers;
3. `crease`: a few reviewed joint/palm lines.

Creases deform with skinning and share occlusion checks. Do not invent transverse landmark lines. Aim for explanatory illustration, not
medical texture or wireframe.

### 8.4 SVG path

- Remove short fragments;
- Fixed-tolerance Ramer–Douglas–Peucker simplification;
- Error-bounded cubic Bézier fitting;
- Stable path ordering/semantic IDs;
- Reparse final XML and check safe area using actual stroke bounds.

## 9. SVG Style Contract

- `viewBox="0 0 512 512"`, no fixed width/height;
- Orthographic projection, shoulder-midpoint anchor and 3D shoulder-width scale;
- `stroke="currentColor"`, `fill="none"`, transparent background;
- round linecap/linejoin；
- Suggested outline3.5 units, internal lines1.5 units;
- No skeleton, landmarks, mesh edges, arrows, ghosts, captions or input photos;
- title, desc, ARIA and minimal metadata;
- Stable IDs for sides, contours, finger gaps and creases;
- Byte-deterministic output for identical canonical input.

Keep naming `{lang-code}-{letter}-static-{hand}[-{variant}].svg`. Put reviewed view in variant if possible; if business
variant means something else, save `view_profile` separately in Manifest.

## 10. Manifest V2

```json
{
  "camera": {
    "policy": "approved-presets",
    "requested_orientation": {},
    "exported_orientation": {},
    "view_profile": "three-quarter-left",
    "angular_difference_deg": 8.4,
    "snapped": true
  },
  "geometry": {
    "mesh_asset": "standard-hands-v1",
    "mesh_sha256": "...",
    "rig_version": "hand-rig-v1",
    "joint_mapping_version": "mediapipe21-v1",
    "skin_weights_version": "weights-v1",
    "deformer": "dqs-v1",
    "crease_profile": "instruction-line-art-v1"
  },
  "validation": {
    "status": "pass",
    "validator_version": "pose-validator-v1",
    "warnings": [],
    "max_joint_error_deg": 3.2,
    "max_fingertip_error_ratio": 0.018
  },
  "renderer": {
    "version": "visible-line-renderer-v1",
    "hidden_line_method": "depth-buffer-v1",
    "style_profile": "instruction-line-art-v1"
  }
}
```

Retain all existing language, letter, hand, variant, licence, consultant sign-off, pipeline/pose dataset version, source JSON
hash, SVG hash, normalization and review fields.

## 11. Nontechnical User Flow

1. Generate, inspect and edit the skeleton.
2. Save a reviewed version.
3. Validate pose and retarget the hand model.
4. Display posed mesh in 3D; developer mode may overlay skeleton.
5. User freely drags the camera.
6. UI shows current preview angle and nearest formal export angle.
7. Preview switches between free and snapped formal view, with warnings/safe area.
8. Export uses `approved-presets`, collecting hand, variant, SPDX, consultant and version.
9. Save SVG/Manifest and show actual view profile.

UI avoids quaternion/skin-weight/triangle jargon, showing current/formal angles, snapping and actionable errors.

## 12. Modules

- `hand_asset.py`: assets, licensing, hashes, units and topology validation.
- `pose_validation.py`: lengths, angles, wrists, two-hand relationships and structured reports.
- `pose_retarget.py`: palm frame, bone transforms, limits and errors.
- `mesh_deform.py`: LBS/DQS, corrective shapes and synchronized creases.
- `view_policy.py`：free-preview、approved-presets、free-export。
- `line_art_renderer.py`: silhouette, depth visibility, creases, simplification and Bézier.
- `svg_asset.py`: retain layout/writer; separate debug outline/formal line sets.
- `asset_manifest.py`: add camera policy, geometry, validation and renderer.
- `widgets.py`: mesh/skeleton/overlay display without camera-behavior changes.
- `svg_preview.py`: free/formal views, angular differences and warnings.
- `main_window.py`: mesh readiness, validation and export gate.

## 13. Development Order

### Phase 0: Contracts and Licensing

Freeze core value objects/Manifest V2; assess left/right mesh licensing; validate units, coordinates, topology and frozen resources.

**Gate 0:** modification/redistribution allowed, complete hashes and explicit missing-asset failure.

### Phase 1: Single-Hand Rig/Retarget

Establish21-point mapping, palm frame, five-finger local rotations, limits and errors; show right mesh/skeleton overlay in VTK.

**Gate 1:** segment angular error≤5%, tip error≤3% palm width, no reverse bending/wrong chains.

### Phase 2: Skinning Quality and Both Hands

Implement LBS, assess DQS/correctives; integrate separate hands/short forearms; cover detected/default Body.

**Gate 2:** B/E/F/M have no obvious collapse, self-intersection or handedness errors in three views.

### Phase 3：ViewPolicy

Implement three presets, quaternion distance, snapping, extreme-view rejection and `free-export` flag.

**Gate 3:** unrestricted inspection, deterministic formal camera and reproducible Manifest.

### Phase 4: Single-Hand Line Art

Implement silhouettes, self-occlusion, creases, polyline simplification, Bézier and existing SVG validator.

**Gate 4:** complete palm, fingers, gaps and wrist in three views, no skeleton/wireframe appearance.

### Phase 5: Two-Hand Contact and Occlusion

Shared depth buffer handles approach, contact, crossing and occlusion; test B/E/F/M and crossing samples.

**Gate 5:** no penetrating hidden lines, stable contact, consultant recognizes the letter.

### Phase 6: UI, Manifest and Migration

Make old outlines debug-only; connect mesh to formal Preview/Export; extend Manifest/docs/smoke probe.

**Gate 6:** debug cannot become formal assets; outputs trace mesh, rig, camera, validator and renderer.

### Phase 7: Performance, Packaging and Release

Cache assets, profile, rebuild Windows onedir, run real-image probes, Chinese-path/standard-account tests and visual/consultant sign-off.

**Gate 7:** performance, full automation, final package and manual acceptance all pass.

### Future: Arbitrary-Angle Formal Export

Expand back/pitch/roll/extreme-occlusion samples; enable `free-export` only after equal visual acceptance, without changing main API.

## 14. Automated Test Plan

### 14.1 Assets/Licensing

| ID | Test | Criterion |
|---|---|---|
| AST-01 | Asset loading | Complete left/right mesh, rig, weights, creases |
| AST-02 | Hash | Files match asset manifest |
| AST-03 | Licence | Reject missing SPDX/source/redistribution evidence |
| AST-04 | Topology | Reject invalid indices, NaN, nonmanifold or wrong units |
| AST-05 | Frozen | PyInstaller locates all resources |

### 14.2 Pose/retarget

| ID | Test | Criterion |
|---|---|---|
| POSE-01 | Neutral | Rig/target directions within tolerance |
| POSE-02 | Independent five-finger bends | Only corresponding chain affected |
| POSE-03 | Left/right | Correct handedness, palm and thumb |
| POSE-04 | Limits | Flag reverse bending, hyperextension/twist |
| POSE-05 | Bone noise | Noise does not stretch mesh bones |
| POSE-06 | Wrist/forearm | Body/Hand wrists and elbow align |
| POSE-07 | Determinism | Stable transforms/vertices |
| POSE-08 | Metrics | Correct angle/tip errors |

### 14.3 View/geometry

| ID | Test | Criterion |
|---|---|---|
| VIEW-01 | Three presets | Correct nearest profile |
| VIEW-02 | Tie-break | Deterministic equal-distance rule |
| VIEW-03 | Zoom/pan | Profile unchanged |
| VIEW-04 | Extreme angles | Preview allowed, export rejected |
| GEO-01 | LBS/DQS | Reference vertices match golden |
| GEO-02 | Silhouette | Correct fixture edges |
| GEO-03 | Self occlusion | Hidden back lines clipped |
| GEO-04 | Two-hand | Rear lines do not cross foreground hand |
| GEO-05 | Contact | Stable boundaries, few fragments |
| GEO-06 | Crease | Deforms/occludes with mesh |
| GEO-07 | Bézier | Maximum error below threshold |
| GEO-08 | Bounds | Actual strokes within safe area |
| GEO-09 | IDs | Unique, stable, deterministically ordered |
| GEO-10 | No debug | No joint/bone/wireframe in formal SVG |

Continue V1 SVG, Manifest, transaction, reviewed-only, dirty-session, Unicode, Qt, full regression and Windows
probes; add geometry/validation/renderer versions, warning propagation, forbidden debug export and old-Manifest migration.

## 15. Integration Sample Matrix

| Category | Minimum samples | Views |
|---|---:|---|
| B/E/F/M two-hand letters | 2 each | Three profiles |
| Single-hand open/fist/bent | 2 each | Three profiles |
| Fingertip contact | 4 | Three profiles |
| Hands crossing | 4 | Three profiles |
| One hand occludes the other | 4 | Three profiles |
| Body default | 4 | front |
| Extreme valid poses | 4 | free preview + export rejection |
| Invalid/degenerate poses | 8 | validation fail |

Each sample saves reviewed hashes, skeleton/mesh screenshots, requested/exported cameras, SVG, PNG, Manifest, automatic metrics
and manual conclusions.

## 16. Manual and Consultant Acceptance

| ID | Item | Acceptance criterion |
|---|---|---|
| VIS2-01 | Reference style | Black/white explanatory illustration without skeleton/mesh appearance |
| VIS2-02 | Palm/wrist | Natural continuity into short forearm |
| VIS2-03 | Fingers | Distinguishable five fingers, tips, gaps and thumb |
| VIS2-04 | Bending | No collapse, bulges or reverse bending |
| VIS2-05 | Internal lines | Restrained, plausible, pose-dependent |
| VIS2-06 | Two-hand relation | Contact/placement match reviewed pose |
| VIS2-07 | Occlusion | No penetration or wrongly broken lines |
| VIS2-08 | Three views | Meaning/readability preserved |
| VIS2-09 | CSS | currentColor correctly inherited across themes |
| VIS2-10 | Sizes | Expected quality at 24/48/96/256 px |
| VIS2-11 | UI | Users understand free preview/formal snapping |
| VIS2-12 | Semantics | Consultant confirms label/gesture |

Automatic metrics cannot replace VIS2-01, 03, 06, 07, 08 or12.

## 17. Performance and Resource Budget

| Stage | Target |
|---|---:|
| First asset load | <500 ms |
| Cached retarget + deform | <50 ms |
| Visible-line extraction | <150 ms |
| Path fit + SVG | <100 ms |
| Cached Preview | <300 ms |
| Export + Manifest | <500 ms |
| One SVG | Recommended <100 KB |
| Added compressed assets | Recommended <20 MB |

Work over 200 ms uses background workers. Cache posed mesh/line sets by skeleton hash + exported camera hash.
Never silently fall back to skeleton outlines for performance.

## 18. Risks and Mitigation

| Risk | Mitigation |
|---|---|
| Nonredistributable mesh | License review at Gate 0; separate resources/code |
| Unstable twist | swing-twist, neutral twist, warnings, manual review |
| LBS collapse | DQS/correctives; focus thumb/MCP/wrist |
| Monocular depth error | Initially restrict approved profiles |
| Inter-hand penetration | Contact diagnosis, depth tolerance, manual adjustment |
| Crease noise | Semantic allowlist, layered widths, visual sign-off |
| Fragmented contours | Connectivity, thresholds, RDP, Bézier |
| Debug misuse | No fallback in formal exporter |
| Combinatorial growth | Approve profiles before expanding views in stages |

## 19. Migration and Compatibility

1. Retain CameraSnapshot, layout, SVG validator and naming.
2. Introduce renderer interface separating debug/mesh line art.
3. Formal export requires valid `RiggedHandAsset`, with explicit missing-asset errors.
4. Label old MVP SVGs debug, never mix with formal assets.
5. Version Manifest; do not invent geometry/validation when reading old records.
6. Preserve reviewed directory layout.
7. Update Windows release only after licensing, hashes, packaging and manual sign-off.

## 20. Definition of Done

- Licensing/hashes recorded for both hands' mesh/rig/weights/creases;
- Automated validation, retarget, deform, view-policy and visible-line-renderer tests;
- Freely rotatable mesh preview;
- Three approved profiles pass snapping/Manifest reproduction;
- B/E/F/M, contact, crossing and occlusion pass automatic/manual acceptance;
- Formal SVG has no skeleton, landmarks, wireframe, fixed colors, arrows or ghosts;
- currentColor, ViewBox, accessibility, safe area, hashes and transactions pass;
- No core/viewer/desktop/Ruff/Pyright/Windows-probe regressions;
- Performance/resources meet budgets or deviations are formally recorded;
- VIS2-01 through VIS2-12 record tester, sample, screenshots, SVG, Manifest and conclusion;
- Consultant semantic sign-off;
- README, user manual, release Manifest and third-party licensing updated together.

`free-export` is not required for initial completion. It extends the same architecture and requires acceptance of new angles/occlusions before enabling.
