"""Freeze and replay locally observed two-hand cases; never uploads photographs.

Run with the Demo Python. Manifests and outputs belong under ignored output/.
These are development regressions, not labelled 3D ground truth or held-out data.
"""

import argparse
import shutil
import subprocess
from pathlib import Path

import numpy as np

from .common import ROOT, read, sha, write
from .mano_bridge import resources


def collect(source, manifest):
    cases = {}
    for folder in sorted(source.glob("preview-*"), key=lambda p: p.stat().st_mtime):
        try:
            request = read(folder / "native-request.json")
            if request.get("prior"):
                continue
            documents = [read(folder / "targets" / (s + "_hand.json")) for s in ("left", "right")]
            if any(d.get("data_status") != "detected" for d in documents):
                continue
            # Keep failures as cases too; do not select by downstream success.
            digest = sha(folder / "photo.png")
            if digest in cases:
                continue
            cases[digest] = {
                "id": digest[:12], "source": str(folder.resolve()),
                "photo_sha256": digest, "request_sha256": sha(folder / "native-request.json"),
                "body_status": read(folder / "targets/body.json").get("data_status"),
                "split": "development-regression", "ground_truth_3d": False,
            }
        except (OSError, KeyError, ValueError):
            continue
    write(manifest, {"schema": "two-hand-regression-v1", "cases": list(cases.values())})
    print(f"Frozen {len(cases)} unique two-hand cases: {manifest}", flush=True)


def evaluate(manifest, output):
    output.mkdir(parents=True, exist_ok=False)
    c = resources()
    results = []
    implementation = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / "scripts/demo_d01").glob("*.py")}
    for case in read(manifest)["cases"]:
        source = Path(case["source"])
        row = {"id": case["id"], "status": "failed"}
        results.append(row)
        try:
            for name, key in (("photo.png", "photo_sha256"), ("native-request.json", "request_sha256")):
                if sha(source / name) != case[key]:
                    raise ValueError("Frozen source changed")
            dest = output / case["id"]
            dest.mkdir()
            request = read(source / "native-request.json")
            request["resources"] = c
            write(dest / "native-request.json", request)
            shutil.copyfile(source / "photo.png", dest / "photo.png")

            def run(folder):
                with (folder / "native.log").open("wb") as log:
                    subprocess.run([c["native_python"], "-m", "scripts.demo_d01.mano_native", str(folder.resolve())],
                                   cwd=ROOT, stdout=log, stderr=log, timeout=600, check=True,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

            run(dest)
            state = read(dest / "native-state.json")
            if state["rejection_reasons"]:
                raise ValueError("; ".join(state["rejection_reasons"]))
            row["hands"] = {h["side"]: {
                "xy_rms_before_m": h["metrics"]["initial_xy_rms_before_m"],
                "xy_rms_after_m": float(np.sqrt(np.mean(np.sum((
                    np.asarray(h["scene_points"])[:, :2] - np.asarray(request["targets"][h["side"]])[:, :2]
                )**2, axis=1)))),
                "numerical_converged": h["solve"]["numerical_converged"],
            } for h in state["hands"]}
            target_points = {s: np.asarray(p) for s, p in request["targets"].items()}
            fitted_points = {h["side"]: np.asarray(h["scene_points"]) for h in state["hands"]}
            tips = np.array([4, 8, 12, 16, 20])
            delta = target_points["left"][tips, None] - target_points["right"][None, tips]
            pair = np.unravel_index(np.linalg.norm(delta[:, :, :2], axis=2).argmin(), (5, 5))
            a, b = int(tips[pair[0]]), int(tips[pair[1]])
            row["closest_projected_tips"] = {
                "pair": [a, b],
                "target_xy_distance_m": float(np.linalg.norm(delta[pair][:2])),
                "fitted_xy_distance_m": float(np.linalg.norm((fitted_points["left"][a] - fitted_points["right"][b])[:2])),
                "surface_contact_ground_truth": False,
            }
            for values in row["hands"].values():
                if values["xy_rms_after_m"] > values["xy_rms_before_m"] + 1e-8:
                    raise ValueError("Image-plane fit regressed")
            replay = dest / "replay"
            replay.mkdir()
            request.update(prior=str(dest.resolve()), targets={h["side"]: h["scene_points"] for h in state["hands"]})
            write(replay / "native-request.json", request)
            shutil.copyfile(dest / "photo.png", replay / "photo.png")
            run(replay)
            with np.load(dest / "meshes.npz") as a, np.load(replay / "meshes.npz") as b:
                drift = max(float(np.max(abs(a[k] - b[k]))) for k in a.files if k.startswith(("points_", "vertices_")))
            row["replay_max_drift_m"] = drift
            if drift > 1e-9:
                raise ValueError("No-op replay drifted")
            row["status"] = "passed"
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            row["error"] = str(exc)
        write(output / "report.json", {"implementation_sha256": implementation, "cases": results})
        print(f"{case['id']}: {row['status']}", flush=True)
    return all(r["status"] == "passed" for r in results) and bool(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--collect", type=Path)
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    if args.collect:
        collect(args.collect, args.manifest)
    if args.run:
        raise SystemExit(0 if evaluate(args.manifest, args.run) else 1)
