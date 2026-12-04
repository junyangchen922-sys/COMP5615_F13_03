"""Read-only native .blend inventory; run Blender with --disable-autoexec.

No modifier application, renaming, sculpting, subdivision or posing is performed.
Pose controls must be interpreted from this audit before a native deformation test.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import bmesh
import bpy


def matrix(value):
    return [list(row) for row in value]


def rna_values(value):
    result = {}
    for prop in value.bl_rna.properties:
        if prop.identifier == "rna_type" or prop.type == "COLLECTION":
            continue
        try:
            field = getattr(value, prop.identifier)
            if prop.type == "POINTER":
                result[prop.identifier] = getattr(field, "name", None)
            elif getattr(prop, "is_array", False):
                result[prop.identifier] = list(field)
            elif isinstance(field, (str, bool, int, float)) or field is None:
                result[prop.identifier] = field
            elif isinstance(field, set):
                result[prop.identifier] = sorted(field)
        except (AttributeError, TypeError, RuntimeError):
            result[prop.identifier] = "<unreadable>"
    return result


def animation(owner):
    data = owner.animation_data
    if not data:
        return {}
    return {
        "action": data.action.name if data.action else None,
        "nla_tracks": [t.name for t in data.nla_tracks],
        "drivers": [
            {
                "path": c.data_path,
                "index": c.array_index,
                "type": c.driver.type,
                "expression": c.driver.expression,
                "is_valid": c.driver.is_valid,
                "variables": [
                    {
                        "name": v.name,
                        "type": v.type,
                        "targets": [
                            {
                                "id": getattr(t.id, "name", None),
                                "data_path": t.data_path,
                                "bone_target": t.bone_target,
                                "transform_type": t.transform_type,
                                "transform_space": t.transform_space,
                            }
                            for t in v.targets
                        ],
                    }
                    for v in c.driver.variables
                ],
            }
            for c in data.drivers
        ],
    }


def inventory(obj):
    item = {
        "name": obj.name,
        "type": obj.type,
        "parent": obj.parent.name if obj.parent else None,
        "matrix_world": matrix(obj.matrix_world),
        "scale": list(obj.scale),
        "dimensions": list(obj.dimensions),
        "constraints": [rna_values(c) for c in obj.constraints],
        "modifiers": [rna_values(m) for m in obj.modifiers],
        "animation": animation(obj),
        "custom_properties": {k: str(obj[k]) for k in obj.keys()},
    }
    if obj.type == "ARMATURE":
        item["pose_position"] = obj.data.pose_position
        item["bones"] = [
            {
                "name": b.name,
                "parent": b.parent.name if b.parent else None,
                "deform": b.use_deform,
                "head_local": list(b.head_local),
                "tail_local": list(b.tail_local),
                "matrix_local": matrix(b.matrix_local),
                "inherit_scale": b.inherit_scale,
                "inherit_rotation": b.use_inherit_rotation,
                "bbone_segments": b.bbone_segments,
                "bbone_settings": rna_values(b),
                "pose_matrix": matrix(obj.pose.bones[b.name].matrix),
                "pose_basis": matrix(obj.pose.bones[b.name].matrix_basis),
                "rotation_mode": obj.pose.bones[b.name].rotation_mode,
                "constraints": [rna_values(c) for c in obj.pose.bones[b.name].constraints],
            }
            for b in obj.data.bones
        ]
    if obj.type == "MESH":
        mesh = obj.data
        bm = bmesh.new()
        bm.from_mesh(mesh)
        item["topology"] = {
            "vertices": len(mesh.vertices),
            "polygons": len(mesh.polygons),
            "boundary_edges": sum(e.is_boundary for e in bm.edges),
            "nonmanifold_nonboundary_edges": sum(
                not e.is_manifold and not e.is_boundary for e in bm.edges
            ),
            "zero_area_faces": sum(f.calc_area() < 1e-12 for f in bm.faces),
            "loose_vertices": sum(not v.link_edges for v in bm.verts),
            "self_intersection": "not measured; requires pose-aware narrow-phase assessment",
        }
        bm.free()
        group_names = {g.index: g.name for g in obj.vertex_groups}
        weights = [{group_names[g.group]: g.weight for g in v.groups} for v in mesh.vertices]
        item["vertex_groups"] = list(group_names.values())
        item["weights"] = weights
        item["weight_summary"] = {
            "unweighted_vertices": sum(not w or sum(w.values()) < 1e-8 for w in weights),
            "max_influences": max((len(w) for w in weights), default=0),
            "max_mass_lost_by_naive_top4": max(
                (sum(sorted(w.values(), reverse=True)[4:]) for w in weights), default=0
            ),
        }
        item["shape_keys"] = (
            []
            if not mesh.shape_keys
            else [
                {
                    "name": k.name,
                    "value": k.value,
                    "relative_key": k.relative_key.name if k.relative_key else None,
                }
                for k in mesh.shape_keys.key_blocks
            ]
        )
        item["shape_key_animation"] = animation(mesh.shape_keys) if mesh.shape_keys else {}
        item["materials"] = [m.name if m else None for m in mesh.materials]
    return item


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if args.output.exists():
        raise RuntimeError("Refusing to overwrite audit: " + str(args.output))
    source = Path(bpy.data.filepath)
    if not source.is_file():
        raise RuntimeError("Load the original .blend before running this audit")
    args.output.mkdir(parents=True)
    texts = []
    for index, block in enumerate(bpy.data.texts):
        body = block.as_string()
        filename = f"text-{index:03d}.txt"
        (args.output / filename).write_text(body, encoding="utf8")
        texts.append(
            {
                "name": block.name,
                "file": filename,
                "use_module": block.use_module,
                "sha256": hashlib.sha256(body.encode()).hexdigest(),
            }
        )
    report = {
        "schema": "native-hand-rig-audit/1.0",
        "source": str(source),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "blender_version": bpy.app.version_string,
        "autoexec_enabled": bpy.context.preferences.filepaths.use_scripts_auto_execute,
        "autoexec_fail": getattr(bpy.app, "autoexec_fail", None),
        "autoexec_fail_message": getattr(bpy.app, "autoexec_fail_message", None),
        "scene": bpy.context.scene.name,
        "units": rna_values(bpy.context.scene.unit_settings),
        "frame": bpy.context.scene.frame_current,
        "objects": [inventory(o) for o in bpy.data.objects],
        "embedded_texts": texts,
        "libraries": [{"name": x.name, "filepath": x.filepath} for x in bpy.data.libraries],
        "images": [
            {"name": x.name, "filepath": x.filepath, "packed": bool(x.packed_file)}
            for x in bpy.data.images
        ],
        "limitations": [
            "Inventory only: native open/fist deformation has not been visually validated.",
            "An invalid driver under disabled autoexec is not evidence of bad source geometry.",
            "No embedded license text does not mean the webpage license was disproved.",
            "Auxiliary bones, B-Bones, preserve-volume and correctives need equivalence checks.",
        ],
    }
    (args.output / "audit.json").write_text(
        json.dumps(report, indent=2, default=list), encoding="utf8"
    )
    print("AUDIT_SAVED", args.output, "objects", len(report["objects"]), flush=True)


if __name__ == "__main__":
    main()
