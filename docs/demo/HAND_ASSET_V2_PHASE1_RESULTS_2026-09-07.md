# Hand Asset V2 Phase 1 Results — 2026-09-07

## Outcome

Phase 1 produced a validated, redistributable V2 hand-asset candidate while
keeping the current Demo pinned to V1. The candidate is suitable for the next
retarget and vector-renderer stages, but it is not yet the active production
asset.

## Reproducible source chain

```text
CC0 FPS ARMS RIG 1.blend
  -> scripts/blender/convert_fps_arms_asset.py
  -> opengameart-fps-arms-cc0-v1
  -> scripts/build_hand_asset_v2.py
  -> opengameart-fps-arms-cc0-v2
```

The V2 builder uses only the validated V1 arrays and produces deterministic
runtime files. Two independent builds generated identical per-file SHA-256
values in the automated test.

## Implemented

- backward-compatible hand asset schema 1.0 and 2.0 loading;
- explicit `hand-assets/active_asset.json` runtime selection;
- one deterministic Loop subdivision level;
- matching Loop interpolation for dense bone weights;
- deterministic top-four weight selection and normalization;
- topology diagnostics in the asset Manifest;
- per-face anatomical regions;
- per-face positive-z/negative-z/sidewall orientation labels;
- explicit wrist cuff boundary edges;
- strict semantic label, face-count, edge-index and hash validation;
- V1/V2 B/E/F/M geometry and CPU comparison script;
- package validation for both installed assets.

## Geometry result

| Metric per hand | V1 | V2 |
| --- | ---: | ---: |
| Vertices | 1,705 | 6,796 |
| Triangles | 3,387 | 13,548 |
| Connected components | 1 | 1 |
| Boundary edges | not recorded | 42 |
| Cuff edges | not recorded | 34 |
| Non-manifold edges | source report only | 0 after runtime crop/subdivision |
| Degenerate triangles | not recorded | 0 |
| Runtime asset directory | 164,131 bytes | 1,672,154 bytes |

V2 remains small enough for the Windows package. Its geometry is roughly four
times denser and the compressed runtime directory is roughly 1.6 MB.

## Semantic regions

Each hand has 13,548 face labels:

| Region | Faces |
| --- | ---: |
| index | 2,357 |
| middle | 2,311 |
| ring | 2,335 |
| pinky | 2,360 |
| thumb | 1,600 |
| palm | 1,295 |
| wrist | 686 |
| forearm | 604 |

Surface orientation is currently axis-labelled. Left and right assets mirror
the positive/negative-z counts, so palm/dorsal naming requires a dedicated
calibration step before surface detail rendering. The Manifest records
`axis-labelled-pending-palm-calibration` to prevent accidental promotion.

## B/E/F/M performance

Five repeated projections were measured for each case. The median across the
four case medians was:

| Asset | Median case projection |
| --- | ---: |
| V1 | 80.748 ms |
| V2 | 86.214 ms |

The observed increase is approximately 6.8%, well inside the 800 ms warmed
Preview budget. These values are local development measurements, not a hardware
independent performance guarantee.

## Quality comparison

- all V1 and V2 B/E/F/M outputs remain inside the SVG safe area;
- all main contours have zero recorded self-intersections;
- V2 silhouette area differs by less than approximately 2.2% in each case;
- F_05 and M_05 continue to record overlapping hand masks;
- V2 slightly smooths several wrist, finger and palm outline turns;
- the procedural detail renderer places one additional incorrect-looking line
  in the V2 B_05 preview because its nearest-mask snapping is sensitive to the
  smoothed silhouette;
- M_05 still records one sampled detail point outside its owning hand mask.

The last two findings belong to the renderer/detail stages rather than the mesh
asset contract. They are explicit blockers for switching the runtime default.

## Activation decision

`active_asset.json` remains:

```json
{
  "asset_version": "opengameart-fps-arms-cc0-v1"
}
```

V2 can be loaded explicitly for tests and comparisons. It must not become the
runtime default until:

1. palm/dorsal surface orientation is calibrated;
2. B_05 detail snapping regression is removed;
3. M_05 detail-outside-mask count becomes zero;
4. constrained retarget tests pass on both versions;
5. B/E/F/M side-by-side visual review approves the denser mesh.

## Commands

```powershell
.venv\Scripts\python.exe scripts\build_hand_asset_v2.py
.venv\Scripts\python.exe scripts\validate_hand_assets.py --require
.venv\Scripts\python.exe scripts\compare_hand_asset_versions.py --repeats 5
```

Comparison SVGs, PNGs and JSON are written under the ignored
`output/hand-asset-v2/` directory.

## Automated evidence

- V1/V2 asset, builder and Phase 0 quality focused tests: 21 passed;
- V2 independent-build hashes: identical;
- V1 and V2 strict asset validation: passed;
- source Pyright: 0 errors, 0 warnings;
- Phase 1 Ruff checks: passed.

Full regression completed: desktop Demo 556 passed with 1 optional real-model
skip; core pipeline 360 passed with 1 optional HaMeR skip and 4 subtests. Phase
1 is closed. The next implementation stage is constrained retargeting and
planar contact quality reporting.