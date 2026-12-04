# Phase 1: Independent Full Pose and Single-Hand Constrained Solver C

Date: 2026-09-08. Basis: [Phase 0 audit/evidence](POSE_PHASE0_DIAGNOSTICS_2026-09-08.md).

## 1. Conclusions and Deliverables

Independent C is implemented with fixed shape, native bind offsets and parent-local rotations. It treats 21 points as soft observations without per-bone scaling.

**C exceeds B_structure for fist, deeper flexion and untuned asymmetric flexion, but not universally.** Complex thumb poses improve only slightly; noise regresses, near-collinear input is severely ambiguous, and real E/F/M fitting fails. Native geometry and existing line-art defects remain unresolved.

Start with the [A/B/C visual comparison](../../output/pose-phase1/index.html). Each case includes A, B_default, B_structure and C where applicable, original observations, actual shading, palm-line-free structure, and actual SVG or explicit export rejection. Click for original size. Main images:

- [Shaded fist comparison](../../output/pose-phase1/visuals/fist-shaded.png)
- [Fist structure comparison](../../output/pose-phase1/visuals/fist-structure.png)
- [Untuned asymmetric flexion](../../output/pose-phase1/visuals/heldout-asymmetric-shaded.png)
- [Remaining complex-thumb issues](../../output/pose-phase1/visuals/heldout-pinch-shaded.png)
- [Noise regression](../../output/pose-phase1/visuals/noise-1mm-shaded.png)
- [Equal-scale 3× fist detail](../../output/pose-phase1/visuals/fist-region-3x.png)
- [Equal-scale 3× complex-thumb detail](../../output/pose-phase1/visuals/heldout-pinch-region-3x.png)

Full metrics/stage timing: [summary.json](../../output/pose-phase1/summary.json). Commands: [experiment README](../../scripts/pose_phase1/README.md).

Stop at Phase 1. No default UI/export integration or complete two-hand contact system.

## 2. Workspace Protection and Scope

Starting branch `Kejia_Cao`, HEAD `1471aa4dbe08ff02c8163bd3413355f4f8965ca6`. Uncommitted work comprised only Phase 0 docs/scripts/tests. Project/ancestor AGENTS.md checks found none; recursive inspection encountered inaccessible `.pytest_cache`, whose permissions/content were not changed.

Twelve Phase 0 uncommitted sources/docs were copied to `output/pose-phase1/protected-uncommitted/` with SHA256; see `start-state.json`. Original `freeze.json` continues to verify 394 production/asset/sample files. Phase 0 outputs, source and contracts remain unchanged.

Additions only in `scripts/pose_phase1/`, `tests/test_pose_phase1.py`, this report and `output/pose-phase1/`. No reset, cleanup, branch switch, commit or push; default remains FPS Arms v1. Hands Rigged is a native-pose candidate only. No palm additions, training, model switching or golden-data edits.

## 3. Validate FK Before IK

### 3.1 Canonical Skeleton and Shape

`CanonicalRig` in `rig.py` stores:

- Bone names, original hierarchy and asset bone indices;
- Global `bind_world` and parent-local `bind_local` transforms;
- Native local axes, local tails, canonical lengths and 21-point mapping;
- Fixed shape_id, units, native-extraction hashes and axis provenance;
- Actual offsets of each metacarpal start inside the palm.

Bind geometry comes directly from existing assets, following the structure-first route's validated preservation of metacarpal roots, never collapsing them to the wrist. Existing structure-first projection, depth, visibility and vector fragments are reused.

After shape selection C has no global/per-bone scale optimization parameters; this experiment uses the existing normalized model. Lengths, bind offsets and original transverse dimensions are fixed. LBS bending may still lose volume, distinct from forbidding fit-time stretching; elimination of all skinning volume defects is not claimed.

