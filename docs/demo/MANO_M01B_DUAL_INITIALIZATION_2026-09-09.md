# M01-B: Dual Initialization under a Shared Constrained MANO Solver

2026-09-09. **Decision D: shared-solver branch stability and actual skin-collision coverage are insufficient to determine reliably whether HaMeR merits integration.** HaMeR has local E-open initialization/result advantages but no consistent E/F surface gain; neither default adoption nor dismissal based on mean point error is justified.

![E open full equal-scale comparison](../../output/mano-m01b/visuals-v01/E_05/01_left/shaded_comparison.png)

![F right actual intersections](../../output/mano-m01b/visuals-v01/F_05/01_right/intersection_comparison.png)

Fixed columns: **B-P initial, B-P solved, B-H initial, B-H solved**; rows palm, side, oblique. Each cell 900×900, clickable. Shared initial root defines display frame; no result-specific straightening/shrinking.

[Full gallery](../../output/mano-m01b/gallery-v01/index.html) includes all five hands' photos/raw observations/four projections/three views/wireframes/equal-scale crops, plus predetermined first-noise and second-drag displays. Failed routes are not discarded.

## Visual findings before error metrics

| Sample | Solved B-P / B-H observation | Judgment |
|---|---|---|
| E right, pointing hand on screen left | Severe B-P initial folds become readable; both retain pointing, but thumbs choose different branches and folds retain sharpness/intersections | Both improve but fail naturalness; B-H not consistently superior |
| E left, open hand on screen right | B-P bends multiple distal joints palmward; B-H less so, but some joints reach extension limits and thumb/distals remain unnatural | Lower B-P 2D error is not victory; B-H local advantage does not certify correctness |
| F left, blue wristband on screen right | Both converge closely, preserving two extended/down-folded groups; cross-finger penetration greatly reduced, local thumb/palm intersections remain | Cannot credit HaMeR or collision term alone; contact unverified |
| F right, screen left | Both end with index/middle sides merged/interpenetrating, false boundaries; main groups remain | Clear failure beyond native same-finger creases |
| A0 left, held-out low-resolution open palm | Nearly identical final hands, readable, no detected self-intersection; thumb still differs from photo | Further experimental candidate, not product/fine-naturalness acceptance |

No shared whole-hand dorsal reversal or 180° palm flip found, but not proof of every local axis/roll. Local changes require separate interpretation, not all axial twist. Photos lack 3D truth; no human 3D accuracy or true two-hand contact from independent depths is reported.

## Fairness and new data boundaries

Only local-pose initialization differs in the main comparison. Each hand's initial three root parameters, uniform projection scale, and two translations are bitwise equal; observations, weights, ROM, priors, collision proxy, budgets, and stopping rules are shared. No B-H-only HaMeR anchor.

- B-P rereads **raw MediaPipe detections**, initializes segment directions with parent-child minimum rotations; no edited JSON or HaMeR skeleton.
- B-H reuses complete M01-AH 15×3×3 local rotations without HaMeR calls or 21-point compression. Original HaMeR global rotation/camera are replaced by the common initialization; B-H projection is not a copy of M01-AH perspective.
- Always betas=0; bind origins/parent offsets/lengths retained, no per-bone scaling. Matrix entry does not add MANO mean again.
- XY first becomes original-image pixels; initialization directions use common image-width units `(x, y*H/W, z-z_wrist)`. Z only helps shared palm orientation and B-P segment initialization, **never a measured residual or true depth**. Scaling follows [official MediaPipe definitions](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python), not millimeter calibration.
- Left image X reflects once into common right-hand coordinates and mesh/projection restores once with reversed winding. Labels match M01-AH boxes; no MANO_LEFT used to interpret right rotations.
- Handedness score records identity only. No per-point confidence; all 21 manual weights are 1, all occlusions unknown. Noise/drag targets saved separately from raw detections.
- Shared **scaled orthographic projection** with one positive scale/2D translation, not simultaneous focal length, depth translation, or shape optimization. It remains approximate; real perspective/proportion effects cannot be excluded.

