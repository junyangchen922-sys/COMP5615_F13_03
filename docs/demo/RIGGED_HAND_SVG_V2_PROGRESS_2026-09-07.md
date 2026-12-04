# Rigged Hand SVG V2 Development Progress - 2026-09-07

## Implemented

- Strict rigged-hand asset contract and loader:
  - separate left/right mesh arrays;
  - fixed triangle topology;
  - four bone indices and weights per vertex;
  - rig hierarchy and MediaPipe 21-point mapping;
  - barycentric crease curves;
  - SHA-256 verification;
  - explicit SPDX/source/redistribution gate;
  - pickle-disabled NPZ loading.
- Camera policy:
  - unrestricted free preview;
  - front, three-quarter-left and three-quarter-right formal presets;
  - quaternion orientation distance;
  - deterministic snapping;
  - extreme-view rejection;
  - feature-gated free export.
- Non-mutating pose validation:
  - coordinate system, handedness and finite coordinate checks;
  - body/hand wrist alignment;
  - non-zero hand segments and stable palm frame;
  - finger proportion warnings;
  - body/hand fallback warnings;
  - minimum inter-hand and wrist-distance metrics.
- CPU Linear Blend Skinning:
  - four-weight vertex deformation;
  - affine transform validation;
  - deterministic immutable output;
  - barycentric crease curves following the deformed surface.
- Windows packaging preflight:
  - legacy skeleton-only build remains available without a hand asset;
  - RequireRiggedHandAsset blocks a formal V2 package when the asset is absent;
  - valid installed assets are included in the PyInstaller bundle.
- The old procedural SVG is now visibly named Debug SVG and records
  publication_ready=false and rendering_stage=skeleton-debug in both the SVG
  metadata and Manifest.

## Automated evidence

| Check | Result |
| --- | ---: |
| Detail/export/UI focused regression | 17 passed |
| Illustration quality and golden baseline tests | 10 passed |
| Desktop application full suite | 574 passed, 1 optional real-model skip |
| Core pipeline full suite | 360 passed, 1 optional HaMeR skip, 4 subtests passed |
| Ruff | passed |
| Pyright on project source | 0 errors, 0 warnings |
| Rigged hand asset validation | passed (1,705 vertices per hand, CC0-1.0) |

The desktop suite emitted known VTK wglMakeCurrent cleanup diagnostics after
tests completed. Pytest exited successfully. A whole-workspace Pyright command
also scanned generated dist/output package copies and reported third-party
library findings; the authoritative source-only command passed.

## Current limitations

The repository now contains a redistributable CC0 rigged hand mesh and can
produce posed anatomical line art. Formal publication remains gated by human
review of anatomy, contact signs and visual style. The current monocular 2D
scope deliberately does not infer which hand is in front when the hands overlap.

## Next implementation step

1. Review the real B/E/F/M outputs with a sign-language consultant.
2. Tune landmark-to-rig joint limits for any pose that fails recognition.
3. Approve the standard framing and `procedural-hand-details-v1` line profile.
4. Add optional explicit layer ordering only when a future requirement supplies
   reliable front/back information.

The remaining visual gates cover close/contacting hands, free camera views,
line clarity at UI sizes, and sign-language recognisability.

## Zero-cost finished model integration

The CC0 OpenGameArt FPS Arms asset is now installed as
hand-assets/opengameart-fps-arms-cc0-v1.

Completed:

- reproducible Blender conversion and source archive hash recording;
- left/right mesh separation and short-forearm crop;
- 1,705 vertices and 3,387 triangles per hand;
- 42-bone combined rig and four-weight runtime skinning data;
- MediaPipe 21-point retargeting for both hands;
- free camera projection using the current camera direction;
- projected triangle-union outlines without technical mesh lines;
- desktop preview/export and auditable Manifest integration;
- real-data B/E/F/M SVG sample generation;
- pose-driven finger-joint, palm and thenar detail lines;
- a shared `bsl-hand-illustration-v1` framing and scale profile;
- deterministic `currentColor` output with round contour and detail strokes.

The generated SVG now uses the `rigged-mesh-illustration` rendering stage and
`procedural-hand-details-v1` detail profile. It remains
`publication_ready=false`: human review is still required for hand anatomy,
contact signs, line style and framing. Inter-hand depth ordering remains outside
the current monocular 2D scope.
## V3 Phase 0 baseline and metrics

Phase 0 of the SVG illustration quality optimization plan is implemented.

Delivered:

