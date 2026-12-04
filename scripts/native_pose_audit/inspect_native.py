"""Read the untouched native Blender rig, including controls, constraints and weights."""

import hashlib
import json
import sys
from pathlib import Path

import bpy

out = Path(sys.argv[sys.argv.index("--") + 1])
out.mkdir(parents=True, exist_ok=True)


def plain(x):
    if isinstance(x, (str, bool, int, float)) or x is None:
        return x
    if hasattr(x, "name"):
        return {"name": x.name, "type": type(x).__name__}
    try:
        return [plain(v) for v in x]
    except TypeError:
        return str(x)


def properties(x):
    d = {}
    for p in x.bl_rna.properties:
        if p.identifier == "rna_type" or p.type == "COLLECTION":
            continue
        try:
            d[p.identifier] = plain(getattr(x, p.identifier))
        except Exception:
            pass
    return d


record = {
    "blender": bpy.app.version_string,
    "original_file": bpy.data.filepath,
    "original_sha256": hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
    "objects": {},
}
for name in ["Hand_Left", "Hand_Right", "Hand.L", "Hand.R"]:
    o = bpy.data.objects[name]
    data = {
        "type": o.type,
        "matrix_world": plain(o.matrix_world),
        "modifiers": [properties(m) for m in o.modifiers],
    }
    if o.type == "ARMATURE":
        data["bones"] = [
            {
                "name": p.name,
                "parent": p.parent.name if p.parent else None,
                "rest_matrix": plain(p.bone.matrix_local),
                "matrix_basis": plain(p.matrix_basis),
                "posed_matrix": plain(p.matrix),
                "rotation_mode": p.rotation_mode,
                "lock_rotation": plain(p.lock_rotation),
                "lock_location": plain(p.lock_location),
                "use_deform": p.bone.use_deform,
                "constraints": [properties(c) for c in p.constraints],
                "custom_properties": {k: plain(v) for k, v in p.items()},
                "custom_shape": plain(p.custom_shape),
            }
            for p in o.pose.bones
        ]
        data["drivers"] = (
            [] if not o.animation_data else [properties(d) for d in o.animation_data.drivers]
        )
    else:
        data.update(
            base_vertices=len(o.data.vertices),
            base_faces=len(o.data.polygons),
            shape_keys=None if not o.data.shape_keys else list(o.data.shape_keys.key_blocks.keys()),
            vertex_groups=[g.name for g in o.vertex_groups],
            weights=[
                [(o.vertex_groups[g.group].name, g.weight) for g in v.groups]
                for v in o.data.vertices
            ],
        )
    record["objects"][name] = data
(out / "native-audit.json").write_text(json.dumps(record, indent=2), encoding="utf8")
print("AUDIT_COMPLETE")
