"""Auditable, transactional static SVG asset export."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from cv_experiment.schema3 import SignSkeleton, load_sign_skeleton

from .hand_asset import discover_rigged_hand_asset
from .line_art_renderer import (
    STYLE_PROFILE,
    project_mesh_line_art,
    render_line_art_svg,
)
from .mesh_deform import linear_blend_skin
from .pose_retarget import retarget_pose
from .svg_asset import (
    CameraSnapshot,
    HandSelection,
    SvgRenderOptions,
    validate_svg_text,
)

MANIFEST_SCHEMA = "fingerspelling-asset-manifest/1.0"
SOURCE_FILES = ("body.json", "left_hand.json", "right_hand.json")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_SPDX = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+-]*\Z")
ConsultantStatus = Literal["pending", "approved", "rejected"]


@dataclass(frozen=True, slots=True)
class AssetExportOptions:
    hand: HandSelection
    variant: str | None
    licence: str
    consultant_status: ConsultantStatus
    consultant_id: str | None
    pipeline_version: str
    pose_dataset_version: str
    signed_at: str | None = None
    illustration_profile: Literal["standard", "structure-first-v1"] = "standard"
    mesh_asset_version: str | None = None

    def __post_init__(self) -> None:
        if self.illustration_profile not in ("standard", "structure-first-v1"):
            raise ValueError("unsupported illustration profile")
        if self.hand not in ("left", "right", "both"):
            raise ValueError("hand must be left, right, or both")
        if self.variant is not None and not _SLUG.fullmatch(self.variant):
            raise ValueError("variant must be a lowercase ASCII slug")
        if not _SPDX.fullmatch(self.licence):
            raise ValueError("licence must be a simple SPDX identifier")
        if self.consultant_status not in ("pending", "approved", "rejected"):
            raise ValueError("consultant status is invalid")
        if self.consultant_status == "approved" and not self.consultant_id:
            raise ValueError("approved consultant sign-off requires a consultant ID")
        if not self.pipeline_version.strip():
            raise ValueError("pipeline version must be non-empty")
        if not self.pose_dataset_version.strip():
            raise ValueError("pose dataset version must be non-empty")


@dataclass(frozen=True, slots=True)
class AssetExportRequest:
    source_directory: Path
    skeleton: SignSkeleton
    camera: CameraSnapshot
    options: AssetExportOptions


@dataclass(frozen=True, slots=True)
class AssetExportResult:
    asset_id: str
    svg_path: Path
    manifest_path: Path
    svg_sha256: str


def export_svg_asset(request: AssetExportRequest) -> AssetExportResult:
    """Validate, render and atomically commit one SVG plus its Manifest record."""
    source = Path(request.source_directory)
    _validate_reviewed_source(source, request.skeleton)
    asset_id = _asset_id(request.skeleton, request.options)
    filename = f"{asset_id}.svg"
    hand_asset = (
        discover_rigged_hand_asset(request.options.mesh_asset_version)
        if request.options.mesh_asset_version
        else discover_rigged_hand_asset()
    )
    fidelity = None
    if request.options.illustration_profile == "structure-first-v1":
        from .illustration_fidelity import prepare_fidelity_illustration

        fidelity = prepare_fidelity_illustration(hand_asset, request.skeleton, request.camera)
        pose = fidelity.pose
    else:
        pose = retarget_pose(hand_asset, request.skeleton)
    try:
        projected = (
            fidelity.art
            if fidelity is not None
            else project_mesh_line_art(
                request.skeleton,
                request.camera,
                linear_blend_skin(hand_asset.left_mesh, pose.bone_transforms),
                linear_blend_skin(hand_asset.right_mesh, pose.bone_transforms),
            )
        )
    except ValueError as exc:
        if "produced no outer contour" not in str(exc):
            raise
        raise ValueError("selected hand geometry is outside the SVG safe area") from exc
    if _selection_clipped(projected, request.options.hand):
        raise ValueError("selected hand geometry is outside the SVG safe area")
    description = (
        f"Static line-art representation of {request.skeleton.sign_language} "
        f"letter {request.skeleton.symbol} using {request.options.hand} hand"
        f"{'s' if request.options.hand == 'both' else ''}."
    )
    render_options = SvgRenderOptions(
        asset_id=asset_id,
        title=f"{request.skeleton.sign_language} letter {request.skeleton.symbol}",
        description=description,
        hand=request.options.hand,
    )
    if fidelity is not None:
        from .illustration_fidelity import render_fidelity_svg

        svg_text = render_fidelity_svg(fidelity, render_options)
    else:
        svg_text = render_line_art_svg(projected, render_options)
    validate_svg_text(svg_text)
    svg_bytes = svg_text.encode("utf-8")
    svg_hash = _sha256(svg_bytes)
    source_hashes = _source_hashes(source)

    assets = source / "assets"
    resolved_source = source.resolve(strict=True)
    resolved_assets = assets.resolve(strict=False)
    if resolved_assets.parent != resolved_source:
        raise ValueError("assets directory must remain inside the reviewed source")
    manifest_path = assets / "manifest.json"
    svg_path = assets / filename
    existing_manifest = _load_manifest(manifest_path)
    record = _asset_record(
        request,
        asset_id,
        filename,
        svg_hash,
        source_hashes,
        projected,
        hand_asset,
        pose,
    )
    records = [item for item in existing_manifest["assets"] if item.get("asset_id") != asset_id]
    records.append(record)
    records.sort(key=lambda item: str(item["asset_id"]))
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "layout_profile": _layout_record(projected),
        "assets": records,
    }
    manifest_bytes = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    # Do not commit an asset when the reviewed input changes during preparation.
    if _source_hashes(source) != source_hashes:
        raise ValueError("reviewed source changed during SVG generation")
    _commit_pair(assets, svg_path, svg_bytes, manifest_path, manifest_bytes)
    return AssetExportResult(asset_id, svg_path, manifest_path, svg_hash)


def _validate_reviewed_source(source: Path, skeleton: SignSkeleton) -> None:
    if not source.is_dir():
        raise ValueError("reviewed source directory does not exist")
    for name in SOURCE_FILES:
        path = source / name
        if not path.is_file():
            raise ValueError(f"reviewed source is missing {name}")
    try:
        body = json.loads((source / "body.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"reviewed body metadata could not be read: {error}") from error
    if body.get("metadata", {}).get("review", {}).get("status") != "reviewed":
        raise ValueError("SVG export requires a saved reviewed source")
    if load_sign_skeleton(source) != skeleton:
        raise ValueError("reviewed source does not match the skeleton being exported")


def _asset_id(skeleton: SignSkeleton, options: AssetExportOptions) -> str:
    language = _label_slug(skeleton.sign_language, "language")
    letter = _label_slug(skeleton.symbol, "letter")
    parts = (language, letter, "static", options.hand)
    return "-".join((*parts, options.variant) if options.variant else parts)


def _label_slug(value: str, label: str) -> str:
    slug = value.strip().lower().replace("_", "-")
    if not _SLUG.fullmatch(slug):
        raise ValueError(f"{label} must produce a lowercase ASCII slug")
    return slug


def _selection_clipped(projected, hand: HandSelection) -> bool:
    if hand == "both":
        return projected.clipped["left"] or projected.clipped["right"]
    return projected.clipped[hand]


def _source_hashes(source: Path) -> dict[str, str]:
    return {name: _sha256((source / name).read_bytes()) for name in SOURCE_FILES}


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _load_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema": MANIFEST_SCHEMA, "assets": []}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"existing asset Manifest could not be read: {error}") from error
    if not isinstance(value, dict) or value.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("existing asset Manifest has an unsupported schema")
    if not isinstance(value.get("assets"), list):
        raise ValueError("existing asset Manifest assets must be a list")
    if not all(
        isinstance(item, dict) and isinstance(item.get("asset_id"), str) for item in value["assets"]
    ):
        raise ValueError("existing asset Manifest contains an invalid asset record")
    return value


def _layout_record(projected) -> dict[str, object]:
    return {
        "id": projected.layout_profile,
        "view_box": list(projected.view_box),
        "safe_area": list(projected.safe_area),
        "anchor": "shoulder_midpoint",
        "anchor_position": list(projected.anchor),
        "reference": "shoulder_width",
        "reference_size": 180.0,
        "projection": "orthographic",
    }


def _asset_record(
    request: AssetExportRequest,
    asset_id: str,
    filename: str,
    svg_hash: str,
    source_hashes: dict[str, str],
    projected,
    hand_asset,
    pose,
) -> dict[str, object]:
    options = request.options
    camera = request.camera
    source = {
        name.removesuffix(".json"): {"path": f"../{name}", "sha256": source_hashes[name]}
        for name in SOURCE_FILES
    }
    return {
        "asset_id": asset_id,
        "file": filename,
        "language": request.skeleton.sign_language.lower(),
        "letter": request.skeleton.symbol.lower(),
        "asset_type": "static",
        "publication_ready": False,
        "rendering_stage": "rigged-mesh-illustration",
        "hand": options.hand,
        "variant": options.variant,
        "licence": options.licence,
        "consultant_sign_off": {
            "status": options.consultant_status,
            "consultant_id": options.consultant_id,
            "signed_at": options.signed_at,
        },
        "pipeline_version": options.pipeline_version,
        "pose_dataset_version": options.pose_dataset_version,
        "source": source,
        "camera": {
            "projection": camera.projection,
            "position": list(camera.position),
            "focal_point": list(camera.focal_point),
            "view_up": list(camera.view_up),
            "direction": list(camera.direction),
        },
        "normalization": {
            "profile": projected.layout_profile,
            "scale": projected.scale,
            "translation": list(projected.anchor),
            "bounds": list(projected.bounds),
            "clipped": False,
        },
        "style": {
            "profile": (
                STYLE_PROFILE
                if options.illustration_profile == "standard"
                else options.illustration_profile
            ),
            "detail_profile": projected.detail_profile,
            "color": "currentColor",
            "includes_motion_arrow": False,
            "includes_ghost_frames": False,
        },
        "presentation": {
            "order": projected.presentation_order,
            "fidelity": projected.diagnostics.get("fidelity"),
            "depth_inferred": projected.depth_inferred,
            "occlusion": projected.diagnostics.get("occlusion", {"method": "none"}),
            "fallback_used": {
                side: bool(
                    isinstance(projected.diagnostics.get(side), dict)
                    and projected.diagnostics[side].get("fallback_used", False)
                )
                for side in ("left", "right")
            },
        },
        "geometry": {
            "mesh_asset": hand_asset.asset_version,
            "rig_version": hand_asset.rig.version,
            "joint_mapping_version": hand_asset.joint_mapping_version,
            "deformer": "lbs-v1",
            "retargeter": pose.method,
            "mesh_file_hashes": {
                "left": hand_asset.file_hashes["left_hand.npz"],
                "right": hand_asset.file_hashes["right_hand.npz"],
            },
        },
        "validation": {
            "max_retarget_endpoint_error_m": pose.max_endpoint_error_m,
        },
        "review": _source_review(request.source_directory),
        "sha256": svg_hash,
    }


def _source_review(source: Path) -> dict[str, object]:
    body = json.loads((source / "body.json").read_text(encoding="utf-8"))
    review = body.get("metadata", {}).get("review", {})
    record = {
        "status": review.get("status"),
        "reviewed_at": review.get("reviewed_at"),
    }
    if review.get("scope"):
        record["scope"] = review["scope"]
    return record


def _commit_pair(
    assets: Path,
    svg_path: Path,
    svg_bytes: bytes,
    manifest_path: Path,
    manifest_bytes: bytes,
) -> None:
    assets.mkdir(parents=False, exist_ok=True)
    token = uuid4().hex
    svg_temp = assets / f".{svg_path.name}.{token}.tmp"
    manifest_temp = assets / f".{manifest_path.name}.{token}.tmp"
    old_svg = svg_path.read_bytes() if svg_path.exists() else None
    old_manifest = manifest_path.read_bytes() if manifest_path.exists() else None
    try:
        svg_temp.write_bytes(svg_bytes)
        manifest_temp.write_bytes(manifest_bytes)
        validate_svg_text(svg_temp.read_text(encoding="utf-8"))
        json.loads(manifest_temp.read_text(encoding="utf-8"))
        os.replace(svg_temp, svg_path)
        try:
            os.replace(manifest_temp, manifest_path)
        except Exception:
            _restore(svg_path, old_svg, token)
            raise
    finally:
        svg_temp.unlink(missing_ok=True)
        manifest_temp.unlink(missing_ok=True)
        if old_manifest is not None and not manifest_path.exists():
            _restore(manifest_path, old_manifest, token)


def _restore(path: Path, previous: bytes | None, token: str) -> None:
    if previous is None:
        path.unlink(missing_ok=True)
        return
    temporary = path.with_name(f".{path.name}.{token}.restore")
    try:
        temporary.write_bytes(previous)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
