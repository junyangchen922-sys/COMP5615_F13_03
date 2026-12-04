"""Immutable per-key editing snapshots; browsing and saving never request AI."""

import shutil
import time
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from ..common import fingerprint, freeze_photo, read, sha, write
from .config import Settings, load_package, local_file, save_package
from .motion import validate_state
from .versions import input_identity

POSE_FILES = (
    "native-state.json",
    "meshes.npz",
    "photo.png",
    "job.json",
    "status.json",
    "collision.json",
    "pose.json",
    "solver-protocol.json",
)


def copy_pose(source, target):
    target.mkdir(parents=True, exist_ok=False)
    for name in POSE_FILES:
        if (source / name).is_file():
            shutil.copyfile(source / name, target / name)
    for name in ("targets", "original-targets"):
        if (source / name).is_dir():
            shutil.copytree(source / name, target / name)


def key_data(package, frame):
    data = load_package(package)
    key = next((k for k in data["keys"] if k["frame"] == frame), None)
    if key is None:
        raise ValueError("The selected key no longer belongs to this package")
    state = read(local_file(package, key["directory"] + "/native-state.json"))
    sides = validate_state(state)
    if state["asset_sha256"] != data["models"]["mano_sha256"] or sides != data["models"]["sides"]:
        raise ValueError("Saved key belongs to a different MANO model or hand identity")
    return data, key, state


def targets(package, key, state):
    from cv_experiment.schema3 import (
        DataStatus,
        Vec3,
        default_sign_skeleton,
        load_sign_skeleton,
    )

    folder = Path(package) / key["directory"] / "targets"
    if folder.is_dir():
        return load_sign_skeleton(folder), "Saved skeleton targets"
    # Legacy packages retain the authoritative hand targets but not the body snapshot.
    # Never substitute the fitted MANO joints for these targets or rerun detection.
    points = state.get("editor_targets")
    if not points:
        raise ValueError("No saved skeleton targets; open the original editing session")
    skeleton = default_sign_skeleton("unspecified", "video")
    sides = {h["side"] for h in state["hands"]}
    body, changes = skeleton.body, {}
    for side in ("left", "right"):
        hand = getattr(skeleton, side + "_hand")
        if side in points:
            hand = replace(
                hand,
                landmarks=tuple(Vec3(*p) for p in points[side]),
                data_status=DataStatus.DETECTED if side in sides else DataStatus.DEFAULT,
            )
        changes[side + "_hand"] = hand
        body = replace(body, **{side + "_wrist": hand.landmarks[0]})
    return replace(skeleton, body=body, **changes), "Recovered hand targets; body is fallback"


def write_targets(folder, skeleton):
    from cv_experiment.schema3 import documents_from_skeleton

    docs = documents_from_skeleton(skeleton)
    for name in ("body", "left_hand", "right_hand"):
        write(folder / (name + ".json"), getattr(docs, name))


def load_revision(path, package=None, frame=None):
    path = Path(path)
    record = read(path / "revision.json")
    if record.get("schema") != "video-key-revision/1":
        raise ValueError("Unsupported key editing revision")
    parent = Path(record["package"])
    data, key, _ = key_data(parent, record["frame"])
    if record["parent_identity"] != input_identity(data):
        raise ValueError("The original package changed after this revision was saved")
    if package and (Path(package).resolve() != parent.resolve() or frame != key["frame"]):
        raise ValueError("This revision belongs to another key")
    for name, digest in record["files"].items():
        if sha(local_file(path, name)) != digest:
            raise ValueError("Saved key revision changed")
    return record


def revisions(root, package, frame):
    found = []
    for path in sorted((Path(root) / "key-revisions").glob("*/revision.json")):
        try:
            record = read(path)
            if (
                Path(record["package"]).resolve() == Path(package).resolve()
                and record["frame"] == frame
            ):
                found.append(path.parent)
        except (OSError, ValueError, KeyError):
            continue
    return sorted(found, key=lambda p: read(p / "revision.json")["created_at_ns"])


def workspace(root, package, frame, revision=None):
    import numpy as np

    from ..mano_bridge import collision_report

    data, key, state = key_data(package, frame)
    folder = Path(root) / "key-edits" / ("edit-" + uuid4().hex[:12])
    if revision:
        load_revision(revision, package, frame)
        copy_pose(Path(revision) / "pose", folder)
        skeleton, origin = targets(
            folder.parent, {"directory": folder.name}, read(folder / "native-state.json")
        )
        return folder, skeleton, origin
    folder.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(
        local_file(package, key["directory"] + "/native-state.json"), folder / "native-state.json"
    )
    freeze_photo(local_file(package, key["directory"] + "/photo.png"), folder)
    mesh = Path(package) / key["directory"] / "meshes.npz"
    if not mesh.is_file():
        motion = read(local_file(package, "motion.json"))
        mesh = local_file(package, motion["frames"][frame]["file"])
    shutil.copyfile(mesh, folder / "meshes.npz")
    skeleton, origin = targets(package, key, state)
    write_targets(folder / "targets", skeleton)
    originals = Path(package) / key["directory"] / "original-targets"
    if originals.is_dir():
        shutil.copytree(originals, folder / "original-targets")
    with np.load(mesh, allow_pickle=False) as arrays:
        collision = collision_report({k: arrays[k].copy() for k in arrays.files})
    write(folder / "collision.json", collision)
    accepted = not state.get("rejection_reasons") and not (
        any(h["strict_count"] for h in collision["hands"].values())
        or collision["interhand"]["strict_count"]
    )
    write(
        folder / "status.json",
        {
            "status": "complete",
            "geometry_accepted": accepted,
            "backend": "hamer_mano",
            "scales": None,
        },
    )
    return folder, skeleton, origin


