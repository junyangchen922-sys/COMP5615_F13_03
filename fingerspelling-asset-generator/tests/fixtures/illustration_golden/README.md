# Illustration Golden Fixtures

This directory freezes the V2 renderer input and output used by the V3 quality
optimization plan.

The `v2` cases contain reviewed Schema 3.0 landmark JSON derived from the local
BSL demo test set. No source photograph is stored here. Each case contains:

- `source/`: the three reviewed Schema 3.0 JSON documents;
- `camera.json`: the fixed orthographic camera used by the baseline;
- `expected.json`: semantic expectations and pending human-review fields;
- `baseline.svg`: deterministic V2 renderer output;
- `baseline-preview.png`: OpenCV-only preview for visual comparison;
- `baseline-quality.json`: source/output hashes and headless geometry metrics.

Regenerate all machine-produced baseline files from the repository root:

```powershell
.venv\Scripts\python.exe scripts\generate_illustration_baselines.py
```

The baseline records current behavior; it is not an approval snapshot. In
particular, `pose_review` and `style_review` remain `pending`, and every output
remains `publication_ready=false`. The V3 renderer must use a new profile rather
than rewriting this V2 evidence in place.

The initial baseline reports no clipped or self-intersecting main contours. It
also exposes one sampled M_05 detail point outside its owning hand mask, which is
kept as measured evidence for the surface-detail optimization phase.
