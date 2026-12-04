"""Transactional, non-destructive persistence for reviewed skeletons."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from pathlib import Path
from uuid import uuid4

from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import (
    RawSchema3Sample,
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    SignSkeleton,
    documents_from_skeleton,
    load_sign_skeleton,
    validate_raw_sample,
)
from cv_experiment.schema3.loader import load_raw_sample

from .joint_editor import EDITOR_COORDINATE_LIMIT_M


@dataclass(frozen=True, slots=True)
class ReviewedSaveRequest:
    """Inputs required to persist one reviewed skeleton."""

    source_dir: Path
    skeleton: SignSkeleton
    edit_count: int


@dataclass(frozen=True, slots=True)
class ReviewedSaveResult:
    """The committed output path and its strictly reloaded skeleton."""

    output_dir: Path
    skeleton: SignSkeleton


class ReviewedOutputError(RuntimeError):
    """Stable UI-facing error raised when reviewed persistence fails."""

    def __init__(
        self,
        message: str,
        path: Path,
        cause: BaseException,
        *,
        cleanup_error: BaseException | None = None,
        remaining_path: Path | None = None,
    ) -> None:
        self.path = path
        self.cause = cause
        self.cleanup_error = cleanup_error
        self.remaining_path = remaining_path
        details = f"{message}: {path}: {cause}"
        if cleanup_error is not None:
            details += f"; cleanup failed: {cleanup_error}"
        if remaining_path is not None:
            details += f"; reviewed output remains at {remaining_path}"
        super().__init__(details)


@dataclass(frozen=True, slots=True)
class _OutputReservation:
    output_dir: Path
    lock_dir: Path


def validate_reviewed_skeleton(skeleton: SignSkeleton) -> Schema3Error | None:
    """Check every editor coordinate, then apply the strict Schema 3.0 rules."""
    documents = documents_from_skeleton(skeleton)
    for file, landmarks, prefix in (
        ("body.json", documents.body["body"]["landmarks"], "body.landmarks"),
        ("left_hand.json", documents.left_hand["landmarks"], "landmarks"),
        ("right_hand.json", documents.right_hand["landmarks"], "landmarks"),
    ):
        for index, landmark in enumerate(landmarks):
            for axis in ("x", "y", "z"):
                value = landmark[axis]
                if (
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    or abs(value) > EDITOR_COORDINATE_LIMIT_M or not isfinite(value)
                ):
                    return Schema3Error(
                        phase=Schema3Phase.VALIDATE,
                        code=Schema3ErrorCode.INVALID_COORDINATE,
                        message="editor coordinate must be finite and within the input range",
                        file=file,
                        field_path=f"{prefix}[{index}].{axis}",
                        expected=f"[-{EDITOR_COORDINATE_LIMIT_M}, {EDITOR_COORDINATE_LIMIT_M}] m",
                        actual=value,
                    )
    try:
        validate_raw_sample(RawSchema3Sample(Path("."), documents))
    except Schema3Error as error:
        return error
    return None


def save_reviewed_version(
    request: ReviewedSaveRequest,
    *,
    clock: Callable[[], datetime] = datetime.now,
    suffix: Callable[[], str] = lambda: uuid4().hex[:8],
    writer: Callable[..., Path] = write_schema3_sample,
    loader: Callable[[Path], SignSkeleton] = load_sign_skeleton,
) -> ReviewedSaveResult:
    """Save a reviewed sibling without modifying the source sample."""
    validation_error = validate_reviewed_skeleton(request.skeleton)
    if validation_error is not None:
        raise ReviewedOutputError(
            "Could not validate reviewed output", request.source_dir, validation_error
        ) from validation_error
    reviewed_at = clock()
    source = load_raw_sample(request.source_dir)
    source_metadata = source.documents.body.get("metadata", {})
    metadata = dict(source_metadata) if isinstance(source_metadata, Mapping) else {}
    metadata["review"] = {
        "status": "reviewed",
        "source_sample_id": source.sample_directory.name,
        "reviewed_at": reviewed_at.astimezone().isoformat(),
        "editor": "fingerspelling-asset-generator",
        "edit_count": request.edit_count,
    }
    documents = documents_from_skeleton(request.skeleton, metadata=metadata)
    reservation = _reserve_output_directory(
        source.sample_directory,
        reviewed_at.strftime("%Y%m%d_%H%M%S"),
        suffix,
    )
    try:
        try:
            writer(documents, reservation.output_dir)
        except Exception as error:
            wrapped = _failure_after_cleanup(
                "Could not write reviewed output",
                reservation.output_dir,
                source.sample_directory,
                error,
            )
            raise wrapped from error
        try:
            reloaded = loader(reservation.output_dir)
        except Exception as error:
            wrapped = _failure_after_cleanup(
                "Could not reload reviewed output",
                reservation.output_dir,
                source.sample_directory,
                error,
            )
            raise wrapped from error
        return ReviewedSaveResult(reservation.output_dir, reloaded)
    finally:
        _release_reservation(reservation)


def _reserve_output_directory(
    source_dir: Path,
    timestamp: str,
    suffix: Callable[[], str],
) -> _OutputReservation:
    parent = source_dir.parent
    base_name = f"{source_dir.name}_reviewed_{timestamp}"
    for attempt in range(101):
        name = base_name if attempt == 0 else f"{base_name}_{suffix()}"
        output_dir = parent / name
        lock_dir = parent / f".{name}.reservation"
        try:
            lock_dir.mkdir()
        except FileExistsError:
            continue
        except OSError as error:
            raise ReviewedOutputError(
                "Could not reserve reviewed output directory", lock_dir, error
            ) from error
        try:
            output_dir.mkdir()
        except FileExistsError:
            _release_reservation(_OutputReservation(output_dir, lock_dir))
            continue
        except OSError as error:
            _release_reservation(_OutputReservation(output_dir, lock_dir))
            raise ReviewedOutputError(
                "Could not create reviewed output directory", output_dir, error
            ) from error
        return _OutputReservation(output_dir, lock_dir)
    raise ReviewedOutputError(
        "Could not allocate a unique reviewed output directory",
        parent,
        FileExistsError(base_name),
    )


def _release_reservation(reservation: _OutputReservation) -> None:
    try:
        reservation.lock_dir.rmdir()
    except OSError:
        pass


def _remove_new_output(output_dir: Path, source_dir: Path) -> None:
    """Remove only an owned, direct sibling created for this save attempt."""
    if not output_dir.exists():
        return
    parent = source_dir.parent.resolve(strict=True)
    source = source_dir.resolve(strict=True)
    target = output_dir.resolve(strict=True)
    expected = parent / output_dir.name
    if target.parent != parent or target == source or target != expected:
        raise ReviewedOutputError(
            "Refused unsafe reviewed output cleanup",
            output_dir,
            ValueError("cleanup target is not a new direct sibling"),
        )
    if output_dir.is_dir():
        shutil.rmtree(output_dir)
    else:
        output_dir.unlink()


def _failure_after_cleanup(
    message: str,
    output_dir: Path,
    source_dir: Path,
    cause: BaseException,
) -> ReviewedOutputError:
    cleanup_error: BaseException | None = None
    try:
        _remove_new_output(output_dir, source_dir)
    except Exception as error:
        cleanup_error = error
    try:
        output_remains = output_dir.exists()
    except OSError as error:
        cleanup_error = cleanup_error or error
        output_remains = True
    return ReviewedOutputError(
        message,
        output_dir,
        cause,
        cleanup_error=cleanup_error,
        remaining_path=output_dir if output_remains else None,
    )
