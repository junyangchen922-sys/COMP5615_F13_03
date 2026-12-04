from __future__ import annotations

import sys
from pathlib import Path

import pytest

from fingerspelling_asset_generator.resources import (
    ResourceError,
    locate_resources,
)


def _resource_root(path: Path) -> Path:
    (path / "models").mkdir(parents=True)
    (path / "models" / "hand_landmarker.task").write_bytes(b"hand")
    (path / "models" / "pose_landmarker_full.task").write_bytes(b"pose")
    schema_root = path / "schemas" / "schema3.0"
    schema_root.mkdir(parents=True)
    (schema_root / "body.schema.json").write_text("{}", encoding="utf-8")
    (schema_root / "hand.schema.json").write_text("{}", encoding="utf-8")
    return path


def test_explicit_bundle_root_locates_all_resources(tmp_path: Path) -> None:
    root = _resource_root(tmp_path / "资源 bundle")

    resources = locate_resources(root)

    assert resources.bundle_root == root
    assert resources.hand_model == root / "models" / "hand_landmarker.task"
    assert resources.pose_model == root / "models" / "pose_landmarker_full.task"
    assert resources.schema_root == root / "schemas" / "schema3.0"


def test_frozen_bundle_uses_meipass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _resource_root(tmp_path / "frozen bundle")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(root), raising=False)

    resources = locate_resources()

    assert resources.bundle_root == root


def test_missing_resource_names_logical_asset(tmp_path: Path) -> None:
    root = _resource_root(tmp_path)
    (root / "models" / "pose_landmarker_full.task").unlink()

    with pytest.raises(ResourceError) as caught:
        locate_resources(root)

    assert caught.value.logical_name == "Pose Landmarker model"
    assert caught.value.path == root / "models" / "pose_landmarker_full.task"
    assert "Pose Landmarker model" in str(caught.value)


def test_resource_error_allows_python_to_attach_traceback(tmp_path: Path) -> None:
    error = ResourceError("test asset", tmp_path / "missing")

    error.__traceback__ = None

    assert error.__traceback__ is None


def test_installed_source_package_locates_checkout_without_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    resources = locate_resources()

    assert resources.bundle_root == Path(__file__).resolve().parents[2]
    assert resources.hand_model.stat().st_size == 7_819_105
    assert resources.pose_model.stat().st_size == 9_398_198
