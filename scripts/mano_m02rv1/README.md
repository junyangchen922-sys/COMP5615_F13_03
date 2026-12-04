# M02-RV1 — bounded gap protection experiment

Result: C, neither candidate adopted. No API calls, no default pipeline change. Review:
`docs/demo/MANO_M02RV1_GRADED_GAP_2026-09-09.md`.

Run from repository root using the existing project .venv (Python, NumPy, SciPy, OpenCV, Pillow, PySide6; Edge installed for browser checks). Reuses frozen `mano_m02`, `mano_m02rv`, G01-B renderer and only the M02-S path decoder. No candidate from M02-S is adopted.

The original PNG and prior RV-A/RV-B/F outputs must already be legally available locally. Input and hash are in protocol.json. See historical M02-R/M02-RV manifests for source acquisition. No download or model call is made.

Commands below are for a fresh independent copy/worktree with local dependencies supplied. Existing outputs deliberately refuse overwrite. Do not delete this run to repeat; use a separate copy. `diagnose.py` can reuse an existing replay-B after verifying all path attributes against frozen B.

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
.venv/Scripts/python.exe scripts/mano_m02rv1/diagnose.py
.venv/Scripts/python.exe scripts/mano_m02rv1/repair.py --candidate 1 --output output/mano-m02rv1/candidate-1
.venv/Scripts/python.exe scripts/mano_m02rv1/repair.py --candidate 2 --output output/mano-m02rv1/candidate-2
.venv/Scripts/python.exe scripts/mano_m02rv1/geometry_check.py
.venv/Scripts/python.exe scripts/mano_m02rv1/constructed.py
.venv/Scripts/python.exe scripts/mano_m02rv1/review_rv1.py
.venv/Scripts/python.exe -m pytest scripts/mano_m02rv1/test_rv1.py -q -p no:cacheprovider
```

F regression uses `repair.py --candidate 2 --image output/g01b/deliverables/F_05/candidate.png --baseline output/mano-m02rv/regression-F/B/final.svg --output output/mano-m02rv1/regression-F`. Resolve the exact historical F input/baseline from frozen manifests first; do not substitute a photo or a preview. This run's resolved paths are in final-verification.json.

RV1-1 is individual bounded-arc fallback. RV1-2 is the final allowed grouped-arc fallback with nearby unfitted correspondence. Config JSONs preserve preregistration; repair.py uses the matching literal defaults, not sample IDs. Target boxes enter diagnostics/review only, never repair. The no-argument CLI defaults to candidate1; explicitly select candidate2 and its output path.

All extraction and local operations are in native pixels; output retains512 viewBox through a uniform coordinate transform, not a bitmap resize. Raw reference stage nearest-neighbor mask supersampling is boundary representation, not information recovery. Diagnostics show gray interpolation only for coverage comparison. SVG4x evaluation rerenders actual vector geometry at4096, while local geometry checks rerender at native2/8/16x.

A zero exit code means execution succeeded, not candidate accepted. Both manifests mark fallback_not_success; final graded decision is separate. Current detection of white-hole closures is intentionally narrow and does not guarantee all short-line/gap topology. Source-gray ambiguity and the parent/tiny-hole extraction defect remain.

Outputs and source snapshots are local-only, Git-ignored; hashes are integrity records, not backups. Frozen dependencies were already untracked at start. No normal git checkout of HEAD alone recovers them.
