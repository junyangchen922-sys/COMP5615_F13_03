"""Pure state machine for the desktop image-processing workflow."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from cv_experiment.processing import (
    ProcessImageResult,
    ProcessingError,
    ProgressEvent,
)


class AppState(str, Enum):
    IDLE = "idle"
    INPUT_READY = "input-ready"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ViewState:
    state: AppState
    image_path: Path | None
    sign_language: str
    symbol: str
    status_text: str
    error: ProcessingError | None
    result: ProcessImageResult | None
    current_output_dir: Path | None
    active_run_id: int | None
    can_generate: bool
    can_open_output: bool
    can_reset_camera: bool


class DemoController:
    """Keep UI state transitions deterministic and independent of Qt."""

    def __init__(self) -> None:
        self._app_state = AppState.IDLE
        self._image_path: Path | None = None
        self._sign_language = ""
        self._symbol = ""
        self._status_text = "Choose an image and enter its Sign Language and Symbol."
        self._error: ProcessingError | None = None
        self._result: ProcessImageResult | None = None
        self._current_output_dir: Path | None = None
        self._active_run_id: int | None = None
        self._run_counter = 0
        self._has_scene = False

    @property
    def state(self) -> ViewState:
        ready = self._inputs_ready()
        return ViewState(
            state=self._app_state,
            image_path=self._image_path,
            sign_language=self._sign_language,
            symbol=self._symbol,
            status_text=self._status_text,
            error=self._error,
            result=self._result,
            current_output_dir=self._current_output_dir,
            active_run_id=self._active_run_id,
            can_generate=ready and self._app_state is not AppState.RUNNING,
            can_open_output=(
                self._app_state is not AppState.RUNNING and self._current_output_dir is not None
            ),
            can_reset_camera=self._has_scene,
        )

    def select_image(self, image_path: Path | None) -> None:
        if image_path is None or self._app_state is AppState.RUNNING:
            return
        self._image_path = Path(image_path)
        self._input_changed()

    def set_sign_language(self, value: str) -> None:
        if self._app_state is AppState.RUNNING:
            return
        self._sign_language = value.strip()
        self._input_changed()

    def set_symbol(self, value: str) -> None:
        if self._app_state is AppState.RUNNING:
            return
        self._symbol = value.strip()
        self._input_changed()

    def start(self) -> int:
        if not self.state.can_generate:
            raise RuntimeError("Image, Sign Language, and Symbol are required")
        self._run_counter += 1
        self._active_run_id = self._run_counter
        self._app_state = AppState.RUNNING
        self._status_text = "Starting processing..."
        self._error = None
        self._result = None
        self._current_output_dir = None
        return self._run_counter

    def report_progress(self, run_id: int, event: ProgressEvent) -> None:
        if not self._is_current_run(run_id):
            return
        self._status_text = event.message

    def succeed(self, run_id: int, result: ProcessImageResult) -> None:
        if not self._is_current_run(run_id):
            return
        self._app_state = AppState.SUCCEEDED
        self._active_run_id = None
        self._result = result
        self._current_output_dir = result.output_dir
        self._error = None
        self._has_scene = True
        self._status_text = (
            "Detection finished with fallback estimates. Review the highlighted "
            "components before continuing."
            if result.completed_with_fallback
            else "Skeleton detected. Review the result or edit joints before continuing."
        )

    def fail(self, run_id: int, error: ProcessingError) -> None:
        if not self._is_current_run(run_id):
            return
        self._app_state = AppState.FAILED
        self._active_run_id = None
        self._result = None
        self._current_output_dir = None
        self._error = error
        self._status_text = f"{error.user_message} [{error.code}]"

    def set_current_output(self, output_dir: Path) -> None:
        """Point output actions at a reviewed save while retaining inference provenance."""
        self._current_output_dir = Path(output_dir)
        self._status_text = f"Reviewed version saved to: {output_dir}"

    def _input_changed(self) -> None:
        self._app_state = AppState.INPUT_READY if self._inputs_ready() else AppState.IDLE
        self._result = None
        self._current_output_dir = None
        self._error = None
        self._active_run_id = None
        self._status_text = (
            "Ready. Previous 3D result remains visible."
            if self._has_scene and self._inputs_ready()
            else (
                "Ready to generate a 3D skeleton."
                if self._inputs_ready()
                else "Choose an image and enter its Sign Language and Symbol."
            )
        )

    def _inputs_ready(self) -> bool:
        return bool(self._image_path and self._sign_language and self._symbol)

    def _is_current_run(self, run_id: int) -> bool:
        return self._app_state is AppState.RUNNING and run_id == self._active_run_id
