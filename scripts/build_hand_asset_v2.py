"""Build the deterministic smoothed V2 hand asset from the validated V1 asset."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from fingerspelling_asset_generator.hand_asset import (
    ASSET_SCHEMA_V2,
    SEMANTIC_REGIONS_SCHEMA,
    HandMesh,
    load_rigged_hand_asset,
)
from numpy.typing import NDArray

ASSET_VERSION = "opengameart-fps-arms-cc0-v2"
REGION_VERSION = "fps-arms-semantic-regions-v1"
SOURCE_ASSET = "opengameart-fps-arms-cc0-v1"
RUNTIME_FILES = (
    "left_hand.npz",
    "right_hand.npz",
    "rig.json",
    "joint_mapping.json",
    "crease_curves.json",
    "semantic_regions.json",
    "material_profile.json",
    "LICENSE.txt",
)


@dataclass(frozen=True, slots=True)
class TopologyDiagnostics:
    vertices: int
    triangles: int
    boundary_edges: int
    non_manifold_edges: int
    degenerate_triangles: int
    connected_components: int


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _dense_weights(mesh: HandMesh, bone_count: int) -> NDArray[np.float64]:
    weights = np.zeros((len(mesh.vertices), bone_count), dtype=np.float64)
    rows = np.arange(len(mesh.vertices))
    for column in range(4):
        np.add.at(
            weights,
            (rows, mesh.joint_indices[:, column]),
            mesh.joint_weights[:, column],
        )
    return weights


def _compact_weights(
    dense: NDArray[np.float64],
) -> tuple[NDArray[np.int64], NDArray[np.float64]]:
    indices = np.empty((len(dense), 4), dtype=np.int64)
    weights = np.empty((len(dense), 4), dtype=np.float64)
    bone_ids = np.arange(dense.shape[1])
    for row_index, row in enumerate(dense):
        chosen = np.lexsort((bone_ids, -row))[:4]
        selected = np.maximum(row[chosen], 0.0)
        total = float(selected.sum())
        if total <= 1e-12:
            raise ValueError(f"subdivision produced empty weights at vertex {row_index}")
        indices[row_index] = chosen
        weights[row_index] = selected / total
    return indices, weights


def _edge_topology(
    faces: NDArray[np.int64],
) -> tuple[
    dict[tuple[int, int], list[int]],
    dict[int, set[int]],
    dict[int, set[int]],
]:
    opposite: dict[tuple[int, int], list[int]] = {}
    neighbors: dict[int, set[int]] = {}
    boundary_neighbors: dict[int, set[int]] = {}
    for a_value, b_value, c_value in faces:
        a, b, c = int(a_value), int(b_value), int(c_value)
        for first, second, other in ((a, b, c), (b, c, a), (c, a, b)):
            edge = (min(first, second), max(first, second))
            opposite.setdefault(edge, []).append(other)
            neighbors.setdefault(first, set()).add(second)
            neighbors.setdefault(second, set()).add(first)
    for edge, values in opposite.items():
        if len(values) == 1:
            boundary_neighbors.setdefault(edge[0], set()).add(edge[1])
            boundary_neighbors.setdefault(edge[1], set()).add(edge[0])
    return opposite, neighbors, boundary_neighbors


def _updated_originals(
    values: NDArray[np.float64],
    neighbors: dict[int, set[int]],
    boundary_neighbors: dict[int, set[int]],
) -> NDArray[np.float64]:
    result = values.copy()
    for index in range(len(values)):
        boundary = sorted(boundary_neighbors.get(index, set()))
        if len(boundary) == 2:
            result[index] = (
                values[index] * 0.75
                + values[boundary[0]] * 0.125
                + values[boundary[1]] * 0.125
            )
            continue
        adjacent = sorted(neighbors.get(index, set()))
        count = len(adjacent)
        if count < 3:
            continue
        beta = 3.0 / 16.0 if count == 3 else 3.0 / (8.0 * count)
        result[index] = (1.0 - count * beta) * values[index] + beta * values[
            adjacent
        ].sum(axis=0)
    return result


def _loop_subdivide(mesh: HandMesh, bone_count: int) -> HandMesh:
    opposite, neighbors, boundary_neighbors = _edge_topology(mesh.faces)
    dense = _dense_weights(mesh, bone_count)
    vertices = list(_updated_originals(mesh.vertices, neighbors, boundary_neighbors))
    weights = list(_updated_originals(dense, neighbors, boundary_neighbors))
    edge_vertices: dict[tuple[int, int], int] = {}
    for edge in sorted(opposite):
        first, second = edge
        others = opposite[edge]
        if len(others) == 2:
            vertex = (
                mesh.vertices[first] * 0.375
                + mesh.vertices[second] * 0.375
                + mesh.vertices[others[0]] * 0.125
                + mesh.vertices[others[1]] * 0.125
            )
            weight = (
                dense[first] * 0.375
                + dense[second] * 0.375
                + dense[others[0]] * 0.125
                + dense[others[1]] * 0.125
            )
        else:
            vertex = (mesh.vertices[first] + mesh.vertices[second]) * 0.5
            weight = (dense[first] + dense[second]) * 0.5
        edge_vertices[edge] = len(vertices)
        vertices.append(vertex)
        weights.append(weight)

    faces: list[tuple[int, int, int]] = []
    for a_value, b_value, c_value in mesh.faces:
        a, b, c = int(a_value), int(b_value), int(c_value)
        ab = edge_vertices[(min(a, b), max(a, b))]
        bc = edge_vertices[(min(b, c), max(b, c))]
        ca = edge_vertices[(min(c, a), max(c, a))]
        faces.extend(((a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)))

    vertex_array = np.asarray(vertices, dtype=np.float64)
    face_array = np.asarray(faces, dtype=np.int64)
    dense_array = np.asarray(weights, dtype=np.float64)
    joint_indices, joint_weights = _compact_weights(dense_array)
    for array in (vertex_array, face_array, joint_indices, joint_weights):
        array.setflags(write=False)
    return HandMesh(
        mesh.handedness,
        vertex_array,
        face_array,
        joint_indices,
        joint_weights,
    )


def _bone_region(name: str) -> str:
    if name.startswith("forearm."):
        return "forearm"
    if name.startswith("hand."):
        return "wrist"
    for finger in ("thumb", "index", "middle", "ring", "pinky"):
        if finger in name and not name.startswith("palm_"):
            return finger
    return "palm"


def _semantic_regions(
    mesh: HandMesh,
    bone_names: tuple[str, ...],
) -> dict[str, Any]:
    dense = _dense_weights(mesh, len(bone_names))
    region_names = ("forearm", "wrist", "palm", "thumb", "index", "middle", "ring", "pinky")
    region_index = {name: index for index, name in enumerate(region_names)}
    bone_regions = np.asarray([region_index[_bone_region(name)] for name in bone_names])
    anatomical: list[str] = []
    surface: list[str] = []
    for face in mesh.faces:
        scores = np.zeros(len(region_names), dtype=np.float64)
        for vertex in face:
            np.add.at(scores, bone_regions, dense[int(vertex)])
        anatomical.append(region_names[int(np.argmax(scores))])
        triangle = mesh.vertices[face]
        normal = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
        length = float(np.linalg.norm(normal))
        z_value = float(normal[2] / length) if length > 1e-12 else 0.0
        if z_value > 0.35:
            surface.append("positive-z")
        elif z_value < -0.35:
            surface.append("negative-z")
        else:
            surface.append("sidewall")

    edge_faces, _, _ = _edge_topology(mesh.faces)
    boundaries = [edge for edge, values in edge_faces.items() if len(values) == 1]
    minimum_y = float(mesh.vertices[:, 1].min())
    maximum_y = float(mesh.vertices[:, 1].max())
    cuff_limit = minimum_y + max(0.005, (maximum_y - minimum_y) * 0.08)
    cuff_edges = [
        list(edge)
        for edge in boundaries
        if float(mesh.vertices[list(edge), 1].max()) <= cuff_limit
    ]
    if not cuff_edges and boundaries:
        lowest = min(
            float(mesh.vertices[list(edge), 1].mean()) for edge in boundaries
        )
        cuff_edges = [
            list(edge)
            for edge in boundaries
            if float(mesh.vertices[list(edge), 1].mean()) <= lowest + 1e-6
        ]
    if not cuff_edges:
        raise ValueError(f"{mesh.handedness} mesh has no detectable cuff boundary")
    return {
        "anatomical": anatomical,
        "surface": surface,
        "cuff_edges": cuff_edges,
    }


def _topology(mesh: HandMesh) -> TopologyDiagnostics:
    edge_faces, neighbors, _ = _edge_topology(mesh.faces)
    triangles = mesh.vertices[mesh.faces]
    doubled_area = np.linalg.norm(
        np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]),
        axis=1,
    )
    remaining = set(range(len(mesh.vertices)))
    components = 0
    while remaining:
        components += 1
        stack = [remaining.pop()]
        while stack:
            current = stack.pop()
            for adjacent in neighbors.get(current, set()):
                if adjacent in remaining:
                    remaining.remove(adjacent)
                    stack.append(adjacent)
    return TopologyDiagnostics(
        vertices=len(mesh.vertices),
        triangles=len(mesh.faces),
        boundary_edges=sum(len(values) == 1 for values in edge_faces.values()),
        non_manifold_edges=sum(len(values) > 2 for values in edge_faces.values()),
        degenerate_triangles=int(np.count_nonzero(doubled_area <= 1e-12)),
        connected_components=components,
    )


def _copy_contract_files(source: Path, destination: Path) -> None:
    for name in ("rig.json", "joint_mapping.json", "crease_curves.json", "LICENSE.txt"):
        shutil.copyfile(source / name, destination / name)


def build_asset(source: Path, destination: Path) -> None:
    source_asset = load_rigged_hand_asset(source)
    if source_asset.asset_version != SOURCE_ASSET:
        raise ValueError(f"V2 source must be {SOURCE_ASSET}")
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}-", dir=destination.parent))
    try:
        meshes = {
            "left": _loop_subdivide(source_asset.left_mesh, len(source_asset.rig.bones)),
            "right": _loop_subdivide(source_asset.right_mesh, len(source_asset.rig.bones)),
        }
        bone_names = tuple(bone.name for bone in source_asset.rig.bones)
        semantic_hands = {
            hand: _semantic_regions(mesh, bone_names) for hand, mesh in meshes.items()
        }
        diagnostics = {hand: _topology(mesh) for hand, mesh in meshes.items()}
        for hand, mesh in meshes.items():
            np.savez_compressed(
                staging / f"{hand}_hand.npz",
                vertices=mesh.vertices,
                faces=mesh.faces,
                joint_indices=mesh.joint_indices,
                joint_weights=mesh.joint_weights,
            )
        _copy_contract_files(source_asset.root, staging)
        _write_json(
            staging / "semantic_regions.json",
            {
                "schema": SEMANTIC_REGIONS_SCHEMA,
                "version": REGION_VERSION,
                "surface_orientation_status": "axis-labelled-pending-palm-calibration",
                "hands": semantic_hands,
            },
        )
        _write_json(
            staging / "material_profile.json",
            {
                "style_profile": "instruction-line-art-v2-candidate",
                "stroke": "currentColor",
                "fill": "none",
                "crease_profile": "surface-hand-details-v2-pending",
            },
        )
        manifest = {
            "schema": ASSET_SCHEMA_V2,
            "asset_version": ASSET_VERSION,
            "units": "meter",
            "coordinate_system": "signer_world_v1",
            "licence": {
                "spdx": source_asset.licence.spdx,
                "source_url": source_asset.licence.source_url,
                "redistributable": source_asset.licence.redistributable,
                "license_file": source_asset.licence.license_file,
            },
            "source": {
                "parent_asset": source_asset.asset_version,
                "parent_manifest_sha256": _sha256(
                    source_asset.root / "asset_manifest.json"
                ),
                "builder": "scripts/build_hand_asset_v2.py",
                "subdivision": "loop-v1",
                "subdivision_levels": 1,
                "weight_interpolation": "loop-top4-normalized-v1",
            },
            "geometry": {
                hand: {
                    "vertices": value.vertices,
                    "triangles": value.triangles,
                    "boundary_edges": value.boundary_edges,
                    "non_manifold_edges": value.non_manifold_edges,
                    "degenerate_triangles": value.degenerate_triangles,
                    "connected_components": value.connected_components,
                    "cuff_edges": len(semantic_hands[hand]["cuff_edges"]),
                }
                for hand, value in diagnostics.items()
            },
            "files": {name: _sha256(staging / name) for name in RUNTIME_FILES},
        }
        _write_json(staging / "asset_manifest.json", manifest)
        if destination.exists():
            if any(destination.iterdir()):
                raise ValueError(f"refusing to replace non-empty directory: {destination}")
            destination.rmdir()
        os.replace(staging, destination)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    repository = Path(__file__).resolve().parents[1]
    parser.add_argument(
        "--source",
        type=Path,
        default=repository / "hand-assets" / SOURCE_ASSET,
    )
    parser.add_argument(
        "--destination",
        type=Path,
        default=repository / "hand-assets" / ASSET_VERSION,
    )
    arguments = parser.parse_args()
    build_asset(arguments.source, arguments.destination)
    print(f"RUNTIME_HAND_ASSET={arguments.destination.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
