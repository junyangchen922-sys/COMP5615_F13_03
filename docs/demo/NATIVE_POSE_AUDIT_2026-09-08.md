# Hands Rigged Native Controls and Pose Provenance Audit

Date: 2026-09-08. Branch `Kejia_Cao`, commit `1471aa4dbe08ff02c8163bd3413355f4f8965ca6`.

This round completed diagnosis and an independent minimal-fix experiment, pausing solver expansion. **Flexion direction is corrected in the new poses, but native hand shapes still fail visual naturalness acceptance.** C being closer to native A does not prove naturalness.

## Images First

[Complete image index and per-pose files](../../output/native-pose-audit/index.html)

Same right hand, side camera and display scale. Left: old stress test. Right: palmar fist candidate constructed while preserving native control offsets:

![Side-view minimal-fix comparison](../../output/native-pose-audit/boards/pose-fix-side.png)

Same-scale palmar detail: the old thumb-root deep fold is substantially reduced and finger pads turn toward the palm. The new pose still has bandlike thumb-root wrinkles, finger-root creases and unnatural folded-finger shapes.

![Same palmar region](../../output/native-pose-audit/boards/pose-fix-palm-region.png)

### Exact Identity of the Previous Screenshot

The screenshot is `output/pose-phase1/visuals/fist-region-3x.png`, sample ID `fist`. Left to right: **A_full / B_structure / C**, not B_default. It is a programmatically constructed synthetic stress pose, neither a real-photo recognition result nor a visually validated natural fist.

[Original screenshot, fully preserved](../../output/pose-phase1/visuals/fist-region-3x.png)

The same A/B/C region was re-exported with palmar, oblique and side views. Native A already shows obvious defects; reconstruction and line drawing are not their earliest source.

![Old sample A/B/C](../../output/native-pose-audit/boards/historical-ABC-palm-region.png)

## Evidence and Root Causes

### 1. The Primary Error Is in Test-Pose Setup

Old `scripts/pose_phase0/extract_native.py` zeroes every `matrix_basis` for non-original samples, then sets the four finger controllers' local X uniformly to +65°. Native Copy Rotation uses LOCAL → LOCAL OFFSET, accumulating control values at each joint; it is not a joint-limited fist controller.

Axis scans and side views demonstrate that for this asset, **finger-controller +X bends toward the back of the hand, while -X flexes toward the palm**. Both hands were checked. Palmar Z signs differ in canonical coordinates, so a world-Z sign cannot define the palmar direction for every asset. New tests retain authored joint offsets and apply local control increments.

The old thumb setup has a separate problem: it bypasses coherent native local controls and sets absolute pose.matrix segment by segment from four spatial targets. Right-hand target Z was negated and left-hand Z positive, directing both dorsally. The resulting groove and palm compression already exist in native Blender evaluation.

Historical scripts/results remain unchanged. Old-pose replay, a finger-sign-only ablation and native-local-control corrected candidates were saved separately to avoid claiming a compound change is single-factor evidence. Corrected candidates retain author offsets/thumb scale and thus differ in shape state from the zeroed old pose; the fixed-shape control below isolates that difference.

### 2. Native Controller, Constraint, Bind and Skinning Facts

- Two hands: `Hand.L / Hand_Left`, `Hand.R / Hand_Right`; neither replaced nor standardized across sides.
- Four non-deforming control bones drive index, Major, Ring and Pinky. Finger controllers remain children of the palm bone.
- Copy Rotation influence is 1, in local space with OFFSET. Most copy all three axes; the index distal joint copies only X. The thumb has no dedicated controller and uses the native local chain `Bone.021 → .017 → .018 → .019`.
- IK targets at all five chain ends are empty; Blender reports `is_valid=false`. They do not enforce fists, contact or limits. An IK entry does not mean working IK.
- No drivers, shape keys or additional limit constraints. Local axes, locks, hierarchy, original basis, evaluated matrices and all base-mesh weights are exported to `native-audit.json`.
- Modifier order is **Multires level 3 → Armature**. Native Armature has Preserve Volume disabled and uses linear blend skinning. Each base hand has 1102 vertices / 1090 faces; evaluated hands have 69, 825 vertices / 139, 456 triangles. No subdivision, geometry smoothing, sculpting or palm lines were added.
- Authored controllers contain approximately -11° local-X offsets, not a zero pose. Both `Bone.018` bones also have **1.097131 uniform local scale**, affecting the thumb and descendants. This is a shape difference in the author's pose file and cannot silently be treated as rotation.

### 3. Extraction Did Not Create the Main Grooves

Replaying old `fist` in native Blender differs from old A by less than **0.0001 mm** at any corresponding vertex per hand. Across nine new native candidates, Blender meshes and existing LBS driven by full matrices differ by less than **0.000152 mm**, far below visible defects.

