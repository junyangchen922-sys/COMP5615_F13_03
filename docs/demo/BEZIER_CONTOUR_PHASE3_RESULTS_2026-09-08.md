# Bézier Contour Phase 3 Results — 2026-09-08

## Outcome

Phase 3 is complete. The project now converts the stable projected hand mask
contours into deterministic, bounded-error cubic Bézier SVG paths while retaining
the original polyline renderer as a fallback.

The implementation changes contour representation only. It does not alter the
reviewed skeleton, Phase 2 pose constraints, mesh deformation, camera, hand
contact relation or layout scale.

## Implementation

### Versioned contour profile

`semantic-bezier-contour-v1` centralizes:

- maximum contour fit error: 0.75 SVG unit;
- minimum feature fragment: 1.5 SVG units;
- near-collinear cleanup threshold: 0.04 SVG unit;
- protected turn threshold: 38 degrees;
- maximum semantic section size: 18 source points;
- V3 outer stroke: 2.8 SVG units;
- V3 detail stroke: 1.35 SVG units;
- QA curve flattening step: 0.5 SVG unit.

### Contour processing

`contour_vectorizer.py` implements:

1. closed-contour normalization and deterministic ordering;
2. stable seam selection at the leftmost/topmost point;
3. screen-clockwise winding normalization;
4. conservative removal of duplicate and nearly collinear raster points;
5. segmentation at curvature features and four directional extrema;
6. recursive cubic Bézier fitting with bidirectional error measurement;
7. stable path IDs and explicit closure;
8. spatial-grid self-intersection diagnostics;
9. exact-line cubic fallback if a fitted curve introduces an intersection;
10. strict rejection if the fallback still cannot satisfy the source geometry.

The fallback is defensive. None of the B/E/F/M paths required it.

### SVG integration

`render_bezier_line_art_svg()` writes the new
`rigged-hand-illustration-v3` variant. The output retains:

- `currentColor`;
- one common ViewBox;
- `<title>`, `<desc>` and audit metadata;
- deterministic path order and IDs;
- the current procedural detail curves;
- `publication_ready=false`.

The existing `render_line_art_svg()` output remains byte-compatible with the
tracked V2 golden fixtures.

### Quality-analysis performance

The original self-intersection and inter-hand distance calculations used nested
Python segment loops. Dense Bézier QA exposed their quadratic runtime cost.
They now use:

- a deterministic spatial grid before exact self-intersection tests;
- chunked NumPy segment-intersection and point-to-segment calculations.

Existing illustration-quality golden tests remain unchanged and pass.

## Golden-sample results

All values use the V2 hand mesh, Phase 2 constrained retarget, the tracked
B/E/F/M cameras and five timing repetitions.

| Sample | Source contour points | Cubic segments | Segment/point ratio | Maximum fit error | Self-intersections | Fallback paths | Median vectorization |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B_05 | 113 | 52 | 46.0% | 0.748800 | 0 | 0 | 134.540 ms |
| E_05 | 186 | 78 | 41.9% | 0.694930 | 0 | 0 | 627.316 ms |
| F_05 | 150 | 59 | 39.3% | 0.723838 | 0 | 0 | 431.466 ms |
| M_05 | 149 | 69 | 46.3% | 0.716313 | 0 | 0 | 510.682 ms |

All automated Phase 3 gates are met:

- every contour is explicitly closed;
- maximum measured bidirectional error is no more than 0.75 SVG unit;
- no output path has a self-intersection;
- no sample is clipped;
- no sample needs a line-cubic fallback;
- all four samples remain below the 800 ms vectorization budget;
- V2 golden SVG and quality records remain reproducible.

## Visual review

The generated comparison shows a conservative change: short polygonal turns are
smoothed while fingertips, finger valleys, thumb-web corners and wrist cut edges
remain protected.

The 128 px comparison keeps the main E and M finger gaps visible. B and F retain
their two-hand contact silhouette. The standardized composition is still small
inside the common ViewBox; global scale and anchor calibration belongs to Phase
6.

The comparison PNG uses the same preview stroke for both columns to isolate
geometry. The generated V3 SVG files contain the final 2.8/1.35 stroke widths.

Semantic sign recognition and final resemblance to the customer reference remain
manual review items. Surface details and overlapping-hand line removal are
scheduled for Phases 4 and 5.

## Reproduction

Run the focused tests:

```powershell
.\.venv\Scripts\python.exe -m pytest fingerspelling-asset-generator\tests\test_contour_vectorizer.py fingerspelling-asset-generator\tests\test_line_art_renderer.py fingerspelling-asset-generator\tests\test_illustration_quality.py -q
```

Generate comparison artifacts:

```powershell
.\.venv\Scripts\python.exe scripts\compare_bezier_contours.py --repeats 5
```

Outputs:

```text
output/phase3-bezier-contours/
  phase3-report.json
  polyline-vs-bezier.png
  polyline-vs-bezier-128.png
  B_05-polyline.svg
  B_05-bezier.svg
  ...
```

## Validation

- Phase 3 vectorizer, renderer and quality tests: 22 passed.
- Desktop Demo full suite: 574 passed, 1 optional real-model test skipped.
- Core pipeline full suite: 360 passed, 1 optional HaMeR test skipped, 4 subtests passed.
- Pyright: 0 errors and 0 warnings.
- Ruff: passed after import normalization.

## Next phase

Phase 4 replaces the procedural detail fallback with semantic surface curves,
palm/dorsal visibility, joint creases, palm lines, optional nail outlines and
strict clipping to each hand mask.

