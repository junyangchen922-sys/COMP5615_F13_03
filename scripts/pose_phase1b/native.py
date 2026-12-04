"""Independent native-control audit. Never modifies the source blend or production code."""

import hashlib
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix

OUT = Path(sys.argv[sys.argv.index("--") + 1])
OUT.mkdir(parents=True, exist_ok=False)
SRC = Path(bpy.data.filepath)
SPEC = json.loads(Path("output/pose-phase0/native/extraction.json").read_text(encoding="utf8"))
PAIRS = [("left", "Hand.L", "Hand_Left"), ("right", "Hand.R", "Hand_Right")]
ORIG = {
    a: {p.name: p.matrix_basis.copy() for p in bpy.data.objects[a].pose.bones} for _, _, a in PAIRS
}
CONTROLS = ["index control", "Major control", "Ring control", "Pinky control"]
CHAINS = [
    ["Bone", "Bone.001", "Bone.002"],
    ["Bone.003", "Bone.004", "Bone.005"],
    ["Bone.006", "Bone.007", "Bone.008"],
    ["Bone.009", "Bone.010", "Bone.011"],
]
recipes = [
    {"id": "authored", "kind": "artist-saved-pose"},
    {"id": "open", "kind": "native-control-candidate"},
]
for angle in [15, 30, 45, 60]:
    recipes.append({"id": f"index-{angle}", "kind": "native-axis-sweep", "finger": angle})
for ax in range(3):
    for angle in [-30, -15, 15, 30]:
        recipes.append(
            {
                "id": f"thumb-{ax}-{angle:+d}",
                "kind": "native-axis-sweep",
                "thumb_axis": ax,
                "thumb_angle": angle,
            }
        )
# Native controls retain their OFFSET constraints and authored bone offsets.
# These are candidates, NOT anatomical truth or product pose templates.
recipes += [{"id": "fist-initial", "kind": "native-control-candidate", "fist": True}]
if len(sys.argv) > sys.argv.index("--") + 2:
    recipes = json.loads(Path(sys.argv[sys.argv.index("--") + 2]).read_text(encoding="utf-8-sig"))
manifest = {
    "source": str(SRC),
    "source_sha256": hashlib.sha256(SRC.read_bytes()).hexdigest(),
    "blender": bpy.app.version_string,
    "publication_ready": False,
    "default_changed": False,
    "recipes": recipes,
    "poses": {},
    "display": "Fixed canonical normalization 0.085m; no mesh edits; neutral palm placement except authored case",
}


def delta(arm, name, xyz):
    arm.pose.bones[name].matrix_basis = (
        ORIG[arm.name][name]
        @ Euler(tuple(math.radians(v) for v in xyz), "XYZ").to_matrix().to_4x4()
    )


def extract(side, obj, arm, low=False):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    m = ev.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
    m.calc_loop_triangles()
    c = Matrix(SPEC[side]["canonical_from_world"])
    v = np.array([list(c @ obj.matrix_world @ x.co) for x in m.vertices])
    f = np.array([list(t.vertices) for t in m.loop_triangles])
    ev.to_mesh_clear()
    return v, f


