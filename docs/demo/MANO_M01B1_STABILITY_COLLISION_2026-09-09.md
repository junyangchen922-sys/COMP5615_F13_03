# M01-B1: Open-Hand Stability and Cross-Finger Collision Coverage

2026-09-09. **Conclusion: unwanted distal flexion and small-noise stability of E open hand improve partially; new checks detect F-right misses, but collision optimization does not consistently improve both routes and introduces substantial side effects. The combined candidate must not enter defaults.** Interfaces, experiments, and checks are complete, not natural-hand/product acceptance.

## Actual results first

![E open hand, equal-scale side views](../../output/mano-m01b1/target-visuals-v01/E_05/01_left/comparison_side.png)

Columns: **B-P frozen/combined, B-H frozen/combined**. E combined and stability-only results are essentially equal. B-P distal hooks decrease but remain; B-H improves some extension limits while index distal chooses another flexion solution, not universally better joints. [Full palm](../../output/mano-m01b1/target-visuals-v01/E_05/01_left/comparison_palm.png), [photo projection](../../output/mano-m01b1/target-visuals-v01/E_05/01_left/comparison_photo.png), [raw observations](../../output/mano-m01b1/target-visuals-v01/E_05/01_left/observations.png), [distal 2×](../../output/mano-m01b1/target-visuals-v01/E_05/01_left/fingers_2x.png).

![F right, equal scale; B-H combined fails](../../output/mano-m01b1/target-visuals-v01/F_05/01_right/comparison_palm.png)

F B-P overlap decreases partially, not completely; B-H combined bends the index more and fails point fit, limits, and budget. **This candidate is explicitly rejected**, not an accepted pose. [F 2×](../../output/mano-m01b1/target-visuals-v01/F_05/01_right/fingers_2x.png), [F side](../../output/mano-m01b1/target-visuals-v01/F_05/01_right/comparison_side.png).

[Full gallery](../../output/mano-m01b1/gallery/index.html) covers five hands/four groups, initial states, palm/side/oblique, noise, edits, meshes, and failures. Each view is 900×900, parallel_scale=0.125; no independent beautification of pose/view/length/shape. Noise figures use **unperturbed-sample display coordinates**, preserving actual optimized global changes.

## 1. Frozen reproduction and E root cause

Read actual M01-B report/source/protocol/failures first. Frozen `core.py` SHA `08c4bb26…13d5`, starting working SHA `ea19b9ed…ba26`. Native reconstruction and valid-input loss unchanged; differences were import order, formatting, and degenerate-input rejection. Four original-protocol reruns for E-open/F-right × two routes give **bitwise-identical x**; mesh replay and frozen/current residual differences 0. Six saved noise targets match original seeds bitwise. [Full diagnosis](../../output/mano-m01b1/diagnosis.json)

E is `E_05/01_left`, open left hand on photo right. Photo supports mostly extended fingers, not every joint at 0°. Another hand is near index tip; depth/exact contact uncertain. Other tips are visible without real 3D truth. No evidence to change validated MANO joint/surface-tip mapping; standard proportions/orthographic approximation may differ from photo. No invented point confidence, automatic occlusion labels, or new measured Z.

**Evidence shows camera and local pose jointly compensate 2D layout, not initialization error alone.**

| E open RMS px | Initial | Final camera/global parameters only | Final local pose only | Both final |
|---|---:|---:|---:|---:|
| B-P | 9.31 | 9.67 | 8.92 | 3.16 |
| B-H | 10.49 | 11.17 | 9.21 | 3.69 |

This is a counterfactual decomposition of saved states, not separate optimization. B-P's largest squared-error gains come from points 4, 7, 14, 11, 15, including thumb tip and intermediate joints, not only tips. At fixed final camera, restoring index/middle/ring DIP individually raises RMS 3.16→4.05/4.13/4.29 px; restoring thumb IP raises it to 5.87 px. Local bending benefits 2D fit without equivalent photographic depth evidence.

Old B-P index/middle/ring DIP: 43.9/51.4/53.2°; first two PIP near −5° minimum. B-H has several joints near −10° extension limits. Old B-P final 2D squared residual sum 8.22 versus neutral prior 0.024 and global prior about 0.002: underconstrained directions lack effective pose retention. Limits exclude extreme violations, not unnatural shapes within range.

