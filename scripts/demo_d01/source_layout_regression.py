"""Re-run source detection with/without camera fusion; no MANO or GUI writes.

python -m scripts.demo_d01.source_layout_regression --dataset PATH --output PATH
Reports projection consistency and depth-prior decisions, NOT 3D accuracy.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

from .common import ROOT, setup_imports, write


def points(document):
    return np.array([[p[k] for k in "xyz"] for p in document["landmarks"]])


def angles(chain):
    v = np.diff(chain, axis=0)
    lengths = np.linalg.norm(v, axis=1)
    return np.degrees(
        np.arccos(
            np.clip(
                np.sum(v[:-1] * v[1:], axis=1) / np.maximum(lengths[:-1] * lengths[1:], 1e-12),
                -1,
                1,
            )
        )
    ).tolist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    setup_imports()
    from cv_experiment.estimators.mediapipe import MediaPipeEstimator
    from cv_experiment.estimators.pose import MediaPipePoseEstimator
    from cv_experiment.schema3 import build_schema3_documents
    from cv_experiment.schema3.adapters import build_signer_frame

    rows = []
    # All A/B variants plus alphabetically first two examples of other classes.
    files = []
    for directory in sorted(args.dataset.iterdir()):
        if directory.is_dir():
            samples = sorted(
                p for p in directory.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")
            )
            files.extend(samples if directory.name in ("A", "B") else samples[:2])
    with (
        MediaPipeEstimator(ROOT / "models/hand_landmarker.task") as hand_model,
        MediaPipePoseEstimator(ROOT / "models/pose_landmarker_full.task") as pose_model,
    ):
        for path in files:
            rgb = np.asarray(Image.open(path).convert("RGB"))
            hands, pose = hand_model.estimate(rgb), pose_model.estimate(rgb)
            size = (rgb.shape[1], rgb.shape[0])
            kwargs = dict(sign_language="BSL", symbol=path.parent.name)
            baseline = build_schema3_documents(hands, pose, **kwargs)
            fused = build_schema3_documents(hands, pose, image_size=size, **kwargs)
            raw = {
                "size": size,
                "pose": None if pose.world_joints is None else pose.world_joints.tolist(),
                "hands": [
                    {
                        "side": h.handedness,
                        "score": h.handedness_score,
                        "image": h.image_joints.tolist(),
                        "world": h.spatial_joints.tolist(),
                    }
                    for h in hands.hands
                ],
            }
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            folder = args.output / digest[:12]
            write(folder / "raw.json", raw)
            write(
                folder / "baseline.json",
                {"body": baseline.body, "left": baseline.left_hand, "right": baseline.right_hand},
            )
            write(
                folder / "fused.json",
                {"body": fused.body, "left": fused.left_hand, "right": fused.right_hand},
            )
            layout = fused.body["metadata"]["image_observations"]["layout"]
            row = {
                "image": str(path),
                "sha256": digest,
                "body_detected": pose.world_joints is not None,
                "layout": layout,
            }
            if layout["applied"]:
                frame = build_signer_frame(pose.world_joints)
                a, b = points(fused.left_hand), points(fused.right_hand)
                old_a, old_b = points(baseline.left_hand), points(baseline.right_hand)
                observations = fused.body["metadata"]["image_observations"]["hands"]
                xy = {
                    side: np.array(
                        [[p["x_px"], p["y_px"]] for p in observations[side]["landmarks"]]
                    )
                    for side in ("left", "right")
                }
                error = (
                    (b @ frame.matrix)[:, :2]
                    - (a @ frame.matrix)[:, :2]
                    - layout["scale_m_per_px"] * (xy["right"] - xy["left"])
                )
                row["max_projection_error_m"] = float(np.abs(error).max())
                row["index_angles_before"] = [angles(old_a[5:9]), angles(old_b[5:9])]
                row["index_angles_after"] = [angles(a[5:9]), angles(b[5:9])]
                contact = layout["contact_depth_hypothesis"]
                if contact["applied"]:
                    i, j = contact["left_tip"], contact["right_tip"]
                    row["candidate_gap_before_mm"] = float(
                        np.linalg.norm(old_a[i] - old_b[j]) * 1000
                    )
                    row["candidate_gap_after_mm"] = float(np.linalg.norm(a[i] - b[j]) * 1000)
            rows.append(row)
            print(path.name, "fused" if layout["applied"] else layout["reason"], flush=True)
    write(
        args.output / "report.json",
        {
            "baseline": "independent body-wrist anchoring without image fusion",
            "limitation": (
                "No ground-truth 3D labels; consistency metrics are not accuracy measurements."
            ),
            "cases": rows,
        },
    )


if __name__ == "__main__":
    main()
