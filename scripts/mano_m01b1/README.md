# M01-B1 reproduction

Independent experiment. **Do not adopt the combined candidate into production.** The report separates improved E stability, successful detection coverage, and failed collision optimization. No new HaMeR inference, UI changes, MANO weights, photographs or outputs are committed by these scripts.

## Assets and dependencies

Reuse `scripts/mano_m01a`, `scripts/mano_m01b`, `output/mano-m01b/{real-v01,stability-v01,synthetic-v01}`, and the saved M01-AH prediction paths referenced by their observations. They are local dependencies, not guaranteed present on another checkout. Obtain MANO through its official licensed distribution; consult `docs/demo/MANO_M01A_NATIVE_VALIDATION_2026-09-09.md`. Do not redistribute the model.

The verified `MANO_RIGHT.pkl` SHA-256 is `45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767`. Both sides use the original B convention: right model, left observations reflected once, output reflected back once. Fixed betas=0. Native units follow M01-A; conventional metre interpretation is not a measurement of the photographed person.

Two existing environments are used, without installation:

- Compute: `D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe` (torch, smplx, numpy, scipy).
- Render: repository `.venv/Scripts/python.exe` (PyVista/VTK, Pillow).

Set `MANO_MODEL_DIR` to a licensed folder containing `MANO_RIGHT.pkl` if its location differs. Never store keys in these scripts. No network calls are made.

## Run order

Run in repository root. Output folders refuse to overwrite existing runs. For a fresh compute replay, set `MANO_B1_OUTPUT` to a new absolute directory. Render scripts also read MANO_B1_OUTPUT; pass new --run/--output paths to visuals.py when reproducing. Do not overwrite old output to compare runs.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MANO_MODEL_DIR='D:/Code/mano_v1_2/mano_v1_2/models'
$py='D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe'
$render='.venv/Scripts/python.exe'
# Set a NEW location when reproducing; this example is not the archived run.
$env:MANO_B1_OUTPUT='D:/Code/COMP5615_F13_03/output/mano-m01b1-replay'
& $py scripts/mano_m01b1/audit.py
& $py scripts/mano_m01b1/diagnose_proxy.py
& $py scripts/mano_m01b1/check_coverage.py
& $py scripts/mano_m01b1/experiment.py --output "$env:MANO_B1_OUTPUT/target-v01"
& $py scripts/mano_m01b1/experiment.py --output "$env:MANO_B1_OUTPUT/sidechecks-v01" --cases E_05/00_right F_05/00_left open_A0/00_left
& $py scripts/mano_m01b1/contracts.py
& $py scripts/mano_m01b1/stress.py --arm frozen
& $py scripts/mano_m01b1/stress.py --arm stability
& $py scripts/mano_m01b1/stress.py --arm collision
& $py scripts/mano_m01b1/stress.py --arm combined
```

For the archived run, the visual entry points were:

```powershell
& $render scripts/mano_m01b1/visuals.py --run output/mano-m01b1/target-v01 --output output/mano-m01b1/target-visuals-v01
& $render scripts/mano_m01b1/visuals.py --run output/mano-m01b1/sidechecks-v01 --output output/mano-m01b1/sidecheck-visuals-v01
& $render scripts/mano_m01b1/stress_visuals.py --arm stability
& $render scripts/mano_m01b1/stress_visuals.py --arm collision
& $render scripts/mano_m01b1/stress_visuals.py --arm combined
```

`audit.py` repeats the four target solves and reconstructs saved geometry. Its version comparison imports the precise M01-B `code_snapshot/core.py` after loading the original native dependencies. Main results reuse exactly saved initial x/common/observations. Noise imports reuse old observation targets and initial states; supplemental fixed-initialization runs freeze both local seed and common camera initialization. Editing reloads the current complete candidate, without HaMeR. Even a failed raw candidate is retained for the experimental sequence, never silently adopted as a UI state or relabelled successful.

## Experimental changes

`Candidate` subclasses the original B solver. No old source is edited. Stability adds `0.8 * (R - R_reference) / (sqrt(2) * radians(30))` to the residual for all local joints, with the same formula for both routes. Each route has its own initial reference; this changes the scientific question compared with neutral-only B. Edits use their current full pose as reference. There is no letter-specific branch, point confidence override, hard DIP lock, shape fitting, or bone scaling.

Collision keeps the old residual and adds a surface term. Region labels are derived from dominant skinning weights; distinct-finger, non-shared-vertex triangles are tested by dynamic AABB broadphase and triangle separating axes. No runtime face-ID exception lists are used. Residuals aggregate squared minimum translational escape distances by finger pair; weight 2, sigma 0.001 native units, tolerance 1e-7. This is a local intersection objective, **not skin penetration depth**, inside/outside classification, or a global untangling algorithm. It does not improve palm coverage or same-finger folds. Open wrist, coplanar containment and region-boundary classification remain limitations. Touching/gapped surfaces have zero force in the explicit tests.

Same 100 function-evaluation budget and stop tolerances in every arm. Forward-mode Jacobians reduce evaluation work without changing the objective; reverse/forward and finite-difference checks are saved. The no-repair forward solver reproduces frozen E x to about 5e-15. Timings of concurrent stress/render jobs are not a fair standalone latency benchmark; core solve, broadphase (included), and outside-solver mesh checks are separately recorded.

All candidates include explicit acceptance/review reasons, unmet targets and convergence status. A lower loss never means naturalness acceptance. Full matrices, camera, x, observations and betas are saved; `.npz` mirrors the JSON and preserves actual mesh evidence. Never replace MANO with only the 21 diagnostic points.

## Retention

This branch has no new Git commit or remote push. `scripts/mano_m01b1/` and the report are new local source files; `output/mano-m01b1/` is ignored and local-only. Protection/source hashes and same-disk snapshots are not an independent backup. Prior M01-A/AH/B data, default asset and production files must pass the final protection audit. Review tags, releases and visual/product acceptance are not created by this experiment.

After rendering, run summarize.py, gallery.py, final_native.py with the compute environment, then finalize.py with the render environment. Run large_edit.py for the separately labelled 55.3px feasible editing counterexample. The protocol experiment field preserves its B base identity; b1 fields and the final Manifest identify this independent extension.

