from __future__ import annotations

from pathlib import Path

import pytest
from mediapipe.tasks.python.vision.hand_landmarker import HandLandmarkerOptions

import cv_experiment.estimators.mediapipe as hand_module
from cv_experiment.estimators.mediapipe import MediaPipeEstimator


class FakeHandDetector:
    def close(self) -> None:
        pass


def test_hand_model_is_loaded_as_bytes_for_unicode_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_path = tmp_path / "模型 文件" / "手.task"
    model_path.parent.mkdir()
    model_path.write_bytes(b"hand model bytes")
    captured: list[HandLandmarkerOptions] = []

    def create_from_options(options: HandLandmarkerOptions) -> FakeHandDetector:
        captured.append(options)
        return FakeHandDetector()

    monkeypatch.setattr(
        hand_module.vision.HandLandmarker,
        "create_from_options",
        create_from_options,
    )

    estimator = MediaPipeEstimator(model_path)
    estimator.close()

    assert len(captured) == 1
    options = captured[0]
    assert isinstance(options, hand_module.vision.HandLandmarkerOptions)
    assert options.base_options.model_asset_buffer == b"hand model bytes"
    assert options.base_options.model_asset_path is None


def test_missing_hand_model_is_configuration_failure(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Could not find model"):
        MediaPipeEstimator(tmp_path / "missing.task")
