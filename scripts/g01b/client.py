"""Synchronous DashScope adapter; one POST per approved attempt, free-only gate.

No server idempotency guarantee is claimed. Ambiguous POST outcomes permanently
reserve the local request and image allowance. An explicit 429 can receive a new
approved attempt after cooldown; download recovery only retries GET requests.
"""

import base64
import datetime as dt
import io
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from PIL import Image

from .common import ROOT, ROUTE, canonical, digest, read, sha, write_json

ENDPOINTS = {
    "singapore": "https://dashscope-intl.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
    "beijing": "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
}


class GateError(RuntimeError):
    pass


def connection_preflight(config, environ=None):
    env = os.environ if environ is None else environ
    if not env.get("DASHSCOPE_API_KEY"):
        raise GateError("Missing local DASHSCOPE_API_KEY; no network request made")
    region = config["region"]
    if region not in ENDPOINTS or env.get("DASHSCOPE_REGION") != region:
        raise GateError(
            "Explicit DASHSCOPE_REGION must match configuration; no network request made"
        )
    if config.get("free_quota_only") is not True:
        raise GateError("This experiment permits free-quota-only calls")


def preflight(config, confirmation, environ=None):
    connection_preflight(config, environ)
    region = config["region"]
    if not confirmation or not Path(confirmation).is_file():
        raise GateError(
            "Missing account quota confirmation and effective server Free Quota Only confirmation"
        )
    c = read(confirmation)
    checked = dt.datetime.fromisoformat(c["checked_at_utc"])
    if checked.tzinfo is None:
        raise GateError("Quota confirmation requires an explicit timezone")
    age = (dt.datetime.now(dt.timezone.utc) - checked).total_seconds()
    if not 0 <= age <= 86400:
        raise GateError("Quota confirmation must be from the last 24 hours")
    if not (
        c.get("region") == region
        and c.get("model") == config["model"]
        and c.get("server_free_quota_only_effective") is True
        and c.get("remaining_images", 0) >= config["max_total_images"]
        and c.get("user_confirmed") is True
    ):
        raise GateError("Free quota/region/model/guard confirmation is insufficient")
    return c


def build_request(prepared, config):
    prepared = Path(prepared)
    frozen = read(prepared / "prepared.json")
    for name, record in frozen["files"].items():
        if sha(prepared / name) != record["sha256"]:
            raise GateError("Prepared inputs or configuration changed; create a new preparation")
    if config != read(prepared / "config.json"):
        raise GateError("Request configuration does not match frozen preparation")
    params = config["parameters"]
    if params.get("n") != 1:
        raise GateError("Pilot permits one candidate per request")
    w, h = map(int, params["size"].split("*"))
    if not 512**2 <= w * h <= 2048**2 or min(w, h) <= 0:
        raise GateError("Output resolution outside API limits")
    if len(params.get("negative_prompt", "")) > 500:
        raise GateError("Negative prompt exceeds API limit")
    names = frozen["reference_order"]
    if not 1 <= len(names) <= 3:
        raise GateError("API requires 1-3 reference images")
    content = []
    for name in names:
        raw = (prepared / name).read_bytes()
        if len(raw) > 10 * 1024**2:
            raise GateError("Prepared reference exceeds 10 MB")
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            if im.format != "PNG":
                raise GateError("Prepared references must be PNG")
        content.append({"image": "data:image/png;base64," + base64.b64encode(raw).decode()})
    prompt = (prepared / "prompt.txt").read_text(encoding="utf8")
    # Conservative bound for the versioned English prompt; not a tokenizer guarantee.
    if len(prompt) > 4000:
        raise GateError("Pilot prompt exceeds conservative character bound")
    content.append({"text": prompt})
    return {
        "model": config["model"],
        "input": {"messages": [{"role": "user", "content": content}]},
        "parameters": params,
    }


def safe_field(value):
    # Never retain arbitrary remote error prose, URLs, auth headers or body echoes.
    if (
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", value)
        and not value.startswith("sk-")
    ):
        return value
    return None


