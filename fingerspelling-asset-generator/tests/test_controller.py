from __future__ import annotations

from pathlib import Path

from cv_experiment.processing import (
    ComponentStatus,
    ProcessImageResult,
    ProcessingError,
    ProcessingErrorCode,
    ProcessingPhase,
    ProgressEvent,
)
from cv_experiment.schema3 import default_sign_skeleton

from fingerspelling_asset_generator.controller import AppState, DemoController


def _result(tmp_path: Path, *, fallback: bool = False) -> ProcessImageResult:
    return ProcessImageResult(
        sample_id="BSL_B_20260904_010203",
        output_dir=tmp_path / "output",
        skeleton=default_sign_skeleton("BSL", "B"),
        components=ComponentStatus(
            "default" if fallback else "detected",
            "detected",
            "detected",
        ),
        backend="mediapipe",
        model_sha256={"hand": "a", "pose": "b"},
        elapsed_ms=125.0,
        completed_with_fallback=fallback,
    )


def test_initial_state_becomes_ready_only_with_image_and_labels(tmp_path: Path) -> None:
    controller = DemoController()

    assert controller.state.state is AppState.IDLE
    assert controller.state.sign_language == ""
    assert controller.state.symbol == ""
    assert not controller.state.can_generate

    controller.select_image(tmp_path / "image.jpg")
    assert controller.state.state is AppState.IDLE

    controller.set_symbol(" B ")
    assert not controller.state.can_generate
    controller.set_sign_language(" BSL ")
    assert controller.state.sign_language == "BSL"
    assert controller.state.state is AppState.INPUT_READY
    assert controller.state.can_generate

    controller.set_sign_language(" ")
    assert controller.state.state is AppState.IDLE
    assert not controller.state.can_generate


def test_success_and_retry_transitions_keep_scene_capability(tmp_path: Path) -> None:
    controller = DemoController()
    controller.select_image(tmp_path / "image.jpg")
    controller.set_sign_language("BSL")
    controller.set_symbol("B")

    first_run = controller.start()
    assert first_run == 1
    assert controller.state.state is AppState.RUNNING
    assert not controller.state.can_generate

    controller.report_progress(
        first_run,
        ProgressEvent(ProcessingPhase.RUNNING_INFERENCE, "Running inference"),
    )
    assert controller.state.status_text == "Running inference"

    result = _result(tmp_path)
    controller.succeed(first_run, result)
    assert controller.state.state is AppState.SUCCEEDED
    assert controller.state.result is result
    assert controller.state.can_open_output
    assert controller.state.can_reset_camera

    controller.select_image(tmp_path / "next.jpg")
    assert controller.state.state is AppState.INPUT_READY
    assert controller.state.result is None
    assert not controller.state.can_open_output
    assert controller.state.can_reset_camera

    second_run = controller.start()
    assert second_run == 2
    error = ProcessingError(
        ProcessingErrorCode.NO_HAND_DETECTED,
        ProcessingPhase.RUNNING_INFERENCE,
        "both hands default",
    )
    controller.fail(second_run, error)
    assert controller.state.state is AppState.FAILED
    assert controller.state.error is error
    assert controller.state.can_generate
    assert controller.state.can_reset_camera

    assert controller.start() == 3
    assert controller.state.state is AppState.RUNNING


def test_cancel_selection_and_running_input_changes_are_ignored(tmp_path: Path) -> None:
    controller = DemoController()
    image = tmp_path / "image.jpg"
    controller.select_image(image)
    controller.set_sign_language("BSL")
    controller.set_symbol("B")

    controller.select_image(None)
    assert controller.state.image_path == image

    controller.start()
    controller.select_image(tmp_path / "replacement.jpg")
    controller.set_symbol("C")
    controller.set_sign_language("ASL")

    assert controller.state.image_path == image
    assert controller.state.symbol == "B"


def test_obsolete_worker_events_do_not_change_current_run(tmp_path: Path) -> None:
    controller = DemoController()
    controller.select_image(tmp_path / "image.jpg")
    controller.set_sign_language("BSL")
    controller.set_symbol("B")
    run_id = controller.start()
    original = controller.state

    controller.report_progress(
        run_id + 1,
        ProgressEvent(ProcessingPhase.WRITING_SCHEMA, "obsolete progress"),
    )
    controller.succeed(run_id + 1, _result(tmp_path))
    controller.fail(
        run_id + 1,
        ProcessingError(
            ProcessingErrorCode.INTERNAL_ERROR,
            ProcessingPhase.RUNNING_INFERENCE,
            "obsolete error",
        ),
    )

    assert controller.state == original


def test_fallback_success_uses_warning_status(tmp_path: Path) -> None:
    controller = DemoController()
    controller.select_image(tmp_path / "image.jpg")
    controller.set_sign_language("BSL")
    controller.set_symbol("B")
    run_id = controller.start()

    controller.succeed(run_id, _result(tmp_path, fallback=True))

    assert controller.state.state is AppState.SUCCEEDED
    assert "fallback" in controller.state.status_text.lower()


def test_reviewed_output_keeps_inference_result_and_clears_on_new_input(tmp_path: Path) -> None:
    controller = DemoController()
    controller.select_image(tmp_path / "image.jpg")
    controller.set_sign_language("BSL")
    controller.set_symbol("B")
    inferred = _result(tmp_path, fallback=True)
    controller.succeed(controller.start(), inferred)
    reviewed = tmp_path / "output_reviewed_20260905_120000"
    controller.set_current_output(reviewed)
    assert controller.state.current_output_dir == reviewed
    assert controller.state.result is inferred
    assert inferred.components.body == "default"
    assert controller.state.can_open_output
    assert str(reviewed) in controller.state.status_text
    controller.select_image(tmp_path / "next.jpg")
    assert controller.state.current_output_dir is None
    assert not controller.state.can_open_output
