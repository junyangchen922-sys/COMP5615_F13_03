# Bounded collision refinement and output review

The native MANO fit now has an optional second stage when mesh intersections
are detected. It uses continuous finger capsules in addition to the previous
sphere/palm proxy. Segment radii are estimated from the rest mesh's skinning
regions (90th percentile cross-section distance, clamped to 3–14 mm native).
Only local joint rotations are optimized; shape, root, scale and translation
stay fixed. Existing image-plane, depth, pose-continuity and joint-range terms
remain in the objective. Capsule overlap is a soft proxy, not an exact mesh
penetration-depth measurement.

Candidates are computed in a separate directory and checked using the actual
MANO triangles. A hand is selected only when intersection counts improve,
neither strict nor cross-region counts increase, XY RMS displacement stays
within 6 mm, maximum XY displacement stays within 15 mm and joint-range error
stays within the acceptance bound. Combined results must not increase interhand
intersections or enlarge an existing close fingertip gap by more than 3 mm.
Failed, timed-out or unhelpful repairs leave the previous geometry intact.

The detector now also checks interhand triangles in the shared scene frame.
Remaining strict intersections produce a review warning but do not disable
line or AI output. The reference worker propagates the review flag into its
result and rendering metadata. This replaces the initial strict output gate,
which also blocked useful previews for small residual folds.
Adjacent triangles, grazing/coplanar contact and containment remain limitations
of this detector; a clean report is not proof of physical correctness.
No editor skeleton, source document or undo history is rewritten.

Repair attempts and their selection are persisted. An unchanged repeated
preview replays the same full pose instead of optimizing repeatedly. User joint
edits can trigger a new repair. Older preview sessions are checked on update.

Local verification on 2026-09-10 (cross-region triangle-pair counts, not depth):

| Case | Before, two hands | Selected after repair |
| --- | --- | --- |
| B0 | 123 / 290 | 14 / 51 |
| B | 130 / 103 | 4 / 6 |
| B (2) | 62 / 37 | 0 / 0 |
| A (2) | 145 / 83 | 0 / 14 |

All selected cases had zero interhand intersections before and after, and
passed the close-fingertip layout guard. B0 thumb/index and thumb/middle region
crossings were removed; other intersections remain. B (2) still has same-region
folds despite zero cross-region counts. These cases therefore remain review
previews rather than clean approved outputs. Their outputs remain available
for inspection; residual intersections are not silently classified as solved.

B0 ran through the integrated bridge as well as an unchanged replay: skeleton
unchanged, replay mesh drift zero, no repeat optimization. Its first repair
took about 65 seconds on this machine. Other cases used the saved native states
to isolate the second stage. Inspect `output/collision-refinement/` for local
candidate logs, collision reports and the two-angle comparison image.

Tests cover parallel/crossing/degenerate segment distance and finite gradients,
bounded candidate selection, real interhand triangles, output gating, close
fingertip preservation, source-skeleton immutability and the existing native
fitting adapter. No model training or cloud image requests were made.