Hands uses Blender authored axes; missing FPS axes are labeled `derived-head-tail-reference-axis-NOT-authored`. FPS palm/forearm are originally separate roots and remain so. Without extra forearm pose, an explicit rigid-follow policy applies; independent full forearm transforms can be saved/recovered. FPS tests expression compatibility only, not calibrated anatomical limits for derived axes.

### 3.2 Full-Pose Representation

`CompletePose` saves palm world pose and parent-local bone rotations as explicit xyzw unit quaternions, optionally an independent forearm-root world pose. Files link a canonical rig fingerprint; recovery checks asset/shape/bone set and rigid matrices.

Column-vector convention:

```
P_i = P_parent × bind_local_i × local_delta_rotation_i
S_i = P_i × inverse(bind_world_i)
```

`P_i` is a posed bone transform; `S_i` is the LBS skinning matrix. Externally positioning the palm inverse-solves the native Hands forearm→hand edge, then runs FK down the original hierarchy without discarding that relationship.

Full-pose input/save/recovery never calls the point-observation function. Blender imports rigid-project only measured tiny floating scale/translation noise and record deviations. Above-tolerance scale, shear or parent-offset changes are rejected rather than passed to an optimizer for compensation.

### 3.3 FK Acceptance Evidence

Before IK implementation, both hands' open, 25°/45° flexion, fist, opposition and distal roll were checked:

- Bind-pose skinning matrices equal identity within 1e-12.
- Full-pose save/recovery maximum surface difference is **0.00083 mm** in standardized model units.
- Tests disable `points()` to prove full-pose round trips bypass 21-point compression.
- Random full rotations preserve bind offsets, lengths and rotation singular values.

See `fk-validation.json` and tests. This validates computation against native transforms, not native gesture anatomy.

## 4. Single-Hand C Design

### 4.1 Separate Inputs, Targets and Outputs

Runtime interface:

```
solve_hand(rig, observations, optional_user_targets)
```

No A true rotations, sample names, pose-library indices or other-hand parameters.

- `Observations`: raw 21×3 points, per-point/per-coordinate confidence and source; originals are never overwritten by solving.
- `UserTarget`: separate indices, target positions and weights, not replacements for observations.
- `SolveResult`: full pose, predicted points, state, observation/target residuals, active limits, ambiguity and timing.

`C-solutions.json` stores all three separately. CLI also saves original input bytes, rig, full pose and distinct `posed_world` / `skinning` arrays, rejecting undefined top-level fields so A truth cannot be slipped in.

### 4.2 Variables and Constraints

Joint optimization covers palm translation/rotation and metacarpal/phalanx local XYZ rotations. Fixed canonical FK predicts observations. Palm initialization is scale-free rigid registration; sequential directional alignment only seeds optimization, preserving lengths/offsets.

Objective: confidence-weighted point residuals, local rotation and thumb-orientation priors, soft-L1 robust loss and bounded least squares. Analytic Jacobians are implemented/verified instead of per-parameter numerical differences each iteration. Default data scale: 2 mm.

Local XYZ are intrinsic rotations in authored rest axes. These are **engineering ranges, not clinical joint-range standards or proof for all people/gestures**:

| Segment | X flexion | Y axial | Z lateral |
| --- | --- | --- | --- |
| Four-finger MCP | -20°–105° | ±12° | ±30° |
| Four-finger PIP | -10°–120° | ±6° | ±6° |
| Four-finger DIP | -15°–95° | ±6° | ±6° |
| Four-finger metacarpals | ±15° | ±10° | ±12° |
| Thumb metacarpal | -85°–100° | ±70° | ±75° |
| Thumb phalanges | -75°–105° | ±60° | ±55° |

Four fingers primarily use local flexion with weak lateral/stronger axial priors. Thumb kinematics differ and cannot inherit the same hinge assumption.

### 4.3 Thumb Ambiguity Prior Revised from Development Evidence

The first version pulled thumb twist toward zero; good point fits nevertheless worsened opposition surface RMS from near-zero B_structure to about 1.35 mm. This development result remains in `development-solves.json`.

