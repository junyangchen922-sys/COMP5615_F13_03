"""Pinned RIFE v4.6 inference between existing AI keys, never replacing exact keys."""

import bisect
import hashlib
import math
import subprocess
from pathlib import Path

from PIL import Image

from ..common import sha

MODEL_HASHES = {
    "flownet.bin": "f334ed2260149ce0188a6dcf049844e8b0cdd912e01cbcfb63553157d2508958",
    "flownet.param": "724569596bcd1e7b9fa50455c604777ebed99746d2ef40aa86e31b5725f1053c",
}


def frame_plan(times, keys):
    if (
        len(keys) < 2 or not times or times[0] != 0
        or list(times) != sorted(set(times)) or list(keys) != sorted(set(keys))
        or any(not math.isfinite(t) or t < 0 for t in [*times, *keys])
    ):
        raise ValueError("RIFE requires ordered original timestamps and AI key timestamps")
    result = []
    for time_s in times:
        left = max(0, bisect.bisect_right(keys, time_s) - 1)
        right = min(left + 1, len(keys) - 1)
        if time_s <= keys[0] or time_s >= keys[-1] or time_s == keys[left]:
            result.append((left, left, 0.0))
        else:
            result.append((left, right, (time_s - keys[left]) / (keys[right] - keys[left])))
    return result


class Rife:
    def __init__(self, config):
        self.binary = Path(config.get("rife_binary", "MISSING_RIFE"))
        self.model = Path(config.get("rife_model", "MISSING_RIFE_MODEL"))
        if not self.binary.is_file() or not all((self.model / n).is_file() for n in MODEL_HASHES):
            raise ValueError("Configure rife_binary and rife_model with the RIFE v4.6 runtime")
        for name, expected in MODEL_HASHES.items():
            payload = (self.model / name).read_bytes()
            if name.endswith(".param"):
                payload = payload.replace(b"\r\n", b"\n")  # Official Windows package uses CRLF.
            if hashlib.sha256(payload).hexdigest() != expected:
                raise ValueError("RIFE model differs from the pinned official v4.6 weights")
        self.device = config.get("rife_device", -1)
        if type(self.device) is not int or self.device < -1:
            raise ValueError("rife_device must be -1 for CPU or a nonnegative GPU index")
        self.identity = {
            "model": "rife-v4.6", "release": "20221029", "device": self.device,
            "binary_sha256": sha(self.binary),
            "model_sha256": {name: sha(self.model / name) for name in MODEL_HASHES},
            "temporal_tta": True,
        }

    def interpolate(self, first, second, fraction, output):
        if not math.isfinite(fraction) or not 0 < fraction < 1:
            raise ValueError("RIFE fraction must lie strictly between the two AI keys")
        output = Path(output)
        if output.exists():
            raise FileExistsError(output)
        command = [
            str(self.binary.resolve()), "-0", str(Path(first).resolve()),
            "-1", str(Path(second).resolve()), "-o", str(output.resolve()),
            "-m", str(self.model.resolve()), "-g", str(self.device),
            "-s", f"{fraction:.12g}", "-z", "-j", "1:2:1",
        ]
        with output.with_suffix(".log").open("xb") as log:
            subprocess.run(command, stdout=log, stderr=log, check=True, timeout=300)
        with Image.open(first) as original, Image.open(output) as generated:
            if generated.format != "PNG" or generated.size != original.size:
                raise ValueError("RIFE returned a missing, invalid or differently sized PNG")
        return output
