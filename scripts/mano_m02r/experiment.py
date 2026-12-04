"""One size-only request, preserving raw download evidence even on size mismatch."""

import argparse
import copy
import datetime as dt
import io
import shutil

import requests
from bootstrap import OUT, ROOT, read, save, sha
from PIL import Image, ImageDraw, ImageFont

from scripts.g01b.client import (
    ENDPOINTS,
    GateError,
    build_request,
    generate,
    preflight,
    resume_downloads,
)
from scripts.g01b.common import canonical, digest

OLD = ROOT / "output/g01b/prepared/E_05"
PREP = OUT / "prepared-2048"
LEDGER = OUT / "requests"
PROTOCOL = ROOT / "scripts/mano_m02r/protocol.json"


def contract():
    p = read(PROTOCOL)
    for f, h in p["locked_files"].items():
        if sha(ROOT / f) != h:
            raise GateError("Frozen input/helper changed; do not send request")
    config = read(PREP / "config.json")
    old = build_request(OLD, read(OLD / "config.json"))
    new = build_request(PREP, config)
    check = copy.deepcopy(old)
    check["parameters"]["size"] = "2048*2048"
    if check != new:
        raise GateError("Request differs by more than output size")
    fp = digest(canonical({"endpoint": ENDPOINTS[config["region"]], "payload": old}))
    if fp != p["historical_request_fingerprint"]:
        raise GateError("Historical request cannot be reproduced")
    if config["max_total_images"] != 1:
        raise GateError("Plan A permits one new request only")
    return config, new


def quota_check(path, config, environ=None):
    c = preflight(config, path, environ)
    now = dt.datetime.now(dt.timezone.utc)
    expiry_text = c.get("quota_expires_at")
    if expiry_text:
        try:
            expiry = dt.datetime.fromisoformat(expiry_text)
        except (TypeError, ValueError):
            raise GateError("Invalid quota expiration evidence") from None
        if expiry.tzinfo is None or expiry <= now + dt.timedelta(minutes=5):
            raise GateError("Quota expiration is missing timezone, expired or too close")
    else:
        # Current usable balance can be affirmed without inventing an expiry date.
        # The inherited server-side free-only protection remains mandatory in preflight.
        checked = dt.datetime.fromisoformat(c["checked_at_utc"])
        guard_checked = dt.datetime.fromisoformat(c.get("guard_evidence_checked_at", ""))
        if not (
            c.get("user_current_quota_valid_now") is True
            and 0 <= (now - checked).total_seconds() <= 900
            and guard_checked.tzinfo is not None
            and 0 <= (now - guard_checked).total_seconds() <= 86400
        ):
            raise GateError("Unknown expiry needs fresh current-balance and guard evidence")
    if not c.get("entitlement_source") or c.get("deployment_scope") != "International":
        raise GateError("Explicit account entitlement source and International scope required")
    if c.get("covers_requested_size") != "2048*2048":
        raise GateError("Account confirmation must cover the requested output size")
    return c


class EvidenceResponse:
    def __init__(self, response, target, limit):
        self.response = response
        self.status_code = response.status_code
        self.target = target
        self.limit = limit

    def __enter__(self):
        self.response.__enter__()
        return self

    def __exit__(self, *args):
        return self.response.__exit__(*args)

    def iter_content(self, size):
        raw = bytearray()
        for chunk in self.response.iter_content(size):
            if len(raw) + len(chunk) > self.limit:
                raise ValueError("Oversize download; not an image result")
            raw.extend(chunk)
            yield chunk
        if self.status_code != 200:
            return
        self.target.mkdir(parents=True, exist_ok=True)
        index = len(list(self.target.glob("received-*.json"))) + 1
        info = {"bytes": len(raw), "sha256": digest(bytes(raw)), "unmodified_response_bytes": True}
        try:
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                info.update(
                    {
                        "format": im.format,
                        "actual_size": list(im.size),
                        "native_2048_dimensions_confirmed": im.format == "PNG"
                        and im.size == (2048, 2048),
                    }
                )
            suffix = ".png" if info["format"] == "PNG" else ".bin"
        except (OSError, ValueError):
            suffix = ".bin"
            info["invalid_image"] = True
        file = self.target / f"received-{index:02d}{suffix}"
        file.write_bytes(raw)
        info["file"] = file.name
        save(file.with_suffix(".json"), info)


class EvidenceSession(requests.Session):
    def __init__(self, target, limit):
        super().__init__()
        self.target = target
        self.limit = limit

    def get(self, *args, **kwargs):
        return EvidenceResponse(super().get(*args, **kwargs), self.target, self.limit)


