"""Simulated AI only: consent binding, quota guards and persistent deduplication."""

import pytest
from PIL import Image

from scripts.demo_d01.common import read, sha
from scripts.demo_d01.generation import prepare
from scripts.demo_d01.test_offline import Transport
from scripts.demo_d01.upload_consent import bind_confirmation, consent_record
from scripts.g01b import client

ENV = {"DASHSCOPE_API_KEY": "simulated-not-a-secret", "DASHSCOPE_REGION": "singapore"}


def prepared_consent(tmp_path, value):
    source = tmp_path / f"refs-{value}"
    source.mkdir()
    for name in ("photo.png", "shaded.png", "structure.png"):
        Image.new("RGB", (64, 64), (value, 255, 255)).save(source / name)
    job = {
        "references_directory": str(source),
        "input_id": str(value),
        "size": "1024*1024",
        "reference_hashes": {
            n: sha(source / n) for n in ("photo.png", "shaded.png", "structure.png")
        },
        "upload_consent": consent_record(source, str(value), "1024*1024"),
    }
    dest = tmp_path / f"job-{value}"
    dest.mkdir()
    prepared = prepare(dest, job)
    confirmation = bind_confirmation(prepared, job)
    return prepared, confirmation, job


def test_three_separately_authorized_payloads_not_blocked_by_old_pilot_cap(tmp_path):
    transport = Transport("auth")
    for i in range(3):
        prepared, confirmation, _ = prepared_consent(tmp_path, i)
        target = client.generate(prepared, confirmation, tmp_path / "ledger", transport, ENV)
        state = read(target / "state.json")
        assert state["quota_scope"] == "single_explicit_payload"
        with pytest.raises(client.GateError, match="already reserved"):
            client.generate(prepared, confirmation, tmp_path / "ledger", transport, ENV)
    assert transport.posts == 3


def test_consent_cannot_authorize_changed_input_or_settings(tmp_path):
    prepared, confirmation, job = prepared_consent(tmp_path, 10)
    job["input_id"] = "different"
    with pytest.raises(ValueError, match="consent"):
        bind_confirmation(prepared, job)
    other, _, _ = prepared_consent(tmp_path, 20)
    transport = Transport("success")
    with pytest.raises(client.GateError, match="consent"):
        client.generate(other, confirmation, tmp_path / "ledger", transport, ENV)
    assert transport.posts == 0


def test_user_confirmation_does_not_skip_free_only_or_region_gate(tmp_path):
    prepared, confirmation, _ = prepared_consent(tmp_path, 30)
    c = read(prepared / "config.json")
    with pytest.raises(client.GateError):
        client.preflight(c, confirmation, {**ENV, "DASHSCOPE_REGION": "beijing"})
    with pytest.raises(client.GateError):
        client.preflight(c, None, ENV)
    with pytest.raises(client.GateError):
        client.preflight({**c, "free_quota_only": False}, confirmation, ENV)
