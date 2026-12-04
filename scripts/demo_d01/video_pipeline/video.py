"""Timestamp-preserving local video selection; never substitutes inferred poses."""

import json
import math
import os
import shutil
import subprocess
from pathlib import Path

from ..common import read, sha, write
from .config import DEFAULT_KEYS, MAX_KEYS


def probe_binary():
    name = os.environ.get("D01_FFPROBE") or shutil.which("ffprobe")
    if not name or not Path(name).is_file():
        raise ValueError("Install FFmpeg with ffprobe, or configure D01_FFPROBE")
    return name


def validate_selection(times, mode, duration):
    values = list(times)
    if mode not in ("static", "dynamic"):
        raise ValueError("Choose static or dynamic mode")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Video duration must be positive")
    if not (len(values) == 1 if mode == "static" else 2 <= len(values) <= MAX_KEYS):
        raise ValueError("Select one static frame or at least two dynamic source-frame keys")
    if any(not math.isfinite(t) or not 0 <= t < duration for t in values):
        raise ValueError("Frame times must lie inside the video")
    if values != sorted(set(values)):
        raise ValueError("Select distinct increasing frame times")
    return values


def inspect_video(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError("Choose an existing local video")
    result = subprocess.run(
        [
            probe_binary(),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    data = json.loads(result.stdout)
    if not data.get("streams"):
        raise ValueError("Input contains no video stream")
    stream = data["streams"][0]
    duration = float(data.get("format", {}).get("duration", stream.get("duration", 0)))
    if not math.isfinite(duration) or not 0 < duration <= 30:
        raise ValueError("First release supports clips up to 30 seconds; trim the source first")
    if not 0 < stream["width"] <= 4096 or not 0 < stream["height"] <= 4096:
        raise ValueError("Video dimensions exceed the 4096-pixel decoding limit")
    result = subprocess.run(
        [
            probe_binary(),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_frames",
            "-show_entries",
            "frame=best_effort_timestamp_time",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    frames = json.loads(result.stdout).get("frames", [])
    times = [float(f["best_effort_timestamp_time"]) for f in frames]
    if not times or len(times) > 1800 or any(not math.isfinite(t) for t in times):
        raise ValueError("Missing timestamps or more than 1800 decoded video frames")
    origin = times[0]
    times = [t - origin for t in times]
    if times != sorted(set(times)):
        raise ValueError("Video frame timestamps are not strictly increasing")
    return {
        "path": str(path),
        "sha256": sha(path),
        "duration_s": duration,
        "width": stream["width"],
        "height": stream["height"],
        "frame_times": times,
    }


def import_video(path, output, mode):
    if mode not in ("static", "dynamic"):
        raise ValueError("Choose static or dynamic mode")
    data = {
        "schema": "mano-video-session/1",
        "mode": mode,
        "video": inspect_video(path),
        "keys": [],
        "publication_ready": False,
    }
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    write(output / "session.json", data)
    return data


def extract_frame(session, time_s):
    from .encoding import ffmpeg_binary

    session = Path(session)
    data = read(session / "session.json")
    video = data["video"]
    validate_selection([time_s], "static", video["duration_s"])
    source = Path(video["path"])
    if sha(source) != video["sha256"]:
        raise ValueError("Source video changed; import it again")
    index = min(
        range(len(video["frame_times"])), key=lambda i: abs(video["frame_times"][i] - time_s)
    )
    target = session / f"frame-{index:06d}.png"
    if not target.exists():
        staging = target.with_name(target.stem + "-staging.png")
        try:
            subprocess.run(
                [
                    ffmpeg_binary(),
                    "-v",
                    "error",
                    "-n",
                    "-i",
                    str(source),
                    "-vf",
                    f"select=eq(n\\,{index})",
                    "-vsync",
                    "0",
                    "-frames:v",
                    "1",
                    str(staging),
                ],
                capture_output=True,
                check=True,
                timeout=60,
            )
            staging.replace(target)
        finally:
            staging.unlink(missing_ok=True)
    return {
        "path": str(target),
        "sha256": sha(target),
        "source_frame": index,
        "time_s": video["frame_times"][index],
    }


def turning_keys(times, points, selected, count=3):
    """Suggest the largest timed trajectory deviations between reviewed keys."""
    import numpy as np

    points = np.asarray(points, dtype=float)
    times = np.asarray(times, dtype=float)
    keys = sorted(set(selected))
    if (
        len(times) != len(points) or len(keys) < 2
        or keys[0] < 0 or keys[-1] >= len(times)
        or not np.isfinite(points).all() or not np.isfinite(times).all()
        or np.any(np.diff(times) <= 0) or not 1 <= count <= MAX_KEYS - 2
    ):
        raise ValueError("Turning-point suggestions require tracked, ordered source frames")
    added = []
    for _ in range(count):
        errors = {}
        for a, b in zip(keys, keys[1:], strict=False):
            for i in range(a + 1, b):
                estimate = points[a] + (points[b] - points[a]) * (
                    (times[i] - times[a]) / (times[b] - times[a])
                )
                errors[i] = float(np.linalg.norm((points[i] - estimate).reshape(-1)))
        if not errors:
            break
        index = max(errors, key=errors.get)
        if errors[index] < 1e-6:
            break
        added.append(index)
        keys = sorted([*keys, index])
    return sorted(added)


def planned_keys(times, points, selected=(), count=DEFAULT_KEYS):
    """Cover the whole action and its turns, preserving manually saved keys."""
    if type(count) is not int or not 2 <= count <= MAX_KEYS or len(times) < 2:
        raise ValueError("Choose 2–1800 keys for an action with at least two source frames")
    keys = sorted({0, len(times) - 1, *selected})
    if keys[0] < 0 or keys[-1] >= len(times) or len(times) > MAX_KEYS:
        raise ValueError("Selected keys must belong to the source frame timeline")
    target = min(count, len(times))
    if len(set(selected)) >= target:
        return sorted(set(selected))
    if len(keys) < target:
        keys = sorted([*keys, *turning_keys(times, points, keys, target - len(keys))])
    while len(keys) < target:
        # Straight motion still needs samples; split the longest timed gap.
        a, b = max(
            ((a, b) for a, b in zip(keys, keys[1:], strict=False) if b - a > 1),
            key=lambda pair: times[pair[1]] - times[pair[0]],
        )
        middle = min(range(a + 1, b), key=lambda i: abs(times[i] - (times[a] + times[b]) / 2))
        keys = sorted([*keys, middle])
    return keys


def suggest_keys(session, model, count=DEFAULT_KEYS):
    """Analyze source motion only; suggested frames need MANO generation and confirmed AI usage."""
    import cv2
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks.python import BaseOptions, vision

    session = Path(session)
    data = read(session / "session.json")
    video = data["video"]
    if data["mode"] != "dynamic" or sha(video["path"]) != video["sha256"]:
        raise ValueError("Choose an unchanged dynamic video session")
    reader = cv2.VideoCapture(video["path"])
    points, sides = [], None
    try:
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=Path(model).read_bytes()),
            running_mode=vision.RunningMode.IMAGE, num_hands=2,
            min_hand_detection_confidence=0.3,
        )
        with vision.HandLandmarker.create_from_options(options) as detector:
            while True:
                ok, image = reader.read()
                if not ok:
                    break
                result = detector.detect(mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=cv2.cvtColor(image, cv2.COLOR_BGR2RGB),
                ))
                hands = {
                    result.handedness[i][0].category_name: [[p.x, p.y] for p in hand]
                    for i, hand in enumerate(result.hand_landmarks)
                }
                if not hands or len(hands) != len(result.hand_landmarks):
                    raise ValueError("Ambiguous hand tracking; choose turning frames manually")
                identity = sorted(hands)
                if sides is not None and sides != identity:
                    raise ValueError("Hand identities changed; choose turning frames manually")
                sides = identity
                points.append([hands[s] for s in sides])
    finally:
        reader.release()
    times = video["frame_times"]
    if len(points) != len(times):
        raise ValueError("Decoded motion frames differ from original timestamps")
    selected = [k["source_frame"] for k in data["keys"]]
    candidates = planned_keys(times, np.asarray(points), selected, count)
    result = {
        "source_video_sha256": video["sha256"],
        "suggestions": [
            {"source_frame": i, "time_s": times[i]} for i in candidates if i not in selected
        ],
        "planned_source_frames": candidates,
        "default_key_count": DEFAULT_KEYS,
        "requested_key_count": count,
        "review_required": False,
    }
    write(session / "motion-suggestions.json", result)
    return result
