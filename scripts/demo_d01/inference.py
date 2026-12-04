# ruff: noqa: E402
"""Detector subprocess keeps native MediaPipe failures out of the demo window."""

import argparse
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from .common import ROOT, new_job, read, setup_imports, write

setup_imports()
from cv_experiment.processing import (
    ComponentStatus,
    ProcessImageRequest,
    ProcessImageResult,
    ProcessingError,
    ProcessingErrorCode,
    ProcessingPhase,
    ProgressEvent,
    process_one_image,
)
from cv_experiment.schema3 import load_sign_skeleton


def isolated_process(request, *, progress=None):
    dest = new_job(
        request.output_root.parent,
        "detection",
        {k: str(v) if isinstance(v, Path) else v for k, v in asdict(request).items()},
    )
    if progress:
        progress(
            ProgressEvent(
                ProcessingPhase.RUNNING_INFERENCE, "Detecting hands in an isolated process"
            )
        )
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        with (dest / "native.log").open("wb") as log:
            result = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "faulthandler",
                    "-m",
                    "scripts.demo_d01.inference",
                    str(dest),
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
                timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
    except subprocess.TimeoutExpired as exc:
        error = ProcessingError(
            ProcessingErrorCode.INFERENCE_FAILED,
            ProcessingPhase.RUNNING_INFERENCE,
            "Detection timed out. The editor remains open; no automatic retry was sent.",
            dest,
        )
        save_failure(dest, error)
        raise error from exc
    if result.returncode or not (dest / "result.json").is_file():
        # Preserve ordinary input/model failures across the process boundary.
        # A native crash without a structured result still uses the generic failure.
        try:
            data = read(dest / "error.json")
            error = ProcessingError(
                ProcessingErrorCode(data["code"]),
                ProcessingPhase(data["phase"]),
                data["message"],
                Path(data["path"]) if data.get("path") else dest,
            )
        except (OSError, ValueError, KeyError, TypeError):
            error = ProcessingError(
                ProcessingErrorCode.INFERENCE_FAILED,
                ProcessingPhase.RUNNING_INFERENCE,
                "Detector stopped unexpectedly; the editor remains open. See local detection log.",
                dest,
            )
        save_failure(dest, error, returncode=result.returncode)
        raise error
    d = read(dest / "result.json")
    d["output_dir"] = Path(d["output_dir"])
    return ProcessImageResult(
        skeleton=load_sign_skeleton(Path(d["output_dir"])),
        components=ComponentStatus(**d.pop("components")),
        **{k: v for k, v in d.items() if k != "skeleton"},
    )


def save_failure(dest, error, **details):
    write(
        dest / "error.json",
        {
            "code": error.code.value,
            "phase": error.phase.value,
            "message": error.message,
            "path": str(error.path) if error.path is not None else None,
        },
    )
    write(
        dest / "status.json",
        {
            "status": "failed",
            "kind": "detection",
            "code": error.code.value,
            **details,
        },
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    a = p.parse_args()
    dest = Path(a.directory)
    write(dest / "status.json", {"status": "running", "kind": "detection"})
    try:
        d = read(dest / "job.json")
        request = ProcessImageRequest(**{k: d[k] for k in ProcessImageRequest.__dataclass_fields__})
        result = process_one_image(request)
        write(
            dest / "result.json",
            {
                "sample_id": result.sample_id,
                "output_dir": str(result.output_dir),
                "components": asdict(result.components),
                "backend": result.backend,
                "model_sha256": dict(result.model_sha256),
                "elapsed_ms": result.elapsed_ms,
                "completed_with_fallback": result.completed_with_fallback,
            },
        )
    except ProcessingError as error:
        save_failure(dest, error)
        print(str(error), file=sys.stderr)
        return 1
    except Exception:
        import traceback

        traceback.print_exc()
        save_failure(
            dest,
            ProcessingError(
                ProcessingErrorCode.INTERNAL_ERROR,
                ProcessingPhase.RUNNING_INFERENCE,
                "Unexpected detector error. See the local detection log.",
                dest,
            ),
        )
        return 1
    write(dest / "status.json", {"status": "complete", "kind": "detection"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
