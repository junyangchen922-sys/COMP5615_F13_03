"""Additional transparency comparison on a colored browser background."""

import subprocess
from xml.etree import ElementTree as ET

import numpy as np
from bootstrap import OUT, save
from PIL import Image


def main():
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    for case in ("E_05", "F_05"):
        folder = OUT / "checks" / ("S2-" + case)
        target = folder / "striped-v02"
        target.mkdir(exist_ok=False)
        root = ET.fromstring((OUT / "S2" / case / "candidate.svg").read_text())
        root.set("color", "#a52a54")
        page = target / "preview.html"
        page.write_text(
            '<!doctype html><meta charset="utf-8"><style>'
            "html,body{margin:0;background:repeating-linear-gradient(90deg,#f0d4a8 0px,"
            "#f0d4a8 16px,#cce6ed 16px,#cce6ed 32px)}"
            "svg{display:block;width:1024px;height:1024px}</style>"
            + ET.tostring(root, encoding="unicode"),
            encoding="utf-8",
        )
        cmd = [
            "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--window-size=1024,1024",
            "--user-data-dir=" + str((target / "profile").resolve()),
            "--screenshot=" + str((target / "edge.png").resolve()),
            page.resolve().as_uri(),
        ]
        subprocess.run(
            cmd,
            capture_output=True,
            check=True,
            timeout=55,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        a = np.asarray(Image.open(folder / "transparent.png").convert("RGBA"), dtype=float)
        bg = np.empty((1024, 1024, 3))
        bg[:] = [240, 212, 168]
        bg[:, np.arange(1024) % 32 >= 16] = [204, 230, 237]
        expected = np.rint(
            a[:, :, :3] * (a[:, :, 3:4] / 255) + bg * (1 - a[:, :, 3:4] / 255)
        ).astype(np.uint8)
        Image.fromarray(expected).save(target / "qt-composited.png")
        actual = np.asarray(Image.open(target / "edge.png").convert("RGB"))
        error = float(abs(actual.astype(float) - expected).mean())
        save(
            target / "result.json",
            {
                "mean_rgb_difference": error,
                "background_and_holes_checked": True,
                "transparent_composition_consistent": error < 1,
                "API_requests": 0,
            },
        )
        print(case, "transparency meanRGBerror", error)


if __name__ == "__main__":
    main()
