"""Per-request prompt checks; UI is real Qt, all provider transports are simulated."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from scripts.demo_d01.common import read, sha
from scripts.demo_d01.generation import prepare
from scripts.demo_d01.prompts import base_prompt, compose_prompt
from scripts.demo_d01.test_offline import Transport
from scripts.demo_d01.upload_consent import bind_confirmation, consent_record
from scripts.g01b import client


def source_images(folder):
    source = folder / "references"
    source.mkdir()
    for name in ("photo.png", "shaded.png", "structure.png"):
        Image.new("RGB", (64, 64), "white").save(source / name)
    return source


def prepare_job(folder, source, additional):
    consent = consent_record(source, "same-pose-camera", "2048*2048", additional)
    job = {
        "references_directory": str(source),
        "input_id": consent["input_id"], "size": "2048*2048",
        "reference_hashes": consent["reference_hashes"],
        "upload_consent": consent,
        "prompt_text": consent["prompt_text"],
        "additional_prompt": consent["additional_prompt"],
    }
    folder.mkdir()
    prepared = prepare(folder, job)
    return prepared, bind_confirmation(prepared, job), job


def test_empty_addition_preserves_base_exactly():
    assert compose_prompt(base_prompt(), " \n ") == base_prompt()


def test_user_instructions_reach_request_and_bound_consent(tmp_path):
    source = source_images(tmp_path)
    extra = "Clarify the thumb's visible upper edge. \u4e0d\u8981\u6539\u53d8\u624b\u52bf\u3002"
    prepared, confirmation, job = prepare_job(tmp_path / "job", source, extra)
    prompt = (prepared / "prompt.txt").read_bytes().decode("utf-8")
    assert prompt == compose_prompt(base_prompt(), extra)
    assert sha(prepared / "prompt.txt") == job["upload_consent"]["prompt_sha256"]
    payload = client.build_request(prepared, read(prepared / "config.json"))
    contents = payload["input"]["messages"][0]["content"]
    assert len([c for c in contents if "image" in c]) == 3
    assert contents[-1]["text"].endswith(extra)
    assert read(prepared / "prompt-settings.json")["additional_prompt"] == extra
    assert read(confirmation)["request_fingerprint"]
    (prepared / "prompt.txt").write_text(prompt + " Altered.", encoding="utf-8")
    with pytest.raises(ValueError, match="Prompt changed"):
        bind_confirmation(prepared, job)


def test_changed_prompt_is_new_payload_but_identical_post_stays_blocked(tmp_path):
    source = source_images(tmp_path)
    transport = Transport("auth")
    env = {"DASHSCOPE_API_KEY": "simulated-not-a-secret", "DASHSCOPE_REGION": "singapore"}
    fingerprints = []
    for index, extra in enumerate((
        "Clarify the thumb contour.", "Clarify the folded index finger.",
    )):
        prepared, confirmation, job = prepare_job(tmp_path / f"job-{index}", source, extra)
        fingerprints.append(read(confirmation)["request_fingerprint"])
        client.generate(prepared, confirmation, tmp_path / "ledger", transport, env)
        with pytest.raises(client.GateError, match="already reserved"):
            client.generate(prepared, confirmation, tmp_path / "ledger", transport, env)
    assert fingerprints[0] != fingerprints[1]
    assert transport.posts == 2



def test_studio_freezes_accepted_instructions_in_queued_job(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from scripts.demo_d01 import generation, upload_consent
    from scripts.demo_d01.common import setup_imports, write

    setup_imports()
    from scripts.demo_d01.studio import Studio

    source = source_images(tmp_path)
    write(source / "job.json", {"input_id": "current"})
    consent = consent_record(source, "current", "2048*2048", "Keep the thumb boundary clear.")
    monkeypatch.setattr(generation, "preflight", lambda *a: None)
    monkeypatch.setattr(upload_consent, "confirm_upload", lambda *a: consent)
    queued = []
    studio = SimpleNamespace(
        references=source, root=tmp_path,
        current_id=lambda: "current",
        size=SimpleNamespace(currentData=lambda: "2048*2048"),
        settings={}, task_note=SimpleNamespace(setText=lambda _: None),
        jobs=SimpleNamespace(start=queued.append),
    )
    Studio.submit_ai(studio)
    assert len(queued) == 1
    job = read(queued[0] / "job.json")
    assert job["prompt_text"] == consent["prompt_text"]
    assert job["additional_prompt"] == consent["additional_prompt"]
    prepared = prepare(queued[0], job)
    bind_confirmation(prepared, job)
    consent["additional_prompt"] = "Later draft"
    assert read(queued[0] / "job.json")["additional_prompt"] == "Keep the thumb boundary clear."


def test_prompt_dialog_typing_limit_accept_and_cancel(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), str(tmp_path)],
        capture_output=True, text=True, timeout=30,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def exercise(folder):
    from PySide6.QtCore import QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QPlainTextEdit, QPushButton

    from scripts.demo_d01.upload_consent import confirm_upload

    app = QApplication([])
    source = source_images(folder)
    errors = []
    text = (
        "On the open hand, clarify the visible upper thumb contour. "
        "\u4fdd\u6301\u539f\u6709\u624b\u52bf\u3002"
    )

    def edit_and_accept():
        dialog = app.activeModalWidget()
        try:
            assert isinstance(dialog, QDialog)
            base = dialog.findChild(QPlainTextEdit, "basePrompt")
            field = dialog.findChild(QPlainTextEdit, "additionalPrompt")
            button = dialog.findChild(QPushButton, "confirmGenerate")
            assert base.isReadOnly() and base.toPlainText() == base_prompt().replace("\r\n", "\n")
            assert field.toPlainText() == ""
            field.setPlainText("x" * 4001)
            assert not button.isEnabled()
            field.setPlainText(text)
            assert button.isEnabled()
            QTest.qWait(120)
            dialog.grab().save(str(folder / "prompt-dialog.png"))
            button.click()
        except Exception as exc:
            errors.append(repr(exc))
            if dialog:
                dialog.reject()

    QTimer.singleShot(100, edit_and_accept)
    record = confirm_upload(None, source, "pose", "2048*2048")
    assert not errors, errors
    assert record["additional_prompt"] == text
    assert record["prompt_text"] == compose_prompt(base_prompt(), text)

    def cancel():
        dialog = app.activeModalWidget()
        try:
            field = dialog.findChild(QPlainTextEdit, "additionalPrompt")
            assert field.toPlainText() == "", "Instructions must not leak to another generation"
            field.setPlainText("Cancelled instructions")
        except Exception as exc:
            errors.append(repr(exc))
        dialog.reject()

    QTimer.singleShot(100, cancel)
    assert confirm_upload(None, source, "another-pose", "2048*2048") is None
    assert not errors, errors
    print("Real Qt prompt entry passed; zero provider requests")


if __name__ == "__main__":
    exercise(Path(sys.argv[1]))
