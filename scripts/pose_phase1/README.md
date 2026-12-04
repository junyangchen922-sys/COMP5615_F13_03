# Phase 1 Independent C Solving and A/B/C Comparison

Workdir: `D:/Code/COMP5615_F13_03`. Report: `docs/demo/POSE_PHASE1_CONSTRAINED_SOLVER_2026-09-08.md`.

Default Demo does not integrate these scripts. Use existing `.venv`, Hands Rigged candidate and frozen Phase 0 data; no training/new models.

## View Existing Results

Open `output/pose-phase1/index.html`. Per-case `C-solutions.json` separates observations, user targets and full poses; `render-manifest.json` records solving, mesh, diagnosis and SVG stages. SVG directories contain parseable `manifest.json` linking full pose and parent sample.

`accepted_with_ambiguity` is not visual acceptance. Red notices cover unreachable input, nonconvergence, insufficient information, export rejection and safe-area failure.

## Minimal Single-Hand Run

```powershell
./.venv/Scripts/python.exe scripts/pose_phase1/solve.py --rig output/pose-phase1/suite/rig-right.json --input output/pose-phase1/standalone-input.json --output output/pose-phase1/standalone-new
```

Input format:

```json
{
  "observations": {
    "points_m": [[0.0, 0.0, 0.0]],
    "provenance": "your measurement source"
  },
  "user_targets": [{"index": 8, "position": [0.02, 0.15, 0.0], "weight": 1.0}]
}
```

The example shows structure only; `points_m` requires all 21 3D points. Optional `confidence` has 21 or21×3 [0, 1] weights. Targets use meters without replacing observations. No A truth, pose matrices or sample labels as solver fields; source text is metadata only.

Outputs: `input-original.json`, `rig.json`, `result.json`, `complete-pose.json`, `transforms.npz`; the last separates `posed_world` and LBS `skinning`. Nonaccepted states return exit2 while retaining usable bounded diagnostics; invalid inputs fabricate no pose.

All runs require fresh nonexistent output directories.

## Rerun A/B/C

```powershell
./.venv/Scripts/python.exe scripts/pose_phase0/freeze.py --output output/pose-phase0 --verify

./.venv/Scripts/python.exe scripts/pose_phase1/suite.py --output output/pose-phase1/replay-suite

./.venv/Scripts/python.exe scripts/pose_phase1/export_suite.py --suite output/pose-phase1/replay-suite

./.venv/Scripts/python.exe scripts/pose_phase1/report.py --suite output/pose-phase1/replay-suite --output output/pose-phase1/replay-report
```

Default numerical suite covers20 inputs. For a subset add `--cases open fist heldout-asymmetric`; renderer/report use that set. Existing A/B reuse matrix-verified Phase 0 images; new input/C render actually. Original side A/C fitting errors are recorded, without diagnostic SVG substitutes.

Runtime checks rig.py/solver.py against `solver-lock.json`, preventing post-held-out algorithm edits under old results. Future algorithm changes require new experiment versions/results, not rewritten locks/baselines.

Report images may link into `output/pose-phase0/`. Preserve relative directory structure when transferring; index.html alone is insufficient.

## Native Untuned Fixture Reproduction

Frozen data: `output/pose-phase1/heldout-native/`. Re-export originals into a new directory:

```powershell
& './output/tools/blender-5.2.1-windows-x64/blender.exe' --background --factory-startup --disable-autoexec 'output/pose-phase0/frozen/output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend' --python-exit-code 1 --python scripts/pose_phase1/extract_heldout.py -- output/pose-phase1/heldout-native-replay
```

This script creates evaluation truth only and is not imported by the solver. Suite uses frozen `heldout-native/`; never overwrite it. Compare newly exported NPZ vertices/faces/weights/transforms separately.

## Full Pose Without 21 Points

```python
rig = CanonicalRig.from_dict(saved_rig)
pose = CompletePose.from_dict(rig, saved_complete_pose)
posed_world = rig.fk(pose)
skinning = rig.skinning(pose)
```

This path calls no observation-point functions. `import_skinning` accepts valid full native transforms, distinguishing tiny numerical noise from real scale/parent-offset changes. Rig files record axis provenance, canonical lengths and binds.

## Checks and Protection

```powershell
./.venv/Scripts/python.exe -m pytest tests/test_pose_phase1.py tests/test_pose_phase0.py fingerspelling-asset-generator/tests/test_candidate_rig_support.py fingerspelling-asset-generator/tests/test_illustration_fidelity.py -q -o cache_dir=output/pose-phase1/pytest-cache --basetemp=output/pose-phase1/pytest-tmp

./.venv/Scripts/python.exe -m ruff check scripts/pose_phase1 tests/test_pose_phase1.py

./.venv/Scripts/python.exe scripts/pose_phase1/verify.py --output output/pose-phase1/verification-new.json
```

Verifier checks394 Phase 0 originals, 12 uncommitted sources/backups, 227 outputs, solver lock, all C full-pose round trips, no scaling, actual SVG/Manifest links, retained side rejection, branch/commit and unchanged tracked files.

Initial v1 thumb-prior development remains in `development-solves.json`, final v1.1 in `development-solves-v1.1.json`. First rendering completed one case before relative/absolute report-path failure; `render.log` and that case's `visuals/` remain. Corrected formal images: `visuals-v1/`, log `render-v1.log`. This path issue is separate from pose/contour failures; first-run evidence was not overwritten.
