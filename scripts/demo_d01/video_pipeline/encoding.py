"""Local H.264 encoding with a packaged FFmpeg fallback; no network access."""

import json
import math
import os
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path


def ffmpeg_binary():
    explicit = os.environ.get("D01_FFMPEG")
    if explicit:
        if not Path(explicit).is_file():
            raise ValueError("D01_FFMPEG does not name an existing executable")
        return explicit
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        return get_ffmpeg_exe()
    except (ImportError, RuntimeError) as exc:
        raise RuntimeError("Install the video extra, or configure D01_FFMPEG") from exc


def check_encoder():
    binary = ffmpeg_binary()
    result = subprocess.run(
        [binary, "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if "libx264" not in result.stdout:
        raise RuntimeError("Configured FFmpeg does not provide libx264")
    return binary


def encode(sequence, output, fps, count):
    binary = check_encoder()
    subprocess.run(
        [
            binary,
            "-hide_banner",
            "-loglevel",
            "error",
            "-n",
            "-framerate",
            str(fps),
            "-i",
            str(Path(sequence) / "frame-%06d.png"),
            "-frames:v",
            str(count),
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output),
        ],
        check=True,
        timeout=600,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def encode_timed(sequence, output, times, duration):
    """Encode source presentation timestamps, including the final sample's exposure."""
    if (
        not times or times[0] != 0 or times != sorted(set(times))
        or not math.isfinite(duration) or not 0 < duration <= 30
        or any(not math.isfinite(t) or not 0 <= t < duration for t in times)
    ):
        raise ValueError("Video needs ordered source timestamps inside its original duration")
    sequence = Path(sequence).resolve()
    listing = sequence / "timeline.ffconcat"
    lines = ["ffconcat version 1.0"]
    for i, start in enumerate(times):
        end = times[i + 1] if i + 1 < len(times) else duration
        lines.extend([
            f"file 'frame-{i:06d}.png'", "option framerate 1000000",
            f"duration {end - start:.12f}",
        ])
    lines.extend([f"file 'frame-{len(times) - 1:06d}.png'", "option framerate 1000000"])
    listing.write_text("\n".join(lines) + "\n", encoding="utf8")
    last_rate = Fraction(1 / (duration - times[-1])).limit_denominator(1000000)
    subprocess.run([
        check_encoder(), "-hide_banner", "-loglevel", "error", "-n",
        "-f", "concat", "-safe", "0", "-i", str(listing),
        "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-fps_mode", "vfr", "-r", str(last_rate), "-enc_time_base", "1:1000000",
        "-video_track_timescale", "1000000", "-movie_timescale", "1000000",
        "-t", f"{duration:.12f}",
        "-movflags", "+faststart", str(output),
    ], check=True, timeout=600,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)


def verify_video(path, poster, expected_count, size, *, times=None, duration=None):
    import cv2
    import numpy as np
    from PIL import Image

    reader = cv2.VideoCapture(str(path))
    count, last = 0, None
    try:
        while True:
            ok, image = reader.read()
            if not ok:
                break
            if image.shape[:2] != (size, size):
                raise ValueError("Encoded canvas dimensions changed")
            count += 1
            last = image
        fps = reader.get(cv2.CAP_PROP_FPS)
    finally:
        reader.release()
    if count != expected_count or last is None:
        raise ValueError("Video did not decode to the expected frame count")
    expected = np.asarray(Image.open(poster).convert("RGB"), dtype=float)
    error = float(abs(expected - cv2.cvtColor(last, cv2.COLOR_BGR2RGB)).mean())
    if error > 4:
        raise ValueError("Video final frame differs from the final PNG")
    result = {
        "decoded_frames": count, "fps": fps, "last_frame_png_mae": error, "size": [size, size]
    }
    if times is not None:
        from .video import probe_binary

        probe = json.loads(subprocess.check_output([
            probe_binary(), "-v", "error", "-select_streams", "v:0", "-show_frames",
            "-show_format", "-show_entries", "frame=best_effort_timestamp_time:format=duration",
            "-of", "json", str(path),
        ], timeout=60))
        actual = [float(f["best_effort_timestamp_time"]) for f in probe["frames"]]
        if len(actual) != len(times) or not np.allclose(actual, times, atol=2e-6, rtol=0):
            raise ValueError("Encoded video changed original presentation timestamps")
        actual_duration = float(probe["format"]["duration"])
        if duration is None or abs(actual_duration - duration) > 2e-6:
            raise ValueError("Encoded video changed original duration")
        result.update(duration_s=actual_duration, source_timestamps_preserved=True)
    return result
