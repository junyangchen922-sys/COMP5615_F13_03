"""Freeze complete saved MANO surfaces and photo-space projection without solving."""

import shutil
import subprocess

import numpy as np
from common import OUT, ROOT, digest_array, fresh, read, save, sha
from PIL import Image


def main():
    p = read(ROOT / "scripts/mano_m02/protocol.json")
    out = fresh(OUT / "frozen-v01")
    tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    protection = {n: sha(ROOT / n) for n in tracked if (ROOT / n).is_file()}
    # Keep previous output inventory as a reference, without rewriting or copying outputs.
    old = ROOT / "output/mano-archive-20260909-v01/inventory-before.json"
    save(
        out / "protection.json",
        {
            "HEAD": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "tracked_sha256": protection,
            "historical_inventory": str(old),
            "historical_inventory_sha256": sha(old),
        },
    )
    neutral = np.load(ROOT / "output/mano-m01a/audit-v01/right_neutral.npz")
    names = np.array(
        [
            "palm",
            "index",
            "index",
            "index",
            "middle",
            "middle",
            "middle",
            "pinky",
            "pinky",
            "pinky",
            "ring",
            "ring",
            "ring",
            "thumb",
            "thumb",
            "thumb",
        ]
    )
    for case in p["cases"]:
        dest = fresh(out / case["id"])
        src = ROOT / case["source"]
        d = dict(np.load(src))
        m = read(ROOT / case["parameters"])
        assert d["hand_pose"].shape == (15, 3, 3) and np.all(d["betas"] == 0)
        q = d["projected_vertices"].copy()
        v = d["raw_vertices"].copy()
        faces = d["faces"].copy()
        if case["route"] == "AH2":
            # HaMeR raw is the right-model camera system; left mirror is already in saved XY.
            # Restore physical winding for normal diagnostics, never mirror the pose again.
            camera_z = v[:, 2] + m["raw_pred_cam_t"][2]
            camera_v = v.copy()
            camera_v[:, 0] *= -1 if case["side"] == "left" else 1
            interp = "perspective"
            depth = -1 / camera_z
            crop_meta = {
                k: m[k]
                for k in [
                    "bbox",
                    "crop_from_original",
                    "original_from_crop",
                    "raw_pred_cam_t",
                    "input_size",
                ]
            }
        else:
            camera_v = v.copy()
            camera_z = v[:, 2]
            depth = camera_z
            interp = "orthographic"
            crop_meta = {"camera": m["camera"], "common": m["common"]}
        lo = q.min(0)
        hi = q.max(0)
        span = float(max(hi - lo) * p["render"]["crop_margin"])
        center = (lo + hi) / 2
        lefttop = center - span / 2
        scale = 512 / span
        projected = (q - lefttop) * scale
        photo = Image.open(ROOT / case["photo"]).convert("RGB")
        transform = (span / 1024, 0, lefttop[0], 0, span / 1024, lefttop[1])
        crop = photo.transform(
            (1024, 1024),
            Image.Transform.AFFINE,
            transform,
            Image.Resampling.BICUBIC,
            fillcolor="white",
        )
        crop.save(dest / "photo.png")
        # Camera-facing geometry, face labels from this MANO's weights only.
        vl = names[neutral["weights"].argmax(1)]
        fl = []
        for f in faces:
            vals, cnt = np.unique(vl[f], return_counts=True)
            fl.append(str(vals[cnt.argmax()]))
        arrays = {
            **d,
            "camera_vertices": camera_v,
            "camera_z": camera_z,
            "visibility_depth": depth,
            "projected": projected,
            "rest": neutral["vertices"],
            "weights": neutral["weights"],
        }
        np.savez_compressed(dest / "input.npz", **arrays)
        shutil.copyfile(ROOT / case["parameters"], dest / "source-parameters.json")
        cx, cy = np.mean(projected, axis=0) * 2
        # Common fixed detail window around palm/finger-root area, set without generated output.
        detail = [
            int(max(0, cx - 220)),
            int(max(0, cy - 200)),
            int(min(1024, cx + 220)),
            int(min(1024, cy + 240)),
        ]
        record = {
            **case,
            "input_sha256": sha(src),
            "parameters_sha256": sha(ROOT / case["parameters"]),
            "original_photo_sha256": sha(ROOT / case["photo"]),
            "frozen_arrays_sha256": sha(dest / "input.npz"),
            "full_pose_sha256": digest_array(d["hand_pose"]),
            "global_rotation_sha256": digest_array(d["global_orient"]),
            "mesh_vertices_sha256": digest_array(v),
            "MANO_RIGHT_sha256": sha(PathModels / "MANO_RIGHT.pkl"),
            "betas": d["betas"].tolist(),
            "faces_sha256": digest_array(faces),
            "interpolation": interp,
            "photo_crop": {
                "original_origin": lefttop.tolist(),
                "original_side_pixels": span,
                "canvas_scale": scale,
                "source_transform": crop_meta,
            },
            "detail_crop_1024": detail,
            "face_regions": fl,
            "region_source": "dominant original MANO skinning weights, not old model face IDs",
            "publication_ready": False,
            "pose_edits": False,
            "details_fallback": False,
        }
        save(dest / "manifest.json", record)
        print(case["id"], case["route"], flush=True)
    save(out / "protocol.json", p)
    save(
        out / "lock.json",
        {
            "protocol_sha256": sha(out / "protocol.json"),
            "source_protocol_sha256": sha(ROOT / "scripts/mano_m02/protocol.json"),
            "freeze_source_sha256": sha(__file__),
            "files": {f.relative_to(out).as_posix(): sha(f) for f in out.rglob("*") if f.is_file()},
            "frozen_before_routes": True,
        },
    )


if __name__ == "__main__":
    from pathlib import Path

    PathModels = Path("D:/Code/mano_v1_2/mano_v1_2/models")
    main()