## Minimal solver implementation

`scripts/mano_m01b/core.py` reuses smplx.MANOLayer, M01-A axes/native geometry. Local rotation is `A Rx(flex) Ry(spread) Rz(roll) Aᵀ`, A derived from bind segments and verified palmar side, not clipped axis-angle components. Axes are geometry-derived and ROM explicitly experimental, not authored axes or clinical limits.

Shared objective: robust 2D pseudo-Huber, local-ROM hinge, moderate neutral/spread/roll prior, weak global orientation/scale prior, limited collision proxy. 51 variables: 45 local angles + 3 root rotations + log scale + 2D translation. Both at most 100 evaluations, ftol/xtol/gtol=1e-5; numeric stopping is not global optimality or natural pose.

`protocol.json` written before real comparison; no per-letter weights/drawing changes after seeing results. Open/single-finger synthetics check interfaces; asymmetric synthetic/A0 held out without per-sample tuning. Three real photos/five correlated hands are not five independent users or a general gesture set.

## Points and actual skin require separate evaluation

| Sample | B-P initial→final RMS px | B-H initial→final RMS px | Actual cross-finger triangle **pairs**, P initial→final / H initial→final |
|---|---:|---:|---:|
| E right | 19.62 → 4.53 | 19.79 → 4.77 | 120 → 26 / 101 → 80 |
| E left | 9.31 → 3.16 | 10.49 → 3.69 | 0 → 0 / 0 → 0 |
| F left | 24.92 → 6.58 | 27.72 → 6.59 | 110 → 0 / 127 → 0 |
| F right | 25.93 → 7.10 | 22.11 → 7.03 | 74 → 120 / 62 → 128 |
| A0 left | 7.91 → 2.11 | 10.68 → 2.11 | 0 → 0 / 0 → 0 |

Cross-finger counts exclude finger-palm/same-region intersections: E-left results still have 9/12 finger-palm pairs, F-left 14 each. Full classifications, face IDs, strict crossing checks: `visuals-v01/mesh_diagnostics.json`. Dominant-weight regions are approximate; pairs are not independent harms or precise penetration locations.

Proxy uses two conservative-radius spheres per segment plus a palm ellipsoid, excluding same-finger and normal near-palm-base connections with proximity tolerance; no skin-contact solving. Some initial states activate it, but **all main final proxy residuals are 0 while E/F skin still intersects**. Coverage is inadequate; increasing a zero missed-region penalty's weight cannot help.

F-left improvement therefore does not prove repaired collision, and F-right new crossings are not just original creases. Spreading fingers/dropping bend targets is not success. Limited handling is connected but unresolved; no expanded physics or blind weight changes.

Actual mesh checks inherit M01-A: VTK zero box/cell tolerance, shared-vertex exclusion, strict edge/face recheck (plane 1e-7 native units, barycentric-edge exclusion 1e-6). No penetration depth/volume; coplanarity, containment, adjacent folds may be missed. Nondetection is not a guarantee, and same-region crossings are not automatically asset defects.

## Noise and dragging: runnable but insufficiently stable

Both E hands use seeds 9109/9110/9111, independent per-coordinate Gaussian standard deviation 1 px, identical targets across routes. 12 import re-solves; cumulative index-tip `(+8,-6) px`, then thumb-tip `(-6,+6) px`, 8 edits. Edits restore current complete pose, not reinitialize/rerun HaMeR.

- Import noise maximum local change: B-P **58.6°**, B-H **53.9°**; both exceed preregistered 25° alert in 4/6 cases. E-right mainly thumb CMC/IP and index; E-left smaller but still about 26°.
- Root changes approximately 0.2–8.2°; large changes are mainly local, combining flexion/spread/twist, not recovered true distal roll.
- Example E-right seed 9109: both final cross-finger counts become 106 versus clean P=26, H=80. Actual mesh side effects cannot be ignored for point preservation.
- Sequential edits save/restore/run, with max local changes from unedited P=38.0°, H=57.5°. Intentional dragging may require large rotations, so angles alone do not decide error; images/intersections remain. B-H E-right step 2 also exhausts budget.
- Instability indicates 2D targets/weak priors allow branches; forcing stronger neutral priors until all fingers converge is not a solution.

