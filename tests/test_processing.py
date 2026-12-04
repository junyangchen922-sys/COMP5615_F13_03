from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier

import pytest

from cv_experiment.pipeline import Schema3OutputError
from cv_experiment.processing import (
    ComponentStatus,
    ProcessImageRequest,
    ProcessingDependencies,
    ProcessingError,
    ProcessingErrorCode,
    ProcessingPhase,
    process_one_image,
)
from cv_experiment.schema3 import (
    Schema3Documents,
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    default_sign_skeleton,
)
from cv_experiment.schema3.residue import is_writer_residue_directory_name
from cv_experiment.training import load_dataset


def _documents(
    body: str = "detected",
    left: str = "detected",
    right: str = "detected",
) -> Schema3Documents:
    return Schema3Documents(
        body={"body": {"data_status": body}},
        left_hand={"data_status": left},
        right_hand={"data_status": right},
    )


def _request(tmp_path: Path, **changes: object) -> ProcessImageRequest:
    image = tmp_path / "input.jpg"
    image.write_bytes(b"image")
    hand_model = tmp_path / "hand.task"
    hand_model.write_bytes(b"hand")
    pose_model = tmp_path / "pose.task"
    pose_model.write_bytes(b"pose")
    values: dict[str, object] = {
        "image_path": image,
        "sign_language": " BSL ",
        "symbol": " B ",
        "output_root": tmp_path / "outputs",
        "hand_model_path": hand_model,
        "pose_model_path": pose_model,
    }
    values.update(changes)
    return ProcessImageRequest(**values)  # type: ignore[arg-type]


def test_request_normalizes_labels_and_paths(tmp_path: Path) -> None:
    request = _request(tmp_path)

    assert request.sign_language == "BSL"
    assert request.symbol == "B"
    assert isinstance(request.image_path, Path)


@pytest.mark.parametrize(("field", "value"), [("sign_language", "  "), ("symbol", "")])
def test_blank_label_fails_before_inference(
    tmp_path: Path, field: str, value: str
) -> None:
    called = False

    def detector(*_args: object, **_kwargs: object) -> Schema3Documents:
        nonlocal called
        called = True
        raise AssertionError("detector must not run")

    request = _request(tmp_path, **{field: value})

    with pytest.raises(ProcessingError) as caught:
        process_one_image(request, dependencies=ProcessingDependencies(detector=detector))

    assert caught.value.code is ProcessingErrorCode.INVALID_LABEL
    assert caught.value.phase is ProcessingPhase.VALIDATING_INPUT
    assert not called


@pytest.mark.parametrize("kind", ["missing", "directory", "unsupported"])
def test_invalid_image_fails_before_inference(tmp_path: Path, kind: str) -> None:
    if kind == "missing":
        image = tmp_path / "missing.jpg"
    elif kind == "directory":
        image = tmp_path / "photo.jpg"
        image.mkdir()
    else:
        image = tmp_path / "photo.gif"
        image.write_bytes(b"gif")

    request = _request(tmp_path, image_path=image)

    with pytest.raises(ProcessingError) as caught:
        process_one_image(request)

    assert caught.value.code is ProcessingErrorCode.INVALID_IMAGE
    assert caught.value.phase is ProcessingPhase.VALIDATING_INPUT


def test_process_one_image_writes_then_strictly_reloads_result(tmp_path: Path) -> None:
    request = _request(tmp_path)
    skeleton = default_sign_skeleton("BSL", "B")
    calls: list[tuple[object, ...]] = []
    progress: list[ProcessingPhase] = []
    timer_values = iter((10.0, 10.25))

    def detector(
        image_path: Path,
        hand_model_path: Path,
        pose_model_path: Path,
        **kwargs: object,
    ) -> Schema3Documents:
        calls.append(("detect", image_path, hand_model_path, pose_model_path, kwargs))
        return _documents()

    def writer(documents: Schema3Documents, output_dir: Path) -> Path:
        calls.append(("write", documents, output_dir))
        output_dir.mkdir(parents=True)
        body_path = output_dir / "body.json"
        body_path.write_text("{}", encoding="utf-8")
        return body_path

    def loader(body_path: Path):
        calls.append(("load", body_path))
        return skeleton

    result = process_one_image(
        request,
        progress=lambda event: progress.append(event.phase),
        dependencies=ProcessingDependencies(
            detector=detector,
            writer=writer,
            loader=loader,
            clock=lambda: datetime(2026, 9, 4, 1, 2, 3),
            suffix=lambda: "abc12345",
            timer=lambda: next(timer_values),
        ),
    )

    assert [call[0] for call in calls] == ["detect", "write", "load"]
    assert calls[0][1:4] == (
        request.image_path,
        request.hand_model_path,
        request.pose_model_path,
    )
    assert calls[0][4] == {"sign_language": "BSL", "symbol": "B", "backend": "mediapipe"}
    assert calls[2][1] == result.output_dir / "body.json"
    assert result.sample_id == "BSL_B_20260904_010203"
    assert result.skeleton is skeleton
    assert result.components == ComponentStatus("detected", "detected", "detected")
    assert not result.completed_with_fallback
    assert result.backend == "mediapipe"
    assert result.elapsed_ms == 250.0
    assert result.model_sha256 == {
        "hand": "1b001706a418bdfca35361355c643b7918572b8f9b7503f3043a6e23b45dce52",
        "pose": "60f7e0d37e178bbad3c0442f558166284b251a9532fc268b4a85236f41827f0b",
    }
    assert progress == [
        ProcessingPhase.VALIDATING_INPUT,
        ProcessingPhase.RUNNING_INFERENCE,
        ProcessingPhase.WRITING_SCHEMA,
        ProcessingPhase.LOADING_RESULT,
        ProcessingPhase.COMPLETE,
    ]


