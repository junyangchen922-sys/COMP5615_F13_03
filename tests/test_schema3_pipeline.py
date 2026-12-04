from __future__ import annotations

import json
import os
import shutil
import warnings
from copy import deepcopy
from pathlib import Path

import cv2
import numpy as np
import pytest

import cv_experiment
import cv_experiment.pipeline as pipeline
from cv_experiment.estimators.base import (
    EstimationResult,
    PoseEstimationResult,
)
from cv_experiment.pipeline import (
    SignDetector,
    convert_dataset,
    detect_image,
    write_schema3_sample,
)
from cv_experiment.schema3 import (
    DataStatus,
    Schema3Documents,
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    build_schema3_documents,
    load_sign_skeleton,
)

from .schema3.factories import (
    create_directory_junction,
    detected_pose,
    no_hands,
    no_pose,
    two_hands,
)


class FakeHandEstimator:
    def __init__(self, result: EstimationResult) -> None:
        self.result = result
        self.images: list[np.ndarray] = []
        self.close_calls = 0

    def estimate(self, rgb_image: np.ndarray) -> EstimationResult:
        self.images.append(rgb_image)
        return self.result

    def close(self) -> None:
        self.close_calls += 1


class FakePoseEstimator:
    def __init__(self, result: PoseEstimationResult) -> None:
        self.result = result
        self.images: list[np.ndarray] = []
        self.close_calls = 0

    def estimate(self, rgb_image: np.ndarray) -> PoseEstimationResult:
        self.images.append(rgb_image)
        return self.result

    def close(self) -> None:
        self.close_calls += 1


class RaisingHandEstimator(FakeHandEstimator):
    def __init__(self, error: Exception) -> None:
        super().__init__(no_hands())
        self.error = error

    def estimate(self, rgb_image: np.ndarray) -> EstimationResult:
        self.images.append(rgb_image)
        raise self.error


class CloseFailingHandEstimator(FakeHandEstimator):
    def __init__(self, result: EstimationResult, error: BaseException) -> None:
        super().__init__(result)
        self.error = error

    def close(self) -> None:
        self.close_calls += 1
        raise self.error


class RaisingAndCloseFailingHandEstimator(RaisingHandEstimator):
    def __init__(
        self, inference_error: Exception, close_error: BaseException
    ) -> None:
        super().__init__(inference_error)
        self.close_error = close_error

    def close(self) -> None:
        self.close_calls += 1
        raise self.close_error


