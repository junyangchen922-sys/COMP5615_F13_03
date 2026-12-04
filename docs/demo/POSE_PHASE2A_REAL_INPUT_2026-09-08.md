# Phase 2A: E/F/M Real-Input Usability Validation

2026-09-08. **Decision C: specific input-depth/visibility defects and solver branch selection under underdetermined observations still block experimental UI integration.** Better 2D fits with actual exportable SVGs were obtained, but not stable full poses. Native combinations being intersection-free was not a prerequisite, and native scans were not expanded.

[Image evidence](../../output/pose-phase2a/index.html) · [Reproduction](../../scripts/pose_phase2a/README.md)

## 1. Deliverables and Visual Changes

![E: B_structure / Phase 1B C / current C; shading above, actual SVG below](../../output/pose-phase2a/visuals/E_05-comparison.png)

E: pointing/open-hand projections improve, bringing fingertips closer to photographed contact. Folded fingers remain crowded with unclear local separations: pose/intra-hand contact issues, not all attributable to known thenar geometry.

![F: three routes under identical conditions](../../output/pose-phase2a/visuals/F_05-comparison.png)

F: 2D hand placement better matches the photograph, without per-segment stretching for proportions. Interleaved 3D ordering remains wrong and adjoining line boundaries are hard to read. The issue is visible in shaded meshes before SVG and cannot be explained by line-only fixes.

![M: three routes under identical conditions](../../output/pose-phase2a/visuals/M_05-comparison.png)

M: planar wrist/palm/extended-finger layout improves; overlap boundaries remain unclear and some contact intersections exceed Phase 1B. Lower2D residuals do not establish usability. More photo overlays/same-crop details are on the review page.

Main comparisons reuse original camera, shoulder canvas anchor, viewBox and line widths. The only permitted size change is a documented shared isotropic hand-shape scale; no separate shrinking, camera tuning or photo repair. Overlay red points are original MediaPipe estimates, blue/green predictions, yellow residuals. Each hand outline includes occluded parts for diagnostic projection, not final visible outlines.

## 2. Photographs and Coordinate Audit

Originals are existing scan-list `E- (2).JPG`, `F- (2).JPG`, `M- (2).JPG`, not similarly named old Demo copies such as `BSL_E_input.jpg`. Original SHAs, JSON sources/hashes are saved; scan records match frozen image_observations/layout.

**No XY sign/conversion error found.** JSON XY/saved pixel round-trip maximum error is below 6×10⁻¹⁴ px. The fallback transform uses one pixel scale, negates both X/Y into signer_world and uses the explicit inverse for overlays.

**XY scale and Z are not jointly calibrated.** `preserve_image_layout` replaces XY from pixels with `metric_calibrated=false`, while Z retains a separate spatial estimate. Both default-body wrists have Z=−0.1m in all three cases, not measured relative depth. Within-hand Z may be a weak cue; default wrists and mixed-estimator3D lengths are not accurate common-world observations.

Overall model/observation size differs, but uniform scale cannot explain every proportion. M right palm length is about 0.98–0.99× bind, while some proximal observed segments are 1.44–1.60×; thumb/occluded distal segments also differ. Personal proportions, point definitions and occlusion errors may coexist. No per-segment stretching removes them.

Per-point XYZ residuals, axis RMS, active limits, initial parameters, iterations and stopping conditions are in `ablations/<sample>/<trial>.json`. Active limits concentrate on metacarpal lateral motion, folded-finger lateral/flexion and thumb, not automatic permission to loosen bounds.

## 3. Single-Factor Tests and Retained Configuration

**C_2A** is independent `solver.py` v2a.0: one isotropic scale shared by both hands, Z confidence0.1, unchanged joint ranges, 180-iteration budget and 3D acceptance thresholds.0.1 weights squared loss; residuals multiply by√0.1. Rigid full poses and external uniform shape scale are saved separately, without per-bone/per-axis scaling.

Scale is the robust median of both hands' observed/bind segment ratios: E1.0879, F1.0729, M1.1745. It is traceable shape/display estimation, not anatomical calibration or letter-specific manual selection.

|Single factor changed|Result|Decision this round|
|---|---|---|
|Uniform overall scale|Clear benefit for E/M; smaller local benefit for F|Retain as an independent combined factor|
|2D-only data, Z weight0|Smaller XY, but all six hands hit180 iterations and Z drifts; initialization/weak direction priors still contain old depth|Reject; not a purely observable2D truth solution|
|Only reduce Z weight to 0.1|XY improves for all three; weak depth direction retained|Combine with scale|
|Initialization only|Returns near original solution; does not explain main failure|Do not claim extra iterations solve it|
|Prior center changed only to saved neutral local pose|Little benefit; some M residuals worsen|Not retained|
|Stronger neutral prior v2a.1|Nominal inputs converge, but new noise still causes large branch changes|Retained as rejected trial; stable_solver filename does not mean stability accepted|

Neutral priors use saved authored-neutral local rotations, not unknown E/F/M truth or letter labels. Thumb-roll and broader motion priors were checked separately; no per-sample target pose was authored.

2D RMS in pixels, left/right:

|Sample|B_structure|Frozen Phase 1B C|Current C_2A|
|---|---|---|---|
|E|About0/0|7.16/5.08|3.69/3.15|
|F|About0/0|6.61/6.46|3.57/4.36|
|M|About0/0|10.12/10.14|3.50/4.65|

