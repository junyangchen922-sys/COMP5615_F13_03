"""Prepare MANO motion packages; retain Kaiyi's frozen AI-key contracts."""

import shutil
from copy import deepcopy
from pathlib import Path

import numpy as np
from PIL import Image

from ..common import fingerprint, freeze_photo, read, sha, write
from . import SCHEMA
from .config import Settings, load_package, local_file, save_package
from .geometry import camera_checked
from .motion import ManoScene, bake_session


def model_identity(scene):
    return {
        "mano_sha256": scene.motion["model_sha256"],
        "sides": scene.motion["sides"],
        "topology": [fingerprint(h.hand.mesh.faces.tolist()) for h in scene.hands],
    }


def sampled_states(scene):
    return [f["time_s"] for f in scene.motion["frames"]], list(range(len(scene.motion["frames"])))


def check_motion(scene, states, hands, output, *, diagnostic=False, progress=lambda value: None):
    from ..mano_bridge import collision_report

    old, checks, cache = scene.snapshot(), [], {}
    try:
        for number, index in enumerate(states, 1):
            progress({"phase": "validating", "frame": number, "total": len(states)})
            scene.rollback(index)
            identity = fingerprint(scene.to_dict())
            if identity not in cache:
                issues = []
                for h in hands:
                    triangles = scene.vertices(h)[scene.hands[h].hand.mesh.faces]
                    areas = np.linalg.norm(
                        np.cross(
                            triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
                        ),
                        axis=1,
                    )
                    if np.any(areas < 1e-12):
                        issues.append("collapsed MANO surface")
                report = collision_report(scene.arrays)
                if (
                    any(h["strict_count"] for h in report["hands"].values())
                    or report["interhand"]["strict_count"]
                ):
                    issues.append("sampled MANO surface intersection")
                cache[identity] = issues
            checks.append({"frame": index, "issues": cache[identity]})
    finally:
        scene.rollback(old)
    write(
        output,
        {
            "frames": checks,
            "diagnostic": diagnostic,
            "publication_ready": False,
            "method": "existing MANO triangle diagnostics at every output sample",
        },
    )
    if any("collapsed MANO surface" in c["issues"] for c in checks):
        raise ValueError("MANO contains a collapsed surface")
    if len(states) > 1 and len(cache) < 2 and not diagnostic:
        raise ValueError("No pose or placement change; choose static mode or correct the keys")
    if any(c["issues"] for c in checks) and not diagnostic:
        raise ValueError("MANO motion has surface issues; correct the keys before export")
    return checks


def reference_identity(data, key):
    return fingerprint(
        {
            "motion": data["files"]["motion.json"],
            "camera": data["camera"],
            "key": key["frame"],
            "references": key["references"],
        }
    )


