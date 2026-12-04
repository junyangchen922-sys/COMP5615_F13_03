"""Auditable metadata for independent Phase 1 exports; never alters SVG geometry."""

from __future__ import annotations

import json
import time
from pathlib import Path
from xml.etree import ElementTree as ET


def attach_manifest(dest, exports, diagnostics, label):
    start = time.perf_counter()
    dest = Path(dest)
    context = dict(diagnostics.get("phase1", {}))
    context.update(route=label, case=dest.parent.parent.name, publication_ready=False)
    if label == "C":
        context.update(
            full_pose_file="../../C-solutions.json", raw_observations_file="../../observations"
        )
    manifest = {
        "schema": "phase1-render-manifest/1.0",
        "phase1": context,
        "parent_case_manifest": "../../manifest.json",
        "exports": exports,
        "pose_fit_accepted": all(
            s == "accepted_with_ambiguity" for s in context.get("solve_status", {}).values()
        )
        if label == "C"
        else None,
        "pose_fit_acceptance_is_not_visual_acceptance": True,
        "publication_ready": False,
        "default_export_unchanged": True,
        "visibility_serialization": "direct-visible-vector-fragments",
        "uses_diagnostic_svg_fallback": False,
    }
    for result in exports.values():
        if result.get("file") is None:
            continue
        path = dest / result["file"]
        root = ET.fromstring(path.read_text(encoding="utf8"))
        before = [
            (e.tag, tuple(sorted(e.attrib.items())), e.text)
            for e in root.iter()
            if not e.tag.endswith("metadata")
        ]
        element = next(e for e in root.iter() if e.tag.endswith("metadata"))
        data = json.loads(element.text)
        data.update(phase1=context, manifest="manifest.json", publication_ready=False)
        element.text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        after = [
            (e.tag, tuple(sorted(e.attrib.items())), e.text)
            for e in root.iter()
            if not e.tag.endswith("metadata")
        ]
        assert before == after, "Metadata must not modify drawing nodes"
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf8")
    (dest / "manifest.json").write_text(
        json.dumps(manifest, indent=2, allow_nan=False), encoding="utf8"
    )
    return time.perf_counter() - start
