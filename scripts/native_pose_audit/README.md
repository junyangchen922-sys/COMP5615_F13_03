# Native pose audit (independent, no default changes)

The audit diagnoses native controls before changing solver capability. It preserves the original Blender file, Phase 0/1 locks, UI and default asset. No network or model download is needed.

From the repository root:

```powershell
./scripts/native_pose_audit/run.ps1 -OutputRoot output/native-pose-audit-replay
```

The destination must be a **new** directory inside `output`. The entry refuses overwrites and verifies the original Blender SHA256. It requires the existing Blender 5.2.1 distribution, `.venv`, frozen Phase 0 native extraction metadata, and candidate runtime asset. It runs native evaluation, full-pose saving/replay, four fixed camera views, A/B/C and the isolated sign probe, then writes `index.html`. It does not run or modify the Demo.

Current reviewed result: `output/native-pose-audit/index.html`. Report: `docs/demo/NATIVE_POSE_AUDIT_2026-09-08.md`.

## What each group means

- `sweeps`: as-authored pose, single-axis controller sweeps, preliminary deliberately unvalidated positive-X fist. These are diagnostic stress fixtures, **not natural pose truth**.
- `legacy-native`: exact old `fist` replay with original +65 controls and old absolute thumb targets.
- `sign-only`: same old fixture, only four finger controller X signs reversed; thumb remains deliberately wrong to isolate the cause.
- `corrected`: local controller negative-X finger flex; MCP/PIP/DIP use distinct offsets for the fist candidate; thumb uses native local axes and graded increments. Author thumb scale is retained. Naturalness remains visually unaccepted.
- `distributed`: reduce thumb-root rotation and put more movement into the next joint. This changes pose; not an equal-pose skinning comparison.
- `rigid-control`: explicitly remove the authored Bone.018 scale from three otherwise matching poses. This isolates shape compatibility; it is **not the untouched author pose**.
- `comparison-v2`, `rigid-comparison`: native A, B_default, B_structure, frozen C, and C_axis_sign_probe. The latter flips only finger X bounds, temporarily in-process; it does not modify solver.py or switch UI behavior. It retains other failures, including worse open-hand surface error than B_structure.

Each native pose stores all control/deform bone basis matrices, evaluated transforms and full skinning matrices in `full-pose.json`, with evaluated and base-cage mesh arrays in NPZ. `native-review.blend` has named timeline markers: each integer frame is one saved pose. Keep auto-execution disabled when opening; there are no drivers needed for these poses. `verify_blender_replay.py` reopens the file and checks exact-frame evaluation against saved vertices.

The mesh images use actual Blender-evaluated geometry rendered with a common VTK camera and material; they are not Blender GUI screenshots. Four canonical views are held constant. Right hand palm = `palm`, left hand palm = `front`; both naming and camera vectors are saved. Registration removes the native whole-palm placement only. B/C never get an independently refitted camera or registration. The base wireframe is native Multires level 0, not a wire overlay of all level 3 triangles. Geometry is never smoothed by the renderer.

In the first working run only, `comparison/` contains an early aborted diagnostic that exposed authored thumb scaling. `sweeps/*/images/` are initial unregistered diagnostics; compare only `registered-images/`. Neither is a delivery success route.

## Validation

```powershell
./.venv/Scripts/python.exe -m pytest tests/test_native_pose_audit.py tests/test_pose_phase0.py tests/test_pose_phase1.py -q -p no:cacheprovider
./.venv/Scripts/python.exe scripts/pose_phase1/verify.py --output output/native-pose-audit/protected-state-verification.json
```

The artifact tests reference the original reviewed `output/native-pose-audit` directory. The replay command writes a new directory and performs native replay/lock checks inside it without overwriting those reviewed outputs.

No weight repair, shape key, runtime DQ implementation, palm crease addition, solver rollout or product UI change is included. A native Preserve Volume comparison is evidence only: the runtime remains LBS and does not claim to reproduce that option.

Supplemental `contacts.py` checks distinct digit and palm surface regions for triangle boundary intersections, excluding shared-vertex neighbours. It is not a penetration-depth or contact-validity solver. `contact-check` preserves three failed native splay/thumb candidates. The run entry includes these checks; none is promoted to accepted natural-fist ground truth.