def test_partial_hand_detection_succeeds_with_fallback(tmp_path: Path) -> None:
    request = _request(tmp_path)
    skeleton = default_sign_skeleton("BSL", "B")

    def writer(_documents: Schema3Documents, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True)
        return output_dir / "body.json"

    result = process_one_image(
        request,
        dependencies=ProcessingDependencies(
            detector=lambda *_args, **_kwargs: _documents("default", "detected", "default"),
            writer=writer,
            loader=lambda _path: skeleton,
            clock=lambda: datetime(2026, 9, 4, 1, 2, 3),
        ),
    )

    assert result.completed_with_fallback
    assert result.components == ComponentStatus("default", "detected", "default")


def test_no_hand_detection_fails_without_writing(tmp_path: Path) -> None:
    request = _request(tmp_path)
    writer_called = False

    def writer(_documents: Schema3Documents, _output_dir: Path) -> Path:
        nonlocal writer_called
        writer_called = True
        raise AssertionError("writer must not run")

    with pytest.raises(ProcessingError) as caught:
        process_one_image(
            request,
            dependencies=ProcessingDependencies(
                detector=lambda *_args, **_kwargs: _documents(
                    "detected", "default", "default"
                ),
                writer=writer,
            ),
        )

    assert caught.value.code is ProcessingErrorCode.NO_HAND_DETECTED
    assert caught.value.phase is ProcessingPhase.RUNNING_INFERENCE
    assert not writer_called
    assert not request.output_root.exists()


def test_output_name_is_windows_safe_and_collision_gets_suffix(tmp_path: Path) -> None:
    request = _request(tmp_path, sign_language="CON", symbol="B: two?")
    existing = request.output_root / "_CON_B_ two__20260904_010203"
    existing.mkdir(parents=True)
    skeleton = default_sign_skeleton("CON", "B: two?")

    def writer(_documents: Schema3Documents, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True)
        return output_dir / "body.json"

    result = process_one_image(
        request,
        dependencies=ProcessingDependencies(
            detector=lambda *_args, **_kwargs: _documents(),
            writer=writer,
            loader=lambda _path: skeleton,
            clock=lambda: datetime(2026, 9, 4, 1, 2, 3),
            suffix=lambda: "safe1234",
        ),
    )

    assert result.sample_id == "_CON_B_ two__20260904_010203_safe1234"
    assert result.output_dir.parent == request.output_root


def test_concurrent_same_label_runs_reserve_distinct_output_directories(tmp_path: Path) -> None:
    request = _request(tmp_path)
    barrier = Barrier(2)
    skeleton = default_sign_skeleton("BSL", "B")

    def detector(*_args: object, **_kwargs: object) -> Schema3Documents:
        barrier.wait(timeout=5)
        return _documents()

    def writer(_documents: Schema3Documents, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True)
        return output_dir / "body.json"

    dependencies = ProcessingDependencies(
        detector=detector,
        writer=writer,
        loader=lambda _path: skeleton,
        clock=lambda: datetime(2026, 9, 4, 1, 2, 3),
    )
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda _index: process_one_image(request, dependencies=dependencies),
            range(2),
        ))

    assert len({item.output_dir for item in results}) == 2
    assert not list(request.output_root.glob(".*.reservation"))


def test_result_model_hashes_are_immutable(tmp_path: Path) -> None:
    request = _request(tmp_path)
    skeleton = default_sign_skeleton("BSL", "B")

    def writer(_documents: Schema3Documents, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True)
        return output_dir / "body.json"

    result = process_one_image(
        request,
        dependencies=ProcessingDependencies(
            detector=lambda *_args, **_kwargs: _documents(),
            writer=writer,
            loader=lambda _path: skeleton,
        ),
    )

    with pytest.raises(TypeError):
        result.model_sha256["hand"] = "changed"  # type: ignore[index]


