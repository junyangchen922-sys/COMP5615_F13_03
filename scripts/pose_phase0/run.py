# ruff: noqa: E402
# Local source paths must be installed before importing the uninstalled experiment package.
"""Run only Phase 0 frozen-input experiments. No new solver or default changes."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    *[str(ROOT / x / "src") for x in (".", "fingerspelling-asset-generator", "schema3.0viewer")],
]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_fidelity import (
    prepare_fidelity_illustration,
    render_fidelity_svg,
    retarget_fidelity,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_retarget import RetargetedPose, retarget_pose
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions

from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import (
    DataStatus,
    Vec3,
    default_sign_skeleton,
    documents_from_skeleton,
    load_sign_skeleton,
)
from pose_phase0.metrics import (
    apply,
    bone_frame,
    contact_metrics,
    pose_metrics,
    stats,
    surface_metrics,
)
from pose_phase0.projection import project_complete_pose
from pose_phase0.render import board, images

SIDES = ("left", "right")
MODELS = {"hands": "blendswap-hands-rigged-cc0-candidate-v1", "fps": "opengameart-fps-arms-cc0-v2"}
CASES = {
    "open": ("open", "front", None),
    "flex25": ("flex25", "front", None),
    "flex45": ("flex45", "front", None),
    "fist": ("fist", "front", None),
    "opposition": ("opposition", "front", None),
    "side": ("flex45", "side", None),
    "twist30": ("twist30", "front", None),
    "contact-E": ("flex25", "front", (8, 8)),
    "contact-F": ("flex45", "front", (11, 10)),
    "contact-M": ("open", "front", (0, 6)),
}


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def endpoints(asset, transforms, side):
    suffix = "L" if side == "left" else "R"
    lookup = {b.name: (i, b) for i, b in enumerate(asset.rig.bones)}

    def point(name, end):
        i, b = lookup[name + "." + suffix]
        return apply(transforms[i], getattr(b, "rest_" + end))

    pts = [point("hand", "head")]
    for name in ("thumb", "f_index", "f_middle", "f_ring", "f_pinky"):
        pts.append(point(name + ".01", "head"))
        pts.extend(point(name + f".{i:02}", "tail") for i in (1, 2, 3))
    return np.array(pts)


def make_skeleton(asset, t, source="native"):
    sk = default_sign_skeleton("TEST", "POSE")
    hands = {
        s: replace(
            getattr(sk, s + "_hand"),
            data_status=DataStatus.DETECTED,
            landmarks=tuple(Vec3(*p) for p in endpoints(asset, t, s)),
        )
        for s in SIDES
    }
    bones = {b.name: (i, b) for i, b in enumerate(asset.rig.bones)}
    elbows = {
        s: Vec3(*apply(t[bones["forearm." + suffix][0]], bones["forearm." + suffix][1].rest_head))
        for s, suffix in zip(SIDES, ("L", "R"), strict=True)
    }
    body = replace(
        sk.body,
        data_status=DataStatus.DETECTED,
        left_shoulder=Vec3(-0.2, 0.55, 0),
        right_shoulder=Vec3(0.2, 0.55, 0),
        left_wrist=hands["left"].landmarks[0],
        right_wrist=hands["right"].landmarks[0],
        left_elbow=elbows["left"],
        right_elbow=elbows["right"],
    )
    return replace(sk, body=body, left_hand=hands["left"], right_hand=hands["right"])


def landmarks_error(asset, t, sk):
    result = {}
    for s in SIDES:
        expected = np.array([[p.x, p.y, p.z] for p in getattr(sk, s + "_hand").landmarks])
        actual = endpoints(asset, t, s)
        result[s] = {
            "endpoint_error_mm": stats(np.linalg.norm(actual - expected, axis=1) * 1000),
            "per_point_error_mm": (np.linalg.norm(actual - expected, axis=1) * 1000).tolist(),
        }
    return result


def verify_freeze(base):
    spec = json.loads((base / "freeze.json").read_text(encoding="utf8"))
    for name, expected in spec["files"].items():
        assert sha(base / "frozen" / name) == expected, "snapshot changed " + name
        assert sha(ROOT / name) == expected, "production / baseline changed " + name
    return spec


def native_case(base, asset, name):
    preset, view, contact = CASES[name]
    spec = json.loads((base / "native/extraction.json").read_text(encoding="utf8"))
    lookup = {b.name: i for i, b in enumerate(asset.rig.bones)}
    t = np.repeat(np.eye(4)[None], len(lookup), axis=0)
    axes = {}
    native = {}
    globals = {}
    for side in SIDES:
        data = np.load(base / "native" / f"{side}-{preset}.npz")
        g = np.eye(4)
        g[:3, :3] = np.diag([-1.0, 1.0, -1.0]) if side == "left" else np.eye(3)
        g[:3, 3] = [-0.11 if side == "left" else 0.11, 0.35, 0]
        globals[side] = g
        for i, b in enumerate(spec[side]["bones"]):
            t[lookup[b["name"]]] = g @ data["transforms"][i]
            axes[b["name"]] = np.array(b["rest_axes"])
        native[side] = data["vertices"] @ g[:3, :3].T + g[:3, 3]
    if contact:
        # Synthetic stress fixture: align the named *bone points*, NOT skin surfaces.
        # This may penetrate even in A and is deliberately measured, not "fixed".
        delta = endpoints(asset, t, "left")[contact[0]] - endpoints(asset, t, "right")[contact[1]]
        for i, b in enumerate(asset.rig.bones):
            if b.name.endswith(".R"):
                t[i, :3, 3] += delta
        native["right"] += delta
        globals["right"][:3, 3] += delta
        # Centre both roots together; identical global shift for all paths.
        center = (endpoints(asset, t, "left")[0] + endpoints(asset, t, "right")[0]) / 2
        shift = np.array([0.0, 0.35, 0]) - center
        t[:, :3, 3] += shift
        for side in SIDES:
            native[side] += shift
            globals[side][:3, 3] += shift
    camera = CameraSnapshot(
        (0, 0, -3), (0, 0, 0), (0, 1, 0), (1, 0, 0) if view == "side" else (0, 0, 1)
    )
    sk = make_skeleton(asset, t)
    return (
        sk,
        t,
        axes,
        native,
        camera,
        {
            "type": "native-synthetic",
            "preset": preset,
            "contact_indices": contact,
            "contact_semantics": (
                "bone-point contact stress, not a BSL letter or certified skin contact"
            ),
            "global_transforms": {k: v.tolist() for k, v in globals.items()},
        },
    )


def complete_pose(t, sk):
    return RetargetedPose(
        t, {"left": 1.0, "right": 1.0}, {}, method="phase0-full-native-matrices", render_skeleton=sk
    )


def run_case(base, output, name, model, assets):
    primary = assets["hands"]
    asset = assets[model]
    sk, native_t, axes, native, cam, provenance = native_case(base, primary, name)
    if model == "hands":
        a = native_t
    else:
        lookup = {b.name: i for i, b in enumerate(primary.rig.bones)}
        a = np.array([native_t[lookup[b.name]] for b in asset.rig.bones])
        axes = {b.name: bone_frame(b.rest_head, b.rest_tail) for b in asset.rig.bones}
        provenance["compatibility"] = (
            "Same complete canonical matrices by bone name and SAME Hands Rigg"
            "ed 21 observations; FPS bind proportions differ and lack palm_thu"
            "mb. A FPS is transfer compatibility, not validated Blender ground"
            " truth."
        )
    dest = output / name / model
    dest.mkdir(parents=True, exist_ok=False)
    write_schema3_sample(
        documents_from_skeleton(sk, metadata={"experiment": provenance}), dest / "observations"
    )
    np.savez_compressed(dest / "A-full-transforms.npz", matrices=a)
    routes = {
        "A_full": complete_pose(a, sk),
        "B_default": retarget_pose(asset, sk),
        "B_structure": retarget_fidelity(asset, sk),
    }
    record = {
        "case": name,
        "model": model,
        "asset": asset.asset_version,
        "provenance": provenance,
        "camera": asdict(cam),
        "fixed_canvas": [512, 512],
        "scale_units_per_meter": 737.5,
        "publication_ready": False,
        "C": {
            "status": "reserved-not-implemented",
            "input": "observations",
            "reference": "A-full-transforms.npz",
            "same_downstream_renderer": True,
        },
        "routes": {},
        "comparisons": {},
    }
    a_meshes = [linear_blend_skin(m, a) for m in (asset.left_mesh, asset.right_mesh)]
    if model == "hands":
        record["native_blender_vs_runtime_mm"] = {
            s: stats(np.linalg.norm(m.vertices - native[s], axis=1) * 1000)
            for s, m in zip(SIDES, a_meshes, strict=True)
        }
        assert max(v["max"] for v in record["native_blender_vs_runtime_mm"].values()) < 0.002
    for route, pose in routes.items():
        print(name, model, route, flush=True)
        start = time.perf_counter()
        rd = dest / route
        rd.mkdir()
        art = project_complete_pose(asset, sk, cam, pose)
        if route == "B_structure" and name == "open" and model == "fps":
            ref = prepare_fidelity_illustration(asset, sk, cam)
            opt = SvgRenderOptions("parity", "parity", "parity", "both")
            assert render_fidelity_svg(ref, opt) == render_fidelity_svg(art, opt)
            record["adapter_parity"] = (
                "exact SVG bytes match production prepare_fidelity_illustration"
            )
        np.savez_compressed(
            rd / "pose.npz",
            matrices=pose.bone_transforms,
            **{s + "_vertices": m.vertices for s, m in zip(SIDES, art.meshes, strict=True)},
        )
        error = [
            np.linalg.norm(x.vertices - y.vertices, axis=1)
            for x, y in zip(a_meshes, art.meshes, strict=True)
        ]
        exports = images(art, sk, cam, rd, route, error if route != "A_full" else None)
        record["routes"][route] = {
            "time_s": round(time.perf_counter() - start, 3),
            "keypoints": landmarks_error(asset, pose.bone_transforms, sk),
            "contact": contact_metrics(art.meshes, asset),
            "clipped": art.art.clipped,
            "svg_sha256": sha(rd / exports["final"]["file"]),
            "exports": exports,
        }
        if route != "A_full":
            record["comparisons"][route] = {
                "pose": pose_metrics(asset, a, pose.bone_transforms, axes),
                "surface": {
                    s: surface_metrics(x.vertices, y.vertices, x.faces)
                    for s, x, y in zip(SIDES, a_meshes, art.meshes, strict=True)
                },
            }
            write(rd / "errors.json", record["comparisons"][route])
    board([dest / x for x in routes], dest / "comparison.png")
    write(dest / "manifest.json", record)
    return record


def run_real(base, output, case, assets):
    folder = (
        base / "frozen/fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2" / case
    )
    sk = load_sign_skeleton(folder / "source")
    cam = CameraSnapshot(**json.loads((folder / "camera.json").read_text(encoding="utf8")))
    source = json.loads((folder / "source/body.json").read_text(encoding="utf8"))
    expect = json.loads((folder / "expected.json").read_text(encoding="utf8"))
    for model, asset in assets.items():
        dest = output / "real" / case / model
        dest.mkdir(parents=True, exist_ok=False)
        record = {
            "case": case,
            "model": model,
            "input": "real-image-derived unreviewed observations, frozen golden source",
            "A": None,
            "A_absent_reason": (
                "No independent complete ground-truth rotations for the real photo"
                ". B is NOT relabelled A."
            ),
            "C": "reserved-not-implemented",
            "publication_ready": False,
            "camera": asdict(cam),
            "routes": {},
            "image_observations": source.get("metadata", {}).get("image_observations"),
            "contact_candidates": expect["contact_candidates"],
        }
        for route, pose in {
            "B_default": retarget_pose(asset, sk),
            "B_structure": retarget_fidelity(asset, sk),
        }.items():
            print("real", case, model, route, flush=True)
            rd = dest / route
            rd.mkdir()
            art = project_complete_pose(asset, sk, cam, pose)
            exports = images(art, sk, cam, rd, route)
            record["routes"][route] = {
                "keypoints": landmarks_error(asset, pose.bone_transforms, sk),
                "contact": contact_metrics(art.meshes, asset),
                "exports": exports,
                "rotation_error": None,
                "surface_error_to_truth": None,
                "clipped": art.art.clipped,
                "absolute_transform_file": str((rd / "pose.npz").relative_to(output)),
            }
            np.savez_compressed(rd / "pose.npz", matrices=pose.bone_transforms)
        board([dest / x for x in record["routes"]], dest / "comparison.png")
        write(dest / "manifest.json", record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=ROOT / "output/pose-phase0")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cases", nargs="+", default=list(CASES))
    parser.add_argument("--models", nargs="+", choices=list(MODELS), default=["hands"])
    parser.add_argument("--real", nargs="*", default=[])
    args = parser.parse_args()
    freeze = verify_freeze(args.base)
    args.output.mkdir(parents=True, exist_ok=False)
    assets = {k: load_rigged_hand_asset(ROOT / "hand-assets" / v) for k, v in MODELS.items()}
    rows = []
    for case in args.cases:
        for model in args.models:
            rows.append(run_case(args.base, args.output, case, model, assets))
    if args.real:
        run_assets = {k: assets[k] for k in args.models}
    for case in args.real:
        run_real(args.base, args.output, case, run_assets)
    write(
        args.output / "run.json",
        {
            "freeze_commit": freeze["commit"],
            "argv": sys.argv,
            "cases": [{"case": x["case"], "model": x["model"]} for x in rows],
            "script_sha256": {p.name: sha(p) for p in Path(__file__).parent.glob("*.py")},
            "production_unchanged": True,
            "publication_ready": False,
        },
    )
    verify_freeze(args.base)


if __name__ == "__main__":
    main()
