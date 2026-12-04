"""Freeze original detector observations; HaMeR is read from M01-AH, never called."""

import argparse
import json
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from core import ROOT, dump, sha
from mediapipe.tasks.python import BaseOptions, vision
from scipy.optimize import linear_sum_assignment


def make_observation(xyz, width, height, side):
    raw = np.asarray(xyz, float)
    xy = raw[:, :2] * [width, height]
    canon = xy.copy()
    if side == "left":
        canon[:, 0] = width - 1 - canon[:, 0]
    seed = np.c_[canon / width, raw[:, 2] - raw[0, 2]]
    return {
        "raw_normalized_landmarks": raw.tolist(),
        "xy_original_pixels": xy.tolist(),
        "xy_canonical_pixels": canon.tolist(),
        "seed_xyz_width_units": seed.tolist(),
        "width": width,
        "height": height,
        "side": side,
        "manual_weights": [1.0] * 21,
        "point_confidences": None,
        "occlusion": ["unknown"] * 21,
        "source": "raw MediaPipe, no user edits",
        "z_policy": "initialization-only weak direction cue; no metric depth residual",
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ah-run", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    ah = Path(a.ah_run)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    options = vision.HandLandmarkerOptions(
        base_options=BaseOptions(
            model_asset_buffer=(ROOT / "models/hand_landmarker.task").read_bytes()
        ),
        running_mode=vision.RunningMode.IMAGE,
        num_hands=2,
        min_hand_detection_confidence=0.3,
    )
    rows = json.loads((ah / "results.json").read_text())
    result = []
    with vision.HandLandmarker.create_from_options(options) as detector:
        for case in sorted(set(r["case"] for r in rows)):
            source = ah / case / "photo.png"
            rgb = cv2.cvtColor(
                cv2.imdecode(np.fromfile(source, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB
            )
            h, w = rgb.shape[:2]
            start = time.perf_counter()
            det = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
            seconds = time.perf_counter() - start
            detections = []
            for i, lm in enumerate(det.hand_landmarks):
                xyz = np.array([[v.x, v.y, v.z] for v in lm])
                side = det.handedness[i][0].category_name.lower()
                box = np.r_[
                    np.clip(xyz[:, :2], 0, 1).min(0) * [w, h],
                    np.clip(xyz[:, :2], 0, 1).max(0) * [w, h],
                ]
                detections.append((xyz, side, box, float(det.handedness[i][0].score)))
            targets = [r for r in rows if r["case"] == case and r["status"] == "inferred_verified"]
            costs = np.zeros((len(targets), len(detections)))
            for i, row in enumerate(targets):
                meta = json.loads((ah / row["folder"] / "parameters.json").read_text())
                for j, (_, side, box, _) in enumerate(detections):
                    costs[i, j] = np.linalg.norm(box - meta["bbox"]) + (
                        10000 if side != row["side"] else 0
                    )
            pairs = list(zip(*linear_sum_assignment(costs), strict=True))
            if len(pairs) != len(targets):
                raise ValueError("Missing detected hand; do not substitute identity")
            for i, j in pairs:
                if costs[i, j] > 2:
                    raise ValueError("Detection no longer matches M01-AH box within 2 pixels")
                row = targets[i]
                xyz, side, box, score = detections[j]
                dest = out / row["folder"]
                dest.mkdir(parents=True)
                obs = make_observation(xyz, w, h, side)
                obs.update(
                    handedness_score=score,
                    detector_score_use="identity only, not per-point weights",
                    ah_source=str((ah / row["folder"]).resolve()),
                    source_photo=str(source.resolve()),
                    source_photo_sha256=sha(source),
                    original_input=json.loads((ah / case / "input.json").read_text()),
                    matching_bbox_l2_pixels=float(costs[i, j]),
                    detection_seconds_shared_per_photo=seconds,
                )
                dump(dest / "observation.json", obs)
                result.append(
                    {"folder": Path(row["folder"]).as_posix(), "case": case, "side": side}
                )
    dump(out / "index.json", result)
    dump(
        out / "detector.json",
        {
            "file": str(ROOT / "models/hand_landmarker.task"),
            "sha256": sha(ROOT / "models/hand_landmarker.task"),
            "point_source": (
                "raw MediaPipe normalised image landmarks; not world_landmarks or edited JSON"
            ),
            "source_document": (
                "https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python"
            ),
            "keypoint_confidence_available": False,
        },
    )
    print(result)


if __name__ == "__main__":
    main()
