"""Deterministic domain validation for loaded Schema 3.0 samples."""

from __future__ import annotations

import math
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Any, cast

import pytest

from cv_experiment.schema3 import (
    BODY_CONNECTIONS,
    GEOMETRY_EPSILON_M,
    HAND_CONNECTIONS,
    WRIST_ALIGNMENT_TOLERANCE_M,
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    ValidatedSchema3Sample,
    validate_raw_sample,
)
from cv_experiment.schema3.loader import load_raw_sample
from cv_experiment.schema3.models import RawSchema3Sample

from .factories import make_body_document, make_hand_document, write_sample

Mutation = Callable[[Path], RawSchema3Sample]


def _documents() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    return (
        cast(dict[str, Any], make_body_document()),
        cast(dict[str, Any], make_hand_document("left")),
        cast(dict[str, Any], make_hand_document("right")),
    )


def _load_documents(
    tmp_path: Path,
    body: dict[str, Any],
    left: dict[str, Any],
    right: dict[str, Any],
) -> RawSchema3Sample:
    return load_raw_sample(write_sample(tmp_path, body, left, right))


def _valid_raw(tmp_path: Path) -> RawSchema3Sample:
    return _load_documents(tmp_path, *_documents())


def _assert_error(raw: RawSchema3Sample, expected: Schema3ErrorCode) -> Schema3Error:
    with pytest.raises(Schema3Error) as caught:
        validate_raw_sample(raw)
    assert (caught.value.code, caught.value.phase) == (expected, Schema3Phase.VALIDATE)
    return caught.value


