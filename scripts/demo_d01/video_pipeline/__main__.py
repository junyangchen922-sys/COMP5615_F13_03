"""MANO video CLI and nonblocking Qt worker; explicit AI generation only."""

import argparse
import sys
import traceback
from pathlib import Path

from ..common import read, write
from .config import Settings


def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def execute(job, directory):
    from .pipeline import attach_image, freeze_package, prepare_package
    from .video import extract_frame, import_video

    action = job["action"]

    def progress(value):
        write(directory / "status.json", {"status": "running", "action": action, **value})

    progress({"phase": {"import": "importing", "extract": "extracting",
                         "suggest": "selecting", "render": "validating",
                         "generate-missing": "ai_preparing", "generate": "ai_preparing",
                         "recover": "ai_waiting"}.get(action, "preparing")})
    if action == "import":
        data = import_video(job["video"], directory / "session", job["mode"])
        return {"session": str(directory / "session"), "video": data["video"]}
    if action == "extract":
        return {"frame": extract_frame(job["session"], job["time_s"])}
    if action == "suggest":
        from ..common import config
        from .video import suggest_keys

        model = Path(config()["resource_root"]) / "models/hand_landmarker.task"
        return suggest_keys(job["session"], model, job.get("key_count", Settings().key_count))
    if action == "automatic-prepare":
        from .automatic import prepare_automatic

        return prepare_automatic(job, directory, progress=progress)
    if action == "prepare":
        prepared = prepare_package(
            directory / "package",
            job["session"],
            job["camera"],
            settings=Settings(**job["settings"]),
            reuse_package=job.get("reuse_package"), progress=progress,
        )
        return {"package": str(directory / "package"), "reused_ai_keys": prepared["reused_ai_keys"]}
    if action == "prepare-revision":
        from .key_revisions import prepare_revision

        return prepare_revision(job["revision"], directory)
    if action == "render":
        from .render import render_package

        freeze_package(job["package"], directory / "inputs")
        result = render_package(
            directory / "inputs",
            directory / "result",
            None,
            progress=progress,
            interpolation=job.get("interpolation"),
        )
        return {**result, "result": str(directory / "result")}
    if action == "attach":
        attach_image(job["package"], job["frame"], job["png"])
        return {"package": job["package"]}
    if action == "generate-missing":
        from .provider import generate_missing

        return generate_missing(
            job["package"], directory, job["ledger"], job.get("approval"), progress=progress,
        )
    if action in ("generate", "recover"):
        from .provider import generate_key

        result = generate_key(
            job["package"],
            job["frame"],
            directory,
            job["ledger"],
            consent=job.get("consent"),
            confirmation=job.get("confirmation"),
            request_directory=job.get("request_directory"),
        )
        return {**result, "package": job["package"]}
    raise ValueError("Unknown video action")


def run_job(directory):
    directory = Path(directory)
    job = read(directory / "job.json")
    _app = qt_app() if job["action"] in (
        "prepare", "prepare-revision", "automatic-prepare", "render",
        "generate", "recover", "generate-missing"
    ) else None
    write(directory / "status.json", {"status": "running", "action": job["action"]})
    try:
        result = execute(job, directory)
        # Failed/uncertain cloud states remain failed/uncertain, not completed jobs.
        status = result.get("status", "complete")
        if result.get("key_attached"):
            status = "complete"
        write(directory / "status.json", {**result, "status": status, "publication_ready": False})
        return 0 if status == "complete" else 1
    except Exception as exc:
        (directory / "local-error.txt").write_text(traceback.format_exc(), encoding="utf8")
        write(
            directory / "status.json",
            {"status": "failed", "message": str(exc), "publication_ready": False},
        )
        return 1


def main():
    commands = {"import", "extract", "prepare", "attach", "render", "generate-key", "recover-key"}
    if len(sys.argv) == 2 and sys.argv[1] not in commands and not sys.argv[1].startswith("-"):
        return run_job(sys.argv[1])
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in sorted(commands):
        p = sub.add_parser(name)
        p.add_argument("--output", required=True, type=Path, help="New job directory")
        if name == "import":
            p.add_argument("--video", required=True)
            p.add_argument("--mode", choices=("static", "dynamic"), required=True)
        elif name in ("extract", "prepare"):
            p.add_argument("--session", required=True)
            if name == "extract":
                p.add_argument("--time", dest="time_s", type=float, required=True)
            else:
                p.add_argument("--camera", required=True)
                p.add_argument("--fps", type=int, default=24, help="MANO review sampling rate")
                p.add_argument("--size", type=int, default=512)
        else:
            p.add_argument("--package", required=True)
            if name == "render":
                p.add_argument("--interpolation", choices=("rife", "hold"), default="rife")
            if name != "render":
                p.add_argument("--frame", type=int, required=True)
            if name == "attach":
                p.add_argument("--png", required=True)
            elif name != "render":
                p.add_argument("--ledger", required=True)
                p.add_argument(
                    "--confirmation" if name == "generate-key" else "--request-directory",
                    required=True,
                )
    args = vars(parser.parse_args())
    output = args.pop("output")
    output.mkdir(parents=True, exist_ok=False)
    if args["action"] == "prepare":
        session = read(Path(args["session"]) / "session.json")
        args["camera"] = read(args["camera"])
        args["settings"] = Settings(
            fps=args.pop("fps"),
            size=args.pop("size"),
            mode=session["mode"],
            key_count=len(session["keys"]),
        ).to_dict()
    args["action"] = {"generate-key": "generate", "recover-key": "recover"}.get(
        args["action"], args["action"]
    )
    write(output / "job.json", args)
    return run_job(output)


if __name__ == "__main__":
    raise SystemExit(main())