## 2. Minimal stability candidate and actual gains

Reuse skeleton, axes, ROM, 21-point mapping/projection and add uniform local rotation-matrix retention: `0.8 × (R−R_reference) / (sqrt(2) × radians(30))`. Each route references its own complete initialization; edits reference current complete pose. **Same formula/weight, different references: objectives now include retention of respective initial states and are no longer numerically identical except for initialization.** Frozen and collision-only groups retain no retention term.

No letter/sample-specific straightening, DIP lock, bone-length or betas changes. E B-P index/middle/ring DIP falls to 23.1/30.0/34.2°, RMS 3.16→3.33 px: visible partial improvement, not complete repair. B-H gives 19.4/−10.2/32.9°, still ambiguous.

![E original noise 9110; P above/H below, old clean/noisy then new clean/noisy](../../output/mano-m01b1/stress-visuals-stability-v01/E_05/01_left/noise_9110_side.png)

| E open maximum local rotation change | Frozen P / H | Stability-only P / H |
|---|---:|---:|
| Original seeds 9109/9110/9111 | 26.5° / 26.0° | 12.2° / 9.9° |
| Held-out seeds 9211/9212 | 16.0° / 18.3° | 7.6° / 8.1° |
| Fixed initial state, only observations changed to 9110 | 26.4° / 26.0° | 9.7° / 9.8° |

Noise is per-coordinate Gaussian **standard deviation 1 px**. Fixed-state ablation fixes local pose and shared-camera **initialization**, not camera during optimization. Original reinitialization changes E B-P local initial pose 7.3–13.5°, while B-H local matrices stay fixed; both final changes can approach 26°. Observation-driven solver branching occurs independently, with B-P additionally changing initialization. Not all large rotations are roll.

## 3. F missed collisions and new detection boundaries

![Actual red intersections and old discrete spheres, same position/scale](../../output/mano-m01b1/target-visuals-v01/proxy_crop.png)

Old proxy uses only two small spheres per segment, radii multiplied by 0.75, and excludes every near-palm-base/near-palm-base pair. Intersecting skin lies outside coverage; minimum included sphere gaps remain P=3.175, H=1.932 mm under customary native-meter interpretation. Of 120/128 cross-finger pairs, only 13/12 have nearby proxies in the excluded pairing: **not one exclusion rule alone**; radii and discrete coverage both mismatch. Face-center proximity explains coverage, not exact penetration depth. [Per-face evidence](../../output/mano-m01b1/proxy-diagnosis.json)

New checks directly use deformed triangles, finger labels from dominant weights, shared-vertex adjacency exclusion, dynamic AABB filtering, then separating-axis crossing tests. They detect all 120/128 before optimization; E open/A0 cross-finger counts are 0. Constructed separation, proximity, tangency, crossing cases verify zero penalty/gradient for first three and detection for crossing. Independent VTK mesh checks remain; runtime has no specific face/gesture IDs.

Optimization aggregates minimum translational escape for triangle patches, weight 2, scale 0.001 native units, tolerance 1e−7. This is **not skin penetration depth, signed solid distance, or complete inside/outside testing**. It does not repair open wrists, same-finger folds, or every finger-palm issue; coplanarity, containment, approximate regions remain limited. Proximity is not unconditionally repelled.

| F right | Frozen | Stability only | Collision only | Combined |
|---|---:|---:|---:|---:|
| P actual cross-finger triangle pairs | 120 | 127 | 37 | 55 |
| H actual cross-finger triangle pairs | 128 | 158 | 135 | 131 |
| P 2D RMS px | 7.10 | 7.10 | 7.93 | 8.04 |
| H 2D RMS px | 7.03 | 7.06 | 10.94 | 11.82 |

**Detection coverage improves; optimization candidates fail.** P surfaces partially improve; H intersections do not consistently decrease and bends, limits, fit, and budget fail. Local triangle penalties lack coherent whole-finger escape directions/stable paths; optimization can move crossings to other faces or switch bending branches. This prototype is not reliable global untangling; increasing weights is not a success claim. Counts are not depth or visual severity.

## 4. Side effects, edits, and rejection

![E pointing: combined candidate changes thumb/fold branch](../../output/mano-m01b1/stress-visuals-combined-v01/E_05/00_right/noise_9110_palm.png)