def test_writer_schema_wrapper_maps_to_schema_failure(tmp_path: Path) -> None:
    request = _request(tmp_path)
    schema_error = Schema3Error(
        Schema3Phase.VALIDATE,
        Schema3ErrorCode.INVALID_BODY_SCHEMA,
        "invalid body",
    )

    def writer(_documents: Schema3Documents, _output_dir: Path) -> Path:
        try:
            raise schema_error
        except Schema3Error as error:
            raise Schema3OutputError("writer rejected sample") from error

    with pytest.raises(ProcessingError) as caught:
        process_one_image(
            request,
            dependencies=ProcessingDependencies(
                detector=lambda *_args, **_kwargs: _documents(),
                writer=writer,
            ),
        )

    assert caught.value.code is ProcessingErrorCode.SCHEMA_FAILED
    assert caught.value.phase is ProcessingPhase.WRITING_SCHEMA


def test_strict_reload_os_error_maps_to_schema_failure(tmp_path: Path) -> None:
    request = _request(tmp_path)
    written = []

    def writer(_documents: Schema3Documents, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True)
        written.append(output_dir)
        (output_dir / "body.json").write_text("{broken", encoding="utf-8")
        return output_dir / "body.json"

    def loader(_body_path: Path):
        raise OSError("body disappeared")

    with pytest.raises(ProcessingError) as caught:
        process_one_image(
            request,
            dependencies=ProcessingDependencies(
                detector=lambda *_args, **_kwargs: _documents(),
                writer=writer,
                loader=loader,
            ),
        )

    assert caught.value.code is ProcessingErrorCode.SCHEMA_FAILED
    assert caught.value.phase is ProcessingPhase.LOADING_RESULT
    assert not written[0].exists()
    assert caught.value.path is not None
    assert caught.value.path.name.startswith(f".{written[0].name}.failed-new-")
    assert is_writer_residue_directory_name(caught.value.path.name)
    with pytest.raises(ValueError, match="No usable skeleton JSON"):
        load_dataset(request.output_root)


def test_unexpected_reload_failure_quarantines_committed_output(tmp_path: Path) -> None:
    request = _request(tmp_path)
    written = []

    def writer(_documents: Schema3Documents, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True)
        written.append(output_dir)
        return output_dir / "body.json"

    with pytest.raises(ProcessingError) as caught:
        process_one_image(
            request,
            dependencies=ProcessingDependencies(
                detector=lambda *_args, **_kwargs: _documents(),
                writer=writer,
                loader=lambda _path: (_ for _ in ()).throw(RuntimeError("unexpected")),
            ),
        )

    assert caught.value.code is ProcessingErrorCode.INTERNAL_ERROR
    assert not written[0].exists()
    assert caught.value.path is not None and caught.value.path.exists()


def test_missing_model_fails_before_inference(tmp_path: Path) -> None:
    missing_model = tmp_path / "missing.task"
    request = _request(tmp_path, hand_model_path=missing_model)

    with pytest.raises(ProcessingError) as caught:
        process_one_image(request)

    assert caught.value.code is ProcessingErrorCode.MODEL_NOT_FOUND
    assert caught.value.path == missing_model


def test_detector_failure_maps_to_inference_failure(tmp_path: Path) -> None:
    request = _request(tmp_path)
    cause = RuntimeError("native task failed")

    def detector(*_args: object, **_kwargs: object) -> Schema3Documents:
        raise cause

    with pytest.raises(ProcessingError) as caught:
        process_one_image(
            request,
            dependencies=ProcessingDependencies(detector=detector),
        )

    assert caught.value.code is ProcessingErrorCode.INFERENCE_FAILED
    assert caught.value.phase is ProcessingPhase.RUNNING_INFERENCE
    assert caught.value.cause is cause


def test_writer_os_error_maps_to_output_failure(tmp_path: Path) -> None:
    request = _request(tmp_path)
    cause = PermissionError("read-only output")

    def writer(_documents: Schema3Documents, _output_dir: Path) -> Path:
        raise cause

    with pytest.raises(ProcessingError) as caught:
        process_one_image(
            request,
            dependencies=ProcessingDependencies(
                detector=lambda *_args, **_kwargs: _documents(),
                writer=writer,
            ),
        )

    assert caught.value.code is ProcessingErrorCode.OUTPUT_FAILED
    assert caught.value.phase is ProcessingPhase.WRITING_SCHEMA
    assert caught.value.cause is cause


def test_unknown_component_status_is_inference_failure(tmp_path: Path) -> None:
    request = _request(tmp_path)

    with pytest.raises(ProcessingError) as caught:
        process_one_image(
            request,
            dependencies=ProcessingDependencies(
                detector=lambda *_args, **_kwargs: _documents(left="unknown")
            ),
        )

    assert caught.value.code is ProcessingErrorCode.INFERENCE_FAILED
    assert caught.value.phase is ProcessingPhase.RUNNING_INFERENCE


def test_processing_error_allows_python_to_attach_traceback() -> None:
    error = ProcessingError(
        ProcessingErrorCode.INTERNAL_ERROR,
        ProcessingPhase.RUNNING_INFERENCE,
        "unexpected",
    )

    error.__traceback__ = None

    assert error.__traceback__ is None
