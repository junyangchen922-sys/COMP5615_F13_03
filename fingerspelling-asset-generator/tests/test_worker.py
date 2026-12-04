from __future__ import annotations

from pathlib import Path

from cv_experiment.processing import (
    ComponentStatus,
    ProcessImageRequest,
    ProcessImageResult,
    ProcessingError,
    ProcessingErrorCode,
    ProcessingPhase,
    ProgressCallback,
    ProgressEvent,
)
from cv_experiment.schema3 import default_sign_skeleton
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fingerspelling_asset_generator.worker import ProcessingWorker


def _request(tmp_path: Path) -> ProcessImageRequest:
    return ProcessImageRequest(
        image_path=tmp_path / "input.jpg",
        sign_language="BSL",
        symbol="B",
        output_root=tmp_path / "outputs",
        hand_model_path=tmp_path / "hand.task",
        pose_model_path=tmp_path / "pose.task",
    )


def _result(tmp_path: Path) -> ProcessImageResult:
    return ProcessImageResult(
        sample_id="BSL_B_20260904_010203",
        output_dir=tmp_path / "output",
        skeleton=default_sign_skeleton("BSL", "B"),
        components=ComponentStatus("detected", "detected", "detected"),
        backend="mediapipe",
        model_sha256={"hand": "a", "pose": "b"},
        elapsed_ms=100.0,
        completed_with_fallback=False,
    )


def test_worker_emits_progress_success_then_finished(tmp_path: Path) -> None:
    expected = _result(tmp_path)
    events: list[tuple[str, int, object | None]] = []

    def processor(
        request: ProcessImageRequest, *, progress: ProgressCallback | None = None
    ) -> ProcessImageResult:
        assert request == _request(tmp_path)
        assert progress is not None
        progress(ProgressEvent(ProcessingPhase.RUNNING_INFERENCE, "Running"))
        return expected

    worker = ProcessingWorker(7, _request(tmp_path), processor)
    worker.progress.connect(lambda run_id, event: events.append(("progress", run_id, event)))
    worker.succeeded.connect(lambda run_id, result: events.append(("success", run_id, result)))
    worker.finished.connect(lambda run_id: events.append(("finished", run_id, None)))

    worker.run()

    assert events == [
        (
            "progress",
            7,
            ProgressEvent(ProcessingPhase.RUNNING_INFERENCE, "Running"),
        ),
        ("success", 7, expected),
        ("finished", 7, None),
    ]


def test_worker_preserves_processing_error_then_finishes(tmp_path: Path) -> None:
    error = ProcessingError(
        ProcessingErrorCode.NO_HAND_DETECTED,
        ProcessingPhase.RUNNING_INFERENCE,
        "no hand",
    )
    events: list[tuple[str, object]] = []

    def processor(
        request: ProcessImageRequest, *, progress: ProgressCallback | None = None
    ) -> ProcessImageResult:
        del request
        del progress
        raise error

    worker = ProcessingWorker(3, _request(tmp_path), processor)
    worker.failed.connect(lambda run_id, failure: events.append(("failure", failure)))
    worker.finished.connect(lambda run_id: events.append(("finished", run_id)))

    worker.run()

    assert events == [("failure", error), ("finished", 3)]


def test_worker_maps_unexpected_exception(tmp_path: Path) -> None:
    cause = RuntimeError("unexpected")
    failures: list[ProcessingError] = []

    def processor(
        request: ProcessImageRequest, *, progress: ProgressCallback | None = None
    ) -> ProcessImageResult:
        del request
        del progress
        raise cause

    worker = ProcessingWorker(2, _request(tmp_path), processor)
    worker.failed.connect(lambda _run_id, failure: failures.append(failure))

    worker.run()

    assert len(failures) == 1
    assert failures[0].code is ProcessingErrorCode.INTERNAL_ERROR
    assert failures[0].cause is cause


def test_worker_processor_runs_outside_application_thread(
    tmp_path: Path, qtbot: QtBot
) -> None:
    application = QApplication.instance()
    assert application is not None
    processor_threads: list[QThread] = []
    worker_thread = QThread()

    def processor(
        request: ProcessImageRequest, *, progress: ProgressCallback | None = None
    ) -> ProcessImageResult:
        del request
        del progress
        processor_threads.append(QThread.currentThread())
        return _result(tmp_path)

    worker = ProcessingWorker(1, _request(tmp_path), processor)
    worker.moveToThread(worker_thread)
    worker_thread.started.connect(worker.run)
    worker.finished.connect(worker_thread.quit)

    with qtbot.waitSignal(worker.finished, timeout=5_000):
        worker_thread.start()
    qtbot.waitUntil(lambda: not worker_thread.isRunning(), timeout=5_000)
    assert worker_thread.isFinished()

    assert processor_threads == [worker_thread]
    assert processor_threads[0] is not application.thread()