def write_test_image(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = np.zeros((16, 16, 3), dtype=np.uint8)
    image[:, :] = (10, 20, 30)
    assert cv2.imwrite(str(path), image)
    return path


def write_unicode_test_image(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = np.zeros((16, 16, 3), dtype=np.uint8)
    image[:, :] = (10, 20, 30)
    encoded, contents = cv2.imencode(path.suffix, image)
    assert encoded
    contents.tofile(path)
    return path


def create_one_image_dataset(root: Path, class_name: str = "A") -> Path:
    write_test_image(root / class_name / f"{class_name}0.png")
    return root


def test_sign_detector_runs_both_estimators_on_one_rgb_image(tmp_path: Path) -> None:
    image_path = write_test_image(tmp_path / "A.png")
    hands = FakeHandEstimator(two_hands())
    pose = FakePoseEstimator(detected_pose())
    detector = SignDetector(hands, pose)

    documents = detector.detect(
        image_path=image_path,
        sign_language="ASL",
        symbol="A",
    )

    assert len(hands.images) == len(pose.images) == 1
    assert hands.images[0] is pose.images[0]
    assert hands.images[0][0, 0].tolist() == [30, 20, 10]
    assert documents.body["body"]["data_status"] == "detected"  # type: ignore[index]
    assert documents.left_hand["data_status"] == "detected"
    assert documents.right_hand["data_status"] == "detected"


def test_read_rgb_image_supports_unicode_path_without_imread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_path = write_unicode_test_image(tmp_path / "图片 文件" / "手势.png")

    def fail_imread(*_args: object, **_kwargs: object) -> None:
        pytest.fail("cv2.imread is not Unicode-safe on Windows")

    monkeypatch.setattr(cv2, "imread", fail_imread)

    rgb = pipeline._read_rgb_image(image_path)

    assert rgb.shape == (16, 16, 3)
    assert rgb[0, 0].tolist() == [30, 20, 10]


def test_sign_detector_decode_failure_is_typed_and_value_error_compatible(
    tmp_path: Path,
) -> None:
    image_path = tmp_path / "corrupt.png"
    image_path.write_bytes(b"not an image")
    hands = FakeHandEstimator(no_hands())
    pose = FakePoseEstimator(no_pose())

    with pytest.raises(pipeline.ImageDecodeError) as caught:
        with SignDetector(hands, pose) as detector:
            detector.detect(image_path, sign_language="ASL", symbol="A")

    assert isinstance(caught.value, ValueError)
    assert hands.close_calls == pose.close_calls == 1


def test_sign_detector_closes_both_estimators_once() -> None:
    hands = FakeHandEstimator(no_hands())
    pose = FakePoseEstimator(no_pose())

    with SignDetector(hands, pose):
        pass

    assert hands.close_calls == 1
    assert pose.close_calls == 1


def test_context_unwind_preserves_inference_error_when_close_fails(
    tmp_path: Path,
) -> None:
    inference_error = RuntimeError("inference failed")
    close_error = OSError("Hand close failed")
    hands = RaisingAndCloseFailingHandEstimator(inference_error, close_error)
    pose = FakePoseEstimator(no_pose())
    detector = SignDetector(hands, pose)

    with pytest.raises(RuntimeError) as caught:
        with detector:
            detector.detect(
                write_test_image(tmp_path / "A.png"),
                sign_language="ASL",
                symbol="A",
            )

    assert caught.value is inference_error
    assert caught.value.__dict__["cleanup_error"] is close_error
    assert pose.close_calls == 1


def test_close_failure_surfaces_without_active_inference_error() -> None:
    close_error = OSError("Hand close failed")
    hands = CloseFailingHandEstimator(no_hands(), close_error)
    pose = FakePoseEstimator(no_pose())

    with pytest.raises(OSError) as caught:
        with SignDetector(hands, pose):
            pass

    assert caught.value is close_error
    assert hands.close_calls == pose.close_calls == 1


def test_pose_setup_error_is_preserved_when_hand_cleanup_also_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_error = RuntimeError("Pose construction failed")
    cleanup_error = OSError("Hand close failed")
    hands = CloseFailingHandEstimator(no_hands(), cleanup_error)

    monkeypatch.setattr(pipeline, "create_estimator", lambda *args, **kwargs: hands)

    def fail_pose_setup(_model_path: Path) -> FakePoseEstimator:
        raise setup_error

    monkeypatch.setattr(pipeline, "MediaPipePoseEstimator", fail_pose_setup)

    with pytest.raises(RuntimeError) as caught:
        detect_image(
            tmp_path / "unused.png",
            tmp_path / "hand.task",
            tmp_path / "pose.task",
            sign_language="ASL",
            symbol="A",
        )

    assert caught.value is setup_error
    assert caught.value.__dict__["cleanup_error"] is cleanup_error
    assert hands.close_calls == 1


def test_write_schema3_sample_writes_three_valid_files(tmp_path: Path) -> None:
    image_path = write_test_image(tmp_path / "A.png")
    detector = SignDetector(
        FakeHandEstimator(two_hands()), FakePoseEstimator(detected_pose())
    )
    documents = detector.detect(
        image_path=image_path,
        sign_language="ASL",
        symbol="A",
    )

    body_path = write_schema3_sample(documents, tmp_path / "renamed-directory")
    skeleton = load_sign_skeleton(body_path)

    assert body_path == tmp_path / "renamed-directory" / "body.json"
    assert (skeleton.sign_language, skeleton.symbol) == ("ASL", "A")
    assert skeleton.body.data_status is DataStatus.DETECTED
    assert sorted(path.name for path in body_path.parent.iterdir()) == [
        "body.json",
        "left_hand.json",
        "right_hand.json",
    ]
    assert documents.body["hands"] == {
        "left": {"file": "left_hand.json"},
        "right": {"file": "right_hand.json"},
    }


@pytest.mark.parametrize(
    ("hand_result", "pose_result", "statuses"),
    [
        (two_hands(), detected_pose(), ("detected", "detected", "detected")),
        (two_hands(), no_pose(), ("default", "detected", "detected")),
        (no_hands(), detected_pose(), ("detected", "default", "default")),
        (no_hands(), no_pose(), ("default", "default", "default")),
    ],
)
def test_pipeline_always_emits_complete_component_statuses(
    tmp_path: Path,
    hand_result: EstimationResult,
    pose_result: PoseEstimationResult,
    statuses: tuple[str, str, str],
) -> None:
    detector = SignDetector(
        FakeHandEstimator(hand_result), FakePoseEstimator(pose_result)
    )

    documents = detector.detect(
        write_test_image(tmp_path / "A.png"),
        sign_language="ASL",
        symbol="A",
    )

    assert (
        documents.body["body"]["data_status"],  # type: ignore[index]
        documents.left_hand["data_status"],
        documents.right_hand["data_status"],
    ) == statuses


def test_writer_rejects_invalid_documents_without_creating_a_partial_sample(
    tmp_path: Path,
) -> None:
    valid = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="A"
    )
    invalid_left = dict(valid.left_hand)
    invalid_left["handedness"] = "right"
    invalid = Schema3Documents(valid.body, invalid_left, valid.right_hand)
    output_dir = tmp_path / "sample"

    with pytest.raises(Schema3Error):
        write_schema3_sample(invalid, output_dir)

    assert not output_dir.exists()


def test_nonfinite_json_failure_leaves_existing_sample_unchanged(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    write_schema3_sample(old, output_dir)
    original = {
        path.name: path.read_bytes() for path in output_dir.iterdir() if path.is_file()
    }
    invalid_body = deepcopy(dict(old.body))
    invalid_body["body"]["landmarks"][0]["x"] = float("nan")
    invalid = Schema3Documents(invalid_body, old.left_hand, old.right_hand)

    with pytest.raises(Schema3Error):
        write_schema3_sample(invalid, output_dir)

    assert {
        path.name: path.read_bytes() for path in output_dir.iterdir() if path.is_file()
    } == original


def test_replacement_failure_rolls_back_all_files_and_cleans_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="BSL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    real_replace = Path.replace

    def fail_directory_commit(source: Path, target: Path) -> Path:
        if ".staging-" in source.name and target == output_dir:
            raise OSError("simulated directory replacement failure")
        return real_replace(source, target)

    monkeypatch.setattr(Path, "replace", fail_directory_commit)

    with pytest.raises(OSError, match="simulated directory replacement failure"):
        write_schema3_sample(new, output_dir)

    assert load_sign_skeleton(output_dir).symbol == "old"
    assert not list(tmp_path.glob(".sample.staging-*"))
    assert not list(tmp_path.glob(".sample.backup-*"))


def test_first_write_failure_removes_partial_files_and_new_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    documents = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="A"
    )
    real_replace = Path.replace

    def fail_directory_commit(source: Path, target: Path) -> Path:
        if ".staging-" in source.name and target == output_dir:
            raise OSError("simulated initial directory replacement failure")
        return real_replace(source, target)

    monkeypatch.setattr(Path, "replace", fail_directory_commit)

    with pytest.raises(OSError, match="simulated initial directory replacement failure"):
        write_schema3_sample(documents, output_dir)

    assert not output_dir.exists()
    assert not list(tmp_path.glob(".sample.staging-*"))


def test_writer_honors_safe_custom_hand_references(tmp_path: Path) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    write_schema3_sample(old, output_dir)
    new = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="BSL", symbol="new"
    )
    custom_body = deepcopy(dict(new.body))
    custom_body["hands"]["left"]["file"] = "hands/anatomical_left.json"
    custom_body["hands"]["right"]["file"] = "hands/anatomical_right.json"
    custom = Schema3Documents(custom_body, new.left_hand, new.right_hand)

    body_path = write_schema3_sample(custom, output_dir)
    skeleton = load_sign_skeleton(body_path)

    assert skeleton.symbol == "new"
    assert skeleton.left_hand.data_status is DataStatus.DETECTED
    assert skeleton.right_hand.data_status is DataStatus.DETECTED
    assert (output_dir / "hands" / "anatomical_left.json").is_file()
    assert (output_dir / "hands" / "anatomical_right.json").is_file()
    assert not (output_dir / "left_hand.json").exists()
    assert not (output_dir / "right_hand.json").exists()


