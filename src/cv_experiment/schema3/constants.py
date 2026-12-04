"""Frozen constants for the Schema 3.0 data contract."""

from __future__ import annotations

from .models import CoordinateSystem

SCHEMA_VERSION = "3.0"
BODY_LANDMARK_IDS = (11, 12, 13, 14, 15, 16, 23, 24)
BODY_ID_TO_FIELD = {
    11: "left_shoulder",
    12: "right_shoulder",
    13: "left_elbow",
    14: "right_elbow",
    15: "left_wrist",
    16: "right_wrist",
    23: "left_hip",
    24: "right_hip",
}
HAND_LANDMARK_IDS = tuple(range(21))
HAND_LANDMARK_NAMES = (
    "wrist",
    "thumb_cmc",
    "thumb_mcp",
    "thumb_ip",
    "thumb_tip",
    "index_mcp",
    "index_pip",
    "index_dip",
    "index_tip",
    "middle_mcp",
    "middle_pip",
    "middle_dip",
    "middle_tip",
    "ring_mcp",
    "ring_pip",
    "ring_dip",
    "ring_tip",
    "pinky_mcp",
    "pinky_pip",
    "pinky_dip",
    "pinky_tip",
)
WRIST_ALIGNMENT_TOLERANCE_M = 0.03
GEOMETRY_EPSILON_M = 1e-6

SIGNER_WORLD_V1 = CoordinateSystem(
    space="world",
    frame="signer_world_v1",
    units="meter",
    origin="midpoint(left_hip,right_hip)",
    x_axis="signer_right",
    y_axis="up",
    z_axis="away_from_viewer",
    axis_handedness="right-handed",
)
