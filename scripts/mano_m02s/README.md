# M02-S v01: bounded vector refit of existing generated PNG traces

Offline only. No API imports/calls, new image generation, pose/model/UI changes or pushes.

Read ../../docs/demo/MANO_M02S_SMOOTH_STRUCTURE_2026-09-09.md and
../../output/mano-m02s/review/index.html. S2 is a partial-improvement candidate, not an adopted replacement.

## Inputs and dependencies

protocol.json fixes actual G01-B PNG hashes, original polygon SVGs, M02 v04 SVGs,
five evaluation rectangles per image, and two shared configurations BEFORE running candidates.
The numerical refit only receives curves and common parameters, never sample IDs or crop boxes.

Dependencies are the existing project .venv (NumPy, SciPy, OpenCV, Pillow, PySide6, pytest),
the unmodified local scripts/mano_m02 helpers, existing G01-B helpers and the project contour
self-intersection check. Actual Edge checks require installed Microsoft Edge.

M02 remains uncommitted in this checkout. HEAD alone is NOT a complete source backup.
Original PNG/SVG dependencies and their provenance are named in protocol.json; obtain them
from the authorized local archive. No model weights, source photos or new generated images
are required. Do not assume local generated-asset redistribution permission.

## Reproduce in a fresh location

At repository root, with existing dependencies restored:

    $env:PYTHONDONTWRITEBYTECODE='1'
    $py='.venv/Scripts/python.exe'
    & $py scripts/mano_m02s/run.py baseline
    & $py scripts/mano_m02s/run.py candidates
    & $py scripts/mano_m02s/qa.py
    & $py scripts/mano_m02s/transparency.py
    & $py scripts/mano_m02s/deliver.py
    & $py -m pytest scripts/mano_m02s/test_m02s.py -q -p no:cacheprovider

These commands refuse existing output folders. Use a separate checkout with legally
restored inputs, or explicitly configure a fresh experiment output root in bootstrap.py;
do not delete historical folders to rerun. Such a new root is a separate reproduction.

The one-off original protection inventory is output/mano-m02s/freeze.json. Source snapshots,
final validation, reports and review outputs remain local. New runs should inventory their
own starting checkout, not claim our inventory as their baseline.

## Numerical boundaries

Input is M02's actual filled-ink vector boundary derived from the fixed PNG. Adaptive
cubic least-squares fitting is bounded against that boundary. It does not recover
unknown image detail or fix upstream topology. Both sides of narrow ink/gaps constrain
movement via nearby nonadjacent samples. Tiny regions are retained, not area-filtered.

Limits: S1 0.30 px, S2 0.55 px at normalized 1024 scale, capped by 12% estimated local
clearance, numerical floor 0.025 px. Reverse sampled checks include 0.13 px sampling
allowance; no continuous exact error guarantee. Four-times raster boundary metrics
include pixel quantization. Relative to PNG level128 edge is a separate auxiliary metric.

Per-path self-crossing/bound failures explicitly retain the original contour and record
fallback (none in these four actual candidates). Whole-image structural failures retain
candidate.svg plus rejection.json; no silent replacement by a baseline.

White and ink component identities are compared at 1024 and 4096, not counts alone.
PNG's threshold-sensitive holes remain ambiguous. Current cases retain M02 relations;
this does not assert M02 preserved all original PNG microregions.

## Versions / display diagnostics

Only S1/S2 were run; no third tuning sweep. All actual results are kept.
The first striped-background test serialized a prefixed SVG into HTML incorrectly.
Its failure outputs remain in checks/*/striped. The corrected harness registers the
SVG default namespace; reproducible results are checks/*/striped-v02.
The actual standalone candidate SVGs were not changed by this harness correction.
