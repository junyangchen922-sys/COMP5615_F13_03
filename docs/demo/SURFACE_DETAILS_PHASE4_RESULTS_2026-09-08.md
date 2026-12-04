# Phase 4 Semantic Surface Details Results

**Date:** 2026-09-08  
**Status:** Implementation complete; visual limitations recorded for later refinement  
**Runtime profile:** \`surface-hand-details-v2\`

## Delivered

Phase 4 replaces the default landmark-only detail pass with semantic curves that
are anchored to the posed hand surface.

The implementation adds:

- palm, dorsal, detail-kind, visibility and priority semantics;
- finger-joint creases, central palm crease, thenar arc and wrist crease;
- dorsal knuckle marks and simplified nail candidates;
- per-pose anchoring to mesh triangles using face index and barycentric weights;
- dynamic palm/dorsal calibration from each hand's current palm frame;
- camera-facing selection with a sparse joint-crease policy for edge-on views;
- deterministic projected-curve smoothing;
- a two-pixel safety inset, mask clipping and 1.5 SVG-unit fragment removal;
- a per-hand fallback to \`procedural-hand-details-v1\` when every semantic curve
  is filtered or clipped;
- a reproducible B/E/F/M comparison script and JSON report.

The prior V2 golden fixtures remain explicitly pinned to
\`procedural-hand-details-v1\`, so their SVG bytes and quality records remain
reproducible. New application projection calls use \`surface-hand-details-v2\`
by default.

## Architecture decision

The V2 candidate asset contains anatomical and axis-surface face labels, but its
\`crease_curves.json\` contains zero authored curves and its surface orientation
is marked \`axis-labelled-pending-palm-calibration\`.

For this phase, curves are built from the constrained 21-landmark pose, then
anchored onto the already deformed mesh. Palm/dorsal meaning is calibrated from
the current palm normal rather than treating positive or negative model Z as an
anatomical truth. This supports arbitrary camera directions and prevents palm
lines from being selected in a clearly dorsal view.

The triangle and barycentric representation is compatible with future authored
crease resources. Once a suitable redistributable detail asset exists, the
runtime-generated anchors can be replaced without changing projection, culling,
clipping or SVG serialization.

## Automated comparison

Output:

- \`output/phase4-surface-details/phase4-report.json\`
- \`output/phase4-surface-details/procedural-vs-surface-free-camera.png\`
- individual B/E/F/M procedural-front, surface-front, surface-oblique and
  surface-dorsal PNG files.

Final measurements:

| Sample | Surface front | Surface oblique | Surface dorsal | Outside-mask samples |
| --- | ---: | ---: | ---: | ---: |
| B_05 | 16 details / 319.3 ms | 18 / 319.4 ms | 13 / 316.2 ms | 0 |
| E_05 | 5 details / 319.2 ms | 6 / 321.6 ms | 10 / 900.9 ms | 0 |
| F_05 | 10 details / 803.2 ms | 10 / 700.0 ms | 9 / 739.5 ms | 0 |
| M_05 | 11 details / 793.6 ms | 14 / 813.7 ms | 4 / 796.4 ms | 0 |

The report timings include semantic-curve construction, surface anchoring,
projection, visibility selection and clipping for both hands. They are not just
SVG path serialization timings.

## Automated gates

The focused Phase 4 tests cover:

- palm/dorsal visibility thresholds;
- edge-on behavior;
- mask splitting and short-fragment rejection;
- current-camera contour behavior;
- deterministic currentColor SVG output;
- V3 Bézier contour integration;
- explicit procedural fallback;
- zero sampled detail points outside either hand mask;
- byte-stable V2 golden fixture reproduction.

The combined Phase 4, line-art, quality, Manifest and preview group passes
30 tests. Ruff and focused Pyright checks pass.

## Visual review findings

The technical Phase 4 gates are met, and the comparison establishes the
following open visual issues:

1. The asset has no artist-authored palm, knuckle or nail curves. Runtime anchors
   can look sparse or fragmented where fingers and hands touch.
2. Several contact poses still show small clustered marks near the contact area.
   They stay inside the correct hand mask but do not yet match the clean,
   deliberately placed strokes in the customer reference.
3. The outer silhouette remains visibly angular and anatomically simplified in
   some poses. This is a mesh/contour and pose-quality limitation rather than a
   surface-detail clipping failure.
4. Cross-hand occlusion is not applied to lower-hand details in this phase.
   Presentation order and upper-hand overlap masks belong to Phase 5.
5. Sign-language consultant approval and final illustration-style approval have
   not occurred. Generated assets must remain \`publication_ready=false\`.

## Next phase

Phase 5 should add a deterministic presentation order, cross-hand overlap masks,
lower-hand path clipping, a UI layer-order choice and auditable Manifest fields.
It should use the Phase 4 details unchanged, then remove any lower-hand contour
or detail line hidden by the selected upper hand.
