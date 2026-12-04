"""Subprocess jobs: no UI thread rendering/solving, no automatic API retries."""

import argparse
import sys
import time
from pathlib import Path

from .common import ROOT, VERSION, read, setup_imports, sha, validate_svg, write

setup_imports()


class VectorizationRejected(ValueError):
    """Frozen vectorizer rejected its candidate; not a successful SVG."""


def trace_png(source, dest, provenance):
    # Script-local imports are isolated to this child process; frozen algorithms unchanged.
    sys.path.insert(0, str(ROOT / "scripts/mano_m02"))
    from smooth_trace import trace

    config = read(ROOT / "scripts/mano_m02/trace-v04.json")
    from .ink_background import prepare_ink

    trace_source, background = prepare_ink(
        source, dest.with_name(dest.name + "-background"), config["threshold"]
    )
    if background:
        provenance = {**provenance, "background_separation": background}
    try:
        trace(trace_source, dest, config, provenance)
    except ValueError as exc:
        if (dest / "rejection.json").is_file():
            raise VectorizationRejected("SVG structure check rejected the candidate") from exc
        raise
    if not (dest / "final.svg").is_file():
        from .vectorization import recover

        try:
            recover(dest, trace_source, provenance)
        except (ValueError, OSError, RuntimeError) as exc:
            write(
                dest / "recovery-rejection.json",
                {
                    "error_type": type(exc).__name__,
                    "reason": str(exc),
                    "publication_ready": False,
                },
            )
            raise VectorizationRejected(
                "Both smooth and conservative boundary candidates failed; PNG retained"
            ) from exc
    validate_svg(dest / "final.svg")
    return dest / "final.svg"


def vectorization_summary(svg):
    manifest = read(Path(svg).parent / "manifest.json")
    return {
        "vectorizer_version": manifest.get("experiment"),
        "vector_boundary_fallback": manifest.get("status")
        == "vectorized_boundary_fallback_review_pending",
        "conservative_boundary_count": len(manifest.get("conservative_contours", [])),
    }


def run(dest):
    import numpy as np
    from PySide6.QtWidgets import QApplication

    from cv_experiment.schema3 import load_sign_skeleton

    qt_app = QApplication.instance() or QApplication([])
    assert qt_app is not None
    job = read(dest / "job.json")
    kind = job["kind"]
    write(dest / "status.json", {"status": "running", "kind": kind})
    start = time.perf_counter()
    if kind == "preview":
        sk = load_sign_skeleton(dest / "targets")
        if job.get("backend") == "hamer_mano":
            from .mano_bridge import preview as mano_preview

            result = mano_preview(dest, job, sk)
            result.update(
                seconds=time.perf_counter() - start,
                input_id=job.get("input_id"),
                publication_ready=False,
            )
            write(dest / "status.json", result)
            return
        from .geometry import preview

        asset, meshes, actual, transforms, scales, poses, di = preview(sk, job.get("scales"))
        arrays = {"transforms": transforms}
        for i, m in enumerate(meshes):
            arrays[f"vertices_{i}"] = m.vertices
            arrays[f"faces_{i}"] = m.faces
        np.savez_compressed(dest / "meshes.npz", **arrays)
        write(
            dest / "pose.json",
            {
                "schema": VERSION,
                "asset_version": asset.asset_version,
                "scales": scales,
                "complete_poses": poses,
                "diagnostics": di,
                "publication_ready": False,
            },
        )
        manifest_path = ROOT / "hand-assets" / asset.asset_version / "asset_manifest.json"
        result = {
            "status": "complete",
            "mesh": "meshes.npz",
            "pose": "pose.json",
            "asset_version": asset.asset_version,
            "asset_manifest_sha256": sha(manifest_path),
            "scales": scales,
            "diagnostics": di,
        }
    elif kind == "references":
        from fingerspelling_asset_generator.mesh_deform import DeformedHandMesh

        from .rendering import render

        source = Path(job["preview_directory"])
        review_required = (
            (source / "status.json").is_file()
            and read(source / "status.json").get("geometry_accepted") is False
        )
        if (
            sha(source / "meshes.npz") != job["mesh_sha256"]
            or sha(source / "pose.json") != job["pose_sha256"]
        ):
            raise ValueError("Frozen preview changed")
        a = np.load(source / "meshes.npz", allow_pickle=False)
        # No topology-specific semantic anchors are transferred.
        meshes = [
            DeformedHandMesh(a[f"vertices_{i}"], a[f"faces_{i}"])
            for i in range(sum(k.startswith("vertices_") for k in a.files))
        ]
        path = render(meshes, job["camera"], dest, {**job, "geometry_review_required": review_required})
        result = {
            "status": "complete",
            "svg": path.name,
            "png": "structure.png",
            "shaded": "shaded.png",
            "geometry_review_required": review_required,
        }
    elif kind == "trace":
        source = dest / "original.png"
        if sha(source) != job["png_sha256"]:
            raise ValueError("Input PNG changed")
        write(dest / "status.json", {"status": "running", "kind": kind, "phase": "vectorizing"})
        try:
            svg = trace_png(source, dest / "trace", job)
            result = {
                "status": "complete",
                "svg": str(svg.relative_to(dest)),
                "png": "original.png",
                **vectorization_summary(svg),
            }
        except (ValueError, OSError, RuntimeError) as exc:
            result = {
                "status": "png_ready_vector_failed",
                "png": "original.png",
                "vector_error": "structure_rejected"
                if isinstance(exc, VectorizationRejected)
                else "conversion_failed",
            }
    elif kind == "generate":
        from .generation import generate

        result = generate(dest, job)
    elif kind == "recover":
        from .generation import recover

        result = recover(dest, job)
    else:
        raise ValueError("Unknown job type")
    result.update(
        {
            "seconds": time.perf_counter() - start,
            "input_id": job.get("input_id"),
            "publication_ready": False,
        }
    )
    write(dest / "status.json", result)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    a = p.parse_args()
    dest = Path(a.directory)
    try:
        run(dest)
    except Exception as exc:
        # Remote errors/URLs/keys never enter user-visible logs. Local details limited to type.
        write(
            dest / "status.json",
            {
                "status": "failed",
                "error_type": type(exc).__name__,
                "message": (
                    str(exc)
                    if read(dest / "job.json").get("backend") == "hamer_mano"
                    else (
                        "Task failed; prior valid preview/results are retained. "
                        "See local diagnostics."
                    )
                ),
                "publication_ready": False,
            },
        )
        if read(dest / "job.json")["kind"] not in ("generate", "recover"):
            import traceback

            (dest / "local-error.txt").write_text(traceback.format_exc(), encoding="utf8")
        print(type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
