"""Portable settings, frozen inputs and frame timing shared by CLI and GUI."""

import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from ..common import read, sha, write
from . import SCHEMA

DEFAULT_KEYS = 5
KEY_PRESETS = (5, 10, 15)
MAX_KEYS = 1800  # Same bound as the input video frame limit.


@dataclass(frozen=True)
class Settings:
    # MANO review sampling only; final video uses the source presentation timestamps.
    fps: int = 24
    size: int = 1080
    working_size: int = 768
    key_count: int = DEFAULT_KEYS
    diagnostic: bool = False
    label: str = "asset"
    palm_source: str = "first"
    mode: str = "dynamic"
    interpolation: str = "rife"

    def __post_init__(self):
        if type(self.fps) is not int or not 1 <= self.fps <= 60:
            raise ValueError("fps must be an integer from 1 to 60")
        for value in (self.size, self.working_size):
            if type(value) is not int or not 128 <= value <= 2048 or value % 2:
                raise ValueError("Canvas sizes must be even integers from 128 to 2048")
        if self.mode not in ("static", "dynamic") or type(self.diagnostic) is not bool:
            raise ValueError("Choose static or dynamic mode and an explicit diagnostic flag")
        if type(self.key_count) is not int or not (
            self.key_count == 1 if self.mode == "static" else 2 <= self.key_count <= MAX_KEYS
        ):
            raise ValueError("Static needs one key; dynamic needs 2–1800 source-frame keys")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", self.label):
            raise ValueError("Asset label needs 1–64 letters, digits, underscores or hyphens")
        if self.palm_source not in ("first", "last"):
            raise ValueError("Choose the opening or closing key as the stable palm source")
        if self.interpolation not in ("rife", "hold"):
            raise ValueError("Choose RIFE interpolation or original key holds")

    def to_dict(self):
        return asdict(self)


def frame_times(end, fps, keys=()):
    """Sample MANO review geometry, retaining every exact selected key time."""
    if not math.isfinite(end) or not 0 < end <= 30:
        raise ValueError("Animation must start at 0 and end within 30 seconds")
    count = math.ceil(end * fps - 1e-8) + 1
    if any(not math.isfinite(t) or not 0 <= t <= end for t in keys):
        raise ValueError("MANO review keys must lie inside the sampled interval")
    samples = [min(i / fps, end) for i in range(count)]
    return sorted({round(t, 12) for t in [*samples, *keys]})


def key_schedule(times, duration):
    """Hold each actual AI key until the next key; retain the source clip duration."""
    values = list(times)
    if (
        len(values) < 2
        or not math.isfinite(duration)
        or not 0 < duration <= 30
        or values != sorted(set(values))
        or any(not math.isfinite(t) or not 0 <= t < duration for t in values)
    ):
        raise ValueError("AI keys need distinct source timestamps inside the original clip")
    return [0.0, *values[1:]]


def local_file(root, name):
    root = Path(root).resolve()
    if not isinstance(name, str) or Path(name).is_absolute():
        raise ValueError("Package paths must be relative")
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path == root or not path.is_file():
        raise ValueError("Missing or unsafe package file: " + name)
    return path


def load_package(folder, *, require_ai=False):
    folder = Path(folder).resolve()
    data = read(folder / "manifest.json")
    if data.get("schema") != SCHEMA or data.get("publication_ready") is not False:
        raise ValueError("Unsupported video package")
    Settings(**data["settings"])
    if not {"motion.json", "camera.json", "surface-checks.json"} <= set(data["files"]):
        raise ValueError("Package is missing its frozen animation, camera or checks")
    if data["visible_hands"] not in ([0], [0, 1]):
        raise ValueError("Invalid visible hand selection")
    keys = data["keys"]
    settings = Settings(**data["settings"])
    if (
        type(data["frame_count"]) is not int
        or not 1 <= data["frame_count"] <= 1801 + settings.key_count
    ):
        raise ValueError("Invalid output frame count")
    if settings.mode == "static" and data["frame_count"] != 1:
        raise ValueError("Static packages contain exactly one output frame")
    if settings.mode == "dynamic" and data["frame_count"] < 2:
        raise ValueError("Dynamic packages need motion frames")
    if len(keys) != settings.key_count or [k["frame"] for k in keys] != sorted(
        {k["frame"] for k in keys}
    ):
        raise ValueError("Package key count or ordering differs from settings")
    for name, expected in data["files"].items():
        if sha(local_file(folder, name)) != expected:
            raise ValueError("Frozen video input changed: " + name)
    if read(local_file(folder, "camera.json")) != data["camera"]:
        raise ValueError("Camera metadata differs from the frozen reference camera")
    for key in keys:
        if type(key["frame"]) is not int or not 0 <= key["frame"] < data["frame_count"]:
            raise ValueError("Invalid key frame index")
        if set(key["references"]) != {"photo.png", "shaded.png", "structure.png"}:
            raise ValueError("Incomplete key reference set")
        for name, expected in key["references"].items():
            if data["files"].get(key["directory"] + "/" + name) != expected:
                raise ValueError("Key reference metadata differs from frozen package files")
        if require_ai and not key.get("ai"):
            raise ValueError("Import or generate an AI PNG for every selected key")
        if key.get("ai"):
            if key.get("alignment", "automatic") not in ("automatic", "model_interiors"):
                raise ValueError("Unsupported AI image alignment")
            if sha(local_file(folder, key["ai"])) != key["ai_sha256"]:
                raise ValueError("AI key image changed")
    return data


def save_package(folder, data):
    write(Path(folder) / "manifest.json", data)
