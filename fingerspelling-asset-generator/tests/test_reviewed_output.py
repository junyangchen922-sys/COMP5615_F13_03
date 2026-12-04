from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import (
    BODY_ID_TO_FIELD,
    Schema3Error,
    Schema3ErrorCode,
    Vec3,
    default_sign_skeleton,
    documents_from_skeleton,
    load_sign_skeleton,
)

import fingerspelling_asset_generator.reviewed_output as reviewed_output
from fingerspelling_asset_generator.joint_editor import (
    ALL_JOINTS,
    JointComponent,
    JointEditSession,
    JointRef,
    joint_position,
)
from fingerspelling_asset_generator.reviewed_output import (
    ReviewedOutputError,
    ReviewedSaveRequest,
    save_reviewed_version,
    validate_reviewed_skeleton,
)

FIXED_TIME = datetime(2026, 9, 5, 15, 30, tzinfo=timezone(timedelta(hours=10)))


def write_original_sample(
    root: Path, *, metadata: dict[str, object] | None = None
) -> Path:
    source = root / "ASL_A"
    documents = documents_from_skeleton(
        default_sign_skeleton("ASL", "A"), metadata=metadata
    )
    write_schema3_sample(documents, source)
    return source


def edited_skeleton():
    skeleton = default_sign_skeleton("ASL", "A")
    landmarks = list(skeleton.left_hand.landmarks)
    fingertip = landmarks[8]
    landmarks[8] = Vec3(fingertip.x + 0.001, fingertip.y, fingertip.z)
    return replace(
        skeleton,
        left_hand=replace(skeleton.left_hand, landmarks=tuple(landmarks)),
    )


def save_with_fixed_clock(source: Path, *, suffix=lambda: "abcd1234"):
    return save_reviewed_version(
        ReviewedSaveRequest(source, edited_skeleton(), 1),
        clock=lambda: FIXED_TIME,
        suffix=suffix,
    )


def test_save_reviewed_creates_valid_sibling_and_preserves_source(tmp_path: Path) -> None:
    source = write_original_sample(
        tmp_path,
        metadata={"backend": "mediapipe", "review": {"status": "unreviewed"}},
    )
    before = {path.name: path.read_bytes() for path in source.iterdir()}
    request = ReviewedSaveRequest(source, edited_skeleton(), 2)

    saved = save_reviewed_version(
        request,
        clock=lambda: FIXED_TIME,
        suffix=lambda: "abcd1234",
    )

    assert saved.output_dir == tmp_path / f"{source.name}_reviewed_20260905_153000"
    assert saved.skeleton == request.skeleton
    assert load_sign_skeleton(saved.output_dir) == request.skeleton
    assert {path.name: path.read_bytes() for path in source.iterdir()} == before
    metadata = json.loads(
        (saved.output_dir / "body.json").read_text(encoding="utf-8")
    )["metadata"]
    review = metadata["review"]
    timestamp = datetime.fromisoformat(review["reviewed_at"])
    assert set(metadata) == {"backend", "review"}
    assert metadata["backend"] == "mediapipe"
    assert {key: value for key, value in review.items() if key != "reviewed_at"} == {
        "status": "reviewed",
        "source_sample_id": source.name,
        "editor": "fingerspelling-asset-generator",
        "edit_count": 2,
    }
    assert timestamp.tzinfo is not None
    assert timestamp.utcoffset() is not None
    assert timestamp == FIXED_TIME
    assert not list(tmp_path.glob(".*.reservation"))


def test_save_uses_one_clock_read_for_name_and_review_metadata(tmp_path: Path) -> None:
    source = write_original_sample(tmp_path)
    times = iter(
        (
            FIXED_TIME,
            FIXED_TIME + timedelta(seconds=1),
        )
    )
    calls = 0

    def changing_clock() -> datetime:
        nonlocal calls
        calls += 1
        return next(times)

    saved = save_reviewed_version(
        ReviewedSaveRequest(source, edited_skeleton(), 1), clock=changing_clock
    )

    metadata = json.loads(
        (saved.output_dir / "body.json").read_text(encoding="utf-8")
    )["metadata"]["review"]
    timestamp = datetime.fromisoformat(metadata["reviewed_at"])
    assert calls == 1
    assert saved.output_dir.name.endswith("20260905_153000")
    assert timestamp.tzinfo is not None
    assert timestamp.utcoffset() is not None
    assert timestamp == FIXED_TIME


