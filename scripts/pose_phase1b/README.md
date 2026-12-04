# Phase 1B Independent Experiment Entry

Candidate experiments only; default UI/production SVG do not call this directory. Frozen C: `scripts/pose_phase1/solver.py`; new C: local solver.py. Do not overwrite solver.py, axes.py or asset_axes.json locked by config-lock.json.

## View and Recheck Existing Results

Run from project root:

```powershell
.venv/Scripts/python.exe scripts/pose_phase1b/verify.py output/pose-phase1b
.venv/Scripts/python.exe -m pytest tests/test_pose_phase0.py tests/test_pose_phase1.py tests/test_native_pose_audit.py tests/test_pose_phase1b.py -q -p no:cacheprovider
```

Open `output/pose-phase1b/index.html`.54 comparisons, 121 independent native scans and 27 full native actions actually exist, with fixed camera/scale per image. Reproduction does not rewrite historical-entry corrections/backups.

## Full Rerun into a New Directory

```powershell
powershell -NoProfile -File scripts/pose_phase1b/run.ps1 -OutputDirectory output/pose-phase1b-replay
```

Output must not exist; use `output/<new-name>` to preserve relative links. Requires project `.venv` NumPy/SciPy/PyVista/VTK/Pillow, Blender 5.2.1, Phase 0 frozen .blend/candidate asset, frozen C and original inputs. No downloads, original-file edits or default switching. Native images/full poses/dense meshes require substantial disk; existing results need no rerender to inspect.

All orchestration stages ran and were verified separately. New run.ps1 received syntax checks but the entire dense render was not repeated. Stop at any failed stage, retain evidence and never clean old directories.

Steps:

1. native.py applies scan-recipes.json/action-recipes.json to the original .blend, saving controls, full matrices, meshes/native-review.blend; uniformly removes author thumb pose scale. Scans/actions do not call new C.
2. render_native.py generates four views with palm/back labels/skeleton overlays, reusing `native_pose_audit/render_native.py` for shading/cages.
3. calibrate.py creates a **new file**, refusing overwrite by default. C always uses locked asset_axes.json, not rerun data as silent tuning. Original recalibration exactly matches; different output roots alter evidence paths/manifest hashes, so compare semantic axes/binds/motion definitions.
4. evaluate.py compares A_native/B_structure/C_frozen/C_1B. C receives only 21 points/config; saves full poses, residuals, per-bone rotations, surface differences and separate timings. Real E/F/M have no A truth.
5. contacts.py runs limited same-hand regional/real two-hand intersection diagnostics; zero is not naturalness.
6. weight_trial.py is a rejected limited weight comparison, reading originals and writing separately. check_weight_topology.py checks original vertices/polygon hashes; verify_weights.py checks same poses/runtime reproduction. Only recorded base-cage retriangulation of nonplanar quads may differ; dense final triangles must match exactly.
7. evidence.py lays out actual images without retouching; verify.py checks history, locks, full-pose replay, rigid skinning matrices, links and unchanged production files.

## Full-Pose Replay

Open actions/native-review.blend in Blender; inspect frames starting at 1 in actions/manifest.json recipe order. Each saves native controls/constraints. CLI verification:

```powershell
output/tools/blender-5.2.1-windows-x64/blender.exe -b output/pose-phase1b/actions/native-review.blend --python scripts/native_pose_audit/verify_blender_replay.py -- output/pose-phase1b/actions
```

Native actions are test candidates only. `multi-fist-candidate-*` does not mean natural-fist acceptance; old fist is confirmed wrong-direction stress. Distal roll30 is an insufficient-information counterexample.

## Interface and Future Boundaries

`axes.load_profile(rig)` validates asset version, mapping, bind and orthonormal frames; uncalibrated models cannot reuse rules. `solver.solve_hand(rig, Observations(...))` returns full parent-local rotations, palm transform, residuals/ambiguity. Full poses retain native-axis representation, distinct from skinning matrices.

New C is not in production. Future axis/prior changes need new versions/locks, preserving these outputs/config. Do not change frozen C or rewrite thresholds to match naturalness claims.
