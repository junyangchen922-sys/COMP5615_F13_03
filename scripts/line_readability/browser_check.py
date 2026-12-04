"""Actual Edge and the application's Qt SVG engine; no screenshot substitutes."""

from freeze import *
from pose_phase1.render import raster
from PIL import Image
from xml.etree import ElementTree as ET
import subprocess

D = P / "browser-check"
D.mkdir(exist_ok=True)
edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
results = {}
for name, source, color in [
    ("E", P / "final.svg", "black"),
    ("palm", P / "checks/palm/final.svg", "black"),
    ("back", P / "checks/back/final.svg", "black"),
    ("oblique", P / "checks/oblique/final.svg", "black"),
    ("E-currentColor", P / "final.svg", "#1b6388"),
]:
    svg = source.read_text(encoding="utf8")
    page = D / (name + ".html")
    page.write_text(
        '<!doctype html><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:white;color:'
        + color
        + "}svg{display:block;width:1024px;height:1024px}</style>"
        + svg,
        encoding="utf8",
    )
    shot = D / (name + ".png")
    args = [
        str(edge),
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--window-size=1024,1024",
        "--user-data-dir=" + str(D / ("profile-" + name)),
        "--screenshot=" + str(shot),
        page.as_uri(),
    ]
    proc = subprocess.run(args, capture_output=True, timeout=55)
    assert proc.returncode == 0 and shot.exists(), proc.stderr.decode(errors="replace")[-1000:]
    qpath = D / (name + "-qt.png")
    if color != "black":
        root = ET.fromstring(svg)
        root.set("color", color)
        svg = ET.tostring(root, encoding="unicode")
    raster(svg, qpath)
    b = np.array(Image.open(shot).convert("RGB"))
    q = np.array(Image.open(qpath).convert("RGB"))
    bi = b.min(2) < 150
    qi = q.min(2) < 150
    row = {
        "source_sha256": sha(source),
        "browser": "actual Microsoft Edge headless",
        "qt": "actual PySide6 QSvgRenderer (same SVG engine as current preview; no manual widget interaction)",
        "ink_iou": float(np.count_nonzero(bi & qi) / max(np.count_nonzero(bi | qi), 1)),
        "mean_rgb_absolute_difference": float(abs(b.astype(float) - q).mean()),
        "browser_image": str(shot.relative_to(P)),
        "qt_image": str(qpath.relative_to(P)),
    }
    if color != "black":
        row["browser_ink_median_rgb"] = np.median(b[bi], axis=0).tolist()
        row["qt_ink_median_rgb"] = np.median(q[qi], axis=0).tolist()
        row["css_parent_inheritance"] = bool(
            np.median(b[bi], axis=0)[2] > np.median(b[bi], axis=0)[0] + 50
        )
        assert row["css_parent_inheritance"]
    results[name] = row
    print(name, row, flush=True)
(D / "results.json").write_text(json.dumps(results, indent=2), encoding="utf8")