def set_version_2(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    body["schema_version"] = "2.0"
    return _load_documents(tmp_path, body, left, right)


def remove_body_landmark_11(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    body["body"]["landmarks"].pop(0)
    return _load_documents(tmp_path, body, left, right)


def set_hand_count_20(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    left["landmarks"].pop()
    return _load_documents(tmp_path, body, left, right)


def duplicate_hand_id_5(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    left["landmarks"][6]["id"] = 5
    return _load_documents(tmp_path, body, left, right)


def replace_hand_id_5_with_25(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    left["landmarks"][5]["id"] = 25
    return _load_documents(tmp_path, body, left, right)


def set_coordinate_true(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    left["landmarks"][7]["x"] = True
    return _load_documents(tmp_path, body, left, right)


def set_units_centimeter(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    left["coordinate_system"]["units"] = "centimeter"
    return _load_documents(tmp_path, body, left, right)


def collapse_left_hand(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    wrist = deepcopy(left["landmarks"][0])
    for index, landmark in enumerate(left["landmarks"]):
        landmark.update({"x": wrist["x"], "y": wrist["y"], "z": wrist["z"]})
        landmark["id"] = index
    return _load_documents(tmp_path, body, left, right)


def move_left_wrist_by_0_031(tmp_path: Path) -> RawSchema3Sample:
    body, left, right = _documents()
    left["landmarks"][0]["x"] += WRIST_ALIGNMENT_TOLERANCE_M + 0.001
    return _load_documents(tmp_path, body, left, right)


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        (set_version_2, Schema3ErrorCode.UNSUPPORTED_SCHEMA_VERSION),
        (remove_body_landmark_11, Schema3ErrorCode.MISSING_BODY_LANDMARK),
        (set_hand_count_20, Schema3ErrorCode.INVALID_LANDMARK_COUNT),
        (duplicate_hand_id_5, Schema3ErrorCode.DUPLICATE_LANDMARK_ID),
        (replace_hand_id_5_with_25, Schema3ErrorCode.INVALID_LANDMARK_ID),
        (set_coordinate_true, Schema3ErrorCode.INVALID_COORDINATE),
        (set_units_centimeter, Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH),
        (collapse_left_hand, Schema3ErrorCode.DEGENERATE_GEOMETRY),
        (move_left_wrist_by_0_031, Schema3ErrorCode.WRIST_ALIGNMENT_ERROR),
    ],
)
def test_validator_returns_stable_first_error(
    mutation: Mutation, expected: Schema3ErrorCode, tmp_path: Path
) -> None:
    _assert_error(mutation(tmp_path), expected)


@pytest.mark.parametrize("version", [None, 3.0, "3.1"])
def test_missing_or_nonexact_versions_are_unsupported(tmp_path: Path, version: object) -> None:
    body, left, right = _documents()
    if version is None:
        del right["schema_version"]
    else:
        right["schema_version"] = version

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.UNSUPPORTED_SCHEMA_VERSION,
    )

    assert error.file == str(tmp_path.resolve() / "right_hand.json")
    assert error.field_path == "schema_version"


@pytest.mark.parametrize(
    ("document_name", "mutation", "expected"),
    [
        (
            "body",
            lambda document: document.update({"unknown": 1}),
            Schema3ErrorCode.INVALID_BODY_SCHEMA,
        ),
        (
            "left",
            lambda document: document.update({"unknown": 1}),
            Schema3ErrorCode.INVALID_HAND_SCHEMA,
        ),
        (
            "body",
            lambda document: document.update({"type": "other"}),
            Schema3ErrorCode.INVALID_BODY_SCHEMA,
        ),
        (
            "right",
            lambda document: document.update({"type": "other"}),
            Schema3ErrorCode.INVALID_HAND_SCHEMA,
        ),
    ],
)
def test_structural_and_type_defects_have_file_specific_codes(
    tmp_path: Path,
    document_name: str,
    mutation: Callable[[dict[str, Any]], None],
    expected: Schema3ErrorCode,
) -> None:
    body, left, right = _documents()
    documents = {"body": body, "left": left, "right": right}
    mutation(documents[document_name])

    error = _assert_error(_load_documents(tmp_path, body, left, right), expected)

    expected_name = "body.json" if document_name == "body" else f"{document_name}_hand.json"
    assert error.file == str(tmp_path.resolve() / expected_name)


@pytest.mark.parametrize(
    ("case", "expected_code", "expected_path"),
    [
        ("top_missing", Schema3ErrorCode.INVALID_BODY_SCHEMA, "symbol"),
        ("top_unknown", Schema3ErrorCode.INVALID_HAND_SCHEMA, "landmarkz"),
        ("nested_missing", Schema3ErrorCode.INVALID_BODY_SCHEMA, "body.data_status"),
        (
            "nested_unknown",
            Schema3ErrorCode.INVALID_HAND_SCHEMA,
            "landmarks[3].confidence",
        ),
    ],
)
def test_schema_error_paths_name_missing_and_unknown_properties(
    tmp_path: Path,
    case: str,
    expected_code: Schema3ErrorCode,
    expected_path: str,
) -> None:
    raw = _valid_raw(tmp_path)
    body = cast(dict[str, Any], raw.documents.body)
    left = cast(dict[str, Any], raw.documents.left_hand)
    if case == "top_missing":
        del body["symbol"]
    elif case == "top_unknown":
        left["landmarkz"] = []
    elif case == "nested_missing":
        del body["body"]["data_status"]
    elif case == "nested_unknown":
        left["landmarks"][3]["confidence"] = 0.9
    else:
        raise AssertionError(f"unexpected case: {case}")

    error = _assert_error(raw, expected_code)

    assert error.field_path == expected_path


@pytest.mark.parametrize(
    ("side", "actual"), [("left", "right"), ("right", "left"), ("left", "LEFT")]
)
def test_anatomical_handedness_must_match_file_role(tmp_path: Path, side: str, actual: str) -> None:
    body, left, right = _documents()
    hand = left if side == "left" else right
    hand["handedness"] = actual

    error = _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_HANDEDNESS
    )

    assert error.field_path == "handedness"
    assert error.expected == side


def test_body_semantics_use_duplicate_invalid_missing_coordinate_priority(tmp_path: Path) -> None:
    body, left, right = _documents()
    landmarks = body["body"]["landmarks"]
    landmarks[0]["id"] = 12
    landmarks[2]["id"] = 99
    landmarks[3]["x"] = "bad"

    _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.DUPLICATE_LANDMARK_ID
    )


def test_hand_semantics_use_count_duplicate_invalid_missing_coordinate_priority(
    tmp_path: Path,
) -> None:
    body, left, right = _documents()
    landmarks = left["landmarks"]
    landmarks.pop()
    landmarks[0]["id"] = 1
    landmarks[1]["id"] = 25
    landmarks[2]["x"] = None

    _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_LANDMARK_COUNT
    )


def test_hand_duplicate_precedes_invalid_missing_and_coordinate(tmp_path: Path) -> None:
    body, left, right = _documents()
    landmarks = left["landmarks"]
    landmarks[0]["id"] = 1
    landmarks[2]["id"] = 25
    landmarks[3]["x"] = None

    _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.DUPLICATE_LANDMARK_ID
    )


def test_hand_invalid_precedes_derived_missing_and_coordinate(tmp_path: Path) -> None:
    body, left, right = _documents()
    landmarks = left["landmarks"]
    landmarks[5]["id"] = 25
    landmarks[3]["x"] = None

    _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_LANDMARK_ID
    )


