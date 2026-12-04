"""Portable discrete vector-frame animation, without path morphs or embedded pixels."""

import copy
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from ..common import validate_svg

NS = "http://www.w3.org/2000/svg"


def write_animation(frames, times, duration, output):
    if (
        not 2 <= len(frames) <= 1800
        or len(times) != len(frames)
        or times[0] != 0
        or times != sorted(set(times))
        or not math.isfinite(duration)
        or not 0 < duration <= 31
        or any(not math.isfinite(t) or not 0 <= t < duration for t in times)
    ):
        raise ValueError("Animation needs ordered frames, a zero origin and bounded duration")
    root = ET.Element(f"{{{NS}}}svg", {"viewBox": "0 0 512 512", "role": "img", "color": "#111111"})
    ET.SubElement(root, f"{{{NS}}}title").text = "Animated fingerspelling — review candidate"
    ET.SubElement(
        root, f"{{{NS}}}desc"
    ).text = "Discrete vector frames. Reduced motion shows the last pose."
    ET.SubElement(root, f"{{{NS}}}style").text = (
        "@media(prefers-reduced-motion:reduce){.motion-frame{visibility:hidden!important}"
        ".poster-frame{visibility:visible!important}}"
    )
    for i, path in enumerate(frames):
        source = ET.fromstring(validate_svg(path))
        if source.get("viewBox") != "0 0 512 512":
            raise ValueError("All vector frames must use the same square canvas")
        group = ET.SubElement(
            root,
            f"{{{NS}}}g",
            {
                "class": "motion-frame" + (" poster-frame" if i == len(frames) - 1 else ""),
                "visibility": "visible" if i == 0 else "hidden",
            },
        )
        for child in source:
            if child.tag.rsplit("}", 1)[-1] in ("path", "rect", "g"):
                group.append(copy.deepcopy(child))
        start = times[i] / duration
        end = times[i + 1] / duration if i + 1 < len(times) else 1.0
        keys, values = [0], ["visible" if i == 0 else "hidden"]
        if start > 0:
            keys.append(start)
            values.append("visible")
        if end < 1:
            keys.append(end)
            values.append("hidden")
        keys.append(1)
        values.append(values[-1])
        ET.SubElement(
            group,
            f"{{{NS}}}animate",
            {
                "attributeName": "visibility",
                "calcMode": "discrete",
                "values": ";".join(values),
                "keyTimes": ";".join(f"{t:.12g}" for t in keys),
                "dur": f"{duration:.12g}s",
                "repeatCount": "indefinite",
            },
        )
    text = ET.tostring(root, encoding="unicode")
    if len(text.encode()) > 100 * 1024 * 1024:
        raise ValueError("Animated SVG exceeds 100 MiB; shorten the clip or lower fps")
    with Path(output).open("x", encoding="utf8") as stream:
        stream.write(text)
    validate_svg(output)
    return Path(output)
