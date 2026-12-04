"""Reuse the official HaMeR crop renderer and inverse preprocessing transform."""

import argparse
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--hamer-root", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    run = Path(a.run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, a.hamer_root)
    os.environ.setdefault("PYOPENGL_PLATFORM", "win32")
    from hamer.utils.renderer import Renderer

    # OpenGL has selected the Windows loader; offscreen now needs its pyglet path.
    os.environ.pop("PYOPENGL_PLATFORM", None)
    from yacs.config import CfgNode

    audit = json.loads((run / "audit.json").read_text())
    cfg = CfgNode.load_cfg(audit["effective_config"])
    for row in json.loads((run / "results.json").read_text()):
        if row["status"] != "inferred_verified":
            continue
        folder = run / row["folder"]
        dest = out / row["folder"]
        dest.mkdir(parents=True)
        meta = json.loads((folder / "parameters.json").read_text())
        raw = np.load(folder / "prediction.npz")
        photo = (
            cv2.cvtColor(cv2.imread(str(folder.parent / "photo.png")), cv2.COLOR_BGR2RGB) / 255.0
        )
        h, w = photo.shape[:2]
        d = np.load(folder / f"{row['side']}_AH1.npz")
        faces = d["faces"] if row["side"] == "right" else d["faces"][:, [0, 2, 1]]
        renderer = Renderer(cfg, faces=faces)
        # Official helper adds wrist caps. Remove those display-only caps to keep native topology.
        renderer.faces = faces.copy()
        renderer.faces_left = faces[:, [0, 2, 1]].copy()
        for route in ["AH1", "AH2"]:
            d = np.load(folder / f"{row['side']}_{route}.npz")
            rgba = renderer(
                d["raw_vertices"].copy(),
                raw["pred_cam_t"].copy(),
                torch.tensor(raw["normalized_crop"]),
                return_rgba=True,
                mesh_base_color=(0.66, 0.78, 0.88),
            )
            cv2.imwrite(
                str(dest / f"{route}_crop.png"),
                cv2.cvtColor(np.rint(rgba * 255).astype(np.uint8), cv2.COLOR_RGBA2BGRA),
            )
            affine = np.array(meta["original_from_crop"])[:2]
            full = cv2.warpAffine(
                rgba, affine, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT
            )
            alpha = full[:, :, 3:4]
            overlay = full[:, :, :3] * alpha + photo * (1 - alpha)
            cv2.imwrite(
                str(dest / f"{route}_overlay.png"),
                cv2.cvtColor(
                    np.rint(np.clip(overlay, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR
                ),
            )
            contours, _ = cv2.findContours(
                (alpha[:, :, 0] > 0.3).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            outline = np.rint(photo * 255).astype(np.uint8)
            cv2.drawContours(outline, contours, -1, (0, 120, 225), 1, cv2.LINE_AA)
            cv2.imwrite(
                str(dest / f"{route}_outline.png"), cv2.cvtColor(outline, cv2.COLOR_RGB2BGR)
            )
        print(row["folder"], flush=True)
    (out / "contract.json").write_text(
        json.dumps(
            {
                "renderer": (
                    "official HaMeR Renderer, native faces restored to exclude added wrist cap"
                ),
                "pose_edits": False,
                "camera_translation_passed_as_copy": "official helper mutates x internally",
                "projection": (
                    "same crop camera, inverse saved crop affine including left reflection"
                ),
                "mesh_smoothing": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
