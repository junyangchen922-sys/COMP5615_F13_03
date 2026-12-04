# M02: MANO Direct Vector and Generative Line Drawing Comparison (Offline Stage)

Date: 2026-09-09. **This round completed M02-V basic structure output, smooth vectorization of historical real PNGs, and the M02-G input/API interface; no new real M02-G generation was completed. Visual and product acceptance has not passed.**

![E pointing hand: photograph, frozen MANO, actual direct SVG](../../output/mano-m02/final-v01/point-comparison.png)

![Historical G01-B E: original PNG, old polygon SVG, new smooth SVG, actual 4x detail](../../output/mano-m02/final-v01/E_05-trace-detail.png)

The first image shows that readable folded-finger information in the shaded image is still missing from direct line drawing under the same input. The second shows reduced staircase edges, but uses a **historical G01-B PNG**, not evidence of MANO-guided generation this round.

[Full-size comparisons and all SVGs](../../output/mano-m02/final-v01/index.html) · [Input reference board](../../output/mano-m02/references-v02/open/reference-board.png) · [Reproduction instructions](../../scripts/mano_m02/README.md)

## 1. Assessment and Smallest Next Step

- **M02-V: the interface and basic visible-structure extraction work, but illustration quality is insufficient.** The open hand lacks palm/back cues; interrupted folded edges, short lines and holes in the pointing hand may mislead; the stress sample fails. Retain it as a deterministic structural reference, not a final static asset.
- **Smooth vectorization: visible improvement.** E has fewer steps at fingertips, gaps and long outlines; F retains fine outlines and nail cues. Filled curves with holes preserve variable ink width without embedding PNGs. Small waves, errors at fine tips and some protected polygonal holes remain.
- **M02-G: insufficient evidence to evaluate gesture preservation.** No new PNG exists, so it cannot be declared superior to direct SVG. Two references with frozen poses are ready; calling requires confirmation of at least two current free images and effective Free Quota Only protection.
- The smallest blocker is **the absence of two actual new generations**. Further direct-route work should first diagnose extraction/visibility continuity of one folded-finger boundary in the fixed pointing hand, then establish a few MANO semantic anchors; do not expand pose optimization, bulk palm lines or default UI integration.

## 2. Frozen Protocol and Comparison Boundaries

Inputs were selected and frozen before either route ran, not selected retrospectively for attractive outputs. All use betas=0 and full root/local rotations, without 21-point reconstruction or rerunning HaMeR.

| ID | Source | Purpose and known defects | M02-G allocation |
|---|---|---|---|
| open | M01-AH E_05/01_left/left_AH2.npz | Relatively clear open hand; photograph/prediction proportions differ, native thenar depression; photograph includes the other hand's contact context | 1 |
| point | M01-AH E_05/00_right/right_AH2.npz | Pointing/folded hand; native folds, local intersections and thumb occlusion; not a defect-free pose | 1 |
| stress | M01-B F_05/01_right/B-H/solved.npz | Known severe intersections, failure diagnosis; no rejected M01-B1 candidate used | 0 |

The [frozen protocol](../../output/mano-m02/frozen-v01/protocol.json), [file lock](../../output/mano-m02/frozen-v01/lock.json) and per-hand manifests preserve photographs, actual crops, full parameters, projections, meshes, models and hashes. Originals remain in existing AH output; frozen crops preserve layout and include background, without claiming single-hand segmentation.

MANO v1.2 RIGHT asset SHA-256:
45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767。
The left hand follows the AH-validated mirroring and face-orientation handling; saved projections are not mirrored twice. Regions use native MANO skinning weights, without reusing old-model triangle IDs, vertices or barycentric anchors.

Both routes share each sample's mesh, pose, camera, crop and scale; SVG viewBox=512 and standard preview=1024. AH uses saved perspective projection; stress uses B's scaled orthographic projection—**camera models differ across samples**, so this is not a strict single-variable cross-sample experiment. Inter-hand layout is unchanged; unknown relative depth/contact is not evaluated.

## 3. Actual M02-V Results

![Open hand: photograph, shading, SVG](../../output/mano-m02/final-v01/open-comparison.png)

![Pointing hand: layered output](../../output/mano-m02/final-v01/point-layers.png)

![Pointing-hand detail: fixed region, SVG actually rendered at 2x](../../output/mano-m02/final-v01/point-detail.png)

![F right-hand stress sample, geometry unrepaired](../../output/mano-m02/final-v01/stress-comparison.png)

