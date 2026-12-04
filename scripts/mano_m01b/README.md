# M01-B: Dual Initialization under One MANO Solver

Independent CLI; no HaMeR inference, generation APIs or production edits. Results: `docs/demo/MANO_M01B_DUAL_INITIALIZATION_2026-09-09.md`.

## Verified Environment and Dependencies

- Native computation: `D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe`, Python 3.10.11, torch 2.11.0+cu130 (CPU float64 this round), smplx 0.1.28, NumPy 1.26.4, SciPy, MediaPipe 1.0.1.
- Rendering: repository `.venv/Scripts/python.exe`, Python 3.11, PyVista/VTK, Pillow.
- MANO: `D:/Code/mano_v1_2/mano_v1_2/models/MANO_RIGHT.pkl`, SHA-256 `45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767`. Both sides use this asset; left restoration follows validated HaMeR mirroring.
- `scripts/mano_m01a/{native,actions,render,diagnostics}.py`; `output/mano-m01a/audit-v01/right_neutral.npz` (original weights/regions); synthetic tests use three native poses under `output/mano-m01a/actions-v01/`. No duplicated MANO deformation algorithm.
- Full predictions/photos for five hands in `output/mano-m01ah/real-v01` are required for B-H reproduction. Models/photos/predictions stay out of Git.
- Acquisition/licensing follows M01-A and `docs/HAMER_SETUP.md`. Obtain MANO personally under applicable terms at https://mano.is.tue.mpg.de/ ; redistribution/commercial rights are not assumed. No downloads this round.

## Reproduce in Order

Run from repository root, always into **new directories**. Names below are fresh examples and do not overwrite evidence.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$nativePython='D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe'
$renderPython='.venv/Scripts/python.exe'
$models='D:/Code/mano_v1_2/mano_v1_2/models'
$protocol='scripts/mano_m01b/protocol.json'

& $nativePython scripts/mano_m01b/synthetic.py --models $models --protocol $protocol --output output/mano-m01b/reproduce-synthetic
& $nativePython scripts/mano_m01b/prepare.py --ah-run output/mano-m01ah/real-v01 --output output/mano-m01b/reproduce-observations
& $nativePython scripts/mano_m01b/run.py --observations output/mano-m01b/reproduce-observations --models $models --protocol $protocol --output output/mano-m01b/reproduce-real
& $renderPython scripts/mano_m01b/evidence.py --run output/mano-m01b/reproduce-real --output output/mano-m01b/reproduce-visuals
& $nativePython scripts/mano_m01b/stability.py --run output/mano-m01b/reproduce-real --models $models --output output/mano-m01b/reproduce-stability
& $renderPython scripts/mano_m01b/evidence.py --run output/mano-m01b/reproduce-stability --output output/mano-m01b/reproduce-stability-visuals --render-cases E_05/00_right/noise_9109 E_05/00_right/drag_2 E_05/01_left/noise_9109 E_05/01_left/drag_2
& $nativePython scripts/mano_m01b/verify.py --run output/mano-m01b/reproduce-real --synthetic output/mano-m01b/reproduce-synthetic --models $models --output output/mano-m01b/reproduce-checks
& $renderPython -m ruff check scripts/mano_m01b --no-cache
```

`gallery.py --root output/mano-m01b --output <new-directory>` organizes fixed `real-v01 / visuals-v01 / stability-v01 / stability-visuals-v01 / synthetic-v01`; it reports rather than infers. `evidence.py --render-cases` limits images only; actual mesh checks still cover all saved states.

## Solver Contract

- `protocol.json` is fixed before main real comparisons. Observations, manual weights, camera initialization, objective, ranges, stopping and budget are shared. Last six root/camera parameters are bitwise identical per B-P/B-H initial pair; only first 45 local parameters change.
- B-P: deterministic parentwise minimum rotations from original 21-point segment directions, without scaling/HaMeR. XY first becomes image-width-normalized; wrist-relative Z provides only weak direction cues.
- B-H: saved full15×3×3 local matrices convert to equivalent anatomical angles, without21-point reconstruction or initial-angle clipping. Raw global rotation/camera are excluded from the main comparison in favor of the common pipeline. betas=ten zeros.
- Match hands by labels/bbox; stop if mismatch exceeds2 px or a hand is absent. MediaPipe handedness score records identity, not invented per-point confidence. All observation weights are explicit manual1, occlusion unknown.
- MediaPipe Z is not measured depth. Width-normalized `(x, y*H/W, z-z_wrist)` seeds directions; main objective uses only 2D pixels. See [official observations](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python). Raw observations and noisy/dragged targets remain separate.
- Shape/bind offsets fixed, no per-bone scaling. Projection `u=s*(X_rooted-J_wrist).xy+t` has one positive global scale, no simultaneously free focal length, depth translation or shape. This common orthographic camera is not M01-AH's original perspective.
- Reuse M01-A scanned axes: A columns flex, spread, longitudinal; `R_local=A Rx(f) Ry(s) Rz(r) A^T`. Intrinsic XYZ, not axis-angle component clipping. Axes derive from bind geometry; limits are experimental, not authored controllers/clinical certification.
- Smooth pseudo-Huber2D residuals, hinge limits, shared weak neutral/spread/roll priors.100 function evaluations, ftol/xtol/gtol=1e-5, SciPy TRF, torch autodiff. Stopping does not prove global optimum/visual acceptance.
- Collision approximation: two fixed-radius spheres per segment, excluding same-finger and jointly near-palm-root pairs, plus conservative palm ellipsoid. Radii=fixed experimental values×0.75, tolerance0.001 native units, permitting ordinary approach. Skin seams may be missed; actual final meshes must be checked.
- Save full `hand_pose`, `global_orient`, betas, state x, explicit camera, observations, targets and common config. JSON matrices restore meshes through MANOLayer without21-point recovery.
- Image baseline uses common initial root, so optimized global rotations remain visible without per-route upright realignment. Photo projection uses actual solved camera, without display-improving rescaling.

## Actual Local Outputs and Versions

Actual runs: `output/mano-m01b/{observations-v01,synthetic-v01,real-v01,visuals-v01,stability-v01,stability-visuals-v01,checks-v01,gallery-v01}`.

`real-v01/code_snapshot/` preserves initial core.py/run.py/protocol.json matching preregistered hashes for restoration at original relative paths; not a Git commit. Current source subsequently only formats code, fixes an import-name conflict and explicitly rejects degenerate palm points; valid main-sample objectives are unchanged. Final checks compare frozen/current behavior.

Native units stay unchanged, conventionally meters per M01-A, not personal measurements. Code/report remain uncommitted; output, photographs, full predictions and meshes are Git-ignored and local only, without off-machine backup. Protection manifests are hashes, not file backups.