The full `.blend` saves all control/deform bones on a named timeline. Reopening and evaluating frames gives maximum vertex difference **0.000213 mm** across 20 hand poses. Save/replay never compresses through 21 points.

Current C's full rigid-pose interface explicitly rejects authored thumb scale: a contract incompatibility, not extraction loss. A separate `rigid-control` removes only `Bone.018` pose scale; A/B/C share that shape. Full poses save/recover through FK with local-offset error below 0.0001 mm. Native scaled groups remain fully preserved and are not replaced by unit-scale files.

### 4. C Also Has an Incorrect Direction Prior; Tested Separately Without Changing Defaults

Frozen C's `joint_spec()` states `+X = native flex control`, with flexion mainly in positive X. New native palmar bends expose the error: deeper bends are classified unreachable and fists fail convergence or consistency.

`C_axis_sign_probe` is an independent diagnostic adapter: **only the four fingers' X bounds are reversed; objectives, priors, thresholds and observations are unchanged**. Runtime uses only the same 21 points, without A rotations/sample labels. A temporary context replaces the specification function and restores it afterward; frozen C file hashes remain unchanged.

The table compares the right hand after removing authored thumb scale, in mm. Values measure recovery error, not naturalness:

| Sample | Route | Point RMS | Surface RMS |
|---|---|---:|---:|
| Open hand | B_structure | 0.000 | 0.529 |
| Open hand | Original C | 0.152 | 0.704 |
| Open hand | Sign-corrected probe | 0.080 | 0.938 |
| Thumb opposition | B_structure | 0.000 | 0.786 |
| Thumb opposition | Original C | 0.152 | 0.832 |
| Thumb opposition | Sign-corrected probe | 0.082 | 0.929 |
| Palmar fist candidate | B_structure | 0.000 | 4.886 |
| Palmar fist candidate | Original C | 26.738 | 58.451 |
| Palmar fist candidate | Sign-corrected probe | 0.079 | 0.726 |

The fist demonstrates why sign correction is necessary; open/opposition results show **it does not make C uniformly better than B_structure**. Default C was neither upgraded nor unlocked, and the probe is not a completed next phase. Negative X applies only to this Hands Rigged asset, not FPS Arms or other models; explicit asset-specific anatomical axes are still required.

## Native Pose Findings and Remaining Problems

| Check | Improvement or established fact | Still unaccepted |
|---|---|---|
| Natural open-hand candidate | Author offsets retained; palm/metacarpal roots remain connected without wrist collapse | Original palm-crease geometry is coarse, with hard wrist/thumb-root transitions; not an ideal standardized shape |
| Gradual index flexion | Native -15/-30/-45° increments progressively bend palmward; other four fingers retain their poses | Deep-bend root creases, pad/tip shape remain unnatural; one controller copying all joints does not ensure natural angle distribution |
| Gradual thumb opposition | Native root/thumb local rotations progressively cross the palm, avoiding old dorsal targets | Bandlike root wrinkles remain; this candidate is not a complete opposition kinematics model |
| Palmar fist candidate | Different MCP/PIP/DIP increments improve fold direction and palmar thumb placement | Pad volume, inner-root corners and closure remain poor; side gaps persist without verified pressed contact; natural-fist visual acceptance fails |

Full front, oblique, side, palmar and mesh details are in the image index. All groups share canonical skeleton scale, camera directions, orthographic scale, materials and lighting. Whole-palm placement is registered by A's inverse palm transform; **B/C are not separately realigned**, and cameras are not tuned per sample. Right-hand front is the historical dorsal direction; an additional fixed palm view checks the palmar side. Palmar directions are labeled for both hands.

Shading uses actual Blender-evaluated vertices with common PyVista/VTK settings, not Blender GUI screenshots. Local wireframes show the same pose's native Multires level-0 control cage, not all edges of the level-3 final surface. Only normal display changes, never geometry.

### Preserve Volume and Thumb Motion Distribution

Toggling Blender Preserve Volume for the same full fist changes the right surface by RMS 0.725 mm, maximum 5.653 mm. Some compression improves, but bandlike wrinkles and unnatural joints remain. This was not integrated at runtime or recommended as an accepted fix.

![Same-pose skinning comparison](../../output/native-pose-audit/boards/volume-palm-region.png)

A candidate with less thumb-root rotation and more motion at the next joint was also compared. It changes pose, not weights, and does not eliminate the root bands; repositioning cannot be declared a model repair.

Regional diagnosis selects triangles by `palm_thumb + thumb.01` weights and measures area ratios relative to open hand. It localizes compression, not volume, penetration depth or contact correctness. Hidden-pixel counts, detail counts and zero out-of-bounds values were not used to establish naturalness.

### Native Intersection Checks: Fist Candidates Still Fail

