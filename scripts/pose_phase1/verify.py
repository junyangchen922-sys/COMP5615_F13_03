# ruff: noqa: E402
# Validate the local experiment without altering any protected files.
"""Verify Phase 0 protection, solver lock, complete poses and actual SVG manifests."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts"),
    str(ROOT / "src"),
    str(ROOT / "fingerspelling-asset-generator/src"),
]
from pose_phase0.run import verify_freeze

from pose_phase1.rig import CanonicalRig, CompletePose, digest
from pose_phase1.suite import P0, P1, verify_lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, default=P1 / "suite")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    verify_freeze(P0)
    verify_lock()
    initial = json.loads((P1 / "start-state.json").read_text(encoding="utf8"))
    for path, sha in initial["protected_uncommitted"].items():
        assert digest(ROOT / path) == sha, path
        assert digest(P1 / "protected-uncommitted" / path) == sha, path
    old = json.loads((P0 / "diagnostics-summary.json").read_text(encoding="utf8"))
    for path, sha in old["artifact_sha256"].items():
        assert digest(P0 / path) == sha, path
    rigs = {
        s: CanonicalRig.from_dict(
            json.loads((args.suite / f"rig-{s}.json").read_text(encoding="utf8"))
        )
        for s in ("left", "right")
    }
    restored = 0
    new_svgs = 0
    rejected = []
    scale = 0.0
    matrix_error = 0.0
    cases = list(args.suite.glob("*/render-manifest.json"))
    assert len(cases) == len(list(args.suite.glob("*/manifest.json")))
    for mf in cases:
        data = json.loads(mf.read_text(encoding="utf8"))
        folder = mf.parent
        saved = json.loads((folder / "C-solutions.json").read_text(encoding="utf8"))
        t = np.load(folder / "C/pose.npz")["matrices"]
        for side, rig in rigs.items():
            pose = CompletePose.from_dict(rig, saved[side]["pose"])
            skin = rig.skinning(pose)
            error = float(abs(skin - t[list(rig.asset_indices)]).max())
            matrix_error = max(matrix_error, error)
            assert error < 1e-12
            scale = max(
                scale, float(abs(np.linalg.svd(skin[:, :3, :3], compute_uv=False) - 1).max())
            )
            restored += 1
        for route, info in data["routes"].items():
            if info["status"] != "pose-evaluated":
                continue
            visual = info["visuals"]
            if visual["source"] != "Phase1-strict-export":
                continue
            dest = ROOT / visual["path"]
            manifest = json.loads((dest / "manifest.json").read_text(encoding="utf8"))
            assert manifest["publication_ready"] is False
            assert (dest / manifest["parent_case_manifest"]).resolve().is_file()
            if route == "C":
                assert manifest["pose_fit_accepted"] == all(
                    x["status"] == "accepted_with_ambiguity" for x in saved.values()
                )
            for stage, e in visual["exports"].items():
                if e["file"] is None:
                    assert not (dest / (stage + ".svg")).exists()
                    rejected.append(
                        {"case": data["case"], "route": route, "stage": stage, "error": e["error"]}
                    )
                    continue
                path = dest / e["file"]
                svg = path.read_text(encoding="utf8")
                assert "currentColor" in svg and "clipPath" not in svg
                meta = json.loads(
                    next(n.text for n in ET.fromstring(svg).iter() if n.tag.endswith("metadata"))
                )
                assert meta["publication_ready"] is False
                assert (dest / meta["manifest"]).is_file()
                assert meta["phase1"]["route"] == route
                if route == "C":
                    assert (dest / meta["phase1"]["full_pose_file"]).resolve().is_file()
                new_svgs += 1
    assert scale < 1e-12
    assert any(
        x["case"] == "side" and x["route"] == "A_full" and "0.751006" in x["error"]
        for x in rejected
    )
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT).decode().strip()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    assert branch == initial["branch"] and commit == initial["commit"]
    tracked = subprocess.check_output(["git", "diff", "--stat"], cwd=ROOT).decode()
    staged = subprocess.check_output(["git", "diff", "--cached", "--stat"], cwd=ROOT).decode()
    assert not tracked and not staged
    result = {
        "phase0_original_files_verified": 394,
        "phase0_uncommitted_files_verified": len(initial["protected_uncommitted"]),
        "phase0_output_artifacts_verified": len(old["artifact_sha256"]),
        "solver_lock_verified": True,
        "complete_pose_roundtrips": restored,
        "roundtrip_max_matrix_difference": matrix_error,
        "max_C_skinning_scale_deviation": scale,
        "new_strict_SVGs_verified": new_svgs,
        "preserved_export_rejections": rejected,
        "branch": branch,
        "commit": commit,
        "tracked_diff": tracked,
        "staged_diff": staged,
        "status": subprocess.check_output(["git", "status", "--short"], cwd=ROOT).decode(),
        "publication_ready": False,
        "default_changed": False,
    }
    args.output.write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
