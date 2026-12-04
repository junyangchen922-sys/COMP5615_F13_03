# ruff: noqa: E402
# Load independent local source packages before importing them.
"""Render evaluated A/B/C poses without hiding baseline contour failures."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.svg_asset import CameraSnapshot
from pose_phase0 import projection
from pose_phase0.run import complete_pose, endpoints

from cv_experiment.schema3 import load_sign_skeleton
from pose_phase1.render import images
from pose_phase1.suite import P0, changed, verify_lock, write


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--suite", type=Path, required=True)
    p.add_argument("--cases", nargs="*")
    p.add_argument("--visual-dir", default="visuals-v1")
    args = p.parse_args()
    args.suite = args.suite.resolve()
    verify_lock()
    asset = load_rigged_hand_asset(ROOT / "hand-assets/blendswap-hands-rigged-cc0-candidate-v1")
    for mf in sorted(args.suite.glob("*/manifest.json")):
        record = json.loads(mf.read_text(encoding="utf8"))
        name = record["case"]
        if args.cases and name not in args.cases:
            continue
        dest = mf.parent
        sk = load_sign_skeleton(dest / "observations")
        cam = CameraSnapshot(**record["camera"])
        for route, info in record["routes"].items():
            if info["status"] != "pose-evaluated":
                continue
            folder = dest / route
            target = folder / args.visual_dir
            if target.exists():
                raise FileExistsError("Refusing to overwrite rendered evidence: " + str(target))
            existing = info.get("existing_visuals")
            if (
                route == "A_full"
                and record["provenance"]["kind"] == "corrupted-native-observations"
            ):
                existing = str((P0 / "hands/open/hands/A_full").relative_to(ROOT))
            # Replay the known native side failure through the unchanged strict serializer.
            if existing and not (name == "side" and route == "A_full"):
                legacy_manifest = json.loads(
                    (ROOT / existing).parent.joinpath("manifest.json").read_text(encoding="utf8")
                )
                legacy_clipped = legacy_manifest["routes"][route]["clipped"]
                info["visuals"] = {
                    "clipped": legacy_clipped,
                    "source": "frozen-Phase0",
                    "path": existing,
                    "timing_s": None,
                    "timing_note": "not rerendered; use Phase 0 recorded timings",
                }
                continue
            print("render", name, route, flush=True)
            t = np.load(folder / "pose.npz")["matrices"]
            render_sk = sk
            if route in ("A_full", "C"):
                for side in ("left", "right"):
                    render_sk = changed(render_sk, side, endpoints(asset, t, side))
            spent = [0.0]

            def measured_lbs(*a, spent=spent, **kw):
                start = time.perf_counter()
                m = linear_blend_skin(*a, **kw)
                spent[0] += time.perf_counter() - start
                return m

            start = time.perf_counter()
            with patch.object(projection, "linear_blend_skin", measured_lbs):
                illustration = projection.project_complete_pose(
                    asset, render_sk, cam, complete_pose(t, render_sk)
                )
            projection_seconds = time.perf_counter() - start - spent[0]
            if route == "C":
                diag = dict(illustration.art.diagnostics)
                diag["fidelity"] = {
                    **diag["fidelity"],
                    "hand_landmarks_changed": True,
                    "palm_roots": "authored-parent-FK-offsets",
                    "finger_width": "fixed-canonical-shape-no-pose-scaling",
                    "cuff_policy": "authored-palm-edge-following",
                }
                diag["phase1"] = {
                    "route": "C",
                    "solver": "single-hand-fk-soft-observations-v1.1",
                    "solve_status": info["solve_status"],
                    "full_pose_file": "../../C-solutions.json",
                    "raw_observations_file": "../../observations",
                    "contact": "diagnosed-not-enforced",
                    "publication_ready": False,
                }
                illustration = replace(
                    illustration, art=replace(illustration.art, diagnostics=diag)
                )
            error = None
            if route != "A_full" and (dest / "A_full/pose.npz").exists():
                ref = np.load(dest / "A_full/pose.npz")
                error = [
                    np.linalg.norm(ref[s + "_vertices"] - m.vertices, axis=1)
                    for s, m in zip(("left", "right"), illustration.meshes, strict=True)
                ]
            result = images(illustration, sk, cam, target, route, error)
            result["timing_s"]["mesh_deformation_for_render"] = spent[0]
            result["timing_s"]["projection_visibility_structure"] = projection_seconds
            result["clipped"] = illustration.art.clipped
            info["visuals"] = {
                "source": "Phase1-strict-export",
                "path": str(target.relative_to(ROOT)),
                **result,
            }
            write(target / "visual-result.json", info["visuals"])
        write(dest / "render-manifest.json", record)
    verify_lock()


if __name__ == "__main__":
    main()
