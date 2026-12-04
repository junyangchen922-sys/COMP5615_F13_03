# ruff: noqa: E402
"""Offline D01 risk checks. All network responses are simulated."""

import datetime as dt
import io
from dataclasses import replace

import numpy as np
import pytest
from PIL import Image
from requests import Timeout

from scripts.demo_d01.common import export_result, read, setup_imports, sha, validate_svg, write

setup_imports()
from cv_experiment.schema3 import Vec3, default_sign_skeleton
from scripts.demo_d01.generation import request_config
from scripts.demo_d01.geometry import preview
from scripts.g01b import client
from scripts.pose_phase1.rig import CompletePose, load_rig


def test_fixed_shape_complete_pose_and_invalid_edit():
    sk = default_sign_skeleton("BSL", "B")
    asset, meshes, actual, matrix, scales, poses, diag = preview(sk)
    points = list(sk.left_hand.landmarks)
    points[8] = Vec3(points[8].x + 0.004, points[8].y, points[8].z)
    edited = replace(sk, left_hand=replace(sk.left_hand, landmarks=tuple(points)))
    _, _, _, edited_matrix, new_scales, _, after = preview(edited, scales)
    assert new_scales == scales
    for side in ("left", "right"):
        assert diag[side]["fixed_bone_lengths_m"] == after[side]["fixed_bone_lengths_m"]
        rig = load_rig(asset, side)
        pose = CompletePose.from_dict(rig, poses[side])
        recovered = rig.skinning(pose)
        recovered[:, :3, :] *= scales[side]
        np.testing.assert_allclose(recovered, matrix[list(rig.asset_indices)], atol=1e-12)
        for t in edited_matrix[list(rig.asset_indices), :3, :3]:
            np.testing.assert_allclose(np.linalg.svd(t, compute_uv=False), scales[side], atol=1e-10)
    points[8] = Vec3(5, 5, 5)
    with pytest.raises(ValueError):
        preview(replace(sk, left_hand=replace(sk.left_hand, landmarks=tuple(points))), scales)


class Response:
    def __init__(self, code=200, body=None, data=b"", headers=None):
        self.status_code = code
        self.body = body
        self.content = data
        self.headers = headers or {}

    def json(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, n):
        yield self.content


class Transport:
    def __init__(self, mode):
        self.mode = mode
        self.posts = 0
        self.gets = 0

    def post(self, *args, **kwargs):
        self.posts += 1
        assert kwargs["allow_redirects"] is False
        if self.mode == "timeout":
            raise Timeout()
        if self.mode == "auth":
            return Response(401, {"code": "InvalidApiKey", "request_id": "sim-auth"})
        if self.mode == "rate":
            return Response(429, {"code": "Throttling"}, headers={"Retry-After": "1"})
        if self.mode == "quota":
            return Response(400, {"code": "FreeQuotaExhausted"})
        return Response(
            200,
            {
                "request_id": "sim-01",
                "output": {
                    "choices": [
                        {"message": {"content": [{"image": "https://test.aliyuncs.com/a.png"}]}}
                    ]
                },
                "usage": {"image_count": 1},
            },
        )

    def get(self, *args, **kwargs):
        self.gets += 1
        if self.mode == "download":
            return Response(403)
        buf = io.BytesIO()
        Image.new("RGB", (1024, 1024), "white").save(buf, format="PNG")
        return Response(200, data=buf.getvalue())


@pytest.fixture
def prepared(tmp_path):
    p = tmp_path / "prepared"
    p.mkdir()
    for n in ("photo.png", "shaded.png", "structure.png"):
        Image.new("RGB", (64, 64), "white").save(p / n)
    (p / "prompt.txt").write_text("Simulated offline test", encoding="utf8")
    c = request_config("1024*1024")
    c["download_attempts"] = 1
    write(p / "config.json", c)
    write(
        p / "prepared.json",
        {
            "case": "simulated-test",
            "reference_order": ["photo.png", "shaded.png", "structure.png"],
            "files": {x.name: {"sha256": sha(x)} for x in p.iterdir()},
        },
    )
    quota = tmp_path / "confirmation.json"
    write(
        quota,
        {
            "checked_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "region": "singapore",
            "model": c["model"],
            "server_free_quota_only_effective": True,
            "remaining_images": 2,
            "user_confirmed": True,
        },
    )
    return (
        p,
        quota,
        {"DASHSCOPE_API_KEY": "simulated-not-a-secret", "DASHSCOPE_REGION": "singapore"},
    )


@pytest.mark.parametrize(
    "mode,status",
    [
        ("success", "downloaded"),
        ("auth", "rejected_no_auto_retry"),
        ("timeout", "outcome_unknown_no_auto_retry"),
        ("download", "download_failed"),
        ("rate", "rate_limited_no_auto_retry"),
        ("quota", "rejected_no_auto_retry"),
    ],
)
def test_request_failures_never_duplicate_post(prepared, tmp_path, mode, status):
    p, confirmation, env = prepared
    transport = Transport(mode)
    target = client.generate(p, confirmation, tmp_path / "ledger", transport, env)
    assert read(target / "state.json")["status"] == status
    with pytest.raises(client.GateError):
        client.generate(p, confirmation, tmp_path / "ledger", transport, env)
    assert transport.posts == 1
    assert "simulated-not-a-secret" not in (target / "state.json").read_text()
    if mode == "download":
        transport.mode = "success"
        client.resume_downloads(target, transport)
        assert transport.posts == 1 and read(target / "state.json")["status"] == "downloaded"


def test_missing_credentials_and_guard_do_not_post(prepared, tmp_path):
    p, confirmation, env = prepared
    transport = Transport("success")
    with pytest.raises(client.GateError):
        client.generate(p, confirmation, tmp_path / "ledger", transport, {})
    with pytest.raises(client.GateError):
        client.generate(p, None, tmp_path / "ledger", transport, env)
    assert transport.posts == 0


def test_png_survives_vector_failure(prepared, tmp_path, monkeypatch):
    from scripts.demo_d01 import generation, worker

    p, confirmation, env = prepared
    job = {
        "references_directory": str(p),
        "reference_hashes": {n: sha(p / n) for n in ("photo.png", "shaded.png", "structure.png")},
        "size": "1024*1024",
        "input_id": "simulated",
        "quota_confirmation": str(confirmation),
        "ledger": str(tmp_path / "ledger"),
    }
    dest = tmp_path / "job"
    dest.mkdir()

    def fail(*args):
        raise ValueError("deliberate vector rejection")

    monkeypatch.setattr(worker, "trace_png", fail)
    result = generation.generate(dest, job, Transport("success"), env)
    assert result["status"] == "png_ready_vector_failed"
    assert (dest / "original.png").is_file() and "svg" not in result


def test_safe_vector_export_preserves_original(tmp_path):
    p = tmp_path / "source.svg"
    p.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20"><metadata>{"publication_ready":false}</metadata><path fill="currentColor" fill-rule="evenodd" d="M0 0H20V20H0Z M5 5V15H15V5Z"/></svg>'  # noqa: E501
    )
    before = sha(p)
    out = tmp_path / "export.svg"
    export_result(p, out, {"publication_ready": False})
    assert sha(out) == before == sha(p)
    with pytest.raises(ValueError):
        export_result(p, p, {})
    p.write_text('<svg><image href="a.png"/><path fill="currentColor" d="M0 0L1 1"/></svg>')
    with pytest.raises(ValueError):
        validate_svg(p)