@pytest.mark.parametrize(
    ("left_reference", "right_reference"),
    [
        ("../left.json", "right.json"),
        ("body.json", "right.json"),
        ("same.json", "same.json"),
        ("body.json/left.json", "right.json"),
        ("hands.json", "hands.json/right.json"),
    ],
)
def test_writer_rejects_unsafe_or_colliding_hand_references(
    tmp_path: Path, left_reference: str, right_reference: str
) -> None:
    valid = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="A"
    )
    body = deepcopy(dict(valid.body))
    body["hands"]["left"]["file"] = left_reference
    body["hands"]["right"]["file"] = right_reference

    with pytest.raises(Schema3Error) as caught:
        write_schema3_sample(
            Schema3Documents(body, valid.left_hand, valid.right_hand),
            tmp_path / "sample",
        )

    assert caught.value.code is Schema3ErrorCode.UNSAFE_FILE_REFERENCE
    assert not (tmp_path / "sample").exists()


def test_writer_rejects_non_dedicated_target_without_mutation(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="BSL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    (output_dir / "preview.png").write_bytes(b"preview")
    (output_dir / "notes").write_text("keep me", encoding="utf-8")
    before = {
        path.relative_to(output_dir): path.read_bytes()
        for path in output_dir.rglob("*")
        if path.is_file()
    }

    with pytest.raises(ValueError, match="dedicated Schema 3 sample"):
        write_schema3_sample(new, output_dir)

    after = {
        path.relative_to(output_dir): path.read_bytes()
        for path in output_dir.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert load_sign_skeleton(output_dir).symbol == "old"
    assert not list(tmp_path.glob(".sample.staging-*"))


def test_writer_rejects_unsafe_existing_body_reference_without_mutation(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="BSL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    existing_body = deepcopy(dict(old.body))
    existing_body["hands"]["left"]["file"] = "file:left.json"
    (output_dir / "body.json").write_text(
        json.dumps(existing_body), encoding="utf-8"
    )
    (output_dir / "left_hand.json").unlink()
    before = {
        path.relative_to(output_dir): path.read_bytes()
        for path in output_dir.rglob("*")
        if path.is_file()
    }

    with pytest.raises(ValueError, match="unsafe Hand file reference"):
        write_schema3_sample(new, output_dir)

    after = {
        path.relative_to(output_dir): path.read_bytes()
        for path in output_dir.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert not list(tmp_path.glob(".sample.staging-*"))


@pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows-specific")
def test_writer_rejects_junction_output_target_before_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backing_dir = tmp_path / "backing"
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="BSL", symbol="new"
    )
    write_schema3_sample(old, backing_dir)
    create_directory_junction(output_dir, backing_dir)

    def mutation_tripwire(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("writer reached directory mutation")

    monkeypatch.setattr(pipeline, "_commit_staged_directory", mutation_tripwire)
    try:
        with pytest.raises(ValueError, match="dedicated Schema 3 sample"):
            write_schema3_sample(new, output_dir)
    finally:
        output_dir.rmdir()

    assert load_sign_skeleton(backing_dir).symbol == "old"
    assert not list(tmp_path.glob(".sample.staging-*"))


@pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows-specific")
def test_writer_rejects_descendant_junction_before_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    outside_hands = tmp_path / "outside-hands"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    old_body = deepcopy(dict(old.body))
    old_body["hands"]["left"]["file"] = "hands/left.json"
    old_body["hands"]["right"]["file"] = "hands/right.json"
    write_schema3_sample(
        Schema3Documents(old_body, old.left_hand, old.right_hand), output_dir
    )
    (output_dir / "hands").replace(outside_hands)
    junction = output_dir / "hands"
    create_directory_junction(junction, outside_hands)
    new = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="BSL", symbol="new"
    )
    outside_before = {
        path.name: path.read_bytes() for path in outside_hands.iterdir()
    }

    def mutation_tripwire(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("writer reached directory mutation")

    monkeypatch.setattr(pipeline, "_commit_staged_directory", mutation_tripwire)
    try:
        with pytest.raises(ValueError, match="unrelated entries"):
            write_schema3_sample(new, output_dir)
    finally:
        junction.rmdir()

    assert {
        path.name: path.read_bytes() for path in outside_hands.iterdir()
    } == outside_before
    assert not list(tmp_path.glob(".sample.staging-*"))


def test_staging_write_failure_preserves_existing_target_and_cleans_residue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        two_hands(), detected_pose(), sign_language="BSL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    real_open = Path.open

    def fail_right_open(
        path: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ):
        if ".staging-" in str(path.parent) and path.name == "right_hand.json":
            raise OSError("simulated staging open failure")
        return real_open(path, mode, buffering, encoding, errors, newline)

    monkeypatch.setattr(Path, "open", fail_right_open)

    with pytest.raises(OSError, match="simulated staging open failure"):
        write_schema3_sample(new, output_dir)

    monkeypatch.undo()
    assert load_sign_skeleton(output_dir).symbol == "old"
    assert not list(tmp_path.glob(".sample.staging-*"))


def test_failed_restore_retains_backup_and_surfaces_both_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    commit_error = OSError("commit failed")
    restore_error = OSError("restore failed")
    real_replace = Path.replace

    def fail_commit_and_restore(source: Path, target: Path) -> Path:
        if ".staging-" in source.name and target == output_dir:
            raise commit_error
        if ".backup-" in source.name and target == output_dir:
            raise restore_error
        return real_replace(source, target)

    monkeypatch.setattr(Path, "replace", fail_commit_and_restore)

    with pytest.raises(OSError) as caught:
        write_schema3_sample(new, output_dir)

    assert caught.value is commit_error
    assert caught.value.__dict__["rollback_error"] is restore_error
    backups = list(tmp_path.glob(".sample.backup-*"))
    assert len(backups) == 1
    assert load_sign_skeleton(backups[0]).symbol == "old"
    assert not output_dir.exists()


def test_keyboard_interrupt_is_reraised_after_successful_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    interruption = KeyboardInterrupt()
    real_replace = Path.replace

    def interrupt_commit(source: Path, target: Path) -> Path:
        if ".staging-" in source.name and target == output_dir:
            raise interruption
        return real_replace(source, target)

    monkeypatch.setattr(Path, "replace", interrupt_commit)

    with pytest.raises(KeyboardInterrupt) as caught:
        write_schema3_sample(new, output_dir)

    assert caught.value is interruption
    assert load_sign_skeleton(output_dir).symbol == "old"


def test_backup_cleanup_failure_keeps_successful_sample_and_warns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    real_rmtree = shutil.rmtree

    def fail_backup_cleanup(path: str | Path) -> None:
        if ".backup-" in Path(path).name:
            raise OSError("simulated backup cleanup failure")
        real_rmtree(path)

    monkeypatch.setattr(pipeline.shutil, "rmtree", fail_backup_cleanup)

    with pytest.warns(RuntimeWarning, match="recoverable backup"):
        body_path = write_schema3_sample(new, output_dir)

    assert load_sign_skeleton(body_path).symbol == "new"
    backups = list(tmp_path.glob(".sample.backup-*"))
    assert len(backups) == 1
    monkeypatch.undo()
    real_rmtree(backups[0])


def test_cleanup_warning_filter_cannot_turn_committed_sample_into_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "sample"
    old = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="old"
    )
    new = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="new"
    )
    write_schema3_sample(old, output_dir)
    real_rmtree = shutil.rmtree

    def fail_backup_cleanup(path: str | Path) -> None:
        if ".backup-" in Path(path).name:
            raise OSError("simulated backup cleanup failure")
        real_rmtree(path)

    monkeypatch.setattr(pipeline.shutil, "rmtree", fail_backup_cleanup)

    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        body_path = write_schema3_sample(new, output_dir)

    assert load_sign_skeleton(body_path).symbol == "new"
    backup = next(tmp_path.glob(".sample.backup-*"))
    monkeypatch.undo()
    real_rmtree(backup)


def test_detect_image_constructs_configured_hand_and_pose_estimators(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_path = write_test_image(tmp_path / "A.png")
    hand_model = tmp_path / "hand.task"
    pose_model = tmp_path / "pose.task"
    hands = FakeHandEstimator(two_hands())
    pose = FakePoseEstimator(detected_pose())
    hand_calls: list[tuple[object, ...]] = []
    pose_calls: list[Path] = []

    def fake_create_estimator(
        backend: str,
        *,
        model_path: Path,
        hamer_root: Path | None,
        hamer_checkpoint: Path | None,
        device: str,
    ) -> FakeHandEstimator:
        hand_calls.append(
            (backend, model_path, hamer_root, hamer_checkpoint, device)
        )
        return hands

    def fake_pose_estimator(model_path: Path) -> FakePoseEstimator:
        pose_calls.append(model_path)
        return pose

    monkeypatch.setattr(pipeline, "create_estimator", fake_create_estimator)
    monkeypatch.setattr(
        pipeline, "MediaPipePoseEstimator", fake_pose_estimator, raising=False
    )

    documents = detect_image(
        image_path,
        hand_model,
        pose_model,
        sign_language="NZSL",
        symbol="K",
        backend="hamer",
        hamer_root=tmp_path / "hamer",
        hamer_checkpoint=tmp_path / "hamer.ckpt",
        device="cpu",
    )

    assert hand_calls == [
        (
            "hamer",
            hand_model,
            tmp_path / "hamer",
            tmp_path / "hamer.ckpt",
            "cpu",
        )
    ]
    assert pose_calls == [pose_model]
    assert documents.body["sign_language"] == "NZSL"
    assert documents.body["symbol"] == "K"
    assert hands.close_calls == pose.close_calls == 1


def test_dataset_uses_one_directory_per_input_image_and_body_labels(
    tmp_path: Path,
) -> None:
    dataset = create_one_image_dataset(tmp_path / "dataset", class_name="A")
    hands = FakeHandEstimator(no_hands())
    pose = FakePoseEstimator(no_pose())
    detector = SignDetector(hands, pose)

    stats = convert_dataset(
        dataset,
        tmp_path / "out",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="Auslan",
        detector_factory=lambda: detector,
    )
    body_path = tmp_path / "out" / "A" / "A0" / "body.json"
    skeleton = load_sign_skeleton(body_path)

    assert (skeleton.sign_language, skeleton.symbol) == ("Auslan", "A")
    assert stats == {
        "found": 1,
        "converted": 1,
        "upgraded": 0,
        "skipped": 0,
        "no_hand": 1,
        "failed": 0,
    }
    assert hands.close_calls == pose.close_calls == 1


def test_dataset_counts_corrupt_image_failure_and_continues_with_valid_image(
    tmp_path: Path,
) -> None:
    dataset = tmp_path / "dataset"
    corrupt_path = dataset / "A" / "A0.png"
    corrupt_path.parent.mkdir(parents=True)
    corrupt_path.write_bytes(b"not an image")
    write_test_image(dataset / "A" / "A1.png")
    hands = FakeHandEstimator(no_hands())
    pose = FakePoseEstimator(no_pose())

    stats = convert_dataset(
        dataset,
        tmp_path / "out",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: SignDetector(hands, pose),
    )

    assert stats == {
        "found": 2,
        "converted": 1,
        "upgraded": 0,
        "skipped": 0,
        "no_hand": 1,
        "failed": 1,
    }
    assert not (tmp_path / "out" / "A" / "A0").exists()
    assert (tmp_path / "out" / "A" / "A1" / "body.json").is_file()
    assert hands.close_calls == pose.close_calls == 1


def test_dataset_continues_after_expected_adaptation_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset = tmp_path / "dataset"
    write_test_image(dataset / "A" / "A0.png")
    write_test_image(dataset / "A" / "A1.png")
    real_build = pipeline.build_schema3_documents
    build_calls = 0

    def fail_first_adaptation(*args: object, **kwargs: object) -> Schema3Documents:
        nonlocal build_calls
        build_calls += 1
        if build_calls == 1:
            raise Schema3Error(
                phase=Schema3Phase.VALIDATE,
                code=Schema3ErrorCode.INVALID_BODY_SCHEMA,
                message="simulated input-specific adaptation failure",
            )
        return real_build(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(pipeline, "build_schema3_documents", fail_first_adaptation)
    detector = SignDetector(
        FakeHandEstimator(no_hands()),
        FakePoseEstimator(no_pose()),
    )

    stats = convert_dataset(
        dataset,
        tmp_path / "out",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: detector,
    )

    assert stats["failed"] == 1
    assert stats["converted"] == 1
    assert (tmp_path / "out" / "A" / "A1" / "body.json").is_file()


def test_dataset_continues_after_expected_output_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset = tmp_path / "dataset"
    write_test_image(dataset / "A" / "A0.png")
    write_test_image(dataset / "A" / "A1.png")
    real_write = pipeline.write_schema3_sample
    write_calls = 0

    def fail_first_write(documents: Schema3Documents, output_dir: Path) -> Path:
        nonlocal write_calls
        write_calls += 1
        if write_calls == 1:
            raise OSError("simulated per-image output failure")
        return real_write(documents, output_dir)

    monkeypatch.setattr(pipeline, "write_schema3_sample", fail_first_write)
    detector = SignDetector(
        FakeHandEstimator(no_hands()),
        FakePoseEstimator(no_pose()),
    )

    stats = convert_dataset(
        dataset,
        tmp_path / "out",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: detector,
    )

    assert stats["failed"] == 1
    assert stats["converted"] == 1
    assert (tmp_path / "out" / "A" / "A1" / "body.json").is_file()


def test_dataset_skips_only_current_schema3_sample(tmp_path: Path) -> None:
    dataset = create_one_image_dataset(tmp_path / "dataset", class_name="A")
    output_dir = tmp_path / "out"
    sample_dir = output_dir / "A" / "A0"
    current = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="A"
    )
    write_schema3_sample(current, sample_dir)
    hands = FakeHandEstimator(two_hands())
    detector = SignDetector(hands, FakePoseEstimator(detected_pose()))

    stats = convert_dataset(
        dataset,
        output_dir,
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: detector,
    )

    assert stats["skipped"] == 1
    assert stats["converted"] == 0
    assert hands.images == []


def test_dataset_reinfers_legacy_entry_as_schema3(tmp_path: Path) -> None:
    dataset = create_one_image_dataset(tmp_path / "dataset", class_name="A")
    sample_dir = tmp_path / "out" / "A" / "A0"
    sample_dir.mkdir(parents=True)
    (sample_dir / "body.json").write_text(
        '{"schema_version":"2.0.0"}', encoding="utf-8"
    )
    detector = SignDetector(
        FakeHandEstimator(no_hands()), FakePoseEstimator(no_pose())
    )

    stats = convert_dataset(
        dataset,
        tmp_path / "out",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: detector,
    )

    assert stats["upgraded"] == 1
    assert stats["converted"] == 1
    assert load_sign_skeleton(sample_dir).schema_version == "3.0"


def test_dataset_disambiguates_same_stem_different_extensions(
    tmp_path: Path,
) -> None:
    dataset = tmp_path / "dataset"
    write_test_image(dataset / "A" / "A0.jpg")
    write_test_image(dataset / "A" / "A0.png")
    detector = SignDetector(
        FakeHandEstimator(no_hands()), FakePoseEstimator(no_pose())
    )

    stats = convert_dataset(
        dataset,
        tmp_path / "out",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: detector,
    )

    assert stats["found"] == stats["converted"] == 2
    assert (tmp_path / "out" / "A" / "A0__jpg" / "body.json").is_file()
    assert (tmp_path / "out" / "A" / "A0__png" / "body.json").is_file()
    assert not (tmp_path / "out" / "A" / "A0").exists()


def test_dataset_destination_mapping_is_globally_injective(
    tmp_path: Path,
) -> None:
    dataset = tmp_path / "dataset"
    write_test_image(dataset / "A" / "A0.jpg")
    write_test_image(dataset / "A" / "A0.png")
    write_test_image(dataset / "A" / "A0__jpg.webp")
    detector = SignDetector(
        FakeHandEstimator(no_hands()), FakePoseEstimator(no_pose())
    )

    stats = convert_dataset(
        dataset,
        tmp_path / "out",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: detector,
    )

    sample_directories = {
        path.relative_to(tmp_path / "out")
        for path in (tmp_path / "out").glob("A/*")
        if (path / "body.json").is_file()
    }
    assert stats["found"] == stats["converted"] == 3
    assert sample_directories == {
        Path("A/A0__jpg"),
        Path("A/A0__jpg_2"),
        Path("A/A0__png"),
    }


def test_dataset_excludes_nested_output_subtree(tmp_path: Path) -> None:
    dataset = create_one_image_dataset(tmp_path / "dataset", class_name="A")
    output_dir = dataset / "generated"
    write_test_image(output_dir / "A" / "old.png")
    detector = SignDetector(
        FakeHandEstimator(no_hands()), FakePoseEstimator(no_pose())
    )

    stats = convert_dataset(
        dataset,
        output_dir,
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
        sign_language="ASL",
        detector_factory=lambda: detector,
    )

    assert stats["found"] == stats["converted"] == 1
    assert (output_dir / "A" / "A0" / "body.json").is_file()
    assert not (output_dir / "generated").exists()


def test_dataset_rejects_root_level_images_before_creating_detector(
    tmp_path: Path,
) -> None:
    dataset = tmp_path / "dataset"
    write_test_image(dataset / "A0.png")
    factory_called = False

    def detector_factory() -> SignDetector:
        nonlocal factory_called
        factory_called = True
        return SignDetector(
            FakeHandEstimator(no_hands()), FakePoseEstimator(no_pose())
        )

    with pytest.raises(ValueError, match="class directory"):
        convert_dataset(
            dataset,
            tmp_path / "out",
            hand_model_path=tmp_path / "hand.task",
            pose_model_path=tmp_path / "pose.task",
            sign_language="ASL",
            detector_factory=detector_factory,
        )

    assert not factory_called


@pytest.mark.parametrize("contents", [b"[]", b"\xff\xfe\x00"])
def test_current_schema_probe_treats_nonobject_or_invalid_utf8_as_stale(
    tmp_path: Path, contents: bytes
) -> None:
    sample_dir = tmp_path / "sample"
    sample_dir.mkdir()
    (sample_dir / "body.json").write_bytes(contents)

    assert not pipeline._has_current_schema(sample_dir)


def test_dataset_preserves_inference_exception_and_closes_estimators(
    tmp_path: Path,
) -> None:
    dataset = create_one_image_dataset(tmp_path / "dataset", class_name="A")
    error = RuntimeError("inference failed")
    hands = RaisingHandEstimator(error)
    pose = FakePoseEstimator(no_pose())

    with pytest.raises(RuntimeError) as caught:
        convert_dataset(
            dataset,
            tmp_path / "out",
            hand_model_path=tmp_path / "hand.task",
            pose_model_path=tmp_path / "pose.task",
            sign_language="ASL",
            detector_factory=lambda: SignDetector(hands, pose),
        )

    assert caught.value is error
    assert hands.close_calls == pose.close_calls == 1
    assert pose.images == []


def test_single_image_cli_uses_schema3_default_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    image_path = write_test_image(tmp_path / "input.png")
    hand_model = tmp_path / "hand.task"
    pose_model = tmp_path / "pose.task"
    hand_model.touch()
    pose_model.touch()
    documents = build_schema3_documents(
        no_hands(), no_pose(), sign_language="BSL", symbol="B"
    )
    detect_calls: list[tuple[object, ...]] = []
    write_calls: list[tuple[Schema3Documents, Path]] = []

    def fake_detect_image(*args: object, **kwargs: object) -> Schema3Documents:
        detect_calls.append((*args, kwargs))
        return documents

    def fake_write_schema3_sample(
        value: Schema3Documents, output_dir: Path
    ) -> Path:
        write_calls.append((value, output_dir))
        return output_dir / "body.json"

    monkeypatch.setattr(cv_experiment, "detect_image", fake_detect_image)
    monkeypatch.setattr(
        cv_experiment, "write_schema3_sample", fake_write_schema3_sample
    )

    cv_experiment.main(
        [
            str(image_path),
            "--model",
            str(hand_model),
            "--pose-model",
            str(pose_model),
            "--sign-language",
            "BSL",
            "--symbol",
            "B",
        ]
    )

    assert detect_calls == [
        (
            image_path,
            hand_model,
            pose_model,
            {
                "sign_language": "BSL",
                "symbol": "B",
                "backend": "mediapipe",
                "hamer_root": None,
                "hamer_checkpoint": None,
                "device": "cuda",
            },
        )
    ]
    assert write_calls == [(documents, Path("output/schema3/BSL_B"))]


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--sign-language", "../escape"),
        ("--symbol", ".."),
        ("--symbol", "/absolute"),
        ("--symbol", r"C:\absolute"),
        ("--symbol", r"..\escape"),
        ("--symbol", "line\nbreak"),
    ],
)
def test_single_image_cli_requires_explicit_output_for_unsafe_identity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    flag: str,
    value: str,
) -> None:
    image_path = write_test_image(tmp_path / "input.png")
    hand_model = tmp_path / "hand.task"
    pose_model = tmp_path / "pose.task"
    hand_model.touch()
    pose_model.touch()
    called = False

    def fail_if_called(*args: object, **kwargs: object) -> Schema3Documents:
        nonlocal called
        called = True
        raise AssertionError("unsafe default identity must fail before inference")

    monkeypatch.setattr(cv_experiment, "detect_image", fail_if_called)
    argv = [
        str(image_path),
        "--model",
        str(hand_model),
        "--pose-model",
        str(pose_model),
        "--sign-language",
        "ASL",
        "--symbol",
        "A",
    ]
    argv[argv.index(flag) + 1] = value

    with pytest.raises(SystemExit) as caught:
        cv_experiment.main(argv)

    assert caught.value.code == 2
    assert not called