The existing frontmost-triangle rasterization, bind-surface geodesic boundaries, occlusion clipping and path output are reused. Perspective samples use inverse-depth interpolation, not whole-hand ordering instead of local visibility. Output consists of actual clipped vector fragments, without clipPath or full triangle wireframes.

Three versions are retained:
1. direct-v01's outline-only candidate missed internal boundaries and is retained as a failure.
2. direct-v02 added front-surface/bind-geodesic boundaries, recovering some finger edges but including some intersection boundaries as structure.
3. direct-v03 separately marks boundaries associated with runtime-detected intersecting triangle pairs; 159 related boundary samples are excluded for the pointing hand. They are red in excluded-collision-boundaries.png. **This avoids presenting collision curves as anatomy; it does not repair geometry or validate contact.** Other holes and incorrect boundaries remain.

Layered files are in direct-v03/{open, point, stress}:
- 01-outer.svg: outer contour.
- 02-structure.svg: outer contour and visible structure.
- 03-details-unavailable.svg: explicitly lacks validated MANO palm/back, joint-crease and nail resources.
- 04-final.svg: current smooth structural output; identical to layer three, without generic fallback details.

Missing lines have different causes: palm/nail cues need semantic resources; gradual surface slopes visible in shading may provide no usable occlusion boundary; folds may be interrupted by real intersections, hiding or fragment filtering. These cannot all be called insufficient polygon density, or fixed by adding curvature grooves or unsupported connecting lines.

Native geometry defects appear in shading before line drawing: pointing-hand finger roots, palm/wrist shape and folds look unnatural; stress has obvious inter-finger overlap spikes. Camera changes, scaling, surface smoothing and new textures were not used to conceal them.

## 4. Offline Smooth Tracing: Saved Real G01-B E/F

![E full comparison at equal scale](../../output/mano-m02/final-v01/E_05-trace-comparison.png)

![F full comparison at equal scale](../../output/mano-m02/final-v01/F_05-trace-comparison.png)

![F 4x detail: original PNG, old SVG, new SVG](../../output/mano-m02/final-v01/F_05-trace-detail.png)

The old polygon tracer was rerun unchanged and retained. The new method resamples boundaries at uniform arc length, estimates grayscale half-coverage along local normals, fits periodic cubic curves and writes Bézier filled paths. Holes use evenodd; no morphological closing, uniform line widths or MANO-mask clipping of generated images.

Recorded error bounds: grayscale boundary displacement at most 0.75 source pixels; bidirectional sampled curve error relative to the estimated boundary at most 0.8 pixels. This is not a continuous analytical global bound. Component identities, holes, short lines and gaps are retained; contour areas below 8 source pixels explicitly fall back to polygons.

| Sample | Observed improvement | Remaining limitations |
|---|---|---|
| E | Fewer steps on long contours, fingertips and gaps; nail holes and short cues retained | Small bumps remain around joints/contact; edge grayscale cannot be fully recovered |
| F | Fine outlines no longer form long staircases; nail and palm cues remain readable | 13 small regions remain polygonal, fine lines have local waves; tracing does not fix PNG semantics |

The technical candidate preserves E's 18 components/3 holes and F's 12 components/21 holes, with no detected component merger or whole-component loss. Counts guard against obvious topology loss, not incorrect finger counts, nail ownership or contact semantics.

Failure evidence was not overwritten: v02 grayscale expansion merged components and was rejected; v03 passed automatic topology checks but enlarged images showed spikes/reversed loops, so visual inspection rejected it. v04 addresses the cause with uniform arc-length normals. **Tests cannot replace enlarged images.**

Version-audit correction: the actual v04 manifest retained the v02 config.version string; boundary grayscale 128 was then a code default, not a different algorithm. Historical manifests remain unchanged. The current entry explicitly uses trace-v04.json (boundary_level=128), replayed in config-reproduction-v01 with path/render comparisons. See the final protection/reproduction inventory; later version fields are not presented as original run records.

## 5. M02-G: Prepared, Not Called

[Open-hand input board](../../output/mano-m02/references-v02/open/reference-board.png) · [Pointing-hand input board](../../output/mano-m02/references-v02/point/reference-board.png)

The three references are the matching cropped photograph, frozen MANO shading and direct-v03 structure. The common prompt preserves gesture, laterality, palm/back orientation and visible ownership, respects occlusion without requiring all five fingers, and excludes text/watermarks. Only three unannotated images are sent; the display board is not an input.

This route additionally uses the photograph, so a future comparison concerns two practical product workflows, not an equal-information algorithm ablation. Multiple references provide soft guidance, not guaranteed geometry; stress receives no generation allocation.

