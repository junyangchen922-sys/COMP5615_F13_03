"""Transactional application controller for the Schema 3.0 Viewer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from cv_experiment.schema3 import (
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    SignSkeleton,
    load_sign_skeleton,
)


class ViewerRenderer(Protocol):
    """Scene operations required by :class:`ViewerApp`."""

    def clear(self) -> bool | None: ...

    def render(self, skeleton: SignSkeleton) -> object: ...

    def fit(self, skeleton: SignSkeleton) -> None: ...


class ViewerUIRunner(Protocol):
    """Interactive UI lifecycle used by :meth:`ViewerApp.run`."""

    def run(self) -> None: ...


@dataclass(frozen=True, slots=True)
class ViewerStatus:
    """Display-ready facts derived from one complete domain skeleton."""

    sign_language: str
    symbol: str
    schema_version: str
    body_count: int
    left_hand_count: int
    right_hand_count: int
    total_count: int
    body_status: str
    left_hand_status: str
    right_hand_status: str

    @classmethod
    def from_skeleton(cls, skeleton: SignSkeleton) -> ViewerStatus:
        return cls(
            sign_language=skeleton.sign_language,
            symbol=skeleton.symbol,
            schema_version=skeleton.schema_version,
            body_count=len(skeleton.body.points()),
            left_hand_count=len(skeleton.left_hand.landmarks),
            right_hand_count=len(skeleton.right_hand.landmarks),
            total_count=len(skeleton.all_points()),
            body_status=str(skeleton.body.data_status),
            left_hand_status=str(skeleton.left_hand.data_status),
            right_hand_status=str(skeleton.right_hand.data_status),
        )


class ViewerApp:
    """Coordinate complete loads and atomic skeleton scene replacement."""

    def __init__(
        self,
        renderer: ViewerRenderer,
        *,
        loader: Callable[[Path], SignSkeleton] = load_sign_skeleton,
        ui_factory: Callable[[ViewerApp], ViewerUIRunner] | None = None,
    ) -> None:
        self.renderer = renderer
        self._loader = loader
        self._ui_factory = ui_factory
        self.skeleton: SignSkeleton | None = None
        self.status: ViewerStatus | None = None
        self.error: Schema3Error | None = None
        self.cleanup_error: Schema3Error | None = None

    def load(self, entry: Path) -> bool:
        """Load outside the scene, then commit one complete skeleton or none."""
        try:
            skeleton = self._loader(Path(entry))
        except Schema3Error as error:
            self._commit_failure(error)
            return False

        cleanup_error = self._clear_scene()
        if cleanup_error is not None:
            self._set_failure(cleanup_error, cleanup_error=cleanup_error)
            return False

        try:
            self.renderer.render(skeleton)
            self.renderer.fit(skeleton)
        except Schema3Error as error:
            self._commit_failure(error)
            return False

        self.skeleton = skeleton
        self.status = ViewerStatus.from_skeleton(skeleton)
        self.error = None
        self.cleanup_error = None
        return True

    def reset_camera(self) -> bool:
        """Reset the current camera and expose any failure as render state."""
        if self.skeleton is None:
            return False
        try:
            self.renderer.fit(self.skeleton)
        except Schema3Error as error:
            self.error = _camera_error(error)
            self.status = None
            return False
        except Exception as error:
            self.error = _camera_error(error)
            self.status = None
            return False

        self.status = ViewerStatus.from_skeleton(self.skeleton)
        self.error = None
        self.cleanup_error = None
        return True

    def run(self) -> None:
        """Open the interactive Viewer UI."""
        if self._ui_factory is not None:
            ui = self._ui_factory(self)
        else:
            from .ui import ViewerUI

            ui = ViewerUI(self)
        ui.run()

    def _commit_failure(self, error: Schema3Error) -> None:
        self._set_failure(error)
        self.cleanup_error = self._clear_scene()

    def _set_failure(
        self, error: Schema3Error, *, cleanup_error: Schema3Error | None = None
    ) -> None:
        self.skeleton = None
        self.status = None
        self.error = error
        self.cleanup_error = cleanup_error

    def _clear_scene(self) -> Schema3Error | None:
        try:
            complete = self.renderer.clear()
        except Exception as error:
            return _cleanup_error(error)
        if complete is False or bool(getattr(self.renderer, "cleanup_incomplete", False)):
            return _cleanup_error(RuntimeError("owned actor cleanup is incomplete"))
        return None


def _cleanup_error(error: Exception) -> Schema3Error:
    return Schema3Error(
        phase=Schema3Phase.RENDER,
        code=Schema3ErrorCode.RENDERING_ERROR,
        message="skeleton scene cleanup could not be completed",
        actual=str(error),
    )


def _camera_error(error: Exception) -> Schema3Error:
    if isinstance(error, Schema3Error) and error.phase is Schema3Phase.RENDER:
        return error
    return Schema3Error(
        phase=Schema3Phase.RENDER,
        code=Schema3ErrorCode.RENDERING_ERROR,
        message="skeleton camera could not be reset",
        actual=str(error),
    )
