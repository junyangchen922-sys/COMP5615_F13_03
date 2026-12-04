"""Offline contract tests. Fake transports are NEVER experimental candidates."""

import io
import json
from datetime import datetime, timezone

import numpy as np
import pytest
import requests
from PIL import Image, ImageDraw

from scripts.g01b.client import GateError, build_request, generate, preflight, resume_downloads
from scripts.g01b.common import HERE, read, sha, write_json
from scripts.g01b.trace import inspect_svg, trace_image


@pytest.fixture
def prepared(tmp_path):
    folder = tmp_path / "prepared"
    folder.mkdir()
    config = read(HERE / "config.json")
    write_json(folder / "config.json", config)
    (folder / "prompt.txt").write_text("Preserve the input gesture as black line art.")
    for name in ["photo.png", "shaded.png", "structure.png"]:
        im = Image.new("RGB", (1024, 1024), "white")
        ImageDraw.Draw(im).ellipse((200, 200, 700, 700), outline="black", width=4)
        im.save(folder / name)
    write_json(
        folder / "prepared.json",
        {
            "case": "synthetic_contract_test_NOT_hand_evidence",
            "reference_order": ["photo.png", "shaded.png", "structure.png"],
            "files": {f.name: {"sha256": sha(f)} for f in folder.iterdir()},
        },
    )
    quota = tmp_path / "quota.json"
    write_json(
        quota,
        {
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "region": "singapore",
            "model": config["model"],
            "server_free_quota_only_effective": True,
            "remaining_images": 2,
            "user_confirmed": True,
        },
    )
    return folder, quota, tmp_path / "ledger"


def env():
    return {"DASHSCOPE_API_KEY": "test-placeholder-NOT-a-real-key", "DASHSCOPE_REGION": "singapore"}


class Response:
    def __init__(self, status=200, body=None, raw=None):
        self.status_code = status
        self.body = body or {
            "request_id": "test-request",
            "output": {
                "choices": [
                    {
                        "message": {
                            "content": [
                                {
                                    "image": "https://test.oss-ap-southeast-1.aliyuncs.com/test.png?signature=PRIVATE"
                                }
                            ]
                        }
                    }
                ]
            },
            "usage": {"image_count": 1},
        }
        self.content = raw if raw is not None else json.dumps(self.body).encode()
        self.headers = {"Retry-After": "60"}

    def json(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, size):
        yield self.content


class Fake:
    def __init__(self, status=200, timeout=False, corrupt=False):
        self.calls = 0
        self.downloads = 0
        self.status = status
        self.timeout = timeout
        self.corrupt = corrupt

    def post(self, url, **kwargs):
        self.calls += 1
        assert "dashscope-intl.aliyuncs.com" in url
        assert kwargs["allow_redirects"] is False
        if self.timeout:
            raise requests.Timeout("Potentially sensitive transport error")
        return Response(self.status)

    def get(self, url, **kwargs):
        self.downloads += 1
        assert "headers" not in kwargs  # Never forward the API key to image storage.
        b = io.BytesIO()
        Image.new("RGB", (1024, 1024), "white").save(b, format="PNG")
        return Response(raw=b"not a PNG" if self.corrupt else b.getvalue())


def test_missing_key_and_region_block_without_network(prepared):
    folder, quota, ledger = prepared
    t = Fake()
    with pytest.raises(GateError, match="Missing"):
        generate(folder, quota, ledger, t, {})
    with pytest.raises(GateError, match="REGION"):
        generate(folder, quota, ledger, t, {**env(), "DASHSCOPE_REGION": "beijing"})
    assert t.calls == 0 and not ledger.exists()


def test_free_only_requires_effective_server_guard(prepared):
    folder, quota, ledger = prepared
    c = read(quota)
    c["server_free_quota_only_effective"] = False
    write_json(quota, c)
    t = Fake()
    with pytest.raises(GateError, match="insufficient"):
        generate(folder, quota, ledger, t, env())
    assert t.calls == 0


def test_expired_quota_confirmation_blocks(prepared):
    folder, quota, _ = prepared
    c = read(quota)
    c["checked_at_utc"] = "2000-01-01T00:00:00+00:00"
    write_json(quota, c)
    with pytest.raises(GateError, match="24 hours"):
        preflight(read(folder / "config.json"), quota, env())


def test_prepared_inputs_are_hash_locked(prepared):
    folder, _, _ = prepared
    (folder / "prompt.txt").write_text("Changed")
    with pytest.raises(GateError, match="changed"):
        build_request(folder, read(folder / "config.json"))


def test_success_download_and_duplicate_prevention(prepared):
    folder, quota, ledger = prepared
    t = Fake()
    target = generate(folder, quota, ledger, t, env())
    state = read(target / "state.json")
    assert state["status"] == "downloaded" and state["model_returned"] is None
    with pytest.raises(GateError, match="already reserved"):
        generate(folder, quota, ledger, t, env())
    resume_downloads(target, t)
    assert t.calls == 1 and t.downloads == 1
    public = (target / "state.json").read_text()
    assert env()["DASHSCOPE_API_KEY"] not in public
    assert "signature=" not in public and "PRIVATE" not in public


def test_timeout_reserves_request_and_does_not_retry(prepared):
    folder, quota, ledger = prepared
    t = Fake(timeout=True)
    target = generate(folder, quota, ledger, t, env())
    assert read(target / "state.json")["status"] == "outcome_unknown_no_auto_retry"
    with pytest.raises(GateError):
        generate(folder, quota, ledger, t, env())
    with pytest.raises(GateError):
        resume_downloads(target, t)
    assert t.calls == 1 and t.downloads == 0
    assert "sensitive" not in (target / "state.json").read_text()


