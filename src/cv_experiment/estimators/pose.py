"""MediaPipe Pose implementation of the pose estimator boundary."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter
from typing import Any

import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from .base import PoseEstimationResult

POSE_WORLD_LANDMARK_IDS = tuple(range(33))


class MediaPipePoseEstimator:
    """Expose raw MediaPipe Pose world output at the estimator boundary."""

    backend_name = "mediapipe_pose"

    def __init__(self, model_path: Path) -> None:
        if not model_path.is_file():
            raise FileNotFoundError(f"Could not find pose model: {model_path}")
        model_bytes = model_path.read_bytes()
        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_buffer=model_bytes),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=1,
            output_segmentation_masks=False,
        )
        self._detector = vision.PoseLandmarker.create_from_options(options)
        self.model_path: Path | None = model_path

    @classmethod
    def from_detector(cls, detector: Any) -> MediaPipePoseEstimator:
        """Build an estimator around an existing detector, primarily for tests."""
        estimator = cls.__new__(cls)
        estimator._detector = detector
        estimator.model_path = None
        return estimator

    def estimate(self, rgb_image: np.ndarray) -> PoseEstimationResult:
        start = perf_counter()
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_image)
        result = self._detector.detect(mp_image)
        world_results = getattr(result, "pose_world_landmarks", [])
        world_joints = _world_points(world_results[0]) if world_results else None
        elapsed = (perf_counter() - start) * 1000.0
        return PoseEstimationResult(
            world_joints=world_joints,
            estimator_metadata={
                "backend": self.backend_name,
                "model_path": self.model_path.as_posix() if self.model_path else None,
                "world_landmarks_source": "mediapipe_pose_world",
                "world_landmarks_unit": "meter",
                "landmark_ids": POSE_WORLD_LANDMARK_IDS,
            },
            inference_time_ms=elapsed,
        )

    def close(self) -> None:
        self._detector.close()

    def __enter__(self) -> MediaPipePoseEstimator:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _world_points(landmarks: Any) -> np.ndarray:
    """Return all MediaPipe world points without coordinate conversion or selection."""
    return np.asarray(
        [[point.x, point.y, point.z] for point in landmarks],
        dtype=np.float32,
    )
