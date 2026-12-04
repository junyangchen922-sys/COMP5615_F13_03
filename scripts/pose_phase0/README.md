# Phase 0 Independent Diagnostics

Full report: `docs/demo/POSE_PHASE0_DIAGNOSTICS_2026-09-08.md`.
Delivery overview: `output/pose-phase0/index.html`.

Run from `D:/Code/COMP5615_F13_03` with existing `.venv`. This neither launches via Demo nor changes defaults. Native tools also require existing Blender 5.2.1 and the authorized local Hands Rigged original.

## Verify Frozen Files

```powershell
./.venv/Scripts/python.exe scripts/pose_phase0/freeze.py --output output/pose-phase0 --verify
```

Verify SHA256 of each original/frozen copy. Any change stops the experiment; do not edit old freeze.json to hide it. Create a new baseline.

## Shortest Rerun

Output must not exist. Do not reuse directory names to overwrite history; choose a new name for another run.

```powershell
./.venv/Scripts/python.exe scripts/pose_phase0/run.py --output output/pose-phase0/replay-new --cases open side --models hands
```

A_full directly uses extracted full matrices; B_default/B_structure use identically defined21 points. Side A preserves baseline contour-preflight failure and emits labeled diagnostic-only SVG, neither runner crash nor normal export success.

## Rebuild from the Original Asset

Outputs below go to new directories, leaving delivery intact. `freeze.py` records the then-current worktree; changed production code creates a new baseline, no longer original 1471aa4. Reproducing this round requires passing original freeze checks.

```powershell
./.venv/Scripts/python.exe scripts/pose_phase0/freeze.py --output output/pose-phase0-repeat

& './output/tools/blender-5.2.1-windows-x64/blender.exe' --background --factory-startup --disable-autoexec 'output/pose-phase0/frozen/output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend' --python-exit-code 1 --python scripts/pose_phase0/extract_native.py -- output/pose-phase0-repeat/native

./.venv/Scripts/python.exe scripts/pose_phase0/run.py --base output/pose-phase0-repeat --output output/pose-phase0-repeat/hands --cases open flex25 flex45 fist opposition --models hands

./.venv/Scripts/python.exe scripts/pose_phase0/run.py --base output/pose-phase0-repeat --output output/pose-phase0-repeat/hands-continuation --cases side twist30 contact-E contact-F contact-M --models hands --real E_05 F_05 M_05

./.venv/Scripts/python.exe scripts/pose_phase0/run.py --base output/pose-phase0-repeat --output output/pose-phase0-repeat/fps-compatibility --cases open fist opposition contact-F --models fps --real E_05 F_05 M_05

./.venv/Scripts/python.exe scripts/pose_phase0/report.py --base output/pose-phase0-repeat
```

The three directory names support report assembly. `report.py` rebuilds summaries/statistics/uniform-crop comparisons only, never original SVGs. Full per-case matrices, observations, errors, cameras and export statuses remain in manifests/NPZ/JSON.

New freezes collect tracked files and specified resources. Uncommitted experiment source is separately preserved in delivered `experiment-code/` with SHA256; freeze does not automatically collect every untracked file.

## Checks

```powershell
./.venv/Scripts/python.exe -m pytest tests/test_pose_phase0.py fingerspelling-asset-generator/tests/test_candidate_rig_support.py fingerspelling-asset-generator/tests/test_illustration_fidelity.py -q -o cache_dir=output/pose-phase0/pytest-cache --basetemp=output/pose-phase0/pytest-tmp
./.venv/Scripts/python.exe -m ruff check scripts/pose_phase0 tests/test_pose_phase0.py
```

Native full-input tests require local `output/pose-phase0/native` and explicitly skip if absent; other mathematical/contact checks do not require originals.

## File Responsibilities

- `freeze.py`: freeze/verify production files and relevant assets.
- `extract_native.py`: Blender full matrices, local axes, weights and evaluated meshes.
- `run.py`: A/B with fixed input/camera/scale; no A truth for real input.
- `projection.py`: independent full-pose projection and experimental failure-diagnostic serializer.
- `metrics.py`: rotations/roll, lengths/connections, surface errors and triangle contact.
- `render.py`: actual VTK shading, Qt SVG rasterization and skeleton images; no generative images.
- `report.py`: aggregates evidence without redrawing individual SVGs.
- `c_contract.json`: future C input/output boundaries; no new solver implemented.

Limits: synthetic contacts are not E/F/M gesture truth; real inputs have observations only. FPS is cross-bind compatibility, not native truth. Surface mm are normalized units; intersection counts are not penetration volume/anatomical acceptance. Preserve `currentColor`, `publication_ready=false` and original failure reasons.
