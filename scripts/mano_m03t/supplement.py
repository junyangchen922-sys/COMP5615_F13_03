"""Post-render measurements, with explicit raster and correspondence limitations."""

import cv2
import numpy as np
from common import OUT, ROOT, read, save, sha
from PIL import Image
from scipy.spatial import cKDTree


def main():
    out = OUT / "review"
    box = np.array([1040, 886, 1240, 1240])
    g = np.asarray(
        Image.open(ROOT / "output/mano-m02r/comparison/actual-original-2048.png").convert("L")
    )
    x = np.column_stack(np.where(cv2.Canny(g, 100, 200) > 0))[:, ::-1]

    def inside(q):
        return (q[:, 0] >= box[0]) & (q[:, 0] < box[2]) & (q[:, 1] >= box[1]) & (q[:, 1] < box[3])

    result = {}
    for name in ["SVG-M02", "SVG-RV-B"]:
        b = np.asarray(Image.open(out / (name + "-2048.png")).convert("L"))
        y = np.column_stack(np.where(cv2.Canny(b, 100, 200) > 0))[:, ::-1]
        dx = cKDTree(y).query(x[inside(x)])[0]
        dy = cKDTree(x).query(y[inside(y)])[0]
        d = np.r_[dx, dy]
        result[name] = {
            "median_native_px": float(np.median(d)),
            "p95_native_px": float(np.percentile(d, 95)),
            "max_native_px": float(d.max()),
            "largest_PNG_unmatched_xy": x[inside(x)][dx.argmax()].tolist(),
        }
    result["method"] = (
        "Full-image counterpart edge search, query region only. Cropped-nearest historical evidence has ROI bias; corrected values supersede it. Not anatomical correspondence."
    )
    im = np.asarray(Image.open(OUT / "controlled/baseline/parts.png").convert("RGB"))
    fg = (im.min(2) < 245).astype("uint8")
    thumb = (im[:, :, 0] > 180) & (im[:, :, 1] < 100) & (im[:, :, 2] < 100)
    nearby = cv2.dilate(thumb.astype("uint8"), np.ones((3, 3), np.uint8)) > 0
    contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    length = 0.0
    for c in contours:
        q = c[:, 0, :]
        nxt = np.roll(q, -1, axis=0)
        take = nearby[q[:, 1], q[:, 0]] & nearby[nxt[:, 1], nxt[:, 0]]
        length += np.linalg.norm(nxt[take] - q[take], axis=1).sum()
    result["visible_thumb_region_outer_boundary"] = {
        "raster_polyline_px_at1024": float(length),
        "method": "Visible body silhouette edges next to semantic thumb region in flat-color render; 1px label association, not fitting or morphology of source PNG. Includes ambiguous thenar border; excludes internal thumb/palm seams, not a precise free-digit length.",
    }
    a = np.asarray(Image.open(read(OUT / "provenance.json")["photo"]).convert("RGB"))
    b = np.asarray(Image.open(ROOT / "output/mano-m01ah/real-v01/E_05/photo.png").convert("RGB"))
    result["MANO_photo_same_decoded_pixels"] = bool(np.array_equal(a, b))
    assert result["MANO_photo_same_decoded_pixels"]
    # Record every directly linked artifact, no model upload or copying original asset.
    paths = [
        "output/mano-m02r/prepared-2048/prepared.json",
        "output/mano-m02r/prepared-2048/config.json",
        "output/mano-m02r/prepared-2048/prompt.txt",
        "output/mano-m02r/prepared-2048/photo.png",
        "output/mano-m02r/prepared-2048/shaded.png",
        "output/mano-m02r/prepared-2048/structure.png",
        "output/mano-m02r/comparison/actual-original-2048.png",
        "output/mano-m02r/comparison/vector-2048/final.svg",
        "output/mano-m02rv/RV-B/candidate-0.svg",
        "scripts/mano_m02/trace-v04.json",
        "scripts/mano_m02rv/native_trace.py",
        "scripts/mano_m02rv/fitting.py",
        "output/line-readability/structure-conservative.svg",
        "output/line-readability/outline.svg",
        "output/mano-m02/frozen-v01/open/input.npz",
        "output/mano-m02/frozen-v01/open/manifest.json",
    ]
    result["linked_file_hashes"] = {p: sha(ROOT / p) for p in paths}
    save(out / "supplement.json", result)
    print(result["visible_thumb_region_outer_boundary"])


if __name__ == "__main__":
    main()