@pytest.mark.parametrize("value", [None, "0", True, float("nan"), float("inf"), -float("inf")])
def test_validate_reviewed_skeleton_returns_first_schema_error(value) -> None:
    skeleton = default_sign_skeleton("ASL", "A")
    invalid = replace(
        skeleton,
        body=replace(skeleton.body, left_wrist=Vec3(value, 0.0, 0.0)),
    )

    error = validate_reviewed_skeleton(invalid)

    assert error is not None
    assert error.code is Schema3ErrorCode.INVALID_COORDINATE


def test_validate_reviewed_skeleton_returns_none_when_valid() -> None:
    assert validate_reviewed_skeleton(edited_skeleton()) is None


@pytest.mark.parametrize("ref", ALL_JOINTS)
@pytest.mark.parametrize("axis", ["x", "y", "z"])
@pytest.mark.parametrize("value", [-5.0001, 5.0001])
def test_editor_bounds_check_every_joint_and_axis(ref, axis, value) -> None:
    skeleton = default_sign_skeleton("ASL", "A")
    point = replace(joint_position(skeleton, ref), **{axis: value})
    if ref.component is JointComponent.BODY:
        invalid = replace(skeleton, body=replace(
            skeleton.body, **{BODY_ID_TO_FIELD[ref.landmark_id]: point}
        ))
    else:
        side = ref.component.value
        hand = getattr(skeleton, side)
        points = list(hand.landmarks)
        points[ref.landmark_id] = point
        invalid = replace(skeleton, **{side: replace(hand, landmarks=tuple(points))})

    error = validate_reviewed_skeleton(invalid)

    assert error is not None
    assert error.code is Schema3ErrorCode.INVALID_COORDINATE
    assert error.actual == value
    assert error.file == f"{ref.component.value}.json"
    assert error.field_path is not None and error.field_path.endswith(f".{axis}")


@pytest.mark.parametrize("value", [-5.0, 5.0])
@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_editor_bounds_include_exact_limits(axis, value) -> None:
    session = JointEditSession(default_sign_skeleton("ASL", "A"))
    ref = JointRef(JointComponent.LEFT_HAND, 8)
    session.move_to(ref, replace(joint_position(session.current, ref), **{axis: value}))
    assert validate_reviewed_skeleton(session.current) is None


@pytest.mark.parametrize("wrist_x", [-4.99, 4.99])
def test_reviewed_save_rejects_descendant_overflow_before_reserving_output(
    tmp_path, monkeypatch, wrist_x,
) -> None:
    source = write_original_sample(tmp_path)
    before = {path.name: path.read_bytes() for path in source.iterdir()}
    session = JointEditSession(load_sign_skeleton(source))
    session.move_to(JointRef(JointComponent.BODY, 15), Vec3(wrist_x, 0.38, -0.1))
    assert session.current.body.left_wrist.x == pytest.approx(wrist_x)
    assert any(abs(point.x) > 5 for point in session.current.left_hand.landmarks)

    def unexpected_reservation(*args, **kwargs):
        pytest.fail("invalid reviewed candidates must be rejected before output reservation")

    monkeypatch.setattr(reviewed_output, "_reserve_output_directory", unexpected_reservation)
    with pytest.raises(ReviewedOutputError) as caught:
        save_reviewed_version(ReviewedSaveRequest(source, session.current, session.edit_count))
    assert isinstance(caught.value.cause, Schema3Error)
    assert caught.value.cause.code is Schema3ErrorCode.INVALID_COORDINATE
    assert list(tmp_path.iterdir()) == [source]
    assert {path.name: path.read_bytes() for path in source.iterdir()} == before


