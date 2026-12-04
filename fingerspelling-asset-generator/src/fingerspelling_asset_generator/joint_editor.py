"""Pure immutable editing operations for Schema 3.0 joint skeletons."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite

from cv_experiment.schema3 import (
    BODY_ID_TO_FIELD,
    BODY_LANDMARK_IDS,
    HAND_LANDMARK_IDS,
    HAND_LANDMARK_NAMES,
    Handedness,
    SignSkeleton,
    Vec3,
)

EDITOR_COORDINATE_LIMIT_M = 5.0


class JointComponent(str, Enum):
    """The Schema 3.0 document containing a joint record."""

    BODY = "body"
    LEFT_HAND = "left_hand"
    RIGHT_HAND = "right_hand"


@dataclass(frozen=True, slots=True)
class JointRef:
    """Stable address of one of the 50 Schema 3.0 joint records."""

    component: JointComponent
    landmark_id: int


ALL_JOINTS = tuple(
    [JointRef(JointComponent.BODY, landmark_id) for landmark_id in BODY_LANDMARK_IDS]
    + [JointRef(JointComponent.LEFT_HAND, landmark_id) for landmark_id in HAND_LANDMARK_IDS]
    + [JointRef(JointComponent.RIGHT_HAND, landmark_id) for landmark_id in HAND_LANDMARK_IDS]
)

BODY_CHILD = {11: 13, 13: 15, 12: 14, 14: 16}
FINGER_CHAINS = (
    (1, 2, 3, 4),
    (5, 6, 7, 8),
    (9, 10, 11, 12),
    (13, 14, 15, 16),
    (17, 18, 19, 20),
)
BODY_WRIST_TO_HAND = {15: JointComponent.LEFT_HAND, 16: JointComponent.RIGHT_HAND}
HAND_TO_BODY_WRIST = {
    component: landmark_id for landmark_id, component in BODY_WRIST_TO_HAND.items()
}


def joint_name(ref: JointRef) -> str:
    """Return a concise display name for a joint record."""
    _require_joint(ref)
    if ref.component is JointComponent.BODY:
        return BODY_ID_TO_FIELD[ref.landmark_id].replace("_", " ").title()
    side = "Left Hand" if ref.component is JointComponent.LEFT_HAND else "Right Hand"
    return f"{side} {HAND_LANDMARK_NAMES[ref.landmark_id].replace('_', ' ').title()}"


def joint_position(skeleton: SignSkeleton, ref: JointRef) -> Vec3:
    """Return the position stored at a stable joint address."""
    _require_joint(ref)
    if ref.component is JointComponent.BODY:
        return getattr(skeleton.body, BODY_ID_TO_FIELD[ref.landmark_id])
    hand = skeleton.left_hand if ref.component is JointComponent.LEFT_HAND else skeleton.right_hand
    return hand.landmarks[ref.landmark_id]


def _require_joint(ref: JointRef) -> None:
    if ref not in ALL_JOINTS:
        raise ValueError(f"Unknown joint reference: {ref!r}")


def _shift(point: Vec3, delta: Vec3) -> Vec3:
    return Vec3(point.x + delta.x, point.y + delta.y, point.z + delta.z)


def _require_finite(vector: Vec3) -> None:
    if not all(isfinite(value) for value in (vector.x, vector.y, vector.z)):
        raise ValueError("Joint coordinates must be finite")


def _descendants(ref: JointRef) -> tuple[JointRef, ...]:
    if ref.component is JointComponent.BODY:
        body_ids = [ref.landmark_id]
        while body_ids[-1] in BODY_CHILD:
            body_ids.append(BODY_CHILD[body_ids[-1]])
        descendants = [JointRef(JointComponent.BODY, landmark_id) for landmark_id in body_ids]
        hand_component = BODY_WRIST_TO_HAND.get(body_ids[-1])
        if hand_component is not None:
            descendants.extend(
                JointRef(hand_component, landmark_id) for landmark_id in HAND_LANDMARK_IDS
            )
        return tuple(descendants)

    if ref.landmark_id == 0:
        body_wrist = HAND_TO_BODY_WRIST[ref.component]
        return (JointRef(JointComponent.BODY, body_wrist),) + tuple(
            JointRef(ref.component, landmark_id) for landmark_id in HAND_LANDMARK_IDS
        )

    for chain in FINGER_CHAINS:
        if ref.landmark_id in chain:
            index = chain.index(ref.landmark_id)
            return tuple(JointRef(ref.component, landmark_id) for landmark_id in chain[index:])
    raise AssertionError("validated hand joint is not represented in the hierarchy")


def _translated(skeleton: SignSkeleton, ref: JointRef, delta: Vec3) -> SignSkeleton:
    body_updates: dict[str, Vec3] = {}
    left_landmarks = list(skeleton.left_hand.landmarks)
    right_landmarks = list(skeleton.right_hand.landmarks)

    for descendant in _descendants(ref):
        if descendant.component is JointComponent.BODY:
            field = BODY_ID_TO_FIELD[descendant.landmark_id]
            body_updates[field] = _shift(getattr(skeleton.body, field), delta)
        elif descendant.component is JointComponent.LEFT_HAND:
            landmark_id = descendant.landmark_id
            left_landmarks[landmark_id] = _shift(left_landmarks[landmark_id], delta)
        else:
            landmark_id = descendant.landmark_id
            right_landmarks[landmark_id] = _shift(right_landmarks[landmark_id], delta)

    if ref.component is JointComponent.BODY and ref.landmark_id in (23, 24):
        peer_id = 24 if ref.landmark_id == 23 else 23
        peer_field = BODY_ID_TO_FIELD[peer_id]
        opposite_delta = Vec3(-delta.x, -delta.y, -delta.z)
        body_updates[peer_field] = _shift(getattr(skeleton.body, peer_field), opposite_delta)

    body = replace(skeleton.body, **body_updates) if body_updates else skeleton.body
    left_hand = (
        replace(skeleton.left_hand, landmarks=tuple(left_landmarks))
        if tuple(left_landmarks) != skeleton.left_hand.landmarks
        else skeleton.left_hand
    )
    right_hand = (
        replace(skeleton.right_hand, landmarks=tuple(right_landmarks))
        if tuple(right_landmarks) != skeleton.right_hand.landmarks
        else skeleton.right_hand
    )
    return replace(skeleton, body=body, left_hand=left_hand, right_hand=right_hand)


class JointEditSession:
    """Mutable session that exposes immutable Schema 3.0 skeleton snapshots."""

    def __init__(self, original: SignSkeleton) -> None:
        self._original = original
        self._current = original
        self._selected: JointRef | None = None
        self._history: list[tuple[SignSkeleton, int]] = []
        self._edit_count = 0
        self._saved = original
        self._gesture: tuple[JointRef, SignSkeleton, int] | None = None

    @property
    def original(self) -> SignSkeleton:
        return self._original

    @property
    def current(self) -> SignSkeleton:
        return self._current

    @property
    def selected(self) -> JointRef | None:
        return self._selected

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    @property
    def is_dirty(self) -> bool:
        return self._current != self._saved

    @property
    def edit_count(self) -> int:
        return self._edit_count

    def select(self, ref: JointRef) -> None:
        _require_joint(ref)
        self._selected = ref

    def move_by(self, ref: JointRef, delta: Vec3) -> None:
        _require_joint(ref)
        _require_finite(delta)
        self._apply_edit(_translated(self._current, ref, delta))

    def move_to(self, ref: JointRef, target: Vec3) -> None:
        current = joint_position(self._current, ref)
        self.move_by(
            ref,
            Vec3(target.x - current.x, target.y - current.y, target.z - current.z),
        )

    def begin_gesture(self, ref: JointRef) -> None:
        _require_joint(ref)
        if self._gesture is not None:
            raise RuntimeError("A joint gesture is already active")
        self._selected = ref
        self._gesture = (ref, self._current, self._edit_count)

    def preview_gesture(self, delta: Vec3) -> None:
        if self._gesture is None:
            raise RuntimeError("No joint gesture is active")
        _require_finite(delta)
        ref, start, _ = self._gesture
        self._current = _translated(start, ref, delta)

    def commit_gesture(self) -> None:
        if self._gesture is None:
            raise RuntimeError("No joint gesture is active")
        _, start, start_count = self._gesture
        self._gesture = None
        if self._current != start:
            self._history.append((start, start_count))
            self._edit_count = start_count + 1

    def cancel_gesture(self) -> None:
        if self._gesture is None:
            raise RuntimeError("No joint gesture is active")
        _, start, start_count = self._gesture
        self._gesture = None
        self._current = start
        self._edit_count = start_count

    def undo(self) -> None:
        if self._gesture is not None:
            raise RuntimeError("Cannot undo during an active joint gesture")
        if not self._history:
            return
        self._current, self._edit_count = self._history.pop()

    def reset(self) -> None:
        if self._gesture is not None:
            raise RuntimeError("Cannot reset during an active joint gesture")
        if self._current == self._original and self._edit_count == 0:
            return
        self._history.append((self._current, self._edit_count))
        self._current = self._original
        self._edit_count = 0

    def swap_hands(self) -> None:
        if self._gesture is not None:
            raise RuntimeError("Cannot swap hands during an active joint gesture")
        left_source = self._current.left_hand
        right_source = self._current.right_hand
        left_offsets = _wrist_offsets(left_source.landmarks)
        right_offsets = _wrist_offsets(right_source.landmarks)
        left_hand = replace(
            left_source,
            handedness=Handedness.LEFT,
            data_status=right_source.data_status,
            landmarks=_landmarks_at_wrist(right_offsets, self._current.body.left_wrist),
        )
        right_hand = replace(
            right_source,
            handedness=Handedness.RIGHT,
            data_status=left_source.data_status,
            landmarks=_landmarks_at_wrist(left_offsets, self._current.body.right_wrist),
        )
        self._apply_edit(replace(self._current, left_hand=left_hand, right_hand=right_hand))

    def mark_saved(self) -> None:
        self._saved = self._current

    def _apply_edit(self, updated: SignSkeleton) -> None:
        if self._gesture is not None:
            raise RuntimeError("Cannot apply a separate edit during an active joint gesture")
        if updated == self._current:
            return
        self._history.append((self._current, self._edit_count))
        self._current = updated
        self._edit_count += 1


def _wrist_offsets(landmarks: tuple[Vec3, ...]) -> tuple[Vec3, ...]:
    wrist = landmarks[0]
    return tuple(
        Vec3(point.x - wrist.x, point.y - wrist.y, point.z - wrist.z)
        for point in landmarks
    )


def _landmarks_at_wrist(offsets: tuple[Vec3, ...], wrist: Vec3) -> tuple[Vec3, ...]:
    return tuple(
        Vec3(wrist.x + offset.x, wrist.y + offset.y, wrist.z + offset.z)
        for offset in offsets
    )
