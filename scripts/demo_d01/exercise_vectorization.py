"""Offline recovery/regression exercise on explicit existing PNG files. No API calls."""

import argparse
import shutil
from pathlib import Path

from .common import new_job, read, setup_imports, sha, validate_svg, write


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    setup_imports()
    from PySide6.QtWidgets import QApplication

    from .worker import run

    app = QApplication.instance() or QApplication([])
    assert app is not None
    records = []
    for image in args.image:
        before = sha(image)
        job = new_job(args.output, "trace", {"input_id": None, "png_sha256": before})
        shutil.copyfile(image, job / "original.png")
        run(job)
        status = read(job / "status.json")
        record = {"source": str(image), "source_sha256": before, "job": str(job), **status}
        assert sha(image) == before
        if status["status"] == "complete":
            svg = job / status["svg"]
            validate_svg(svg)
            if args.browser:
                from scripts.g01b.review import browser_check

                record["browser"] = browser_check(svg, job / "browser")
        records.append(record)
        print(image.name, status["status"], status["seconds"], flush=True)
    write(args.output / "verification.json", {"real_api_requests": 0, "results": records})
    if not all(r["status"] == "complete" for r in records):
        raise RuntimeError("Some PNGs could not be safely converted; see saved records")


if __name__ == "__main__":
    main()
