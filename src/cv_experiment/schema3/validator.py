"""Deterministic structural, semantic, and cross-file Schema 3.0 validation."""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from types import MappingProxyType
from typing import Any, cast
from urllib.parse import urlparse
from urllib.request import url2pathname

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from .connections import BODY_CONNECTIONS, HAND_CONNECTIONS
from .constants import (
    BODY_LANDMARK_IDS,
    GEOMETRY_EPSILON_M,
    HAND_LANDMARK_IDS,
    SCHEMA_VERSION,
    SIGNER_WORLD_V1,
    WRIST_ALIGNMENT_TOLERANCE_M,
)
from .errors import Schema3Error, Schema3ErrorCode, Schema3Phase
from .models import (
    Handedness,
    RawSchema3Sample,
    Schema3Documents,
    ValidatedSchema3Sample,
)

_COORDINATE_FIELDS = tuple(asdict(SIGNER_WORLD_V1))
_COORDINATE_NAMES = ("x", "y", "z")


def validate_raw_sample(raw: RawSchema3Sample) -> ValidatedSchema3Sample:
    """Validate one loaded sample without reading files or repairing its data."""
    _validate_headers(raw)
    _validate_json_schema(raw)
    _validate_body_landmarks(raw.documents.body, _body_path(raw))
    _validate_hand_landmarks(
        raw.documents.left_hand, _hand_path(raw, Handedness.LEFT), Handedness.LEFT
    )
    _validate_hand_landmarks(
        raw.documents.right_hand, _hand_path(raw, Handedness.RIGHT), Handedness.RIGHT
    )
    _validate_coordinate_systems(raw)
    _validate_geometry(raw)
    _validate_wrist_alignment(raw)
    return ValidatedSchema3Sample(
        sample_directory=raw.sample_directory,
        documents=Schema3Documents(
            body=_freeze(raw.documents.body),
            left_hand=_freeze(raw.documents.left_hand),
            right_hand=_freeze(raw.documents.right_hand),
        ),
    )


def _validate_headers(raw: RawSchema3Sample) -> None:
    documents = _documents_with_paths(raw)
    for document, path, _ in documents:
        actual = document.get("schema_version")
        if actual != SCHEMA_VERSION:
            _raise(
                Schema3ErrorCode.UNSUPPORTED_SCHEMA_VERSION,
                "document does not declare the supported Schema version",
                path,
                "schema_version",
                SCHEMA_VERSION,
                actual,
            )

    expected_types = ("sign_pose", "mediapipe_hand", "mediapipe_hand")
    for (document, path, schema_code), expected in zip(documents, expected_types, strict=True):
        actual = document.get("type")
        if actual != expected:
            _raise(
                schema_code,
                "document type does not match its file role",
                path,
                "type",
                expected,
                actual,
            )


def _validate_json_schema(raw: RawSchema3Sample) -> None:
    body_validator, hand_validator = _schema_validators()
    validators = (body_validator, hand_validator, hand_validator)
    for (document, path, schema_code), validator in zip(
        _documents_with_paths(raw), validators, strict=True
    ):
        error = next(
            (
                candidate
                for candidate in validator.iter_errors(cast(Any, document))
                if not _is_deferred_domain_error(candidate)
            ),
            None,
        )
        if error is not None:
            _raise(
                schema_code,
                "document does not match the Schema 3.0 structure",
                path,
                _schema_error_path(error),
                error.validator_value,
                error.instance,
            )


def _validate_body_landmarks(document: Mapping[str, Any], path: Path) -> None:
    landmarks = cast(Sequence[Mapping[str, Any]], document["body"]["landmarks"])
    ids = [landmark["id"] for landmark in landmarks]
    duplicate = _first_duplicate(ids)
    if duplicate is not None:
        _raise(
            Schema3ErrorCode.DUPLICATE_LANDMARK_ID,
            "Body landmark ID occurs more than once",
            path,
            f"body.landmarks[{duplicate[0]}].id",
            "unique Body landmark IDs",
            duplicate[1],
        )
    for index, landmark_id in enumerate(ids):
        if not _is_valid_id(landmark_id, BODY_LANDMARK_IDS):
            _raise(
                Schema3ErrorCode.INVALID_LANDMARK_ID,
                "Body landmark ID is outside the Schema 3.0 set",
                path,
                f"body.landmarks[{index}].id",
                BODY_LANDMARK_IDS,
                landmark_id,
            )
    for required_id in BODY_LANDMARK_IDS:
        if required_id not in ids:
            _raise(
                Schema3ErrorCode.MISSING_BODY_LANDMARK,
                "required Body landmark is missing",
                path,
                "body.landmarks",
                required_id,
                tuple(ids),
            )
    _validate_coordinates(landmarks, path, "body.landmarks")


