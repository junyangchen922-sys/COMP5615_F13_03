# ruff: noqa: E501
# Long self-contained HTML strings; this report only assembles existing evidence.
"""A/B/C evidence gallery, explicit failed fits/exports, and separate stage timings."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import statistics
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def panel(paths, labels, out, crop=(100, 250, 924, 880), scale=1):
    columns = []
    for path, label in zip(paths, labels, strict=True):
        im = cv2.imread(str(path))
        if im is None:
            raise FileNotFoundError(path)
        # Identical crop and magnification. Full 1024 square remains available.
        x0, y0, x1, y1 = crop
        im = im[y0:y1, x0:x1]
        if scale != 1:
            im = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        header = np.full((52, im.shape[1], 3), 255, np.uint8)
        cv2.putText(
            header, label, (12, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (25, 25, 25), 1, cv2.LINE_AA
        )
        columns.append(np.vstack((header, im)))
    cv2.imwrite(str(out), np.hstack(columns))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = args.output.resolve()
    suite = args.suite.resolve()
    cases = [read(p) for p in sorted(suite.glob("*/render-manifest.json"))]
    expected = list(suite.glob("*/manifest.json"))
    if len(cases) != len(expected):
        raise RuntimeError("Rendering incomplete; refusing to claim complete gallery")
    base.mkdir(exist_ok=True)
    visuals = base / "visuals"
    visuals.mkdir(exist_ok=True)

    def link(p):
        return Path(os.path.relpath(p, base)).as_posix()

    rows = []
    sections = []
    timings = {}
    hashes = {}
    status_counts = {}
    export_failures = []
    for i, c in enumerate(cases):
        name = c["case"]
        folder = suite / name
        solutions = read(folder / "C-solutions.json")
        for _side, result in solutions.items():
            timings.setdefault("C_single_hand_solve", []).append(
                result["diagnostics"]["solve_seconds"]
            )
            status_counts[result["status"]] = status_counts.get(result["status"], 0) + 1
        comparison = {}
        section = f'<section class="case" data-id="{i}"><h2>{html.escape(name)} · {html.escape(c["provenance"]["kind"])}</h2>'
        if c["provenance"]["kind"] == "real-image-derived":
            section += (
                '<p class="warning">真实照片派生观测，没有 A 真值。C 残差高，不能宣布姿态正确。</p>'
            )
        if c["provenance"]["kind"] == "corrupted-native-observations":
            section += '<p class="warning">A 是污染前的干净姿态；它不是用户异常拖动意图的真值。不要只看平均误差，右手是受影响侧。</p>'
        section += f'<p><a href="{link(folder / "C-solutions.json")}">C 完整姿态、原观测、用户目标、状态及逐点残差</a> · <a href="{link(folder / "render-manifest.json")}">Manifest 与分阶段耗时</a></p>'
        for route, info in c["routes"].items():
            section += f"<h3>{route}</h3>"
            if info["status"] != "pose-evaluated":
                section += f'<p class="warning">{html.escape(info.get("reason", info.get("error", info["status"])))}</p>'
                continue
            visual = info["visuals"]
            vroot = ROOT / visual["path"]
            if route == "C":
                statuses = info["solve_status"]
                text = "；".join(s + ": " + v for s, v in statuses.items())
                section += f'<p class="{"warning" if any(v != "accepted_with_ambiguity" for v in statuses.values()) else "note"}">{html.escape(text)}。accepted_with_ambiguity 只表示软观测拟合通过，不代表真实姿态或视觉验收通过。</p>'
            against = info["against_A"]
            if against:
                comparison[route] = {
                    "surface_rms_mm_mean_sides": float(
                        np.mean(
                            [
                                v["corresponding_vertices_mm"]["rms"]
                                for v in against["surface"].values()
                            ]
                        )
                    ),
                    "surface_per_hand": against["surface"],
                    "global_rotation_rms_deg": against["pose"]["global_rotation_deg"]["rms"],
                    "axial_rotation_rms_deg": against["pose"]["abs_twist_deg"]["rms"],
                    "point_rms_mm": {s: v["rms"] for s, v in info["keypoints"].items()},
                    "interhand_triangle_pairs": info["contact"]["interhand"]["triangle_pairs"],
                    "interdigit_self": info["contact"]["interdigit_self"],
                }
            if route == "C":
                for n, v in info["timing_s"].items():
                    timings.setdefault("C_" + n, []).append(v)
            if visual["source"] == "Phase1-strict-export":
                for n, v in visual["timing_s"].items():
                    timings.setdefault("render_" + n, []).append(v)
            exports = visual.get("exports")
            if exports is None:
                exports = (
                    read(vroot / "export-status.json")
                    if (vroot / "export-status.json").exists()
                    else {
                        n: {"status": "baseline-exported", "file": n + ".svg"}
                        for n in ("structure", "final")
                    }
                )
            for stage, e in exports.items():
                if e["status"] != "baseline-exported":
                    export_failures.append({"case": name, "route": route, "stage": stage, **e})
                    section += f'<p class="warning">{stage} 导出被原阈值拒绝；无正式 SVG。{html.escape(e.get("error", ""))}</p>'
            if any(visual.get("clipped", {}).values()):
                section += '<p class="warning">超出固定安全区；保留原尺度，正式资产导出不合格。</p>'
            section += '<div class="images">'
            for stage, title in [
                ("observations", "输入 21 点"),
                ("shaded", "实际明暗网格"),
                ("structure", "无掌纹结构线"),
                ("final", "实际 SVG / 导出失败"),
            ]:
                image = vroot / (stage + ".png")
                target = image
                if stage in exports and exports[stage].get("file"):
                    target = vroot / exports[stage]["file"]
                section += f'<figure><a href="{link(target)}"><img loading="lazy" src="{link(image)}"></a><figcaption>{title} · 点击完整尺寸</figcaption></figure>'
            section += "</div>"
            for p in vroot.glob("*.svg"):
                hashes[link(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
        section += "</section>"
        sections.append(section)
        rows.append(
            {
                "case": name,
                "input_kind": c["provenance"]["kind"],
                "comparison_to_A": comparison,
                "C_status": {s: v["status"] for s, v in solutions.items()},
                "C_diagnostics": {s: v["diagnostics"] for s, v in solutions.items()},
            }
        )
        if name in ("open", "fist", "heldout-asymmetric", "heldout-pinch", "noise-1mm"):
            selected = ["A_full", "B_structure", "C"]
            for stage in ("shaded", "structure"):
                panel(
                    [ROOT / c["routes"][r]["visuals"]["path"] / (stage + ".png") for r in selected],
                    ["A full native", "B structure-first", "C constrained FK"],
                    visuals / (name + "-" + stage + ".png"),
                )
        if name in ("fist", "heldout-pinch"):
            surface = c["routes"]["B_structure"]["against_A"]["surface"]
            worst = max(surface.values(), key=lambda d: d["corresponding_vertices_mm"]["max"])
            position = np.array(worst["worst_A_world_m"])
            direction = np.array(c["camera"]["direction"], float)
            direction /= np.linalg.norm(direction)
            right = np.cross(direction, c["camera"]["view_up"])
            right /= np.linalg.norm(right)
            up = np.cross(right, direction)
            relative = position - np.array([0, 0.55, 0])
            xy = np.array([256 + relative @ right * 737.5, 160 - relative @ up * 737.5]) * 2
            x, y = np.rint(xy).astype(int)
            crop = (max(0, x - 100), max(0, y - 100), min(1024, x + 100), min(1024, y + 100))
            panel(
                [
                    ROOT / c["routes"][r]["visuals"]["path"] / "shaded.png"
                    for r in ("A_full", "B_structure", "C")
                ],
                ["A full / same region 3x", "B structure / same region 3x", "C / same region 3x"],
                visuals / (name + "-region-3x.png"),
                crop,
                3,
            )
    summary = {
        "cases": rows,
        "single_hand_status_counts": status_counts,
        "export_failures": export_failures,
        "timings_s": {
            n: {
                "count": len(v),
                "min": min(v),
                "median": statistics.median(v),
                "p95": float(np.percentile(v, 95)),
                "max": max(v),
            }
            for n, v in timings.items()
        },
        "svg_sha256": hashes,
        "default_changed": False,
        "publication_ready": False,
        "note": "low-level serialization is distinct from fit acceptance, safe-area and human visual acceptance",
    }
    (base / "summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False), encoding="utf8"
    )
    table = "<table><thead><tr><th>样本</th><th>B_structure 表面 RMS</th><th>C 表面 RMS</th><th>C 状态（左 / 右）</th></tr></thead><tbody>"
    for row in rows:
        b = row["comparison_to_A"].get("B_structure", {}).get("surface_rms_mm_mean_sides")
        c = row["comparison_to_A"].get("C", {}).get("surface_rms_mm_mean_sides")

        def cell(v):
            return "无 A 真值 / 不适用" if v is None else f"{v:.5f} mm"

        table += f"<tr><td>{html.escape(row['case'])}</td><td>{cell(b)}</td><td>{cell(c)}</td><td>{html.escape(' / '.join(row['C_status'].values()))}</td></tr>"
    table += "</tbody></table>"
    css = "body{font:16px system-ui;color:#172532;background:#f0f3f6;margin:24px}h1,h2,h3{font-weight:600}.case{background:white;margin:24px 0;padding:22px;border-radius:12px}.images{display:grid;grid-template-columns:repeat(4,minmax(240px,1fr));gap:12px;overflow:auto}img{width:100%;background:white}figure{margin:0}figcaption{font-size:14px}.warning{background:#fff0df;color:#813a13;padding:12px}.note{background:#e9f2f8;padding:12px}table{border-collapse:collapse;background:white}td,th{padding:10px;border:1px solid #ccd7df;text-align:left}select{font:inherit;padding:8px}a{color:#23618e}"
    page = (
        '<!doctype html><html lang="zh"><meta charset="utf-8"><title>Phase 1 A/B/C 姿态对照</title><style>'
        + css
        + "</style>"
    )
    page += '<h1>Phase 1 · 独立单手约束求解 C</h1><p>默认 UI、默认导出、手模与 Phase 0 基线未改变。骨长和指宽固定，完整姿态不经过 21 点压缩。</p><p class="note">握拳与未调参的非对称弯指明显改善；拇指复合姿态仅小幅改善，噪声和近共线存在退化。真实 E/F/M 拟合未通过。C 尚不能宣称全面优于 B_structure。</p><p>表面 RMS 为两手各自 RMS 的平均；异常输入主要影响右手，请查看逐手指标。毫米为标准化手模坐标单位。穿插诊断不是解剖验收。</p>'
    page += (
        f'<p><a href="summary.json">完整指标与独立耗时</a> · <a href="{link(ROOT / "docs/demo/POSE_PHASE1_CONSTRAINED_SOLVER_2026-09-08.md")}">实施报告</a></p>'
        + table
    )
    page += (
        '<p><label>选择样本 <select id="pick"><option value="all">全部</option>'
        + "".join(
            f'<option value="{i}">{html.escape(r["case"])}</option>' for i, r in enumerate(rows)
        )
        + "</select></label></p>"
        + "".join(sections)
    )
    page += '<script>document.getElementById("pick").onchange=function(){document.querySelectorAll(".case").forEach((e,i)=>e.hidden=this.value!=="all"&&this.value!==String(i))}</script></html>'
    (base / "index.html").write_text(page, encoding="utf8")
    print(
        "Assembled",
        len(rows),
        "cases;",
        sum(status_counts.values()),
        "single-hand C solves;",
        len(export_failures),
        "stage rejections",
    )


if __name__ == "__main__":
    main()
