"""Public Schema 3.0 domain API."""

from __future__ import annotations

from .adapters import (
    SignerFrame,
    adapt_hand_estimate,
    build_schema3_documents,
    build_signer_frame,
)
from .assembler import assemble_sign_skeleton, load_sign_skeleton
from .connections import BODY_CONNECTIONS, HAND_CONNECTIONS
from .constants import (
    BODY_ID_TO_FIELD,
    BODY_LANDMARK_IDS,
    GEOMETRY_EPSILON_M,
    HAND_LANDMARK_IDS,
    HAND_LANDMARK_NAMES,
    SCHEMA_VERSION,
    SIGNER_WORLD_V1,
    WRIST_ALIGNMENT_TOLERANCE_M,
)
from .errors import Schema3Error, Schema3ErrorCode, Schema3Phase
from .models import (
    BodySkeleton,
    CoordinateSystem,
    DataStatus,
    Handedness,
    HandSkeleton,
    RawSchema3Sample,
    Schema3Documents,
    SignSkeleton,
    ValidatedSchema3Sample,
    Vec3,
)
from .serialization import documents_from_skeleton
from .templates import default_body, default_hand, default_sign_skeleton
from .validator import validate_raw_sample

__all__ = [
    "BODY_CONNECTIONS",
    "BODY_ID_TO_FIELD",
    "BODY_LANDMARK_IDS",
    "BodySkeleton",
    "CoordinateSystem",
    "DataStatus",
    "GEOMETRY_EPSILON_M",
    "HAND_CONNECTIONS",
    "HAND_LANDMARK_IDS",
    "HAND_LANDMARK_NAMES",
    "Handedness",
    "HandSkeleton",
    "RawSchema3Sample",
    "SCHEMA_VERSION",
    "SIGNER_WORLD_V1",
    "Schema3Documents",
    "Schema3Error",
    "Schema3ErrorCode",
    "Schema3Phase",
    "SignSkeleton",
    "SignerFrame",
    "ValidatedSchema3Sample",
    "Vec3",
    "WRIST_ALIGNMENT_TOLERANCE_M",
    "default_body",
    "default_hand",
    "default_sign_skeleton",
    "documents_from_skeleton",
    "assemble_sign_skeleton",
    "adapt_hand_estimate",
    "build_schema3_documents",
    "build_signer_frame",
    "load_sign_skeleton",
    "validate_raw_sample",
]