- tracked reviewed Schema 3.0 B_05, E_05, F_05 and M_05 inputs;
- fixed camera and semantic expectation files for every case;
- deterministic V2 SVG and OpenCV-only PNG previews;
- source, SVG and preview SHA-256 records;
- headless contour, detail, overlap, distance and safe-area metrics;
- a reproducible baseline generation command;
- automated checks that regenerate the same SVG and quality values.

The baseline has no clipped or self-intersecting main contours. B_05, E_05 and
F_05 have no sampled detail points outside their hand masks. M_05 records one
outside detail sample; this is preserved as a measured target for the surface
detail phase. Regenerating the complete fixture directory produced an identical
directory SHA-256 before and after generation.

The next implementation batch is Phase 5: cross-hand presentation order and
overlap-mask clipping.

## V3 Phase 1 smoothed hand asset

Phase 1 is complete. A schema 2.0 candidate hand asset now provides deterministic
Loop subdivision, interpolated top-four skin weights, topology diagnostics,
anatomical face regions, axis-surface labels and explicit cuff edges. V1 remains
the active runtime asset through active_asset.json while V2 visual review is
pending.

V2 contains 6,796 vertices and 13,548 triangles per hand with one connected
component, zero non-manifold edges and zero degenerate triangles. The B/E/F/M
median case projection increased from 80.748 ms to 86.214 ms. The comparison
identified a B_05 procedural-detail snapping regression and retained the known
M_05 detail-mask sample as blockers for activation. Full results are recorded in
docs/demo/HAND_ASSET_V2_PHASE1_RESULTS_2026-09-07.md.

## V3 Phase 2 constrained retarget

Phase 2 is complete. Rendering now uses an immutable constrained pose snapshot,
persisted image-plane contact targets, joint-turn limits, collision diagnostics and
a serializable pose quality report. B/E/F/M meet the 3% fingertip and 5% contact
error gates with no new contour self-intersections. The original retarget entry
remains available for fallback and comparison.

## V3 Phase 3 Bézier contours

Phase 3 is complete. Mask-derived outlines now pass through deterministic contour
cleanup, protected feature segmentation and bounded-error cubic Bézier fitting.
B/E/F/M have zero output self-intersections, use no fallback paths, remain below
the 0.75 SVG-unit fit limit and complete vectorization below 800 ms. V2 polyline
serialization remains available for byte-stable regression and rollback.

## V3 Phase 4 semantic surface details

Phase 4 is implemented. The default projection now creates semantic palm,
dorsal, joint, nail and wrist curves, anchors them to the posed mesh with
triangle/barycentric coordinates, selects them from the free camera direction,
smooths their projected paths and clips them to an inset hand mask. All B/E/F/M
front, oblique and dorsal comparison variants have zero sampled detail points
outside their own hand mask. V2 golden output remains pinned to the procedural
fallback.

Visual review still finds sparse or clustered lines in some hand-contact areas
because the redistributable mesh contains no artist-authored crease curves.
Cross-hand hidden-line removal remains Phase 5, and publication remains blocked
pending style and sign-language review. Full results are recorded in
docs/demo/SURFACE_DETAILS_PHASE4_RESULTS_2026-09-08.md.


## V3 Phase 4.5 visual quality repair

Phase 4.5 code implementation is complete and visual approval is pending. The
renderer now builds a true projected triangle-union mask, anchors semantic
curves in bind pose with anatomical face ownership, filters details by local
surface orientation and same-hand depth, removes short repeated fragments, and
clips cross-hand hidden lines with per-hand SVG visibility regions. The original
closed contours remain available to Bézier and quality checks, and legacy V2
golden output remains reproducible.

Fixed-condition B_05/E_05/F_05/M_05 before/after renders, contact crops,
diagnostics, timings and remaining limitations are recorded in
`docs/demo/VISUAL_QUALITY_PHASE45_RESULTS_2026-09-08.md`. The redistributable FPS
Arms geometry and empty authored crease resource remain the principal ceiling
on matching the supplied human-drawn reference. Publication remains blocked
with `publication_ready=false` until visual and sign-language review.


## E_05 structure-first visual sample — 2026-09-08

Phase 4.5 visual acceptance was explicitly rejected. Phase 5 expansion is paused. An opt-in structure-first-v1 profile now corrects palm-root mapping, separates finger thickness from segment length, uses a palm-frame cuff for default body data, extracts visible mesh structure, and bakes occlusion into actual vector fragments for Qt compatibility. All hand landmarks remain unchanged. The E_05 sample and scoped E-oblique/F/M checks are documented in `E05_STRUCTURE_FIRST_VISUAL_SAMPLE_2026-09-08.md`. The default renderer and old V2 baseline remain available. The new sample is pending visual acceptance, not publication ready.
