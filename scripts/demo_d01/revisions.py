"""Local AI-result provenance and refinement ancestry; never infer missing geometry."""

from pathlib import Path

from .common import fingerprint, read, sha


def _job_dir(directory):
    path = Path(directory)
    for _ in range(3):
        if (path / "job.json").is_file():
            return path
        path = path.parent
    return None


def _origin(record, seen=None):
    seen = set() if seen is None else seen
    path = Path(record["path"])
    if str(path) in seen or len(seen) >= 12:
        return None
    seen.add(str(path))
    directory = _job_dir(record["directory"])
    if directory is None:
        manifest = path.with_suffix(path.suffix + ".manifest.json")
        if manifest.is_file():
            data = read(manifest)
            if data.get("sha256") == sha(path) and data.get("record"):
                return _origin(data["record"], seen)
        return None
    job = read(directory / "job.json")
    status = read(directory / "status.json")
    png = status.get("png")
    if not png or sha(directory / png) != sha(path):
        return None
    if job["kind"] == "generate":
        return directory, job
    if job["kind"] == "recover":
        source = Path(job["source_job"])
        original = read(source / "job.json")
        return (source, original) if original["kind"] == "generate" else None
    if job["kind"] == "trace":
        parent = job.get("provenance", {}).get("source_record")
        if parent and sha(Path(parent["path"])) == sha(path):
            return _origin(parent, seen)
    return None


def ai_result(records):
    """Only a real saved AI PNG (or its verified local conversion/export) can be refined."""
    try:
        record = next(r for r in records if Path(r["path"]).suffix.lower() == ".png")
        origin = _origin(record)
        if origin is None:
            return None
        directory, job = origin
        return {
            "record": dict(record), "directory": str(directory), "job": job,
            "result_directory": str(_job_dir(record["directory"]) or directory),
            "png_sha256": sha(Path(record["path"])),
        }
    except (StopIteration, OSError, ValueError, KeyError, TypeError):
        return None


def original_photo(result):
    job = result["job"]
    record = job.get("original_photo")
    if record is None:
        source = job.get("references_directory")
        expected = job.get("reference_hashes", {}).get("photo.png")
        if source and expected:
            record = {"path": str(Path(source) / "photo.png"), "sha256": expected}
    try:
        return record if record and sha(Path(record["path"])) == record["sha256"] else None
    except OSError:
        return None


def context(records, photo_identity):
    png = next((r for r in records if Path(r["path"]).suffix.lower() == ".png"), None)
    if png is None:
        return None
    try:
        return fingerprint({
            "photo": photo_identity, "path": png["path"], "png_sha256": sha(Path(png["path"])),
        })
    except OSError:
        return None


def result_records(directory):
    directory = Path(directory)
    job, state = read(directory / "job.json"), read(directory / "status.json")
    return [
        {"path": str(directory / state[field]),
         "label": label.replace("AI", "Refined") if job.get("mode") == "refine" else label,
         "directory": str(directory), "input_id": job.get("input_id")}
        for field, label in (("png", "AI PNG"), ("svg", "AI SVG"))
        if state.get(field) and (directory / state[field]).is_file()
    ]


def history(result):
    """Recover this illustration's parent comparisons from saved job metadata."""
    pairs, seen = [], set()
    while result and result["job"].get("mode") == "refine":
        directory = result["directory"]
        if directory in seen or len(seen) >= 32:
            break
        seen.add(directory)
        before = result["job"].get("parent_records", [])
        after = result_records(result.get("result_directory", directory))
        if not before or not after:
            break
        pairs.append({"before": before, "after": after})
        result = ai_result(before)
    return list(reversed(pairs))


def select_records(studio, records):
    if studio.jobs.busy:
        return
    if not records or any(not Path(r["path"]).is_file() for r in records):
        studio.task_note.setText("This version is no longer available at its saved location.")
        return
    studio.records = [dict(r) for r in records]
    index = next((i for i, r in enumerate(records) if Path(r["path"]).suffix == ".svg"), 0)
    studio.show_record(index)
    studio.refresh()
    studio.task_note.setText("Selected saved version. No generation request was made.")
