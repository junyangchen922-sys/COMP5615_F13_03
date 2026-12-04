from __future__ import annotations

import numpy as np
import pytest

from fingerspelling_asset_generator.hand_asset import (
    CreaseCurve,
    HandMesh,
    SurfacePoint,
)
from fingerspelling_asset_generator.mesh_deform import (
    MeshDeformationError,
    deform_crease,
    linear_blend_skin,
)


def _mesh(
    joint_indices: np.ndarray | None = None,
    joint_weights: np.ndarray | None = None,
) -> HandMesh:
    vertices = np.asarray(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        dtype=np.float64,
    )
    faces = np.asarray([[0, 1, 2]], dtype=np.int64)
    indices = (
        np.zeros((3, 4), dtype=np.int64)
        if joint_indices is None
        else joint_indices
    )
    weights = (
        np.tile([1.0, 0.0, 0.0, 0.0], (3, 1))
        if joint_weights is None
        else joint_weights
    )
    return HandMesh("left", vertices, faces, indices, weights)


def _identity(count: int = 1) -> np.ndarray:
    return np.repeat(np.eye(4, dtype=np.float64)[None, :, :], count, axis=0)


def test_identity_skinning_preserves_mesh() -> None:
    mesh = _mesh()

    result = linear_blend_skin(mesh, _identity())

    assert result.method == "lbs-v1"
    assert np.array_equal(result.vertices, mesh.vertices)
    assert np.array_equal(result.faces, mesh.faces)
    assert result.vertices.flags.writeable is False


def test_single_bone_translation_moves_every_vertex() -> None:
    transforms = _identity()
    transforms[0, :3, 3] = [2.0, -1.0, 0.5]

    result = linear_blend_skin(_mesh(), transforms)

    np.testing.assert_allclose(
        result.vertices,
        [[2.0, -1.0, 0.5], [3.0, -1.0, 0.5], [2.0, 0.0, 0.5]],
    )


def test_weights_blend_two_bone_transforms() -> None:
    indices = np.tile([0, 1, 0, 0], (3, 1))
    weights = np.tile([0.25, 0.75, 0.0, 0.0], (3, 1))
    transforms = _identity(2)
    transforms[1, 0, 3] = 4.0

    result = linear_blend_skin(_mesh(indices, weights), transforms)

    assert result.vertices[:, 0] == pytest.approx([3.0, 4.0, 3.0])


def test_rejects_non_affine_or_missing_bone_transform() -> None:
    transforms = _identity()
    transforms[0, 3, 0] = 1.0
    with pytest.raises(MeshDeformationError, match="affine"):
        linear_blend_skin(_mesh(), transforms)

    indices = np.tile([1, 0, 0, 0], (3, 1))
    with pytest.raises(MeshDeformationError, match="outside"):
        linear_blend_skin(_mesh(indices), _identity())


def test_crease_follows_deformed_triangle_barycentric_position() -> None:
    transforms = _identity()
    transforms[0, :3, 3] = [1.0, 2.0, 3.0]
    deformed = linear_blend_skin(_mesh(), transforms)
    curve = CreaseCurve(
        "left-palm-01",
        "left",
        (
            SurfacePoint(0, (0.5, 0.5, 0.0)),
            SurfacePoint(0, (0.0, 0.25, 0.75)),
        ),
    )

    result = deform_crease(curve, deformed)

    assert result.curve_id == "left-palm-01"
    np.testing.assert_allclose(
        result.points,
        [[1.5, 2.0, 3.0], [1.25, 2.75, 3.0]],
    )
    assert result.points.flags.writeable is False
