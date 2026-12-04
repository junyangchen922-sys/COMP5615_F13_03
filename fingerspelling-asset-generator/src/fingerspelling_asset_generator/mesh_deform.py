"""Deterministic CPU mesh deformation for rigged-hand runtime assets."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .hand_asset import CreaseCurve, HandMesh


class MeshDeformationError(ValueError):
    """Raised when mesh deformation inputs violate the runtime contract."""


@dataclass(frozen=True, slots=True)
class DeformedHandMesh:
    vertices: NDArray[np.float64]
    faces: NDArray[np.int64]
    method: str = "lbs-v1"
    source_mesh: HandMesh | None = None


@dataclass(frozen=True, slots=True)
class DeformedCrease:
    curve_id: str
    hand: str
    points: NDArray[np.float64]


def linear_blend_skin(
    mesh: HandMesh,
    bone_transforms: NDArray[np.floating],
) -> DeformedHandMesh:
    """Apply global 4x4 bone transforms using all validated influences per vertex."""
    transforms = np.asarray(bone_transforms, dtype=np.float64)
    if transforms.ndim != 3 or transforms.shape[1:] != (4, 4):
        raise MeshDeformationError("bone transforms must have shape (B, 4, 4)")
    if len(transforms) == 0 or not np.all(np.isfinite(transforms)):
        raise MeshDeformationError("bone transforms must be finite and non-empty")
    expected_last_row = np.asarray([0.0, 0.0, 0.0, 1.0])
    if not np.allclose(transforms[:, 3, :], expected_last_row, atol=1e-9, rtol=0.0):
        raise MeshDeformationError("bone transforms must be affine matrices")
    if np.any(mesh.joint_indices >= len(transforms)):
        raise MeshDeformationError("mesh joint index is outside bone transforms")

    homogeneous = np.column_stack((mesh.vertices, np.ones(len(mesh.vertices), dtype=np.float64)))
    selected = transforms[mesh.joint_indices]
    candidates = np.einsum("nkij,nj->nki", selected, homogeneous)
    blended = np.einsum("nk,nki->ni", mesh.joint_weights, candidates)
    w = blended[:, 3]
    if not np.all(np.isfinite(blended)) or np.any(np.abs(w) <= 1e-12):
        raise MeshDeformationError("deformation produced invalid homogeneous vertices")
    vertices = blended[:, :3] / w[:, np.newaxis]
    vertices = np.asarray(vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    vertices.setflags(write=False)
    faces.setflags(write=False)
    return DeformedHandMesh(vertices, faces, source_mesh=mesh)


def deform_crease(
    curve: CreaseCurve,
    deformed_mesh: DeformedHandMesh,
) -> DeformedCrease:
    """Evaluate a barycentric crease curve on the deformed surface."""
    points: list[NDArray[np.float64]] = []
    for surface_point in curve.points:
        if surface_point.triangle >= len(deformed_mesh.faces):
            raise MeshDeformationError(f"crease {curve.curve_id} triangle is outside deformed mesh")
        vertex_ids = deformed_mesh.faces[surface_point.triangle]
        triangle = deformed_mesh.vertices[vertex_ids]
        barycentric = np.asarray(surface_point.barycentric, dtype=np.float64)
        points.append(np.einsum("i,ij->j", barycentric, triangle))
    result = np.asarray(points, dtype=np.float64)
    if result.shape != (len(curve.points), 3) or not np.all(np.isfinite(result)):
        raise MeshDeformationError(f"crease {curve.curve_id} produced invalid surface points")
    result.setflags(write=False)
    return DeformedCrease(curve.curve_id, curve.hand, result)
