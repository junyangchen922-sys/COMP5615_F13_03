"""Render actual SVG files in an isolated, headless installed Edge for preview regression."""

import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "output/hands-rigged-comparison"
OUT = BASE / "browser-check"
OUT.mkdir(exist_ok=False)
EDGE = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
results = []
for folder, model in [("fps-shared-pipeline", "fps"), ("candidate-runtime", "candidate")]:
    run = json.loads((BASE / folder / "run.json").read_text(encoding="utf8"))
    for r in run["cases"]:
        name = model + "-" + r["sample"]
        svg = (BASE / folder / r["svg"]).read_text(encoding="utf8")
        html = OUT / (name + ".html")
        html.write_text(
            '<!doctype html><meta charset="utf-8"><style>'
            'html,body{margin:0;padding:0;background:white;color:black;overflow:hidden}'
            'svg{display:block;width:1536px;height:1536px}</style>'
            + svg,
            encoding="utf8",
        )
        png = OUT / (name + ".png")
        proc = subprocess.run(
            [
                str(EDGE),
                "--headless",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-component-update",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                "--user-data-dir=" + str(OUT / "isolated-profile"),
                "--window-size=1536,1536",
                "--screenshot=" + str(png),
                "--virtual-time-budget=1000",
                html.as_uri(),
            ],
            capture_output=True,
            text=True,
            encoding="utf8",
            errors="replace",
            timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode or not png.exists():
            raise RuntimeError(proc.stderr[-2000:])
        browser = cv2.imread(str(png), 0)
        qt = cv2.imread(str(BASE / folder / (r["sample"] + "-actual-qt.png")), 0)
        if browser.shape != qt.shape:
            raise RuntimeError("Mismatched preview canvas")
        bm = browser < 128
        qm = qt < 128
        union = np.count_nonzero(bm | qm)
        iou = float(np.count_nonzero(bm & qm) / max(union, 1))
        kernel = np.ones((3, 3), np.uint8)
        unmatched = int(
            np.count_nonzero(bm & ~(cv2.dilate(qm.astype("uint8"), kernel) > 0))
            + np.count_nonzero(qm & ~(cv2.dilate(bm.astype("uint8"), kernel) > 0))
        )
        results.append(
            {
                "model": model,
                "sample": r["sample"],
                "svg_sha256": r["svg_sha256"],
                "edge_png": png.name,
                "canvas": list(browser.shape),
                "black_pixel_iou": iou,
                "pixels_unmatched_beyond_1px": unmatched,
                "browser": "installed Microsoft Edge, isolated headless profile",
            }
        )
        print(name, "IoU", round(iou, 4), "unmatched", unmatched, flush=True)
(OUT / "report.json").write_text(json.dumps(results, indent=2), encoding="utf8")
