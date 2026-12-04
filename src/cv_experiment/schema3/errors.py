"""Structured errors raised by the Schema 3.0 processing pipeline."""

from __future__ import annotations

from dataclasses import dataclass

from .models import StrEnum


class Schema3Phase(StrEnum):
    LOAD = "load"
    VALIDATE = "validate"
    ASSEMBLE = "assemble"
    RENDER = "render"


class Schema3ErrorCode(StrEnum):
    INVALID_JSON = "INVALID_JSON"
    INPUT_NOT_FOUND = "INPUT_NOT_FOUND"
    MISSING_BODY_FILE = "MISSING_BODY_FILE"
    MISSING_HAND_FILE = "MISSING_HAND_FILE"
    UNSAFE_FILE_REFERENCE = "UNSAFE_FILE_REFERENCE"
    UNSUPPORTED_SCHEMA_VERSION = "UNSUPPORTED_SCHEMA_VERSION"
    INVALID_BODY_SCHEMA = "INVALID_BODY_SCHEMA"
    MISSING_BODY_LANDMARK = "MISSING_BODY_LANDMARK"
    INVALID_HAND_SCHEMA = "INVALID_HAND_SCHEMA"
    INVALID_HANDEDNESS = "INVALID_HANDEDNESS"
    INVALID_LANDMARK_COUNT = "INVALID_LANDMARK_COUNT"
    DUPLICATE_LANDMARK_ID = "DUPLICATE_LANDMARK_ID"
    MISSING_LANDMARK_ID = "MISSING_LANDMARK_ID"
    INVALID_LANDMARK_ID = "INVALID_LANDMARK_ID"
    INVALID_COORDINATE = "INVALID_COORDINATE"
    COORDINATE_SYSTEM_MISMATCH = "COORDINATE_SYSTEM_MISMATCH"
    WRIST_ALIGNMENT_ERROR = "WRIST_ALIGNMENT_ERROR"
    DEGENERATE_GEOMETRY = "DEGENERATE_GEOMETRY"
    ASSEMBLY_ERROR = "ASSEMBLY_ERROR"
    RENDERING_ERROR = "RENDERING_ERROR"


@dataclass(frozen=True, slots=True)
class Schema3Error(Exception):
    phase: Schema3Phase
    code: Schema3ErrorCode
    message: str
    file: str | None = None
    field_path: str | None = None
    expected: object | None = None
    actual: object | None = None

    def __str__(self) -> str:
        details = [f"phase={self.phase}", f"code={self.code}"]
        if self.file is not None:
            details.append(f"file={self.file}")
        if self.field_path is not None:
            details.append(f"field_path={self.field_path}")
        if self.expected is not None:
            details.append(f"expected={self.expected!r}")
        if self.actual is not None:
            details.append(f"actual={self.actual!r}")
        return f"{self.message} ({', '.join(details)})"