Rechecked the [official image-edit API](https://www.alibabacloud.com/help/zh/model-studio/qwen-image-edit-api), [free-quota documentation](https://www.alibabacloud.com/help/en/model-studio/new-free-quota) and [public pricing](https://www.alibabacloud.com/help/en/model-studio/model-pricing):
- Fixed qwen-image-2.0-pro-2026-06-22, Singapore, reusing the existing DashScope endpoint/client; official documentation still lists this snapshot and legacy Singapore-domain compatibility.
- The interface supports the three references and n=1; image, size and prompt limits are checked when building the request locally.
- An ADMIN user-level key exists but was not inherited by the process; its value was not printed or saved.
- **Earlier quota confirmation applied to the old experiment and cannot establish two remaining images now. Current free quota and effective protection were not reconfirmed, so no real POST was made.**
- At most one request each for open and point; a persistent ledger prevents duplication. Failure/timeout consumes the local allocation; unattractive results cannot trigger more requests. Successful generation with failed download permits GET continuation only, not regeneration.
- An unknown synchronous timeout does not justify inventing a polling task ID. Inspect saved state/request identifiers and service monitoring; no repeat POST before verification.

**M02 requests: 0; new candidates: 0. Billing was not queried, so zero verified cost is not claimed.** Public prices do not establish account entitlements. New-image gesture, finger, occlusion and vectorization checks have not occurred; attractive historical images cannot fill this gap.

## 6. Checks, Timing and Limitations

Nine targeted checks passed: unchanged full parameters/saved projection, local front-surface ordering, curve errors, nearby lines/holes, blank rejection, no detail fallback, separate intersection accounting and free-call preflight. Source passed ruff. This is not full UI or naturalness acceptance.

Three direct SVGs and two historical smooth SVGs were actually rendered in headless Microsoft Edge and Qt QSvgRenderer. XML/paths are valid; currentColor inherits webpage parent color; no bitmap embedding, scripts, external resources or clipPath; publication_ready=false. Differences are mainly antialiasing: foreground IoU approximately 0.94–0.98, with no isolated ink detected more than 1.5 pixels from the other engine's ink. F details were inspected. **This is not manual proof that every line is present, and the production UI was not operated.**

| Sample | Total direct-render time | Front-surface rasterization | Intersection diagnosis |
|---|---:|---:|---:|
| open | 3.105 s | 0.095 s | 0.103 s |
| point | 2.510 s | 0.267 s | 0.388 s |
| stress | 2.288 s | 0.243 s | 0.354 s |

Historical PNG smoothing took E 1.850 s and F 2.755 s, including local tracing/checks, excluding API calls, the full gallery and browser validation. No new pose solving or model inference ran. Whole-image grayscale MAE improved from 0.528 to 0.252 for E and 0.505 to 0.247 for F (0–255); large white backgrounds make these auxiliary metrics, not substitutes for local inspection.

M01-A strict edge/triangle crossing diagnosis reports open 0, point 148 and stress 133 pairs. Shared vertices are excluded; native-unit plane tolerance is 1e-7. Open wrists, adjacent folds, coplanarity and full containment may be missed. No penetration depth is measured; face counts do not measure visual severity, and zero does not guarantee no penetration. Red-marked meshes and all results remain in quality-v02.

## 7. Actual Git and Backup Status

Starting and current HEAD: 72269fdb2b67ea93629795e6238711728b4eee97.
Independent branch: experiment/mano-m02-vector-generative-v01.
The original archive branch experiment/mano-review-baselines is unchanged; stage tags retained:
G01-B c7370d9、M01-A 1c46828、M01-AH 54f7a72、M01-B 1db6382、M01-B1 06434e2。

Only scripts/mano_m02/ and this report were added this round; neither committed nor pushed. All output is in Git-ignored output/mano-m02/. Original photographs, restricted MANO data and derived meshes were not uploaded; outputs/source snapshots remain local only. Hashes are not backups.

The [final manifest](../../output/mano-m02/final-v01/manifest.json) records code, frozen protocol and reference hashes; [protection/reproduction checks](../../output/mano-m02/final-v01/preservation-and-reproduction.json) confirm 531 previously tracked files, 6, 579 historical outputs and 14 frozen files are unchanged. Explicit v04 E/F reruns reproduce paths/rendered pixels exactly. Default UI, models, production solver/SVG and historical baselines remain unchanged.

Reproduce via the [README](../../scripts/mano_m02/README.md); commands refuse existing output directories. Input resources and licensing requirements must be met; code alone cannot restore the whole experiment on another machine. Stop at this offline delivery, without changing defaults, entering another phase or issuing new requests.
