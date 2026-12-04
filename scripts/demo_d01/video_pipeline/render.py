"""Compose actual AI-traced SVG keys on the original video presentation timeline."""

import bisect
import shutil
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from scripts.g01b.common import qt_render

from ..common import config, read, sha, validate_svg, write
from .config import Settings, key_schedule, load_package, local_file
from .encoding import check_encoder, encode_timed, verify_video
from .motion import ManoScene
from .pipeline import check_motion, model_identity, sampled_states
from .rife import Rife, frame_plan
from .svg_animation import write_animation
from .versions import input_identity


def render_package(package, output, resources, *, progress=lambda value: None, interpolation=None):
    progress({"phase": "validating"})
    data = load_package(package, require_ai=True)
    settings = Settings(**data["settings"])
    if interpolation is not None:
        settings = replace(settings, interpolation=interpolation)
    rife = None
    if settings.mode == "dynamic":
        check_encoder()
        if "timeline.json" not in data["files"]:
            raise ValueError("Re-prepare this package to preserve the original video timeline")
        if settings.interpolation == "rife":
            progress({"phase": "loading_interpolator"})
            rife = Rife(config())
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    scene = ManoScene(package)
    if data["models"] != model_identity(scene):
        raise ValueError("Video package belongs to a different model/binding")
    _, states = sampled_states(scene)
    progress({"phase": "validating"})
    check_motion(
        scene, states, data["visible_hands"], output / "surface-checks.json",
        diagnostic=settings.diagnostic, progress=progress,
    )
    keys = data["keys"]
    timeline = read(local_file(package, "timeline.json"))
    source_times = [key["source_time_s"] for key in keys]
    if timeline["key_times_s"] != source_times:
        raise ValueError("AI key timestamps differ from the frozen source timeline")
    times = [0.0] if settings.mode == "static" else timeline["frame_times_s"]
    duration = timeline["duration_s"]
    events = [0.0] if settings.mode == "static" else key_schedule(source_times, duration)
    if (
        not times or times[0] != 0 or times != sorted(set(times))
        or any(not 0 <= t < duration for t in times)
        or (settings.mode == "dynamic" and any(t not in times for t in source_times))
    ):
        raise ValueError("Original frame timestamps must include every selected AI key")
    key_output = output / "keyframes"
    key_output.mkdir()
    vectors, rasters, provenance = [], [], []
    from ..worker import trace_png

    for key_index, key in enumerate(keys):
        progress({"phase": "vectorizing", "key_number": key_index + 1,
                  "target_keys": len(keys), "source_time_s": key["source_time_s"]})
        vector = trace_png(
            local_file(package, key["ai"]),
            key_output / f"key-{key['frame']:04d}",
            {"reference_identity": key["ai_sha256"], "publication_ready": False},
        )
        validate_svg(vector)
        raster = vector.parent / "canvas.png"
        qt_render(vector.read_text(encoding="utf8"), raster, settings.size)
        vectors.append(vector)
        rasters.append(raster)
        provenance.append({
            "source_time_s": key["source_time_s"],
            "ai_png_sha256": key["ai_sha256"],
            "svg": vector.relative_to(output).as_posix(),
            "svg_sha256": sha(vector),
            "method": "AI PNG traced directly; no MANO contour redraw or ink transport",
        })
    write(output / "keyframe-sources.json", provenance)
    plan = frame_plan(times, source_times) if rife else [
        (max(0, bisect.bisect_right(events, t) - 1),) * 2 + (0.0,) for t in times
    ]
    records, frame_vectors = [], []
    with TemporaryDirectory(prefix=".video-", dir=output) as temp:
        sequence = Path(temp)
        for index, time_s in enumerate(times):
            left, right, weight = plan[index]
            vector, raster = vectors[left], rasters[left]
            if left != right:
                progress({"phase": "interpolating", "frame": index + 1, "total": len(times)})
                folder = output / "intermediates" / f"frame-{index:06d}"
                folder.mkdir(parents=True)
                generated = rife.interpolate(
                    rasters[left], rasters[right], weight, folder / "rife.png"
                )
                progress({"phase": "vectorizing", "frame": index + 1, "total": len(times)})
                vector = trace_png(generated, folder / "trace", {
                    "method": "RIFE v4.6 between rasterized AI SVG keys; no MANO contour redraw",
                    "source_time_s": time_s, "input_ai_keys": [left, right],
                    "input_svg_sha256": [provenance[i]["svg_sha256"] for i in (left, right)],
                    "weight": weight, "rife_png_sha256": sha(generated),
                    "publication_ready": False,
                })
                raster = folder / "canvas.png"
                qt_render(vector.read_text(encoding="utf8"), raster, settings.size)
            shutil.copyfile(raster, sequence / f"frame-{index:06d}.png")
            frame_vectors.append(vector)
            records.append({
                "frame": index, "source_time_s": time_s,
                "key": left if left == right else None,
                "key_source_time_s": source_times[left] if left == right else None,
                "input_ai_keys": [left, right], "weight": weight,
                "method": "rife_traced_svg" if left != right else "original_ai_svg",
                "svg": vector.relative_to(output).as_posix(), "svg_sha256": sha(vector),
                "publication_ready": False,
            })
            progress({"phase": "rendering", "frame": index + 1, "total": len(times)})
        poster = output / (settings.label + ("-poster" if settings.mode == "dynamic" else ""))
        shutil.copyfile(vectors[-1], poster.with_suffix(".svg"))
        shutil.copyfile(rasters[-1], poster.with_suffix(".png"))
        with Image.open(poster.with_suffix(".png")) as image:
            image.convert("RGB").save(output / (settings.label + ".jpg"), quality=95)
        video = None
        if settings.mode == "dynamic":
            progress({"phase": "svg_animation"})
            write_animation(
                frame_vectors if rife else vectors, times if rife else events,
                duration, output / (settings.label + ".svg"),
            )
            video = output / (settings.label + ".mp4")
            progress({"phase": "encoding"})
            encode_timed(sequence, video, times, duration)
            progress({"phase": "verifying"})
            verification = verify_video(
                video, poster.with_suffix(".png"), len(times), settings.size,
                times=times, duration=duration,
            )
        else:
            verification = {"frames": 1, "mode": "static"}
    write(output / "frame-checks.json", records)
    write(output / "timeline.json", {**timeline, "key_switch_times_s": events,
                                   "vector_frame_times_s": times,
                                   "first_key_hold_s": source_times[0]})
    write(output / "interpolation.json", {
        "method": "rife" if rife else "hold", "runtime": rife.identity if rife else None,
        "input_ai_keys": len(keys), "interpolated_frames": sum(a != b for a, b, _ in plan),
        "exact_ai_key_paths_preserved": True, "ai_requests": 0,
    })
    write(output / "verification.json", verification)
    result = {
        "status": "complete", "publication_ready": False,
        "schema": "ai-svg-keyframe-result/1",
        "input_identity": input_identity(data, settings.interpolation),
        "svg": settings.label + ".svg", "png": poster.with_suffix(".png").name,
        "jpeg": settings.label + ".jpg", "video": video.name if video else None,
        "settings": settings.to_dict(), "verification": verification,
        "ai_requests_during_render": 0,
        "composition": (
            "Original AI SVG keys plus traced RIFE intermediates on source timestamps"
            if rife else "Hold original AI-traced SVG keys at source timestamps; no contour redraw"
        ),
        "duration_s": duration if settings.mode == "dynamic" else None,
        "limitations": [
            "RIFE estimates intermediate appearance; fingers and contact require review."
            if rife else "Discrete keyframe animation; no invented in-between poses.",
            "Hand shape, contact and key coverage require human review.",
        ],
    }
    write(output / "manifest.json", result)
    return result
