"""Focused safety/size tests. Synthetic images and quota records are fixtures only."""

import datetime as dt
import io
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap import read, save
from experiment import PREP, EvidenceResponse, GateError, contract, quota_check


def fixture_confirmation(tmp_path, expires):
    p = tmp_path / "synthetic-quota-fixture.json"
    save(
        p,
        {
            "region": "singapore",
            "model": "qwen-image-2.0-pro-2026-06-22",
            "checked_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "remaining_images": 1,
            "server_free_quota_only_effective": True,
            "user_confirmed": True,
            "quota_expires_at": expires.isoformat(),
            "deployment_scope": "International",
            "entitlement_source": "TEST ONLY: never usable as real account evidence",
            "covers_requested_size": "2048*2048",
        },
    )
    return p


def test_exact_historical_contract_and_single_request_budget():
    config, payload = contract()
    assert config["max_total_images"] == 1
    assert payload["parameters"]["size"] == "2048*2048"
    assert payload["parameters"]["seed"] == 7391 and payload["parameters"]["n"] == 1


def test_missing_confirmation_blocks_before_network():
    with pytest.raises(GateError, match="Missing account"):
        quota_check(
            None,
            read(PREP / "config.json"),
            {"DASHSCOPE_API_KEY": "test-only", "DASHSCOPE_REGION": "singapore"},
        )


def test_expired_quota_not_accepted(tmp_path):
    p = fixture_confirmation(tmp_path, dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1))
    with pytest.raises(GateError, match="expired"):
        quota_check(
            p,
            read(PREP / "config.json"),
            {"DASHSCOPE_API_KEY": "test-only", "DASHSCOPE_REGION": "singapore"},
        )


def test_unknown_scope_not_accepted(tmp_path):
    p = fixture_confirmation(tmp_path, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1))
    c = read(p)
    c["deployment_scope"] = "unknown"
    save(p, c)
    with pytest.raises(GateError, match="scope"):
        quota_check(
            p,
            read(PREP / "config.json"),
            {"DASHSCOPE_API_KEY": "test-only", "DASHSCOPE_REGION": "singapore"},
        )


def test_wrong_output_size_preserves_unmodified_bytes(tmp_path):
    raw = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(raw, format="PNG")
    data = raw.getvalue()

    class FakeDownload:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def iter_content(self, size):
            yield data

    target = tmp_path / "synthetic-download"
    with EvidenceResponse(FakeDownload(), target, 10000) as response:
        assert b"".join(response.iter_content(1000)) == data
    record = read(target / "received-01.json")
    assert record["actual_size"] == [16, 16]
    assert record["native_2048_dimensions_confirmed"] is False
    assert (target / "received-01.png").read_bytes() == data


def test_current_usable_balance_does_not_invent_expiry(tmp_path):
    p = fixture_confirmation(tmp_path, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1))
    c = read(p)
    c.update(
        {
            "quota_expires_at": None,
            "user_current_quota_valid_now": True,
            "guard_evidence_checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
    )
    save(p, c)
    result = quota_check(
        p,
        read(PREP / "config.json"),
        {"DASHSCOPE_API_KEY": "test-only", "DASHSCOPE_REGION": "singapore"},
    )
    assert result["quota_expires_at"] is None


def test_current_balance_does_not_bypass_free_only_guard(tmp_path):
    p = fixture_confirmation(tmp_path, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1))
    c = read(p)
    c.update(
        {
            "quota_expires_at": None,
            "user_current_quota_valid_now": True,
            "guard_evidence_checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "server_free_quota_only_effective": False,
        }
    )
    save(p, c)
    with pytest.raises(GateError, match="insufficient"):
        quota_check(
            p,
            read(PREP / "config.json"),
            {"DASHSCOPE_API_KEY": "test-only", "DASHSCOPE_REGION": "singapore"},
        )
