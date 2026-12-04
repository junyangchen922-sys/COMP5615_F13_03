"""Immutable value objects shared by Schema 3.0 producers and consumers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Literal


class StrEnum(str, Enum):
    """Python 3.10-compatible subset of :class:`enum.StrEnum`."""

    def __str__(self) -> str:
        return str(self.value)


class DataStatus(StrEnum):
    DETECTED = "detected"
    DEFAULT = "default"


class Handedness(StrEnum):
    LEFT = "left"
    RIGHT = "right"


@dataclass(frozen=True, slots=True)
class Vec3:
    x: float
    y: float
    z: float


@dataclass(frozen=True, slots=True)
class CoordinateSystem:
    space: str
    frame: str
    units: str
    origin: str
    x_axis: str
    y_axis: str
    z_axis: str
    axis_handedness: str


@dataclass(frozen=True, slots=True)
class HandSkeleton:
    handedness: Handedness
    data_status: DataStatus
    landmarks: tuple[Vec3, ...]

    def __post_init__(self) -> None:
        landmarks = tuple(self.landmarks)
        if len(landmarks) != 21:
            raise ValueError("HandSkeleton requires exactly 21 landmarks")
        object.__setattr__(self, "landmarks", landmarks)


@dataclass(frozen=True, slots=True)
class BodySkeleton:
    data_status: DataStatus
    left_shoulder: Vec3
    right_shoulder: Vec3
    left_elbow: Vec3
    right_elbow: Vec3
    left_wrist: Vec3
    right_wrist: Vec3
    left_hip: Vec3
    right_hip: Vec3

    def points(self) -> tuple[Vec3, ...]:
        """Return landmark positions in stable Schema 3 body-ID order."""
        return (
            self.left_shoulder,
            self.right_shoulder,
            self.left_elbow,
            self.right_elbow,
            self.left_wrist,
            self.right_wrist,
            self.left_hip,
            self.right_hip,
        )


@dataclass(frozen=True, slots=True)
class SignSkeleton:
    schema_version: Literal["3.0"]
    sign_language: str
    symbol: str
    coordinate_system: CoordinateSystem
    body: BodySkeleton
    left_hand: HandSkeleton
    right_hand: HandSkeleton

    def __post_init__(self) -> None:
        from .constants import SCHEMA_VERSION

        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f'SignSkeleton schema_version must be exactly "{SCHEMA_VERSION}"')

    def all_points(self) -> tuple[Vec3, ...]:
        return self.body.points() + self.left_hand.landmarks + self.right_hand.landmarks


@dataclass(frozen=True, slots=True)
class Schema3Documents:
    """The three decoded JSON documents that form a Schema 3.0 sample."""

    body: Mapping[str, Any]
    left_hand: Mapping[str, Any]
    right_hand: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class RawSchema3Sample:
    """Documents loaded from one sample directory before semantic validation."""

    sample_directory: Path
    documents: Schema3Documents


@dataclass(frozen=True, slots=True)
class ValidatedSchema3Sample:
    """Documents that have passed Schema 3.0 validation."""

    sample_directory: Path
    documents: Schema3Documents
