# Rigged hand runtime assets

The V2 SVG renderer uses the versioned assets in this directory.

opengameart-fps-arms-cc0-v1 is the installed zero-cost baseline. It was
converted from the CC0 OpenGameArt **FPS Arms (Rigged Only)** asset and contains
separate left/right meshes, skin weights, a 42-bone two-hand rig, MediaPipe
21-point mappings, licence provenance, and per-file SHA-256 hashes.

Validate every installed asset before tests or packaging:

    .venv\Scripts\python.exe scripts\validate_hand_assets.py --require

Rebuild this asset from the preserved Blender source with:

    blender --background "FPS ARMS RIG 1.blend" --python scripts/blender/convert_fps_arms_asset.py -- hand-assets/opengameart-fps-arms-cc0-v1

The source asset does not contain authored crease curves, so `crease_curves.json`
is intentionally empty. The renderer now derives sparse finger-joint, palm and
thenar lines from the posed 21-point landmarks with the
`procedural-hand-details-v1` profile. Inter-hand depth/occlusion is outside the
current monocular 2D scope; exported SVGs remain `publication_ready=false` until
anatomy, contact-sign and line-style human review passes.
## Smoothed V2 candidate

`opengameart-fps-arms-cc0-v2` is a deterministic candidate derived from the
validated V1 runtime asset. It applies one Loop subdivision level, interpolates
and re-normalizes the four strongest skin weights, records topology diagnostics,
and adds per-face anatomical/axis-surface labels plus an explicit cuff boundary.
Rebuild it without Blender after V1 has been generated:

    .venv\Scripts\python.exe scripts\build_hand_asset_v2.py

The source chain remains reproducible:

    CC0 Blender source -> convert_fps_arms_asset.py -> V1 -> build_hand_asset_v2.py -> V2

`active_asset.json` selects the runtime default when multiple validated assets
are installed. It remains pinned to V1 while V2 visual review is pending. Do not
change the selector merely because V2 loads successfully; first run the golden
comparison and complete the relevant human review.

V2 surface labels are intentionally named `positive-z`, `negative-z`, and
`sidewall`. Their anatomical palm/back meaning is still
`axis-labelled-pending-palm-calibration`; downstream code must not present those
axis labels as approved palm/dorsal semantics.
