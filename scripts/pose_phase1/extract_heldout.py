"""Phase 1 held-out native fixtures; derived from the frozen Phase 0 extractor.
Never loaded by the Demo. Native constraints / Multires remain enabled.
"""

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

OUT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
OUT.mkdir(parents=True, exist_ok=False)
PAIRS = [("left", "L", "Hand.L", "Hand_Left"), ("right", "R", "Hand.R", "Hand_Right")]
NAMES = {
    "Bone.020": "forearm",
    "Bone.016": "hand",
    "Bone.012": "palm_index",
    "Bone": "f_index.01",
    "Bone.001": "f_index.02",
    "Bone.002": "f_index.03",
    "Bone.013": "palm_middle",
    "Bone.003": "f_middle.01",
    "Bone.004": "f_middle.02",
    "Bone.005": "f_middle.03",
    "Bone.014": "palm_ring",
    "Bone.006": "f_ring.01",
    "Bone.007": "f_ring.02",
    "Bone.008": "f_ring.03",
    "Bone.015": "palm_pinky",
    "Bone.009": "f_pinky.01",
    "Bone.010": "f_pinky.02",
    "Bone.011": "f_pinky.03",
    "Bone.021": "palm_thumb",
    "Bone.017": "thumb.01",
    "Bone.018": "thumb.02",
    "Bone.019": "thumb.03",
}


def basis(arm):
    world = arm.matrix_world
    b = arm.data.bones
    wrist = world @ b["Bone.016"].head_local
    middle = world @ b["Bone.003"].head_local
    across = world @ b["Bone"].head_local - world @ b["Bone.009"].head_local
    y = (middle - wrist).normalized()
    x = (across - y * across.dot(y)).normalized()
    z = x.cross(y).normalized()
    scale = 0.085 / (middle - wrist).length
    c = Matrix.Identity(4)
    for i, axis in enumerate((x, y, z)):
        for j in range(3):
            c[i][j] = axis[j] * scale
        c[i][3] = -axis.dot(wrist) * scale
    return c