def _validate_hand_landmarks(
    document: Mapping[str, Any], path: Path, expected_handedness: Handedness
) -> None:
    actual_handedness = document["handedness"]
    if actual_handedness != expected_handedness.value:
        _raise(
            Schema3ErrorCode.INVALID_HANDEDNESS,
            "Hand anatomical identity does not match its file role",
            path,
            "handedness",
            expected_handedness.value,
            actual_handedness,
        )

    landmarks = cast(Sequence[Mapping[str, Any]], document["landmarks"])
    if len(landmarks) != len(HAND_LANDMARK_IDS):
        _raise(
            Schema3ErrorCode.INVALID_LANDMARK_COUNT,
            "Hand must contain exactly 21 landmarks",
            path,
            "landmarks",
            len(HAND_LANDMARK_IDS),
            len(landmarks),
        )
    ids = [landmark["id"] for landmark in landmarks]
    duplicate = _first_duplicate(ids)
    if duplicate is not None:
        _raise(
            Schema3ErrorCode.DUPLICATE_LANDMARK_ID,
            "Hand landmark ID occurs more than once",
            path,
            f"landmarks[{duplicate[0]}].id",
            "unique Hand landmark IDs",
            duplicate[1],
        )
    for index, landmark_id in enumerate(ids):
        if not _is_valid_id(landmark_id, HAND_LANDMARK_IDS):
            _raise(
                Schema3ErrorCode.INVALID_LANDMARK_ID,
                "Hand landmark ID is outside the range 0..20",
                path,
                f"landmarks[{index}].id",
                HAND_LANDMARK_IDS,
                landmark_id,
            )
    for required_id in HAND_LANDMARK_IDS:
        if required_id not in ids:
            _raise(
                Schema3ErrorCode.MISSING_LANDMARK_ID,
                "required Hand landmark ID is missing",
                path,
                "landmarks",
                required_id,
                tuple(ids),
            )
    _validate_coordinates(landmarks, path, "landmarks")


