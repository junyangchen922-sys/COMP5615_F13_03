"""Locate required desktop resources without relying on the current directory."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname


class ResourceError(FileNotFoundError):
    def __init__(self, logical_name: str, path: Path) -> None:
        self.logical_name = logical_name
        self.path = Path(path)
        super().__init__(f"Could not find {logical_name}: {path}")

    def __str__(self) -> str:
        return f"Could not find {self.logical_name}: {self.path}"


@dataclass(frozen=True, slots=True)
class ApplicationResources:
    bundle_root: Path
    hand_model: Path
    pose_model: Path
    schema_root: Path


def locate_resources(bundle_root: Path | None = None) -> ApplicationResources:
    """Return validated resource paths for an explicit or frozen bundle root."""
    root = Path(bundle_root) if bundle_root is not None else _default_bundle_root()
    root = root.resolve()
    hand_model = root / "models" / "hand_landmarker.task"
    pose_model = root / "models" / "pose_landmarker_full.task"
    schema_root = root / "schemas" / "schema3.0"
    required = (
        ("Hand Landmarker model", hand_model),
        ("Pose Landmarker model", pose_model),
        ("Body Schema 3.0", schema_root / "body.schema.json"),
        ("Hand Schema 3.0", schema_root / "hand.schema.json"),
    )
    for logical_name, path in required:
        if not path.is_file():
            raise ResourceError(logical_name, path)
    return ApplicationResources(root, hand_model, pose_model, schema_root)


def _default_bundle_root() -> Path:
    if bool(getattr(sys, "frozen", False)):
        frozen_root = getattr(sys, "_MEIPASS", None)
        if frozen_root is None:
            raise ResourceError("PyInstaller bundle root", Path("<missing _MEIPASS>"))
        return Path(frozen_root)
    source_root = _source_checkout_root()
    if source_root is not None:
        return source_root
    return Path(__file__).resolve().parents[3]


def _source_checkout_root() -> Path | None:
    module_path = Path(__file__).resolve()
    for parent in module_path.parents:
        if (parent / "models").is_dir() and (parent / "schemas" / "schema3.0").is_dir():
            return parent

    try:
        direct_url_text = distribution("fingerspelling-asset-generator").read_text(
            "direct_url.json"
        )
    except PackageNotFoundError:
        return None
    if direct_url_text is None:
        return None
    try:
        direct_url = json.loads(direct_url_text)
        parsed = urlparse(direct_url["url"])
    except (KeyError, TypeError, json.JSONDecodeError):
        return None
    if parsed.scheme != "file":
        return None
    project_root = Path(url2pathname(parsed.path)).resolve()
    checkout_root = project_root.parent
    if (checkout_root / "models").is_dir() and (
        checkout_root / "schemas" / "schema3.0"
    ).is_dir():
        return checkout_root
    return None
