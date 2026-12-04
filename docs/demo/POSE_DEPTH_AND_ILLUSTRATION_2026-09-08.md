# Depth Branches and Illustration: Independent Validation (2026-09-08)

This round began September 8, with final checks extending into September 9. Default UI, model and production export remain unchanged. Results still require visual acceptance; fixed native-pose line drawing is not presented as successful photograph recognition.

Open `output/pose-depth-illustration/index.html` first. Full images, details, actual SVGs and manifests are shown separately there.

## 1. Real Inputs: Incorrect Depth Measurements Removed, Contact Layout Unresolved

The experiment distinguishes raw observations, within-hand relative Z, display-depth gauge and unknown inter-hand depth. Wrist Z is excluded from fitting; global Z translation is a gauge freedom, not a measurement. Each hand uses `(predicted point Z−predicted wrist Z)−(observed point Z−observed wrist Z)` with low-weight pseudo-depth; shape, bone lengths and widths stay fixed. Wrist Z=0 after independent solving is merely a display reference, not equal hand depth or contact.

E/F/M each test observation-based and reflected-depth initializations. Reflection changes only initialization, leaving axes, observations and weak priors unchanged; reflected depth is not truth. All branches, full poses, residuals and surface diagnostics are retained without silently selecting one pose by lowest point error. Reflected F fails severely, and some E/M hands worsen substantially; it is not a general fix.

- **E:** crowded local folds remain; removing default wrist Z does not automatically restore natural folds. Inter-hand contact depth is unknown; contact was not forced.
- **F:** three documented local right-hand-in-front cues are reused from the photograph. They specify ordering, not skin-contact distance. Full-surface ray intervals give an approximate −49.61 mm upper bound on relative right-hand depth for local nonpenetration. The minimal −50.11 mm translation yields gaps about 0.50 / 16.27 / 28.83 mm, with identical 2D placement but no proof of correct overall contact; rejected.
- **F joint candidate:** both palms' rotations, local finger rotations and relative depth are free under 2D constraints and a 60-evaluation budget. It converges in 58 evaluations, 113.72 seconds, to about −50.07 mm translation with 2D RMS change below 0.003 px; large gaps remain. This demonstrates insufficient ordering evidence to select a contact branch, not success.
- **M:** no unverified local occlusion labels were added; relationships remain unknown and folded boundaries/depth are ambiguous.

F's interval has no known lower bound. The 0.5 mm margin, ±60 mm search range and rotational trust region are engineering assumptions, not observations, and do not establish correct contact. Surface-intersection counts are diagnostic only, missing same-finger folds and blended palm/finger regions; they measure neither penetration depth nor naturalness.

The missing next evidence is local surface correspondence and contact/noncontact, especially where F's two fingers cross—not more iterations or a stronger neutral prior. Missing depth evidence did not block illustration work.

## 2. Illustration: Test Export with the Full Pose Fixed

The fixed sample is Phase 1B `index-coordinated-40/A_native/pose.npz`, using native full skinning transforms directly without 21-point reconstruction. Palm, oblique and dorsal cameras are fixed, with equal-scale before/after comparisons per view. This isolates rendering, is not a product template and has not been declared naturally acceptable.

Three causes were identified:

1. The old exporter explicitly excludes palm lines/nails and skips joint cues on bent fingers: an expression-policy problem.
2. Internal-boundary deduplication at “1.05 units from the outline” truncates endpoints; uniform short-line removal loses genuine folded edges. The experiment extends at most 1.25 SVG units along the same depth-visible original mesh contour, adding anatomical-region and two-sided depth-jump checks for short lines. It neither bridges occlusion gaps nor hand-edits final SVGs.
3. Native narrow grooves produce overlapping short backtracking contours, not all legitimate finger edges. Extent/length checks suppress narrow return folds, but actual folded boundaries remain incomplete; extra creases cannot replace them.

New `standard-curves.json` defines standard palm lines, short joint cues and nails on the asset's bind surface, storing triangles/barycentric coordinates. Snapping respects anatomy, palm/back surface and continuity, with no neighboring-finger fallback. After deformation, local normals and a shared two-hand depth buffer filter visibility; whole-palm orientation no longer removes visible nails on bent fingers. Final output remains clipped vector segments without clipPath.

**Remaining problems:** palm/back cues differ, but nails are small and folded-index arcs remain hard to read; E's folded boundaries do not reach the target example's completeness. The main right-thumb nail fails the bind-ray check and is explicitly absent, without invented drawing. An additional two-view candidate determines nail centers from dorsal mesh geometry: right-thumb snapping improves, but folded nails/finger edges remain ambiguous, so it was not promoted. Records are in `nail-candidate/`. Curves apply only to this Hands Rigged topology, not FPS Arms. No thenar lines were added to hide grooves.

## 3. Native Asset Defects Accounted for Separately

The native full `thumb-opposition-20` thenar groove enters existing structure extraction and creates broken palm lines; it is not new C error. New filtering reduces fragments but does not recover a readable inner thumb edge; an empty palm after deleting lines is not a repair. Separate front/oblique/details compare native weights with the existing limited weight candidate, without expanding scans.

The candidate reuses Phase 1B's validated static local transfer: at most 25% of original Bone.021 weight to Bone.016, with unchanged topology/full pose. Regional improvement remains insufficient: **not adopted**. Future runtime adoption must retain the same static weight change before native subdivision/export. Actual native-evaluated meshes were used to test lines; no repair was silently integrated into defaults. Previous open, 10/20/30°, oblique/side checks remain at original paths.

## 4. Deliverables and Boundaries

Code: `scripts/pose_depth_illustration/`; tests: `tests/test_pose_depth_illustration.py`. Manifests/JSON preserve native/photo identities, full poses, missing resources, depth intervals and rejection reasons. All SVGs retain currentColor and publication_ready=false.

Checks cover relative-depth Jacobians, global-Z invariance, full-pose replay, no per-segment scaling, resource-region constraints, old-source hashes and actual SVGs. Current Qt and independent Edge previews are recorded in the gallery. Automated checks do not judge naturalness.

**Conclusion:** engineering experiments are complete; real-input depth lacks specific evidence, illustration can progress independently but folded edges remain insufficient, and native thenar repair lacks meaningful benefit. No new default route was selected and no acceptance of old results is requested. Inspect the gallery's three evidence categories separately.

Measured timings: single-hand relative-depth solving about 0.10–0.40 s; F joint candidate about 113.72 s. E shading about 0.45 s, original full-pose projection 15.87 s; structure re-extraction 38.99 s; final SVG/Qt with local visibility recomputation 33.14 s. The latter stages duplicate depth calculations and are unoptimized, so no rendering speed improvement is claimed. Manifests retain actual timings. Eighteen related automatic checks pass; three main Qt/Edge stroke-coverage agreements are about 98.9–99.4%, validating display compatibility only.

Reproduction scripts and stage entries are provided. Each stage was run and verified; the entire dense-rendering entry was not redundantly rerun.
