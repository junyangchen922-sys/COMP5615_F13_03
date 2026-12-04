# Constrained Retarget Phase 2 Results — 2026-09-07

## Outcome

Phase 2 is complete. The project now has a rendering-only constrained pose
pipeline for joint-turn limits, persisted image-plane contact relations,
collision diagnostics, exact rig fingertip alignment and a serializable pose
quality report.

The reviewed Schema 3.0 skeleton and its source JSON remain unchanged. All
corrections are made on an immutable render snapshot, and no depth is inferred.

## Implementation

### Render-only constraint model

`pose_constraints.py` adds:

- `JointLimitProfile` with the calibrated `human-hand-limits-v1` profile;
- right-handed local palm frames for both handedness values;
- `ContactConstraint` with an XY target delta and explicit source;
- `PoseCorrection` and `CollisionDiagnostic` audit records;
- `PoseQualityReport` with JSON-safe serialization;
- joint-chain reversal limiting with segment-length preservation;
- XY-only least-squares contact restoration;
- non-adjacent finger capsule collision diagnostics;
- builders for reviewed skeleton relations and persisted Schema 3 image
  observations.

Joint corrections operate in the signer image plane. Every source Z value is
copied unchanged. Contact correction uses one symmetric translation per hand,
updates the corresponding body wrist anchors and leaves all finger geometry
unchanged.

### Retarget integration

`pose_retarget.py` retains `retarget_pose()` as the original fallback and
adds `retarget_pose_constrained()`.

The constrained path matches each rig segment to its reviewed landmark segment
while keeping the validated bind asset immutable. This removed the 9–19% palm
width fingertip errors measured in the Phase 1 retargeter. The output contains:

- constrained bone transforms;
- the render-only skeleton;
- maximum endpoint errors;
- landmark correction metrics;
- actual rig fingertip error ratios;
- contact error ratios;
- before/after collision diagnostics;
- `depth_inferred=false`.

## Golden-sample results

All measurements use the V2 hand asset and the tracked BSL B/E/F/M golden
fixtures. Contact pairs come from each fixture's `expected.json`; target
positions come from the persisted `body.json.metadata.image_observations`.

| Sample | Rig fingertip error / palm width | Contact error / palm width | Corrections | Collisions | Self-intersections |
| --- | ---: | ---: | ---: | ---: | ---: |
| B_05 | < 0.000001% | < 0.000001% | 0 | 0 | 0 |
| E_05 | < 0.000001% | < 0.000001% | 0 | 0 | 0 |
| F_05 | < 0.000001% | < 0.000001% | 0 | 0 | 0 |
| M_05 | < 0.000001% | < 0.000001% | 0 | 0 | 0 |

The Phase 2 gates are therefore met:

- no golden pose needed a joint reversal correction;
- maximum rig fingertip projection error is below 3% of palm width;
- every marked planar contact error is below 5% of palm width;
- the source skeleton signature remains identical;
- all reports record `depth_inferred=false`.

M_05's previously measured detail-line outside-mask sample changed from one to
zero under the segment-matched retarget. No other sample gained an outside
detail point or contour self-intersection.

## Performance

Five repetitions per fixture produced these median retarget times:

| Sample | Original retarget | Constrained retarget |
| --- | ---: | ---: |
| B_05 | 1.950 ms | 8.414 ms |
| E_05 | 2.019 ms | 8.242 ms |
| F_05 | 2.079 ms | 8.310 ms |
| M_05 | 1.952 ms | 8.283 ms |

The constrained stage adds approximately 6.3 ms per two-hand pose on this
machine. It remains small compared with landmark estimation and the SVG export
budget.

## Reproduction

Run the focused tests:

```powershell
.\.venv\Scripts\python.exe -m pytest fingerspelling-asset-generator\tests\test_pose_constraints.py -q
```

Generate the comparison artifacts:

```powershell
.\.venv\Scripts\python.exe scripts\compare_constrained_retarget.py
```

Artifacts are written under:

```text
output/phase2-constrained-retarget/
  phase2-report.json
  unconstrained-vs-constrained.png
  B_05-unconstrained.svg
  B_05-constrained.svg
  ...
```

## Visual review

The constrained output has no new mesh break, finger inversion or contour
self-intersection in B/E/F/M. Differences are deliberately small because these
reviewed poses already satisfy the joint profile. The remaining abstract
polygonal contour and procedural surface-detail style are Phase 3 and Phase 4
work.

## Validation

- Phase 2 and adjacent pose/mesh tests: 17 passed.
- Desktop Demo full suite: 565 passed, 1 optional real-model test skipped.
- Core pipeline full suite: 360 passed, 1 optional HaMeR test skipped, 4 subtests passed.
- Pyright: 0 errors and 0 warnings.
- Ruff: passed after import normalization.

## Next phase

Phase 3 replaces raster-derived polygonal outlines with cleaned semantic
contours and cubic Bézier fitting. It must preserve the Phase 2 transforms and
quality report so a later visual change cannot hide a pose regression.

