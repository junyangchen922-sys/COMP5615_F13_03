# Fixed E: Line Readability Experiment (2026-09-09)

Only the independent experimental renderer changed. Some folded-finger continuity and palm/back cues improve, but visual acceptance has not passed; existing 3D intersections, thenar grooves, and crowded nails remain.

Start with [equal-scale images and all actual files](../../output/line-readability/index.html).

![Before and after](../../output/line-readability/visuals/E-before-after.png)

![Folded region](../../output/line-readability/visuals/E-fold.png)

## Input and evidence identity

- Main sample: complete matrices in previous `real/E_05/render-only/pose.npz`, from frozen Phase 2A, not a new solve.
- Hands Rigged candidate mesh, skinned result, camera, projection scale, and 512×512 canvas are unchanged. Large images identically crop blank space at equal magnification.
- Input archive SHA256: `ad3da3358430694f5e65a891f3709b3a566175d0102dda7ae1b3b6edba3fb9a4`; provenance/camera: [input-lock.json](../../output/line-readability/input-lock.json).
- Silhouettes directly retain previous strict-export paths, with equal attributes verified; no refit or relaxed failure thresholds. Existing silhouette corners are therefore not repaired.
- `before/` saves previous actual SVG/shading/hashes; old directories were not written. No per-letter tracing, generated images, or pose adjustments.

## What changed in the lines

| Region/key line | Geometric basis and function | Unresolved |
|---|---|---|
| Middle/ring junction | Tracks frontmost triangle changes; repairs splits caused by starting mid-chain | Some junctions arise from actual mesh intersections, not valid contact |
| Ring/little junction and folded little-finger underside | Retains visible boundaries and suppresses duplicate nearby same-finger narrow edges | Underside remains crowded; terminations need refinement |
| Thumb/palm and thumb/folded fingers | Actual foreground surface transitions, not palm lines substituted for structure | Base shape/thenar groove remain 3D-input issues |
| Two index fingertips | Visible boundary in shared two-hand depth buffer | Explains projection only, not measured skin contact |
| Palm | Surface-bound standard palm lines and thenar arc | Not personal texture; standard thenar line does not repair native groove |
| Back/nails | Short dorsal joint arcs, open nail curves, local orientation/occlusion filtering | Some folded-view nails crowded; both thumbs' first dorsal-joint resource attachment failed and is explicitly absent, without cross-region fallback |

Extraction no longer relies only on front/back face transitions. It stores frontmost triangles per pixel and uses local bind-mesh connectivity to identify continuous skin, avoiding label seams. Only connected visible boundaries are traced, without bridging hidden gaps. Width priorities: silhouette 2.4, structure 1.8, surface cues 1.15.

Two multiview regressions were found and fixed: duplicate same-finger narrow edges thickening finger boundaries, and forearm cuts drawn as closures. Dorsal joint cues were shortened to avoid spanning entire fingers.

## 3D intersections were not repaired

![Boundary sources and two policies](../../output/line-readability/visuals/E-boundary-policy.png)

Deleting every intersection line loses sharp surface junctions already visible in shading. Two outputs are retained:

- [structure-conservative.svg](../../output/line-readability/structure-conservative.svg): omits confirmed intersection-region boundaries without bridging gaps.
- [structure.svg](../../output/line-readability/structure.svg) and [final.svg](../../output/line-readability/final.svg): faithfully trace current visible sharp junctions. Paths with known 3D intersections carry `data-geometry-defect`; Manifest `is_validated_contact` set to false. Crossing directions/gestures are unchanged.

Red source plots mark erroneous 3D regions; green marks other visible boundaries. Crossing tests exclude normal neighbors sharing vertices/edges. Limits remain: within-region self-intersections are not exhaustive, and mapping crossings to image boundaries uses finite pixel/depth tolerances. Absence of red does not prove no penetration.

## Missing-line causes are inspectable by segment

[Manifest](../../output/line-readability/manifest.json) stores projected candidate curves, bound triangles, facing/depth masks, depth differences, retained fragments, and rejection reasons; [classified boundaries](../../output/line-readability/classified-boundaries.json) stores raw edges; [curve resources](../../output/line-readability/standard-curves-v2.json) stores barycentric anchors.

Missing/omitted categories: no extracted discontinuous surface boundary; true local occlusion/side-facing; continuous-skin label seams; silhouette/structure priority; too-short fragments; conservative intersection omission. Bound curves apply only to current candidate topology, not FPS Arms, and never automatically fall back to neighboring fingers.

## Limited cross-checks and verification

[Layers](../../output/line-readability/visuals/E-layers.png), [palm](../../output/line-readability/visuals/E-palm.png), and [tips](../../output/line-readability/visuals/E-tip.png) use identical coordinates/magnification.

Existing complete coordinated index-flexion 40° pose also checks [palm](../../output/line-readability/visuals/check-palm.png), [back](../../output/line-readability/visuals/check-back.png), and [oblique](../../output/line-readability/visuals/check-oblique.png). Cues distinguish local orientation; some folded nails/terminations remain unclear. These are neither real-photo solving successes nor product templates.

- 22 relevant tests passed: chain tracing, no gap bridging, anatomical anchors, retained original matrices/mesh, defect identity, and open-wrist regression.
- 16 actual layered SVGs checked: no embedded bitmap or clipPath; currentColor/publication_ready=false retained.
- Actual Qt QSvgRenderer versus Edge: visible lines agree, approximately 98.9%–99.0% black-ink overlap, mainly edge antialiasing differences. Parent CSS inheritance and matching Qt color both give RGB(27, 99, 136). Engine verification, not full manual application acceptance.
- E new-boundary extraction about 0.88 s, intersection diagnostics 0.91 s, surface-curve projection 0.067 s, reusing frozen depth buffer/strict silhouette. Initial two-hand triangle buffer takes about 31.5 s; cached timings are not end-to-end speed gains.
- 27 old source hashes unchanged; branch `Kejia_Cao`, HEAD `1471aa4dbe08ff02c8163bd3413355f4f8965ca6`, tracked/staged diff empty. Old V2, merged UI, default model, pose/depth experiments untouched; no commit/push.

[Code/reproduction](../../scripts/line_readability/README.md) · [Final verification](../../output/line-readability/verification.json)

This delivers an inspectable line-improvement candidate. Little-finger underside crowding, oblique folded nails, and original silhouette corners still need visual review; clearer intersection boundaries do not mean correct 3D contact. No solver expansion or default switch.