for rec in recipes:
    started = time.perf_counter()
    name = rec["id"]
    folder = OUT / name
    folder.mkdir()
    poses = {}
    for side, mn, an in PAIRS:
        arm = bpy.data.objects[an]
        obj = bpy.data.objects[mn]
        arm.data.pose_position = "POSE"
        for p in arm.pose.bones:
            p.matrix_basis = ORIG[an][p.name]
        if rec.get("bind_rest"):
            for p in arm.pose.bones:
                p.matrix_basis = Matrix.Identity(4)
        if name != "authored":
            arm.pose.bones["Bone.016"].matrix_basis = Matrix.Identity(4)
        if "finger" in rec:
            delta(arm, CONTROLS[0], [rec["finger"], 0, 0])
        if "thumb_axis" in rec:
            xyz = [0, 0, 0]
            xyz[rec["thumb_axis"]] = rec["thumb_angle"]
            delta(arm, "Bone.021", xyz)
        if rec.get("fist"):
            for control, chain in zip(CONTROLS, CHAINS, strict=True):
                delta(arm, control, [55, 0, 0])
                for bone, a in zip(chain, [15, 40, 0], strict=True):
                    delta(arm, bone, [a, 0, 0])
        for bone, xyz in rec.get("deltas", {}).items():
            xyz = xyz.copy()
            if rec.get("mirror_yz") and side == "left":
                xyz[1] *= -1
                xyz[2] *= -1
            delta(arm, bone, xyz)
        if rec.get("legacy_fist"):
            for p in arm.pose.bones:
                p.matrix_basis = Matrix.Identity(4)
            for control in CONTROLS:
                p = arm.pose.bones[control]
                p.rotation_mode = "XYZ"
                p.rotation_euler[0] = math.radians(-65 if rec.get("flip_finger_sign") else 65)
            arm.update_tag()
            bpy.context.view_layer.update()
            old = np.load(Path("output/pose-phase0/native") / (side + "-fist.npz"))
            c = Matrix(SPEC[side]["canonical_from_world"])
            ca = c @ arm.matrix_world
            for b, t in zip(SPEC[side]["bones"], old["transforms"], strict=True):
                if b["source"] not in ("Bone.021", "Bone.017", "Bone.018", "Bone.019"):
                    continue
                arm.pose.bones[b["source"]].matrix = (
                    ca.inverted()
                    @ Matrix(t.tolist())
                    @ ca
                    @ arm.data.bones[b["source"]].matrix_local
                )
                bpy.context.view_layer.update()
        if rec.get("remove_thumb_pose_scale"):
            arm.pose.bones["Bone.018"].scale = (1, 1, 1)
        arm.update_tag()
    bpy.context.view_layer.update()
    for side, mn, an in PAIRS:
        arm = bpy.data.objects[an]
        obj = bpy.data.objects[mn]
        c = Matrix(SPEC[side]["canonical_from_world"])
        mod = obj.modifiers.get("Armature")
        mod.use_deform_preserve_volume = rec.get("preserve_volume", False)
        bpy.context.view_layer.update()
        v, f = extract(side, obj, arm)
        transforms = [
            np.array(
                c
                @ arm.matrix_world
                @ arm.pose.bones[b["source"]].matrix
                @ arm.data.bones[b["source"]].matrix_local.inverted()
                @ arm.matrix_world.inverted()
                @ c.inverted()
            )
            for b in SPEC[side]["bones"]
        ]
        mult = obj.modifiers.get("Multires")
        prev = mult.levels
        mult.levels = 0
        bpy.context.view_layer.update()
        lv, lf = extract(side, obj, arm, True)
        mult.levels = prev
        bpy.context.view_layer.update()
        extra = {}
        if obj.get("phase1b_weight_trial", False):
            dg = bpy.context.evaluated_depsgraph_get()
            ev = obj.evaluated_get(dg)
            weighted = ev.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
            weights = np.zeros((len(weighted.vertices), len(SPEC[side]["bones"])))
            indices = {b["source"]: i for i, b in enumerate(SPEC[side]["bones"])}
            for vertex in weighted.vertices:
                for group in vertex.groups:
                    source_name = obj.vertex_groups[group.group].name
                    if source_name in indices:
                        weights[vertex.index, indices[source_name]] = group.weight
            weights /= weights.sum(axis=1)[:, None]
            extra["native_weights"] = weights
            ev.to_mesh_clear()
        np.savez_compressed(
            folder / (side + ".npz"),
            vertices=v,
            faces=f,
            transforms=transforms,
            base_vertices=lv,
            base_faces=lf,
            **extra,
        )
        poses[side] = {
            "all_bone_basis": {
                p.name: [list(row) for row in p.matrix_basis] for p in arm.pose.bones
            },
            "all_evaluated_pose_matrices": {
                p.name: [list(row) for row in p.matrix] for p in arm.pose.bones
            },
            "skinning_matrices": np.array(transforms).tolist(),
            "preserve_volume": mod.use_deform_preserve_volume,
            "axes_and_bind_source": "output/pose-phase0/native/extraction.json",
        }
    (folder / "full-pose.json").write_text(json.dumps(poses, indent=2), encoding="utf8")
    manifest["poses"][name] = {
        "recipe": rec,
        "native_evaluation_and_save_seconds": time.perf_counter() - started,
        "path": str(folder),
    }
    print(name, flush=True)
# A separate review copy with named timeline poses, all controllers + deformers keyed.
for _, _, an in PAIRS:
    arm = bpy.data.objects[an]
    arm.animation_data_clear()
for frame, rec in enumerate(recipes, 1):
    poses = json.loads((OUT / rec["id"] / "full-pose.json").read_text(encoding="utf8"))
    bpy.context.scene.timeline_markers.new(rec["id"], frame=frame)
    for side, mn, an in PAIRS:
        arm = bpy.data.objects[an]
        for p in arm.pose.bones:
            p.rotation_mode = "QUATERNION"
            p.matrix_basis = Matrix(poses[side]["all_bone_basis"][p.name])
            for prop in ("location", "rotation_quaternion", "scale"):
                p.keyframe_insert(data_path=prop, frame=frame, group=p.name)
        mod = bpy.data.objects[mn].modifiers.get("Armature")
        mod.use_deform_preserve_volume = poses[side]["preserve_volume"]
        mod.keyframe_insert(data_path="use_deform_preserve_volume", frame=frame)
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = len(recipes)
bpy.context.scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str((OUT / "native-review.blend").resolve()))
manifest["source_unchanged"] = (
    hashlib.sha256(SRC.read_bytes()).hexdigest() == manifest["source_sha256"]
)
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
