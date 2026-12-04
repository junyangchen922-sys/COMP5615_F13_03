"""Actual Qt/Edge comparison and honestly labelled offline/API evidence gallery."""

import argparse
import html
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .common import HERE, ROOT, qt_render, read, sha, write_json


def browser_check(svg_path, dest, color="#1b6388"):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    svg = Path(svg_path).read_text(encoding="utf8")
    page = dest / "preview.html"
    page.write_text(
        '<!doctype html><meta charset="utf-8"><style>'
        "html,body{margin:0;padding:0;background:white;color:"
        + color
        + "}svg{display:block;width:1024px;height:1024px}</style>"
        + svg,
        encoding="utf8",
    )
    edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    if not edge.is_file():
        return {"status": "browser_unavailable", "qt_only": True}
    proc = subprocess.run(
        [
            str(edge),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--window-size=1024,1024",
            "--user-data-dir=" + str(dest.resolve() / "profile"),
            "--screenshot=" + str(dest.resolve() / "edge.png"),
            page.resolve().as_uri(),
        ],
        capture_output=True,
        timeout=55,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0 or not (dest / "edge.png").exists():
        raise RuntimeError("Browser render failed; no compatibility claim")
    from xml.etree import ElementTree as ET

    root = ET.fromstring(svg)
    root.set("color", color)
    qt_render(ET.tostring(root, encoding="unicode"), dest / "qt.png")
    a = np.asarray(Image.open(dest / "edge.png").convert("RGB"))
    b = np.asarray(Image.open(dest / "qt.png").convert("RGB"))
    ai, bi = a.min(2) < 150, b.min(2) < 150
    iou = float(np.count_nonzero(ai & bi) / max(1, np.count_nonzero(ai | bi)))
    med = np.median(a[ai], axis=0)
    result = {
        "status": "rendered",
        "source_sha256": sha(svg_path),
        "ink_iou": iou,
        "mean_rgb_difference": float(np.abs(a.astype(float) - b).mean()),
        "browser_parent_css_inheritance": bool(med[2] > med[0] + 50),
        "browser": "Microsoft Edge headless",
        "qt": "QSvgRenderer, same engine as application; no interactive UI acceptance",
    }
    write_json(dest / "result.json", result)
    return result


def board(items, dest):
    size = 768
    image = Image.new("RGB", (size * 2, (size + 62) * 2), "white")
    draw = ImageDraw.Draw(image)
    fontpath = Path("C:/Windows/Fonts/arial.ttf")
    font = ImageFont.truetype(str(fontpath), 22) if fontpath.exists() else ImageFont.load_default()
    for i, (path, label) in enumerate(items):
        x, y = i % 2 * size, i // 2 * (size + 62)
        tile = Image.open(path).convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
        image.paste(tile, (x, y + 62))
        draw.text((x + 14, y + 17), label, fill="black", font=font)
    image.save(dest)


def review(output, check_browser=False):
    output = Path(output).resolve()
    rows = []
    details = {}
    for folder in sorted((output / "prepared").iterdir()):
        if not (folder / "prepared.json").is_file():
            continue
        name = folder.name
        control = output / "controls" / name
        panel = output / (name + "-offline-control.png")
        board(
            [
                (folder / "photo.png", "Source photo (primary gesture evidence)"),
                (folder / "shaded.png", "Frozen 3D soft reference; known defects"),
                (folder / "baseline.png", "Existing renderer; not generative"),
                (control / "qt.png", "Traced control; NOT an API candidate"),
            ],
            panel,
        )
        item = {
            "prepared_sha256": sha(folder / "prepared.json"),
            "control": read(control / "manifest.json"),
        }
        browser = output / "browser" / name
        if (browser / "result.json").exists():
            result = read(browser / "result.json")
            if result["source_sha256"] != sha(control / "final.svg"):
                raise ValueError("Browser evidence is stale; use a new comparison destination")
            item["compatibility"] = result
        elif check_browser:
            item["compatibility"] = browser_check(control / "final.svg", browser)
        rows.append(
            "<h2>" + html.escape(name) + "</h2><p><strong>Offline tracing control only; "
            'actual API outcomes, if any, are listed separately below.</strong></p><img src="'
            + panel.name
            + '" style="width:100%;max-width:1536px"><p><a href="controls/'
            + name
            + '/final.svg">Offline control SVG</a> | <a href="prepared/'
            + name
            + '/observations.png">21-point observation overlay</a> | <a href="prepared/'
            + name
            + '/prepared.json">Frozen inputs</a></p>'
        )
        details[name] = item
    # Real candidate results, when available, remain separate from controls.
    actual = []
    requests_dir = output / "requests"
    if requests_dir.exists():
        for folder in requests_dir.iterdir():
            if (folder / "state.json").is_file():
                state = read(folder / "state.json")
                actual.append(
                    {"request": folder.name, "status": state["status"], "case": state["case"]}
                )
                rows.append(
                    "<p>API request "
                    + html.escape(folder.name[:12])
                    + ": "
                    + html.escape(state["status"])
                    + "</p>"
                )
                if state["status"] == "downloaded":
                    prepared = Path(state["prepared_directory"])
                    candidate = folder / state["generated_images"][0]["file"]
                    if sha(candidate) != state["generated_images"][0]["sha256"]:
                        raise ValueError("Candidate hash differs from download record")
                    vector = folder / "vector"
                    if (vector / "manifest.json").is_file():
                        manifest = read(vector / "manifest.json")
                        if manifest["provenance"].get("origin") != "actual_dashscope_image_edit":
                            raise ValueError("Control cannot be reported as a generated candidate")
                        actual_panel = folder / "actual-comparison.png"
                        board(
                            [
                                (prepared / "photo.png", "Source photo"),
                                (prepared / "baseline.png", "Existing geometric renderer"),
                                (candidate, "Actual Qwen candidate; unaccepted"),
                                (vector / "qt.png", "Actual traced SVG; unaccepted"),
                            ],
                            actual_panel,
                        )
                        if check_browser and not (vector / "browser/result.json").exists():
                            browser_check(vector / "final.svg", vector / "browser")
                        relative = actual_panel.relative_to(output).as_posix()
                        svg_relative = (vector / "final.svg").relative_to(output).as_posix()
                        rows.append(
                            '<img src="' + relative + '" style="width:100%">'
                            '<p><a href="' + svg_relative + '">Actual candidate SVG</a>'
                            " - human gesture and visual acceptance pending.</p>"
                        )
    status = "no_real_api_candidates" if not actual else "see_individual_request_states"
    output.joinpath("index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>G01-B evidence</title>'
        "<style>body{font:17px system-ui;max-width:1580px;margin:30px auto;padding:20px}"
        "strong{color:#a02020}img{display:block}a{color:#146b96}</style>"
        "<h1>G01-B preparation and vector tracing controls</h1>"
        "<p>Independent experiment. Default UI, model, solver and SVG export unchanged. "
        "currentColor / publication_ready=false.</p>"
        "<p>Offline controls test raster-to-vector preservation only. They provide NO evidence "
        "of generative quality, gesture preservation or anatomical correctness.</p>"
        + "".join(rows)
        + "</html>",
        encoding="utf8",
    )
    result = {
        "status": status,
        "real_requests": actual,
        "cases": details,
        "code_sha256": {f.name: sha(f) for f in HERE.glob("*") if f.is_file()},
    }
    write_json(output / "review.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=ROOT / "output/g01b")
    p.add_argument("--browser", action="store_true")
    args = p.parse_args()
    print(review(args.output, args.browser)["status"])