Before locking evaluation parameters, the existing `_direction_rotation` convention—shortest rotation relative to the palm toward observed segments—was reused as a weak thumb-surface prior. It depends only on bind axes, observed directions and estimated palm, not A. Four-finger local flexion constraints remain. Final v1.1 preserves the development opposition sample without treating arbitrarily chosen zero local twist as observed truth.

This thumb prior merely selects among ambiguities. Untuned compound thumb poses show it cannot recover every native orientation; prior output is not true roll.

### 4.4 States Are More Than a Success Boolean

- `accepted_with_ambiguity`: numerical convergence and residuals within current bounds, while recording nonunique pose; not visual/anatomical acceptance.
- `inconsistent_or_unreachable`: observations/targets cannot be jointly satisfied with fixed shape/current limits.
- `insufficient_information`: too few effective points or a near-collinear palm prevent reliable palm orientation.
- `not_converged`: iteration limit reached; best bounded result/residuals retained, without passing the fit.
- `invalid_input`: invalid nonfinite coordinates, dimensions, confidence or targets; no valid pose output.

Fit acceptance requires effective observation RMS ≤5 mm/max ≤15 mm, plus target-max and palm-degeneracy checks. These experimental thresholds are not calibrated recognition accuracy. Convergence and fit acceptance are separate. Near-collinear input may retain a highly unreliable bounded diagnostic pose, never silently delivered as successful.

Hands solve independently; contact interface/intersection diagnostics remain explicitly `not-enforced`. No contact optimization is implemented.

## 5. Fair Comparisons and Untuned Validation

Retain Phase 0 A / B_default / B_structure; C's main comparator is **B_structure**. Existing A/B matrices match Phase 0 elementwise; original images are reused without new viewpoints. New A/B/C samples share camera, input, shoulder-width display scale, canvas and line width.

Development uses only open, 25° flexion and opposition. `solver-lock.json` saves rig.py/solver.py hashes and parameters before generating/evaluating untuned poses; final checks confirm no changes.

Untuned poses come from an independent Blender script retaining native mechanisms:

- `heldout-asymmetric`: different four-finger bends and slight lateral motion;
- `heldout-pinch`: different four-finger bends and thumb motion combinations.

`heldout-pinch` is a fixture identifier, not a claim of valid physical pinch/contact.

These are evaluation fixtures, not product templates or BSL label lookup. A native transforms go only to evaluation/direct skinning; C receives extracted21 points. Real E/F/M have no A truth; B outputs cannot substitute.

Old B cannot simultaneously represent preserved observations and conflicting user targets because it lacks that dual-input contract. B is explicitly inapplicable for that case, rather than dropping a constraint to manufacture fairness.

## 6. Results: Improvements, Ties and Regressions

Surface RMS below averages per-hand RMS; rotation RMS covers full bone segments. Millimeters refer only to standardized model space.

| Sample | B_structure surface RMS mm | C surface RMS mm | B / C full rotation RMS ° | Assessment |
| --- | ---: | ---: | --- | --- |
| Open | 0.000020 | 0.00009 | About0 / about 0 | Numerical difference, no metacarpal collapse |
| Flexion25° | 0.13726 | 0.11281 | 1.296 / 0.978 | Small improvement |
| Flexion45° | 0.28001 | 0.11301 | 2.942 / 0.978 | Improvement |
| Fist | 0.88411 | 0.01088 | 9.562 / 0.015 | Substantial improvement |
| Opposition | 0.000030 | 0.00007 | About0 / about 0 | Preserved |
| Distal roll30° | 0.60718 | 0.60718 | 6.396 / 6.396 | Unobservable, no recovery claim |
| Untuned asymmetric flexion | 0.48098 | 0.05225 | 5.751 / 0.436 | Substantial improvement |
| Untuned compound thumb | 1.78863 | 1.73279 | 12.349 / 11.439 | Very small improvement; major ambiguity remains |
| 1 mm noise (right only) | 0.62242 | 0.89917 | 2.953 / 3.372 | Regression |

