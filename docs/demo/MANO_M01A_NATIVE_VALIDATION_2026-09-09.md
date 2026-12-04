# M01-A — MANO Asset Recovery and Native Hand Validation

Date: 2026-09-09. Conclusion **B: assets are readable, but large flexion has clear local surface defects; address them before M01-B.** This does not establish that MANO is necessarily worse than other models; no fair cross-model comparison occurred.

![Key evidence](../../output/mano-m01a/evidence-v01/key_evidence.png)

[Full image index](../../output/mano-m01a/index.html) · [index local failure](../../output/mano-m01a/evidence-v01/isolated_pip_failure_crop.png) · [thumb base](../../output/mano-m01a/evidence-v01/thumb_base_crop.png) · [fist setting comparison](../../output/mano-m01a/evidence-v01/fist_setting_comparison.png)

## Visual results and decision

| Motion | Actual observation | Conclusion boundary |
|---|---|---|
| Zero-rotation open / model mean pose | Clearly different; palm/back, thenar, gaps readable, polygonal tips/bases | Numeric/parameter definitions verified, not polished-asset acceptance |
| Each of five fingers: small / medium / deep | Three levels per finger, independent left/right assets; palmar flexion, fixed lengths; no reverse bending observed | Basic motions inspectable, not all combinations guaranteed natural |
| Three thumb-opposition candidates | Overall base volume remains, palmar turn visible; deeper motions retain obvious outer corners | Hand-set candidates, geometrically defined axes rather than authored certified anatomical controls |
| Loose fist / asymmetric bend | Readable; no covered nonadjacent surface intersections detected | Loose fist is not an accepted natural full fist |
| Initial fist_candidate | More claw-like, inner fold intersections on both sides | Failure retained, not correct-fist truth |
| v02 closing candidate | MCP adduction/differing finger angles still unsatisfactory, adding finger-palm/inter-finger intersections | Setting changes did not solve it; integration not recommended |
| Thumb/index proximity candidate | Approaches but remains separated; selected tip vertices 0.020318 native units apart (about 20.3 mm under meter convention) | No valid skin contact; 2D proximity is not contact |

**Earliest localized anomaly:** with other fingers inactive and only index PIP at 85°, 17 nonadjacent triangle pairs still intersect, independently confirmed by segment-through-triangle checks. None detected at 45°/65°. Using that joint's native mean-pose rotation-vector axis still yields 17 at 85°. The same finger at first-fist 65°/85°/45°, others open, yields 13. Thus at least this defect does not require finger-palm/multifinger contact and is not caused by MediaPipe, C, 21-point compression, or SVG.

![Fixed-side-view local diagnostic](../../output/mano-m01a/evidence-v01/isolated_pip_failure_crop.png)

Each row shows the same geometry with shading, flat normals, and intersecting faces. Red marks whole participating triangles, not penetration depth. Flat shading changes display normals only, not smoothing, subdivision, or vertices. Inner folds are visible and cannot be dismissed as lighting grooves. Two axis definitions do not uniquely implicate weights: **surface defects after native LBS + pose correction are confirmed; axis error, local base geometry, weights, and corrective contributions remain incompletely separated.** No asset components changed.

Minimum next scope: preserve left/right index PIP 65°, 85°, and mean-axis 85° complete poses; examine stronger axis evidence and native corrective/skinning contributions locally before proposing a bounded repair. First prove open/45°/65° preservation and equivalent runtime repair. No real-input, contact, or UI integration first; a blanket 65° limit must not hide deep-flexion failures. **Stop at M01-A.**

## Recovered history

- Searched current code/docs/Git path history, MANO/HaMeR files under `D:/Code`, and accessible task lists; read the latest four turns of archived **HaMeR Branch** (`01a0217a-7258-7b21-a26f-e371a067d612`). Not every old message in every task; absence from search is not proof of no history.
- Git `79a6c8b` (2026-08-23) implements MediaPipe + HaMeR; `62eb5dc` (2026-08-24) adds schema3 coordinates. Reliable current entries: `src/cv_experiment/estimators/hamer.py`, `hamer_mapping.py`, `docs/HAMER_SETUP.md`. Historical HaMeR commit: `3a01849f4148352e9260b69bf28b65d1671a4905`.
- Historical route: photo boxes→HaMeR→MANO→21 points. Task evidence: initially blocked on licensed models, then user supplied right model and left/right/two-hand photos ran; later paused by user during small-sample manual labeling. No evidence MANO was abandoned for unnatural native shape. Historical left uses mirrored right inference, not verified MANO_LEFT.
- Old environment works: Python **3.10.11** (not documented 3.10.20), torch 2.11.0+cu130, smplx 0.1.28, chumpy 0.70, numpy 1.26.4. No HaMeR checkpoint load/recognition; CPU native deformation only.
- Recovered `D:/Code/mano_v1_2/mano_v1_2/models/MANO_LEFT.pkl`, `MANO_RIGHT.pkl`, and parent `LICENSE.txt`: ordinary readable files, not links, placeholders, or LFS pointers. Full-byte reads, pickle-structure precheck, and actual loading completed. HaMeR `_DATA/data/mano/MANO_RIGHT.pkl` hash matches recovered right model.

| File | Bytes | SHA-256 |
|---|---:|---|
| MANO_LEFT.pkl | 3821391 | `c4022f7083f2ca7c78b2b3d595abbab52debd32b09d372b16923a801f0ea6a30` |
| MANO_RIGHT.pkl | 3821356 | `45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767` |
| LICENSE.txt | 4330 | `75fc4da03259504ce9a4ed2418ab98dd59647add7ff95e7691c4d55fb0e3cf63` |