def test_single_image_cli_allows_unsafe_identity_with_explicit_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_path = write_test_image(tmp_path / "input.png")
    hand_model = tmp_path / "hand.task"
    pose_model = tmp_path / "pose.task"
    hand_model.touch()
    pose_model.touch()
    output_dir = tmp_path / "explicit-sample"
    documents = build_schema3_documents(
        no_hands(), no_pose(), sign_language="../ASL", symbol="A"
    )
    write_calls: list[Path] = []

    monkeypatch.setattr(cv_experiment, "detect_image", lambda *args, **kwargs: documents)

    def fake_write(_documents: Schema3Documents, output: Path) -> Path:
        write_calls.append(output)
        return output / "body.json"

    monkeypatch.setattr(cv_experiment, "write_schema3_sample", fake_write)

    cv_experiment.main(
        [
            str(image_path),
            "--model",
            str(hand_model),
            "--pose-model",
            str(pose_model),
            "--sign-language",
            "../ASL",
            "--symbol",
            "A",
            "--output",
            str(output_dir),
        ]
    )

    assert write_calls == [output_dir]


def test_single_image_cli_default_asl_a_stays_beneath_schema3_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    image_path = write_test_image(tmp_path / "input.png")
    hand_model = tmp_path / "hand.task"
    pose_model = tmp_path / "pose.task"
    hand_model.touch()
    pose_model.touch()
    documents = build_schema3_documents(
        no_hands(), no_pose(), sign_language="ASL", symbol="A"
    )
    write_calls: list[Path] = []
    monkeypatch.setattr(cv_experiment, "detect_image", lambda *args, **kwargs: documents)

    def fake_write(_documents: Schema3Documents, output: Path) -> Path:
        write_calls.append(output)
        return output / "body.json"

    monkeypatch.setattr(cv_experiment, "write_schema3_sample", fake_write)

    cv_experiment.main(
        [
            str(image_path),
            "--model",
            str(hand_model),
            "--pose-model",
            str(pose_model),
            "--sign-language",
            "ASL",
            "--symbol",
            "A",
        ]
    )

    assert write_calls == [Path("output/schema3/ASL_A")]
    assert write_calls[0].resolve().is_relative_to(Path("output/schema3").resolve())


