"""Qt worker that runs the single-image use case outside the GUI thread."""

from __future__ import annotations

from typing import Protocol

from cv_experiment.processing import (
    ProcessImageRequest,
    ProcessImageResult,
    ProcessingError,
    ProcessingErrorCode,
    ProcessingPhase,
    ProgressCallback,
)
from PySide6.QtCore import QObject, Signal, Slot


class ImageProcessor(Protocol):
    def __call__(
        self,
        request: ProcessImageRequest,
        *,
        progress: ProgressCallback | None = None,
    ) -> ProcessImageResult: ...


class ProcessingWorker(QObject):
    """Execute one request and communicate only through run-scoped signals."""

    progress = Signal(int, object)
    succeeded = Signal(int, object)
    failed = Signal(int, object)
    finished = Signal(int)

    def __init__(
        self,
        run_id: int,
        request: ProcessImageRequest,
        processor: ImageProcessor,
    ) -> None:
        super().__init__()
        self._run_id = run_id
        self._request = request
        self._processor = processor

    @Slot()
    def run(self) -> None:
        try:
            result = self._processor(
                self._request,
                progress=lambda event: self.progress.emit(self._run_id, event),
            )
        except ProcessingError as error:
            self.failed.emit(self._run_id, error)
        except Exception as error:
            failure = ProcessingError(
                ProcessingErrorCode.INTERNAL_ERROR,
                ProcessingPhase.RUNNING_INFERENCE,
                "Unexpected worker failure",
                self._request.image_path,
                error,
            )
            self.failed.emit(self._run_id, failure)
        else:
            self.succeeded.emit(self._run_id, result)
        finally:
            self.finished.emit(self._run_id)
