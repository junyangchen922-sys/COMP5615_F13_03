"""Adapter around the existing free-only, single-POST Bailian client.

No alternative region, model, paid fallback, or automatic POST retry. The existing
client's quota gate is retained; explicit GUI consent is bound to one payload.
"""

import os
import shutil
from pathlib import Path

from scripts.g01b import client

from .common import ROOT, config, read, sha, write


def environment():
    env = dict(os.environ)
    if os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                for name in ("DASHSCOPE_API_KEY", "DASHCOPE_API_KEY", "DASHSCOPE_REGION"):
                    try:
                        env.setdefault(name, winreg.QueryValueEx(key, name)[0])
                    except OSError:
                        pass
        except OSError:
            pass
    if not env.get("DASHSCOPE_API_KEY") and env.get("DASHCOPE_API_KEY"):
        env["DASHSCOPE_API_KEY"] = env["DASHCOPE_API_KEY"]
    if not env.get("DASHSCOPE_API_KEY"):
        key_file = config().get("dashscope_api_key_file")
        if key_file:
            env["DASHSCOPE_API_KEY"] = Path(key_file).read_text(encoding="utf8").strip()
    env.setdefault("DASHSCOPE_REGION", request_config()["region"])
    return env


def request_config(size="2048*2048"):
    if size not in ("1024*1024", "2048*2048"):
        raise ValueError("Unsupported size")
    c = read(ROOT / "scripts/g01b/config.json")
    c["parameters"]["size"] = size
    # One image per explicit GUI consent; persistent ledger still prevents duplicate POST.
    c["max_total_images"] = 1
    return c


def preflight(size, confirmation):
    return client.connection_preflight(request_config(size), environment())



def reference_order(job):
    if job.get("mode") == "refine":
        names = job.get("reference_order")
        if names not in (["previous.png"], ["previous.png", "photo.png"]):
            raise ValueError("Refinement requires its prior PNG and optional original photo")
        return names
    return ["photo.png", "shaded.png", "structure.png"]


def prepare(dest, job):
    source = Path(job["references_directory"])
    names = reference_order(job)
    if set(job["reference_hashes"]) != set(names):
        raise ValueError("Reference set changed")
    for name, value in job["reference_hashes"].items():
        if sha(source / name) != value:
            raise ValueError("Frozen reference changed")
    prepared = dest / "prepared"
    prepared.mkdir()
    for name in names:
        shutil.copyfile(source / name, prepared / name)
    c = request_config(job["size"])
    write(prepared / "config.json", c)
    prompt = job.get("prompt_text")
    if prompt is None:
        # Existing jobs retain their original base-only behavior.
        shutil.copyfile(ROOT / "scripts/g01b/prompt.txt", prepared / "prompt.txt")
    else:
        from .prompts import validate_prompt

        validate_prompt(prompt)
        (prepared / "prompt.txt").write_bytes(prompt.encode("utf-8"))
    write(prepared / "prompt-settings.json", {
        "additional_prompt": job.get("additional_prompt", ""),
        "prompt_sha256": sha(prepared / "prompt.txt"),
        "base_prompt_sha256": job.get("upload_consent", {}).get("base_prompt_sha256"),
    })
    write(
        prepared / "prepared.json",
        {
            "case": job["input_id"],
            "reference_order": names,
            "source": (
                "Recorded parent AI PNG; no new 3D reconstruction"
                if job.get("mode") == "refine"
                else "D01 current frozen meshes and output camera; no historical substitute"
            ),
            "parent_result": job.get("parent_result"),
            "files": {p.name: {"sha256": sha(p)} for p in prepared.iterdir() if p.is_file()},
        },
    )
    return prepared


def generate(dest, job, transport=None, environ=None):
    write(dest / "status.json", {"status": "running", "phase": "ai_preparing"})
    prepared = prepare(dest, job)
    from .upload_consent import bind_confirmation

    confirmation = (
        bind_confirmation(prepared, job)
        if job.get("upload_consent")
        else job.get("quota_confirmation")
    )
    write(dest / "status.json", {"status": "running", "phase": "ai_waiting"})
    target = client.generate(
        prepared,
        confirmation,
        ledger=Path(job["ledger"]),
        transport=transport,
        environ=environ or environment(),
    )
    return finish_download(dest, job, target)


def recover(dest, job, transport=None):
    """GET-only recovery of a confirmed result; unknown generation stays unknown."""
    target = Path(job["request_directory"])
    client.resume_downloads(target, transport=transport)
    return finish_download(dest, job, target)


def finish_download(dest, job, target):
    from .worker import VectorizationRejected, trace_png, vectorization_summary

    state = read(target / "state.json")
    result = {
        "status": state["status"],
        "request_directory": str(target),
        "request_id": state.get("request_id"),
        "http_status": state.get("http_status"),
        "error_code": state.get("error_code"),
        "post_attempts": state["post_attempts"],
        "usage": state.get("usage"),
        "cost_verified": False,
    }
    if state["status"] != "downloaded":
        if state.get("retry_not_before_epoch"):
            result["retry_not_before_epoch"] = state["retry_not_before_epoch"]
        return result
    shutil.copyfile(target / state["generated_images"][0]["file"], dest / "original.png")
    result["png"] = "original.png"
    write(dest / "status.json", {**result, "status": "running", "phase": "vectorizing"})
    try:
        svg = trace_png(
            dest / "original.png",
            dest / "trace",
            {"job": job, "request_id": state.get("request_id"), "publication_ready": False},
        )
        result.update(
            status="complete", svg=str(svg.relative_to(dest)), **vectorization_summary(svg)
        )
    except (ValueError, OSError, RuntimeError) as exc:
        result["status"] = "png_ready_vector_failed"
        result["vector_error"] = (
            "structure_rejected" if isinstance(exc, VectorizationRejected) else "conversion_failed"
        )
    return result