Additional native subdivided-mesh checks test different fingers and finger/palm triangles, excluding adjacent faces sharing vertices. Open hand, single-finger -45° and opposition show no cross-region intersections in this limited test, which does not establish complete absence of self-intersection.

Palmar fist candidates have 2210 left/2544 right cross-region intersecting face pairs, involving thumb/fingers and neighboring fingers. Preserve Volume still yields 2258 left/2546 right and does not solve it. Counts are not penetration volume or visual severity, but preclude calling this a validated non-intersecting fist.

Three further small native-control candidates used distinct finger abductions and adjusted thumb root/next-joint angles. The lowest counts remain 1399 left/1213 right, with root wrinkles. **They fail natural-fist requirements, do not replace the main comparison and did not trigger contact-solver expansion.**

Data: `native-intersections.json`, `contact-check-intersections.json`; full poses/images: `contact-check/`. VTK surface-boundary intersection may miss within-finger folding, blended-region boundaries and coplanar contact; no penetration depth is measured. Native flexion planes, abduction and contact placement need checking before blaming every intersection on weights/mesh quality.

### Need for Repair Resources and Runtime Requirements

Evidence overturns “native stress pose equals natural fist” and identifies remaining **native geometry/skinning** problems after direction correction. It does not establish that all defects are mesh quality issues or that changing a few weights will solve them.

Priority regions are the `Bone.021 / Bone.017` thumb-root fan-shaped blend, four-finger palmar/lateral MCP blends and hard palm/wrist transitions already present in open hand. Mesh views/original weights locate them directly.

No blind weight edits or pose-corrective shapes were added. Further repair should first compare local weights on a fixed plausible-direction candidate, using the same topology/native controls across four poses. If weights alone cannot preserve joint volume, add corrective shapes for explicit angular domains; do not sculpt a final SVG.

Runtime must retain the same mechanism:

1. Base-weight repairs require re-exporting subdivided mesh/all weights in original modifier order, then comparing Blender and existing LBS vertex by vertex.
2. Preserve Volume requires independent Blender-equivalent dual-quaternion skinning with verified full matrices, weights and scale handling. Continuing with LBS cannot be claimed to preserve its effect.
3. Pose-corrective shapes require vertex deltas, driving local angles and blend rules, explicitly applied before or after skinning. This asset has no such shape keys, and none were implemented at runtime this round.
4. Author thumb scale 1.097131 must be an explicit one-time shape/bind parameter. If retained, update bind/child offsets in a separate asset version and then fix bone lengths; never dynamically stretch per observation.

## Deliverables, Reproduction and Validation

- Native audit: `output/native-pose-audit/native-audit.json`.
- Original file SHA256: `6cca25beb3f48460f977f1e47f76612eb87900b64b71cc8b4627d52e54561f40`, unchanged.
- Native scans: `sweeps/`; corrected candidates: `corrected/`; each contains `native-review.blend`, named timeline, per-pose `full-pose.json` and evaluated meshes.
- Single-variable old-pose replay: `legacy-native/`, `sign-only/`; thumb distribution experiment: `distributed/`.
- Native-shape A/B/C: `comparison-v2/`; fixed-shape control: `rigid-control/`, `rigid-comparison/`. The latter is not the author's original scaled file.
- Extraction equivalence, regional compression and Preserve Volume differences: `stage-evidence.json`.
- [Reproduction instructions](../../scripts/native_pose_audit/README.md), [independent entry](../../scripts/native_pose_audit/run.ps1). Use a new output directory to avoid overwriting results.

Related tests: **31 passed**, covering Phase 0/1 and 8 new audit checks. One pytest cache-permission warning does not affect results. Additional Blender save/replay passed. Checks preserve 394 original files, Phase 0's 12 uncommitted sources/227 outputs, C code lock and old SVG behavior. The known side-view SVG rejection remains, without threshold changes or substitute outputs.

Per-hand solve, deformation and shading times are separate in comparison manifests; native Blender evaluation/save times are in native manifests. The image index aggregates timing without counting dense-mesh rendering as solving. In the native-shape group, median single-hand original-C solve is 0.112 s, sign probe 0.082 s, A deformation 0.033 s and four-view shading 0.374 s.

Default UI/model/production SVG modules are unchanged; `currentColor`, `publication_ready=false` and visible vector fragments are retained. New code is independent; no commit or remote push.

**Conclusion: test-axis/pose-construction errors are localized and minimally corrected in controlled comparisons; extraction did not create the main deformation. New evidence overturns original C's flexion-sign prior. Correctly directed native poses still show local shape problems, so naturalness is not accepted and solver expansion remains paused.**

The reproduction entry completed in fresh `output/native-pose-audit-replay-20260908/`; additional intersection/abduction checks also ran separately. All 861 initial local image-index references exist; supplementary images are saved independently.