def test_single_image_cli_requires_symbol_before_inference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_path = write_test_image(tmp_path / "input.png")
    hand_model = tmp_path / "hand.task"
    pose_model = tmp_path / "pose.task"
    hand_model.touch()
    pose_model.touch()
    called = False

    def fail_if_called(*args: object, **kwargs: object) -> Schema3Documents:
        nonlocal called
        called = True
        raise AssertionError("inference must not run")

    monkeypatch.setattr(cv_experiment, "detect_image", fail_if_called)

    with pytest.raises(SystemExit) as caught:
        cv_experiment.main(
            [
                str(image_path),
                "--model",
                str(hand_model),
                "--pose-model",
                str(pose_model),
            ]
        )

    assert caught.value.code == 2
    assert not called


def test_cli_rejects_missing_model_as_configuration_error(
    tmp_path: Path,
) -> None:
    image_path = write_test_image(tmp_path / "input.png")
    hand_model = tmp_path / "hand.task"
    hand_model.touch()

    with pytest.raises(SystemExit) as caught:
        cv_experiment.main(
            [
                str(image_path),
                "--model",
                str(hand_model),
                "--pose-model",
                str(tmp_path / "missing-pose.task"),
                "--symbol",
                "A",
            ]
        )

    assert caught.value.code == 2


