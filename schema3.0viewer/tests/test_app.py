from __future__ import annotations

from pathlib import Path

from schema3_viewer.app import ViewerApp

from cv_experiment.schema3 import (
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    SignSkeleton,
    default_sign_skeleton,
)


class FakeRenderer:
    def __init__(self) -> None:
        self.events: list[str] = []

    def clear(self) -> bool:
        self.events.append("clear")
        return True

    def render(self, skeleton: SignSkeleton) -> None:
        self.events.append(f"render:{skeleton.sign_language}:{skeleton.symbol}")

    def fit(self, skeleton: SignSkeleton) -> None:
        self.events.append(f"fit:{skeleton.symbol}")


def _invalid_hand(path: Path) -> SignSkeleton:
    raise Schema3Error(
        phase=Schema3Phase.VALIDATE,
        code=Schema3ErrorCode.INVALID_HAND_SCHEMA,
        message="invalid hand",
        file=str(path),
        field_path="landmarks[4].x",
        expected="finite number",
        actual="bad",
    )


def test_success_commits_one_complete_scene_after_loading() -> None:
    renderer = FakeRenderer()
    skeleton = default_sign_skeleton("ASL", "A")
    load_events: list[str] = []

    def loader(path: Path) -> SignSkeleton:
        load_events.append(f"load:{path}")
        assert renderer.events == []
        return skeleton

    app = ViewerApp(renderer, loader=loader)

    assert app.load(Path("ASL_A")) is True

    assert load_events == ["load:ASL_A"]
    assert renderer.events == ["clear", "render:ASL:A", "fit:A"]
    assert app.skeleton is skeleton
    assert app.error is None
    assert app.status is not None
    assert app.status.sign_language == "ASL"
    assert app.status.symbol == "A"
    assert app.status.schema_version == "3.0"
    assert app.status.body_count == 8
    assert app.status.left_hand_count == 21
    assert app.status.right_hand_count == 21
    assert app.status.total_count == 50
    assert app.status.body_status == "default"
    assert app.status.left_hand_status == "default"
    assert app.status.right_hand_status == "default"


def test_load_failure_clears_old_scene_and_never_renders_partial() -> None:
    renderer = FakeRenderer()
    app = ViewerApp(renderer, loader=_invalid_hand)

    assert app.load(Path("bad")) is False

    assert renderer.events == ["clear"]
    assert app.skeleton is None
    assert app.status is None
    assert app.error is not None
    assert app.error.code is Schema3ErrorCode.INVALID_HAND_SCHEMA


def test_failure_after_success_clears_only_owned_scene_state() -> None:
    renderer = FakeRenderer()
    valid = default_sign_skeleton("ASL", "A")
    calls = 0

    def loader(path: Path) -> SignSkeleton:
        nonlocal calls
        calls += 1
        if calls == 1:
            return valid
        return _invalid_hand(path)

    app = ViewerApp(renderer, loader=loader)

    assert app.load(Path("good")) is True
    renderer.events.clear()
    assert app.load(Path("bad")) is False

    assert renderer.events == ["clear"]
    assert app.skeleton is None
    assert app.status is None
    assert app.error is not None


def test_retry_after_failure_replaces_error_with_complete_state() -> None:
    renderer = FakeRenderer()
    valid = default_sign_skeleton("ASL", "B")
    calls = 0

    def loader(path: Path) -> SignSkeleton:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _invalid_hand(path)
        return valid

    app = ViewerApp(renderer, loader=loader)

    assert app.load(Path("bad")) is False
    renderer.events.clear()
    assert app.load(Path("good")) is True

    assert renderer.events == ["clear", "render:ASL:B", "fit:B"]
    assert app.skeleton is valid
    assert app.error is None
    assert app.status is not None
    assert app.status.symbol == "B"


def test_render_failure_rolls_back_the_new_scene_to_structured_error() -> None:
    class FailingRenderer(FakeRenderer):
        def render(self, skeleton: SignSkeleton) -> None:
            super().render(skeleton)
            raise Schema3Error(
                phase=Schema3Phase.RENDER,
                code=Schema3ErrorCode.RENDERING_ERROR,
                message="render failed",
            )

    renderer = FailingRenderer()
    app = ViewerApp(renderer, loader=lambda _path: default_sign_skeleton("ASL", "A"))

    assert app.load(Path("ASL_A")) is False

    assert renderer.events == ["clear", "render:ASL:A", "clear"]
    assert app.skeleton is None
    assert app.status is None
    assert app.error is not None
    assert app.error.phase is Schema3Phase.RENDER


def test_run_uses_an_injected_ui_without_opening_a_window() -> None:
    class FakeUI:
        def __init__(self) -> None:
            self.run_count = 0

        def run(self) -> None:
            self.run_count += 1

    ui = FakeUI()
    app = ViewerApp(
        FakeRenderer(),
        loader=lambda _path: default_sign_skeleton("ASL", "A"),
        ui_factory=lambda _app: ui,
    )

    app.run()

    assert ui.run_count == 1


def test_failure_preserves_original_error_when_scene_cleanup_raises() -> None:
    class RaisingCleanupRenderer(FakeRenderer):
        def clear(self) -> bool:
            raise OSError("VTK cleanup failed")

    app = ViewerApp(RaisingCleanupRenderer(), loader=_invalid_hand)

    assert app.load(Path("bad")) is False

    assert app.skeleton is None
    assert app.status is None
    assert app.error is not None
    assert app.error.phase is Schema3Phase.VALIDATE
    assert app.error.code is Schema3ErrorCode.INVALID_HAND_SCHEMA
    assert app.cleanup_error is not None
    assert app.cleanup_error.phase is Schema3Phase.RENDER


def test_incomplete_cleanup_blocks_commit_and_can_be_retried() -> None:
    class RetryCleanupRenderer(FakeRenderer):
        def __init__(self) -> None:
            super().__init__()
            self.fail_cleanup = True
            self.cleanup_incomplete = False

        def clear(self) -> bool:
            self.events.append("clear")
            self.cleanup_incomplete = self.fail_cleanup
            return not self.fail_cleanup

    renderer = RetryCleanupRenderer()
    skeleton = default_sign_skeleton("ASL", "A")
    app = ViewerApp(renderer, loader=lambda _path: skeleton)

    assert app.load(Path("ASL_A")) is False
    assert renderer.events == ["clear"]
    assert app.skeleton is None
    assert app.status is None
    assert app.error is not None
    assert app.error.phase is Schema3Phase.RENDER
    assert app.cleanup_error is not None

    renderer.fail_cleanup = False
    renderer.events.clear()
    assert app.load(Path("ASL_A")) is True
    assert renderer.events == ["clear", "render:ASL:A", "fit:A"]
    assert app.skeleton is skeleton
    assert app.status is not None
    assert app.error is None
    assert app.cleanup_error is None
