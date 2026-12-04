# G01-B: Two Real Candidates and Actual SVG Comparison

Status: **Real pipeline completed; visual/gesture acceptance pending; not entering defaults.**

Used Singapore `qwen-image-2.0-pro-2026-06-22`, one call each for E/F, both HTTP 200,
each returning one 1024×1024 PNG. No mock results, extra candidates, or automatic POST retries.
Photo/shaded-model/structure triplets follow frozen configuration; no sample-specific pose/camera changes.
Execution code commit: `772e787`. The service returned no separate model version, so `model_returned=null`.

## Inspect actual images

Images and original inputs remain only in local ignored output, not uploaded to Git.
Links below point from this report to local results; a fresh clone requires these artifacts separately.

### E: Local line cleanup, limited overall hand-shape improvement

![E full comparison: photo, old SVG, real PNG, actual SVG](../../output/g01b/deliverables/E_05/full-comparison.png)

![E equal-magnification crops: old SVG, real PNG, actual SVG](../../output/g01b/deliverables/E_05/detail-comparison.png)

- Approaching fingertips, pointing relation, and overall open-hand layout are broadly retained; no overall mirroring observed.
- Some old fragmented lines became more continuous palm arcs/joint cues; folded parts of the pointing hand gained structure cues.
- **Silhouette/proportions remain very close to the references**; generation has not been shown to repair 3D finger proportions.
  Thumb-base/folded-finger naturalness still needs review; extra palm lines do not prove pose correctness.
- Fingertip contact remains crowded and requires region-by-region photo review, not pixel similarity as correctness.

Actual asset: [BSL E SVG](../../output/g01b/deliverables/E_05/bsl-e-static-both-g01b-v01.svg)
and [Manifest](../../output/g01b/deliverables/E_05/manifest.json).

### F: Clearer structural improvement, but semantic/style risks remain

![F full comparison](../../output/g01b/deliverables/F_05/full-comparison.png)

![F equal-magnification contact region: old SVG, real PNG, actual SVG](../../output/g01b/deliverables/F_05/detail-comparison.png)

- Bent-finger edges are more continuous than old SVG; several downward tips are rounder, and nails/joint cues help distinguish parts.
- Ownership of central horizontal overlapping fingers and hidden portions remains ambiguous; added nails do not prove finger order/contact.
- **F lines are noticeably thinner than E**; one prompt did not automatically deliver consistent asset style.
- F fine lines show more jaggies after vectorization; PNG smoothness did not fully transfer to SVG.

Actual asset: [BSL F SVG](../../output/g01b/deliverables/F_05/bsl-f-static-both-g01b-v01.svg)
and [Manifest](../../output/g01b/deliverables/F_05/manifest.json).

## Judge generation and vectorization separately

These two results establish API→download→real vector-path connectivity, **not reliable generation of arbitrary gestures**.
Multiple references are soft guidance; 3D thenar grooves, compressed fingers, and depth errors can propagate into drawings.
Both outputs match structure-reference composition size more closely than photo size. A fixed viewBox standardizes only the canvas;
it does not establish standardized hand scale, line widths, or positions across letters.

Current vectorization uses binary ink boundaries and polygon paths. It truly embeds no PNG, preserves transparent holes,
supports currentColor, title/desc, auditable metadata, and needs no clipPath.
However, binarization discards PNG antialiasing grayscale; enlarged edges look stiff, especially F.
Thresholded ink IoU=1.000 shows binary-shape preservation, not curve beauty, finger counts, or gesture correctness.

All local comparisons use the same crop and 2× magnification for old SVG, generated PNG, and actual SVG,
without independent angle/scale changes to beautify candidates; full canvases are also provided. Crop configuration affects report display only.

## Engineering checks and timings

| Sample | Generation | Download | Vectorization and Qt checks | Original vector-stage size |
|---|---:|---:|---:|---:|
| E | 29.67 seconds | 1.62 seconds | 0.189 seconds | 84, 484 bytes |
| F | 29.17 seconds | 0.91 seconds | 0.183 seconds | 61, 828 bytes |

Final packaging only fills BSL/letter labels and provenance; path coordinates are unchanged, so files are slightly larger. Exact sizes and
SHA-256 are in adjacent JSON. Letter labels come from hash-verified observations, not automatic classification.

- Both actual SVGs were rendered by Edge and the application's QSvgRenderer.
- Both thresholded ink IoUs are 1.000; parent CSS color inheritance passed, with slight antialiasing differences.
- Focused tests: 18 passed; Ruff passed. Covers free-quota gates, cross-request rate-limit cooldown,
  timeout reservations, duplicate-generation prevention, download recovery, real paths/holes, and label-source hashes.
- No full manual acceptance of the current Demo UI; this experiment is not UI-integrated.
- Default asset, solver, production SVG export, and historical baselines are unchanged.

Cost: before calls, the user confirmed at least two free images and effective Free Quota Only. Exactly two calls this round,
with no paid fallback. Responses contain no billing, and **actual charges were not independently queried**; HTTP success is not billing verification.
The local two-image allowance for this round is exhausted; no further candidates.

## Reproduction and storage

Interface/parameters: `scripts/g01b/README.md`; configuration, prompt, input photo/structure references, full pose, and camera
all have hash records. A fixed random seed does not guarantee bitwise cloud reproducibility; save actual PNGs separately.
`output/g01b/requests/` retains response states, request IDs, PNGs, and initial vector output.
`output/g01b/deliverables/` retains deliverable SVGs, PNGs, equal-scale comparisons, and public manifests.
Signed download URLs remain only in ignored private recovery files, not committed reports or public manifests.

Existing PNG conversion/packaging can rerun offline without a paid-interface call. Packaging entry:

```powershell
.venv/Scripts/python.exe -m scripts.g01b.package --dest output/g01b/deliverables-replay
```

All generated images, photos, and comparisons remain local only; Git commits do not back them up.

## Judgment and next-step boundaries

**Further research is justified, but current results do not justify automatic publication or a default switch.**
F shows potential for clearer structure lines; E mainly shows local cleanup, without demonstrated shape repair.
The next specific technical defect is converting raster ink into smooth vector curves; test subpixel boundaries and error-bounded
curve fitting rather than simply increasing simplification thresholds to delete lines. Generation needs a separate small comparison to determine whether structure references
inherit old shapes too strongly; do not automatically exceed this round's call allowance.

Human review: left/right identity, visible/occluded finger counts, bending direction, central overlap ownership, required contact points,
palm/back and nail placement, cross-sample scale/line-width consistency, and output/source-image licensing.
Retain `publication_ready=false`, consultant sign-off pending, and `NOASSERTION`.