@pytest.mark.parametrize("invalid_id", [True, 1.0])
def test_body_mixed_numeric_id_types_are_invalid_not_duplicate(
    tmp_path: Path, invalid_id: object
) -> None:
    body, left, right = _documents()
    landmarks = body["body"]["landmarks"]
    landmarks[0]["id"] = invalid_id
    landmarks[1]["id"] = 1

    error = _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_LANDMARK_ID
    )

    assert error.field_path == "body.landmarks[0].id"
    assert type(error.actual) is type(invalid_id)
    assert error.actual == invalid_id


@pytest.mark.parametrize("invalid_id", [True, 1.0])
def test_hand_mixed_numeric_id_types_are_invalid_not_duplicate(
    tmp_path: Path, invalid_id: object
) -> None:
    body, left, right = _documents()
    left["landmarks"][0]["id"] = invalid_id

    error = _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_LANDMARK_ID
    )

    assert error.field_path == "landmarks[0].id"
    assert type(error.actual) is type(invalid_id)
    assert error.actual == invalid_id


def test_body_file_precedes_left_and_right_semantic_errors(tmp_path: Path) -> None:
    body, left, right = _documents()
    body["body"]["landmarks"][0]["x"] = None
    left["landmarks"].pop()
    right["landmarks"].pop()

    error = _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_COORDINATE
    )

    assert error.file == str(tmp_path.resolve() / "body.json")


def test_left_file_precedes_right_semantic_errors(tmp_path: Path) -> None:
    body, left, right = _documents()
    left["landmarks"][5]["id"] = 25
    right["landmarks"][0]["id"] = 1

    error = _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_LANDMARK_ID
    )

    assert error.file == str(tmp_path.resolve() / "left_hand.json")


@pytest.mark.parametrize(
    "value",
    [True, False, "1.0", None, float("inf"), float("-inf"), float("nan"), 10**400],
)
@pytest.mark.parametrize("field", ["x", "y", "z"])
def test_coordinates_must_be_finite_non_boolean_numbers(
    tmp_path: Path, value: object, field: str
) -> None:
    raw = _valid_raw(tmp_path)
    hand = cast(dict[str, Any], raw.documents.right_hand)
    hand["landmarks"][9][field] = value

    error = _assert_error(raw, Schema3ErrorCode.INVALID_COORDINATE)

    assert error.field_path == f"landmarks[9].{field}"


@pytest.mark.parametrize(
    "field",
    ["space", "frame", "units", "origin", "x_axis", "y_axis", "z_axis", "axis_handedness"],
)
@pytest.mark.parametrize("document_name", ["body", "left", "right"])
def test_every_coordinate_system_field_must_equal_signer_world_v1(
    tmp_path: Path, document_name: str, field: str
) -> None:
    body, left, right = _documents()
    document = {"body": body, "left": left, "right": right}[document_name]
    document["coordinate_system"][field] = "wrong"

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH,
    )

    assert error.field_path == f"coordinate_system.{field}"


