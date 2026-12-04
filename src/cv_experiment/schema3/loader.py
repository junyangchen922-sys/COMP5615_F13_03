"""Strict, path-safe loading for Schema 3.0 sample documents."""

from __future__ import annotations

import json
from pathlib import Path
from typing import NoReturn, cast
from urllib.parse import urlparse

from .errors import Schema3Error, Schema3ErrorCode, Schema3Phase
from .models import RawSchema3Sample, Schema3Documents


def load_raw_sample(entry: Path) -> RawSchema3Sample:
    """Load a sample directory or its ``body.json`` without semantic validation."""
    body_path, sample_root = _resolve_entry(entry)
    body = _read_json(
        body_path,
        schema_code=Schema3ErrorCode.INVALID_BODY_SCHEMA,
        role="Body",
    )
    left_path = _resolve_hand_reference(sample_root, body, "left")
    left = _read_json(
        left_path,
        schema_code=Schema3ErrorCode.INVALID_HAND_SCHEMA,
        role="Hand",
    )
    right_path = _resolve_hand_reference(sample_root, body, "right")
    right = _read_json(
        right_path,
        schema_code=Schema3ErrorCode.INVALID_HAND_SCHEMA,
        role="Hand",
    )
    documents = Schema3Documents(
        body=body,
        left_hand=left,
        right_hand=right,
    )
    return RawSchema3Sample(sample_directory=sample_root, documents=documents)


def _resolve_entry(entry: Path) -> tuple[Path, Path]:
    try:
        resolved_entry = entry.resolve(strict=True)
    except OSError as error:
        raise Schema3Error(
            phase=Schema3Phase.LOAD,
            code=Schema3ErrorCode.INPUT_NOT_FOUND,
            message="input entry does not exist",
            file=str(entry),
            actual=str(error),
        ) from error

    if resolved_entry.is_dir():
        sample_root = resolved_entry
        body_path = sample_root / "body.json"
        if not body_path.is_file():
            raise Schema3Error(
                phase=Schema3Phase.LOAD,
                code=Schema3ErrorCode.MISSING_BODY_FILE,
                message="sample directory does not contain body.json",
                file=str(body_path),
            )
        return body_path, sample_root

    if resolved_entry.name != "body.json":
        raise Schema3Error(
            phase=Schema3Phase.LOAD,
            code=Schema3ErrorCode.MISSING_BODY_FILE,
            message="input file must be body.json",
            file=str(resolved_entry),
        )
    return resolved_entry, resolved_entry.parent


def _reject_constant(token: str) -> NoReturn:
    raise ValueError(f"non-standard JSON number: {token}")


def _read_json(
    path: Path,
    *,
    schema_code: Schema3ErrorCode,
    role: str,
) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise Schema3Error(
            phase=Schema3Phase.LOAD,
            code=Schema3ErrorCode.INVALID_JSON,
            message="input is not strict JSON",
            file=str(path),
            actual=str(error),
        ) from error
    if not isinstance(value, dict):
        raise Schema3Error(
            phase=Schema3Phase.VALIDATE,
            code=schema_code,
            message=f"{role} document root must be a JSON object",
            file=str(path),
            expected="JSON object",
            actual=type(value).__name__,
        )
    return cast(dict[str, object], value)


def _resolve_hand_reference(
    sample_root: Path, body: dict[str, object], side: str
) -> Path:
    reference = _get_hand_reference(body, side)
    if _is_unsafe_reference(reference):
        raise Schema3Error(
            phase=Schema3Phase.LOAD,
            code=Schema3ErrorCode.UNSAFE_FILE_REFERENCE,
            message="hand file reference is not a safe relative JSON path",
            file=str(sample_root / "body.json"),
            field_path=f"hands.{side}.file",
            actual=reference,
        )

    candidate = sample_root / reference
    if not candidate.is_file():
        raise Schema3Error(
            phase=Schema3Phase.LOAD,
            code=Schema3ErrorCode.MISSING_HAND_FILE,
            message="referenced Hand file does not exist",
            file=str(candidate),
            field_path=f"hands.{side}.file",
            actual=reference,
        )
    try:
        target = candidate.resolve(strict=True)
    except OSError as error:
        raise Schema3Error(
            phase=Schema3Phase.LOAD,
            code=Schema3ErrorCode.MISSING_HAND_FILE,
            message="referenced Hand file does not exist",
            file=str(candidate),
            field_path=f"hands.{side}.file",
            actual=str(error),
        ) from error
    if not target.is_relative_to(sample_root):
        raise Schema3Error(
            phase=Schema3Phase.LOAD,
            code=Schema3ErrorCode.UNSAFE_FILE_REFERENCE,
            message="resolved Hand file escapes the sample directory",
            file=str(candidate),
            field_path=f"hands.{side}.file",
            actual=str(target),
        )
    return target


def _get_hand_reference(body: dict[str, object], side: str) -> str:
    try:
        hands = body["hands"]
        hand = hands[side] if isinstance(hands, dict) else None
        reference = hand["file"] if isinstance(hand, dict) else None
    except (KeyError, TypeError) as error:
        raise Schema3Error(
            phase=Schema3Phase.VALIDATE,
            code=Schema3ErrorCode.INVALID_BODY_SCHEMA,
            message="body entry must declare both Hand file references",
            field_path=f"hands.{side}.file",
        ) from error
    if not isinstance(reference, str):
        raise Schema3Error(
            phase=Schema3Phase.VALIDATE,
            code=Schema3ErrorCode.INVALID_BODY_SCHEMA,
            message="Hand file reference must be a string",
            field_path=f"hands.{side}.file",
            expected="string",
            actual=type(reference).__name__,
        )
    return reference


def _is_unsafe_reference(reference: str) -> bool:
    path = Path(reference)
    parsed = urlparse(reference)
    return (
        not reference
        or bool(parsed.scheme)
        or bool(parsed.netloc)
        or path.is_absolute()
        or ".." in path.parts
        or path.suffix.lower() != ".json"
    )