def test_failed_strict_reload_removes_new_reviewed_directory(tmp_path: Path) -> None:
    source = write_original_sample(tmp_path)
    failure = ValueError("broken")

    with pytest.raises(ReviewedOutputError, match="reload") as caught:
        save_reviewed_version(
            ReviewedSaveRequest(source, edited_skeleton(), 1),
            clock=lambda: FIXED_TIME,
            loader=lambda path: (_ for _ in ()).throw(failure),
        )

    expected = tmp_path / f"{source.name}_reviewed_20260905_153000"
    assert caught.value.path == expected
    assert caught.value.cause is failure
    assert not list(tmp_path.glob(f"{source.name}_reviewed_*"))
    assert not list(tmp_path.glob(".*.reservation"))


def test_failed_writer_removes_only_its_partial_output(tmp_path: Path) -> None:
    source = write_original_sample(tmp_path)
    before = {path.name: path.read_bytes() for path in source.iterdir()}
    failure = OSError("disk full")

    def failing_writer(documents, output_dir: Path) -> Path:
        (output_dir / "partial.json").write_text("partial", encoding="utf-8")
        raise failure

    with pytest.raises(ReviewedOutputError, match="write") as caught:
        save_reviewed_version(
            ReviewedSaveRequest(source, edited_skeleton(), 1),
            clock=lambda: FIXED_TIME,
            writer=failing_writer,
        )

    expected = tmp_path / f"{source.name}_reviewed_20260905_153000"
    assert caught.value.path == expected
    assert caught.value.cause is failure
    assert not expected.exists()
    assert {path.name: path.read_bytes() for path in source.iterdir()} == before
    assert not list(tmp_path.glob(".*.reservation"))


def test_cleanup_failure_preserves_original_error_and_reports_remaining_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write_original_sample(tmp_path)
    reload_failure = ValueError("broken reload")
    cleanup_failure = PermissionError("file is in use")

    def fail_cleanup(output_dir: Path, source_dir: Path) -> None:
        raise cleanup_failure

    monkeypatch.setattr(reviewed_output, "_remove_new_output", fail_cleanup)

    with pytest.raises(ReviewedOutputError, match="cleanup failed") as caught:
        save_reviewed_version(
            ReviewedSaveRequest(source, edited_skeleton(), 1),
            clock=lambda: FIXED_TIME,
            loader=lambda path: (_ for _ in ()).throw(reload_failure),
        )

    expected = tmp_path / f"{source.name}_reviewed_20260905_153000"
    assert caught.value.path == expected
    assert caught.value.cause is reload_failure
    assert caught.value.cleanup_error is cleanup_failure
    assert caught.value.remaining_path == expected
    assert str(expected).casefold() in str(caught.value).casefold()
    assert expected.is_dir()
    assert not list(tmp_path.glob(".*.reservation"))


def test_name_collision_uses_suffix_without_touching_existing_directory(
    tmp_path: Path,
) -> None:
    source = write_original_sample(tmp_path)
    occupied = tmp_path / f"{source.name}_reviewed_20260905_153000"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("keep", encoding="utf-8")

    saved = save_with_fixed_clock(source, suffix=lambda: "abcd1234")

    assert saved.output_dir.name.endswith("_abcd1234")
    assert (occupied / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert not list(tmp_path.glob(".*.reservation"))


def test_review_preserves_image_observations_after_planar_correction(tmp_path: Path) -> None:
    from tests.schema3.test_planar_layout import build

    documents = build()
    source = tmp_path / "source"
    write_schema3_sample(documents, source)
    original_bytes = (source / "body.json").read_bytes()
    session = JointEditSession(load_sign_skeleton(source))
    session.move_by(JointRef(JointComponent.LEFT_HAND, 0), Vec3(0.001, 0, 0))
    result = save_reviewed_version(ReviewedSaveRequest(source, session.current, session.edit_count))
    reviewed = json.loads((result.output_dir / "body.json").read_text(encoding="utf-8"))
    assert reviewed["metadata"]["image_observations"] == documents.body["metadata"][
        "image_observations"
    ]
    assert reviewed["metadata"]["review"]["edit_count"] == 1
    assert (source / "body.json").read_bytes() == original_bytes
    assert result.skeleton == session.current