def prepare_package(output, session, camera, *, settings=None, reuse_package=None,
                    progress=lambda value: None):
    from fingerspelling_asset_generator.mesh_deform import DeformedHandMesh

    from ..rendering import render

    settings = settings or Settings()
    previous = load_package(reuse_package) if reuse_package else None
    source = read(Path(session) / "session.json")
    if source["mode"] != settings.mode or len(source["keys"]) != settings.key_count:
        raise ValueError("Mode and saved key count must match the selected video session")
    camera_checked(camera)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    bake = output / "bake"
    # Inserting earlier keys must not rescale unchanged drawings on later upgrades.
    calibration_time = source["keys"][0]["time_s"]
    if previous and previous["source_video_sha256"] == source["video"]["sha256"]:
        inherited = read(local_file(reuse_package, "motion.json")).get(
            "calibration_source_time_s", previous["keys"][0]["source_time_s"]
        )
        old_anchor = next((k for k in previous["keys"] if k["source_time_s"] == inherited), None)
        new_anchor = next((k for k in source["keys"] if k["time_s"] == inherited), None)
        if old_anchor and new_anchor and sha(local_file(
            session, new_anchor["directory"] + "/native-state.json"
        )) == previous["files"][old_anchor["directory"] + "/native-state.json"]:
            calibration_time = inherited
    progress({"phase": "model_animation"})
    motion = bake_session(session, bake, settings.fps, calibration_time_s=calibration_time)
    shutil.copyfile(bake / "motion.json", output / "motion.json")
    shutil.copytree(bake / "geometry", output / "geometry")
    write(output / "camera.json", camera)
    write(output / "timeline.json", {
        "duration_s": source["video"]["duration_s"],
        "frame_times_s": source["video"]["frame_times"],
        "key_times_s": [k["time_s"] for k in source["keys"]],
        "source_video_sha256": source["video"]["sha256"],
        "origin_s": 0.0,
    })
    scene = ManoScene(output)
    times, states = sampled_states(scene)
    hands = list(range(len(scene.hands)))
    progress({"phase": "validating"})
    checks = check_motion(
        scene, states, hands, output / "surface-checks.json", diagnostic=settings.diagnostic,
        progress=progress,
    )
    keys = []
    for selected, source_key in zip(motion["key_frames"], source["keys"], strict=True):
        scene.rollback(selected)
        folder = output / "keys" / f"key-{selected:04d}"
        progress({"phase": "references", "key_number": len(keys) + 1,
                  "target_keys": len(source["keys"]), "source_time_s": source_key["time_s"]})
        folder.mkdir(parents=True)
        meshes = [
            DeformedHandMesh(scene.vertices(i), h.hand.mesh.faces)
            for i, h in enumerate(scene.hands)
        ]
        render(meshes, camera, folder, {"time_s": times[selected], "publication_ready": False})
        freeze_photo(local_file(session, source_key["directory"] + "/photo.png"), folder)
        # Preserve the full selected poses, not just the 21 skeleton observations.
        shutil.copyfile(
            local_file(session, source_key["directory"] + "/native-state.json"),
            folder / "native-state.json",
        )
        source_folder = Path(session) / source_key["directory"]
        for name in ("targets", "original-targets"):
            if (source_folder / name).is_dir():
                shutil.copytree(source_folder / name, folder / name)
        for name in ("meshes.npz", "collision.json", "status.json", "solver-protocol.json"):
            if (source_folder / name).is_file():
                shutil.copyfile(source_folder / name, folder / name)
        names = ["photo.png", "shaded.png", "structure.png"]
        keys.append(
            {
                "frame": selected,
                "time_s": times[selected],
                "source_time_s": source_key["time_s"],
                "directory": folder.relative_to(output).as_posix(),
                "first_reference_role": (
                    "selected original video frame; structure specifies the current pose"
                ),
                "references": {n: sha(folder / n) for n in names},
            }
        )
    # Bake logs remain diagnostics, not portable runtime dependencies.
    files = {
        p.relative_to(output).as_posix(): sha(p)
        for p in output.rglob("*")
        if p.is_file() and "bake" not in p.relative_to(output).parts
    }
    data = {
        "schema": SCHEMA,
        "source_session": str(Path(session).resolve()),
        "publication_ready": False,
        "camera": camera,
        "settings": settings.to_dict(),
        "visible_hands": hands,
        "keys": keys,
        "models": model_identity(scene),
        "files": files,
        "frame_count": len(states),
        "source_video_sha256": source["video"]["sha256"],
        "encoded_duration_s": len(states) / settings.fps,
        "surface_issue_frames": sum(bool(c["issues"]) for c in checks),
    }
    save_package(output, data)
    reused = 0
    if previous and all(previous[name] == data[name] for name in (
        "source_video_sha256", "models", "camera"
    )) and previous["settings"]["mode"] == settings.mode:
        old_keys = {key["source_time_s"]: key for key in previous["keys"]}
        for key in keys:
            old = old_keys.get(key["source_time_s"])
            if not old or not old.get("ai") or old["references"] != key["references"]:
                continue
            old_state = previous["files"][old["directory"] + "/native-state.json"]
            if old_state != data["files"][key["directory"] + "/native-state.json"]:
                continue
            attach_image(
                output, key["frame"], local_file(reuse_package, old["ai"]),
                provenance={**old.get("ai_provenance", {}), "reused_from": {
                    "package": str(Path(reuse_package).resolve()),
                    "source_time_s": old["source_time_s"],
                    "ai_sha256": old["ai_sha256"],
                }},
            )
            reused += 1
    data = load_package(output)
    data["reused_ai_keys"] = reused
    save_package(output, data)
    return data


def attach_image(
    package, key_frame, image, *, expected_identity=None, provenance=None, aligned_interiors=False
):
    package = Path(package)
    data = load_package(package)
    key = next((k for k in data["keys"] if k["frame"] == key_frame), None)
    if key is None or key.get("ai"):
        raise ValueError("Choose a key without an attached AI PNG")
    if expected_identity and expected_identity != reference_identity(data, key):
        raise ValueError("Key references changed while generation was running")
    with Image.open(image) as im:
        if im.format != "PNG" or im.width != im.height or not 128 <= im.width <= 4096:
            raise ValueError("Import a square PNG between 128 and 4096 pixels")
        rgba = im.convert("RGBA")
        clean = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")
    relative = key["directory"] + "/ai.png"
    target = package / relative
    with target.open("xb") as stream:
        clean.save(stream, format="PNG")
    key.update(
        ai=relative,
        ai_sha256=sha(target),
        ai_provenance=deepcopy(
            provenance
            or {
                "kind": "imported_png",
                "source_sha256": sha(Path(image)),
                "pose_relation": "requires review",
            }
        ),
        alignment="model_interiors" if aligned_interiors else "automatic",
    )
    save_package(package, data)
    return key


def freeze_package(source, target):
    source, target = Path(source), Path(target)
    data = load_package(source, require_ai=True)
    target.mkdir(parents=True, exist_ok=False)
    for name in set(data["files"]) | {k["ai"] for k in data["keys"]}:
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local_file(source, name), destination)
    save_package(target, data)
    return data
