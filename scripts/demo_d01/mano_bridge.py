"""Bridge native inference/solve workers to the Qt renderer; no network access."""

import os
import shutil
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from .common import ROOT, config, read, sha, write


def resources():
    c = config()
    values = {k: c.get(k) for k in ("native_python", "hamer_root", "mano_models")}
    for key, path in values.items():
        if not path or not Path(path).exists():
            raise ValueError("Configure local " + key + " for photo hand editing")
    values.update(
        device=c.get("hamer_device", "cuda"),
        detector=str(Path(c["resource_root"]) / "models/hand_landmarker.task"),
        cache_root=str(Path(c["output_root"]) / "hamer-cache"),
        historical_ah_runs=c.get("historical_ah_runs", []),
        mano_sha256=c.get(
            "mano_sha256", "45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767"
        ),
    )
    for path in (
        Path(values["mano_models"]) / "MANO_RIGHT.pkl",
        Path(values["hamer_root"]) / "_DATA/hamer_ckpts/checkpoints/hamer.ckpt",
        Path(values["detector"]),
    ):
        if not path.is_file():
            raise ValueError("Required local model file missing: " + str(path))
    return values


def collision_report(data):
    from scripts.mano_m01a.diagnostics import proper_crossings, self_hits

    names = np.array(
        [
            "palm",
            "index",
            "index",
            "index",
            "middle",
            "middle",
            "middle",
            "pinky",
            "pinky",
            "pinky",
            "ring",
            "ring",
            "ring",
            "thumb",
            "thumb",
            "thumb",
        ]
    )
    report = {}
    start = time.perf_counter()
    for i in range(sum(k.startswith("vertices_") for k in data)):
        v, f = data[f"raw_vertices_{i}"], data[f"faces_{i}"]
        labels = names[data[f"weights_{i}"].argmax(1)]
        face_labels = [
            sorted(set(labels[ids]), key=lambda n: (-list(labels[ids]).count(n), n))[0] for ids in f
        ]
        strict = []
        cross = []
        for a, b in self_hits(v, f):
            if proper_crossings(v[f[a]], v[f[b]]):
                strict.append([a, b])
                if face_labels[a] != face_labels[b]:
                    cross.append([a, b])
        report[str(i)] = {
            "strict_pairs": strict,
            "cross_region_pairs": cross,
            "strict_count": len(strict),
            "cross_region_count": len(cross),
        }
    interhand_pairs = []
    count = sum(k.startswith("vertices_") for k in data)
    for i in range(count):
        for j in range(i + 1, count):
            va, vb = data[f"vertices_{i}"], data[f"vertices_{j}"]
            fa, fb = data[f"faces_{i}"], data[f"faces_{j}"]
            vertices = np.concatenate([va, vb])
            faces = np.concatenate([fa, fb + len(va)])
            for a, b in self_hits(vertices, faces):
                if a < len(fa) <= b and proper_crossings(vertices[faces[a]], vertices[faces[b]]):
                    interhand_pairs.append([i, int(a), j, int(b - len(fa))])
    return {
        "hands": report,
        "interhand": {"strict_count": len(interhand_pairs), "pairs": interhand_pairs},
        "seconds": time.perf_counter() - start,
        "method": "M01-A VTK nonadjacent triangles with independent strict edge/face verification",
        "limits": (
            "Dominant-weight regions approximate; open wrist, coplanar, grazing, containment "
            "and adjacent folds can be missed. Counts are not penetration depth or visual "
            "acceptance. Interhand surfaces are checked in the shared scene frame."
        ),
    }


