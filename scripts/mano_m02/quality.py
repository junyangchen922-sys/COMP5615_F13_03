"""Read-only geometry checks and actual Edge/Qt comparison of exported SVGs."""

import argparse
import collections
import time
from pathlib import Path

import cv2
import numpy as np
from common import OUT, fresh, read, save
from mano_m01a.diagnostics import proper_crossings, self_hits
from PIL import Image

from scripts.g01b.review import browser_check
from scripts.g01b.trace import inspect_svg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(OUT / "quality-v02"))
    ap.add_argument("--direct", default=str(OUT / "direct-v03"))
    args = ap.parse_args()
    direct = Path(args.direct)
    out = fresh(args.output)
    rows = {}
    for case in ["open", "point", "stress"]:
        p = OUT / "frozen-v01" / case
        d = np.load(p / "input.npz")
        v = d["camera_vertices"]
        f = d["faces"]
        m = read(p / "manifest.json")
        labels = m["face_regions"]
        start = time.perf_counter()
        hits = self_hits(v, f)
        strict = []
        regions = collections.Counter()
        for a, b in hits:
            pts = proper_crossings(v[f[a]], v[f[b]])
            if pts:
                strict.append([a, b])
                regions["/".join(sorted([labels[a], labels[b]]))] += 1
        seconds = time.perf_counter() - start
        root = fresh(out / case)
        vis = np.load(direct / case / "visibility.npz")
        owner = vis["owner"]
        im = np.asarray(Image.open(direct / case / "shaded.png").convert("RGB")).copy()
        marked = np.unique(np.array(strict).ravel()).astype(int)
        sel = np.isin(owner, marked)
        im[sel] = (im[sel] * 0.25 + np.array([210, 30, 30]) * 0.75).astype(np.uint8)
        Image.fromarray(im).save(root / "visible-intersections.png")
        # X-ray triangle outlines are separately labelled diagnostics, never SVG structure.
        xray = np.asarray(Image.open(direct / case / "shaded.png").convert("RGB")).copy()
        for i in marked:
            cv2.polylines(
                xray,
                [np.rint(d["projected"][f[i]] * 2).astype(int)],
                True,
                (210, 30, 30),
                1,
                cv2.LINE_AA,
            )
        Image.fromarray(xray).save(root / "intersection-wire-xray.png")
        info = {
            "candidate_pairs": len(hits),
            "strict_crossing_pairs": len(strict),
            "regions": dict(regions),
            "pairs": strict,
            "seconds": seconds,
            "method": (
                "M01-A VTK surface boundary intersections plus strict "
                "edge/triangle crossing; shared vertices excluded"
            ),
            "plane_tolerance_native": 1e-7,
            "not_penetration_depth": True,
            "limitations": (
                "Open wrist, coplanar/contained/adjacent folds may be missed; "
                "approximate dominant-weight regions. Counts do not imply visual "
                "severity or acceptance."
            ),
        }
        save(root / "geometry.json", info)
        rows[case] = {"geometry": info}
        file = direct / case / "04-final.svg"
        inspect_svg(file.read_text())
        rows[case]["browser"] = browser_check(file, root / "browser")
        print(case, len(strict), "browser", rows[case]["browser"], flush=True)
    for case in ["E_05", "F_05"]:
        src = OUT / "offline-trace-v04" / case
        root = fresh(out / case)
        file = src / "final.svg"
        result = browser_check(file, root / "browser")
        rows[case] = {"browser": result}
        a = np.asarray(Image.open(src / "input.png").convert("L")).astype(float)
        old = np.asarray(Image.open(src / "old.png").convert("L")).astype(float)
        new = np.asarray(Image.open(src / "final.png").convert("L")).astype(float)
        rows[case]["gray_mae"] = {
            "old": float(abs(a - old).mean()),
            "new": float(abs(a - new).mean()),
            "auxiliary_only": True,
        }
        print(case, rows[case], flush=True)
    save(out / "summary.json", rows)


if __name__ == "__main__":
    main()
