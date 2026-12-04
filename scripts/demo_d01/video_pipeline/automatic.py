"""Prepare missing video keys through the real detector; surface findings remain diagnostic."""

from dataclasses import replace
from pathlib import Path

import numpy as np

from ..common import config, fingerprint, freeze_photo, new_job, read, write
from ..view_camera import front_camera
from .config import KEY_PRESETS, Settings, load_package, local_file
from .motion import save_key
from .pipeline import prepare_package
from .video import extract_frame, suggest_keys


def fit_frame(frame, directory, language, symbol, *, progress=lambda value: None):
    from cv_experiment.processing import ProcessImageRequest
    from cv_experiment.schema3 import documents_from_skeleton

    from ..inference import isolated_process
    from ..mano_bridge import preview

    resources = Path(config()["resource_root"]) / "models"
    progress({"phase": "skeleton"})
    result = isolated_process(
        ProcessImageRequest(
            image_path=Path(frame["path"]),
            sign_language=language,
            symbol=symbol,
            output_root=directory / "observations",
            hand_model_path=resources / "hand_landmarker.task",
            pose_model_path=resources / "pose_landmarker_full.task",
        )
    )
    job_dir = new_job(
        directory,
        "preview",
        {
            "backend": "hamer_mano",
            "scales": None,
            "input_id": fingerprint({"frame": frame["sha256"], "skeleton": result.sample_id}),
        },
    )
    docs = documents_from_skeleton(result.skeleton)
    for name in ("body", "left_hand", "right_hand"):
        for folder in ("targets", "original-targets"):
            write(job_dir / folder / (name + ".json"), getattr(docs, name))
    job = read(job_dir / "job.json")
    job["photo"] = freeze_photo(frame["path"], job_dir)
    write(job_dir / "job.json", job)
    write(job_dir / "status.json", preview(job_dir, job, result.skeleton, progress=progress))
    return job_dir


def prepare_automatic(job, directory, *, progress=lambda value: None):
    """No AI request here; unchanged saved poses and illustrations are retained."""
    session = Path(job["session"])
    source = read(session / "session.json")
    count = job.get("key_count", 5)
    if count not in KEY_PRESETS:
        raise ValueError("Choose 5, 10 or 15 keyframes")
    previous = job.get("reuse_package")
    old = load_package(previous) if previous else None
    if old and old["source_video_sha256"] != source["video"]["sha256"]:
        raise ValueError("The saved illustrations belong to a different source video")
    if source["mode"] == "static":
        selected = [{"time_s": job.get("time_s", 0.0), "source_frame": 0}]
    else:
        progress({"phase": "selecting", "target_keys": count})
        model = Path(config()["resource_root"]) / "models/hand_landmarker.task"
        selected = suggest_keys(session, model, count)["suggestions"]
    planned = sorted({k["source_frame"] for k in source["keys"]}
                     | {k["source_frame"] for k in selected})
    for index, selected_frame in enumerate(selected):
        context = {"key_number": planned.index(selected_frame["source_frame"]) + 1,
                   "target_keys": len(planned),
                   "source_time_s": selected_frame["time_s"]}
        progress({"phase": "extracting", **context})
        frame = extract_frame(session, selected_frame["time_s"])
        if any(k["source_frame"] == frame["source_frame"] for k in source["keys"]):
            continue
        progress({"phase": "mano", **context, "frame": frame})
        preview_dir = fit_frame(
            frame,
            directory,
            job.get("language") or "unspecified",
            job.get("symbol") or "video",
            progress=lambda value: progress({**context, "frame": frame, **value}),
        )
        status = read(preview_dir / "status.json")
        if status.get("status") != "complete":
            return {
                "status": "failed", "phase": "validating", **context,
                "session": str(session),
                "blocked_frame": frame,
                "blocked_preview": str(preview_dir),
                "message": f"MANO generation failed at {frame['time_s']:.3f}s. "
                "No AI request sent; previous images and videos are kept.",
            }
        source = save_key(session, frame, preview_dir)
    source = read(session / "session.json")
    if not source["keys"]:
        raise ValueError("No usable MANO keyframes are available")
    if old:
        camera = old["camera"]
    else:
        points = []
        for key in source["keys"]:
            with np.load(local_file(session, key["directory"] + "/meshes.npz")) as mesh:
                points.extend(mesh[name] for name in mesh.files if name.startswith("vertices_"))
        camera = front_camera(np.concatenate(points))
    settings = replace(
        Settings(**job["settings"]),
        mode=source["mode"],
        key_count=len(source["keys"]),
        diagnostic=True,
    )
    progress({"phase": "references", "target_keys": len(source["keys"])})
    data = prepare_package(
        directory / "package", session, camera, settings=settings, reuse_package=previous,
        progress=progress,
    )
    return {
        "package": str(directory / "package"),
        "session": str(session),
        "automatic_prepared": True,
        "reused_ai_keys": data["reused_ai_keys"],
    }
