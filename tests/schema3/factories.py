"""Deterministic Schema 3.0 document factories shared by validation tests."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from cv_experiment.estimators.base import (
    EstimationResult,
    HandEstimate,
    PoseEstimationResult,
)
from cv_experiment.schema3 import (
    BODY_ID_TO_FIELD,
    SIGNER_WORLD_V1,
    Handedness,
    default_body,
    default_hand,
)
from cv_experiment.schema3.templates import DEFAULT_POSE


def _detected_hand(side: Handedness) -> HandEstimate:
    metric_points = np.asarray(DEFAULT_POSE, dtype=np.float32) * 0.08
    if side is Handedness.RIGHT:
        metric_points[:, 0] *= -1.0
    return HandEstimate(
        image_joints=metric_points.copy(),
        spatial_joints=metric_points.copy(),
        metric_reference_joints=metric_points.copy(),
        handedness=side.value.title(),
        handedness_score=0.99,
        spatial_metadata={
            "source": "mediapipe",
            "unit": "meter",
            "equivalent_to_mediapipe_world": True,
        },
    )


def hand_result(*sides: Handedness) -> EstimationResult:
    return EstimationResult(
        hands=[_detected_hand(side) for side in sides],
        estimator_metadata={"backend": "mediapipe"},
        inference_time_ms=0.0,
    )


def two_hands() -> EstimationResult:
    return hand_result(Handedness.LEFT, Handedness.RIGHT)


def left_hand_only() -> EstimationResult:
    return hand_result(Handedness.LEFT)


def right_hand_only() -> EstimationResult:
    return hand_result(Handedness.RIGHT)


def no_hands() -> EstimationResult:
    return hand_result()


def detected_pose() -> PoseEstimationResult:
    world_joints = np.zeros((33, 3), dtype=np.float32)
    body = default_body()
    for landmark_id, field in BODY_ID_TO_FIELD.items():
        point = getattr(body, field)
        world_joints[landmark_id] = (point.x, point.y, point.z)
    return PoseEstimationResult(
        world_joints=world_joints,
        estimator_metadata={"backend": "mediapipe_pose"},
        inference_time_ms=0.0,
    )


def no_pose() -> PoseEstimationResult:
    return PoseEstimationResult(
        world_joints=None,
        estimator_metadata={"backend": "mediapipe_pose"},
        inference_time_ms=0.0,
    )


def make_body_document(
    *,
    status: str = "detected",
    left_file: str = "left_hand.json",
    right_file: str = "right_hand.json",
) -> dict[str, object]:
    body = default_body()
    landmarks = [
        {"id": landmark_id, **asdict(getattr(body, name))}
        for landmark_id, name in BODY_ID_TO_FIELD.items()
    ]
    return {
        "schema_version": "3.0",
        "type": "sign_pose",
        "sign_language": "ASL",
        "symbol": "A",
        "coordinate_system": asdict(SIGNER_WORLD_V1),
        "hands": {"left": {"file": left_file}, "right": {"file": right_file}},
        "body": {"data_status": status, "landmarks": landmarks},
    }


def make_hand_document(side: str, *, status: str = "detected") -> dict[str, object]:
    body = default_body()
    handedness = Handedness(side)
    wrist = body.left_wrist if handedness is Handedness.LEFT else body.right_wrist
    hand = default_hand(handedness, wrist)
    return {
        "schema_version": "3.0",
        "type": "mediapipe_hand",
        "handedness": handedness.value,
        "data_status": status,
        "coordinate_system": asdict(SIGNER_WORLD_V1),
        "landmarks": [
            {"id": index, **asdict(point)} for index, point in enumerate(hand.landmarks)
        ],
    }


def write_sample(
    root: Path,
    body: dict[str, object],
    left: dict[str, object],
    right: dict[str, object],
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, document in (
        ("left_hand.json", left),
        ("right_hand.json", right),
        ("body.json", body),
    ):
        (root / name).write_text(
            json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
    return root / "body.json"


def write_valid_sample(root: Path) -> Path:
    """Write a complete valid sample and return its body document path."""
    return write_sample(
        root,
        make_body_document(),
        make_hand_document("left"),
        make_hand_document("right"),
    )


def write_valid_hand(path: Path, side: str) -> Path:
    """Write one valid Hand document at ``path``."""
    path.write_text(
        json.dumps(make_hand_document(side), ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    return path


def rewrite_left_reference(body_path: Path, reference: str) -> None:
    """Replace the left Hand file reference in an existing Body document."""
    document = json.loads(body_path.read_text(encoding="utf-8"))
    document["hands"]["left"]["file"] = reference
    body_path.write_text(
        json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )


def create_file_symlink_or_skip(link: Path, target: Path) -> None:
    """Create a file symlink, skipping when Windows does not permit it."""
    try:
        link.symlink_to(target)
    except OSError as error:
        if os.name == "nt" and (error.winerror == 1314 or error.errno == 1314):
            pytest.skip(f"file symlinks are unavailable: {error}")
        raise


def create_directory_junction(link: Path, target: Path) -> None:
    """Create a Windows directory junction at ``link`` targeting ``target``."""
    if os.name != "nt":
        raise OSError("directory junctions are only supported on Windows")
    command = (
        "$ErrorActionPreference = 'Stop'; "
        f"New-Item -ItemType Junction -Path {_powershell_literal(str(link))} "
        f"-Target {_powershell_literal(str(target))} | Out-Null"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise OSError(f"could not create directory junction: {result.stderr.strip()}")


def _powershell_literal(value: str) -> str:
    return f"'{value.replace(chr(39), chr(39) * 2)}'"
