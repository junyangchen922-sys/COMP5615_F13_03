"""Package verified real candidates and labels, without altering vector geometry."""

import argparse
import json
import re
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

from .common import ROOT, qt_render, read, sha, write_json
from .review import browser_check


def labels_from_source(prepared):
    manifest = read(prepared / "prepared.json")
    audits = [x for x in manifest["sources"] if x["file"].endswith("input-audit.json")]
    if len(audits) != 1:
        raise ValueError("Exactly one source audit is required for label provenance")
    path = ROOT / audits[0]["file"]
    if sha(path) != audits[0]["sha256"]:
        raise ValueError("Source audit changed")
    audit = read(path)
    body = Path(audit["source"]) / "body.json"
    if sha(body) != audit["source_sha256"]["body.json"]:
        raise ValueError("Label source changed")
    source = read(body)
    return {
        "language": source["sign_language"],
        "letter": source["symbol"],
        "label_source_sha256": sha(body),
    }


def crop_board(images, box, target):
    tiles = [
        Image.open(p)
        .convert("RGB")
        .crop(box)
        .resize(((box[2] - box[0]) * 2, (box[3] - box[1]) * 2), Image.Resampling.LANCZOS)
        for p in images
    ]
    w, h = tiles[0].size
    out = Image.new("RGB", (w * 3, h + 60), "white")
    draw = ImageDraw.Draw(out)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 24)
    for i, (tile, label) in enumerate(
        zip(tiles, ["Previous SVG", "Actual Qwen PNG", "Actual traced SVG"], strict=True)
    ):
        out.paste(tile, (w * i, 60))
        draw.text((w * i + 12, 15), label, font=font, fill="black")
    out.save(target)


def package(output, dest, regions):
    output, dest = Path(output).resolve(), Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=False)
    rows = []
    for req in sorted((output / "requests").iterdir()):
        if not (req / "state.json").is_file():
            continue
        state = read(req / "state.json")
        if state["status"] != "downloaded":
            continue
        prepared = Path(state["prepared_directory"])
        if sha(prepared / "prepared.json") != state["prepared_sha256"]:
            raise ValueError("Prepared manifest changed")
        image = req / state["generated_images"][0]["file"]
        if sha(image) != state["generated_images"][0]["sha256"]:
            raise ValueError("Candidate PNG changed")
        vector = req / "vector"
        manifest = read(vector / "manifest.json")
        if sha(vector / "final.svg") != manifest["svg_sha256"]:
            raise ValueError("Traced SVG changed")
        if manifest["provenance"].get("request_fingerprint") != state["fingerprint"]:
            raise ValueError("SVG belongs to another request")
        case = state["case"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", case):
            raise ValueError("Unsafe case name")
        target = dest / case
        target.mkdir()
        labels = labels_from_source(prepared)
        svg = ET.fromstring((vector / "final.svg").read_text(encoding="utf8"))
        metadata = next(e for e in svg if e.tag.endswith("metadata"))
        data = json.loads(metadata.text)
        data.update(labels)
        data["packaging_implementation_sha256"] = sha(Path(__file__))
        metadata.text = json.dumps(data, sort_keys=True)
        for e in svg:
            if e.tag.endswith("title"):
                e.text = f"{labels['language']} {labels['letter']} experimental hand illustration"
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        text = ET.tostring(svg, encoding="unicode")
        # Metadata changes only; the actual paths must remain identical.
        old = ET.fromstring((vector / "final.svg").read_text(encoding="utf8"))
        assert [e.attrib for e in old.iter() if e.tag.endswith("path")] == [
            e.attrib for e in svg.iter() if e.tag.endswith("path")
        ]
        (target / "final.svg").write_text(text, encoding="utf8")
        stem = "-".join(
            [labels["language"].lower(), labels["letter"].lower(), "static", "both", "g01b-v01"]
        )
        if not re.fullmatch(r"[a-z0-9_-]+", stem):
            raise ValueError("Unsupported asset filename label")
        (target / (stem + ".svg")).write_text(text, encoding="utf8")
        copies = {
            "candidate.png": image,
            "before.png": prepared / "baseline.png",
            "photo.png": prepared / "photo.png",
            "shaded.png": prepared / "shaded.png",
            "full-comparison.png": req / "actual-comparison.png",
        }
        for name, source in copies.items():
            shutil.copyfile(source, target / name)
        qt_render(text, target / "final-preview.png")
        box = regions.get(case, [0, 0, 1024, 1024])
        crop_board(
            [target / "before.png", target / "candidate.png", target / "final-preview.png"],
            box,
            target / "detail-comparison.png",
        )
        result = {
            k: state[k]
            for k in [
                "route",
                "case",
                "model_requested",
                "model_returned",
                "region",
                "request_id",
                "fingerprint",
                "http_status",
                "post_attempts",
                "usage",
                "prepared_sha256",
                "generation_seconds",
                "download_seconds",
            ]
        }
        result.update(labels)
        result.update(
            publication_ready=False,
            consultant_signoff="pending",
            visual_acceptance="pending",
            licence_spdx="NOASSERTION",
            trace=manifest,
            display_crop_xyxy=box,
            display_crop_scale=2,
            trace_seconds=manifest["seconds"],
            packaged_asset=stem + ".svg",
            vector_geometry_changed=False,
            billing=(
                "User-confirmed free quota and effective server guard; "
                "bill not independently queried"
            ),
            browser_check=browser_check(target / "final.svg", target / "browser"),
            files={
                p.name: {"sha256": sha(p), "bytes": p.stat().st_size}
                for p in target.iterdir()
                if p.is_file()
            },
        )
        write_json(target / "manifest.json", result)
        rows.append(
            {
                k: result[k]
                for k in [
                    "case",
                    "model_requested",
                    "model_returned",
                    "request_id",
                    "fingerprint",
                    "generation_seconds",
                    "download_seconds",
                    "trace_seconds",
                    "usage",
                    "prepared_sha256",
                    "language",
                    "letter",
                    "packaged_asset",
                ]
            }
        )
    write_json(
        dest / "run-summary.json",
        {
            "generated_images": len(rows),
            "cases": rows,
            "publication_ready": False,
            "billed_amount": "not independently queried",
            "account_policy": "user-confirmed Free Quota Only; no paid fallback",
        },
    )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=ROOT / "output/g01b")
    p.add_argument("--dest", type=Path, required=True)
    p.add_argument("--regions", type=Path, default=Path(__file__).with_name("review-regions.json"))
    args = p.parse_args()
    print("Packaged real candidates:", len(package(args.output, args.dest, read(args.regions))))
