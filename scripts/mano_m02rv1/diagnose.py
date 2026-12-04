"""Read-only pipeline stage evidence, complementary digital topology and frozen replay."""

from xml.etree import ElementTree as ET

import cv2
import numpy as np
from bootstrap import OUT, ROOT, qt_render, read, save, sha
from curves import polycommand
from evaluate import board
from native_trace import image_native, parameters, run, validate_frozen
from PIL import Image, ImageDraw
from smooth_trace import make_svg, transform_command

from scripts.g01b.trace import binary_ink


def counts(gray, threshold):
    a = (gray < threshold).astype("uint8")
    return {f"ink{c}": cv2.connectedComponents(a, connectivity=c)[0] - 1 for c in [4, 8]} | {
        f"white{c}": cv2.connectedComponents(1 - a, connectivity=c)[0] - 1 for c in [4, 8]
    }


def enclosed(gray, threshold, connectivity, box):
    a = (gray >= threshold).astype("uint8")
    n, _labels, stats, cent = cv2.connectedComponentsWithStats(a, connectivity=connectivity)
    records = []
    for k in range(1, n):
        x, y, w, h, area = map(int, stats[k])
        cx, cy = cent[k]
        if (
            box[0] <= cx < box[2]
            and box[1] <= cy < box[3]
            and x > 0
            and y > 0
            and x + w < a.shape[1]
            and y + h < a.shape[0]
        ):
            records.append(
                {"bbox": [x, y, x + w, y + h], "area": area, "center": [float(cx), float(cy)]}
            )
    return records


def main():
    validate_frozen()
    p = read(ROOT / "scripts/mano_m02rv1/protocol.json")
    image = ROOT / p["input"]
    assert sha(image) == p["input_sha256"]
    out = OUT / "diagnostics-v02"
    out.mkdir(exist_ok=False)
    if not (OUT / "replay-B").exists():
        run(image, OUT / "replay-B", "B")

    def attrs(f):
        return [x.attrib for x in ET.parse(f).getroot().iter() if x.tag.endswith("path")]

    same = attrs(OUT / "replay-B/candidate-0.svg") == attrs(
        ROOT / "output/mano-m02rv/RV-B/candidate-0.svg"
    )
    assert same
    save(out / "reproduction.json", {"same_B_paths": same})
    im = image_native(image)
    g = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    param = parameters(im.width)
    mask, _ = binary_ink(im, 200, param["min_component_area"])
    cc, h = cv2.findContours(
        cv2.resize(mask, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST),
        cv2.RETR_TREE,
        cv2.CHAIN_APPROX_NONE,
    )
    q = []
    for c in cc:
        points = (c.reshape(-1, 2) + 0.5) / 4
        before = points - np.roll(points, 1, axis=0)
        after = np.roll(points, -1, axis=0) - points
        cross = before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0]
        q.append(points[np.abs(cross) > 1e-12])  # exact collinear compression only
    z = np.load(OUT / "replay-B/boundaries-native.npz")
    estimated = [z[f"path_{i}"] for i in range(len(z.files))]
    arrays = {"RGB": np.asarray(im), "gray": g, "binary200": (1 - mask) * 255}
    files = {}
    for name, paths in [("binary_boundary", q), ("gray_boundary_unfitted", estimated)]:
        svg = make_svg(
            " ".join(transform_command(polycommand(a, True), 512 / im.width) for a in paths),
            {
                "publication_ready": False,
                "experiment": "RV1 diagnostic " + name,
                "not_candidate": True,
            },
        )
        file = out / (name + ".svg")
        file.write_text(svg, encoding="utf8")
        files[name] = file
        qt_render(svg, out / (name + "-native.png"), 2048)
        qt_render(svg, out / (name + "-4x.png"), 4096)
        arrays[name] = np.asarray(Image.open(out / (name + "-native.png")).convert("L"))
        assert arrays[name].min() < 128, "Diagnostic render blank; not valid extraction evidence"
    fitted = OUT / "replay-B/candidate-0.svg"
    files["B_fit"] = fitted
    qt_render(fitted.read_text(encoding="utf8"), out / "B_fit-4x.png", 4096)
    arrays["B_fit"] = np.asarray(Image.open(OUT / "replay-B/candidate-0-native.png").convert("L"))
    for name, a in arrays.items():
        Image.fromarray(a).save(out / (name + "-native.png"))
    result = {
        "whole_counts": {},
        "regions": {},
        "sampling_note": (
            "Counts evaluated on full2048 images, ROI only selects "
            "already-labelled whole-image regions. Paired ink8/white4 and ink4/white8 separate."
        ),
    }
    for stage, a in arrays.items():
        if a.ndim == 2:
            result["whole_counts"][stage] = {str(t): counts(a, t) for t in p["thresholds"]}
    for name, box in p["targets_diagnostic_only"].items():
        folder = out / name
        folder.mkdir()
        items = []
        result["regions"][name] = {}
        for stage, a in arrays.items():
            file = folder / (stage + "-pixels.png")
            Image.fromarray(a).crop(box).resize(
                ((box[2] - box[0]) * 6, (box[3] - box[1]) * 6), Image.Resampling.NEAREST
            ).save(file)
            items.append((file, stage))
            if a.ndim == 2:
                result["regions"][name][stage] = {
                    str(t): {str(c): enclosed(a, t, c, box) for c in [4, 8]}
                    for t in p["thresholds"]
                }
        board(items, folder / "stages-pixels.png")
        # Plot sampled vectors on unmodified native gray as diagnostic, not edited result.
        crop = (
            Image.fromarray(g)
            .crop(box)
            .convert("RGB")
            .resize(((box[2] - box[0]) * 12, (box[3] - box[1]) * 12), Image.Resampling.NEAREST)
        )
        draw = ImageDraw.Draw(crop)
        for paths, color in [(q, "#137dcc"), (estimated, "#dd3f31")]:
            for pts in paths:
                pts = np.vstack([pts, pts[0]])
                for a, b in zip(pts[:-1], pts[1:], strict=True):
                    if (
                        np.all(a >= [box[0], box[1]])
                        and np.all(a < [box[2], box[3]])
                        and np.all(b >= [box[0], box[1]])
                        and np.all(b < [box[2], box[3]])
                    ):
                        draw.line(
                            tuple((a - np.array(box[:2])) * 12)
                            + tuple((b - np.array(box[:2])) * 12),
                            fill=color,
                            width=1,
                        )
        crop.save(folder / "boundaries-overlay.png")
        # High-resolution evaluation is direct SVG render4096, not nearest screen upscale.
        vector_items = []
        for stage in files:
            target = folder / (stage + "-geometry4x.png")
            Image.open(out / (stage + "-4x.png")).crop(tuple(v * 2 for v in box)).save(target)
            vector_items.append((target, stage))
        board(vector_items, folder / "vectors-spatial4x.png")
        # Exact local RGB/grayscale data allows examination of saddle/diagonal contacts.
        centers = {"gap1": (844, 897), "gap2": (1172, 996)}
        x, y = centers[name]
        save(
            folder / "gray-values.json",
            {
                "top_left": [x - 4, y - 4],
                "values": g[y - 4 : y + 5, x - 4 : x + 5].tolist(),
                "diagnostic_coordinates_only": True,
            },
        )
    save(out / "stages.json", result)
    print("exact B replay", same)
    for name, r in result["regions"].items():
        print(
            name,
            {
                stage: {t: {c: len(reg) for c, reg in cs.items()} for t, cs in ts.items()}
                for stage, ts in r.items()
            },
        )


if __name__ == "__main__":
    main()