def reserve(ledger, fingerprint, limit, record):
    ledger.mkdir(parents=True, exist_ok=True)
    lock = ledger / ".reservation.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise GateError(
            "Another reservation is active or crashed; inspect lock before recovery"
        ) from None
    try:
        os.close(fd)
        target = ledger / fingerprint
        histories = list(ledger.glob("*/state.json")) + list(ledger.glob("*/attempt-*/state.json"))
        for previous in histories:
            prior = read(previous)
            if prior.get("retry_not_before_epoch", 0) > time.time():
                raise GateError("Provider rate-limit cooldown is still active; no POST made")
        if target.exists():
            history = [target / "state.json"] + sorted(target.glob("attempt-*/state.json"))
            prior = read(history[-1])
            fresh_approval = (
                record.get("quota_confirmation_sha256") not in
                [read(path).get("quota_confirmation_sha256") for path in history]
                and dt.datetime.fromisoformat(record["quota_checked_at"]) >
                dt.datetime.fromisoformat(prior["quota_checked_at"])
            )
            if not (
                record.get("rate_limit_retry_authorized") is True
                and record.get("quota_scope") == "single_explicit_payload"
                and prior.get("status") == "rate_limited_no_auto_retry"
                and prior.get("http_status") == 429 and not prior.get("generated_images")
                and fresh_approval
            ):
                raise GateError(
                    "Request already reserved; inspect status or resume downloads; no duplicate POST"
                )
            record["retry_of"] = history[-1].relative_to(target).as_posix()
            target = target / f"attempt-{len(history) + 1:04d}"
        reserved = sum(
            1 for x in ledger.iterdir() if x.is_dir() and re.fullmatch(r"[0-9a-f]{64}", x.name)
        )
        if limit is not None and reserved >= limit:
            raise GateError(
                "Pilot image allowance already reserved, including uncertain/failed calls"
            )
        target.mkdir()
        write_json(target / "state.json", record)
        return target
    finally:
        lock.unlink()  # Only this process's successfully acquired lock, never evidence.


def generate(prepared, confirmation, ledger=None, transport=None, environ=None):
    prepared = Path(prepared).resolve()
    config = read(prepared / "config.json")
    quota = preflight(config, confirmation, environ)
    payload = build_request(prepared, config)
    env = os.environ if environ is None else environ
    endpoint = ENDPOINTS[config["region"]]
    fingerprint = digest(canonical({"endpoint": endpoint, "payload": payload}))
    ledger = ROOT / "output/g01b/requests" if ledger is None else Path(ledger)
    state = {
        "route": ROUTE,
        "implementation_sha256": {f.name: sha(f) for f in Path(__file__).parent.glob("*.py")},
        "status": "reserved_unknown_if_interrupted",
        "fingerprint": fingerprint,
        "model_requested": config["model"],
        "model_returned": None,
        "region": config["region"],
        "request_id": None,
        "publication_ready": False,
        "case": read(prepared / "prepared.json")["case"],
        "prepared_sha256": sha(prepared / "prepared.json"),
        "prepared_directory": str(prepared),
        "config_sha256": sha(prepared / "config.json"),
        "quota_confirmation_sha256": sha(confirmation),
        "quota_checked_at": quota["checked_at_utc"],
        "post_attempts": 1,
        "rate_limit_retry_authorized": quota.get("retry_rate_limited") is True,
        "generated_images": [],
        "manual_review": (
            "pending; automatic checks cannot establish correct gesture or finger count"
        ),
    }
    # A fresh, explicit GUI consent can authorize this exact payload only.
    # All legacy quota/region/free-only checks above still apply. Historical
    # experiments without a bound consent retain their cumulative pilot cap.
    per_request = quota.get("scope") == "single_explicit_payload"
    if per_request and quota.get("request_fingerprint") != fingerprint:
        raise GateError("Upload consent does not match the frozen request")
    state["quota_scope"] = "single_explicit_payload" if per_request else "pilot"
    state["quota_evidence"] = "operator confirmation; account balance not queried"
    target = reserve(
        ledger, fingerprint, None if per_request else config["max_total_images"], state
    )
    session = transport or requests.Session()
    # Session defaults perform no POST retry. Redirects are refused so the key cannot leak.
    start = time.perf_counter()
    try:
        response = session.post(
            endpoint,
            json=payload,
            headers={
                "Authorization": "Bearer " + env["DASHSCOPE_API_KEY"],
                "Content-Type": "application/json",
            },
            timeout=(config["connect_timeout_s"], config["read_timeout_s"]),
            allow_redirects=False,
        )
        state["http_status"] = response.status_code
        if len(response.content) > 2 * 1024**2:
            raise ValueError("Oversize response")
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not isinstance(body, dict):
            raise ValueError("Unexpected response shape")
        state["request_id"] = safe_field(body.get("request_id"))
        state["error_code"] = safe_field(body.get("code"))
        state["model_returned"] = safe_field(body.get("model"))
        if response.status_code == 429:
            state["status"] = "rate_limited_no_auto_retry"
            state["retry_after"] = safe_field(response.headers.get("Retry-After"))
            raw_delay = response.headers.get("Retry-After", "60")
            delay = int(raw_delay) if raw_delay.isdigit() else 60
            state["retry_not_before_epoch"] = time.time() + max(60, delay)
        elif response.status_code >= 500:
            state["status"] = "server_error_outcome_unknown_no_retry"
        elif response.status_code != 200 or body.get("code"):
            state["status"] = "rejected_no_auto_retry"
        else:
            urls = [
                item["image"]
                for choice in body.get("output", {}).get("choices", [])
                for item in choice.get("message", {}).get("content", [])
                if "image" in item
            ]
            if len(urls) != config["parameters"]["n"]:
                raise ValueError("Unexpected output count")
            usage = body.get("usage", {})
            state["usage"] = {
                k: usage[k]
                for k in ["image_count", "width", "height"]
                if isinstance(usage.get(k), (int, float))
            }
            # Signed URLs are temporary credentials: local ignored private recovery file only.
            write_json(target / ".download-links.private.json", {"urls": urls})
            state["status"] = "generated_download_pending"
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        state["status"] = "outcome_unknown_no_auto_retry"
        state["error_category"] = "transport_or_response_validation_failed"
    finally:
        state["generation_seconds"] = time.perf_counter() - start
        write_json(target / "state.json", state)
    if state["status"] == "generated_download_pending":
        resume_downloads(target, transport=session)
    return target