def test_dataset_cli_uses_class_symbols_and_preserves_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dataset = create_one_image_dataset(tmp_path / "dataset")
    hand_model = tmp_path / "hand.task"
    pose_model = tmp_path / "pose.task"
    hand_model.touch()
    pose_model.touch()
    output = tmp_path / "samples"
    calls: list[tuple[object, ...]] = []

    def fake_convert_dataset(*args: object, **kwargs: object) -> dict[str, int]:
        calls.append((*args, kwargs))
        return {
            "found": 1,
            "converted": 1,
            "upgraded": 0,
            "skipped": 0,
            "no_hand": 0,
            "failed": 0,
        }

    monkeypatch.setattr(cv_experiment, "convert_dataset", fake_convert_dataset)

    cv_experiment.main(
        [
            str(dataset),
            "--model",
            str(hand_model),
            "--pose-model",
            str(pose_model),
            "--sign-language",
            "Auslan",
            "--output",
            str(output),
            "--limit-per-class",
            "2",
            "--overwrite",
        ]
    )

    assert calls == [
        (
            dataset,
            output,
            hand_model,
            pose_model,
            {
                "sign_language": "Auslan",
                "limit": None,
                "limit_per_class": 2,
                "overwrite": True,
                "backend": "mediapipe",
                "hamer_root": None,
                "hamer_checkpoint": None,
                "device": "cuda",
            },
        )
    ]
