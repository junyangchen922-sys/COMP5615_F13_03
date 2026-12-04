"""A 429 can be retried only after cooldown and a new explicit payload approval."""

from datetime import datetime, timezone

import pytest

from scripts.g01b import client
from scripts.g01b.common import canonical, digest, read, sha, write_json
from tests.test_g01b import Fake, env, prepared as prepared


def approve(folder, quota, retry=False):
    config = read(folder / "config.json")
    fingerprint = digest(canonical({"endpoint": client.ENDPOINTS[config["region"]],
                                    "payload": client.build_request(folder, config)}))
    record = read(quota)
    record.update(scope="single_explicit_payload", request_fingerprint=fingerprint,
                  checked_at_utc=datetime.now(timezone.utc).isoformat(), retry_rate_limited=retry)
    write_json(quota, record)


def test_rate_limit_cooldown_then_new_approval_retries_only_once_and_preserves_history(prepared, monkeypatch):
    folder, quota, ledger = prepared
    approve(folder, quota)
    transport = Fake(status=429)
    first = client.generate(folder, quota, ledger, transport, env())
    before = sha(first / "state.json")
    approve(folder, quota, retry=True)
    with pytest.raises(client.GateError, match="cooldown"):
        client.generate(folder, quota, ledger, transport, env())
    assert transport.calls == 1
    deadline = read(first / "state.json")["retry_not_before_epoch"]
    monkeypatch.setattr(client.time, "time", lambda: deadline + 1)
    transport.status = 200
    second = client.generate(folder, quota, ledger, transport, env())
    assert second.parent == first and second != first
    assert sha(first / "state.json") == before
    assert read(second / "state.json")["status"] == "downloaded"
    assert read(second / "state.json")["retry_of"] == "state.json"
    assert transport.calls == 2 and transport.downloads == 1
    # Reopening/confirming cannot duplicate a successful or uncertain retry.
    approve(folder, quota, retry=True)
    with pytest.raises(client.GateError, match="already reserved"):
        client.generate(folder, quota, ledger, transport, env())
    assert transport.calls == 2


def test_same_approval_or_missing_retry_approval_never_reposts(prepared, monkeypatch):
    folder, quota, ledger = prepared
    approve(folder, quota, retry=True)
    transport = Fake(status=429)
    first = client.generate(folder, quota, ledger, transport, env())
    deadline = read(first / "state.json")["retry_not_before_epoch"]
    monkeypatch.setattr(client.time, "time", lambda: deadline + 1)
    with pytest.raises(client.GateError, match="already reserved"):
        client.generate(folder, quota, ledger, transport, env())
    approve(folder, quota, retry=False)
    with pytest.raises(client.GateError, match="already reserved"):
        client.generate(folder, quota, ledger, transport, env())
    assert transport.calls == 1


@pytest.mark.parametrize("status,timeout", [(200, False), (403, False), (503, False), (200, True)])
def test_success_rejection_or_uncertain_outcome_cannot_use_rate_retry(prepared, status, timeout):
    folder, quota, ledger = prepared
    approve(folder, quota)
    transport = Fake(status=status, timeout=timeout)
    first = client.generate(folder, quota, ledger, transport, env())
    before = sha(first / "state.json")
    approve(folder, quota, retry=True)
    with pytest.raises(client.GateError, match="already reserved"):
        client.generate(folder, quota, ledger, transport, env())
    assert transport.calls == 1 and sha(first / "state.json") == before


def test_unknown_retry_blocks_another_approval(prepared, monkeypatch):
    folder, quota, ledger = prepared
    approve(folder, quota)
    transport = Fake(status=429)
    first = client.generate(folder, quota, ledger, transport, env())
    monkeypatch.setattr(client.time, "time", lambda: read(first / "state.json")["retry_not_before_epoch"] + 1)
    approve(folder, quota, retry=True)
    transport.timeout = True
    second = client.generate(folder, quota, ledger, transport, env())
    assert read(second / "state.json")["status"] == "outcome_unknown_no_auto_retry"
    approve(folder, quota, retry=True)
    with pytest.raises(client.GateError, match="already reserved"):
        client.generate(folder, quota, ledger, transport, env())
    assert transport.calls == 2
