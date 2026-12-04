"""Frozen 1471aa4 projection adapter accepting COMPLETE skinning matrices.

Only the first retargeting call is removed from prepare_fidelity_illustration.
A never invokes point-based reconstruction. Skeleton supplies fixed canvas anchors
and optional detail semantics, NOT the mesh pose. B parity is tested byte-for-byte.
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
    asset: RiggedHandAsset, skeleton: SignSkeleton, camera: CameraSnapshot, pose: RetargetedPose
) -> FidelityIllustration:
    meshes = (
        linear_blend_skin(asset.left_mesh, pose.bone_transforms),
        linear_blend_skin(asset.right_mesh, pose.bone_transforms),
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


# Diagnostic fallback only: the common visibility / structure processing remains.
# The production rejection is recorded; this never replaces the baseline SVG.


def render_diagnostic_svg(
    illustration: FidelityIllustration, options: SvgRenderOptions, *, textures: bool = True
) -> str:
    art = illustration.art
    root = ET.fromstring(lr.render_line_art_svg(art, options))

    def tag(name: str) -> str:
        return "{" + lr.SVG_NAMESPACE + "}" + name

    for side in ("left", "right"):
        group = next((e for e in root.iter() if e.get("id") == "hand-" + side), None)
        if group is None:
            continue
        group.attrib.pop("clip-path", None)

        def visible(paths, side=side):
            return clip_detail_paths(
                paths,
                illustration.visibility_masks[side],
                art.view_box,
                pixels_per_unit=3,
                minimum_fragment_length=1.5,
                samples_per_unit=6.0,
            )

        contours = next(e for e in group if e.get("id") == side + "-outer-contours")
        for child in list(contours):
            contours.remove(child)
        for i, line in enumerate(
            visible(_open_cuff(getattr(art, side), illustration.cuff_points[side]))
        ):
            ET.SubElement(
                contours,
                tag("path"),
                {
                    "id": f"{side}-contour-{i}",
                    "class": "outer-contour",
                    "d": _rounded_command(line),
                },
            )
        details = next(e for e in group if e.get("id") == side + "-anatomical-details")
        for child in list(details):
            details.remove(child)
        structural = ET.SubElement(
            group, tag("g"), {"class": "visible-structure", "stroke-width": "1.8"}
        )
        for i, line in enumerate(illustration.structures[side]):
            ET.SubElement(
                structural,
                tag("path"),
                {
                    "id": f"{side}-structure-{i}",
                    "class": "occlusion-boundary",
                    "d": _rounded_command(line),
                },
            )
        if textures:
            for detail in getattr(art, side + "_details"):
                if detail.kind not in ("joint-crease", "dorsal-knuckle"):
                    continue
                skeleton = illustration.pose.render_skeleton
                if skeleton is not None:
                    finger = next(
                        (
                            f
                            for f in ("thumb", "index", "middle", "ring", "pinky")
                            if "-" + f + "-" in detail.line_id
                        ),
                        None,
                    )
                    if finger is None:
                        continue
                    start = {"thumb": 1, "index": 5, "middle": 9, "ring": 13, "pinky": 17}[finger]
                    hand = getattr(skeleton, side + "_hand")
                    points = np.asarray(
                        [[v.x, v.y, v.z] for v in hand.landmarks[start : start + 4]]
                    )
                    segments = np.diff(points, axis=0)
                    unit = segments / np.maximum(np.linalg.norm(segments, axis=1)[:, None], 1e-12)
                    if np.min(np.sum(unit[:-1] * unit[1:], axis=1)) < 0.75:
                        continue
                pts = np.asarray(detail.points)
                segment = np.linalg.norm(np.diff(pts, axis=0), axis=1)
                distance = np.r_[0, np.cumsum(segment)]
                length = distance[-1]
                if length < 2.5:
                    continue
                # Short joint accents retain surface attachment; no full-width seams.
                half = min(1.4, length * 0.18)
                sample = np.linspace(length * 0.5 - half, length * 0.5 + half, 5)
                part = np.column_stack([np.interp(sample, distance, pts[:, j]) for j in (0, 1)])
                if illustration.structures[side]:
                    boundaries = np.asarray(
                        [p for line in illustration.structures[side] for p in line]
                    )
                    if (
                        np.min(np.linalg.norm(part[:, None, :] - boundaries[None, :, :], axis=2))
                        < 2
                    ):
                        continue
                for j, fragment in enumerate(visible((tuple(map(tuple, part)),))):
                    ET.SubElement(
                        details,
                        tag("path"),
                        {
                            "id": f"{detail.line_id}-{j}",
                            "class": "joint-crease",
                            "d": _rounded_command(fragment),
                        },
                    )
    for child in list(root):
        if child.tag == tag("defs"):
            root.remove(child)
    metadata = next(e for e in root if e.tag == tag("metadata"))
    record = json.loads(metadata.text or "{}")
    record.update(
        phase0_diagnostic_only=True,
        serialization_reason="baseline-bezier-validation-rejected; common postprocessing retained",
        style_profile=PROFILE,
        publication_ready=False,
        illustration=art.diagnostics["fidelity"],
        texture_enabled=textures,
    )
    metadata.text = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return ET.tostring(root, encoding="unicode")
