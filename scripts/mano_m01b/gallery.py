"""Build a local evidence index; all figures come from saved MANO geometry."""

import argparse
import html
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mano_m01a.render import render  # noqa: E402


def figure(path, label):
    return (
        f'<figure><a href="{path}"><img loading="lazy" src="{path}"></a>'
        f"<figcaption>{label}</figcaption></figure>"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--output", required=True)
    a = parser.parse_args()
    root = Path(a.root)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    rows = json.loads((root / "real-v01/results.json").read_text())
    meshes = json.loads((root / "visuals-v01/mesh_diagnostics.json").read_text())
    mesh = {(r["folder"], r["route"], r["stage"]): r for r in meshes}
    body = [
        "<h1>M01-B：统一求解器、双初始化</h1>",
        "<p><strong>D：共同求解器的分支稳定性和碰撞覆盖不足，"
        "目前不足以可靠决定 HaMeR 是否进入实际流程。</strong></p>",
        "<p>每组固定顺序：B-P 初始 → B-P 求解后 → B-H 初始 → B-H 求解后。"
        "B-H 只提供完整局部旋转，不获得独有锚定。所有图片来自实际 MANO 输出。"
        "点击查看原尺寸；自动拟合指标不是视觉验收。</p>",
    ]
    summary = []
    for name in sorted(set(r["folder"] for r in rows)):
        body.append(f"<section><h2>{html.escape(name)}</h2>")
        photo = json.loads((root / "real-v01" / name / "observation.json").read_text())[
            "source_photo"
        ]
        original = out / (name.replace("/", "_") + "_original.png")
        Image.open(photo).save(original)
        body.append(figure(original.name, "原照片；另见下方原始 MediaPipe 观测。"))
        body.append(
            figure(
                f"../visuals-v01/{name}/observations.png",
                "原始观测，没有逐点置信度，全部人工权重为 1。",
            )
        )
        for file, label in [
            ("photo_comparison.png", "原图坐标投影，不单独缩放或重定位。"),
            ("shaded_comparison.png", "固定掌面、侧面、斜视；每格 900 像素，展示基准共同固定。"),
            ("intersection_comparison.png", "实际相交面标记；红色不是穿透深度。"),
            ("fold_crop.png", "关节内侧：相同区域 2 倍放大，表面／网格／相交对照。"),
            ("thumb_crop.png", "拇指根部：相同区域 2 倍放大。"),
            ("side_crop.png", "侧面问题区：相同区域 2 倍放大。"),
        ]:
            body.append(figure(f"../visuals-v01/{name}/{file}", label))
        for row in [r for r in rows if r["folder"] == name]:
            m = mesh[(name, row["route"], "solved")]
            summary.append(
                {
                    "sample": name,
                    "route": row["route"],
                    "rms_px": row["solved"]["rms_pixels"],
                    "cross_finger_pairs": m["cross_finger_pairs"],
                    "finger_palm_pairs": m["finger_palm_pairs"],
                    "reported_stop_condition_met": row["solve"]["numerical_converged"],
                    "solver_seconds": row["solve"]["seconds"],
                }
            )
        body.append("</section>")
    body.append(
        "<h2>扰动与连续编辑</h2><p>noise：从各自初始化重新求解；drag：从上一步保存的完整姿态继续。"
        "这里展示预先选择的 seed 9109 和第二步拖动；全部 20 次求解及 "
        "40 个初始／结果网格检查保留在 JSON。</p>"
    )
    for name in ["E_05/00_right", "E_05/01_left"]:
        for variant in ["noise_9109", "drag_2"]:
            body.append(f"<h3>{name} / {variant}</h3>")
            body.append(
                figure(
                    f"../stability-visuals-v01/{name}/{variant}/shaded_comparison.png",
                    "初始为本次重初始化或上一步已保存姿态；相机保持该实验共同条件。",
                )
            )
    changes = []
    for row in json.loads((root / "stability-v01/results.json").read_text()):
        name = "/".join(row["folder"].split("/")[:2])
        r = row["route"]
        current = np.load(root / "stability-v01" / row["folder"] / r / "solved.npz")
        base = np.load(root / "real-v01" / name / r / "solved.npz")
        joint = (
            Rotation.from_matrix(
                current["hand_pose"] @ base["hand_pose"].transpose(0, 2, 1)
            ).magnitude()
            * 180
            / np.pi
        )
        rootangle = (
            Rotation.from_matrix(
                current["global_orient"][0] @ base["global_orient"][0].T
            ).magnitude()
            * 180
            / np.pi
        )
        changes.append(
            {
                "folder": row["folder"],
                "route": r,
                "mode": row["mode"],
                "max_joint": int(joint.argmax() + 1),
                "max_joint_change_degrees": float(joint.max()),
                "root_change_degrees": float(rootangle),
                "stopping_condition_met": row["solve"]["numerical_converged"],
            }
        )
    body.append("<h2>合成接口检查，不是真实照片准确率</h2>")
    synthetic = out / "synthetic"
    synthetic.mkdir()
    for name in ["right_open", "right_index_medium", "right_asymmetric"]:
        for route in ["P", "FullPosePerturbed"]:
            filename = f"{name}_{route}.png"
            render(
                root / "synthetic-v01" / name / f"{route}_solved.npz",
                synthetic / filename,
                "right",
                "palm",
            )
            body.append(
                figure(
                    f"synthetic/{filename}",
                    f"{name} / {route}：完整姿态扰动是测试夹具，不是 HaMeR 预测。",
                )
            )
    header = Path(__file__).with_name("gallery_header.html").read_text(encoding="utf-8")
    (out / "index.html").write_text(header + "".join(body) + "</html>", encoding="utf-8")
    (out / "summary.json").write_text(
        json.dumps(
            {"primary": summary, "stability": changes, "decision": "D", "publication_ready": False},
            indent=2,
        ),
        encoding="utf-8",
    )
    print(out / "index.html")


if __name__ == "__main__":
    main()