Directory identifies v1.2; [official version notes](https://mano.is.tue.mpg.de/) say v1.2 changes only code, with models unchanged from v1.1. No official archive checksum was obtained; local hashes are not official signature certification. Authors: Javier Romero, Dimitrios Tzionas, Michael J. Black / Max Planck.

Local LICENSE and [official license](https://mano.is.tue.mpg.de/license.html) restrict use to noncommercial research, education, etc., and restrict third-party provision. **Not deemed redistributable or licensed for commercial generated assets.** New machines must [register officially](https://mano.is.tue.mpg.de/), accept applicable terms, obtain both files, store externally, and reference by parameters. No model download, license change, in-repo copy, or model/output upload.

## Parameter and implementation contract

- Reuses installed `smplx.MANO`, not a new deformation algorithm. Per hand: 778 vertices, 1538 triangles, 16 native joints; all 10 shape dimensions, 135×2334 pose correctives, 778×16 weights, 16×778 regressor retained. Open wrist has 16 boundary edges; no non-manifold edges or faces below 1e-12 native area.
- All motions fix **betas=[0]*10**, `use_pca=false`, `flat_hand_mean=true`. Each frame saves 45 parent-local axis-angle values, separate global axis-angle/translation; model angles in radians, recipes in degrees. Recovery bypasses 21 points. PCA is checked only for interface equivalence, not substituted for native testing.
- Zero local rotations at fixed shape equal template bind pose; zero input with `flat_hand_mean=false` adds the model mean hand pose. Mean/open surface RMS approximately 0.039668 native units. Full-matrix `MANOLayer` does not add mean again.
- Native coordinates/bind offsets retained. MANO bind rotations are identities; local axes are model axes inheriting parent rotations, without Hands Rigged-like authored anatomical controls. Flexion uses asset segment direction and observed palmar normal, verified per joint with ±10° scans; independently for each side, without copying negative-X rules. Thumb adduction/palmar rotation/roll remain candidate motion definitions.
- Rendering subtracts only fixed bind wrist and multiplies an orthogonal basis, without reflecting mesh. Y is wrist→middle MCP; X is ulnar→radial with Y removed; Z=X×Y. Palm view is right +Z, left −Z, verified by palm/back images. Global rotation pivots at regressed wrist; translation adds independently; numeric contract verified.
- Native vertices are unscaled and interpreted under customary MANO **meter** convention, open-hand major extent about 0.193. No explicit SI metadata; consistent with [manopth multiplying by 1000 for millimeters](https://github.com/hassony2/manopth/blob/master/manopth/manolayer.py), not individual measurement. Diagnostics retain native units; no automatic conversion from body dimensions or old HaMeR `model_unit`.
- Left/right `shapedirs` are nearly identical rather than X-mirrored, consistent with [reported issue #48](https://github.com/vchoutas/smplx/issues/48). beta=0 is unaffected; mirrored motion geometry maximum difference about 1.86e-8 native units. Address/revalidate before changing standard shape; no silent asset-array flip.

## Verification, reproduction, and storage

Full commands: [scripts/mano_m01a/README.md](../../scripts/mano_m01a/README.md). Each action has complete JSON parameters, NPZ native geometry/joints/parents/fixed-camera basis, and left/right palm/back/side 900×900 shading/wireframes. Blue joints are labeled X-ray overlays, not visible surface lines. Shared orthographic half-height 0.125, target `[0,0.075,0]`; no per-action reframing. Crops use fixed screen boxes and 2×; full images remain.

- 60 ±10° scans follow corresponding palmar directions; 46 basic motions, 4 revised combinations, 10 local diagnostics are finite, with max bone-length change within 1e-8 native units.
- 60 motion/local/revised save/restores match full-matrix entry vertexwise; maximum recovery/matrix difference in tests 0. Initial standalone replay threading differed by 3.73e-9; single-thread replay-v02 corrected reproduction conditions, retaining both.
- Global-transform max error 3.19e-8; PCA→explicit parameters 1.86e-9; mean added once yields identical results. Shape/pose-corrective probes confirm nonzero contributions; probes were not used in motion figures.
- Intersection checks use VTK whole-surface triangle bounds, zero box/cell tolerance, shared-vertex exclusion and symmetric deduplication; local failures additionally use strict crossing with plane 1e-7 native units and barycentric 1e-6. Three asset-free tests cover true crossing, adjacency exclusion, separation. No volume; coplanar contact, containment, adjacent folds may be missed, so nondetection is not a guarantee.
- Deformation/rendering timed separately: 46 basic native forwards total **0.038 s** excluding load/save; 276 shaded/wire images total **29.681 s**, median **0.110 s**. Single local run, not performance promise; diagnostics, compositing, and loading separate.
- Default `opengameart-fps-arms-cc0-v1` actually loaded again, 1705 vertices per hand. Existing tracked files unchanged from start; UI/default solver/currentColor/publication_ready/V2 baseline untouched. No full before/after hashing of historical ignored output was performed or claimed; all writes were confined to new directories.

Start `c7370d90029ed2509c54544700c212d378a3cddd`, original `experiment/g01b-raster-trace-v0.1`; independent `experiment/mano-m01a-native-validation`. Initially clean, no unfinished merge/applicable AGENTS.md. New code/report remain local without automatic commit/push/release tags. `output/mano-m01a/` is ignored, **not Git-protected/uploaded**; restricted models remain in place. `manifest.json` records code/result hashes, `protection.json` records protection checks.

**Program/interface checks passed; natural-hand acceptance under large flexion failed.** This round corrects motion classification, diagnostics, and recovery conditions, not MANO deep-flexion surfaces.
