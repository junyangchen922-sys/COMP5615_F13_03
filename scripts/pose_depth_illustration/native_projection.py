"""Experimental supplied-mesh variant of the frozen complete-pose projection.

Only an explicit native evaluated-mesh input is added. The historical adapter
and production exporter are unchanged. Used to isolate native weight defects.
"""

import json
from dataclasses import replace
from typing import cast
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator.hand_asset import RiggedHandAsset
from fingerspelling_asset_generator.illustration_fidelity import (
    PROFILE,
    FidelityIllustration,
    _deduplicate_structure,
    _open_cuff,
    _rounded_command,
)
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_retarget import RetargetedPose
from fingerspelling_asset_generator.surface_details import clip_detail_paths
from fingerspelling_asset_generator.surface_structure import depth_buffer, visible_structure
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions

from cv_experiment.schema3 import SignSkeleton


def project_complete_pose(
    asset: RiggedHandAsset,
    skeleton: SignSkeleton,
    camera: CameraSnapshot,
    pose: RetargetedPose,
    supplied_meshes=None,
) -> FidelityIllustration:
    meshes = (
        supplied_meshes
        if supplied_meshes is not None
        else (
            linear_blend_skin(asset.left_mesh, pose.bone_transforms),
            linear_blend_skin(asset.right_mesh, pose.bone_transforms),
        )
    )
    art = lr.project_mesh_line_art(skeleton, camera, *meshes)
    direction = lr._unit(np.asarray(camera.direction), "direction")
    right = lr._unit(np.cross(direction, camera.view_up), "camera right")
    up = np.cross(right, direction)
    origin = np.asarray(
        [
            [getattr(p, a) for a in "xyz"]
            for p in (skeleton.body.left_shoulder, skeleton.body.right_shoulder)
        ]
    ).mean(axis=0)
    projected = [
        lr._project_vertices(m.vertices, origin, right, up, art.scale, art.anchor) for m in meshes
    ]
    depths = [
        depth_buffer(p, m.vertices, m.faces, direction, art.view_box)
        for p, m in zip(projected, meshes, strict=True)
    ]
    combined = np.minimum(*depths)
    structures = {}
    cuffs = {}
    diagnostics = dict(art.diagnostics)
    visibility = {}
    visibility_masks = {}
    for index, (side, mesh, p, z) in enumerate(
        zip(("left", "right"), meshes, projected, depths, strict=True)
    ):
        lines, diag = visible_structure(p, mesh, direction, combined, z, art.view_box)
        structures[side] = _deduplicate_structure(lines)
        diagnostics[side] = dict(cast(dict[str, object], diagnostics[side]), structure=diag)
        if asset.semantic_regions:
            ids = sorted({v for edge in asset.semantic_regions.cuff_edges[side] for v in edge})
            cuffs[side] = p[ids]
        else:
            cuffs[side] = np.empty((0, 2))
        other = depths[1 - index]
        present = np.isfinite(z) & np.isfinite(other)
        hidden = np.zeros(z.shape, np.uint8)
        delta = np.zeros(z.shape)
        delta[present] = other[present] - z[present]
        other_wins = delta < -0.0015
        mean_own = float(np.mean(mesh.vertices @ direction))
        mean_other = float(np.mean(meshes[1 - index].vertices @ direction))
        if (mean_other, 1 - index) < (mean_own, index):
            other_wins |= np.abs(delta) <= 0.0015
        hidden[present & other_wins] = 255
        # Clip the occluder's region only; never clip the hand's own stroke at its
        # own silhouette (that caused half-width strokes and jagged round tips).
        hidden = cv2.dilate(hidden, np.ones((7, 7), np.uint8))
        visibility_masks[side] = np.asarray(255 - hidden, dtype=np.uint8)
        visibility[side] = lr._mask_region_paths(visibility_masks[side], art.view_box, 3)
    diagnostics["fidelity"] = {
        "profile": PROFILE,
        "hand_landmarks_changed": False,
        "palm_roots": "authored-rest-root-transformed-by-hand-frame",
        "finger_width": "median-chain-scale-independent-of-segment-length",
        "cuff_policy": "palm-frame-for-default-body"
        if skeleton.body.data_status == "default"
        else "observed-forearm",
        "cuff_end": "open-illustration-boundary",
        "structural_lines": "visible-mesh-silhouette-edges",
        "texture_policy": "short-central-joint-accents-only",
        "visibility_serialization": "baked-vector-fragments-qt-compatible",
        "authored_crease_resource": "none",
        "visual_acceptance": "pending",
    }
    art = replace(
        art, detail_profile=PROFILE, diagnostics=diagnostics, visibility_regions=visibility
    )
    return FidelityIllustration(pose, art, meshes, structures, cuffs, visibility_masks)
