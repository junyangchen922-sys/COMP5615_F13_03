# Fixed E line-readability experiment

This is an isolated renderer experiment, not a default UI/model/pose change.
The hand mesh and all matrices are replayed directly from the existing complete
E pose. No 21-point fitting, proportion changes or camera beautification occurs.

## Review

`output/line-readability/index.html` contains large equal-scale comparisons,
layers, crops, actual SVG links, and the limited native-bend view checks.
`manifest.json` contains boundary and per-curve stage diagnostics;
`classified-boundaries.json` and `intersections.json` provide geometric provenance.

- `final.svg`: actual measured visible boundaries + standard surface cues.
- `structure.svg`: the same structure without skin cues.
- `structure-conservative.svg`: omits known intersection boundaries.
- `boundary-provenance.png`: green visible boundaries; red known 3D intersections.

**Neither variant fixes the mesh.** The faithful variant draws an existing visible
sharp surface junction even where the geometry intersects. Such SVG paths are
explicitly marked `data-geometry-defect=known-3d-intersection`; the Manifest does
not treat them as validated contact. No invisible intervals are bridged.

## Reproduce

From the repository root, using its existing Python environment:

```powershell
.venv/Scripts/python.exe scripts/line_readability/reproduce.py --output output/line-readability-replay-20260909
```

The destination must not exist. The entry replays E and the three existing native
index-bend views, rasterizes the frozen meshes, builds the same semantic resource,
exports actual vector paths and runs Qt/Edge comparisons. It does not switch assets
or write to the prior experimental directories. Edge must be installed at the
recorded Windows path; no browser login/profile is used.

The **outer paths are cached strict outputs from the prior renderer**, verified by
hash and retained unchanged. This round does not rerun or relax contour fitting.
The new exporter recomputes frontmost surface ownership, structural paths, and
surface-bound cues. If contour fitting is changed later, regenerate the strict
source equally for both comparisons first. Do not silently substitute a diagnostic
outline when strict fitting fails.

For a fast iteration on the existing frozen input, `render.py` runs E and
`checks.py` reuses the three frozen visibility buffers. Run `deliver.py`,
`browser_check.py`, then `verify.py` after any final output change.

## Code and limitations

- `freeze.py`: unchanged mesh/pose/camera inputs, hashes, exact triangle owner buffer.
- `render.py`: mesh-connectivity test, visible patch boundaries, actual triangle
  intersections excluding shared topology, maximal chains, narrow-rim priority,
  local curve visibility and SVG layers. No letter-dependent drawing rules.
- `ownership.py`: graph-chain helper and cached strict outer extraction. Its CLI
  and `intersections.py` are early diagnostic probes, not the final classifier.
- `surface_curves.py`: reusable **this-topology-only** bind-surface palm/thenar,
  palmar/dorsal joint and nail guides. Barycentric anchors; no adjacent-finger fallback.
  Both thumb dorsal joint-1 guides have no valid bind ray and are explicitly absent.
- `checks.py`: existing index-coordinated-40 complete-pose palm/back/oblique views.
  These are rendering checks, not recognized photos or product templates.

Same-region self-intersections are not exhaustively tested. Nonlocal continuity
uses a bounded rest-surface geodesic heuristic; it is not an anatomical theorem.
Tiny features can be lost at the 1536 visibility resolution. Nails are semantic
standard guides, not authored native nail topology. E still has folded-finger
intersections, and the native thenar groove remains. The current source contour
also retains its existing sharp turns. No claim of overall visual acceptance.

Checks: `tests/test_line_readability.py`, alongside the existing
`tests/test_pose_depth_illustration.py`. Visual acceptance is not a test assertion.