P above/H below; columns old clean/noisy, new clean/noisy. E-pointing B-P combined already has wrong thumb direction without noise; noise changes branches further. Original three seeds reach P=127.5° maximum change; held-out maximum point residual reaches 61.0 px. **Fewer intersecting pairs cannot justify acceptance.** B-H combined is less noisy here, not necessarily better on F, and does not establish general HaMeR superiority.

Other checks: F-left main extended/bent groups remain, with existing local surface issues; retention adds 1 near-boundary H cross-finger pair, explicitly recorded as a side effect. A0 remains open without detected cross-finger intersections. Held-out asymmetric synthetic retains differing finger bends and remains near old results, not neutralized; P/full-pose-perturbed RMS 0.019/0.174 px. This full-pose perturbation is neither HaMeR prediction nor human truth. [Asymmetric views](../../output/mano-m01b1/stress-visuals-stability-v01/synthetic/P.png)

Original cumulative drag sequence reused exactly, saving/restoring current complete pose without HaMeR. Intentional E-open edits still change local rotations about 18°, not locked; E-pointing collision candidates retain large residual/bad-initialization issues. Unreachable +250 px edits leave approximately 193–194 px max residual in stability-only, explicitly unmet with fixed lengths. Supplemental reachable synthetic bend moves index-tip target 55.3 px: old, retention, combined only partially satisfy it, max residual about 11.8 px/local change 26.5°. Retention adds no lock here, but solver still misses the target; large edits are not established usable. Full failures: `large-edit-v01/`, separate from original protocol.

Each `run.json` saves fit, limits, budget, actual crossings, rejection/review reasons. `automatic_acceptance=false`; no lower-total-loss acceptance or bad-initial-state rollback called success. Raw bad candidates remain for sequence comparison, not UI-accepted states. **Combined capability is insufficient for product integration.**

## 5. Verification, timings, and stopping point

- Four frozen target reruns exactly match. Valid-input old/new losses and forward/reverse autodiff agree; new surface-term central differences max about 2.36e−7. Unrepaired forward-autodiff solve differs from original E parameters at most 4.74e−15, excluding derivative-method changes as false gains.
- 30 new main full-parameter replays have vertex difference 0; mirroring/winding, betas=0, fixed lengths, degenerate rejection pass. Main/noise/edit results also receive actual mesh checks; nondetection is no guarantee. Final 2522 historical/tracked files unchanged; default FPS v1 loads. All 148 newly saved full-matrix replays have zero vertex difference; 102 new noise/edit/counterexample independent mesh checks agree with new detection. Snapshot equivalence/full inventory: `final-v01/`.
- Per-hand main solve ranges: frozen 7.14–19.25 s; stability 0.93–3.67 s; collision 9.91–42.31 s; combined 2.50–38.95 s. Budget exhaustion: 1/10, 0/10, 4/10, 2/10. Forward autodiff and fewer iterations both affect time, not pose quality alone; some side tests/rendering ran concurrently, precluding strict latency benchmarking.
- Initial-state historical reads take 0.28–1.08 ms, cache access not MediaPipe/HaMeR inference. New surface checks take 35–72 ms per main result; internal broadphase is included in solving and separately recorded. Independent VTK/rendering times are separate. **Prototype has not passed interactive usability acceptance.**

Reproduction: [scripts/mano_m01b1/README.md](../../scripts/mano_m01b1/README.md). Configuration/actual source snapshots in `output/mano-m01b1/`; M01-A/AH/B untouched. Uses verified MANO_RIGHT, fixed betas=0, prior provenance/license/hashes; no weights/photos uploaded.

Branch `experiment/mano-m01b1-stability-collision`, HEAD remains `c7370d90029ed2509c54544700c212d378a3cddd`. B1 source/report uncommitted; other-member and M01-A/AH/B work retained. Ignored local outputs have no off-machine backup; hashes/same-disk snapshots are not backups. Default UI/model/production solver/SVG/currentColor/golden baseline unchanged; publication_ready=false. No generation, training, push, upload.

**Minimum next suggestion: retain detection/stability comparisons and test collision updates only on F-right/E-pointing with explicit separation direction, bounded local steps, and structural rejection.** E-open retention remains an experimental option, not grounds for any default initializer. Stop M01-B1; no UI, joint two-hand contact, or next phase.


