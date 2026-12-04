# Independent Depth and Illustration Experiment

Results: `output/pose-depth-illustration/index.html`. Default UI/assets/production export do not reference this directory.

Reproduce into a fresh directory (existing results are never overwritten):

```powershell
.venv/Scripts/python.exe scripts/pose_depth_illustration/reproduce.py output/pose-depth-illustration-replay
```

Uses existing .venv (NumPy/SciPy/PyVista/Qt/Pillow). Native actions/weight candidates reuse complete Phase 1B data without downloads/rescans. Retain Phase 0 extraction, Phase 1B frozen config, Phase 2A real input and local BSL photographs.

- `depth.py`: within-hand relative-Z targets, separate display gauge, two initializations; no absolute wrist-Z measurement.
- `real.py`: E/F/M branches/actual surface diagnosis; F relative-depth interval candidate.
- `joint_depth.py`: limited F joint palm/local-pose/relative-depth experiment.
- `curves.py`: bind-space standard curves, anatomical ray snapping, local orientation/occlusion.
- `structure.py`: limited original-contour branch preserving visible-chain endings/short-edge decisions.
- `render.py`: full pose directly to shading/structure/formal SVG; strict failures never use diagnostic substitutes.
- `native_defect.py`: existing limited weight candidate on native full pose with independent actual-mesh export.
- `native_projection.py`: experimental copy of frozen projection adapter, adding explicit native-mesh input only; other behavior unchanged.
- `evidence.py`: equal-scale layout/details only, no retouching.
- `finalize.py`, `browser_check.py`, `verify.py`: metadata, actual Edge/Qt previews and protection checks.

`refresh_style.py` re-exports verified full-matrix local projection caches during iteration; formal reproduction does not depend on pickle caches.

```powershell
.venv/Scripts/python.exe -m pytest tests/test_pose_depth_illustration.py tests/test_pose_phase2a.py -q -p no:cacheprovider
```

All candidates retain uncertainty, not visual/product acceptance. F depth candidate is explicitly rejected; fixed native samples are not photo solutions. Missing right-thumb nail is recorded under rejected resources.

Additional rejected nail-center experiment can rerun independently:

```powershell
.venv/Scripts/python.exe scripts/pose_depth_illustration/nail_candidate.py
```

It locates nails from dorsal bind-mesh centers and tests only fixed native palm/back views. Folded-nail mergers remain unresolved; main resources are unchanged.
