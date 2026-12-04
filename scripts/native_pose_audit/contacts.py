# ruff: noqa: E402
"""Limited native surface intersection audit; never interprets counts as naturalness."""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "fingerspelling-asset-generator/src")]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from pose_phase0.metrics import intersections

P = Path(sys.argv[1]).resolve()
asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
result = {
    "method": "VTK triangle boundary intersection; disjoint majority dominant-bone surface regions; shared-vertex pairs excluded",
    "limitations": "Not penetration depth, contact validity or volume. Same-digit folds and mixed label boundaries can be missed; exact coplanar contacts may be missed. Mesh cuff is open.",
    "cases": {},
}
source_group = sys.argv[2] if len(sys.argv) > 2 else "corrected"
cases = (
    [
        p.name
        for p in sorted((P / source_group).iterdir())
        if p.is_dir() and (p / "right.npz").exists()
    ]
    if source_group != "corrected"
    else ["open", "index-palmar-45", "opposition-100", "fist-palmar-100", "fist-palmar-volume"]
)
for name in cases:
    row = {}
    for side in ["left", "right"]:
        d = np.load(P / source_group / name / (side + ".npz"))
        mesh = getattr(asset, side + "_mesh")
        v = d["vertices"]
        f = mesh.faces
        dominant = mesh.joint_indices[np.arange(len(v)), mesh.joint_weights.argmax(1)]
        names = np.array([asset.rig.bones[i].name for i in dominant])
        groups = {}
        for digit in ["thumb", "index", "middle", "ring", "pinky", "palm"]:
            mask = np.array(
                [
                    n.startswith(("hand.", "palm_"))
                    if digit == "palm"
                    else digit in n and not n.startswith("palm_")
                    for n in names
                ]
            )
            groups[digit] = f[mask[f].sum(1) >= 2]
        hits = {}
        keys = list(groups)
        for i, key in enumerate(keys):
            for other in keys[i + 1 :]:
                hit = intersections(v, groups[key], v, groups[other], True)
                hits[key + "/" + other] = hit
        row[side] = hits
    result["cases"][name] = row
    print(name, {s: sum(v["triangle_pairs"] for v in row[s].values()) for s in row}, flush=True)
(
    P
    / (
        "native-intersections.json"
        if source_group == "corrected"
        else source_group + "-intersections.json"
    )
).write_text(json.dumps(result, indent=2), encoding="utf8")
