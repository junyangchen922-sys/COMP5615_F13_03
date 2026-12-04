"""Strict runtime contract for redistributable rigged-hand assets."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

ASSET_SCHEMA_V1 = "fingerspelling-rigged-hand-asset/1.0"
ASSET_SCHEMA_V2 = "fingerspelling-rigged-hand-asset/2.0"
ASSET_SCHEMA = ASSET_SCHEMA_V1
RIG_SCHEMA = "fingerspelling-hand-rig/1.0"
JOINT_MAPPING_SCHEMA = "fingerspelling-hand-joint-mapping/1.0"
CREASE_SCHEMA = "fingerspelling-hand-creases/1.0"
SEMANTIC_REGIONS_SCHEMA = "fingerspelling-hand-semantic-regions/1.0"
MESH_FILES = {"left": "left_hand.npz", "right": "right_hand.npz"}
V1_REQUIRED_FILES = frozenset(
    {
        *MESH_FILES.values(),
        "rig.json",
        "joint_mapping.json",
        "crease_curves.json",
        "material_profile.json",
        "LICENSE.txt",
    }
)
V2_REQUIRED_FILES = V1_REQUIRED_FILES | {"semantic_regions.json"}
REQUIRED_FILES = V1_REQUIRED_FILES

Point3 = tuple[float, float, float]


class HandAssetError(ValueError):
    """Raised when a rigged-hand asset is unsafe or structurally invalid."""


@dataclass(frozen=True, slots=True)
class AssetLicense:
    spdx: str
    source_url: str
    redistributable: bool
    license_file: str


@dataclass(frozen=True, slots=True)
class BoneDefinition:
    name: str
    parent: str | None
    rest_head: Point3
    rest_tail: Point3


@dataclass(frozen=True, slots=True)
class RigDefinition:
    version: str
    bones: tuple[BoneDefinition, ...]


@dataclass(frozen=True, slots=True)
class HandMesh:
    handedness: Literal["left", "right"]
    vertices: NDArray[np.float64]
    faces: NDArray[np.int64]
    joint_indices: NDArray[np.int64]
    joint_weights: NDArray[np.float64]
    rest_landmarks: NDArray[np.float64] | None = None
    face_regions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SurfacePoint:
    triangle: int
    barycentric: Point3


@dataclass(frozen=True, slots=True)
class CreaseCurve:
    curve_id: str
    hand: Literal["left", "right"]
    points: tuple[SurfacePoint, ...]


@dataclass(frozen=True, slots=True)
class HandSemanticRegions:
    version: str
    anatomical: dict[str, tuple[str, ...]]
    surface: dict[str, tuple[str, ...]]
    cuff_edges: dict[str, tuple[tuple[int, int], ...]]
    surface_orientation_status: str


@dataclass(frozen=True, slots=True)
class RiggedHandAsset:
    root: Path
    asset_schema: str
    asset_version: str
    units: Literal["meter"]
    coordinate_system: Literal["signer_world_v1"]
    licence: AssetLicense
    rig: RigDefinition
    joint_mapping_version: str
    joint_mapping: dict[str, tuple[str, ...]]
    left_mesh: HandMesh
    right_mesh: HandMesh
    crease_curves: tuple[CreaseCurve, ...]
    semantic_regions: HandSemanticRegions | None
    material_profile: dict[str, Any]
    file_hashes: dict[str, str]


def discover_rigged_hand_asset(
    asset_version: str | None = None,
) -> RiggedHandAsset:
    """Find one packaged or source-tree runtime asset and validate it."""
    roots: list[Path] = []
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        roots.append(Path(bundle_root) / "hand-assets")
    roots.append(Path(__file__).resolve().parents[3] / "hand-assets")
    candidates = sorted(
        {
            manifest.parent.resolve()
            for root in roots
            if root.is_dir()
            for manifest in root.glob("*/asset_manifest.json")
        }
    )
    if asset_version is not None:
        candidates = [path for path in candidates if path.name == asset_version]
    if not candidates:
        requested = f" version {asset_version}" if asset_version else ""
        raise HandAssetError(f"No rigged hand asset{requested} is installed")
    if len(candidates) > 1 and asset_version is None:
        selected_version = None
        for root in roots:
            selector = root / "active_asset.json"
            if selector.is_file():
                raw_selector = _read_object(selector, "active asset selector")
                selected_version = _require_text(
                    raw_selector, "asset_version", "active asset selector"
                )
                break
        if selected_version is None:
            versions = ", ".join(path.name for path in candidates)
            raise HandAssetError(
                f"Multiple rigged hand assets are installed without active_asset.json: {versions}"
            )
        selected = [path for path in candidates if path.name == selected_version]
        if len(selected) != 1:
            raise HandAssetError(
                f"active_asset.json references an unavailable hand asset: {selected_version}"
            )
        candidates = selected
    return load_rigged_hand_asset(candidates[0])


def load_rigged_hand_asset(root: Path) -> RiggedHandAsset:
    """Load and fully validate one runtime hand-asset directory."""
    asset_root = Path(root).resolve()
    if not asset_root.is_dir():
        raise HandAssetError(f"Rigged hand asset directory not found: {asset_root}")

    manifest = _read_object(asset_root / "asset_manifest.json", "asset manifest")
    asset_schema = manifest.get("schema")
    if asset_schema not in (ASSET_SCHEMA_V1, ASSET_SCHEMA_V2):
        raise HandAssetError(
            f"asset manifest schema must be {ASSET_SCHEMA_V1!r} or {ASSET_SCHEMA_V2!r}"
        )
    asset_version = _require_text(manifest, "asset_version", "asset manifest")
    _require_equal(manifest, "units", "meter", "asset manifest")
    _require_equal(manifest, "coordinate_system", "signer_world_v1", "asset manifest")
    file_hashes = _read_hashes(manifest)
    required_files = V2_REQUIRED_FILES if asset_schema == ASSET_SCHEMA_V2 else V1_REQUIRED_FILES
    if set(file_hashes) != required_files:
        missing = sorted(required_files - set(file_hashes))
        extra = sorted(set(file_hashes) - required_files)
        raise HandAssetError(
            "asset manifest files must match the runtime contract; "
            f"missing={missing}, extra={extra}"
        )
    for name, expected_hash in file_hashes.items():
        path = _safe_asset_path(asset_root, name)
        if not path.is_file():
            raise HandAssetError(f"Rigged hand asset file not found: {name}")
        actual_hash = _sha256(path)
        if actual_hash != expected_hash:
            raise HandAssetError(
                f"Rigged hand asset hash mismatch for {name}: "
                f"expected {expected_hash}, got {actual_hash}"
            )

    licence = _load_licence(manifest, asset_root)
    rig = _load_rig(asset_root / "rig.json")
    mapping_version, mapping = _load_joint_mapping(asset_root / "joint_mapping.json", rig)
    left_mesh = _load_mesh(asset_root / MESH_FILES["left"], "left", len(rig.bones))
    right_mesh = _load_mesh(asset_root / MESH_FILES["right"], "right", len(rig.bones))
    left_mesh = _with_surface_reference(left_mesh, rig)
    right_mesh = _with_surface_reference(right_mesh, rig)
    curves = _load_creases(
        asset_root / "crease_curves.json",
        {"left": len(left_mesh.faces), "right": len(right_mesh.faces)},
    )
    semantic_regions = None
    if asset_schema == ASSET_SCHEMA_V2:
        semantic_regions = _load_semantic_regions(
            asset_root / "semantic_regions.json",
            {"left": left_mesh, "right": right_mesh},
        )
    material = _read_object(asset_root / "material_profile.json", "material profile")
    _require_text(material, "style_profile", "material profile")
    return RiggedHandAsset(
        root=asset_root,
        asset_schema=asset_schema,
        asset_version=asset_version,
        units="meter",
        coordinate_system="signer_world_v1",
        licence=licence,
        rig=rig,
        joint_mapping_version=mapping_version,
        joint_mapping=mapping,
        left_mesh=left_mesh,
        right_mesh=right_mesh,
        crease_curves=curves,
        semantic_regions=semantic_regions,
        material_profile=material,
        file_hashes=file_hashes,
    )


def _with_surface_reference(mesh: HandMesh, rig: RigDefinition) -> HandMesh:
    """Attach bind-pose landmarks and skin-weight anatomical ownership."""
    suffix = "L" if mesh.handedness == "left" else "R"
    bones = {bone.name: bone for bone in rig.bones}
    if f"hand.{suffix}" not in bones:
        return mesh
    landmarks = [bones[f"hand.{suffix}"].rest_head]
    for finger in ("thumb", "index", "middle", "ring", "pinky"):
        prefix = "thumb" if finger == "thumb" else f"f_{finger}"
        chain = [bones.get(f"{prefix}.{n:02d}.{suffix}") for n in (1, 2, 3)]
        chain_bones = tuple(bone for bone in chain if bone is not None)
        if len(chain_bones) != 3:
            return mesh
        landmarks.extend(
            [chain_bones[0].rest_head, *(bone.rest_tail for bone in chain_bones)]
        )
    region_names = ("palm", "wrist", "thumb", "index", "middle", "ring", "pinky")
    region_ids = []
    for bone in rig.bones:
        region = "wrist" if bone.name.startswith("forearm") else "palm"
        for finger in region_names[2:]:
            if bone.name.startswith("thumb" if finger == "thumb" else f"f_{finger}"):
                region = finger
        region_ids.append(region_names.index(region))
    scores = np.zeros((len(mesh.vertices), len(region_names)))
    for slot in range(mesh.joint_indices.shape[1]):
        np.add.at(
            scores,
            (np.arange(len(scores)), np.asarray(region_ids)[mesh.joint_indices[:, slot]]),
            mesh.joint_weights[:, slot],
        )
    face_region_ids = scores[mesh.faces].sum(axis=1).argmax(axis=1)
    points = np.asarray(landmarks, dtype=np.float64)
    points.setflags(write=False)
    return replace(
        mesh, rest_landmarks=points, face_regions=tuple(region_names[i] for i in face_region_ids)
    )


def _load_licence(manifest: dict[str, Any], root: Path) -> AssetLicense:
    raw = manifest.get("licence")
    if not isinstance(raw, dict):
        raise HandAssetError("asset manifest licence must be an object")
    spdx = _require_text(raw, "spdx", "asset licence")
    source_url = _require_text(raw, "source_url", "asset licence")
    if raw.get("redistributable") is not True:
        raise HandAssetError(
            "asset licence must explicitly allow redistribution (redistributable=true)"
        )
    license_file = _require_text(raw, "license_file", "asset licence")
    if license_file != "LICENSE.txt":
        raise HandAssetError("asset licence_file must be LICENSE.txt")
    if not (root / license_file).read_text(encoding="utf-8").strip():
        raise HandAssetError("LICENSE.txt must not be empty")
    return AssetLicense(spdx, source_url, True, license_file)


def _load_rig(path: Path) -> RigDefinition:
    raw = _read_object(path, "rig")
    _require_equal(raw, "schema", RIG_SCHEMA, "rig")
    version = _require_text(raw, "rig_version", "rig")
    raw_bones = raw.get("bones")
    if not isinstance(raw_bones, list) or not raw_bones:
        raise HandAssetError("rig bones must be a non-empty array")
    bones: list[BoneDefinition] = []
    known: set[str] = set()
    for index, item in enumerate(raw_bones):
        if not isinstance(item, dict):
            raise HandAssetError(f"rig bone {index} must be an object")
        name = _require_text(item, "name", f"rig bone {index}")
        if name in known:
            raise HandAssetError(f"duplicate rig bone name: {name}")
        parent = item.get("parent")
        if parent is not None and (not isinstance(parent, str) or parent not in known):
            raise HandAssetError(f"rig bone {name} parent must name an earlier bone or be null")
        head = _point3(item.get("rest_head"), f"rig bone {name} rest_head")
        tail = _point3(item.get("rest_tail"), f"rig bone {name} rest_tail")
        if math.dist(head, tail) <= 1e-9:
            raise HandAssetError(f"rig bone {name} must have non-zero rest length")
        bones.append(BoneDefinition(name, parent, head, tail))
        known.add(name)
    return RigDefinition(version, tuple(bones))


def _load_joint_mapping(path: Path, rig: RigDefinition) -> tuple[str, dict[str, tuple[str, ...]]]:
    raw = _read_object(path, "joint mapping")
    _require_equal(raw, "schema", JOINT_MAPPING_SCHEMA, "joint mapping")
    version = _require_text(raw, "mapping_version", "joint mapping")
    bone_names = {bone.name for bone in rig.bones}
    result: dict[str, tuple[str, ...]] = {}
    for hand in ("left", "right"):
        values = raw.get(hand)
        if (
            not isinstance(values, list)
            or len(values) != 21
            or not all(isinstance(value, str) for value in values)
        ):
            raise HandAssetError(f"joint mapping {hand} must contain 21 bone names")
        unknown = sorted(set(values) - bone_names)
        if unknown:
            raise HandAssetError(f"joint mapping {hand} references unknown bones: {unknown}")
        result[hand] = tuple(values)
    return version, result


def _load_mesh(path: Path, handedness: Literal["left", "right"], bone_count: int) -> HandMesh:
    try:
        with np.load(path, allow_pickle=False) as archive:
            required = {"vertices", "faces", "joint_indices", "joint_weights"}
            if set(archive.files) != required:
                raise HandAssetError(f"{path.name} arrays must be {sorted(required)}")
            vertices = np.asarray(archive["vertices"], dtype=np.float64)
            faces = np.asarray(archive["faces"], dtype=np.int64)
            joint_indices = np.asarray(archive["joint_indices"], dtype=np.int64)
            joint_weights = np.asarray(archive["joint_weights"], dtype=np.float64)
    except (OSError, ValueError) as error:
        raise HandAssetError(f"Could not read {path.name}: {error}") from error
    if vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) < 3:
        raise HandAssetError(f"{path.name} vertices must have shape (N, 3)")
    if faces.ndim != 2 or faces.shape[1] != 3 or len(faces) < 1:
        raise HandAssetError(f"{path.name} faces must have shape (M, 3)")
    if np.any(faces < 0) or np.any(faces >= len(vertices)):
        raise HandAssetError(f"{path.name} face index is outside the vertex array")
    if joint_indices.ndim != 2 or not 1 <= joint_indices.shape[1] <= 32:
        raise HandAssetError(f"{path.name} requires 1 to 32 influences per vertex")
    shape = (len(vertices), joint_indices.shape[1])
    if joint_indices.shape != shape:
        raise HandAssetError(f"{path.name} joint_indices must have shape {shape}")
    if joint_weights.shape != shape:
        raise HandAssetError(f"{path.name} joint_weights must have shape {shape}")
    if not np.all(np.isfinite(vertices)) or not np.all(np.isfinite(joint_weights)):
        raise HandAssetError(f"{path.name} contains non-finite geometry or weights")
    if np.any(joint_indices < 0) or np.any(joint_indices >= bone_count):
        raise HandAssetError(f"{path.name} joint index is outside the rig")
    if np.any(joint_weights < 0.0):
        raise HandAssetError(f"{path.name} joint weights must be non-negative")
    if not np.allclose(joint_weights.sum(axis=1), 1.0, atol=1e-5, rtol=0.0):
        raise HandAssetError(f"{path.name} joint weights must sum to one per vertex")
    for array in (vertices, faces, joint_indices, joint_weights):
        array.setflags(write=False)
    return HandMesh(handedness, vertices, faces, joint_indices, joint_weights)


def _load_creases(path: Path, face_counts: dict[str, int]) -> tuple[CreaseCurve, ...]:
    raw = _read_object(path, "crease curves")
    _require_equal(raw, "schema", CREASE_SCHEMA, "crease curves")
    raw_curves = raw.get("curves")
    if not isinstance(raw_curves, list):
        raise HandAssetError("crease curves must be an array")
    result: list[CreaseCurve] = []
    ids: set[str] = set()
    for index, item in enumerate(raw_curves):
        if not isinstance(item, dict):
            raise HandAssetError(f"crease curve {index} must be an object")
        curve_id = _require_text(item, "id", f"crease curve {index}")
        if curve_id in ids:
            raise HandAssetError(f"duplicate crease curve id: {curve_id}")
        hand = item.get("hand")
        if hand not in ("left", "right"):
            raise HandAssetError(f"crease curve {curve_id} has invalid hand")
        raw_points = item.get("points")
        if not isinstance(raw_points, list) or len(raw_points) < 2:
            raise HandAssetError(f"crease curve {curve_id} must contain at least two points")
        points: list[SurfacePoint] = []
        for point_index, raw_point in enumerate(raw_points):
            if not isinstance(raw_point, dict):
                raise HandAssetError(
                    f"crease curve {curve_id} point {point_index} must be an object"
                )
            triangle = raw_point.get("triangle")
            if (
                not isinstance(triangle, int)
                or isinstance(triangle, bool)
                or triangle < 0
                or triangle >= face_counts[hand]
            ):
                raise HandAssetError(
                    f"crease curve {curve_id} point {point_index} has invalid triangle"
                )
            barycentric = _point3(
                raw_point.get("barycentric"),
                f"crease curve {curve_id} point {point_index} barycentric",
            )
            if any(value < 0.0 for value in barycentric) or not math.isclose(
                sum(barycentric), 1.0, abs_tol=1e-6
            ):
                raise HandAssetError(
                    f"crease curve {curve_id} point {point_index} "
                    "barycentric weights must be non-negative and sum to one"
                )
            points.append(SurfacePoint(triangle, barycentric))
        result.append(CreaseCurve(curve_id, hand, tuple(points)))
        ids.add(curve_id)
    return tuple(result)


def _load_semantic_regions(
    path: Path,
    meshes: dict[str, HandMesh],
) -> HandSemanticRegions:
    raw = _read_object(path, "semantic regions")
    _require_equal(raw, "schema", SEMANTIC_REGIONS_SCHEMA, "semantic regions")
    version = _require_text(raw, "version", "semantic regions")
    status = _require_text(raw, "surface_orientation_status", "semantic regions")
    raw_hands = raw.get("hands")
    if not isinstance(raw_hands, dict):
        raise HandAssetError("semantic regions hands must be an object")
    anatomical: dict[str, tuple[str, ...]] = {}
    surface: dict[str, tuple[str, ...]] = {}
    cuff_edges: dict[str, tuple[tuple[int, int], ...]] = {}
    allowed_anatomical = {"forearm", "wrist", "palm", "thumb", "index", "middle", "ring", "pinky"}
    allowed_surface = {"positive-z", "negative-z", "sidewall"}
    for hand in ("left", "right"):
        item = raw_hands.get(hand)
        if not isinstance(item, dict):
            raise HandAssetError(f"semantic regions {hand} must be an object")
        face_count = len(meshes[hand].faces)
        anatomical_values = item.get("anatomical")
        surface_values = item.get("surface")
        if (
            not isinstance(anatomical_values, list)
            or len(anatomical_values) != face_count
            or not all(value in allowed_anatomical for value in anatomical_values)
        ):
            raise HandAssetError(f"semantic regions {hand} anatomical must label every face")
        if (
            not isinstance(surface_values, list)
            or len(surface_values) != face_count
            or not all(value in allowed_surface for value in surface_values)
        ):
            raise HandAssetError(f"semantic regions {hand} surface must label every face")
        raw_edges = item.get("cuff_edges")
        if not isinstance(raw_edges, list) or not raw_edges:
            raise HandAssetError(f"semantic regions {hand} cuff_edges must be a non-empty array")
        edges: list[tuple[int, int]] = []
        for index, edge in enumerate(raw_edges):
            if (
                not isinstance(edge, list)
                or len(edge) != 2
                or not all(
                    isinstance(vertex, int) and not isinstance(vertex, bool) for vertex in edge
                )
                or edge[0] == edge[1]
                or min(edge) < 0
                or max(edge) >= len(meshes[hand].vertices)
            ):
                raise HandAssetError(f"semantic regions {hand} cuff edge {index} is invalid")
            edges.append((edge[0], edge[1]))
        anatomical[hand] = tuple(anatomical_values)
        surface[hand] = tuple(surface_values)
        cuff_edges[hand] = tuple(edges)
    return HandSemanticRegions(
        version,
        anatomical,
        surface,
        cuff_edges,
        status,
    )


def _read_hashes(manifest: dict[str, Any]) -> dict[str, str]:
    raw = manifest.get("files")
    if not isinstance(raw, dict):
        raise HandAssetError("asset manifest files must be an object")
    result: dict[str, str] = {}
    for name, digest in raw.items():
        if not isinstance(name, str) or not isinstance(digest, str):
            raise HandAssetError("asset manifest file names and hashes must be strings")
        normalized = digest.lower()
        if len(normalized) != 64 or any(
            character not in "0123456789abcdef" for character in normalized
        ):
            raise HandAssetError(f"invalid SHA-256 for asset file: {name}")
        result[name] = normalized
    return result


def _safe_asset_path(root: Path, relative_name: str) -> Path:
    relative = Path(relative_name)
    if relative.is_absolute() or len(relative.parts) != 1:
        raise HandAssetError(f"asset file must be a direct child: {relative_name}")
    candidate = (root / relative).resolve()
    if candidate.parent != root:
        raise HandAssetError(f"asset file escapes the asset directory: {relative_name}")
    return candidate


def _read_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise HandAssetError(f"Could not read {label} {path.name}: {error}") from error
    if not isinstance(value, dict):
        raise HandAssetError(f"{label} must be a JSON object")
    return value


def _require_text(source: dict[str, Any], key: str, label: str) -> str:
    value = source.get(key)
    if not isinstance(value, str) or not value.strip():
        raise HandAssetError(f"{label} {key} must be a non-empty string")
    return value


def _require_equal(source: dict[str, Any], key: str, expected: str, label: str) -> None:
    if source.get(key) != expected:
        raise HandAssetError(f"{label} {key} must be {expected!r}")


def _point3(value: object, label: str) -> Point3:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(
            isinstance(component, (int, float)) and not isinstance(component, bool)
            for component in value
        )
    ):
        raise HandAssetError(f"{label} must contain three numbers")
    result = (float(value[0]), float(value[1]), float(value[2]))
    if not all(math.isfinite(component) for component in result):
        raise HandAssetError(f"{label} must be finite")
    return result


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