def test_coordinate_mismatch_precedes_degenerate_geometry_and_wrist_error(tmp_path: Path) -> None:
    body, left, right = _documents()
    right["coordinate_system"]["frame"] = "mediapipe_hand_world"
    for landmark in left["landmarks"]:
        landmark.update({"x": 0.0, "y": 0.0, "z": 0.0})
    right["landmarks"][0]["x"] += WRIST_ALIGNMENT_TOLERANCE_M + 1.0

    _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH,
    )


def test_translated_sample_must_not_claim_the_canonical_hip_midpoint_origin(
    tmp_path: Path,
) -> None:
    body, left, right = _documents()
    for landmarks in (
        body["body"]["landmarks"],
        left["landmarks"],
        right["landmarks"],
    ):
        for landmark in landmarks:
            landmark["x"] += 10.0
            landmark["y"] += 10.0
            landmark["z"] += 10.0

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH,
    )

    assert error.file == str(tmp_path.resolve() / "body.json")
    assert error.field_path == "body.landmarks[23,24]"


@pytest.mark.parametrize("invalid_hand", ["left", "right"])
def test_body_origin_mismatch_precedes_hand_coordinate_declarations(
    tmp_path: Path,
    invalid_hand: str,
) -> None:
    body, left, right = _documents()
    for landmark in body["body"]["landmarks"]:
        for field in ("x", "y", "z"):
            landmark[field] += 10.0
    hand = left if invalid_hand == "left" else right
    hand["coordinate_system"]["frame"] = "mediapipe_hand_world"

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH,
    )

    assert error.file == str(tmp_path.resolve() / "body.json")
    assert error.field_path == "body.landmarks[23,24]"


def test_hip_midpoint_origin_accepts_epsilon_and_rejects_above_it(
    tmp_path: Path,
) -> None:
    body, left, right = _documents()
    left_hip, right_hip = body["body"]["landmarks"][-2:]
    left_hip.update({"x": 0.0, "y": 0.0, "z": 0.0})
    right_hip.update({"x": 2.0 * GEOMETRY_EPSILON_M, "y": 0.0, "z": 0.0})
    validate_raw_sample(_load_documents(tmp_path / "at", body, left, right))

    above = math.nextafter(GEOMETRY_EPSILON_M, math.inf)
    right_hip["x"] = 2.0 * above
    error = _assert_error(
        _load_documents(tmp_path / "above", body, left, right),
        Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH,
    )

    assert error.field_path == "body.landmarks[23,24]"
    assert error.actual == above


@pytest.mark.parametrize("component", ["body", "left", "right"])
def test_geometry_at_epsilon_is_degenerate(tmp_path: Path, component: str) -> None:
    body, left, right = _documents()
    if component == "body":
        shoulders = body["body"]["landmarks"][:2]
        shoulders[0].update({"x": 0.0, "y": 0.0, "z": 0.0})
        shoulders[1].update({"x": GEOMETRY_EPSILON_M, "y": 0.0, "z": 0.0})
    else:
        hand = left if component == "left" else right
        wrist = deepcopy(hand["landmarks"][0])
        for index, landmark in enumerate(hand["landmarks"]):
            landmark.update(wrist)
            landmark["id"] = index
        hand["landmarks"][-1]["x"] = wrist["x"] + GEOMETRY_EPSILON_M

    error = _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.DEGENERATE_GEOMETRY
    )

    expected_file = "body.json" if component == "body" else f"{component}_hand.json"
    assert error.file == str(tmp_path.resolve() / expected_file)


