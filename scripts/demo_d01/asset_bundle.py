"""Package selected results using the existing fingerspelling-assets delivery tree."""

import csv
import hashlib
import io
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from .common import read, sha, svg_raster, validate_svg
from .video_pipeline.config import local_file


def _segment(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise ValueError(f"Enter a valid {name} (letters, digits, underscores or hyphens)")
    return value.lower()


def bundle(target, *, metadata, static=None, dynamic=None):
    """Export current selected versions only. Never invokes inference or a provider."""
    if not static and not dynamic:
        raise ValueError("Generate or open a complete result before exporting")
    language = metadata.get("language") or None
    letter = metadata.get("letter") or None
    hand = metadata.get("hand_dominance") or None
    version = _segment(metadata.get("asset_version", "v001"), "version")
    parts = [
        _segment(language or "unspecified", "language"),
        _segment(letter or "unlabelled", "letter"),
        _segment(hand or "unspecified", "hand"),
        version,
    ]
    if hand not in (None, "left", "right", "both"):
        raise ValueError("Choose left, right, both or unspecified")
    if not re.fullmatch(r"v\d{3,}", version):
        raise ValueError("Use a version such as v001")
    prefix = "/".join(("deliverables", *parts))
    stem = "-".join(parts[:3])
    files = {}
    entries = []

    def put(name, content, role, derived=(), technical=None):
        path = prefix + "/" + name
        files[path] = content
        entries.append(
            {
                "path": name,
                "format": Path(name).suffix[1:],
                "role": role,
                "asset_type": role
                if role in ("animated", "video", "poster", "preview")
                else "static",
                "sha256": hashlib.sha256(content).hexdigest(),
                "bytes": len(content),
                "license_spdx": None,
                "derived_from": list(derived),
                "source_ids": [],
                **({"technical": technical} if technical else {}),
            }
        )

    provenance = {"schema": "selected-asset-results/1", "static": None, "dynamic": None}
    if dynamic:
        dynamic = Path(dynamic)
        data = read(dynamic / "manifest.json")
        if (
            data.get("schema") != "ai-svg-keyframe-result/1"
            or data.get("status") != "complete"
            or not data.get("video")
        ):
            raise ValueError("Choose a completed dynamic SVG / MP4 result")
        animated = local_file(dynamic, data["svg"])
        validate_svg(animated)
        put(f"animated-svg/{stem}-animated.svg", animated.read_bytes(), "animated")
        put(
            f"mp4/{stem}-video.mp4",
            local_file(dynamic, data["video"]).read_bytes(),
            "video",
            [f"animated-svg/{stem}-animated.svg"],
        )
        poster = local_file(dynamic, data["png"])
        frames = read(dynamic / "frame-checks.json")
        if not frames:
            raise ValueError("Dynamic result is missing its source SVG frames")
        last = frames[-1]
        poster_svg = local_file(dynamic, last["svg"])
        if sha(poster_svg) != last["svg_sha256"]:
            raise ValueError("The saved SVG keyframe changed")
        with Image.open(poster) as image:
            poster_image = svg_raster(poster_svg, image.size)
        output = io.BytesIO()
        poster_image.save(output, "PNG")
        put(f"poster/{stem}-poster.png", output.getvalue(), "poster",
            [f"animated-svg/{stem}-animated.svg"],
            {"width": poster_image.width, "height": poster_image.height,
             "transparent_background": True, "poster_time_seconds": last.get("source_time_s")})
        provenance["dynamic"] = {
            "manifest_sha256": sha(dynamic / "manifest.json"),
            "settings": data["settings"],
            "duration_s": data.get("duration_s"),
            "verification": data.get("verification"),
            "limitations": data.get("limitations", []),
            "poster": {"svg_sha256": sha(poster_svg),
                       "original_png_sha256": sha(poster),
                       "source_time_s": last.get("source_time_s")},
        }
        if not static:
            static = {"svg": poster_svg, "png": poster}

    selected_video_frame = static.get("video_frame_source")
    svg, png = Path(static["svg"]), Path(static["png"])
    validate_svg(svg)
    put(f"svg/{stem}-static.svg", svg.read_bytes(), "static_master")
    put(f"png/original/{stem}-static.png", png.read_bytes(), "selected_png")
    for size in (256, 512, 1024):
        canvas = svg_raster(svg, (size, size))
        output = io.BytesIO()
        canvas.save(output, "PNG")
        put(
            f"png/{size}/{stem}-static.png", output.getvalue(), "raster_derivative",
            [f"svg/{stem}-static.svg"],
            {"width": size, "height": size, "transparent_background": True},
        )
    with Image.open(png) as image:
        rgba = svg_raster(svg, image.size)
    rgb = Image.new("RGBA", rgba.size, "white")
    rgb.alpha_composite(rgba)
    output = io.BytesIO()
    rgb.convert("RGB").save(output, "JPEG", quality=95)
    put(
        f"jpeg/{stem}-preview.jpg", output.getvalue(), "preview",
        [f"svg/{stem}-static.svg"],
        {"width": rgb.width, "height": rgb.height, "background_color": "#ffffff"},
    )
    provenance["static"] = {
        "svg_sha256": sha(svg),
        "png_sha256": sha(png),
        "source": "selected_static_result"
        if not dynamic or metadata.get("static_selected")
        else "dynamic_last_svg_and_poster",
    }
    if selected_video_frame:
        provenance["static"]["selected_video_frame"] = selected_video_frame
        provenance["static"]["source"] = "user_selected_video_svg_frame"
    manifest = {
        "schema_version": "1.0",
        "asset_id": stem,
        "asset_version": version,
        "language": language,
        "letter": letter,
        "hand_dominance": hand,
        "variant": None,
        "status": "draft",
        "publication_ready": False,
        "packaging": {
            "mode": "EXPORT_SELECTED_RESULTS",
            "packaged_at": datetime.now(timezone.utc).isoformat(),
            "shared_schema_validation": "not_run",
        },
        "production": {
            "pipeline_version": "video-static-dynamic-workspace-v1",
            "code_commit": None,
            "pose_dataset_version": None,
            "ai_used": None,
            "ai_model": None,
        },
        "review": {
            "internal": {"status": "pending", "record_id": None},
            "consultant": {"status": "pending", "record_id": None},
            "organisation": {"status": "pending", "record_id": None},
        },
        "evidence_locations": {
            "source_manifest": f"provenance/{stem}/{version}/source-manifest.json"
        },
        "files": entries,
    }
    files[prefix + "/manifest.json"] = json.dumps(manifest, indent=2, ensure_ascii=False).encode()
    files[f"provenance/{stem}/{version}/source-manifest.json"] = json.dumps(
        provenance, indent=2
    ).encode()
    files["catalog.json"] = json.dumps(
        {
            "schema_version": "1.0",
            "assets": [
                {"asset_id": stem, "version": version, "manifest": prefix + "/manifest.json"}
            ],
        },
        indent=2,
    ).encode()
    index = io.StringIO(newline="")
    writer = csv.writer(index)
    writer.writerow(
        [
            "path",
            "language",
            "letter",
            "hand",
            "variant",
            "license_spdx",
            "consultant_sign_off",
            "pipeline_version",
            "pose_dataset_version",
            "sha256",
        ]
    )
    for entry in entries:
        writer.writerow(
            [
                prefix + "/" + entry["path"],
                language,
                letter,
                hand,
                "",
                "",
                "pending",
                manifest["production"]["pipeline_version"],
                "",
                entry["sha256"],
            ]
        )
    files["asset-index.csv"] = index.getvalue().encode("utf-8")
    files["README.md"] = (
        b"# Fingerspelling assets\n\nSelected static / dynamic result versions. Draft; publication "
        b"and language review pending. Unknown metadata stays null. PNG/JPEG are raster assets; "
        b"SVG can use currentColor. Selected source PNG is preserved in png/original. "
        b"Sized PNGs and the motion poster are transparent SVG renders. JPEG uses white. "
        b"Static and dynamic selections may use different frames or versions; their "
        b"provenance is recorded independently. Original PNG sources may retain white. "
        b"This archive excludes API credentials and licensed MANO runtime/model files.\n"
    )
    files["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(content).hexdigest()}  {name}\n"
        for name, content in sorted(files.items())
    ).encode()
    target = Path(target)
    if target.exists():
        raise ValueError("Choose a new ZIP filename; existing packages are retained")
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".zip", delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for name, content in sorted(files.items()):
                archive.writestr("fingerspelling-assets/" + name, content)
        # Link is exclusive, so a racing export cannot overwrite an existing ZIP.
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return manifest
