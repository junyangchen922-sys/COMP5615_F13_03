# Preview placement against the frozen source skeleton

## Diagnosis

The 2026-09-10 A_ (2).JPG preview (preview-96096f9a8259) had a maximum
joint offset of 113.405 mm. The authoritative skeleton was already correct.
Initial MANO import still fitted robust XY observations while keeping native
HaMeR Z as its prior. Large source discrepancies could be downweighted as image
outliers. Additionally, hand scale inherited a shared photo/editor wrist-span
alignment: the palms were about 26-41% smaller than their target wrist-to-MCP
lengths. Changing hand position is not evidence for changing hand size.

## Changes

Initial fitting now uses all 21 frozen XYZ targets, with 4 mm residual scales
and a non-robust metric XY term in addition to the existing pose/ROM objective.
HaMeR remains initialization. A per-hand median 3D wrist-to-MCP scale calibration
runs before fitting; scale is then fixed. Shape remains beta=0, and fitting does
not alter the source skeleton. Overall 3D error must improve for acceptance.

State records `fit_contract: frozen-editor-xyz-v2`. Updating an old preview
rebuilds from the CURRENT source skeleton, bypassing legacy fitted-pose delta
transfer. Current-contract previews retain the no-change replay and explicit
user-edit paths. This migrates stale caches without rewriting editor history.
Collision repair acceptance additionally bounds full XYZ movement (RMS <=6 mm,
maximum <=15 mm), including depth-only motion.

## Evidence

The complete bridge, including collision repair, produced:

| Metric | Before | After |
|---|---:|---:|
| Maximum joint offset | 113.405 mm | 16.129 mm |
| Left RMS joint offset | 36.288 mm | 6.563 mm |
| Right RMS joint offset | 19.105 mm | 8.292 mm |
| Left thumb / right index gap | 136.374 mm | 21.374 mm |

The source gap is 14.016 mm; the remaining difference is fitting error, not exact
contact recovery. Full MANO surface collision counts also remain nonzero.
Repeated update: maximum joint drift 0 m; source skeleton unchanged.
A separate B.JPG initial-fit regression completed with no rejection and maximum
joint errors of 15.556 and 17.222 mm. These are reconstruction consistency checks,
not ground-truth anatomical accuracy.

280 source/preview tests passed (one Windows symlink privilege skip), followed by
27 focused passing checks after adding the depth-only collision motion test.
Tests cover calibration invariance, invalid geometry, old-state migration,
modern-state replay, read-only editor state and collision placement limits.

Local ignored evidence is in `output/preview-placement/`: `report.json`,
`comparison.png`, `integrated/`, `replay/` and `B-fit/`. Intermediate `xyz-fit/`
is the diagnostic run without palm calibration, not the final implementation.

Restart the application and choose **Update 3D preview**. There is no need to
rebuild the already-correct source skeleton or download model weights.