bases = {side: basis(bpy.data.objects[a]) for side, _, _, a in PAIRS}
originals = {
    a: {p.name: p.matrix_basis.copy() for p in bpy.data.objects[a].pose.bones}
    for _, _, _, a in PAIRS
}
records = {}
# Keep all native modifiers and constraints when evaluating original, open and fist.
for pose_name in ("open", "heldout-asymmetric", "heldout-pinch"):
    for _side, _suffix, _mesh_name, arm_name in PAIRS:
        arm = bpy.data.objects[arm_name]
        arm.data.pose_position = "POSE"
        for pb in arm.pose.bones:
            pb.matrix_basis = (
                originals[arm_name][pb.name] if pose_name == "original" else Matrix.Identity(4)
            )
        if pose_name in ("flex25", "flex45", "fist"):
            for name in ("index control", "Major control", "Ring control", "Pinky control"):
                pb = arm.pose.bones[name]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler[0] = math.radians(
                    {"flex25": 25, "flex45": 45, "fist": 65}[pose_name]
                )
            # Thumb has no control helper. Explicit shared local rotations, not E tuning.
            for name, angle in [("Bone.017", 20), ("Bone.018", 35), ("Bone.019", 45)]:
                pb = arm.pose.bones[name]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler[0] = math.radians(angle)
        if pose_name == "twist30":
            pb = arm.pose.bones["Bone.002"]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler[1] = math.radians(30)
        if pose_name.startswith("heldout-"):
            # Evaluation-only recipes. Neither their names nor these rotations are
            # passed to C. Solver parameters were locked before these were exported.
            asymmetric = pose_name == "heldout-asymmetric"
            control_angles = (15, 37, 63, 82) if asymmetric else (42, 8, 56, 72)
            for name, angle in zip(
                ("index control", "Major control", "Ring control", "Pinky control"),
                control_angles,
                strict=True,
            ):
                pb = arm.pose.bones[name]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler[0] = math.radians(angle)
            for name, angle in zip(
                ("Bone", "Bone.003", "Bone.006", "Bone.009"), (6, -5, 4, -3), strict=True
            ):
                pb = arm.pose.bones[name]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler[2] = math.radians(angle)
            sign = 1 if _side == "left" else -1
            thumb = (
                ((0, 0, 0), (10, 0, 0), (20, 0, 0), (15, 0, 0))
                if asymmetric
                else (
                    (25, 20 * sign, 25 * sign),
                    (30, -10 * sign, 8 * sign),
                    (42, 0, 0),
                    (26, 0, 0),
                )
            )
            for name, angles in zip(
                ("Bone.021", "Bone.017", "Bone.018", "Bone.019"), thumb, strict=True
            ):
                pb = arm.pose.bones[name]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = tuple(math.radians(a) for a in angles)
        arm.update_tag()
    bpy.context.view_layer.update()
    if pose_name in ("fist", "opposition"):
        # A reproducible opposition preset: preserve all native bone lengths.
        # The four finger controls remain active. This is a rig exercise, not a letter.
        for side, _suffix, _mesh_name, arm_name in PAIRS:
            arm = bpy.data.objects[arm_name]
            c = bases[side]
            canonical_from_arm = c @ arm.matrix_world
            head = canonical_from_arm @ arm.data.bones["Bone.021"].head_local
            sign = 1 if side == "left" else -1
            goals = [
                (0.026, 0.026, 0.006),
                (0.036, 0.046, 0.020),
                (0.025, 0.074, 0.053),
                (0.008, 0.078, 0.056),
            ]
            for name, goal in zip(
                ("Bone.021", "Bone.017", "Bone.018", "Bone.019"), goals, strict=True
            ):
                bone = arm.data.bones[name]
                rest_head = canonical_from_arm @ bone.head_local
                rest_tail = canonical_from_arm @ bone.tail_local
                desired = Vector((goal[0], goal[1], goal[2] * sign)) - head
                tail = head + desired.normalized() * (rest_tail - rest_head).length
                rotation = (rest_tail - rest_head).rotation_difference(tail - head).to_matrix()
                transform = rotation.to_4x4()
                transform.translation = head - rotation @ rest_head
                arm.pose.bones[name].matrix = (
                    canonical_from_arm.inverted()
                    @ transform
                    @ canonical_from_arm
                    @ bone.matrix_local
                )
                bpy.context.view_layer.update()
                head = canonical_from_arm @ arm.pose.bones[name].tail
    dg = bpy.context.evaluated_depsgraph_get()
    for side, suffix, mesh_name, arm_name in PAIRS:
        obj = bpy.data.objects[mesh_name]
        arm = bpy.data.objects[arm_name]
        ev = obj.evaluated_get(dg)
        mesh = ev.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
        mesh.calc_loop_triangles()
        c = bases[side]
        verts = np.array(
            [list(c @ obj.matrix_world @ v.co) for v in mesh.vertices], dtype=np.float64
        )
        faces = np.array([list(t.vertices) for t in mesh.loop_triangles], dtype=np.int64)
        weights = np.zeros((len(verts), len(NAMES)))
        group_names = {g.index: g.name for g in obj.vertex_groups}
        for v in mesh.vertices:
            for g in v.groups:
                name = group_names[g.group]
                if name in NAMES:
                    weights[v.index, list(NAMES).index(name)] = g.weight
                elif g.weight > 1e-8:
                    raise RuntimeError("Unmapped weighted bone " + name)
        if np.any(weights.sum(axis=1) < 1e-8):
            raise RuntimeError("Missing evaluated weights")
        weights /= weights.sum(axis=1)[:, None]
        transforms = []
        for name in NAMES:
            t = (
                c
                @ arm.matrix_world
                @ arm.pose.bones[name].matrix
                @ arm.data.bones[name].matrix_local.inverted()
                @ arm.matrix_world.inverted()
                @ c.inverted()
            )
            transforms.append(np.array(t))
        np.savez_compressed(
            OUT / f"{side}-{pose_name}.npz",
            vertices=verts,
            faces=faces,
            weights=weights,
            transforms=transforms,
        )
        if pose_name == "open":
            bones = []
            for name, target in NAMES.items():
                bone = arm.data.bones[name]
                bones.append(
                    {
                        "source": name,
                        "name": target + "." + suffix,
                        "parent": NAMES.get(bone.parent.name) + "." + suffix
                        if bone.parent and bone.parent.name in NAMES
                        else None,
                        "rest_axes": list(
                            map(
                                list,
                                (c @ arm.matrix_world @ bone.matrix_local).to_3x3().normalized(),
                            )
                        ),
                        "rest_head": list(c @ arm.matrix_world @ bone.head_local),
                        "rest_tail": list(c @ arm.matrix_world @ bone.tail_local),
                    }
                )
            records[side] = {
                "bones": bones,
                "canonical_from_world": list(map(list, c)),
                "armature_world": list(map(list, arm.matrix_world)),
                "vertices": len(verts),
                "triangles": len(faces),
                "authored_multires": 3,
                "max_influences": int((weights > 0).sum(axis=1).max()),
                "normalization": "uniform wrist-to-middle-MCP 0.085m; no shape edits",
                "source_mesh": mesh_name,
                "source_armature": arm_name,
            }
        ev.to_mesh_clear()
        print(side, pose_name, len(verts), len(faces), flush=True)
(OUT / "extraction.json").write_text(json.dumps(records, indent=2), encoding="utf8")

print("NATIVE_EXTRACTION_COMPLETE", OUT, flush=True)
