"""Attach auditable experiment identity to every actual SVG; geometry unchanged."""

from depth import *
from xml.etree import ElementTree as ET

P = OUTPUT
for manifest in (
    list(P.glob("fixed/*/manifest.json"))
    + list(P.glob("real/*/*/manifest.json"))
    + list(P.glob("native-defect/*/*/manifest.json"))
):
    d = read(manifest)
    folder = manifest.parent
    for style, row in d["exports"].items():
        if row["status"] != "strict-exported":
            continue
        f = folder / (style + ".svg")
        root = ET.fromstring(f.read_text(encoding="utf8"))
        md = next(e for e in root.iter() if e.tag.endswith("metadata"))
        record = json.loads(md.text)
        identity = d["identity"]
        record.update(
            publication_ready=False,
            manifest="manifest.json",
            experiment_identity=identity,
            pose_sha256=sha(folder / "pose.npz"),
            default_changed=False,
            visual_accepted=False,
            curve_resource=os.path.relpath(P / "standard-curves.json", folder).replace("\\", "/"),
            texture_enabled=style == "old-final"
            or (style == "final" and not identity.startswith("native-defect")),
            input_kind="real-photo-derived"
            if identity.startswith("real/")
            else "native-complete-pose-rendering-isolation",
        )
        if style == "final" and not identity.startswith("native-defect"):
            record["illustration"]["texture_policy"] = (
                "asset-bound standard curves; local facing + combined depth; explicit missing curves"
            )
        record["illustration"]["finger_width"] = "fixed-shape; no per-segment scale fitting"
        record["illustration"]["palm_roots"] = "authored-parent-FK-offsets"
        record["detail_resource_applied"] = style == "final" and not identity.startswith(
            "native-defect"
        )
        if identity.startswith("real/"):
            record["input_audit"] = "../input-audit.json"
        if identity.startswith("native-defect"):
            record["native_mesh_provenance"] = "../../manifest.json"
        md.text = json.dumps(record, sort_keys=True)
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        f.write_text(ET.tostring(root, encoding="unicode"), encoding="utf8")
        row["sha256"] = sha(f)
    d["code_sha256"] = {
        p.name: sha(p) for p in (ROOT / "scripts/pose_depth_illustration").glob("*.py")
    }
    manifest.write_text(json.dumps(d, indent=2), encoding="utf8")
