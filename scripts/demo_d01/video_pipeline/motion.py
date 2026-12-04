"""Frozen MANO key sessions and mesh frames; FPS topology is never reused."""

import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import numpy as np

from ..common import ROOT, config, read, sha, write
from .config import local_file
from .video import validate_selection


def validate_state(state):
    if (
        state.get("schema") != "demo-mano-edit-v1"
        or state.get("scene_convention") != "schema3-signer-right-up-away"
        or not state.get("asset_sha256")
        or not state.get("hands")
    ):
        raise ValueError("A complete current MANO editing session is required")
    sides = [h["side"] for h in state["hands"]]
    if len(set(sides)) != len(sides) or not set(sides) <= {"left", "right"}:
        raise ValueError("MANO hand identities are ambiguous")
    for hand in state["hands"]:
        if not np.array_equal(np.asarray(hand["betas"]), np.zeros(10)):
            raise ValueError("Video uses the existing fixed beta=0 hand shape")
        for name, shape in (("hand_pose", (15, 3, 3)), ("global_orient", (1, 3, 3))):
            value = np.asarray(hand[name], float)
            if value.shape != shape or not np.isfinite(value).all():
                raise ValueError("Missing complete MANO rotations")
            if not np.allclose(
                value @ value.swapaxes(-1, -2), np.eye(3), atol=1e-5
            ) or not np.allclose(np.linalg.det(value), 1, atol=1e-5):
                raise ValueError("Invalid MANO rotation matrix")
    return sorted(sides, key=("right", "left").index)


def save_key(session, frame, preview):
    session, preview = Path(session), Path(preview)
    data = read(session / "session.json")
    source = Path(frame["path"])
    if (
        type(frame["source_frame"]) is not int
        or not 0 <= frame["source_frame"] < len(data["video"]["frame_times"])
        or source.parent.resolve() != session.resolve()
        or sha(source) != frame["sha256"]
        or data["video"]["frame_times"][frame["source_frame"]] != frame["time_s"]
    ):
        raise ValueError("Frame does not belong to the imported video")
    job = read(preview / "job.json")
    if job.get("photo", {}).get("original_sha256") != frame["sha256"]:
        raise ValueError("Current MANO preview belongs to another photograph")
    status = read(preview / "status.json")
    if status.get("status") != "complete":
        raise ValueError("Generate a complete MANO preview before saving a key")
    state = read(preview / "native-state.json")
    sides = validate_state(state)
    previous = [k for k in data["keys"] if k["time_s"] != frame["time_s"]]
    if data["mode"] == "static":
        previous = []
    if len(previous) >= len(data["video"]["frame_times"]):
        raise ValueError("Every source frame already has a key")
    for key in previous:
        old = read(local_file(session, key["directory"] + "/native-state.json"))
        if old["asset_sha256"] != state["asset_sha256"] or validate_state(old) != sides:
            raise ValueError("Model identity or detected hand identities changed between keys")
    destination = session / ("key-" + uuid4().hex[:12])
    destination.mkdir()
    for name in ("native-state.json", "meshes.npz", "job.json"):
        shutil.copyfile(preview / name, destination / name)
    shutil.copyfile(source, destination / "photo.png")
    for name in ("targets", "original-targets"):
        if (preview / name).is_dir():
            shutil.copytree(preview / name, destination / name)
    for name in ("collision.json", "status.json", "pose.json", "solver-protocol.json"):
        if (preview / name).is_file():
            shutil.copyfile(preview / name, destination / name)
    key = {k: frame[k] for k in ("time_s", "source_frame", "sha256")}
    key.update(
        directory=destination.name,
        files={
            str(p.relative_to(destination)): sha(p) for p in destination.rglob("*") if p.is_file()
        },
    )
    data["keys"] = sorted([*previous, key], key=lambda k: k["time_s"])
    write(session / "session.json", data)
    return data


def bake_session(session, output, fps, *, calibration_time_s=None):
    session, output = Path(session), Path(output)
    data = read(session / "session.json")
    validate_selection(
        [k["time_s"] for k in data["keys"]], data["mode"], data["video"]["duration_s"]
    )
    for key in data["keys"]:
        for name, expected in key["files"].items():
            if sha(local_file(session, key["directory"] + "/" + name)) != expected:
                raise ValueError("Saved MANO key changed")
    c = config()
    executable = c.get("native_python")
    model = Path(c.get("mano_models", "MISSING_MANO_MODELS")) / "MANO_RIGHT.pkl"
    if not executable or not Path(executable).is_file() or not model.is_file():
        raise ValueError("Configure native_python and licensed mano_models before preparing video")
    output.mkdir(parents=True, exist_ok=False)
    write(
        output / "bake-request.json",
        {
            "session": str(session.resolve()),
            "mano_models": str(model.parent.resolve()),
            "fps": fps,
            "calibration_source_time_s": (
                data["keys"][0]["time_s"] if calibration_time_s is None else calibration_time_s
            ),
        },
    )
    with (output / "native-bake.log").open("wb") as log:
        subprocess.run(
            [executable, "-m", "scripts.demo_d01.video_pipeline.mano_native", str(output)],
            cwd=ROOT,
            stdout=log,
            stderr=log,
            check=True,
            timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return read(output / "motion.json")


class ManoScene:
    """Small data view used by Kaiyi's existing projection and ink algorithms."""

    def __init__(self, package):
        self.root = Path(package)
        self.motion = read(local_file(self.root, "motion.json"))
        if self.motion.get("schema") != "mano-mesh-motion/1":
            raise ValueError("Expected baked MANO motion")
        self.hands = []
        self.rollback(0)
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
        for i, _side in enumerate(self.motion["sides"]):
            faces, weights = self.arrays[f"faces_{i}"], self.arrays[f"weights_{i}"]
            if weights.shape != (len(self.arrays[f"vertices_{i}"]), 16):
                raise ValueError("MANO needs its own 16-joint skinning weights")
            labels = weights[faces].sum(axis=1).argmax(axis=1)
            self.hands.append(
                SimpleNamespace(
                    hand=SimpleNamespace(mesh=SimpleNamespace(faces=faces)),
                    guard=SimpleNamespace(face_regions=names[labels]),
                )
            )

    def rollback(self, index):
        self.index = index
        frame = self.motion["frames"][index]
        path = local_file(self.root, frame["file"])
        if sha(path) != frame["sha256"]:
            raise ValueError("Baked MANO frame changed")
        with np.load(path, allow_pickle=False) as arrays:
            self.arrays = {k: arrays[k].copy() for k in arrays.files}
        for i in range(len(self.motion["sides"])):
            vertices = self.arrays[f"vertices_{i}"]
            faces = self.arrays[f"faces_{i}"]
            if (
                vertices.ndim != 2
                or vertices.shape[1] != 3
                or not np.isfinite(vertices).all()
                or np.any(abs(vertices) > 5)
                or faces.ndim != 2
                or faces.shape[1] != 3
                or faces.dtype.kind not in "iu"
                or faces.min() < 0
                or faces.max() >= len(vertices)
            ):
                raise ValueError("Invalid MANO mesh")
            if self.hands and not np.array_equal(faces, self.hands[i].hand.mesh.faces):
                raise ValueError("MANO topology changed during motion")

    def snapshot(self):
        return self.index

    def vertices(self, hand):
        return self.arrays[f"vertices_{hand}"]

    def to_dict(self):
        return {"geometry": [self.vertices(i).tolist() for i in range(len(self.hands))]}
