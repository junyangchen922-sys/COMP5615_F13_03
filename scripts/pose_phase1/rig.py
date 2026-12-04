"""Complete rigid hand pose: authored hierarchy, immutable shape, explicit skinning.

Column-vector convention. P_i = P_parent @ bind_local_i @ delta_rotation_i.
The externally placed palm is the pose root, but the authored forearm->hand
relationship is retained by evaluating that one edge in reverse.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rigid_rotation(r, tolerance=2e-4):
    r = np.asarray(r, float)
    if r.shape != (3, 3) or not np.isfinite(r).all():
        raise ValueError("Rotation must be finite 3x3")
    u, s, vt = np.linalg.svd(r)
    if max(abs(s - 1)) > tolerance or np.linalg.det(r) <= 0:
        raise ValueError("Scale/shear/reflection is not a pose rotation")
    return u @ vt


def transform(rotation=None, translation=None):
    t = np.eye(4)
    if rotation is not None:
        t[:3, :3] = rotation
    if translation is not None:
        t[:3, 3] = translation
    return t


def rigid_inverse(t):
    q = np.eye(4)
    q[:3, :3] = t[:3, :3].T
    q[:3, 3] = -q[:3, :3] @ t[:3, 3]
    return q


@dataclass(frozen=True)
class CompletePose:
    palm_world: np.ndarray
    local_rotations: np.ndarray
    auxiliary_forearm_world: np.ndarray | None = None

    def validate(self, rig):
        if self.palm_world.shape != (4, 4) or not np.isfinite(self.palm_world).all():
            raise ValueError("Invalid palm transform")
        if not np.allclose(self.palm_world[3], [0, 0, 0, 1], atol=1e-10):
            raise ValueError("Invalid homogeneous transform")
        rigid_rotation(self.palm_world[:3, :3], 1e-8)
        if self.local_rotations.shape != (len(rig.names), 3, 3):
            raise ValueError("Wrong local rotation count")
        for r in self.local_rotations:
            rigid_rotation(r, 1e-8)
        if not np.allclose(self.local_rotations[rig.forearm], np.eye(3), atol=1e-10):
            raise ValueError("Forearm root rotation is represented by palm_world, not duplicated")

        if rig.parents[rig.palm] < 0 and not np.allclose(
            self.local_rotations[rig.palm], np.eye(3), atol=1e-10
        ):
            raise ValueError("Independent palm root is represented by palm_world")
        if self.auxiliary_forearm_world is not None:
            if rig.parents[rig.palm] >= 0:
                raise ValueError("Authored connected forearm must be derived from the palm edge")
            t = self.auxiliary_forearm_world
            if (
                t.shape != (4, 4)
                or not np.isfinite(t).all()
                or not np.allclose(t[3], [0, 0, 0, 1], atol=1e-10)
            ):
                raise ValueError("Invalid auxiliary root transform")
            rigid_rotation(t[:3, :3], 1e-8)

    def to_dict(self, rig):
        self.validate(rig)
        return {
            "schema": "complete-hand-pose/1.0",
            "rig_sha256": rig.fingerprint,
            "shape_id": rig.shape_id,
            "side": rig.side,
            "convention": "column-vector; parent @ bind_local @ delta; quaternion xyzw",
            "palm_world_pose_transform": self.palm_world.tolist(),
            "auxiliary_forearm_world_pose_transform": None
            if self.auxiliary_forearm_world is None
            else self.auxiliary_forearm_world.tolist(),
            "local_delta_quaternions_xyzw": {
                n: Rotation.from_matrix(r).as_quat().tolist()
                for n, r in zip(rig.names, self.local_rotations, strict=True)
            },
            "skinning_matrices": "derived separately as posed_world @ inverse_bind_world",
            "publication_ready": False,
        }

    @classmethod
    def from_dict(cls, rig, data):
        if data["schema"] != "complete-hand-pose/1.0" or data["rig_sha256"] != rig.fingerprint:
            raise ValueError("Pose/rig contract mismatch")
        if data["shape_id"] != rig.shape_id or data["side"] != rig.side:
            raise ValueError("Pose/shape mismatch")
        mapping = data["local_delta_quaternions_xyzw"]
        if set(mapping) != set(rig.names):
            raise ValueError("Missing or extra bone rotations")
        quats = np.array([mapping[n] for n in rig.names], float)
        if not np.isfinite(quats).all() or not np.allclose(
            np.linalg.norm(quats, axis=1), 1, atol=1e-8
        ):
            raise ValueError("Invalid unit quaternion")
        pose = cls(
            np.asarray(data["palm_world_pose_transform"], float),
            Rotation.from_quat(quats).as_matrix(),
            None
            if data.get("auxiliary_forearm_world_pose_transform") is None
            else np.asarray(data["auxiliary_forearm_world_pose_transform"], float),
        )
        pose.validate(rig)
        return pose


@dataclass(frozen=True)
class CanonicalRig:
    side: str
    shape_id: str
    names: tuple[str, ...]
    parents: tuple[int, ...]
    asset_indices: tuple[int, ...]
    bind_world: np.ndarray
    bind_local: np.ndarray
    tails_local: np.ndarray
    lengths: np.ndarray
    axes_source: str
    source: dict
    palm: int
    forearm: int
    point_bones: np.ndarray
    point_local: np.ndarray
    ancestry: np.ndarray

    def to_dict(self):
        return {
            "schema": "canonical-hand-rig/1.0",
            "side": self.side,
            "shape_id": self.shape_id,
            "unit": "m",
            "shape_policy": "selected canonical mesh; immutable lengths/width; no pose scale",
            "axes_source": self.axes_source,
            "source": self.source,
            "palm": self.palm,
            "forearm": self.forearm,
            "bones": [
                {
                    "name": n,
                    "parent": None if p < 0 else self.names[p],
                    "asset_index": ai,
                    "bind_world": w.tolist(),
                    "bind_local": local_bind.tolist(),
                    "tail_local": tail.tolist(),
                    "canonical_length_m": float(length),
                }
                for n, p, ai, w, local_bind, tail, length in zip(
                    self.names,
                    self.parents,
                    self.asset_indices,
                    self.bind_world,
                    self.bind_local,
                    self.tails_local,
                    self.lengths,
                    strict=True,
                )
            ],
            "point_bones": self.point_bones.tolist(),
            "point_local": self.point_local.tolist(),
        }

    @classmethod
    def from_dict(cls, data):
        if data["schema"] != "canonical-hand-rig/1.0" or data["unit"] != "m":
            raise ValueError("Unsupported rig schema or units")
        bones = data["bones"]
        names = tuple(b["name"] for b in bones)
        if len(set(names)) != len(names):
            raise ValueError("Duplicate bone names")
        lookup = {n: i for i, n in enumerate(names)}
        parents = tuple(-1 if b["parent"] is None else lookup[b["parent"]] for b in bones)
        if any(p >= i for i, p in enumerate(parents)) or sum(p < 0 for p in parents) not in (1, 2):
            raise ValueError("Invalid hierarchy")
        world = np.array([b["bind_world"] for b in bones], float)
        local = np.array([b["bind_local"] for b in bones], float)
        tails = np.array([b["tail_local"] for b in bones], float)
        lengths = np.array([b["canonical_length_m"] for b in bones], float)
        if (
            world.shape != (len(names), 4, 4)
            or local.shape != world.shape
            or not np.isfinite(world).all()
            or not np.isfinite(local).all()
        ):
            raise ValueError("Invalid bind transforms")
        for i, p in enumerate(parents):
            rigid_rotation(world[i, :3, :3], 1e-8)
            if not np.allclose(world[i, 3], [0, 0, 0, 1], atol=1e-10):
                raise ValueError("Invalid bind homogeneous row")
            expected = world[i] if p < 0 else rigid_inverse(world[p]) @ world[i]
            if not np.allclose(expected, local[i], atol=1e-10):
                raise ValueError("Bind world/local mismatch")
        if (
            tails.shape != (len(names), 3)
            or not np.isfinite(tails).all()
            or not (lengths > 0).all()
            or not np.allclose(np.linalg.norm(tails, axis=1), lengths, atol=1e-10)
        ):
            raise ValueError("Invalid canonical lengths")
        pb = np.array(data["point_bones"], int)
        pl = np.array(data["point_local"], float)
        if (
            pb.shape != (21,)
            or pl.shape != (21, 3)
            or not np.isfinite(pl).all()
            or (pb < 0).any()
            or (pb >= len(names)).any()
        ):
            raise ValueError("Invalid observation mapping")
        ancestry = np.zeros((21, len(names)), bool)
        for k, i in enumerate(pb):
            while i >= 0:
                ancestry[k, i] = True
                i = parents[i]
        rig = cls(
            data["side"],
            data["shape_id"],
            names,
            parents,
            tuple(b["asset_index"] for b in bones),
            world,
            local,
            tails,
            lengths,
            data["axes_source"],
            data["source"],
            data["palm"],
            data["forearm"],
            pb,
            pl,
            ancestry,
        )
        if parents[rig.palm] not in (-1, rig.forearm) or {
            i for i, p in enumerate(parents) if p < 0
        } != ({rig.forearm, rig.palm} if parents[rig.palm] < 0 else {rig.forearm}):
            raise ValueError("Invalid palm/forearm contract")
        rig.bind_pose().validate(rig)
        return rig

    @property
    def fingerprint(self):
        return hashlib.sha256(
            json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    def bind_pose(self):
        return CompletePose(
            self.bind_world[self.palm].copy(), np.tile(np.eye(3), (len(self.names), 1, 1))
        )

    def fk(self, pose, *, validate=True):
        if validate:
            pose.validate(self)
        world = np.empty_like(self.bind_world)
        if self.parents[self.palm] >= 0:
            palm_edge = self.bind_local[self.palm] @ transform(pose.local_rotations[self.palm])
            world[self.forearm] = pose.palm_world @ rigid_inverse(palm_edge)
        else:
            # FPS declares independent roots. Preserve that fact; use a documented
            # rigid cuff-following policy only when no explicit root pose is supplied.
            world[self.forearm] = (
                pose.auxiliary_forearm_world
                if pose.auxiliary_forearm_world is not None
                else pose.palm_world
                @ rigid_inverse(self.bind_world[self.palm])
                @ self.bind_world[self.forearm]
            )
            world[self.palm] = pose.palm_world
        for i, parent in enumerate(self.parents):
            if i == self.forearm or (i == self.palm and parent < 0):
                continue
            world[i] = world[parent] @ self.bind_local[i] @ transform(pose.local_rotations[i])
        return world

    def skinning(self, pose):
        world = self.fk(pose)
        return world @ np.array([rigid_inverse(x) for x in self.bind_world])

    def points(self, world):
        t = world[self.point_bones]
        return np.einsum("nij,nj->ni", t[:, :3, :3], self.point_local) + t[:, :3, 3]

    def import_skinning(self, matrices, tolerance_m=2e-6):
        """Complete transform input only; never routes through 21 points.

        Tiny native Blender float scale/offset noise is measured, not fitted by IK.
        Significant scale, shear or changing parent offsets is rejected.
        """
        raw = np.asarray(matrices, float)
        if raw.shape != self.bind_world.shape or not np.isfinite(raw).all():
            raise ValueError("Invalid complete matrices")
        world = raw @ self.bind_world
        rotations = np.tile(np.eye(3), (len(self.names), 1, 1))
        max_translation = 0.0
        max_scale = 0.0
        for i, parent in enumerate(self.parents):
            max_scale = max(
                max_scale, float(max(abs(np.linalg.svd(world[i, :3, :3], compute_uv=False) - 1)))
            )
            rigid_rotation(world[i, :3, :3])
            if parent >= 0:
                delta = np.linalg.inv(self.bind_local[i]) @ np.linalg.inv(world[parent]) @ world[i]
                max_translation = max(max_translation, float(np.linalg.norm(delta[:3, 3])))
                rotations[i] = rigid_rotation(delta[:3, :3])
        if max_translation > tolerance_m:
            raise ValueError("Complete input changes authored parent offsets")
        palm = transform(rigid_rotation(world[self.palm, :3, :3]), world[self.palm, :3, 3])
        auxiliary = (
            transform(rigid_rotation(world[self.forearm, :3, :3]), world[self.forearm, :3, 3])
            if self.parents[self.palm] < 0
            else None
        )
        pose = CompletePose(palm, rotations, auxiliary)
        replay = self.skinning(pose)
        return pose, {
            "native_max_scale_deviation": max_scale,
            "native_max_local_translation_noise_mm": max_translation * 1000,
            "max_matrix_difference_after_rigid_projection": float(abs(replay - raw).max()),
            "observations_used": False,
        }


def load_rig(asset, side, native_path=None):
    """Build from current asset rest geometry; native path supplies axes only."""
    suffix = "L" if side == "left" else "R"
    selected = [(i, b) for i, b in enumerate(asset.rig.bones) if b.name.endswith("." + suffix)]
    names = tuple(b.name for _, b in selected)
    lookup = {n: i for i, n in enumerate(names)}
    native = {}
    if native_path is not None:
        d = json.loads(Path(native_path).read_text(encoding="utf8"))
        native = {b["name"]: b for b in d[side]["bones"]}
    from pose_phase0.metrics import bone_frame

    world = []
    tails = []
    lengths = []
    parents = []
    for _, b in selected:
        axes = (
            np.asarray(native[b.name]["rest_axes"])
            if native
            else bone_frame(b.rest_head, b.rest_tail)
        )
        if native:
            if native[b.name]["parent"] != b.parent or not np.allclose(
                native[b.name]["rest_head"], b.rest_head, atol=1e-7
            ):
                raise ValueError("Authored axes belong to a different binding")
        w = transform(rigid_rotation(axes), b.rest_head)
        world.append(w)
        tails.append(w[:3, :3].T @ (np.asarray(b.rest_tail) - b.rest_head))
        lengths.append(np.linalg.norm(np.asarray(b.rest_tail) - b.rest_head))
        parents.append(-1 if b.parent is None else lookup[b.parent])
    world = np.array(world)
    parents = tuple(parents)
    if any(p >= i for i, p in enumerate(parents)):
        raise ValueError("Rig must be topologically ordered")
    local = np.array(
        [w if p < 0 else rigid_inverse(world[p]) @ w for w, p in zip(world, parents, strict=True)]
    )
    palm = lookup["hand." + suffix]
    forearm = lookup["forearm." + suffix]
    if parents[palm] not in (-1, forearm) or {i for i, p in enumerate(parents) if p < 0} != (
        {forearm, palm} if parents[palm] < 0 else {forearm}
    ):
        raise ValueError("Unsupported palm/forearm root contract")
    point_bones = [palm]
    point_local = [np.zeros(3)]
    for prefix in ("thumb", "f_index", "f_middle", "f_ring", "f_pinky"):
        start = lookup[prefix + ".01." + suffix]
        point_bones.append(start)
        point_local.append(np.zeros(3))
        for j in range(1, 4):
            i = lookup[f"{prefix}.{j:02}.{suffix}"]
            point_bones.append(i)
            point_local.append(tails[i])
    ancestry = np.zeros((21, len(names)), bool)
    for k, i in enumerate(point_bones):
        while i >= 0:
            ancestry[k, i] = True
            i = parents[i]
    return CanonicalRig(
        side,
        asset.asset_version,
        names,
        parents,
        tuple(i for i, _ in selected),
        world,
        local,
        np.array(tails),
        np.array(lengths),
        "blender-authored-local-axes"
        if native
        else "derived-head-tail-reference-axis-NOT-authored",
        {
            "asset_version": asset.asset_version,
            "native_extraction_sha256": digest(native_path) if native else None,
            "rest_offsets_policy": "preserve authored roots, same invariant as retarget_fidelity",
            "forearm_policy": "palm-attached unless complete hand/forearm rotation supplied",
        },
        palm,
        forearm,
        np.array(point_bones),
        np.array(point_local),
        ancestry,
    )
