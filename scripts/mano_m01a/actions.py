"""Asset-derived axes and native pose recipes. No observation fitting or templates."""

import numpy as np
from native import FINGERS, TIPS, unit
from scipy.spatial.transform import Rotation


def calibrate(vertices, joints, basis, side):
    # Palm side confirmed in audit-v01 surface views, separately for each asset.
    palm = basis[:, 2] * (1 if side == "right" else -1)
    result = {}
    for finger, ids in FINGERS.items():
        for k, idx in enumerate(ids):
            end = joints[ids[k + 1]] if k < 2 else vertices[TIPS[finger]]
            along = unit(end - joints[idx])
            flex = unit(np.cross(along, palm))
            result[str(idx)] = {
                "finger": finger,
                "joint_index": k,
                "longitudinal_native": along.tolist(),
                "flexion_native": flex.tolist(),
                "palmward_native": palm.tolist(),
                "axis_source": (
                    "derived from this asset beta=0 neutral joints and tip; identity bind "
                    "rotations; not authored anatomical axes"
                ),
                "direction_evidence": (
                    "positive infinitesimal distal displacement projects onto visually "
                    "identified palm normal; independently measured +/-10 degree native "
                    "scans"
                ),
            }
    return result, palm


def bend(pose, axes, finger, angles):
    for idx, angle in zip(FINGERS[finger], angles, strict=True):
        pose[idx - 1] = np.array(axes[str(idx)]["flexion_native"]) * np.deg2rad(angle)


def thumb_opposition(pose, axes, basis, stage):
    # CMC has three rotations. In-plane adduction, palmward abduction, then roll.
    # A candidate recipe, not an authored rig or clinically validated axis set.
    long = np.array(axes["13"]["longitudinal_native"])
    palm = np.array(axes["13"]["palmward_native"])
    inward = -basis[:, 0]
    target = unit(inward - np.dot(inward, long) * long)
    adduction = unit(np.cross(long, target))
    abduction = np.array(axes["13"]["flexion_native"])
    # Sign of roll selected from geometry, separately for left and right assets:
    # turn thumb pad normal toward the index-side direction.
    roll_sign = np.sign(np.dot(np.cross(long, palm), target))
    rot = (
        Rotation.from_rotvec(adduction * np.deg2rad(18 * stage))
        * Rotation.from_rotvec(abduction * np.deg2rad(24 * stage))
        * Rotation.from_rotvec(long * np.deg2rad(25 * stage * roll_sign))
    )
    pose[12] = rot.as_rotvec()
    for idx, angle in ((14, 12 * stage), (15, 10 * stage)):
        pose[idx - 1] = np.array(axes[str(idx)]["flexion_native"]) * np.deg2rad(angle)


def recipes(axes, basis):
    def z():
        return np.zeros((15, 3))

    yield (
        "open",
        z(),
        {"kind": "identity bind pose", "status": "native parameter fixture, not human truth"},
    )
    for finger in FINGERS:
        for stage, angles in [
            ("small", (10, 15, 8)),
            ("medium", (25, 40, 20)),
            ("deep", (45, 65, 35)),
        ]:
            p = z()
            bend(p, axes, finger, angles)
            yield (
                f"{finger}_{stage}",
                p,
                {"kind": "single finger coordinated flexion", "degrees": angles, "finger": finger},
            )
    for k in (1, 2, 3):
        p = z()
        thumb_opposition(p, axes, basis, k / 2)
        yield (
            f"thumb_opposition_{k}",
            p,
            {
                "kind": "thumb opposition candidate",
                "stage": k / 2,
                "status": "requires visual review; no contact constraint",
            },
        )
    for name, angles in [("loose_fist", (35, 50, 25)), ("fist_candidate", (65, 85, 45))]:
        p = z()
        for f in ("index", "middle", "ring", "pinky"):
            bend(p, axes, f, angles)
        thumb_opposition(p, axes, basis, 1)
        yield (
            name,
            p,
            {
                "kind": "multi-finger flexion with thumb candidate",
                "degrees": angles,
                "status": "not validated natural fist; no collision solve",
            },
        )
    p = z()
    for f, angles in [
        ("index", (15, 30, 15)),
        ("middle", (45, 65, 35)),
        ("ring", (30, 45, 20)),
        ("pinky", (55, 75, 40)),
    ]:
        bend(p, axes, f, angles)
    thumb_opposition(p, axes, basis, 0.5)
    yield "asymmetric", p, {"kind": "asymmetric candidate", "status": "not a product template"}
    p = z()
    bend(p, axes, "index", (45, 55, 25))
    thumb_opposition(p, axes, basis, 1.5)
    yield (
        "pinch_candidate",
        p,
        {
            "kind": "thumb/index approach candidate",
            "status": "no target or solver; proximity is not established skin contact",
        },
    )


def scans(axes):
    for idx in range(1, 16):
        for deg in (-10, 10):
            p = np.zeros((15, 3))
            p[idx - 1] = np.array(axes[str(idx)]["flexion_native"]) * np.deg2rad(deg)
            yield f"joint{idx:02d}_{'plus' if deg > 0 else 'minus'}10", p, idx, deg


def closure_candidates(axes, basis):
    """Small bounded pose-setting correction; original recipes remain unchanged."""
    for name, pattern in [
        (
            "closed_fist_candidate",
            {
                "index": (75, 100, 45),
                "middle": (80, 100, 50),
                "ring": (80, 95, 50),
                "pinky": (75, 95, 45),
            },
        ),
        (
            "relaxed_closed_candidate",
            {
                "index": (55, 80, 35),
                "middle": (60, 85, 40),
                "ring": (60, 80, 40),
                "pinky": (55, 80, 35),
            },
        ),
    ]:
        p = np.zeros((15, 3))
        for finger, angles in pattern.items():
            bend(p, axes, finger, angles)
            idx = FINGERS[finger][0]
            old = np.array(axes[str(idx)]["longitudinal_native"])
            palm = np.array(axes[str(idx)]["palmward_native"])
            # Align MCP longitudinal direction to central finger's in-plane ray.
            target = unit(basis[:, 1] - np.dot(basis[:, 1], palm) * palm)
            axis = np.cross(old, target)
            norm = np.linalg.norm(axis)
            align = Rotation.from_rotvec(
                axis / max(norm, 1e-12) * np.arctan2(norm, np.dot(old, target))
            )
            flex = Rotation.from_rotvec(unit(np.cross(target, palm)) * np.deg2rad(angles[0]))
            p[idx - 1] = (flex * align).as_rotvec()
        thumb_opposition(p, axes, basis, 1.5)
        yield (
            name,
            p,
            {
                "kind": "pose-setting revision: MCP fan closure + digit-specific angles",
                "degrees_by_finger": pattern,
                "status": "candidate, not natural-fist truth; no shape or mesh adjustment",
            },
        )
