# M03-T: thumb readability and source provenance

Independent offline diagnostic. No API, new solve, vector fitting, or default changes.

From project root, existing project .venv (NumPy, SciPy, OpenCV, Pillow, PyVista/VTK, PySide6), with lawful local historical outputs and Hands Rigged candidate:
```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
.venv/Scripts/python.exe scripts/mano_m03t/audit.py
.venv/Scripts/python.exe scripts/mano_m03t/study.py
.venv/Scripts/python.exe scripts/mano_m03t/deliver.py
.venv/Scripts/python.exe scripts/mano_m03t/supplement.py
.venv/Scripts/python.exe scripts/mano_m03t/verify.py
```

Run in a separate copy with a fresh output/mano-m03t directory; study/review refuse overwrite. Do not delete current output to rerun. Audit uses RV1 historical protection and M02-R/line-readability locks, not an old HEAD assumption. Defaults in study match the preregistered protocol. No dependency installation or model download occurs.

The core comparison uses 44 complete skinning transforms from the original Hands Rigged pose, without21-point reconstruction. Existing endpoints are measurement only. Baseline vertices and projections reproduce exactly; a 1-level RGB renderer difference is documented. Fixed-shape rigid thumb adjustment preserves lengths and non-thumb matrices, and camera shifts preserve projection/scale rules. These variants are diagnostic, not accepted assets.

The original request's photo/shaded/structure inputs are hash-verified. MANO open AH2 is separately framed and labeled, not a matched cross-model comparison and never used as evidence that the original request had MANO.

Report: docs/demo/MANO_M03T_THUMB_PROVENANCE_2026-09-09.md.
Main gallery: output/mano-m03t/review/index.html.
Detailed sources: provenance.json and review/supplement.json.
Final integrity: verification.json.
Local original input/meshes/full poses and output figures remain excluded from Git and unbacked-up offsite.
