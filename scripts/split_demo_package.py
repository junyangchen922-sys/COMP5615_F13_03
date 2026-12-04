"""Split an already tested onedir ZIP into Git-friendly, checksummed parts."""

import argparse
import hashlib
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    if any(args.destination.glob("demo.zip.part*")):
        parser.error("Destination already contains package parts; use an empty directory.")
    parts = []
    digest = hashlib.sha256()
    with args.archive.open("rb") as archive:
        while chunk := archive.read(45 * 1024 * 1024):
            name = f"demo.zip.part{len(parts) + 1:03d}"
            (args.destination / name).write_bytes(chunk)
            digest.update(chunk)
            parts.append(
                {"name": name, "bytes": len(chunk), "sha256": hashlib.sha256(chunk).hexdigest()}
            )
    manifest = {
        "platform": "Windows x64",
        "source_commit": args.source_commit,
        "archive_sha256": digest.hexdigest(),
        "archive_bytes": args.archive.stat().st_size,
        "parts": parts,
    }
    (args.destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
