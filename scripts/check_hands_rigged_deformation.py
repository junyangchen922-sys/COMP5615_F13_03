"""Compare native and landmark-retargeted deformation using shared open/fist fixtures."""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import asdict, replace
from pathlib import Path

import diagnose_e05_visual_sample as diag
import numpy as np
from fingerspelling_asset_generator.asset_manifest import (
    AssetExportOptions,
    AssetExportRequest,
    export_svg_asset,
)
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.illustration_fidelity import (
    prepare_fidelity_illustration,
    retarget_fidelity,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.svg_asset import CameraSnapshot

from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import Vec3, documents_from_skeleton, load_sign_skeleton

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "output/hands-rigged-comparison"
OUT = BASE / "deformation-checks"
NATIVE = BASE / "native-validation-final"
VERSIONS = {
    "fps": "opengameart-fps-arms-cc0-v2",
    "candidate": "blendswap-hands-rigged-cc0-candidate-v1",
}


def save_meshes(path, meshes):
    np.savez_compressed(
        path,
        **{
            f"{side}_{key}": getattr(m, key)
            for side, m in zip(("left", "right"), meshes, strict=True)
            for key in ("vertices", "faces")
        },
    )


def build():
    OUT.mkdir(exist_ok=False)
    spec = json.loads((NATIVE / "extraction.json").read_text(encoding="utf8"))
    baseline = BASE / "frozen-baseline/output/e05-visual-sample"
    base_sk = load_sign_skeleton(baseline / "E_05-front/source")
    record = json.loads((baseline / "sample-report.json").read_text(encoding="utf8"))["cases"][0]
    camera = CameraSnapshot(**record["camera"])
    assets = {k: load_rigged_hand_asset(ROOT / "hand-assets" / v) for k, v in VERSIONS.items()}
    report = []
    for preset in ("open", "fist"):
        hands = {}
        native_world = {}
        rotations = {}
        for side in ("left", "right"):
            data = np.load(NATIVE / f"{side}-{preset}.npz")
            bones = spec[side]["bones"]
            lookup = {b["name"]: (i, b) for i, b in enumerate(bones)}
            suffix = "L" if side == "left" else "R"
            g = np.eye(4)
            g[:3, :3] = np.diag([-1.0, 1.0, -1.0]) if side == "left" else np.eye(3)
            g[:3, 3] = [-0.1 if side == "left" else 0.1, 0.36, -0.1]
            rotations[side] = g

            def endpoint(name, end, lookup=lookup, suffix=suffix, g=g, data=data):
                i, b = lookup[name + "." + suffix]
                p = np.r_[b["rest_" + end], 1.0]
                return (g @ data["transforms"][i] @ p)[:3]

            pts = [endpoint("hand", "head")]
            for f in ("thumb", "index", "middle", "ring", "pinky"):
                prefix = "thumb" if f == "thumb" else "f_" + f
                pts += [endpoint(prefix + ".01", "head")] + [
                    endpoint(prefix + f".{j:02}", "tail") for j in (1, 2, 3)
                ]
            hands[side] = replace(
                getattr(base_sk, side + "_hand"), landmarks=tuple(Vec3(*p) for p in pts)
            )
            native_world[side] = data["vertices"] @ g[:3, :3].T + g[:3, 3]
        sk = replace(
            base_sk,
            sign_language="TEST",
            symbol=preset.upper(),
            left_hand=hands["left"],
            right_hand=hands["right"],
            body=replace(
                base_sk.body,
                left_wrist=hands["left"].landmarks[0],
                right_wrist=hands["right"].landmarks[0],
            ),
        )
        source = OUT / preset / "shared-source"
        write_schema3_sample(
            documents_from_skeleton(
                sk,
                metadata={
                    "review": {"status": "reviewed", "scope": "automated-deformation-fixture-only"},
                    "fixture_provenance": {
                        "native_pose": preset,
                        "not_a_sign_language_letter": True,
                        "finger_controls_degrees": 0 if preset == "open" else 65,
                        "thumb": "rest"
                        if preset == "open"
                        else "length-preserving opposition preset",
                    },
                },
            ),
            source,
        )
        # Native and retargeted models use identical target landmarks/camera.
        for key, asset in assets.items():
            output = OUT / preset / key
            output.mkdir(parents=True)
            sample = prepare_fidelity_illustration(asset, sk, camera)
            diag.OUT = output
            diag.diagnostics(sk, sample.meshes, camera, preset, sample)
            opts = AssetExportOptions(
                "both",
                preset,
                "NOASSERTION",
                "pending",
                None,
                "structure-first-v1",
                "native-rig-test-v1",
                illustration_profile="structure-first-v1",
                mesh_asset_version=asset.asset_version,
            )
            start = time.perf_counter()
            model_source = output / "source"
            shutil.copytree(source, model_source)
            result = export_svg_asset(AssetExportRequest(model_source, sk, camera, opts))
            elapsed = (time.perf_counter() - start) * 1000
            diag.raster(result.svg_path.read_text(encoding="utf8"), output / "actual-qt.png")
            save_meshes(output / "meshes.npz", sample.meshes)
            differences = {}
            if key == "candidate":
                for side, m in zip(("left", "right"), sample.meshes, strict=True):
                    delta = np.linalg.norm(m.vertices - native_world[side], axis=1)
                    differences[side] = {
                        "max_landmark_adaptation_error_m": float(delta.max()),
                        "rms_landmark_adaptation_error_m": float(np.sqrt(np.mean(delta**2))),
                    }
                native_meshes = [
                    replace(
                        m,
                        vertices=native_world[side],
                        faces=np.load(NATIVE / f"{side}-{preset}.npz")["faces"],
                    )
                    for side, m in zip(("left", "right"), sample.meshes, strict=True)
                ]
                save_meshes(output / "native-meshes.npz", native_meshes)
                diag.diagnostics(sk, native_meshes, camera, preset + "-native")
            report.append(
                {
                    "preset": preset,
                    "model": key,
                    "export_ms": elapsed,
                    "native_vs_retarget": differences,
                    "camera": asdict(camera),
                    "svg": str(result.svg_path.relative_to(BASE)),
                }
            )
            print(preset, key, round(elapsed), "ms", differences, flush=True)
    # Save letter meshes for accurate Blender clay renders under the frozen camera.
    letter_records = json.loads((baseline / "sample-report.json").read_text(encoding="utf8"))[
        "cases"
    ]
    for r in letter_records:
        name = r["sample"] + "-" + r["view"]
        sk = load_sign_skeleton(baseline / name / "source")
        for key, asset in assets.items():
            target = OUT / "letters" / name / key
            target.mkdir(parents=True)
            pose = retarget_fidelity(asset, sk)
            meshes = [
                linear_blend_skin(m, pose.bone_transforms)
                for m in (asset.left_mesh, asset.right_mesh)
            ]
            save_meshes(target / "meshes.npz", meshes)
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print("DEFORMATION_CHECKS_COMPLETE", flush=True)


if __name__ == "__main__":
    build()
