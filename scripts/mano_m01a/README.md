# M01-A native MANO experiment

Independent CLI only. No API calls, training, production imports or UI wiring.
The model files stay outside Git and are never included in these scripts.

## Asset setup

Obtain MANO from https://mano.is.tue.mpg.de/ under its applicable licence.
Provide both `MANO_LEFT.pkl` and `MANO_RIGHT.pkl`, with the package `LICENSE.txt`
one directory above `models`. Verify against the source/hash table in
`docs/demo/MANO_M01A_NATIVE_VALIDATION_2026-09-09.md`. Do not use mirrors or dummy files.
On this machine, both are already at `D:/Code/mano_v1_2/mano_v1_2/models`.
A different authorised file version requires a new audit, not silent substitution.

The compute environment needs Python 3.10, torch, smplx==0.1.28,
chumpy==0.70, numpy==1.26.4 and scipy. Reuse `docs/HAMER_SETUP.md` for the legacy
package setup; HaMeR checkpoints, MediaPipe and CUDA are **not needed here**.
The process-local NumPy aliases in `native.py` allow the original chumpy pickle;
the asset file and dependency installation remain unchanged.
The render/check environment uses the project's NumPy, PyVista/VTK and Pillow.

## Reproduction

Run at repository root, passing a NEW output root (existing directories are refused).
The following local interpreter paths describe the recovered environment, not a
portable runtime distribution. On another machine set these to your installations.

```powershell
$NativePython = 'D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe'
$RenderPython = './.venv/Scripts/python.exe'
$env:MANO_MODEL_DIR = 'D:/Code/mano_v1_2/mano_v1_2/models'
$env:PYTHONDONTWRITEBYTECODE = '1'
$ExperimentOutput = 'output/mano-m01a-reproduction'

& $NativePython scripts/mano_m01a/native.py --output "$ExperimentOutput/audit-v01"
& $NativePython scripts/mano_m01a/run.py --mode scan --output "$ExperimentOutput/axis-scan-v01"
& $NativePython scripts/mano_m01a/run.py --mode actions --output "$ExperimentOutput/actions-v01"
& $NativePython scripts/mano_m01a/run.py --mode closure --output "$ExperimentOutput/closure-v02"
& $NativePython scripts/mano_m01a/run.py --mode local --output "$ExperimentOutput/local-fold-v01"

& $RenderPython scripts/mano_m01a/render.py --input "$ExperimentOutput/audit-v01" --output "$ExperimentOutput/neutral-views-v01" --wire
& $RenderPython scripts/mano_m01a/render.py --input "$ExperimentOutput/axis-scan-v01" --output "$ExperimentOutput/scan-views-v01" --views palm,side --wire
& $RenderPython scripts/mano_m01a/render.py --input "$ExperimentOutput/actions-v01" --output "$ExperimentOutput/action-views-v01" --wire
& $RenderPython scripts/mano_m01a/render.py --input "$ExperimentOutput/closure-v02" --output "$ExperimentOutput/closure-views-v02" --wire
& $RenderPython scripts/mano_m01a/render.py --input "$ExperimentOutput/local-fold-v01" --output "$ExperimentOutput/local-fold-views-v01" --wire

& $RenderPython scripts/mano_m01a/diagnostics.py --input "$ExperimentOutput/actions-v01" --audit "$ExperimentOutput/audit-v01" --output "$ExperimentOutput/action-intersections-v01.json"
& $RenderPython scripts/mano_m01a/diagnostics.py --input "$ExperimentOutput/closure-v02" --audit "$ExperimentOutput/audit-v01" --output "$ExperimentOutput/closure-intersections-v02.json"
& $RenderPython scripts/mano_m01a/diagnostics.py --input "$ExperimentOutput/local-fold-v01" --audit "$ExperimentOutput/audit-v01" --output "$ExperimentOutput/local-fold-intersections-v01.json"
& $RenderPython scripts/mano_m01a/evidence.py --root "$ExperimentOutput" --output "$ExperimentOutput/evidence-v01"

& $NativePython scripts/mano_m01a/verify.py --poses "$ExperimentOutput/actions-v01" --output "$ExperimentOutput/verification-v01.json"
& $NativePython scripts/mano_m01a/verify.py --poses "$ExperimentOutput/closure-v02" --output "$ExperimentOutput/closure-verification-v01.json"
& $NativePython scripts/mano_m01a/verify.py --poses "$ExperimentOutput/local-fold-v01" --output "$ExperimentOutput/local-verification-v01.json"
& $RenderPython scripts/mano_m01a/test_diagnostics.py
```

To replay one full pose into a new directory:

```powershell
& $NativePython scripts/mano_m01a/replay.py --pose output/mano-m01a/actions-v01/right_index_deep.json --output output/mano-m01a-replay-new
& $RenderPython scripts/mano_m01a/render.py --input output/mano-m01a-replay-new --output output/mano-m01a-replay-new-views --wire
```

`run.py` saves 45 local axis-angle radians, root rotation, translation, beta=0,
asset hashes, native vertices, 16 native joints, parents and fixed camera basis.
No 21-point compression. Native units are retained; no per-finger scale exists.
Direction axes are **derived**, not authored rig metadata. Pose recipes are tests,
not product gesture templates or measured human ground truth.

The runtime uses official MANO pose corrections and LBS. `verify.py` checks the
full axis-angle and matrix APIs, mean/PCA semantics, rigid transforms, and saved
geometry. Its temporary shape/corrective probes never enter action renders.
`diagnostics.py` adapts the existing Phase 0 VTK boundary-test approach to all
MANO faces; it excludes shared-vertex pairs and adds independent strict crossing
confirmation. Its report lists tolerances and limitations; it is not a solver.

For optional fixed oblique evidence, pass `--views palm,back,side,oblique` to
`render.py` and a new output folder. All views use the same framing and scale.
Do not compare different cameras as a before/after repair.

## Result handling

`output/` is ignored. Keep output, native geometry and all restricted assets
local; generated images are not proof of unrestricted redistribution rights.
Do not commit the model package, meshes, cached environment or image results.
Scripts refuse existing output directories/files; prior failed candidates remain
available. The main report records the B decision and the exact limited next step.
A tag or Git commit has not been created for this experiment.
