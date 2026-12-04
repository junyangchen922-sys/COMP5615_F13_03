"""Freeze actual reference boards and reuse the gated G01-B HTTP client.

Only open/point may be submitted, once each; a separate permanent two-image ledger.
No invocation from prepare. No repeated POST after any outcome, including timeouts.
"""

import argparse
import json
import shutil

from common import OUT, ROOT, fresh, read, save, sha
from PIL import Image, ImageDraw, ImageFont

from scripts.g01b.client import GateError, build_request, generate, resume_downloads

FONT = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 22)


def board(paths, labels, dest, size=1024, crop=None):
    images = []
    for path, label in zip(paths, labels, strict=True):
        im = Image.open(path).convert("RGB")
        if crop:
            im = im.crop(crop).resize((size, size), Image.Resampling.NEAREST)
        elif im.size != (size, size):
            im = im.resize((size, size), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (size, size + 48), "white")
        tile.paste(im, (0, 48))
        ImageDraw.Draw(tile).text((12, 12), label, fill="black", font=FONT)
        images.append(tile)
    canvas = Image.new("RGB", (size * len(images), size + 48), "white")
    for i, im in enumerate(images):
        canvas.paste(im, (i * size, 0))
    canvas.save(dest)


def prepare():
    root = fresh(OUT / "references-v02")
    protocol = read(OUT / "frozen-v01/protocol.json")
    base = read(ROOT / "scripts/g01b/config.json")
    base.update(route="M02-G-frozen-MANO-raster-trace-v01", docs_checked="2026-09-09")
    for case in protocol["cases"]:
        name = case["id"]
        p = fresh(root / name)
        f = OUT / "frozen-v01" / name
        d = OUT / "direct-v03" / name
        assert sha(f / "input.npz") == read(f / "manifest.json")["frozen_arrays_sha256"]
        for source, target in [
            (f / "photo.png", "photo.png"),
            (d / "shaded.png", "shaded.png"),
            (d / "02-structure.png", "structure.png"),
        ]:
            shutil.copyfile(source, p / target)
        shutil.copyfile(ROOT / "scripts/mano_m02/prompt.txt", p / "prompt.txt")
        save(p / "config.json", base)
        record = {
            "case": name,
            "m02": True,
            "generate_allowed": case["generate"],
            "reference_order": ["photo.png", "shaded.png", "structure.png"],
            "frozen_pose_manifest_sha256": sha(f / "manifest.json"),
            "frozen_lock_sha256": sha(OUT / "frozen-v01/lock.json"),
            "renderer_manifest_sha256": sha(d / "manifest.json"),
            "pose_and_camera_unchanged": True,
            "publication_ready": False,
            "files": {
                n: {"sha256": sha(p / n)}
                for n in ["photo.png", "shaded.png", "structure.png", "prompt.txt", "config.json"]
            },
        }
        save(p / "prepared.json", record)
        payload = build_request(p, base)
        assert len(payload["input"]["messages"][0]["content"]) == 4
        board(
            [p / n for n in record["reference_order"]],
            [
                "Photo crop: target hand + context",
                "Frozen MANO: known geometry defects",
                "M02-V visible structure",
            ],
            p / "reference-board.png",
        )
    save(
        root / "protocol.json",
        {
            "selected_for_generation": protocol["generation"]["selected"],
            "max_POST_attempts": 2,
            "per_case": 1,
            "reference_and_camera_protocol_sha256": sha(OUT / "frozen-v01/protocol.json"),
            "render_source_sha256": sha(ROOT / "scripts/mano_m02/direct.py"),
            "curve_source_sha256": sha(ROOT / "scripts/mano_m02/curves.py"),
            "provider_docs": [
                "https://www.alibabacloud.com/help/zh/model-studio/qwen-image-edit-api",
                "https://www.alibabacloud.com/help/en/model-studio/new-free-quota",
            ],
            "endpoint_note": (
                "Official Chinese documentation explicitly retains dashscope-intl "
                "support; workspace endpoints recommended, no automatic "
                "region/provider change."
            ),
            "no_account_entitlement_inferred": True,
            "no_generated_mask_clipping": True,
        },
    )
    save(
        root / "generation-status.json",
        {
            "status": "blocked_pending_current_free_quota_confirmation",
            "POST_attempts": 0,
            "budget": 2,
            "billing_queried": False,
            "billed_cost": None,
        },
    )
    print("Reference boards prepared; NO API call made")


def call(case, confirmation):
    if case not in ["open", "point"]:
        raise GateError("Only the two preselected cases are eligible")
    p = OUT / "references-v02" / case
    m = read(p / "prepared.json")
    assert m["generate_allowed"]
    # Check upstream sources too, not just prepared pixels.
    assert sha(OUT / "frozen-v01/lock.json") == m["frozen_lock_sha256"]
    ledger = OUT / "requests-v01"
    if ledger.exists():
        for f in ledger.glob("*/state.json"):
            if read(f).get("case") == case:
                raise GateError("Case already attempted; never POST again")
    target = generate(p, confirmation, ledger=ledger)
    state = read(target / "state.json")
    save(
        target / "m02-provenance.json",
        {
            "experiment": "M02-G-v01",
            "adapter_route": state.get("route"),
            "frozen_reference_sha256": sha(p / "prepared.json"),
            "billing_queried": False,
            "billed_cost": None,
            "publication_ready": False,
        },
    )
    print(
        json.dumps(
            {
                "case": case,
                "status": state["status"],
                "directory": str(target),
                "post_attempts": state["post_attempts"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["prepare", "call", "status", "resume-download"])
    ap.add_argument("--case")
    ap.add_argument("--confirmation")
    ap.add_argument("--request")
    a = ap.parse_args()
    if a.action == "prepare":
        prepare()
    elif a.action == "call":
        call(a.case, a.confirmation)
    elif a.action == "status":
        records = []
        for p in (OUT / "requests-v01").glob("*/state.json"):
            s = read(p)
            records.append(
                {
                    k: s.get(k)
                    for k in [
                        "case",
                        "status",
                        "request_id",
                        "http_status",
                        "post_attempts",
                        "generation_seconds",
                        "usage",
                    ]
                }
            )
        print(
            json.dumps(
                {
                    "local_requests": records,
                    "remote_sync_status_api_available": False,
                    "unknown_timeout_policy": (
                        "Do not POST again; inspect provider monitoring/support with "
                        "request ID if present. No task ID is invented."
                    ),
                },
                indent=2,
            )
        )
    else:
        target = (OUT / "requests-v01" / a.request).resolve()
        if target.parent != (OUT / "requests-v01").resolve():
            raise GateError("Only this experiment ledger can be resumed")
        s = resume_downloads(target)
        print(json.dumps({"status": s["status"], "post_attempts": s["post_attempts"]}))