@pytest.mark.parametrize(
    "status,expected",
    [
        (429, "rate_limited_no_auto_retry"),
        (403, "rejected_no_auto_retry"),
        (503, "server_error_outcome_unknown_no_retry"),
    ],
)
def test_api_failures_are_recorded_without_retry(prepared, status, expected):
    folder, quota, ledger = prepared
    t = Fake(status=status)
    target = generate(folder, quota, ledger, t, env())
    assert read(target / "state.json")["status"] == expected
    assert t.calls == 1 and t.downloads == 0


def test_download_resume_never_regenerates(prepared, monkeypatch):
    monkeypatch.setattr("scripts.g01b.client.time.sleep", lambda _: None)
    folder, quota, ledger = prepared
    t = Fake(corrupt=True)
    target = generate(folder, quota, ledger, t, env())
    assert read(target / "state.json")["status"] == "download_failed"
    assert t.downloads == 2
    t.corrupt = False
    assert resume_downloads(target, t)["status"] == "downloaded"
    assert t.calls == 1


def test_quota_allowance_includes_uncertain_calls(prepared):
    folder, quota, ledger = prepared
    t = Fake(timeout=True)
    generate(folder, quota, ledger, t, env())
    for seed in [7392, 7393]:
        c = read(folder / "config.json")
        c["parameters"]["seed"] = seed
        write_json(folder / "config.json", c)
        m = read(folder / "prepared.json")
        m["files"]["config.json"]["sha256"] = sha(folder / "config.json")
        write_json(folder / "prepared.json", m)
        if seed == 7392:
            generate(folder, quota, ledger, t, env())
        else:
            with pytest.raises(GateError, match="allowance"):
                generate(folder, quota, ledger, t, env())
    assert t.calls == 2


def test_vector_preserves_holes_separate_strokes_and_metadata(tmp_path):
    im = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((100, 100, 400, 400), outline="black", width=5)
    d.line((500, 120, 500, 500), fill="black", width=4)
    d.line((510, 120, 510, 500), fill="black", width=4)
    source = tmp_path / "test.png"
    im.save(source)
    result = trace_image(
        source,
        tmp_path / "trace",
        read(HERE / "config.json")["trace"],
        {"origin": "synthetic_test_NOT_hand"},
    )
    svg = (tmp_path / "trace/final.svg").read_text()
    assert inspect_svg(svg)["real_vector_paths"]
    assert "<image" not in svg and "evenodd" in svg
    q = np.asarray(Image.open(tmp_path / "trace/qt.png").convert("L"))
    assert q[250, 250] > 240 and q[200, 505] > 240
    assert q[200, 500] < 100 and q[200, 510] < 100
    assert result["qt_source_ink_iou"] > 0.95
    assert result["anatomy_automatically_validated"] is False


@pytest.mark.parametrize("color", ["white", "black"])
def test_blank_and_dense_images_are_rejected(tmp_path, color):
    path = tmp_path / "bad.png"
    Image.new("RGB", (512, 512), color).save(path)
    with pytest.raises(ValueError, match="Blank or overly dense"):
        trace_image(path, tmp_path / "trace", read(HERE / "config.json")["trace"], {})


def test_rate_limit_blocks_a_different_request(prepared):
    folder, quota, ledger = prepared
    transport = Fake(status=429)
    generate(folder, quota, ledger, transport, env())
    c = read(folder / "config.json")
    c["parameters"]["seed"] += 1
    write_json(folder / "config.json", c)
    manifest = read(folder / "prepared.json")
    manifest["files"]["config.json"]["sha256"] = sha(folder / "config.json")
    write_json(folder / "prepared.json", manifest)
    with pytest.raises(GateError, match="cooldown"):
        generate(folder, quota, ledger, transport, env())
    assert transport.calls == 1


def test_malformed_response_is_unknown_and_not_success(prepared):
    folder, quota, ledger = prepared

    class Broken(Fake):
        def post(self, *args, **kwargs):
            self.calls += 1
            return Response(body=["not a response object"])

    transport = Broken()
    result = generate(folder, quota, ledger, transport, env())
    assert read(result / "state.json")["status"] == "outcome_unknown_no_auto_retry"
    assert transport.calls == 1 and transport.downloads == 0


def test_unexpected_download_host_gets_no_request(prepared):
    folder, quota, ledger = prepared

    class WrongHost(Fake):
        def post(self, *args, **kwargs):
            self.calls += 1
            return Response(
                body={
                    "output": {
                        "choices": [
                            {
                                "message": {
                                    "content": [
                                        {"image": "https://untrusted.example/candidate.png"}
                                    ]
                                }
                            }
                        ]
                    }
                }
            )

    transport = WrongHost()
    result = generate(folder, quota, ledger, transport, env())
    assert read(result / "state.json")["status"] == "download_failed"
    assert transport.downloads == 0


def test_packaged_labels_come_from_verified_observation_source(tmp_path):
    from scripts.g01b.package import labels_from_source

    source = tmp_path / "source"
    source.mkdir()
    body = source / "body.json"
    write_json(body, {"sign_language": "BSL", "symbol": "sample-not-case-name"})
    audit = tmp_path / "input-audit.json"
    write_json(audit, {"source": str(source), "source_sha256": {"body.json": sha(body)}})
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    write_json(
        prepared / "prepared.json", {"sources": [{"file": str(audit), "sha256": sha(audit)}]}
    )
    result = labels_from_source(prepared)
    assert result["language"] == "BSL" and result["letter"] == "sample-not-case-name"
    write_json(body, {"sign_language": "BSL", "symbol": "changed"})
    with pytest.raises(ValueError, match="Label source changed"):
        labels_from_source(prepared)