def save_revision(root, package, frame, preview, skeleton, *, parent_revision=None):
    from dataclasses import asdict

    data, key, _ = key_data(package, frame)
    preview = Path(preview)
    if sha(preview / "photo.png") != key["references"]["photo.png"]:
        raise ValueError("The displayed MANO belongs to another video photograph")
    state = read(preview / "native-state.json")
    if (
        validate_state(state) != data["models"]["sides"]
        or state["asset_sha256"] != data["models"]["mano_sha256"]
    ):
        raise ValueError("Updated preview belongs to a different MANO model")
    status = read(preview / "status.json")
    if status["status"] != "complete":
        raise ValueError("Update the MANO preview before saving")
    expected = fingerprint({"skeleton": asdict(skeleton), "photo": sha(preview / "photo.png")})
    if read(preview / "job.json").get("input_id") != expected:
        raise ValueError("The skeleton changed; update MANO before saving this version")
    path = Path(root) / "key-revisions" / ("revision-" + uuid4().hex)
    copy_pose(preview, path / "pose")
    write_targets(path / "pose/targets", skeleton)
    record = {
        "schema": "video-key-revision/1",
        "created_at_ns": time.time_ns(),
        "package": str(Path(package).resolve()),
        "parent_identity": input_identity(data),
        "frame": frame,
        "source_time_s": key["source_time_s"],
        "parent_revision": str(parent_revision) if parent_revision else None,
        "geometry_accepted": status.get("geometry_accepted") is True,
        "publication_ready": False,
        "ai_requests": 0,
        "files": {p.relative_to(path).as_posix(): sha(p) for p in path.rglob("*") if p.is_file()},
    }
    write(path / "revision.json", record)
    load_revision(path)
    return path


def prepare_revision(revision, output):
    """Fork and recheck the full motion before presenting any AI-usage confirmation."""
    from .pipeline import prepare_package

    revision, output = Path(revision), Path(output)
    record = load_revision(revision)
    package = Path(record["package"])
    data = load_package(package)
    session = output / "source-session"
    source = None
    source_path = Path(data.get("source_session", "")) / "session.json"
    if source_path.is_file():
        source = read(source_path)
        if source["video"]["sha256"] != data["source_video_sha256"]:
            raise ValueError("Saved source session belongs to another video")
    timeline = read(local_file(package, "timeline.json"))
    video = (
        source["video"]
        if source
        else {
            "path": "",
            "sha256": data["source_video_sha256"],
            "duration_s": timeline["duration_s"],
            "frame_times": timeline["frame_times_s"],
        }
    )
    keys = []
    motion = read(local_file(package, "motion.json"))
    for key in data["keys"]:
        folder = session / f"key-{key['frame']:06d}"
        if key["frame"] == record["frame"]:
            copy_pose(revision / "pose", folder)
        else:
            copy_pose(package / key["directory"], folder)
            if not (folder / "meshes.npz").is_file():
                shutil.copyfile(
                    local_file(package, motion["frames"][key["frame"]]["file"]),
                    folder / "meshes.npz",
                )
        keys.append(
            {
                "time_s": key["source_time_s"],
                "source_frame": video["frame_times"].index(key["source_time_s"]),
                "sha256": sha(folder / "photo.png"),
                "directory": folder.name,
                "files": {
                    p.relative_to(folder).as_posix(): sha(p)
                    for p in folder.rglob("*")
                    if p.is_file()
                },
            }
        )
    write(
        session / "session.json",
        {
            "schema": "mano-video-session/1",
            "mode": data["settings"]["mode"],
            "video": video,
            "keys": keys,
            "publication_ready": False,
        },
    )
    prepared = prepare_package(
        output / "package",
        session,
        data["camera"],
        settings=replace(Settings(**data["settings"]), diagnostic=True),
        reuse_package=package,
    )
    prepared["revision_parent"] = {
        "package": str(package.resolve()),
        "input_identity": input_identity(data),
        "revision": str(revision.resolve()),
    }
    save_package(output / "package", prepared)
    return {
        "package": str(output / "package"),
        "revision_prepared": True,
        "reused_ai_keys": prepared["reused_ai_keys"],
    }
