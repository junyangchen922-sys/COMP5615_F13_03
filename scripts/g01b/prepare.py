"""Freeze existing full-pose references. Never refit or alter historical inputs."""

import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import ImageDraw

from .common import (
    HERE,
    ROOT,
    ROUTE,
    load_image,
    local_record,
    qt_render,
    read,
    sha,
    square,
    write_json,
)


def prepare(case, dest, config_path=HERE / "config.json", prompt_path=HERE / "prompt.txt"):
    dest = dest.resolve()
    if dest.exists():
        raise FileExistsError("Preparation destination exists; use a new directory")
    audit = read(ROOT / case["audit"])
    render = read(ROOT / case["render_manifest"])
    photo = Path(audit["image"])
    if sha(photo) != audit["image_sha256"]:
        raise ValueError("Source photo hash changed")
    if sha(ROOT / case["pose"]) != render["pose_sha256"]:
        raise ValueError("Frozen full pose hash changed")
    with np.load(ROOT / case["pose"], allow_pickle=False) as pose:
        matrices = pose["matrices"]
        if matrices.shape[-2:] != (4, 4) or not np.isfinite(matrices).all():
            raise ValueError("Invalid complete pose matrices")
    if case.get("baseline_lock"):
        lock = read(ROOT / case["baseline_lock"])
        if lock["sha256"].get(case["pose"].replace("/", "\\")) != sha(ROOT / case["pose"]):
            raise ValueError("Reference pose does not match latest line baseline")
    # Loading Schema 3 checks the stored observations without changing them.
    import sys

    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "fingerspelling-asset-generator/src")]
    from cv_experiment.schema3 import load_sign_skeleton

    source = Path(audit["source"])
    for name, expected in audit["source_sha256"].items():
        if sha(source / name) != expected:
            raise ValueError("Stored observation hash changed")
    load_sign_skeleton(source)
    dest.mkdir(parents=True)
    shutil.copyfile(config_path, dest / "config.json")
    shutil.copyfile(prompt_path, dest / "prompt.txt")
    original, transform = square(load_image(photo))
    original.save(dest / "photo.png")
    image, shade_transform = square(load_image(ROOT / case["shaded"]))
    image.save(dest / "shaded.png")
    for key in ["structure", "baseline"]:
        svg = (ROOT / case[key]).read_text(encoding="utf-8-sig")
        shutil.copyfile(ROOT / case[key], dest / (key + ".svg"))
        qt_render(svg, dest / (key + ".png"))
    # Observations are a diagnostic overlay, not a generation constraint or ground truth.
    overlay = original.copy()
    draw = ImageDraw.Draw(overlay)
    chains = [
        [0, 1, 2, 3, 4],
        [0, 5, 6, 7, 8],
        [5, 9, 10, 11, 12],
        [9, 13, 14, 15, 16],
        [13, 17, 18, 19, 20],
        [17, 0],
    ]
    for side, color in [("left", "#2166ac"), ("right", "#b2182b")]:
        points = audit["image_transform"]["hands"][side]["landmarks"]
        xy = [
            (
                q["x_px"] * transform["scale_xy"][0] + transform["offset_xy"][0],
                q["y_px"] * transform["scale_xy"][1] + transform["offset_xy"][1],
            )
            for q in points
        ]
        for chain in chains:
            draw.line([xy[i] for i in chain], fill=color, width=3)
        for x, y in xy:
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=color)
    overlay.save(dest / "observations.png")
    sources = [
        photo,
        ROOT / case["audit"],
        ROOT / case["render_manifest"],
        ROOT / case["pose"],
        ROOT / case["shaded"],
        ROOT / case["structure"],
        ROOT / case["baseline"],
    ]
    asset = ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1/asset_manifest.json"
    manifest = {
        "route": ROUTE,
        "case": case["id"],
        "status": "prepared_not_generated",
        "publication_ready": False,
        "git_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "sources": [local_record(f) for f in sources],
        "asset": local_record(asset),
        "camera": render["camera"],
        "pose_sha256": sha(ROOT / case["pose"]),
        "transforms": {
            "photo_letterbox": transform,
            "shaded_letterbox": shade_transform,
            "reference_registration": (
                "not pixel-aligned to photograph; camera and scale unchanged; soft reference only"
            ),
        },
        "known_3d_defects": case["known_defects"],
        "contact_ground_truth": "unknown; 2D proximity is not confirmed 3D contact",
        "reference_order": ["photo.png", "shaded.png", "structure.png"],
        "files": {
            f.name: {"sha256": sha(f), "bytes": f.stat().st_size}
            for f in dest.iterdir()
            if f.is_file()
        },
        "manual_review": {
            "gesture": "pending",
            "finger_count": "pending",
            "hand_identity": "pending",
            "contact": "pending",
        },
    }
    write_json(dest / "prepared.json", manifest)
    return manifest
