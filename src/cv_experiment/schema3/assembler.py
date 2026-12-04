"""Assembly of validated Schema 3.0 documents into immutable public models."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from .constants import BODY_ID_TO_FIELD, SCHEMA_VERSION
from .errors import Schema3Error, Schema3ErrorCode, Schema3Phase
from .loader import load_raw_sample
from .models import (
    BodySkeleton,
    CoordinateSystem,
    DataStatus,
    Handedness,
    HandSkeleton,
    SignSkeleton,
    ValidatedSchema3Sample,
    Vec3,
)
from .validator import validate_raw_sample


def assemble_sign_skeleton(sample: ValidatedSchema3Sample) -> SignSkeleton:
    """Convert an already validated sample to its complete immutable skeleton."""
    if not isinstance(sample, ValidatedSchema3Sample):
        raise TypeError("assemble_sign_skeleton requires a ValidatedSchema3Sample")

    try:
        documents = sample.documents
        body_document = documents.body
        return SignSkeleton(
            schema_version=SCHEMA_VERSION,
            sign_language=cast(str, body_document["sign_language"]),
            symbol=cast(str, body_document["symbol"]),
            coordinate_system=_coordinate_system(body_document),
            body=_body_skeleton(body_document),
            left_hand=_hand_skeleton(documents.left_hand),
            right_hand=_hand_skeleton(documents.right_hand),
        )
    except Exception as error:
        raise Schema3Error(
            phase=Schema3Phase.ASSEMBLE,
            code=Schema3ErrorCode.ASSEMBLY_ERROR,
            message="validated sample could not be assembled into a sign skeleton",
            file=str(sample.sample_directory / "body.json"),
            actual=str(error),
        ) from error


def load_sign_skeleton(entry: Path) -> SignSkeleton:
    """Load, validate, and assemble one complete Schema 3.0 sign skeleton."""
    return assemble_sign_skeleton(validate_raw_sample(load_raw_sample(entry)))


def _coordinate_system(document: Mapping[str, Any]) -> CoordinateSystem:
    coordinate_system = cast(Mapping[str, str], document["coordinate_system"])
    return CoordinateSystem(
        space=coordinate_system["space"],
        frame=coordinate_system["frame"],
        units=coordinate_system["units"],
        origin=coordinate_system["origin"],
        x_axis=coordinate_system["x_axis"],
        y_axis=coordinate_system["y_axis"],
        z_axis=coordinate_system["z_axis"],
        axis_handedness=coordinate_system["axis_handedness"],
    )


def _body_skeleton(document: Mapping[str, Any]) -> BodySkeleton:
    body = cast(Mapping[str, Any], document["body"])
    landmarks = _landmarks_by_id(cast(Sequence[Mapping[str, Any]], body["landmarks"]))
    return BodySkeleton(
        data_status=DataStatus(cast(str, body["data_status"])),
        **{
            field: _vec3(landmarks[landmark_id])
            for landmark_id, field in BODY_ID_TO_FIELD.items()
        },
    )


def _hand_skeleton(document: Mapping[str, Any]) -> HandSkeleton:
    landmarks = sorted(
        cast(Sequence[Mapping[str, Any]], document["landmarks"]),
        key=lambda landmark: landmark["id"],
    )
    return HandSkeleton(
        handedness=Handedness(cast(str, document["handedness"])),
        data_status=DataStatus(cast(str, document["data_status"])),
        landmarks=tuple(_vec3(landmark) for landmark in landmarks),
    )


def _landmarks_by_id(landmarks: Sequence[Mapping[str, Any]]) -> dict[int, Mapping[str, Any]]:
    return {cast(int, landmark["id"]): landmark for landmark in landmarks}


def _vec3(landmark: Mapping[str, Any]) -> Vec3:
    return Vec3(
        x=cast(float, landmark["x"]),
        y=cast(float, landmark["y"]),
        z=cast(float, landmark["z"]),
    )
