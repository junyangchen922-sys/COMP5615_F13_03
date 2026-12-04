"""Tests for strict Schema 3.0 sample loading and file-reference safety."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from cv_experiment.schema3 import Schema3Error, Schema3ErrorCode, Schema3Phase
from cv_experiment.schema3.loader import load_raw_sample
from tests.schema3 import factories
from tests.schema3.factories import (
    create_directory_junction,
    create_file_symlink_or_skip,
    rewrite_left_reference,
    write_valid_hand,
    write_valid_sample,
)


def test_loads_sample_directory_with_both_hands(tmp_path: Path) -> None:
    """A loader that omits one referenced document must fail this test."""
    body_path = write_valid_sample(tmp_path / "ASL_A")

    sample = load_raw_sample(body_path.parent)

    assert sample.sample_directory == body_path.parent.resolve()
    assert sample.documents.body["type"] == "sign_pose"
    assert sample.documents.left_hand["handedness"] == "left"
    assert sample.documents.right_hand["handedness"] == "right"


def test_loads_direct_body_json_input(tmp_path: Path) -> None:
    """Treating a body.json entry as missing must fail this test."""
    body_path = write_valid_sample(tmp_path / "ASL_A")

    sample = load_raw_sample(body_path)

    assert sample.sample_directory == body_path.parent.resolve()


def test_nonexistent_entry_is_not_found(tmp_path: Path) -> None:
    """A loader that maps absent input to another error must fail this test."""
    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(tmp_path / "absent")

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.INPUT_NOT_FOUND,
        Schema3Phase.LOAD,
    )


def test_directory_without_body_json_is_missing_body_file(tmp_path: Path) -> None:
    """A loader that reads a directory as JSON must fail this test."""
    sample_directory = tmp_path / "ASL_A"
    sample_directory.mkdir()

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(sample_directory)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.MISSING_BODY_FILE,
        Schema3Phase.LOAD,
    )


def test_nan_is_invalid_json(tmp_path: Path) -> None:
    """A parser that accepts JavaScript numeric constants must fail this test."""
    body_path = write_valid_sample(tmp_path)
    body_path.write_text('{"schema_version":"3.0","x":NaN}', encoding="utf-8")

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(body_path)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.INVALID_JSON,
        Schema3Phase.LOAD,
    )


def test_missing_referenced_hand_is_missing_hand_file(tmp_path: Path) -> None:
    """A missing referenced Hand must not be treated as invalid JSON."""
    body_path = write_valid_sample(tmp_path / "ASL_A")
    (body_path.parent / "left_hand.json").unlink()

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(body_path)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.MISSING_HAND_FILE,
        Schema3Phase.LOAD,
    )


def test_invalid_left_json_precedes_a_missing_right_hand(tmp_path: Path) -> None:
    body_path = write_valid_sample(tmp_path / "ASL_A")
    left_path = body_path.parent / "left_hand.json"
    left_path.write_text("{", encoding="utf-8")
    (body_path.parent / "right_hand.json").unlink()

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(body_path)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.INVALID_JSON,
        Schema3Phase.LOAD,
    )
    assert caught.value.file == str(left_path.resolve())


def test_nonobject_body_root_has_body_schema_role_and_path(tmp_path: Path) -> None:
    body_path = write_valid_sample(tmp_path / "ASL_A")
    body_path.write_text("[]", encoding="utf-8")

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(body_path)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.INVALID_BODY_SCHEMA,
        Schema3Phase.VALIDATE,
    )
    assert caught.value.file == str(body_path.resolve())


@pytest.mark.parametrize("side", ["left", "right"])
def test_nonobject_hand_root_has_hand_schema_role_and_path(
    tmp_path: Path,
    side: str,
) -> None:
    body_path = write_valid_sample(tmp_path / "ASL_A")
    hand_path = body_path.parent / f"{side}_hand.json"
    hand_path.write_text("[]", encoding="utf-8")

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(body_path)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.INVALID_HAND_SCHEMA,
        Schema3Phase.VALIDATE,
    )
    assert caught.value.file == str(hand_path.resolve())


@pytest.mark.parametrize(
    "reference",
    ["https://example.test/left_hand.json", "../left_hand.json", "C:/left_hand.json"],
)
def test_unsafe_hand_references_are_rejected(tmp_path: Path, reference: str) -> None:
    """Dropping URL, absolute, or traversal checks must fail this test."""
    body_path = write_valid_sample(tmp_path / "ASL_A")
    rewrite_left_reference(body_path, reference)

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(body_path)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.UNSAFE_FILE_REFERENCE,
        Schema3Phase.LOAD,
    )


def test_symlink_escape_is_rejected(tmp_path: Path) -> None:
    """A loader that checks only lexical paths must fail this test."""
    sample = tmp_path / "ASL_A"
    outside = tmp_path / "outside.json"
    write_valid_hand(outside, "left")
    body_path = write_valid_sample(sample)
    create_file_symlink_or_skip(sample / "left_link.json", outside)
    rewrite_left_reference(body_path, "left_link.json")

    with pytest.raises(Schema3Error) as caught:
        load_raw_sample(sample)

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.UNSAFE_FILE_REFERENCE,
        Schema3Phase.LOAD,
    )


@pytest.mark.skipif(sys.platform != "win32", reason="directory junctions are Windows-specific")
def test_directory_junction_escape_is_rejected(tmp_path: Path) -> None:
    """A resolver that ignores Windows reparse points must fail this test."""
    sample = tmp_path / "ASL_A"
    outside_directory = tmp_path / "outside"
    outside_directory.mkdir()
    write_valid_hand(outside_directory / "left_hand.json", "left")
    body_path = write_valid_sample(sample)
    junction = sample / "outside_link"
    create_directory_junction(junction, outside_directory)
    try:
        rewrite_left_reference(body_path, "outside_link/left_hand.json")

        with pytest.raises(Schema3Error) as caught:
            load_raw_sample(sample)
    finally:
        junction.rmdir()

    assert (caught.value.code, caught.value.phase) == (
        Schema3ErrorCode.UNSAFE_FILE_REFERENCE,
        Schema3Phase.LOAD,
    )


def test_file_symlink_factory_surfaces_unexpected_os_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unexpected symlink-creation failures must not be hidden by a skip."""
    def raise_unexpected_os_error(self: Path, target: Path) -> None:
        raise OSError(5, "simulated I/O error")

    def fail_if_skipped(message: str) -> None:
        raise AssertionError(f"unexpected skip: {message}")

    monkeypatch.setattr(Path, "symlink_to", raise_unexpected_os_error)
    monkeypatch.setattr(factories.pytest, "skip", fail_if_skipped)

    with pytest.raises(OSError, match="simulated I/O error"):
        create_file_symlink_or_skip(tmp_path / "link.json", tmp_path / "target.json")
