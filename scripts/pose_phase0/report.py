# ruff: noqa: E402, E501
# Explicit local imports and self-contained HTML template strings.
"""Assemble inspectable Phase 0 evidence without repainting or regenerating assets."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from fingerspelling_asset_generator import pose_retarget as pr
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset

from cv_experiment.schema3 import load_sign_skeleton
from pose_phase0.metrics import rotation_diagnostics

BASE = ROOT / "output/pose-phase0"
RUNS = ("hands", "hands-continuation", "fps-compatibility")


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def write(p, x):
    p.write_text(json.dumps(x, indent=2, allow_nan=False), encoding="utf8")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def panel(images, names, path, crop=None):
    columns = []
    for im, name in zip(images, names, strict=True):
        if crop is not None:
            x0, y0, x1, y1 = crop
            im = im[y0:y1, x0:x1]
        top = np.full((52, im.shape[1], 3), 255, np.uint8)
        cv2.putText(
            top, name, (12, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 1, cv2.LINE_AA
        )
        columns.append(np.vstack((top, im)))
    cv2.imwrite(str(path), np.hstack(columns))


def main():
    global BASE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    BASE = parser.parse_args().base.resolve()
    write(BASE / "C-contract.json", read(Path(__file__).with_name("c_contract.json")))
    cases = []
    artifacts = {}
    summary = []
    blocks = []
    for run in RUNS:
        for p in sorted((BASE / run).rglob("manifest.json")):
            d = read(p)
            folder = p.parent
            real = "real" in p.parts
            entry = {
                "case": d["case"],
                "model": d["model"],
                "real": real,
                "directory": folder.relative_to(BASE).as_posix(),
                "routes": {},
                "comparison": {},
                "native_equivalence": d.get("native_blender_vs_runtime_mm"),
            }
            asset = load_rigged_hand_asset(
                ROOT
                / "hand-assets"
                / (
                    "blendswap-hands-rigged-cc0-candidate-v1"
                    if d["model"] == "hands"
                    else "opengameart-fps-arms-cc0-v2"
                )
            )
            source = (
                (
                    BASE
                    / "frozen/fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2"
                    / d["case"]
                    / "source"
                )
                if real
                else folder / "observations"
            )
            sk = load_sign_skeleton(source)
            input_hashes = {
                n: sha(source / n) for n in ("body.json", "left_hand.json", "right_hand.json")
            }
            entry["input_hashes"] = input_hashes
            entry["input_file_paths"] = {
                n: (source / n).relative_to(BASE).as_posix() for n in input_hashes
            }
            if real:
                lengths = []
                for b in asset.rig.bones:
                    side = "left" if b.name.endswith(".L") else "right"
                    head, tail = pr._target_segment(b.name, side, sk)
                    rest = np.linalg.norm(np.array(b.rest_tail) - b.rest_head)
                    observed = np.linalg.norm(tail - head)
                    lengths.append(
                        {
                            "bone": b.name,
                            "observed_segment_mm": float(observed * 1000),
                            "canonical_segment_mm": float(rest * 1000),
                            "ratio": float(observed / rest),
                            "note": "palm target uses wrist-to-MCP convention; ratio is NOT anatomical accuracy",
                        }
                    )
                entry["real_input_bone_lengths"] = lengths
                entry["accuracy_to_ground_truth"] = None
                points = {
                    s: np.array([[x.x, x.y, x.z] for x in getattr(sk, s + "_hand").landmarks])
                    for s in ("left", "right")
                }
                entry["contact_candidates"] = [
                    {
                        **c,
                        "stored_point_distance_mm": float(
                            np.linalg.norm(
                                points["left"][c["left_landmark"]]
                                - points["right"][c["right_landmark"]]
                            )
                            * 1000
                        ),
                    }
                    for c in d["contact_candidates"]
                ]
            for route, r in d["routes"].items():
                rd = folder / route
                entry["routes"][route] = {
                    "exports": r.get(
                        "exports",
                        {
                            "final": {"status": "baseline-exported", "file": "final.svg"},
                            "structure": {"status": "baseline-exported", "file": "structure.svg"},
                        },
                    ),
                    "clipped": r["clipped"],
                    "keypoints": r["keypoints"],
                    "contact": r["contact"],
                    "time_s": r.get("time_s"),
                }
                for file in [*rd.glob("*.svg"), *rd.glob("*.npz"), *source.glob("*.json")]:
                    artifacts[file.relative_to(BASE).as_posix()] = sha(file)
                if (folder / "A-full-transforms.npz").exists():
                    artifacts[(folder / "A-full-transforms.npz").relative_to(BASE).as_posix()] = (
                        sha(folder / "A-full-transforms.npz")
                    )
                if not real and route in d["comparisons"]:
                    c = d["comparisons"][route]
                    entry["comparison"][route] = {
                        "rotation_rms_deg": c["pose"]["global_rotation_deg"]["rms"],
                        "twist_abs_rms_deg": c["pose"]["abs_twist_deg"]["rms"],
                        "surface": c["surface"],
                        "keypoint_max_mm": max(
                            x["endpoint_error_mm"]["max"] for x in r["keypoints"].values()
                        ),
                        "worst_bones_by_head_error": sorted(
                            c["pose"]["bones"], key=lambda x: x["head_error_mm"], reverse=True
                        )[:5],
                    }
                    summary.append(
                        {
                            "case": d["case"],
                            "model": d["model"],
                            "route": route,
                            "surface_rms_mm_mean_sides": float(
                                np.mean(
                                    [
                                        x["corresponding_vertices_mm"]["rms"]
                                        for x in c["surface"].values()
                                    ]
                                )
                            ),
                            "surface_max_mm": max(
                                x["corresponding_vertices_mm"]["max"] for x in c["surface"].values()
                            ),
                            "rotation_rms_deg": c["pose"]["global_rotation_deg"]["rms"],
                            "keypoint_max_mm": entry["comparison"][route]["keypoint_max_mm"],
                        }
                    )
            cases.append(entry)
            heading = ("REAL / " if real else "SYNTHETIC / ") + d["case"] + " / " + d["model"]
            block = '<section class="case"><h2>' + html.escape(heading) + "</h2>"
            block += (
                '<p><a href="'
                + p.relative_to(BASE).as_posix()
                + '">完整 Manifest / metrics</a></p>'
            )
            if real:
                block += '<p class="warning">没有真实完整姿态真值：A 缺省。以下不是相对真值的准确率。</p>'
            if d.get("provenance", {}).get("contact_indices"):
                block += '<p class="warning">骨点接触压力样本，不是该字母的原生姿态真值，也不保证皮肤接触合法。</p>'
            for route, r in entry["routes"].items():
                rd = folder / route
                exports = r["exports"]
                block += "<h3>" + html.escape(route) + "</h3>"
                if exports["final"]["status"] != "baseline-exported":
                    block += (
                        '<p class="warning">原管线拒绝；显示独立诊断 SVG。'
                        + html.escape(exports["final"].get("error", ""))
                        + "</p>"
                    )
                if any(r["clipped"].values()):
                    block += '<p class="warning">超出固定安全区；不调整缩放掩盖裁切，应用正式导出会拒绝。</p>'
                block += '<div class="row">'
                for name, title in [
                    ("observations", "同一输入 21 点"),
                    ("shaded", "实际明暗手模"),
                    ("structure", "无掌纹结构线"),
                    ("final", "SVG 线稿"),
                ]:
                    href = (
                        (rd / (exports[name]["file"] if name in exports else name + ".png"))
                        .relative_to(BASE)
                        .as_posix()
                    )
                    src = (rd / (name + ".png")).relative_to(BASE).as_posix()
                    block += f'<figure><a href="{href}"><img loading="lazy" src="{src}"></a><figcaption>{title}（点击大图 / SVG）</figcaption></figure>'
                block += "</div>"
            block += "</section>"
            blocks.append(block)
    write(
        BASE / "diagnostics-summary.json",
        {
            "schema": "phase0-summary/1.0",
            "cases": cases,
            "table": summary,
            "artifact_sha256": artifacts,
            "production_default_changed": False,
            "C": "reserved-not-implemented",
            "publication_ready": False,
        },
    )
    # Common crop for FULL hand displays, same pixels for every A/B route.
    visuals = BASE / "visuals"
    visuals.mkdir(exist_ok=True)
    for name in ("open", "fist"):
        folder = BASE / "hands" / name / "hands"
        routes = ("A_full", "B_default", "B_structure")
        names = ("A full native", "B default reconstruction", "B structure-first reconstruction")
        upper = []
        lower = []
        for route in routes:
            upper.append(cv2.imread(str(folder / route / "shaded.png")))
            lower.append(cv2.imread(str(folder / route / "final.png")))
        panel(upper, names, visuals / (name + "-shaded.png"), (100, 250, 924, 880))
        panel(lower, names, visuals / (name + "-svg.png"), (100, 250, 924, 880))
    folder = BASE / "hands-continuation/twist30/hands"
    data = read(folder / "manifest.json")
    sk = load_sign_skeleton(folder / "observations")
    open_folder = BASE / "hands/open/hands"
    open_sk = load_sign_skeleton(open_folder / "observations")
    native_asset = load_rigged_hand_asset(
        ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1"
    )
    bone_indices = {bone.name: i for i, bone in enumerate(native_asset.rig.bones)}
    open_t = np.load(open_folder / "A-full-transforms.npz")["matrices"]
    twist_t = np.load(folder / "A-full-transforms.npz")["matrices"]
    observability = {}
    for side, suffix in (("left", "L"), ("right", "R")):
        a_points = np.array([[p.x, p.y, p.z] for p in getattr(open_sk, side + "_hand").landmarks])
        b_points = np.array([[p.x, p.y, p.z] for p in getattr(sk, side + "_hand").landmarks])
        i = bone_indices["f_index.03." + suffix]
        observability[side] = {
            "max_point_difference_mm": float(
                np.linalg.norm(a_points - b_points, axis=1).max() * 1000
            ),
            "full_distal_rotation_difference_degrees": rotation_diagnostics(
                open_t[i], twist_t[i], np.eye(3)
            )["global_rotation_deg"],
        }
    write(BASE / "observability.json", observability)
    dr = np.array(data["camera"]["direction"], float)
    right = np.cross(dr, data["camera"]["view_up"])
    up = np.cross(right, dr)
    origin = np.array(
        [[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)]
    ).mean(axis=0)
    p = np.array([[v.x, v.y, v.z] for v in sk.right_hand.landmarks])[7:9].mean(axis=0)
    xy = np.array([256 + (p - origin) @ right * 737.5, 160 - (p - origin) @ up * 737.5]) * 2
    x, y = np.rint(xy).astype(int)
    crop = (max(0, x - 75), max(0, y - 90), min(1024, x + 75), min(1024, y + 90))
    panels = []
    for route in ("A_full", "B_structure"):
        im = cv2.imread(str(folder / route / "shaded.png"))
        x0, y0, x1, y1 = crop
        panels.append(
            cv2.resize(im[y0:y1, x0:x1], None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        )
    panel(
        panels,
        ["A: complete 30 deg roll", "B: same 21 points, lost roll"],
        visuals / "twist-tip-4x.png",
    )
    css = "body{font:16px system-ui;color:#172532;background:#eef2f5;margin:24px}h1,h2,h3{font-weight:600}.case{background:white;padding:20px;margin:20px 0;border-radius:12px}.row{display:grid;grid-template-columns:repeat(4,minmax(220px,1fr));gap:12px;overflow:auto}figure{margin:0}img{width:100%;background:white}figcaption{font-size:14px}.warning{color:#8a3510;background:#fff2e6;padding:12px}select{font:inherit;padding:8px}a{color:#235f95}"
    page = (
        '<!doctype html><html lang="zh"><meta charset="utf-8"><title>Phase 0 姿态诊断</title><style>'
        + css
        + "</style><h1>21 点 → 完整姿态：Phase 0</h1><p>冻结 "
        + html.escape(read(BASE / "freeze.json")["commit"][:7])
        + ' · A 直接驱动完整矩阵 · B 两条现有重建 · C 未实现 · 默认 UI / 手模未修改</p><p>相同输入、相机、512×512 画布与线宽。毫米为标准手模坐标单位，不是单目真实人体测量精度。低层 SVG 出图不代表应用安全区或视觉验收通过。</p><p><a href="diagnostics-summary.json">总指标与文件哈希</a> · <a href="C-contract.json">C 实验契约</a> · <a href="observability.json">相同 21 点反例</a></p><label>显示样本 <select id="pick"><option value="all">全部</option>'
        + "".join(
            f'<option value="{i}">{html.escape(c["case"] + " / " + c["model"] + (" / real" if c["real"] else " / synthetic"))}</option>'
            for i, c in enumerate(cases)
        )
        + "</select></label>"
        + "".join(blocks)
        + '<script>document.getElementById("pick").onchange=function(){document.querySelectorAll(".case").forEach((e,i)=>e.hidden=this.value!=="all"&&this.value!==String(i))}</script></html>'
    )
    (BASE / "index.html").write_text(page, encoding="utf8")
    print(
        "Report assembled:",
        len(cases),
        "cases;",
        sum(len(x["routes"]) for x in cases),
        "routes;",
        len(artifacts),
        "hashed artifacts",
    )


if __name__ == "__main__":
    main()
