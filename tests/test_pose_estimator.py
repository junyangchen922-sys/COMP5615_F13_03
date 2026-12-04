from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from mediapipe.tasks.python.vision.pose_landmarker import PoseLandmarkerOptions

import cv_experiment.estimators.pose as pose_module
from cv_experiment.estimators.pose import MediaPipePoseEstimator

POSE_WORLD_LANDMARK_IDS = tuple(range(33))


class FakePoseDetector:
    def __init__(self, pose_world_landmarks: list[list[SimpleNamespace]]) -> None:
        self._result = SimpleNamespace(pose_world_landmarks=pose_world_landmarks)
        self.closed = False

    def detect(self, _: object) -> SimpleNamespace:
        return self._result

    def close(self) -> None:
        self.closed = True


class FailingPoseDetector:
    def detect(self, _: object) -> SimpleNamespace:
        raise RuntimeError("detector unavailable")

    def close(self) -> None:
        pass


@pytest.fixture
def fake_pose_result() -> SimpleNamespace:
    landmarks = [
        SimpleNamespace(x=float(index), y=float(index) + 0.25, z=float(index) - 0.5)
        for index in range(33)
    ]
    detector = FakePoseDetector([landmarks])
    return SimpleNamespace(detector=detector)


@pytest.fixture
def fake_empty_pose_result() -> SimpleNamespace:
    detector = FakePoseDetector([])
    return SimpleNamespace(detector=detector)


def test_pose_result_preserves_all_33_world_points(
    fake_pose_result: SimpleNamespace,
) -> None:
    estimator = MediaPipePoseEstimator.from_detector(fake_pose_result.detector)

    result = estimator.estimate(np.zeros((16, 16, 3), dtype=np.uint8))

    assert result.world_joints is not None
    assert result.world_joints.shape == (33, 3)
    assert result.world_joints.dtype == np.float32
    np.testing.assert_array_equal(
        result.world_joints,
        np.asarray(
            [[index, index + 0.25, index - 0.5] for index in POSE_WORLD_LANDMARK_IDS],
            dtype=np.float32,
        ),
    )
    assert result.estimator_metadata["landmark_ids"] == POSE_WORLD_LANDMARK_IDS
    assert result.estimator_metadata["world_landmarks_unit"] == "meter"


def test_missing_pose_returns_none_not_a_template(
    fake_empty_pose_result: SimpleNamespace,
) -> None:
    estimator = MediaPipePoseEstimator.from_detector(fake_empty_pose_result.detector)

    result = estimator.estimate(np.zeros((16, 16, 3), dtype=np.uint8))

    assert result.world_joints is None


def test_detector_failure_propagates_not_as_missing_pose() -> None:
    estimator = MediaPipePoseEstimator.from_detector(FailingPoseDetector())

    with pytest.raises(RuntimeError, match="detector unavailable"):
        estimator.estimate(np.zeros((16, 16, 3), dtype=np.uint8))


def test_context_manager_closes_detector(fake_empty_pose_result: SimpleNamespace) -> None:
    with MediaPipePoseEstimator.from_detector(fake_empty_pose_result.detector):
        pass

    assert fake_empty_pose_result.detector.closed


def test_missing_model_is_configuration_failure(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Could not find pose model"):
        MediaPipePoseEstimator(tmp_path / "missing.task")


def test_pose_model_is_loaded_as_bytes_for_unicode_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_path = tmp_path / "模型 文件" / "姿态.task"
    model_path.parent.mkdir()
    model_path.write_bytes(b"pose model bytes")
    captured: list[PoseLandmarkerOptions] = []

    def create_from_options(options: PoseLandmarkerOptions) -> FakePoseDetector:
        captured.append(options)
        return FakePoseDetector([])

    monkeypatch.setattr(
        pose_module.vision.PoseLandmarker,
        "create_from_options",
        create_from_options,
    )

    estimator = MediaPipePoseEstimator(model_path)
    estimator.close()

    assert len(captured) == 1
    options = captured[0]
    assert isinstance(options, pose_module.vision.PoseLandmarkerOptions)
    assert options.base_options.model_asset_buffer == b"pose model bytes"
    assert options.base_options.model_asset_path is None