Synthetic contact-E/F/M follow their native poses' error patterns; these are bone-contact stress samples, not full truth for E/F/M photographs.

### 6.1 Shading and Surfaces: What C Repairs

Fist C pad orientations/folded bones approach A, largely eliminating B_structure's tip rotation differences. Untuned asymmetric bends show the same improvement, so it is not confined to equal-angle fixtures.

Metacarpal roots do not collapse; native palm/wrist connectivity/offsets remain. A's palm bumps/depressions, wrist shape and some intersections also remain. Closer to A does not mean matching the polished target illustration.

Compound-thumb C has maximum point error only about 0.0025 mm, but right surface RMS about 1.77 mm/max 7.67 mm. Tiny endpoint residuals do not establish correct surface orientation; full thumb ambiguity/prior limits remain, not solvable merely by increasing point weights.

### 6.2 Abnormal Inputs: No Stretching, but Clear Failures

Below refers to the affected right hand; left input stays unchanged.

| Input | C state | Observation RMS / max mm | Observation |
| --- | --- | --- | --- |
| Single-point outlier (+70,+35,-50 mm) | not_converged | 15.77 / 71.86 | Rigid bones retained; outlier not falsely satisfied |
| Some index segments lengthened2.5× | inconsistent_or_unreachable | 33.14 / 118.42 | No finger stretching; some limits active |
| Near-collinear palm | insufficient_information | 28.64 / 55.20 | Severe orientation ambiguity and worse self-intersection |
| Mild Gaussian noise1 mm | accepted_with_ambiguity | 0.99 / 2.21 | Numerical fit passes but surface worse than B_structure |
| Original observations vs +70 mm user target | inconsistent_or_unreachable | 0.81 / 3.67 | Target residual66.33 mm remains; observations preserved |

Near-collinear right C surface RMS against clean reference is about 72.41 mm, worse than B_structure, with more cross-finger intersections. This is a clear failure: valid lengths/finite numbers do not make it usable. Page/manifest explicitly state insufficient information.

Noisy right C surface RMS is about 1.80 mm. Fixed lengths/local priors do not ensure optimal noisy surfaces: palm estimation, weights and underdetermined rotations may disturb the whole hand. No post-blind-test tuning concealed the regression.

### 6.3 Real E/F/M: Not Ready to Replace Product Flow

All real two-hand inputs return inconsistent_or_unreachable. Per-hand observation RMS:

| Real sample | Left mm | Right mm |
| --- | ---: | ---: |
| E_05 | 5.62 | 24.85 |
| F_05 | 18.47 | 16.57 |
| M_05 | 8.32 | 11.61 |

Current observations, fixed shape and constraints cannot be jointly met. Monocular depth, uncalibrated units/scale, segment relationships and joint constraints may all contribute; **without truth, this round cannot attribute everything to recognition or proportions**. Targeted weighting/normalization diagnosis is needed, not silently unlocking stretch to report success.

### 6.4 Intersection Counts Are Not a Single Success Metric

Fist C right thumb/index and thumb/middle counts return to A's200/140; B_structure has 223/172 and an additional left thumb/index group absent in A. This aligns with surface improvement, but A itself intersects, so it is not proof of no penetration.

Both untuned cases retain18 right middle/ring pairs; reduced noisy counts do not negate surface regression. Near-collinear C adds many cross-finger intersections and explicitly fails. Phase 0 triangle-boundary tests measure no penetration volume/depth and may miss coplanar, same-finger and palm/finger cases; raw counts are not anatomical verdicts.

## 7. SVG, Timing and Automated Checks

### 7.1 Preserve Line-Art Failure

Side-view A/C fail the same original check: `right-bezier-contour-001`, error0.751006, threshold0.75. Structure/final each reject once per route:4 stage rejections. On original `ContourVectorizationError`, strict Phase 1 export:

