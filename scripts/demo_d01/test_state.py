# ruff: noqa: E402
"""D01 version/race and shutdown checks; no server is contacted."""

from types import SimpleNamespace

from scripts.demo_d01.common import setup_imports, write

setup_imports()
from scripts.demo_d01.app import DemoWindow
from scripts.demo_d01.jobs import Jobs
from scripts.demo_d01.studio import Studio


class Label:
    def setText(self, value):
        self.text = value


class Signal:
    def connect(self, callback):
        self.callback = callback


def fake_studio():
    records = []
    return SimpleNamespace(
        target=lambda: "new-target",
        current_id=lambda: "new-settings",
        task_note=Label(),
        refresh=lambda: None,
        want_ai=False,
        preview_directory="valid-preview",
        references="current-references",
        add_record=lambda *args: records.append(args),
        records=records,
    )


def test_late_result_is_historical_and_never_replaces_current_references(tmp_path):
    s = fake_studio()
    write(tmp_path / "job.json", {"kind": "references", "input_id": "old-settings"})
    Studio.finished(s, tmp_path, {"status": "complete"})
    assert s.references == "current-references"
    assert len(s.records) == 2
    assert all(record[-1] is False for record in s.records)
    assert "earlier settings" in s.task_note.text


def test_failed_or_late_preview_preserves_prior_geometry(tmp_path):
    s = fake_studio()
    s.show_mesh = lambda *_: (_ for _ in ()).throw(AssertionError("Unexpected scene change"))
    write(tmp_path / "job.json", {"kind": "preview", "input_id": "new-target"})
    Studio.finished(s, tmp_path, {"status": "failed"})
    assert s.preview_directory == "valid-preview"
    assert "unable to complete" in s.task_note.text
    write(tmp_path / "job.json", {"kind": "preview", "input_id": "old-target"})
    Studio.finished(s, tmp_path, {"status": "complete"})
    assert s.preview_directory == "valid-preview"


def test_detached_reference_never_submits_ai(tmp_path):
    s = fake_studio()
    s.want_ai = True
    s.submit_ai = lambda: (_ for _ in ()).throw(AssertionError("No POST allowed"))
    write(tmp_path / "job.json", {"kind": "references", "input_id": "new-settings"})
    Studio.finished(s, tmp_path, {"status": "complete", "local_wait_detached": True})
    assert s.want_ai is False and s.references == "current-references"


def test_external_vectorization_is_not_mislabeled_as_stale_pose(tmp_path):
    s = fake_studio()
    write(tmp_path / "job.json", {"kind": "trace", "input_id": None})
    Studio.finished(s, tmp_path, {"status": "complete", "png": "original.png", "svg": "final.svg"})
    assert all(record[-1] is True for record in s.records)
    assert "earlier settings" not in s.task_note.text


def test_duplicate_click_never_starts_a_second_process():
    assert Jobs.start(SimpleNamespace(busy=True), None) is False
    s = SimpleNamespace(jobs=SimpleNamespace(busy=True))
    Studio.generate_ai(s)


def test_close_waits_for_running_job_without_claiming_server_cancellation():
    called = []
    jobs = SimpleNamespace(busy=True, finished=Signal())
    w = SimpleNamespace(
        studio=SimpleNamespace(jobs=jobs, stop_waiting=lambda: called.append("detach")),
        status_label=Label(),
        close_when_idle=False,
        close=lambda: called.append("close"),
    )
    event = SimpleNamespace(ignore=lambda: called.append("ignore"))
    DemoWindow.closeEvent(w, event)
    assert called == ["detach", "ignore"]
    assert "cannot be cancelled" in w.status_label.text
    jobs.finished.callback()
    assert called[-1] == "close"


def test_operational_errors_are_specific_without_exposing_provider_text():
    from scripts.demo_d01.studio import status_message

    assert "authentication" in status_message({"http_status": 401})
    assert "Free image allowance" in status_message({"error_code": "FreeQuotaExhausted"})
    assert "Outcome unknown" in status_message({"status": "outcome_unknown_no_auto_retry"})
    assert "resume" in status_message({"status": "download_failed"})
    assert "conversion locally" in status_message({"status": "png_ready_vector_failed"})
    assert "secret-detail" not in status_message({"error_code": "secret-detail"})


def test_svg_completion_and_rejection_have_distinct_guidance():
    from scripts.demo_d01.studio import status_message

    message = status_message(
        {"status": "png_ready_vector_failed", "vector_error": "structure_rejected"}
    )
    assert "structure checks" in message and "No AI retry" in message
    assert "SVG ready" in status_message(
        {"status": "complete", "svg": "final.svg", "png": "original.png"}
    )