def preview(dest, job, skeleton, *, progress=lambda value: None):
    c = resources()
    prior = job.get("mano_previous")
    if prior and sha(Path(prior) / "native-state.json") != job["mano_previous_sha256"]:
        raise ValueError("Previous full pose changed")
    targets = {
        s: [[p.x, p.y, p.z] for p in getattr(skeleton, s + "_hand").landmarks]
        for s in ("left", "right")
    }
    from copy import deepcopy

    editor_targets = deepcopy(targets)
    from .target_fit import FIT_CONTRACT

    migrated = False
    if prior and read(Path(prior) / "native-state.json").get("fit_contract") != FIT_CONTRACT:
        write(dest / "fit-migration.json", {"from": str(prior), "to": FIT_CONTRACT,
                                          "reason": "rebuild from current frozen editor XYZ"})
        prior = None
        migrated = True
    if prior:
        from .initial_edits import edited_import_targets

        previous = read(Path(prior) / "native-state.json")
        # The editor remains authoritative. Only its deliberate changes are
        # transferred onto the separate fitted pose; fitting residuals are not edits.
        baseline = previous.get("editor_targets")
        if baseline is None:
            # Older preview jobs kept the input documents, but not the snapshot
            # inside native-state. Never guess it from fitted joint positions.
            from cv_experiment.schema3 import load_sign_skeleton

            old = load_sign_skeleton(Path(prior) / "targets")
            baseline = {
                side: [[p.x, p.y, p.z] for p in getattr(old, side + "_hand").landmarks]
                for side in ("left", "right")
            }
        targets, intent = edited_import_targets(baseline, targets, previous)
        write(dest / "editor-edit-intent.json", intent)
    if not prior and not migrated and (dest / "original-targets").is_dir():
        from cv_experiment.schema3 import load_sign_skeleton

        from .initial_edits import edited_import_targets

        original = load_sign_skeleton(dest / "original-targets")
        before = {
            side: [[p.x, p.y, p.z] for p in getattr(original, side + "_hand").landmarks]
            for side in ("left", "right")
        }
        if any(not np.allclose(targets[s], before[s], atol=1e-9, rtol=0) for s in targets):
            # Build a full-pose seed privately, then reuse the normal constrained edit path.
            # The seed is never displayed as the user's edited result.
            seed = dest / "initial-pose"
            seed.mkdir()
            shutil.copyfile(dest / "photo.png", seed / "photo.png")
            write(seed / "job.json", {**job, "purpose": "private pre-edit full-pose seed"})
            initial = preview(seed, job, original, progress=progress)
            if initial["status"] != "complete":
                return initial
            seed_state = read(seed / "native-state.json")
            targets, intent = edited_import_targets(before, targets, seed_state)
            write(dest / "initial-edit-intent.json", intent)
            prior = str(seed)
    write(dest / "native-request.json", {
        "resources": c, "prior": prior, "targets": targets,
        "editor_targets": editor_targets,
    })
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    progress({"phase": "mano"})
    with (dest / "native.log").open("wb") as log:
        proc = subprocess.run(
            [c["native_python"], "-m", "scripts.demo_d01.mano_native", str(dest)],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=log,
            timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    if proc.returncode or not (dest / "native-state.json").is_file():
        error = (
            read(dest / "native-failure.json") if (dest / "native-failure.json").is_file() else {}
        )
        raise ValueError(error.get("message", "Local HaMeR/MANO worker failed; see native.log"))
    state = read(dest / "native-state.json")
    with np.load(dest / "meshes.npz", allow_pickle=False) as a:
        data = {k: a[k] for k in a.files}
    progress({"phase": "validating"})
    collision = collision_report(data)
    if (sum(v["strict_count"] for v in collision["hands"].values())
            and (not prior
                 or not read(Path(prior) / "native-state.json").get("collision_refinement_review")
                 or any(h["solve"]["mode"].startswith("constraint") for h in state["hands"]))):
        from .collision_acceptance import contact_layout_preserved, select_repairs

        repair = dest / "collision-refinement"
        repair.mkdir(exist_ok=True)
        for name in ("native-state.json", "meshes.npz", "native-request.json"):
            shutil.copyfile(dest / name, repair / name)
        write(repair / "native-request.json", {**read(repair / "native-request.json"), "refine_collisions": True})
        before_counts = {k: v["cross_region_count"] for k, v in collision["hands"].items()}
        accepted = []
        try:
            progress({"phase": "collision_refining"})
            with (repair / "native.log").open("wb") as log:
                completed = subprocess.run(
                    [c["native_python"], "-m", "scripts.demo_d01.mano_native", str(repair)],
                    cwd=ROOT, env=env, stdout=log, stderr=log, timeout=180,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            if completed.returncode == 0:
                candidate = read(repair / "native-state.json")
                with np.load(repair / "meshes.npz", allow_pickle=False) as arrays:
                    candidate_data = {k: arrays[k] for k in arrays.files}
                candidate_collision = collision_report(candidate_data)
                write(repair / "collision.json", candidate_collision)
                saved_state, saved_data = deepcopy(state), dict(data)
                accepted = select_repairs(state, data, collision, candidate, candidate_data, candidate_collision)
                selected_collision = collision_report(data)
                if (selected_collision["interhand"]["strict_count"] > collision["interhand"]["strict_count"]
                        or not contact_layout_preserved(saved_state, state)):
                    state, data, accepted = saved_state, saved_data, []
                for i in accepted:
                    side = state["hands"][i]["side"]
                    shutil.copyfile(repair / (side + "-complete.npz"), dest / (side + "-complete.npz"))
                state["collision_refinement_protocol"] = candidate["collision_refinement_protocol"]
        except (OSError, ValueError, subprocess.TimeoutExpired):
            # Failed repairs remain separate candidates; the source pose is retained.
            pass
        np.savez_compressed(dest / "meshes.npz", **data)
        progress({"phase": "validating"})
        collision = collision_report(data)
        state["collision_refinement_review"] = {
            "before_counts": before_counts, "accepted_hand_indices": accepted,
            "after_counts": {k: v["cross_region_count"] for k, v in collision["hands"].items()},
        }
    write(dest / "collision.json", collision)
    reasons = state["rejection_reasons"][:]
    if prior:
        old = read(Path(prior) / "collision.json")
        for i, h in enumerate(state["hands"]):
            if h["solve"]["mode"].startswith("constraint"):
                if (
                    collision["hands"][str(i)]["cross_region_count"]
                    > old["hands"][str(i)]["cross_region_count"]
                ):
                    reasons.append(
                        h["side"] + ": new/increased nonadjacent cross-region intersections"
                    )
    state["rejection_reasons"] = reasons
    write(dest / "native-state.json", state)
    if reasons:
        return {
            "status": "adjustment_rejected",
            "message": "; ".join(reasons),
            "candidate_pose": "native-state.json",
            "diagnostics_available": True,
        }
    pose = {
        "schema": "demo-mano-edit-v1",
        "asset_version": state["asset_version"],
        "asset_sha256": state["asset_sha256"],
        "complete_poses": state["hands"],
        "initialization": state["initialization"],
        "interhand_depth": state["interhand_depth"],
        "publication_ready": False,
        "details": "no FPS/Hands Rigged topology anchors used",
    }
    write(dest / "pose.json", pose)
    return {
        "status": "complete",
        "mesh": "meshes.npz",
        "pose": "pose.json",
        "backend": "hamer_mano",
        "scales": None,
        "asset_manifest_sha256": state["asset_sha256"],
        "asset_version": state["asset_version"],
        "diagnostics": {
            h["side"]: {
                "max_target_error_m": h["metrics"].get(
                    "target_max_m", h["metrics"].get("edit_max_m", 0.0)
                ),
                "cross_region_intersections": collision["hands"][str(i)]["cross_region_count"],
                "self_intersections": collision["hands"][str(i)]["strict_count"],
            }
            for i, h in enumerate(state["hands"])
        },
        "geometry_review_required": True,
        "geometry_accepted": not (
            any(v["strict_count"] for v in collision["hands"].values())
            or collision["interhand"]["strict_count"]
        ),
        "interhand_intersections": collision["interhand"]["strict_count"],
        "complete_state_sha256": sha(dest / "native-state.json"),
    }


def synchronized_skeleton(skeleton, state):
    from cv_experiment.schema3 import Vec3

    body = skeleton.body
    changes = {}
    for h in state["hands"]:
        side = h["side"]
        pts = tuple(Vec3(*p) for p in h["scene_points"])
        changes[side + "_hand"] = replace(getattr(skeleton, side + "_hand"), landmarks=pts)
        body = replace(body, **{side + "_wrist": pts[0]})
    return replace(skeleton, body=body, **changes)
