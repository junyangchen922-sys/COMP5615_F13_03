# Phase 2A Code and Reproduction

Main results: `output/pose-phase2a/index.html`. Retained v2a.0 (uniform scale+weak depth) is not product acceptance. `stable_solver.py` v2a.1 is a rejected neutral-prior trial; its name does not certify stability. Default UI/export do not import these modules.

## Safely Reproduce the Main Route

Run from project root into a nonexistent directory:

```powershell
.venv/Scripts/python.exe scripts/pose_phase2a/reproduce.py --output output/pose-phase2a-replay
```

Recomputes all three full poses, shape transforms and diagnostics from identical frozen input. Actually replayed into `output/pose-phase2a/replay-check`, with maximum full-matrix difference0 for all cases.

For actual three-route SVGs/Qt previews, choose another new directory:

```powershell
.venv/Scripts/python.exe scripts/pose_phase2a/reproduce.py --output output/pose-phase2a-export-replay --export
```

All actual export stages ran this round; replay rechecked poses without duplicating18 SVGs. `export.py` uses the original strict exporter, preserving strict-rejected failures without diagnostic substitutes. Uses existing `.venv`/candidate assets; no downloads/training.

Verify current results:

```powershell
.venv/Scripts/python.exe scripts/pose_phase2a/verify.py
.venv/Scripts/python.exe -m pytest tests/test_pose_phase0.py tests/test_pose_phase1.py tests/test_native_pose_audit.py tests/test_pose_phase1b.py tests/test_pose_phase2a.py -q -p no:cacheprovider
```

## Files and Experiment Order

- `inputs.py`: provenance, saved pixel/world transforms and shared scale. Report explicitly documents uncalibrated within-hand/global Z.
- `solver.py`: v2a.0 reuses frozen Phase 1B axes/FK/limits; uniform scale and rigid full pose remain separate. Original3D acceptance thresholds persist; weighted projection fitting is not3D acceptance.
- `ablate.py`, `combine.py`: executed single-factor/combined diagnosis. They write default diagnostic directories; do not rerun over evidence. Use new-directory entries above for normal reproduction.
- `prior_ablate.py`, `stable_solver.py`: existing-neutral roll/motion prior trials, rejected.
- `robustness.py`, `robustness_stable.py`: two independent real held-out/noise rounds. Second uses B_07/E_09/F_09/new seeds; first is now diagnostic data.
- `contacts.py`: reuses limited intersections; counts are not penetration depth/naturalness.
- `surface_order_probe.py`: image-boundary-based local ordering, fixed palms, index/middle-only changes and same-budget control. Rejected. `overlap_mm` is ray-order span, not depth; `solve_s` includes rendering/ray rechecks.
- `ambiguity.py`: reproduces an M noise counterexample without native A truth.
- `export.py`: explicit full matrices, existing strict SVG, metadata/manifests and actual Qt previews.18 main exports succeed; every failure path retains strict exceptions.
- `evidence.py`: actual-image layout only; `verify.py` checks history, provenance, matrices, SVGs and links.

## Full-Pose Storage

`ablations/<sample>/scale_depth.json` separates full local rotations/palm transform in original unit shape from uniform `shape_to_scene`. Display matrices = shape_to_scene × original rigid skinning matrices. Same scale for both hands; no per-bone/per-axis stretch. `results/<sample>/C_2A/solution.json` holds export records; `pose.npz` feeds mesh matrices directly without21-point reconstruction.

`input-provenance.json` traces photos/observations; red points are estimates, not manual truth.0.1 is the Z squared-loss confidence weight; XY is more reliable but lacks per-point occlusion labels. Initialization/weak direction priors still use pseudo-depth, so zero-Z data trials are not promoted as purely observable2D recovery.

## Protection Contract

`baseline-lock.json` protects Phase 0/1/1B/native-audit sources; `candidate-lock.json` and `candidate-stable-lock.json` freeze the two versions. Historical originals were neither massively recopied nor edited. Experiments are independent. Future changes require new versions/directories, never altered locks to conceal history.
