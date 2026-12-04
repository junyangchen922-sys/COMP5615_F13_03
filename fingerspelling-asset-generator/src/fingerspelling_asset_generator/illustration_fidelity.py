"""Opt-in, structure-first illustration profile; legacy export is unchanged."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import cast
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from cv_experiment.schema3 import SignSkeleton
from numpy.typing import NDArray

from . import line_art_renderer as lr
from . import pose_retarget as pr
from .hand_asset import RiggedHandAsset
from .mesh_deform import DeformedHandMesh, linear_blend_skin
from .surface_details import clip_detail_paths
from .surface_structure import depth_buffer, visible_structure
from .svg_asset import CameraSnapshot, SvgRenderOptions

PROFILE = "structure-first-v1"


@dataclass(frozen=True)
class FidelityIllustration:
    pose: pr.RetargetedPose
    art: lr.ProjectedLineArt
    meshes: tuple[DeformedHandMesh, DeformedHandMesh]
    structures: dict[str, tuple[lr.Polyline, ...]]
    cuff_points: dict[str, NDArray[np.float64]]
    visibility_masks: dict[str, NDArray[np.uint8]]


def retarget_fidelity(asset: RiggedHandAsset, skeleton: SignSkeleton) -> pr.RetargetedPose:
    """Preserve palm roots and finger thickness without moving any landmarks."""
    original = pr._retarget_pose(asset, skeleton, match_segment_lengths=True)
    transforms = original.bone_transforms.copy()
    for side, suffix in (("left", "L"), ("right", "R")):
        index = next(i for i, b in enumerate(asset.rig.bones) if b.name == f"hand.{suffix}")
        hand_transform = transforms[index].copy()
        base_rotation = hand_transform[:3, :3] / original.hand_scales[side]
        for i, bone in enumerate(asset.rig.bones):
            if not bone.name.endswith("." + suffix) or bone.name.startswith("hand."):
                continue
            if bone.name.startswith("forearm.") and skeleton.body.data_status == "default":
                # Default elbows are not observations. Only the short illustration cuff
                # follows the palm frame; the source body and hand skeleton are untouched.
                transforms[i] = hand_transform
                continue
            head, tail = pr._target_segment(bone.name, cast(pr.HandName, side), skeleton)
            if bone.name.startswith("palm_"):
                head = pr._apply(hand_transform, np.asarray(bone.rest_head))
            source = np.asarray(bone.rest_tail) - bone.rest_head
            source_length = np.linalg.norm(source)
            axis = source / source_length
            axial = float(np.linalg.norm(tail - head) / source_length)
            transverse = original.hand_scales[side]
            if bone.name.startswith(("f_", "thumb.")):
                prefix = bone.name.rsplit(".", 2)[0]
                ids = [
                    j
                    for j, b in enumerate(asset.rig.bones)
                    if b.name.startswith(prefix + ".") and b.name.endswith("." + suffix)
                ]
                transverse = float(
                    np.median([np.linalg.norm(original.bone_transforms[j, :3, 0]) for j in ids])
                )
            rotation = pr._direction_rotation(source, tail - head, base_rotation)
            transforms[i, :3, :3] = rotation @ (
                transverse * np.eye(3) + (axial - transverse) * np.outer(axis, axis)
            )
            transforms[i, :3, 3] = head - transforms[i, :3, :3] @ bone.rest_head
    transforms.setflags(write=False)
    # Palm roots intentionally retain their authored position; measure actual endpoint
    # error against the target finger/forearm tails, not the obsolete wrist-root rule.
    errors = {}
    for side, suffix in (("left", "L"), ("right", "R")):
        values = []
        for i, bone in enumerate(asset.rig.bones):
            if not bone.name.endswith("." + suffix) or bone.name.startswith(("hand.", "forearm.")):
                continue
            _, tail = pr._target_segment(bone.name, cast(pr.HandName, side), skeleton)
            values.append(
                float(np.linalg.norm(pr._apply(transforms[i], np.asarray(bone.rest_tail)) - tail))
            )
        errors[side] = max(values, default=0.0)
    return replace(
        original,
        bone_transforms=transforms,
        method="palm-root-axial-retarget-v1",
        max_endpoint_error_m=errors,
        render_skeleton=skeleton,
    )


def _deduplicate_structure(lines: tuple[lr.Polyline, ...]) -> tuple[lr.Polyline, ...]:
    selected = []
    for line in sorted(lines, key=lr._polyline_length, reverse=True):
        points = np.asarray(line)
        redundant = False
        for previous in selected:
            other = np.asarray(previous)
            dense = []
            for a, b in zip(other, other[1:], strict=False):
                dense.extend(
                    a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) * 5)))[:, None]
                )
            other = np.asarray(dense)
            # Reject the shorter near-parallel duplicate edge of a single folded surface.
            distances = np.linalg.norm(points[:, None, :] - other[None, :, :], axis=2).min(axis=1)
            a = points[-1] - points[0]
            b = other[-1] - other[0]
            cosine = abs(float(a @ b)) / max(float(np.linalg.norm(a) * np.linalg.norm(b)), 1e-9)
            if (
                np.median(distances) < 4.0
                or (np.min(distances) < 2.7 and np.median(distances) < 6.0)
            ) and cosine > 0.75:
                redundant = True
                break
        if not redundant:
            selected.append(line)
    return tuple(selected)


def prepare_fidelity_illustration(
    asset: RiggedHandAsset, skeleton: SignSkeleton, camera: CameraSnapshot
) -> FidelityIllustration:
    pose = retarget_fidelity(asset, skeleton)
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


def _open_cuff(
    lines: tuple[lr.Polyline, ...], cuff: NDArray[np.float64]
) -> tuple[lr.Polyline, ...]:
    if not len(cuff):
        return lines
    result = []
    for line in lines:
        # Resampling makes boundary removal independent of simplification vertex spacing.
        points = []
        for a, b in zip(line, line[1:], strict=False):
            x = np.asarray(a)
            y = np.asarray(b)
            n = max(1, int(np.linalg.norm(y - x) * 4))
            points.extend(x + (y - x) * np.linspace(0, 1, n, endpoint=False)[:, None])
        array = np.asarray(points)
        distance = np.linalg.norm(array[:, None, :] - cuff[None, :, :], axis=2).min(axis=1)
        valid = distance > 1.1
        if valid.all():
            result.append(line)
            continue
        start = int(np.flatnonzero(~valid)[0])
        array = np.roll(array, -start, axis=0)
        valid = np.roll(valid, -start)
        breaks = np.flatnonzero(np.diff(np.r_[False, valid, False]))
        for a, b in zip(breaks[::2], breaks[1::2], strict=True):
            part = array[a:b]
            if len(part) > 2 and np.linalg.norm(np.diff(part, axis=0), axis=1).sum() > 3:
                if (
                    np.linalg.norm(np.diff(part, axis=0), axis=1).sum() < 8
                    and np.min(np.linalg.norm(part[:, None, :] - cuff[None, :, :], axis=2)) < 8
                ):
                    continue
                # Keep the original geometry; only remove the artificial wrist cap.
                reduced = cv2.approxPolyDP(part.astype(np.float32), 0.16, False).reshape(-1, 2)
                result.append(tuple((float(x), float(y)) for x, y in reduced))
    return tuple(result)


def _rounded_command(line: lr.Polyline) -> str:
    """Round sub-unit polygon corners with local quadratic arcs.

    This only treats vectorization facets (bounded by 0.55 SVG unit); it cannot
    repair a bad pose, wrist kink, or missing structural boundary.
    """
    points = (
        cv2.approxPolyDP(np.asarray(line, dtype=np.float32), 0.13, False)
        .reshape(-1, 2)
        .astype(np.float64)
    )
    command = [f"M {lr._number(points[0, 0])} {lr._number(points[0, 1])}"]
    for i in range(1, len(points) - 1):
        previous, p, following = points[i - 1 : i + 2]
        a = p - previous
        b = following - p
        la = np.linalg.norm(a)
        lb = np.linalg.norm(b)
        if min(la, lb) < 1e-8:
            continue
        # A quadratic never leaves the adjacent-edge convex hull. Its displacement
        # from the original corner is <= half the trimming distance.
        trim = min(1.1, la * 0.4, lb * 0.4)
        x = p - a / la * trim
        y = p + b / lb * trim
        command.append(
            f"L {lr._number(x[0])} {lr._number(x[1])} "
            f"Q {lr._number(p[0])} {lr._number(p[1])} "
            f"{lr._number(y[0])} {lr._number(y[1])}"
        )
    command.append(f"L {lr._number(points[-1, 0])} {lr._number(points[-1, 1])}")
    return " ".join(command)


def render_fidelity_svg(
    illustration: FidelityIllustration, options: SvgRenderOptions, *, textures: bool = True
) -> str:
    art = illustration.art
    root = ET.fromstring(lr.render_bezier_line_art_svg(art, options))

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
        style_profile=PROFILE,
        publication_ready=False,
        illustration=art.diagnostics["fidelity"],
        texture_enabled=textures,
    )
    metadata.text = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return ET.tostring(root, encoding="unicode")