def validate_download_url(url):
    u = urlparse(url)
    if (
        u.scheme != "https"
        or u.username
        or u.password
        or u.port not in (None, 443)
        or not (u.hostname or "").endswith(".aliyuncs.com")
    ):
        raise ValueError("Unexpected output host; manual inspection required")


def resume_downloads(target, transport=None):
    target = Path(target)
    state = read(target / "state.json")
    if state["status"] == "downloaded":
        for row in state["generated_images"]:
            if sha(target / row["file"]) != row["sha256"]:
                raise GateError("Previously downloaded image changed")
        return state
    if state["status"] not in ["generated_download_pending", "download_failed"]:
        raise GateError("No known successful generation to download; POST will not be retried")
    config = read(Path(state["prepared_directory"]) / "config.json")
    if sha(Path(state["prepared_directory"]) / "config.json") != state["config_sha256"]:
        raise GateError("Frozen configuration changed")
    urls = read(target / ".download-links.private.json")["urls"]
    session = transport or requests.Session()
    start = time.perf_counter()
    images = []
    try:
        for index, url in enumerate(urls):
            validate_download_url(url)
            data = None
            for attempt in range(min(config["download_attempts"], 2)):
                try:
                    with session.get(
                        url, timeout=(10, 60), stream=True, allow_redirects=False
                    ) as r:
                        if r.status_code != 200:
                            raise ValueError("Download HTTP failure")
                        raw = bytearray()
                        for chunk in r.iter_content(65536):
                            raw.extend(chunk)
                            if len(raw) > config["download_max_bytes"]:
                                raise ValueError("Download exceeds byte limit")
                        data = bytes(raw)
                    with Image.open(io.BytesIO(data)) as im:
                        if im.format != "PNG" or im.width * im.height > 2048**2:
                            raise ValueError("Unexpected output format or dimensions")
                        im.load()
                        actual_size = list(im.size)
                    expected_size = list(map(int, config["parameters"]["size"].split("*")))
                    if actual_size != expected_size:
                        raise ValueError("Output size differs from explicit pilot canvas")
                    break
                except (requests.RequestException, ValueError, OSError):
                    data = None
                    if attempt + 1 < min(config["download_attempts"], 2):
                        time.sleep(1)
            if data is None:
                raise ValueError("Download failed; original request remains reserved")
            name = f"candidate-{index + 1:02d}.png"
            (target / name).write_bytes(data)
            images.append(
                {"file": name, "sha256": digest(data), "bytes": len(data), "size": actual_size}
            )
        state["generated_images"] = images
        state["status"] = "downloaded"
    except (ValueError, OSError, requests.RequestException):
        state["status"] = "download_failed"
        state["error_category"] = "download_or_image_validation_failed"
    state["download_seconds"] = time.perf_counter() - start
    write_json(target / "state.json", state)
    return state
