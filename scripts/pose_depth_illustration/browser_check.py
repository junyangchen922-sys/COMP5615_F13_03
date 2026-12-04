"""Actual Edge headless rendering in a fresh profile, alongside saved Qt renders."""

from depth import *
import subprocess
from PIL import Image

P = OUTPUT
dest = P / "browser-check"
dest.mkdir(exist_ok=True)
edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
records = {}
for name, source in [
    ("E", P / "real/E_05/render-only/final.svg"),
    ("fixed-palm", P / "fixed/palm/final.svg"),
    ("fixed-back", P / "fixed/back/final.svg"),
]:
    svg = source.read_text(encoding="utf8")
    page = dest / (name + ".html")
    page.write_text(
        '<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:white;color:black}svg{display:block;width:1024px;height:1024px}</style></head><body>'
        + svg
        + "</body></html>",
        encoding="utf8",
    )
    shot = dest / (name + ".png")
    cmd = [
        str(edge),
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--window-size=1024,1024",
        "--user-data-dir=" + str(dest / ("profile-" + name)),
        "--screenshot=" + str(shot),
        page.as_uri(),
    ]
    run = subprocess.run(cmd, capture_output=True, timeout=60)
    assert shot.exists(), run.stderr.decode(errors="replace")[-2000:]
    browser = np.array(Image.open(shot).convert("RGB"))
    qt = np.array(Image.open(source.with_suffix(".png")).convert("RGB"))
    b = browser.min(2) < 128
    q = qt.min(2) < 128
    records[name] = {
        "source_sha256": sha(source),
        "browser": "Microsoft Edge actual headless process",
        "exit_code": run.returncode,
        "qt": "PySide6 QSvgRenderer",
        "ink_iou": float(np.count_nonzero(b & q) / max(np.count_nonzero(b | q), 1)),
        "mean_rgb_difference": float(abs(browser.astype(float) - qt).mean()),
        "image": str(shot.relative_to(P)),
    }
    print(name, records[name], flush=True)
(dest / "results.json").write_text(json.dumps(records, indent=2), encoding="utf8")