def prepare():
    PREP.mkdir(parents=True, exist_ok=False)
    old = read(OLD / "prepared.json")
    config = read(OLD / "config.json")
    historical = build_request(OLD, config)
    fingerprint = digest(
        canonical({"endpoint": ENDPOINTS[config["region"]], "payload": historical})
    )
    state = read(ROOT / "output/g01b/requests" / fingerprint / "state.json")
    if state["status"] != "downloaded" or sha(OLD / "prepared.json") != state["prepared_sha256"]:
        raise GateError("Historical traceability failed")
    image = ROOT / "output/g01b/deliverables/E_05/candidate.png"
    if sha(image) != state["generated_images"][0]["sha256"]:
        raise GateError("Historical PNG changed")
    for name in old["reference_order"] + ["prompt.txt"]:
        shutil.copyfile(OLD / name, PREP / name)
    config["parameters"]["size"] = "2048*2048"
    config["max_total_images"] = 1
    save(PREP / "config.json", config)
    prepared = {
        "case": "E_05_M02R_A_2048",
        "route": "M02-R-v01",
        "reference_order": old["reference_order"],
        "publication_ready": False,
        "files": {
            p.name: {"sha256": sha(p), "bytes": p.stat().st_size}
            for p in PREP.iterdir()
            if p.is_file()
        },
    }
    save(PREP / "prepared.json", prepared)
    protocol = {
        "experiment": "M02-R-v01",
        "plan": "A",
        "max_new_POSTs": 1,
        "n": 1,
        "case": "E_05",
        "selection_reason": (
            "Existing traceable sample with long contour, nail and palm marks, "
            "fingertip contact and narrow finger gaps"
        ),
        "historical_png": str(image.relative_to(ROOT).as_posix()),
        "historical_png_sha256": sha(image),
        "historical_size": [1024, 1024],
        "historical_request_fingerprint": fingerprint,
        "historical_request_id": state["request_id"],
        "model": config["model"],
        "region": config["region"],
        "new_size": "2048*2048",
        "same_seed": config["parameters"]["seed"],
        "only_HTTP_payload_difference": "parameters.size",
        "reference_model": "Historical Hands Rigged; NOT new MANO/M02-G references",
        "randomness_limit": (
            "Same seed does not guarantee identical content across size or service time"
        ),
        "trace": (
            "Frozen M02 v04, no M02-S candidate adoption; PNG normalized to 1024 "
            "with Lanczos before trace"
        ),
        "trace_config": "scripts/mano_m02/trace-v04.json",
        "regions": read(ROOT / "scripts/mano_m02s/protocol.json")["regions"]["E_05"],
        "region_policy": (
            "Preselected normalized regions. If composition changes, retain fixed "
            "crops and record semantic mismatch; no automatic registration"
        ),
        "locked_files": {},
    }
    files = [
        image,
        OLD / "prepared.json",
        OLD / "config.json",
        OLD / "prompt.txt",
        ROOT / "scripts/mano_m02/trace-v04.json",
        PREP / "prepared.json",
        PREP / "config.json",
    ]
    files.extend(OLD / name for name in old["reference_order"])
    files.extend(PREP / name for name in old["reference_order"] + ["prompt.txt"])
    files.extend((ROOT / "scripts/mano_m02").glob("*.py"))
    files.extend((ROOT / "scripts/g01b").glob("*.py"))
    protocol["locked_files"] = {p.relative_to(ROOT).as_posix(): sha(p) for p in files}
    save(PROTOCOL, protocol)
    save(OUT / "protocol.json", protocol)
    contract()
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 24)
    board = Image.new("RGB", (3072, 1080), "white")
    draw = ImageDraw.Draw(board)
    for i, name in enumerate(old["reference_order"]):
        im = Image.open(PREP / name).convert("RGB")
        board.paste(im, (i * 1024, 56))
        draw.text((i * 1024 + 10, 15), f"{i + 1}: exact historical {name}", font=font, fill="black")
    board.save(OUT / "reference-board.png")
    save(
        OUT / "preparation.json",
        {
            "historical_request_reproduced": True,
            "only_payload_change": "parameters.size",
            "account_confirmation": "not_available",
            "new_POST_count": 0,
            "billing_queried": False,
            "dimensions_not_yet_verified": True,
            "historical_seed": config["parameters"]["seed"],
        },
    )
    print("Plan A prepared; one 2048 request, only size changed; no network call")


def inspect():
    records = []
    for state in LEDGER.glob("*/state.json"):
        d = read(state)
        records.append(
            {
                k: d.get(k)
                for k in [
                    "status",
                    "request_id",
                    "model_requested",
                    "model_returned",
                    "usage",
                    "generation_seconds",
                    "download_seconds",
                    "generated_images",
                    "error_category",
                ]
            }
        )
        for f in (state.parent / "raw-downloads").glob("received-*.json"):
            records.append({"actual_download": read(f)})
    result = {
        "experiment": "M02-R",
        "new_POST_reservations": len(list(LEDGER.glob("*/state.json"))),
        "records": records,
        "billing_queried": False,
        "publication_ready": False,
    }
    save(OUT / "status.json", result)
    print(result)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["prepare", "call", "status", "resume-download"])
    ap.add_argument("--confirmation")
    ap.add_argument("--fingerprint")
    a = ap.parse_args()
    if a.action == "prepare":
        prepare()
        return
    if a.action == "status":
        inspect()
        return
    config, payload = contract()
    fingerprint = digest(canonical({"endpoint": ENDPOINTS[config["region"]], "payload": payload}))
    target = LEDGER / fingerprint
    session = EvidenceSession(target / "raw-downloads", config["download_max_bytes"])
    if a.action == "call":
        quota_check(a.confirmation, config)
        if target.exists() or list(LEDGER.glob("*/state.json")):
            raise GateError("Plan A already reserved; no second POST or alternative plan")
        generate(PREP, a.confirmation, ledger=LEDGER, transport=session)
    elif a.action == "resume-download":
        if a.fingerprint != fingerprint:
            raise GateError("Only sealed request download may resume")
        resume_downloads(target, transport=session)
    inspect()


if __name__ == "__main__":
    main()
