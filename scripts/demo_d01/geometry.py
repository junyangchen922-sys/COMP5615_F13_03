"""Fixed-shape directional preview using the established complete-pose FK.

This is not a new anatomical solver. Targets remain observations; authored bind
translations and one import-time uniform scale per hand stay fixed during edits.
"""

from dataclasses import replace

import numpy as np
from fingerspelling_asset_generator import pose_retarget as pr
from fingerspelling_asset_generator.hand_asset import discover_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin

from cv_experiment.schema3 import Vec3
from scripts.pose_phase1.rig import CompletePose, load_rig, rigid_inverse, transform


def preview(skeleton, scales=None):
    asset = discover_rigged_hand_asset()
    # Existing validation rejects degenerate/invalid observations before any preview mutation.
    report = pr.validate_pose(skeleton)
    if not report.can_export:
        raise ValueError("Invalid targets: " + ", ".join(sorted({x.code for x in report.issues})))
    all_skin = np.tile(np.eye(4), (len(asset.rig.bones), 1, 1))
    poses, diagnostics, chosen, solved = {}, {}, {}, {}
    for side in ("left", "right"):
        rig = load_rig(asset, side)
        hand = getattr(skeleton, side + "_hand")
        points = np.array([[p.x, p.y, p.z] for p in hand.landmarks])
        restframe, wrist, middle = pr._rest_palm_frame(asset, side)
        rotation = pr._palm_frame(*[points[i] for i in (0, 5, 9, 17)]) @ restframe.T
        scale = (
            float(scales[side])
            if scales
            else float(np.linalg.norm(points[9] - points[0]) / np.linalg.norm(middle - wrist))
        )
        if not np.isfinite(scale) or not 0.1 < scale < 10:
            raise ValueError("Hand scale is outside the supported preview range")
        chosen[side] = scale
        # FK is evaluated at asset scale; a single global similarity follows it.
        palm = transform(rotation @ rig.bind_world[rig.palm, :3, :3], points[0] / scale)
        local = np.tile(np.eye(3), (len(rig.names), 1, 1))
        pose = CompletePose(palm, local)
        for i, name in enumerate(rig.names):
            if name.startswith(("hand.", "forearm.", "palm_")):
                continue
            head, tail = pr._target_segment(name, side, skeleton)
            bone = asset.rig.bones[rig.asset_indices[i]]
            rot = pr._direction_rotation(
                np.asarray(bone.rest_tail) - bone.rest_head, tail - head, rotation
            )
            world = rig.fk(pose)
            parent = rig.parents[i]
            desired = rot @ rig.bind_world[i, :3, :3]
            local[i] = rig.bind_local[i, :3, :3].T @ world[parent, :3, :3].T @ desired
        world = rig.fk(pose)
        skin = world @ np.array([rigid_inverse(b) for b in rig.bind_world])
        skin[:, :3, :] *= scale
        all_skin[list(rig.asset_indices)] = skin
        output = rig.points(world) * scale
        errors = np.linalg.norm(output - points, axis=1)
        palm_span = max(np.linalg.norm(points[9] - points[0]), 1e-8)
        if errors.max() / palm_span > 1.25:
            raise ValueError(
                "Targets cannot be represented without stretching. Previous preview retained."
            )
        solved[side] = replace(hand, landmarks=tuple(Vec3(*p) for p in output))
        poses[side] = pose.to_dict(rig)
        diagnostics[side] = {
            "max_target_error_m": float(errors.max()),
            "errors_m": errors.tolist(),
            "axes_source": rig.axes_source,
            "fixed_bone_lengths_m": (rig.lengths * scale).tolist(),
            "status": "approximate_directional_preview",
            "anatomical_constraints_solved": False,
            "collision_validated": False,
        }
    meshes = [linear_blend_skin(m, all_skin) for m in (asset.left_mesh, asset.right_mesh)]
    actual = replace(skeleton, left_hand=solved["left"], right_hand=solved["right"])
    return asset, meshes, actual, all_skin, chosen, poses, diagnostics