def _validate_coordinates(landmarks: Sequence[Mapping[str, Any]], path: Path, prefix: str) -> None:
    for index, landmark in enumerate(landmarks):
        for field in _COORDINATE_NAMES:
            value = landmark[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                _invalid_coordinate(path, f"{prefix}[{index}].{field}", value)
            try:
                finite = math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                _invalid_coordinate(path, f"{prefix}[{index}].{field}", value)


def _validate_coordinate_systems(raw: RawSchema3Sample) -> None:
    expected = asdict(SIGNER_WORLD_V1)
    _validate_coordinate_declaration(raw.documents.body, _body_path(raw), expected)
    _validate_body_origin(raw)
    for side, document in (
        (Handedness.LEFT, raw.documents.left_hand),
        (Handedness.RIGHT, raw.documents.right_hand),
    ):
        _validate_coordinate_declaration(document, _hand_path(raw, side), expected)


def _validate_coordinate_declaration(
    document: Mapping[str, Any],
    path: Path,
    expected: Mapping[str, Any],
) -> None:
    coordinate_system = cast(Mapping[str, Any], document["coordinate_system"])
    for field in _COORDINATE_FIELDS:
        actual = coordinate_system[field]
        if actual != expected[field]:
            _raise(
                Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH,
                "coordinate system is not the canonical signer_world_v1 frame",
                path,
                f"coordinate_system.{field}",
                expected[field],
                actual,
            )


def _validate_body_origin(raw: RawSchema3Sample) -> None:

    body_landmarks = _landmarks_by_id(raw.documents.body, body=True)
    hip_midpoint = tuple(
        cast(float, body_landmarks[23][field]) / 2.0
        + cast(float, body_landmarks[24][field]) / 2.0
        for field in _COORDINATE_NAMES
    )
    origin_distance = math.hypot(*hip_midpoint)
    if origin_distance > GEOMETRY_EPSILON_M:
        _raise(
            Schema3ErrorCode.COORDINATE_SYSTEM_MISMATCH,
            "Body hip midpoint is not the canonical signer_world_v1 origin",
            _body_path(raw),
            "body.landmarks[23,24]",
            f"distance from (0, 0, 0) <= {GEOMETRY_EPSILON_M}",
            origin_distance,
        )


def _validate_geometry(raw: RawSchema3Sample) -> None:
    body_landmarks = _landmarks_by_id(raw.documents.body, body=True)
    _validate_topology_edges(
        body_landmarks,
        BODY_CONNECTIONS,
        _body_path(raw),
        "body.landmarks",
        "Body",
    )

    for side, document in (
        (Handedness.LEFT, raw.documents.left_hand),
        (Handedness.RIGHT, raw.documents.right_hand),
    ):
        _validate_topology_edges(
            _landmarks_by_id(document, body=False),
            HAND_CONNECTIONS,
            _hand_path(raw, side),
            "landmarks",
            "Hand",
        )


def _validate_topology_edges(
    landmarks: Mapping[int, Mapping[str, Any]],
    connections: Sequence[tuple[int, int]],
    path: Path,
    field_prefix: str,
    component: str,
) -> None:
    for start_id, end_id in connections:
        length = _distance(landmarks[start_id], landmarks[end_id])
        if length <= GEOMETRY_EPSILON_M:
            _raise(
                Schema3ErrorCode.DEGENERATE_GEOMETRY,
                f"{component} standard topology edge is degenerate",
                path,
                f"{field_prefix}[{start_id},{end_id}]",
                f"> {GEOMETRY_EPSILON_M}",
                length,
            )


def _validate_wrist_alignment(raw: RawSchema3Sample) -> None:
    body_landmarks = _landmarks_by_id(raw.documents.body, body=True)
    for side, body_id, document in (
        (Handedness.LEFT, 15, raw.documents.left_hand),
        (Handedness.RIGHT, 16, raw.documents.right_hand),
    ):
        hand_landmarks = _landmarks_by_id(document, body=False)
        distance = _distance(body_landmarks[body_id], hand_landmarks[0])
        if distance > WRIST_ALIGNMENT_TOLERANCE_M:
            _raise(
                Schema3ErrorCode.WRIST_ALIGNMENT_ERROR,
                "Hand wrist is not aligned to the corresponding Body wrist",
                _hand_path(raw, side),
                "landmarks[0]",
                f"distance <= {WRIST_ALIGNMENT_TOLERANCE_M}",
                distance,
            )


def _schema_validators() -> tuple[Draft202012Validator, Draft202012Validator]:
    schema_root = _find_schema_root()
    body_schema = json.loads((schema_root / "body.schema.json").read_text(encoding="utf-8"))
    hand_schema = json.loads((schema_root / "hand.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(body_schema), Draft202012Validator(hand_schema)


def _find_schema_root() -> Path:
    if bool(getattr(sys, "frozen", False)):
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle is not None:
            root = Path(bundle) / "schemas" / "schema3.0"
            if root.is_dir():
                return root
        raise RuntimeError("could not locate bundled schemas/schema3.0")

    candidates = list(Path(__file__).resolve().parents)
    checkout = _installed_checkout_root()
    if checkout is not None:
        candidates.append(checkout)
    candidates.append(Path.cwd())
    for candidate in candidates:
        schema_root = candidate / "schemas" / "schema3.0"
        if schema_root.is_dir():
            return schema_root
    raise RuntimeError("could not locate schemas/schema3.0")


def _installed_checkout_root() -> Path | None:
    try:
        direct_url_text = distribution("cv-experiment").read_text("direct_url.json")
    except PackageNotFoundError:
        return None
    if direct_url_text is None:
        return None
    try:
        parsed = urlparse(json.loads(direct_url_text)["url"])
    except (KeyError, TypeError, json.JSONDecodeError):
        return None
    if parsed.scheme != "file":
        return None
    return Path(url2pathname(parsed.path)).resolve()


def _documents_with_paths(
    raw: RawSchema3Sample,
) -> tuple[
    tuple[Mapping[str, Any], Path, Schema3ErrorCode],
    tuple[Mapping[str, Any], Path, Schema3ErrorCode],
    tuple[Mapping[str, Any], Path, Schema3ErrorCode],
]:
    return (
        (raw.documents.body, _body_path(raw), Schema3ErrorCode.INVALID_BODY_SCHEMA),
        (
            raw.documents.left_hand,
            _hand_path(raw, Handedness.LEFT),
            Schema3ErrorCode.INVALID_HAND_SCHEMA,
        ),
        (
            raw.documents.right_hand,
            _hand_path(raw, Handedness.RIGHT),
            Schema3ErrorCode.INVALID_HAND_SCHEMA,
        ),
    )


def _body_path(raw: RawSchema3Sample) -> Path:
    return raw.sample_directory / "body.json"


def _hand_path(raw: RawSchema3Sample, side: Handedness) -> Path:
    hands = raw.documents.body.get("hands")
    hand = hands.get(side.value) if isinstance(hands, Mapping) else None
    reference = hand.get("file") if isinstance(hand, Mapping) else None
    if not isinstance(reference, str):
        reference = f"{side.value}_hand.json"
    return raw.sample_directory / reference


def _is_deferred_domain_error(error: ValidationError) -> bool:
    path = list(error.absolute_path)
    return error.validator == "const" and bool(path) and path[0] == "coordinate_system"


def _format_json_path(path: Sequence[object]) -> str | None:
    result = ""
    for part in path:
        if isinstance(part, int):
            result += f"[{part}]"
        else:
            result += ("." if result else "") + str(part)
    return result or None


def _schema_error_path(error: ValidationError) -> str | None:
    path = list(error.absolute_path)
    if error.validator == "required" and isinstance(error.instance, Mapping):
        required = cast(Sequence[str], error.validator_value)
        missing = next((field for field in required if field not in error.instance), None)
        if missing is not None:
            path.append(missing)
    elif error.validator == "additionalProperties" and isinstance(error.instance, Mapping):
        schema = cast(Mapping[str, Any], error.schema)
        properties = schema.get("properties")
        declared = properties if isinstance(properties, Mapping) else {}
        extras = sorted(str(field) for field in error.instance if field not in declared)
        if extras:
            path.append(extras[0])
    return _format_json_path(path)


def _first_duplicate(values: Sequence[object]) -> tuple[int, object] | None:
    for index, value in enumerate(values):
        if any(type(value) is type(previous) and value == previous for previous in values[:index]):
            return index, value
    return None


def _is_valid_id(value: object, valid_ids: Sequence[int]) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value in valid_ids


def _invalid_coordinate(path: Path, field_path: str, actual: object) -> None:
    _raise(
        Schema3ErrorCode.INVALID_COORDINATE,
        "landmark coordinate must be a finite non-boolean number",
        path,
        field_path,
        "finite int or float",
        actual,
    )


def _landmarks_by_id(document: Mapping[str, Any], *, body: bool) -> dict[int, Mapping[str, Any]]:
    container = document["body"] if body else document
    landmarks = cast(Sequence[Mapping[str, Any]], container["landmarks"])
    return {cast(int, landmark["id"]): landmark for landmark in landmarks}


def _distance(first: Mapping[str, Any], second: Mapping[str, Any]) -> float:
    return math.dist(
        (cast(float, first[field]) for field in _COORDINATE_NAMES),
        (cast(float, second[field]) for field in _COORDINATE_NAMES),
    )


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _raise(
    code: Schema3ErrorCode,
    message: str,
    path: Path,
    field_path: str | None = None,
    expected: object | None = None,
    actual: object | None = None,
) -> None:
    raise Schema3Error(
        phase=Schema3Phase.VALIDATE,
        code=code,
        message=message,
        file=str(path),
        field_path=field_path,
        expected=expected,
        actual=actual,
    )