- Records the original error and sets formal SVG path=null;
- Shows a text error card, without substitute “successful” drawing;
- Retains pose, shaded mesh and numerical diagnostics;
- Leaves Phase 0 diagnostic-only files unchanged, not relabeled formal export.

Other failed C fits may produce low-level diagnostic SVGs, retaining solve state, safe-area status and `publication_ready=false`. Serialization success is not pose acceptance/publication. C uses FK-predicted points for line semantics while originals are separately drawn/saved, not forced to be final skeletons.

currentColor, same viewBox and direct visible fragments remain, without clipPath/new palm resources.66 new SVGs were generated/validated. Each SVG directory has an actual manifest embedding C state and linking observations/full pose/parent sample; metadata additions do not alter drawing nodes.

### 7.2 Separate Solving from Dense Rendering

Across40 single-hand solves, median **0.0613 s**, p95 **0.2355 s**, max **0.4007 s**. Includes initialization, optimization and pose diagnostics, excluding meshes/collisions/images/SVG. In-process timing after Python/assets load, excluding cold start.

Each route separately records:

- Pose reconstruction/solving;
- LBS deformation;
- Surface/collision diagnosis;
- Projection, visibility and structure;
- Shading/error heatmaps;
- SVG serialization;
- Qt SVG rasterization.

Across35 actually redrawn routes, medians: projection/visibility/structure **12.906 s**, shading/heatmaps **0.195 s**, two SVG serializations **0.557 s**, Qt rasterization **0.052 s**. Separate C two-hand LBS **0.068 s**, surface/contact diagnosis **1.652 s**. Dense-mesh projection/visibility dominates, not single-hand IK.

Existing A/B reuse Phase 0 matrices/images and explicitly record no redraw, without fabricated current timing. See summary.json distributions. Seconds of dense rendering are not C solve time or default Demo end-to-end frame rate.

### 7.3 Required Checks

**32 related tests passed, 22.92 seconds**:17 new plus Phase 0/candidate rig/structure-first checks. Coverage: uncompressed full-pose round trips, random FK offsets/lengths/rigidity, invalid scale/offset rejection, analytic Jacobian verification, open preservation, abnormal/conflicting/missing inputs, unobservable roll, no source-label solving and derived-axis provenance.

Independent CLI re-solves saved-rig/observation fist to the batch's identical serialized pose. All 40 full-C round trips have max matrix difference about 1.67e-15; skinning singular values deviate from 1 by at most 5.11e-15. 394 originals, 12 Phase 0 uncommitted files/backups and 227 Phase 0 old outputs pass hashes; see `final-verification.json`. Final code reruns open C export with matching two SVGs/full pose; see `reproducibility.json`. Ruff passes; no old expectations/golden baselines changed.

These checks do not replace manual hand/line-art acceptance. Default UI interaction was neither changed nor reaccepted this round.

## 8. Code and Next-Step Boundaries

- `rig.py`: canonical shape/bind, full pose, FK, save/recovery and skinning matrices.
- `solver.py`: single-hand soft-observation IK, analytic Jacobian, limits, priors and states.
- `solve.py`: independent input/output CLI.
- `extract_heldout.py`: native untuned fixture generation for evaluation only.
- `suite.py`: numerical A/B/C, without fabricated A for real inputs.
- `render.py` / `export_suite.py`: actual staged rendering with strict SVG rejection.
- `report.py`: aggregates actual generated images/metrics.

No contact solving, default UI integration, model replacement or training. Remaining work: noisy palm/pose stability, useful degenerate-input fallback, thumb saddle-joint/axial priors, real-observation units/confidence and independent contour-fitting defects.

**Implementation complete; related checks pass; C exceeds B_structure on some poses, but generality/real-photo applicability fail. Stop at Phase 1 for review, without automatically entering the next phase.**
