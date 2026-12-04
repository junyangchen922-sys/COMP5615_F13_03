"""Convert the CC0 OpenGameArt FPS Arms Blender file into the V2 runtime contract.

Run this script with Blender, not the project's Python interpreter:

    blender --background SOURCE.blend --python CONVERTER.py -- OUTPUT_DIRECTORY
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ASSET_SCHEMA = "fingerspelling-rigged-hand-asset/1.0"
RIG_SCHEMA = "fingerspelling-hand-rig/1.0"
MAPPING_SCHEMA = "fingerspelling-hand-joint-mapping/1.0"
CREASE_SCHEMA = "fingerspelling-hand-creases/1.0"
ASSET_VERSION = "opengameart-fps-arms-cc0-v1"
SOURCE_URL = "https://lpc.opengameart.org/content/fps-arms-rigged-only"
SOURCE_ARCHIVE_SHA256 = (
    "31f6c7bd5caea8856c4aafca8461f38a3c8bfdd3d8f05c898e403b9475e54562"
)
MESH_OBJECT = "caucasian_male_1:Body"
ARMATURE_OBJECT = "caucasian_male_1"
TARGET_WRIST_TO_MIDDLE_MCP_METERS = 0.085
FOREARM_FRACTION = 0.32


def _arguments() -> Path:
    if "--" not in sys.argv or len(sys.argv) != sys.argv.index("--") + 2:
        raise SystemExit("Expected exactly one output directory after --")
    return Path(sys.argv[sys.argv.index("--") + 1]).resolve()


def _json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _selected_bone_names(side: str) -> tuple[str, ...]:
    suffix = "L" if side == "left" else "R"
    return (
        f"forearm.{suffix}",
        f"hand.{suffix}",
        f"palm_pinky.{suffix}",
        f"f_pinky.01.{suffix}",
        f"f_pinky.02.{suffix}",
        f"f_pinky.03.{suffix}",
        f"palm_middle.{suffix}",
        f"f_middle.01.{suffix}",
        f"f_middle.02.{suffix}",
        f"f_middle.03.{suffix}",
        f"palm_ring.{suffix}",
        f"f_ring.01.{suffix}",
        f"f_ring.02.{suffix}",
        f"f_ring.03.{suffix}",
        f"palm_index.{suffix}",
        f"f_index.01.{suffix}",
        f"f_index.02.{suffix}",
        f"f_index.03.{suffix}",
        f"thumb.01.{suffix}",
        f"thumb.02.{suffix}",
        f"thumb.03.{suffix}",
    )


def _mapping(side: str) -> list[str]:
    suffix = "L" if side == "left" else "R"
    return [
        f"hand.{suffix}",
        f"thumb.01.{suffix}",
        f"thumb.01.{suffix}",
        f"thumb.02.{suffix}",
        f"thumb.03.{suffix}",
        f"palm_index.{suffix}",
        f"f_index.01.{suffix}",
        f"f_index.02.{suffix}",
        f"f_index.03.{suffix}",
        f"palm_middle.{suffix}",
        f"f_middle.01.{suffix}",
        f"f_middle.02.{suffix}",
        f"f_middle.03.{suffix}",
        f"palm_ring.{suffix}",
        f"f_ring.01.{suffix}",
        f"f_ring.02.{suffix}",
        f"f_ring.03.{suffix}",
        f"palm_pinky.{suffix}",
        f"f_pinky.01.{suffix}",
        f"f_pinky.02.{suffix}",
        f"f_pinky.03.{suffix}",
    ]


def _basis(armature: bpy.types.Object, side: str) -> tuple[Vector, Vector, Vector, Vector, float]:
    suffix = "L" if side == "left" else "R"
    bones = armature.data.bones
    wrist = armature.matrix_world @ bones[f"hand.{suffix}"].head_local
    middle = armature.matrix_world @ bones[f"f_middle.01.{suffix}"].head_local
    index = armature.matrix_world @ bones[f"f_index.01.{suffix}"].head_local
    pinky = armature.matrix_world @ bones[f"f_pinky.01.{suffix}"].head_local
    y_axis = (middle - wrist).normalized()
    across = index - pinky
    x_axis = (across - y_axis * across.dot(y_axis)).normalized()
    z_axis = x_axis.cross(y_axis).normalized()
    x_axis = y_axis.cross(z_axis).normalized()
    scale = TARGET_WRIST_TO_MIDDLE_MCP_METERS / (middle - wrist).length
    return wrist, x_axis, y_axis, z_axis, scale


def _local(point: Vector, basis: tuple[Vector, Vector, Vector, Vector, float]) -> list[float]:
    origin, x_axis, y_axis, z_axis, scale = basis
    value = point - origin
    return [
        float(value.dot(x_axis) * scale),
        float(value.dot(y_axis) * scale),
        float(value.dot(z_axis) * scale),
    ]


def _ordered_bones(armature: bpy.types.Object) -> list[tuple[str, str]]:
    requested = {
        name
        for side in ("left", "right")
        for name in _selected_bone_names(side)
    }
    missing = sorted(requested - set(armature.data.bones.keys()))
    if missing:
        raise RuntimeError(f"Source armature is missing required bones: {missing}")
    pending = set(requested)
    ordered: list[tuple[str, str]] = []
    while pending:
        progressed = False
        for name in sorted(pending):
            bone = armature.data.bones[name]
            parent = bone.parent.name if bone.parent and bone.parent.name in requested else None
            if parent is None or any(existing == parent for existing, _ in ordered):
                side = "left" if name.endswith(".L") else "right"
                ordered.append((name, side))
                pending.remove(name)
                progressed = True
                break
        if not progressed:
            raise RuntimeError(f"Could not order selected bones: {sorted(pending)}")
    return ordered


def _mesh_for_side(
    mesh_object: bpy.types.Object,
    armature: bpy.types.Object,
    side: str,
    bone_indices: dict[str, int],
    basis: tuple[Vector, Vector, Vector, Vector, float],
) -> tuple[dict[str, np.ndarray], dict[str, int]]:
    selected = set(_selected_bone_names(side))
    group_names = {group.index: group.name for group in mesh_object.vertex_groups}
    suffix = "L" if side == "left" else "R"
    forearm = armature.data.bones[f"forearm.{suffix}"]
    elbow = armature.matrix_world @ forearm.head_local
    wrist = armature.matrix_world @ forearm.tail_local
    direction = (wrist - elbow).normalized()
    cut = wrist - direction * ((wrist - elbow).length * FOREARM_FRACTION)

    kept: dict[int, tuple[list[float], list[int], list[float]]] = {}
    for vertex in mesh_object.data.vertices:
        world = mesh_object.matrix_world @ vertex.co
        if (world - cut).dot(direction) < -1e-6:
            continue
        influences = []
        for membership in vertex.groups:
            name = group_names.get(membership.group)
            if name in selected and membership.weight > 0.0:
                influences.append((name, float(membership.weight)))
        if not influences:
            continue
        influences.sort(key=lambda item: (-item[1], item[0]))
        influences = influences[:4]
        total = sum(weight for _, weight in influences)
        indices = [bone_indices[name] for name, _ in influences]
        weights = [weight / total for _, weight in influences]
        while len(indices) < 4:
            indices.append(indices[0])
            weights.append(0.0)
        kept[vertex.index] = (_local(world, basis), indices, weights)

    faces = []
    used = set()
    mesh_object.data.calc_loop_triangles()
    for triangle in mesh_object.data.loop_triangles:
        vertices = tuple(triangle.vertices)
        if all(index in kept for index in vertices):
            faces.append(vertices)
            used.update(vertices)
    if not faces:
        raise RuntimeError(f"No faces survived the {side} hand crop")

    old_to_new = {old: new for new, old in enumerate(sorted(used))}
    ordered = [kept[old] for old in sorted(used)]
    arrays = {
        "vertices": np.asarray([value[0] for value in ordered], dtype=np.float64),
        "faces": np.asarray(
            [[old_to_new[index] for index in face] for face in faces], dtype=np.int64
        ),
        "joint_indices": np.asarray([value[1] for value in ordered], dtype=np.int64),
        "joint_weights": np.asarray([value[2] for value in ordered], dtype=np.float64),
    }
    stats = {
        "vertices": int(len(arrays["vertices"])),
        "triangles": int(len(arrays["faces"])),
    }
    return arrays, stats


def _write_asset(destination: Path) -> None:
    mesh_object = bpy.data.objects.get(MESH_OBJECT)
    armature = bpy.data.objects.get(ARMATURE_OBJECT)
    if mesh_object is None or mesh_object.type != "MESH":
        raise RuntimeError(f"Source mesh object not found: {MESH_OBJECT}")
    if armature is None or armature.type != "ARMATURE":
        raise RuntimeError(f"Source armature object not found: {ARMATURE_OBJECT}")

    ordered_bones = _ordered_bones(armature)
    bone_indices = {name: index for index, (name, _) in enumerate(ordered_bones)}
    bases = {side: _basis(armature, side) for side in ("left", "right")}
    bones = []
    for name, side in ordered_bones:
        source = armature.data.bones[name]
        parent = (
            source.parent.name
            if source.parent and source.parent.name in bone_indices
            else None
        )
        bones.append(
            {
                "name": name,
                "parent": parent,
                "rest_head": _local(armature.matrix_world @ source.head_local, bases[side]),
                "rest_tail": _local(armature.matrix_world @ source.tail_local, bases[side]),
            }
        )

    mesh_stats = {}
    for side in ("left", "right"):
        arrays, mesh_stats[side] = _mesh_for_side(
            mesh_object, armature, side, bone_indices, bases[side]
        )
        np.savez_compressed(destination / f"{side}_hand.npz", **arrays)

    _json(
        destination / "rig.json",
        {"schema": RIG_SCHEMA, "rig_version": "fps-arms-rig-v1", "bones": bones},
    )
    _json(
        destination / "joint_mapping.json",
        {
            "schema": MAPPING_SCHEMA,
            "mapping_version": "mediapipe21-fps-arms-v1",
            "left": _mapping("left"),
            "right": _mapping("right"),
        },
    )
    _json(destination / "crease_curves.json", {"schema": CREASE_SCHEMA, "curves": []})
    _json(
        destination / "material_profile.json",
        {
            "style_profile": "instruction-line-art-v1",
            "stroke": "currentColor",
            "fill": "none",
            "crease_profile": "pending-procedural-v1",
        },
    )
    (destination / "LICENSE.txt").write_text(
        "FPS Arms (Rigged Only) by para\n"
        f"Source: {SOURCE_URL}\n"
        "License: CC0 1.0 Universal (CC0-1.0)\n"
        "License text: https://creativecommons.org/publicdomain/zero/1.0/legalcode\n"
        "The source page credits the MakeHuman team for the original mesh and texture.\n",
        encoding="utf-8",
        newline="\n",
    )
    runtime_files = (
        "left_hand.npz",
        "right_hand.npz",
        "rig.json",
        "joint_mapping.json",
        "crease_curves.json",
        "material_profile.json",
        "LICENSE.txt",
    )
    _json(
        destination / "asset_manifest.json",
        {
            "schema": ASSET_SCHEMA,
            "asset_version": ASSET_VERSION,
            "units": "meter",
            "coordinate_system": "signer_world_v1",
            "licence": {
                "spdx": "CC0-1.0",
                "source_url": SOURCE_URL,
                "redistributable": True,
                "license_file": "LICENSE.txt",
            },
            "source": {
                "blend_file": Path(bpy.data.filepath).name,
                "archive_sha256": SOURCE_ARCHIVE_SHA256,
                "converter": "scripts/blender/convert_fps_arms_asset.py",
            },
            "geometry": mesh_stats,
            "files": {name: _sha256(destination / name) for name in runtime_files},
        },
    )


def main() -> None:
    destination = _arguments()
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}-", dir=destination.parent))
    try:
        _write_asset(staging)
        if destination.exists():
            if any(destination.iterdir()):
                raise RuntimeError(f"Refusing to replace non-empty directory: {destination}")
            destination.rmdir()
        os.replace(staging, destination)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print(f"RUNTIME_HAND_ASSET={destination}")


if __name__ == "__main__":
    main()
