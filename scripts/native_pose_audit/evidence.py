# ruff: noqa: E402
# Independent experiment imports the existing runtime from source.
"""Evidence boards and native-stage metrics. All crops/cameras are shared across routes."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "fingerspelling-asset-generator/src"),
    str(ROOT / "src"),
]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from native_pose_audit.render_native import VIEWS, panel, render
from pose_phase0.metrics import stats

P = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "output/native-pose-audit"
OUT = P / "boards"
OUT.mkdir(exist_ok=True)
ASSET = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")


def cropboard(paths, labels, name, crop=(250, 290, 590, 640), zoom=2):
    cells = []
    for p, label in zip(paths, labels, strict=True):
        im = cv2.imread(str(p))
        x0, y0, x1, y1 = crop
        im = im[y0:y1, x0:x1]
        im = cv2.resize(im, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
        top = np.full((46, im.shape[1], 3), 255, np.uint8)
        cv2.putText(
            top, label, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 1, cv2.LINE_AA
        )
        cells.append(np.vstack([top, im]))
    cv2.imwrite(str(OUT / name), np.hstack(cells))


old = {
    "A_native": ROOT / "output/pose-phase0/hands/fist/hands/A_full/pose.npz",
    "B_structure": ROOT / "output/pose-phase0/hands/fist/hands/B_structure/pose.npz",
    "C_locked": ROOT / "output/pose-phase1/suite/fist/C/pose.npz",
}
for route, p in old.items():
    d = np.load(p)
    dest = P / "historical" / route
    dest.mkdir(parents=True, exist_ok=True)
    for side, tx in [("right", 0.11), ("left", -0.11)]:
        g = np.diag([-1, 1, -1]) if side == "left" else np.eye(3)
        v = (d[side + "_vertices"] - [tx, 0.35, 0]) @ g
        folder = dest / side
        folder.mkdir(exist_ok=True)
        for view in VIEWS:
            render(v, getattr(ASSET, side + "_mesh").faces, folder / (view + ".png"), view)
for view in VIEWS:
    paths = [P / "historical" / r / "right" / (view + ".png") for r in old]
    panel(paths, list(old), OUT / ("historical-ABC-" + view + ".png"), size=800)
    cropboard(paths, list(old), "historical-ABC-" + view + "-region.png")
    oldp = P / "historical/A_native/right" / (view + ".png")
    newp = P / "corrected/fist-palmar-100/registered-images/right" / (view + ".png")
    panel(
        [oldp, newp],
        ["Old stress fixture", "Native palmar candidate"],
        OUT / ("pose-fix-" + view + ".png"),
        size=800,
    )
    cropboard(
        [oldp, newp],
        ["Old stress fixture", "Native palmar candidate"],
        "pose-fix-" + view + "-region.png",
    )
for name in ["open", "index-palmar-45", "opposition-100", "fist-palmar-100"]:
    for view in ["palm", "side", "front", "oblique"]:
        routes = ["A_native", "B_structure", "C_locked", "C_axis_sign_probe"]
        paths = [P / "comparison-v2" / name / r / "right" / (view + ".png") for r in routes]
        panel(paths, routes, OUT / (name + "-ABC-" + view + ".png"), size=800)
        if name == "fist-palmar-100":
            cropboard(paths, routes, name + "-ABC-" + view + "-region.png")
# Gradual candidates, both hands, with the palmar view named explicitly per hand.
for side in ["left", "right"]:
    view = "front" if side == "left" else "palm"
    for group, names in [
        ("index", ["open", "index-palmar-15", "index-palmar-30", "index-palmar-45"]),
        ("opposition", ["open", "opposition-33", "opposition-66", "opposition-100"]),
        ("fist", ["open", "fist-palmar-50", "fist-palmar-100"]),
    ]:
        paths = [P / "corrected" / n / "registered-images" / side / (view + ".png") for n in names]
        panel(paths, names, OUT / (side + "-" + group + "-sequence.png"), size=650)
    paths = [P / "corrected/fist-palmar-100/registered-images" / side / (v + ".png") for v in VIEWS]
    panel(paths, list(VIEWS), OUT / (side + "-native-fist-views.png"), size=800)
    for view in ["front", "side", "palm"]:
        paths = [
            P / "corrected" / n / "registered-images" / side / (view + "-cage.png")
            for n in ["open", "opposition-100", "fist-palmar-100"]
        ]
        cropboard(
            paths,
            ["Open base cage", "Opposition base cage", "Fist base cage"],
            side + "-native-" + view + "-wire-region.png",
        )
# Shape/volume ablations, same full local pose, unchanged skin weights.
for view in ["palm", "side"]:
    names = ["fist-palmar-100", "fist-palmar-volume"]
    paths = [P / "corrected" / n / "registered-images/right" / (view + ".png") for n in names]
    panel(
        paths, ["Native LBS", "Native Preserve Volume"], OUT / ("volume-" + view + ".png"), size=800
    )
    cropboard(paths, ["Native LBS", "Native Preserve Volume"], "volume-" + view + "-region.png")
    # Reduced thenar-root movement is a pose redistribution, not the same target pose.
    p = P / "distributed/fist-palmar-100-root15/registered-images/right" / (view + ".png")
    panel(
        [paths[0], p],
        ["Root X -30 / MCP -15", "Root X -15 / MCP -30"],
        OUT / ("thumb-distribution-" + view + ".png"),
        size=800,
    )
metrics = {
    "source_sha256": hashlib.sha256(
        (
            ROOT
            / "output/pose-phase0/frozen/output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend"
        ).read_bytes()
    ).hexdigest(),
    "publication_ready": False,
    "default_changed": False,
    "thumb_authored_local_scale": {},
    "native_legacy_replay_mm": {},
    "volume_difference_mm": {},
    "area_diagnostic": {},
}
spec = json.loads((ROOT / "output/pose-phase0/native/extraction.json").read_text(encoding="utf8"))
audit = json.loads((P / "native-audit.json").read_text(encoding="utf8"))
for side in ["left", "right"]:
    orig = np.load(ROOT / f"output/pose-phase0/native/{side}-fist.npz")
    replay = np.load(P / f"legacy-native/old-fist-stress/{side}.npz")
    metrics["native_legacy_replay_mm"][side] = stats(
        np.linalg.norm(orig["vertices"] - replay["vertices"], axis=1) * 1000
    )
    a = np.load(P / f"corrected/fist-palmar-100/{side}.npz")
    b = np.load(P / f"corrected/fist-palmar-volume/{side}.npz")
    metrics["volume_difference_mm"][side] = stats(
        np.linalg.norm(a["vertices"] - b["vertices"], axis=1) * 1000
    )
    obj = audit["objects"]["Hand_Left" if side == "left" else "Hand_Right"]
    bone = next(b for b in obj["bones"] if b["name"] == "Bone.018")
    metrics["thumb_authored_local_scale"][side] = np.linalg.svd(
        np.array(bone["matrix_basis"])[:3, :3], compute_uv=False
    ).tolist()
    mesh = getattr(ASSET, side + "_mesh")
    ids = [
        i
        for i, b in enumerate(ASSET.rig.bones)
        if b.name.startswith(("palm_thumb", "thumb.01"))
        and b.name.endswith(".L" if side == "left" else ".R")
    ]
    weights = (mesh.joint_weights * np.isin(mesh.joint_indices, ids)).sum(1)
    region = weights[mesh.faces].mean(1) > 0.15

    def areas(v, faces=mesh.faces):
        t = v[faces]
        return np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2

    op = np.load(P / f"corrected/open/{side}.npz")["vertices"]
    ref = areas(op)
    for n in ["opposition-100", "fist-palmar-100", "fist-palmar-volume"]:
        v = np.load(P / f"corrected/{n}/{side}.npz")["vertices"]
        ratio = areas(v) / np.maximum(ref, 1e-18)
        metrics["area_diagnostic"][side + "/" + n] = {
            "region": "mean weight on palm_thumb + thumb.01 > .15",
            "triangles": int(region.sum()),
            "area_ratio_p01": float(np.percentile(ratio[region], 1)),
            "area_ratio_p50": float(np.median(ratio[region])),
            "ratio_below_0_35_count": int((ratio[region] < 0.35).sum()),
            "limitation": "Triangle area relative to relaxed original pose; not volume, collision or anatomical truth.",
        }
(P / "stage-evidence.json").write_text(json.dumps(metrics, indent=2), encoding="utf8")
print(json.dumps(metrics, indent=2))

# Isolate only the historical finger sign change; keep the original bad thumb.
for view in ("side", "palm"):
    paths = [
        P / root / name / "registered-images/right" / (view + ".png")
        for root, name in [
            ("legacy-native", "old-fist-stress"),
            ("sign-only", "old-fist-sign-only"),
            ("corrected", "fist-palmar-100"),
        ]
    ]
    panel(
        paths,
        ["Old stress", "Finger sign only", "Native local correction"],
        OUT / ("sign-only-" + view + ".png"),
        size=800,
    )

if (P / "contact-check").exists():
    names = ["fist-splay5-thumb40", "fist-splay8-thumb40", "fist-splay8-thumb45"]
    for view in ("palm", "side"):
        panel(
            [P / "contact-check" / n / "registered-images/right" / (view + ".png") for n in names],
            names,
            OUT / ("contact-check-" + view + ".png"),
            size=800,
        )
