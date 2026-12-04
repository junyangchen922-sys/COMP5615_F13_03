from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.demo_d01 import inference
from scripts.demo_d01.common import read, write


def request(folder):
    return inference.ProcessImageRequest(
        folder / "photo.jpg",
        "BSL",
        "B",
        folder / "observations",
        folder / "hand.task",
        folder / "pose.task",
    )


@pytest.mark.parametrize("code", ["NO_HAND_DETECTED", "MODEL_NOT_FOUND", "OUTPUT_FAILED"])
def test_known_failure_survives_process_boundary(tmp_path, monkeypatch, code):
    def run(args, **kwargs):
        dest = Path(args[-1])
        inference.save_failure(
            dest,
            inference.ProcessingError(
                inference.ProcessingErrorCode(code),
                inference.ProcessingPhase.RUNNING_INFERENCE,
                "Specific failure",
                tmp_path / "photo.jpg",
            ),
        )
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(inference.subprocess, "run", run)
    with pytest.raises(inference.ProcessingError) as caught:
        inference.isolated_process(request(tmp_path))
    assert caught.value.code.value == code
    assert caught.value.path == tmp_path / "photo.jpg"
    status = read(next(tmp_path.glob("detection-*")) / "status.json")
    assert status["status"] == "failed" and status["code"] == code


def test_native_crash_has_failed_status_and_no_fabricated_result(tmp_path, monkeypatch):
    monkeypatch.setattr(inference.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=-1))
    with pytest.raises(inference.ProcessingError) as caught:
        inference.isolated_process(request(tmp_path))
    assert caught.value.code is inference.ProcessingErrorCode.INFERENCE_FAILED
    dest = next(tmp_path.glob("detection-*"))
    assert read(dest / "status.json")["status"] == "failed"
    assert not (dest / "result.json").exists()


def test_timeout_is_recorded_without_automatic_retry(tmp_path, monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        raise inference.subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(inference.subprocess, "run", run)
    with pytest.raises(inference.ProcessingError, match="timed out"):
        inference.isolated_process(request(tmp_path))
    assert len(calls) == 1
    assert read(next(tmp_path.glob("detection-*")) / "status.json")["status"] == "failed"


def test_child_serializes_no_hand_without_output_success(tmp_path, monkeypatch):
    req = request(tmp_path)
    write(tmp_path / "job.json", {k: str(v) for k, v in asdict(req).items()})
    monkeypatch.setattr(inference.sys, "argv", ["inference", str(tmp_path)])

    def fail(*args):
        raise inference.ProcessingError(
            inference.ProcessingErrorCode.NO_HAND_DETECTED,
            inference.ProcessingPhase.RUNNING_INFERENCE,
            "No hand",
            req.image_path,
        )

    monkeypatch.setattr(inference, "process_one_image", fail)
    assert inference.main() == 1
    assert read(tmp_path / "error.json")["code"] == "NO_HAND_DETECTED"
    assert read(tmp_path / "status.json")["status"] == "failed"
    assert not (tmp_path / "result.json").exists()
