"""Assembly of validated Schema 3.0 documents into public skeletons."""

from __future__ import annotations

from pathlib import Path

import pytest

from cv_experiment.schema3 import (
    DataStatus,
    Handedness,
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    assemble_sign_skeleton,
    load_sign_skeleton,
    validate_raw_sample,
)
from cv_experiment.schema3.loader import load_raw_sample
from cv_experiment.schema3.models import RawSchema3Sample, Schema3Documents, ValidatedSchema3Sample

from .factories import make_body_document, make_hand_document, write_sample


def test_valid_fixture_assembles_exact_named_skeleton() -> None:
    """Skipping any pipeline phase would fail to return the public 50-point model."""
    valid_asl_a = Path("schemas/schema3.0/fixtures/valid/ASL_A/body.json")

    skeleton = load_sign_skeleton(valid_asl_a)

    assert skeleton.schema_version == "3.0"
    assert (skeleton.sign_language, skeleton.symbol) == ("ASL", "A")
    assert skeleton.body.left_wrist == skeleton.left_hand.landmarks[0]
    assert skeleton.body.right_wrist == skeleton.right_hand.landmarks[0]
    assert len(skeleton.all_points()) == 50


def test_assembler_maps_body_ids_and_sorts_hand_ids(tmp_path: Path) -> None:
    """Raw array order must not leak into named body fields or Hand landmark tuples."""
    body = make_body_document(status="default")
    left = make_hand_document("left", status="default")
    right = make_hand_document("right")
    body_landmarks = body["body"]["landmarks"]  # type: ignore[index]
    left_landmarks = left["landmarks"]  # type: ignore[index]
    body["body"]["landmarks"] = list(reversed(body_landmarks))  # type: ignore[index]
    left["landmarks"] = list(reversed(left_landmarks))  # type: ignore[index]

    validated = validate_raw_sample(
        load_raw_sample(write_sample(tmp_path, body, left, right))
    )
    skeleton = assemble_sign_skeleton(validated)

    assert skeleton.body.data_status is DataStatus.DEFAULT
    assert skeleton.left_hand.data_status is DataStatus.DEFAULT
    assert skeleton.left_hand.handedness is Handedness.LEFT
    assert skeleton.right_hand.handedness is Handedness.RIGHT
    assert skeleton.body.left_shoulder.x == -0.2
    assert skeleton.body.right_hip.y == 0.0
    assert skeleton.left_hand.landmarks[1].x == -0.2224
    assert skeleton.left_hand.landmarks[20].x == -0.2984


def test_assembler_requires_validated_marker() -> None:
    """Accepting loader output directly would bypass the validator's semantic guarantees."""
    raw_sample = RawSchema3Sample(
        sample_directory=Path("sample"),
        documents=Schema3Documents(body={}, left_hand={}, right_hand={}),
    )
    with pytest.raises(TypeError):
        assemble_sign_skeleton(raw_sample)  # pyright: ignore[reportArgumentType]


def test_assembler_wraps_unexpected_construction_errors() -> None:
    """A corrupt validated marker must become an assemble-phase error, never a partial model."""
    sample = ValidatedSchema3Sample(
        sample_directory=Path("sample"),
        documents=Schema3Documents(body={}, left_hand={}, right_hand={}),
    )

    with pytest.raises(Schema3Error) as caught:
        assemble_sign_skeleton(sample)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.ASSEMBLY_ERROR,
        Schema3Phase.ASSEMBLE,
    )
