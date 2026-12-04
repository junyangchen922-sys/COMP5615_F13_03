"""Draft 2020-12 contract checks for the serialized Schema 3.0 documents."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from cv_experiment.schema3 import (
    BODY_LANDMARK_IDS,
    HAND_LANDMARK_IDS,
    SIGNER_WORLD_V1,
)

from .factories import make_body_document, make_hand_document

SCHEMA_ROOT = Path(__file__).parents[2] / "schemas" / "schema3.0"
FIXTURE_ROOT = SCHEMA_ROOT / "fixtures"
FIXTURE_FILENAMES = ("body.json", "left_hand.json", "right_hand.json")
INVALID_FIXTURE_NAMES = (
    "invalid_missing_left_hand",
    "invalid_missing_landmark",
    "invalid_wrong_schema_version",
    "invalid_wrong_handedness",
    "invalid_coordinate_system",
    "invalid_broken_reference",
)


def schema_validators() -> tuple[Draft202012Validator, Draft202012Validator]:
    """Load the committed schemas exactly as downstream consumers will."""
    body_schema = json.loads((SCHEMA_ROOT / "body.schema.json").read_text(encoding="utf-8"))
    hand_schema = json.loads((SCHEMA_ROOT / "hand.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(body_schema), Draft202012Validator(hand_schema)


def read_fixture(name: str, filename: str) -> dict[str, object]:
    return json.loads((FIXTURE_ROOT / name / filename).read_text(encoding="utf-8"))


def read_fixture_set(name: str) -> dict[str, dict[str, object]]:
    """Read only fixture JSON contents, intentionally discarding directory context."""
    return {
        filename: read_fixture(name, filename)
        for filename in FIXTURE_FILENAMES
        if (FIXTURE_ROOT / name / filename).is_file()
    }


def expected_invalid_fixture_set(name: str) -> dict[str, dict[str, object]]:
    """Derive each named invalid sample from the valid sample's complete documents."""
    documents = deepcopy(read_fixture_set("valid/ASL_A"))
    body = cast(dict[str, Any], documents["body.json"])
    left = cast(dict[str, Any], documents["left_hand.json"])

    if name == "invalid_missing_left_hand":
        del documents["left_hand.json"]
    elif name == "invalid_missing_landmark":
        body["body"]["landmarks"].pop(0)
    elif name == "invalid_wrong_schema_version":
        body["schema_version"] = "2.0"
    elif name == "invalid_wrong_handedness":
        left["handedness"] = "right"
    elif name == "invalid_coordinate_system":
        left["coordinate_system"]["units"] = "millimeter"
    elif name == "invalid_broken_reference":
        body["hands"]["left"]["file"] = "missing_left_hand.json"
    else:
        raise AssertionError(f"Unexpected invalid fixture name: {name}")

    return documents


def validation_errors(
    validator: Draft202012Validator, document: dict[str, object]
) -> list[ValidationError]:
    """Narrow the mandated factory document type at the JSON Schema boundary."""
    return list(validator.iter_errors(cast(Any, document)))


def test_valid_fixture_passes_both_draft_2020_12_schemas() -> None:
    """A valid three-file sample must remain consumable by both schemas."""
    body_validator, hand_validator = schema_validators()
    body = read_fixture("valid/ASL_A", "body.json")
    left = read_fixture("valid/ASL_A", "left_hand.json")
    right = read_fixture("valid/ASL_A", "right_hand.json")

    assert validation_errors(body_validator, body) == []
    assert validation_errors(hand_validator, left) == []
    assert validation_errors(hand_validator, right) == []


def test_unknown_top_level_field_is_rejected() -> None:
    """A misspelled core property must not silently extend the contract."""
    body = make_body_document()
    body["schema_verison"] = "3.0"

    errors = validation_errors(schema_validators()[0], body)

    assert any(error.validator == "additionalProperties" for error in errors)


def test_python_domain_templates_serialize_to_the_schema_contract() -> None:
    """Schema drift from frozen Python defaults must reject the generated documents."""
    body_validator, hand_validator = schema_validators()
    body = make_body_document(status="default")
    left = make_hand_document("left", status="default")
    right = make_hand_document("right", status="default")

    assert body["coordinate_system"] == asdict(SIGNER_WORLD_V1)
    assert [landmark["id"] for landmark in body["body"]["landmarks"]] == list(  # type: ignore[index]
        BODY_LANDMARK_IDS
    )
    assert [landmark["id"] for landmark in left["landmarks"]] == list(HAND_LANDMARK_IDS)  # type: ignore[index]
    assert left["handedness"] == "left"
    assert right["handedness"] == "right"
    assert validation_errors(body_validator, body) == []
    assert validation_errors(hand_validator, left) == []
    assert validation_errors(hand_validator, right) == []


@pytest.mark.parametrize("fixture_name", INVALID_FIXTURE_NAMES)
def test_each_invalid_fixture_set_has_exactly_its_named_delta(fixture_name: str) -> None:
    """A second defect in any committed invalid sample must fail its isolation check."""
    assert read_fixture_set(fixture_name) == expected_invalid_fixture_set(fixture_name)


def test_invalid_fixture_schema_classifications_are_explicit() -> None:
    """Schema defects and later semantic defects must remain deliberately distinguishable."""
    body_validator, hand_validator = schema_validators()
    wrong_version = read_fixture_set("invalid_wrong_schema_version")
    version_errors = validation_errors(body_validator, wrong_version["body.json"])

    assert any(
        error.validator == "const" and list(error.absolute_path) == ["schema_version"]
        for error in version_errors
    )
    assert validation_errors(hand_validator, wrong_version["left_hand.json"]) == []
    assert validation_errors(hand_validator, wrong_version["right_hand.json"]) == []

    assert validation_errors(
        body_validator, read_fixture("invalid_missing_landmark", "body.json")
    ) == []
    assert validation_errors(
        hand_validator, read_fixture("invalid_wrong_handedness", "left_hand.json")
    ) == []
    assert validation_errors(
        body_validator, read_fixture("invalid_missing_left_hand", "body.json")
    ) == []
    assert validation_errors(
        body_validator, read_fixture("invalid_broken_reference", "body.json")
    ) == []

    coordinate_errors = validation_errors(
        hand_validator, read_fixture("invalid_coordinate_system", "left_hand.json")
    )
    assert any(
        error.validator == "const" and list(error.absolute_path) == ["coordinate_system", "units"]
        for error in coordinate_errors
    )
