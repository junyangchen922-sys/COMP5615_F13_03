from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from cv_experiment.schema3 import (
    SIGNER_WORLD_V1,
    BodySkeleton,
    DataStatus,
    Handedness,
    HandSkeleton,
    Schema3Error,
    Schema3ErrorCode,
    SignSkeleton,
    Vec3,
    load_sign_skeleton,
)
from cv_experiment.schema3.residue import is_writer_residue_directory_name
from cv_experiment.training import load_dataset, skeleton_features

FIXTURE = Path("schemas/schema3.0/fixtures/valid/ASL_A")


def _numbered_skeleton() -> SignSkeleton:
    points = tuple(
        Vec3(float(index), float(index + 1), float(index + 2))
        for index in range(50)
    )
    body = BodySkeleton(DataStatus.DETECTED, *points[:8])
    left = HandSkeleton(Handedness.LEFT, DataStatus.DETECTED, points[8:29])
    right = HandSkeleton(Handedness.RIGHT, DataStatus.DEFAULT, points[29:])
    return SignSkeleton(
        schema_version="3.0",
        sign_language="ASL",
        symbol="ordered",
        coordinate_system=SIGNER_WORLD_V1,
        body=body,
        left_hand=left,
        right_hand=right,
    )


def test_features_flatten_exactly_50_xyz_points() -> None:
    skeleton = load_sign_skeleton(FIXTURE / "body.json")

    features = skeleton_features(skeleton)

    assert features.shape == (150,)
    assert np.isfinite(features).all()


def test_features_preserve_body_left_right_and_xyz_order() -> None:
    skeleton = _numbered_skeleton()

    features = skeleton_features(skeleton)

    expected = np.asarray(
        [float(point_index + axis) for point_index in range(50) for axis in range(3)],
        dtype=np.float32,
    )
    np.testing.assert_array_equal(features, expected)
    np.testing.assert_array_equal(features[:6], [0.0, 1.0, 2.0, 1.0, 2.0, 3.0])
    np.testing.assert_array_equal(features[24:30], [8.0, 9.0, 10.0, 9.0, 10.0, 11.0])
    np.testing.assert_array_equal(features[87:93], [29.0, 30.0, 31.0, 30.0, 31.0, 32.0])


def test_features_preserve_large_finite_schema_coordinates(tmp_path: Path) -> None:
    sample_dir = tmp_path / "large-coordinate"
    shutil.copytree(FIXTURE, sample_dir)
    body_path = sample_dir / "body.json"
    body_document = json.loads(body_path.read_text(encoding="utf-8"))
    body_document["body"]["landmarks"][0]["x"] = 1e39
    body_path.write_text(json.dumps(body_document), encoding="utf-8")
    skeleton = load_sign_skeleton(body_path)

    features = skeleton_features(skeleton)

    assert features.dtype == np.float64
    assert np.isfinite(features).all()
    assert features[0] == 1e39


def test_features_reject_non_finite_domain_model_coordinates() -> None:
    skeleton = _numbered_skeleton()
    invalid_body = replace(
        skeleton.body,
        left_shoulder=Vec3(float("inf"), 1.0, 2.0),
    )
    invalid_skeleton = replace(skeleton, body=invalid_body)

    with pytest.raises(ValueError, match="finite float64"):
        skeleton_features(invalid_skeleton)


def test_dataset_discovers_body_entries_not_hand_files(tmp_path: Path) -> None:
    shutil.copytree(FIXTURE, tmp_path / "ASL_A")

    features, labels, groups, counts = load_dataset(tmp_path)

    assert features.shape == (1, 150)
    assert labels.tolist() == ["A"]
    assert groups.tolist() == ["A/ASL_A"]
    assert counts == {"A": 1}


def test_dataset_ignores_valid_writer_residue_sample_trees(tmp_path: Path) -> None:
    shutil.copytree(FIXTURE, tmp_path / "ASL_A")
    token = "0123456789ab4def8123456789abcdef"
    for residue_name in (
        f".ASL_A.backup-{token}",
        f".ASL_A.staging-{token}",
        f".ASL_A.failed-new-{token}",
    ):
        shutil.copytree(FIXTURE, tmp_path / "writer-residue" / residue_name)

    features, labels, groups, counts = load_dataset(tmp_path)

    assert features.shape == (1, 150)
    assert labels.tolist() == ["A"]
    assert groups.tolist() == ["A/ASL_A"]
    assert counts == {"A": 1}


@pytest.mark.parametrize(
    "lookalike_name",
    [
        ".archive.backup-old",
        ".sample.backup-0123456789abcdef0123456789abcde",
        ".sample.backup-0123456789abcdef0123456789abcdef0",
        ".sample.backup-0123456789ABCDEF0123456789ABCDEF",
        ".sample.backup-0123456789abcdef0123456789abcdeg",
    ],
)
def test_dataset_discovers_writer_residue_lookalikes(
    tmp_path: Path,
    lookalike_name: str,
) -> None:
    shutil.copytree(FIXTURE, tmp_path / lookalike_name)

    features, labels, _, counts = load_dataset(tmp_path)

    assert features.shape == (1, 150)
    assert labels.tolist() == ["A"]
    assert counts == {"A": 1}


@pytest.mark.parametrize(
    "lookalike_name",
    [
        ".backup-0123456789abcdef0123456789abcdef",
        ".sample/name.backup-0123456789abcdef0123456789abcdef",
        ".sample\\name.backup-0123456789abcdef0123456789abcdef",
    ],
)
def test_writer_residue_name_rejects_empty_sample_or_path_separators(
    lookalike_name: str,
) -> None:
    assert not is_writer_residue_directory_name(lookalike_name)


def test_dataset_uses_body_symbol_instead_of_directory_name(tmp_path: Path) -> None:
    sample_dir = tmp_path / "wrong-directory-name"
    shutil.copytree(FIXTURE, sample_dir)
    body_path = sample_dir / "body.json"
    body_document = json.loads(body_path.read_text(encoding="utf-8"))
    body_document["sign_language"] = "BSL"
    body_document["symbol"] = "Z"
    body_path.write_text(json.dumps(body_document), encoding="utf-8")

    _, labels, groups, counts = load_dataset(tmp_path)

    skeleton = load_sign_skeleton(body_path)
    assert (skeleton.sign_language, skeleton.symbol) == ("BSL", "Z")
    assert labels.tolist() == ["Z"]
    assert groups.tolist() == ["Z/wrong-directory-name"]
    assert counts == {"Z": 1}


def test_dataset_propagates_invalid_sample_error(tmp_path: Path) -> None:
    sample_dir = tmp_path / "broken"
    shutil.copytree(FIXTURE, sample_dir)
    (sample_dir / "left_hand.json").unlink()

    with pytest.raises(Schema3Error) as caught:
        load_dataset(tmp_path)

    assert caught.value.code is Schema3ErrorCode.MISSING_HAND_FILE


def test_dataset_rejects_directory_without_body_entries(tmp_path: Path) -> None:
    shutil.copy(FIXTURE / "left_hand.json", tmp_path / "left_hand.json")

    with pytest.raises(ValueError, match="No usable skeleton JSON"):
        load_dataset(tmp_path)