Displays show first noise and second drag; all 20 solves/40 states are saved and mesh-checked, not just attractive results. Manual action counts/time savings were not measured.

## Verification and timings

**Interfaces complete; some poses are experimental candidates; natural-hand and product-usability acceptance have not passed.**

- Synthetic open, moderate single-finger, held-out asymmetric: 6 valid solves, max 2D RMS about 0.00061 px; same-model contract verification, not human accuracy.
- ±5° scans of 15 local joints, matrix/anatomical-angle conversion, 21-point mapping, reflection/projection pass. Autodiff versus independent central differences max about 7.48e-9.
- 20 main initial/final full-matrix replays have zero vertex difference; max bone-length change 6.94e-17 native units. Native units unscaled, customary M01-A meters, not subject measurements.
- Contradictory 250 px tip target leaves **211.10 px** maximum residual despite numeric stopping; fit gate fails explicitly without bone stretching. Degenerate palms with unidentifiable orientation/scale reject rather than return false success.
- Main numeric stopping: B-P 4/5, B-H 5/5; missing case B-P E-open. Noise B-P 6/6, B-H 5/6; edits B-P 4/4, B-H 3/4. **Stopping statistics, not gesture success rates.**
- B-P direction initialization 0.65–1.71 ms; B-H cached matrix reads 0.33–1.02 ms. Cache access does not make HaMeR free: M01-AH warm forward 39–41 ms, first 271 ms, load 9.35 s, plus 2.69 GB weights/environment.
- Main CPU float64 single-thread solve means B-P 11.24 s, B-H 11.77 s over five hands; ranges P=8.00–19.25 s, H=7.14–14.87 s. Rendering/intersections separately timed and excluded. Supplemental timings do not establish millisecond advantages.
- Ruff, frozen/current objective equivalence, actual native loading, and file protection: `final-v01/`. No UI execution/acceptance claim.

## Code, assets, and stopping point

Branch `experiment/mano-m01b-dual-initialization`, HEAD remains `c7370d90029ed2509c54544700c212d378a3cddd`; starting branch `experiment/mano-m01ah-full-pose`. M01-A and M01-AH reports/failures unchanged. 1347 protected existing files; final results in manifest/verification.

Code/reproduction: [scripts/mano_m01b/README.md](../../scripts/mano_m01b/README.md). Output: `output/mano-m01b/`; photo/full HaMeR sources: `output/mano-m01ah/real-v01`. MANO_RIGHT: `D:/Code/mano_v1_2/mano_v1_2/models/`, SHA-256 `45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767`; the M01-A licensing audit applies, no redistribution claim.

Protocol/core hash registered before running; matching source in `real-v01/code_snapshot/`. Current code later only reformats, fixes experiment module name collisions, and rejects degenerate input; real-sample objective/thresholds/budget unchanged. Uncommitted source is not an existing Git rollback point.

Code/report uncommitted; M01-A and M01-AH work retained. All outputs/photos/full parameters/meshes ignored and local without off-machine backup. Hashes are not backups. Default UI/model/solver/SVG/frozen baseline unchanged; no generation, training, purchase, upload, or push.

Minimum next step: test shared-solver fixes for **E-open distal branches** and **F-right missed inter-finger collisions**: retain interpretable open pose without hard-fitting all points, and actually cover known skin crossings with constraints. Retain/rerun B-P/B-H with identical noise. Add a few clear independent photos with readable occlusion before deciding optional HaMeR initialization; no need for all gestures/full physics first.

**Stop at M01-B: no default UI, joint two-hand contact, or large-model generation.**