B_structure fits points through existing per-segment repositioning and remains an essential visual comparator. C_2A does not surpass it everywhere in shape/contact; true-rotation recovery error is inapplicable because photos have no A truth.

All six combined solves converge within original budgets, but only E left meets original 5 mm RMS/15 mm maximum 3D residual thresholds; others remain `inconsistent_or_unreachable`. Accepted count did not improve.3D residuals measure deviation from old pseudo-depth, not new 3D accuracy.

## 4. Side Effects and Specific Blockers

![M noise counterexample: same camera and same extra oblique view](../../output/pose-phase2a/visuals/M-noise-counterexample.png)

C_2A with M0.5 px XY noise plus3 mm pseudo-depth perturbation finds a similarly projected solution with thumb-root rotation differing about 115°. Full local-rotation difference is not all unobservable roll or a sole anatomical verdict; shading confirms shape changes. This demonstrates **current solver instability**, not impossibility of every monocular approach.

First round: held-out E_08/F_08/M_06; 3 noise amplitudes×5 seeds×2 hands per case, 90 cold starts, each re-estimating scale. M_06 right fails convergence; M noise has 5 failures. All matrices are finite without nonuniform scale. After stronger-prior trials, new B_07/E_09/F_09 and seeds were held out rather than relabeling seen data. New-prior90 noisy solves still have one nonconvergence and large branch changes; rejected.

**Earliest error layers:**

- Input/coordinates: common XY combined with uncalibrated Z; default wrist depth treated as a target; no per-point visible/occluded/unreliable records.
- Solving: weak depth leaves hidden-thumb/folded-distal branches unstable; stronger neutral priors do not resolve them. This software limitation cannot all be blamed on the model.
- Contact: E intra-hand folding and F/M interleaving remain wrong. Triangle counts locate issues but do not rank quality; M C_2A inter-hand pairs increase over Phase 1B.
- Asset: historical native thenar groove is separately labeled, not counted as new C error; no weights/sculpting changed.
- SVG: exports succeed, but F/M structural junctions/endings remain weak, reflecting both pose-occlusion errors and existing contour/structure-expression limits.

## 5. Targeted Contact Trial and Why It Was Rejected

![F local surface-order trial](../../output/pose-phase2a/visuals/F-order-probe.png)

Visible upper right-hand finger/nail edges support a local depth-order hypothesis recorded in 3 pixel regions of source-annotations.json. Constraints use barycentric points on actual triangles, not collisions between21 skeleton points or automatic skin contact inferred from 2D distance.

Both palms/global placements stay fixed; only index/middle local joints move within original solution±8° and original limits, with surface-order/repulsion constraints. A same-budget unconstrained restart is the control. No full physics or moving hands apart.

Only1/3 regions satisfy order; the other two hit8° trial bounds.2D RMS worsens3.57/4.36 px→5.90/7.05 px: **rejected**. Same-budget unconstrained restart barely changes, so benefits are not attributed to extra iterations.

Original ray-order spans are about 55.9, 40.6, 27.5 mm; after trial30.2, 12.6,−2.9 mm. These are expected-front exit Z minus back entry Z, **not penetration depth**; positive values may also mean separated surfaces in reversed order. Small distal rotations alone are insufficient; shared inter-hand depth coordinates/local occlusion evidence need correction.

## 6. Actual Export and Computational Validation

Three cases×three routes×structure/final yield **18 strict SVG exports**, using the existing full-pose projection entry and original `render_fidelity_svg`. No lowered thresholds or fallback-as-success. currentColor, publication_ready=false and direct visible vectors remain; actual Qt parsing/rendering pass. Review links expose all SVGs, previews, manifests/hashes. Rejected prior/contact trials are not presented as main-route exports.

**48 related tests pass**, 9 new, covering pixel round trips, independent full-pose/uniform-scale recovery, weighted derivatives, no invalid scaling, invalid-input rejection and historical freezes. All prior uncommitted work remains; branch Kejia_Cao and commit1471aa4dbe08ff02c8163bd3413355f4f8965ca6 are unchanged. New experiments remain local, unpushed.

Nominal C_2A single-hand median solve about 0.122 s; two-hand skinning per case0.07 s, shading0.14 s, structure projection/visibility13.5 s, SVG/Qt0.6 s. Projection reskins internally, so that is its stage total, not solve time. Contact-trial solve_s includes plotting/ray rechecks and is not pure-solve performance.

## 7. Decision and Smallest Next Step

Choose **C**, not because “overall unnaturalness” or waiting for all native poses to be intersection-free. Specific blockers: **F/M lack a shared basis for relative depth; M/hidden-thumb observation reliability is unrepresented; noisy solver branch selection is unstable**. These exist in shading, so line-only repairs are insufficient.

Suggested minimum scope:

1. Remove default wristZ as a measurement; separate within-hand relative depth from unknown inter-hand depth with explicit gauges/uncertainty. Two default−0.1m values are not calibration.
2. Give occluded points traceable reliability and use local ordering only where image evidence exists. No attraction for unknown contact; coincident bones are not skin contact.
3. Test two plausible initializations/branches under this representation, using neutral preference and surface feasibility for stability; jointly optimize only F/M problem regions instead of merely loosening bounds, adding iterations or translating hands apart.

This needs experimental solver/input-contract improvement, not new paid models, large-scale training or expanded native scans. Existing photos suffice; no additional images needed. Current results are not recommended for default/experimental UI integration. Main, rejected and failed results plus reproduction entries are delivered for review.