@pytest.mark.parametrize(
    ("component", "edge"),
    [
        *(("body", edge) for edge in BODY_CONNECTIONS),
        *(("left", edge) for edge in HAND_CONNECTIONS),
        *(("right", edge) for edge in HAND_CONNECTIONS),
    ],
)
def test_every_zero_length_standard_topology_edge_is_degenerate(
    tmp_path: Path,
    component: str,
    edge: tuple[int, int],
) -> None:
    body, left, right = _documents()
    if component == "body":
        landmarks = body["body"]["landmarks"]
        prefix = "body.landmarks"
    else:
        landmarks = (left if component == "left" else right)["landmarks"]
        prefix = "landmarks"
    by_id = {landmark["id"]: landmark for landmark in landmarks}
    start_id, end_id = edge
    for field in ("x", "y", "z"):
        by_id[end_id][field] = by_id[start_id][field]
    if component == "body":
        left_hip = by_id[23]
        right_hip = by_id[24]
        offset = {
            field: (left_hip[field] + right_hip[field]) / 2.0
            for field in ("x", "y", "z")
        }
        for document_landmarks in (
            body["body"]["landmarks"],
            left["landmarks"],
            right["landmarks"],
        ):
            for landmark in document_landmarks:
                for field in ("x", "y", "z"):
                    landmark[field] -= offset[field]

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.DEGENERATE_GEOMETRY,
    )

    expected_file = "body.json" if component == "body" else f"{component}_hand.json"
    assert error.file == str(tmp_path.resolve() / expected_file)
    assert error.field_path == f"{prefix}[{start_id},{end_id}]"


@pytest.mark.parametrize("component", ["body", "left", "right"])
def test_standard_topology_edge_at_epsilon_is_degenerate(
    tmp_path: Path,
    component: str,
) -> None:
    body, left, right = _documents()
    if component == "body":
        landmarks = body["body"]["landmarks"]
        start_id, end_id = BODY_CONNECTIONS[0]
    else:
        landmarks = (left if component == "left" else right)["landmarks"]
        start_id, end_id = HAND_CONNECTIONS[0]
    by_id = {landmark["id"]: landmark for landmark in landmarks}
    start = by_id[start_id]
    end = by_id[end_id]
    start.update({"x": 0.0, "y": 0.0, "z": 0.0})
    end.update(
        {
            "x": GEOMETRY_EPSILON_M,
            "y": 0.0,
            "z": 0.0,
        }
    )

    _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.DEGENERATE_GEOMETRY,
    )


def test_degenerate_edges_use_body_then_left_then_right_priority(tmp_path: Path) -> None:
    body, left, right = _documents()
    body_by_id = {landmark["id"]: landmark for landmark in body["body"]["landmarks"]}
    for field in ("x", "y", "z"):
        body_by_id[12][field] = body_by_id[24][field]
        left["landmarks"][1][field] = left["landmarks"][0][field]
        right["landmarks"][1][field] = right["landmarks"][0][field]

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.DEGENERATE_GEOMETRY,
    )

    assert error.file == str(tmp_path.resolve() / "body.json")
    assert error.field_path == "body.landmarks[24,12]"


def test_left_degenerate_edge_precedes_right_in_topology_order(tmp_path: Path) -> None:
    body, left, right = _documents()
    for field in ("x", "y", "z"):
        left["landmarks"][2][field] = left["landmarks"][1][field]
        right["landmarks"][1][field] = right["landmarks"][0][field]

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.DEGENERATE_GEOMETRY,
    )

    assert error.file == str(tmp_path.resolve() / "left_hand.json")
    assert error.field_path == "landmarks[1,2]"


def test_degenerate_geometry_precedes_wrist_alignment(tmp_path: Path) -> None:
    body, left, right = _documents()
    for landmark in right["landmarks"]:
        landmark.update({"x": 0.0, "y": 0.0, "z": 0.0})
    left["landmarks"][0]["x"] += WRIST_ALIGNMENT_TOLERANCE_M + 1.0

    _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.DEGENERATE_GEOMETRY
    )


def test_body_geometry_is_overflow_safe_for_large_finite_coordinates(tmp_path: Path) -> None:
    body, left, right = _documents()
    shoulders = body["body"]["landmarks"][:2]
    shoulders[0].update({"x": -(10**300), "y": 0, "z": 0})
    shoulders[1].update({"x": 10**300, "y": 0, "z": 0})

    validated = validate_raw_sample(_load_documents(tmp_path, body, left, right))

    assert validated.documents.body["body"]["landmarks"][0]["x"] == -(10**300)  # type: ignore[index]


