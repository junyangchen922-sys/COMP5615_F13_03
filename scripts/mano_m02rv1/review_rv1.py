"""RV1 actual-render review; grades remain explicit evidence-based human review entries."""

import html
import importlib.util

import numpy as np
from bootstrap import OUT, ROOT, qt_render, read, save
from check_outputs import color_audit
from diagnose import counts, enclosed
from evaluate import board, line_stats
from fingerspelling_asset_generator.contour_vectorizer import count_path_self_intersections
from PIL import Image

from scripts.g01b.review import browser_check


def main():
    out = OUT / "review"
    out.mkdir(exist_ok=False)
    p = read(ROOT / "scripts/mano_m02rv1/protocol.json")
    original = ROOT / p["input"]
    im = Image.open(original).convert("RGB")
    im.resize((1024, 1024), Image.Resampling.LANCZOS).save(out / "PNG-display.png")
    im.resize((4096, 4096), Image.Resampling.NEAREST).save(out / "PNG-4x.png")
    entries = {
        "A": ROOT / "output/mano-m02rv/RV-A/final.svg",
        "B": OUT / "replay-B/candidate-0.svg",
        "RV1-1": OUT / "candidate-1/candidate.svg",
        "RV1-2": OUT / "candidate-2/candidate.svg",
    }
    measured = {}
    arrays = {}
    full = [(out / "PNG-display.png", "Original PNG (shown1024)")]
    spec = importlib.util.spec_from_file_location(
        "frozen_decoder", ROOT / "scripts/mano_m02s/refit.py"
    )
    decoder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(decoder)
    for name, file in entries.items():
        folder = out / name
        folder.mkdir()
        svg = file.read_text(encoding="utf8")
        for pixels, label in [(1024, "display"), (2048, "native"), (4096, "4x")]:
            qt_render(svg, folder / (label + ".png"), pixels)
        a = np.asarray(Image.open(folder / "native.png").convert("L"))
        arrays[name] = a
        full.append((folder / "display.png", name))
        measured[name] = {
            "file": file.relative_to(ROOT).as_posix(),
            "paths": line_stats(file),
            "whole_counts": {str(t): counts(a, t) for t in p["thresholds"]},
            "regions": {
                r: {str(t): {str(c): enclosed(a, t, c, b) for c in [4, 8]} for t in p["thresholds"]}
                for r, b in p["targets_diagnostic_only"].items()
            },
        }
        measured[name]["sampled_self_crossings"] = [
            count_path_self_intersections(tuple(map(tuple, q))) for q, _ in decoder.decode(svg)
        ]
        measured[name]["colors"] = color_audit(file, folder / "colors")
        measured[name]["browser"] = browser_check(file, folder / "browser")
    board(full, out / "full-canvas.png")
    cropped = []
    for file, label in full:
        dest = file.parent / (file.stem + "-hands.png")
        Image.open(file).crop((240, 320, 740, 810)).save(dest)
        cropped.append((dest, label))
    board(cropped, out / "hands-same-scale.png")
    regions = {name: [v * 2 for v in box] for name, box in p["other_regions_1024"].items()} | p[
        "targets_diagnostic_only"
    ]
    for name, box in regions.items():
        folder = out / name
        folder.mkdir()
        items = []
        for label, file in [("PNG", out / "PNG-4x.png")] + [
            (n, out / n / "4x.png") for n in entries
        ]:
            dest = folder / (label + ".png")
            Image.open(file).crop(tuple(v * 2 for v in box)).save(dest)
            items.append((dest, label))
        board(items, folder / "comparison.png")
    # Original B remains byte-identical outside modified vector segments; check unrelated ROIs too.
    for name in ["RV1-1", "RV1-2"]:
        diff = np.abs(arrays[name].astype(int) - arrays["B"].astype(int))
        yy, xx = np.where(diff > 0)
        measured[name]["difference_from_B"] = {
            "changed_pixels_native": int(len(xx)),
            "bbox_native": [int(xx.min()), int(yy.min()), int(xx.max() + 1), int(yy.max() + 1)]
            if len(xx)
            else None,
            "unchanged_ROIs": {
                key: bool(
                    np.array_equal(
                        arrays[name][b[1] : b[3], b[0] : b[2]],
                        arrays["B"][b[1] : b[3], b[0] : b[2]],
                    )
                )
                for key, b in regions.items()
            },
        }
    save(out / "metrics.json", measured)
    sections = [
        "<h1>M02-RV1：两档局部回退均未修复目标细缝，不采用</h1>",
        "<p>PNG／冻结A／原B／RV1-1／RV1-2。同一画布、同一裁剪。默认配置未变；publication_ready=false。</p>",
        '<img src="hands-same-scale.png"><h2>完整1024画布</h2><img src="full-canvas.png">',
    ]
    for name, file in entries.items():
        rel = "../../" + file.relative_to(ROOT / "output").as_posix()
        # Review is output/mano-m02rv1/review, so two parents reach output.
        sections.append(
            
                f'<p><a href="{html.escape(rel)}">{name}实际SVG</a> · <a '
                f'href="{name}/native.png">2048实际重渲染</a> · <a '
                f'href="{name}/browser/preview.html">currentColor浏览器</a></p>'
            
        )
    for name in regions:
        sections.append(f'<h2>{name}：同空间四倍</h2><img src="{name}/comparison.png">')
    for name in p["targets_diagnostic_only"]:
        sections += [
            (
                f"<h2>{name}逐阶段：像素诊断，不用于曲线美观评价</h2><img "
                f'src="../diagnostics-v02/{name}/stages-pixels.png">'
            ),
            (
                f"<p>蓝色：二值定位边界；红色：灰阶定位边界。</p><img "
                f'src="../diagnostics-v02/{name}/boundaries-overlay.png">'
            ),
            (
                f"<h2>{name}几何检查：局部SVG直接重渲染，原灰阶仅作双线性覆盖估计</h2><img "
                f'src="../geometry-check/{name}/geometry.png">'
            ),
        ]
    sections.append(
        "<p>早期diagnostics中的binary_boundary为Qt过密空白失败，正确证据是diagnostics-v02。没有将空白当提取结果。</p>"
    )
    (out / "index.html").write_text(
        (
            "<!doctype html><meta "
            'charset="utf-8"><style>body{font-family:Segoe UI;margin:24px}p{max-width:1000px}'
            'img{vertical-align:top}</style>'
        )
        + "\n".join(sections),
        encoding="utf8",
    )
    print(
        {
            n: {
                "C": v["paths"]["C"],
                "L": v["paths"]["L"],
                "bytes": v["paths"]["bytes"],
                "crossings": sum(v["sampled_self_crossings"]),
            }
            for n, v in measured.items()
        }
    )


if __name__ == "__main__":
    main()