def test_hand_geometry_is_overflow_safe_for_large_finite_coordinates(tmp_path: Path) -> None:
    body, left, right = _documents()
    wrist = deepcopy(left["landmarks"][0])
    for landmark in left["landmarks"]:
        for field in ("x", "y", "z"):
            landmark[field] = wrist[field] + (landmark[field] - wrist[field]) * 10**300

    validated = validate_raw_sample(_load_documents(tmp_path, body, left, right))

    assert abs(validated.documents.left_hand["landmarks"][1]["x"]) > 10**295  # type: ignore[index]


def test_wrist_bridge_is_overflow_safe_for_large_finite_coordinates(tmp_path: Path) -> None:
    body, left, right = _documents()
    body["body"]["landmarks"][4].update({"x": 10**300, "y": 0, "z": 0})
    left["landmarks"][0].update({"x": 0, "y": 0, "z": 0})

    error = _assert_error(
        _load_documents(tmp_path, body, left, right),
        Schema3ErrorCode.WRIST_ALIGNMENT_ERROR,
    )

    assert error.actual == 1e300


@pytest.mark.parametrize("side", ["left", "right"])
def test_wrist_alignment_accepts_tolerance_and_rejects_above_it(tmp_path: Path, side: str) -> None:
    body, left, right = _documents()
    hand = left if side == "left" else right
    body_wrist_id = 15 if side == "left" else 16
    body_wrist = next(
        landmark
        for landmark in body["body"]["landmarks"]  # type: ignore[index]
        if landmark["id"] == body_wrist_id
    )
    body_wrist_z = body_wrist["z"]
    tolerance_z = body_wrist_z + WRIST_ALIGNMENT_TOLERANCE_M
    hand["landmarks"][0]["z"] = tolerance_z
    validate_raw_sample(_load_documents(tmp_path / "at", body, left, right))

    hand["landmarks"][0]["z"] = math.nextafter(tolerance_z, math.inf)
    error = _assert_error(
        _load_documents(tmp_path / "above", body, left, right),
        Schema3ErrorCode.WRIST_ALIGNMENT_ERROR,
    )

    assert error.file == str((tmp_path / "above" / f"{side}_hand.json").resolve())


def test_untransformed_hand_world_coordinates_fail_wrist_alignment(tmp_path: Path) -> None:
    body, left, right = _documents()
    for hand in (left, right):
        wrist = deepcopy(hand["landmarks"][0])
        for landmark in hand["landmarks"]:
            landmark["x"] -= wrist["x"]
            landmark["y"] -= wrist["y"]
            landmark["z"] -= wrist["z"]

    _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.WRIST_ALIGNMENT_ERROR
    )


def test_valid_sample_preserves_status_and_returns_deeply_immutable_copy(tmp_path: Path) -> None:
    body, left, right = _documents()
    body["body"]["data_status"] = "default"
    right["data_status"] = "default"
    raw = _load_documents(tmp_path, body, left, right)

    validated = validate_raw_sample(raw)

    assert isinstance(validated, ValidatedSchema3Sample)
    assert validated.documents.body["body"]["data_status"] == "default"  # type: ignore[index]
    assert validated.documents.left_hand["data_status"] == "detected"
    assert validated.documents.right_hand["data_status"] == "default"
    assert validated.documents is not raw.documents
    with pytest.raises(TypeError):
        validated.documents.body["symbol"] = "B"  # type: ignore[index]
    with pytest.raises(TypeError):
        validated.documents.left_hand["landmarks"][0]["x"] = 9.0  # type: ignore[index]


def test_json_schema_file_order_is_body_then_left_then_right(tmp_path: Path) -> None:
    body, left, right = _documents()
    body["unknown"] = True
    left["unknown"] = True
    right["unknown"] = True

    error = _assert_error(
        _load_documents(tmp_path, body, left, right), Schema3ErrorCode.INVALID_BODY_SCHEMA
    )

    assert error.file == str(tmp_path.resolve() / "body.json")
