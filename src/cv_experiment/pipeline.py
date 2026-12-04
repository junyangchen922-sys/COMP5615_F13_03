"""Backend-selectable inference entry points for the CV experiment."""

from __future__ import annotations

import json
import os
import shutil
import stat
import warnings
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from uuid import uuid4

import cv2
import numpy as np

from .estimators import (
    HaMeREstimator,
    Hand3DEstimator,
    MediaPipeEstimator,
    MediaPipePoseEstimator,
    Pose3DEstimator,
)
from .schema3 import (
    SCHEMA_VERSION,
    RawSchema3Sample,
    Schema3Documents,
    Schema3Error,
    Schema3ErrorCode,
    Schema3Phase,
    build_schema3_documents,
    load_sign_skeleton,
    validate_raw_sample,
)
from .schema3.residue import writer_residue_path

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def render_video_assets(package: Path, output_dir: Path) -> dict:
    """Render a reviewed MANO video package without starting any AI generation."""
    from scripts.demo_d01.video_pipeline.__main__ import qt_app
    from scripts.demo_d01.video_pipeline.render import render_package

    app = qt_app()
    assert app is not None
    return render_package(package, output_dir, None)


class DatasetImageError(ValueError):
    """Base class for an expected failure scoped to one dataset image."""


class ImageDecodeError(DatasetImageError):
    """An input image could not be decoded into estimator input."""


class Schema3AdaptationError(DatasetImageError):
    """Estimator output could not be adapted into one Schema 3 sample."""


class Schema3OutputError(DatasetImageError):
    """One adapted sample could not be validated or written."""


def _has_current_schema(path: Path) -> bool:
    body_path = path / "body.json"
    try:
        document = json.loads(body_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return (
        isinstance(document, dict)
        and document.get("schema_version") == SCHEMA_VERSION
    )


class SignDetector:
    """Run Hand and Pose estimators and adapt their output to Schema 3.0."""

    def __init__(
        self,
        hand_estimator: Hand3DEstimator,
        pose_estimator: Pose3DEstimator,
    ) -> None:
        self._hand_estimator = hand_estimator
        self._pose_estimator = pose_estimator

    def close(self) -> None:
        errors: list[BaseException] = []
        for estimator in (self._hand_estimator, self._pose_estimator):
            try:
                estimator.close()
            except BaseException as error:
                errors.append(error)
        if errors:
            for secondary in errors[1:]:
                _attach_secondary_error(
                    errors[0],
                    secondary,
                    attribute="secondary_cleanup_error",
                    note="another estimator also failed to close",
                )
            raise errors[0]

    def __enter__(self) -> SignDetector:
        return self

    def __exit__(
        self,
        _exception_type: object,
        exception: BaseException | None,
        _traceback: object,
    ) -> Literal[False]:
        try:
            self.close()
        except BaseException as cleanup_error:
            if exception is None:
                raise
            _attach_secondary_error(
                exception,
                cleanup_error,
                attribute="cleanup_error",
                note="estimator cleanup also failed",
            )
        return False

    def detect(
        self,
        image_path: Path,
        *,
        sign_language: str,
        symbol: str,
    ) -> Schema3Documents:
        rgb = _read_rgb_image(image_path)
        hand_result = self._hand_estimator.estimate(rgb)
        pose_result = self._pose_estimator.estimate(rgb)
        try:
            return build_schema3_documents(
                hand_result,
                pose_result,
                sign_language=sign_language,
                symbol=symbol,
                image_size=(rgb.shape[1], rgb.shape[0]),
            )
        except Schema3Error as error:
            raise Schema3AdaptationError(
                f"Could not adapt image to Schema 3.0: {image_path}"
            ) from error


def _read_rgb_image(image_path: Path) -> np.ndarray:
    try:
        encoded = np.fromfile(image_path, dtype=np.uint8)
        if encoded.size == 0:
            raise ImageDecodeError(f"Could not read image: {image_path}")
        image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if image is None:
            raise ImageDecodeError(f"Could not read image: {image_path}")
        return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    except ImageDecodeError:
        raise
    except (OSError, ValueError, cv2.error) as error:
        raise ImageDecodeError(f"Could not decode image: {image_path}") from error


def write_schema3_sample(
    documents: Schema3Documents, output_dir: Path
) -> Path:
    """Stage, validate, and commit one complete Schema 3.0 sample directory."""
    validate_raw_sample(
        RawSchema3Sample(sample_directory=output_dir, documents=documents)
    )
    left_reference, right_reference = _validated_hand_references(documents)
    _ensure_dedicated_target(output_dir)
    encoded = (
        (left_reference, _strict_json(documents.left_hand)),
        (right_reference, _strict_json(documents.right_hand)),
        (Path("body.json"), _strict_json(documents.body)),
    )
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex
    staging_dir = writer_residue_path(output_dir, "staging", token)
    backup_dir = writer_residue_path(output_dir, "backup", token)
    failed_new_dir = writer_residue_path(output_dir, "failed-new", token)
    try:
        staging_dir.mkdir()
        for relative_path, contents in encoded:
            _write_staged_json(staging_dir / relative_path, contents)
        load_sign_skeleton(staging_dir)
        _commit_staged_directory(
            staging_dir,
            output_dir,
            backup_dir,
            failed_new_dir,
        )
    except BaseException:
        _cleanup_residue(staging_dir, "staging directory")
        _cleanup_residue(failed_new_dir, "failed new sample")
        raise
    return output_dir / "body.json"


def _strict_json(document: object) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False)


def _write_staged_json(path: Path, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode="w", encoding="utf-8", newline="\n") as stream:
        stream.write(contents)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _validated_hand_references(
    documents: Schema3Documents,
) -> tuple[Path, Path]:
    hands = documents.body["hands"]
    assert isinstance(hands, dict)
    reference_values: list[str] = []
    for side in ("left", "right"):
        hand = hands[side]
        assert isinstance(hand, dict)
        reference = hand["file"]
        assert isinstance(reference, str)
        reference_values.append(reference)
    return _validate_hand_reference_pair(
        (reference_values[0], reference_values[1])
    )


def _validate_hand_reference_pair(
    reference_values: tuple[str, str],
) -> tuple[Path, Path]:
    references: list[Path] = []
    for side, reference in zip(
        ("left", "right"), reference_values, strict=True
    ):
        path = Path(reference)
        parsed = urlparse(reference)
        if (
            not reference
            or bool(parsed.scheme)
            or bool(parsed.netloc)
            or path.is_absolute()
            or bool(path.drive)
            or ".." in path.parts
            or path.suffix.lower() != ".json"
        ):
            _raise_unsafe_reference(side, reference, "unsafe relative JSON path")
        references.append(path)

    normalized = [_normalized_parts(path) for path in references]
    body_parts = _normalized_parts(Path("body.json"))
    if body_parts in normalized:
        side = "left" if normalized[0] == body_parts else "right"
        _raise_unsafe_reference(
            side,
            str(references[normalized.index(body_parts)]),
            "collides with body.json",
        )
    if normalized[0] == normalized[1]:
        _raise_unsafe_reference(
            "right",
            str(references[1]),
            "collides with the left Hand reference",
        )
    for side, reference, parts in zip(
        ("left", "right"), references, normalized, strict=True
    ):
        if _is_ancestor(body_parts, parts) or _is_ancestor(parts, body_parts):
            _raise_unsafe_reference(
                side,
                str(reference),
                "has a file/ancestor conflict with body.json",
            )
    if _is_ancestor(normalized[0], normalized[1]) or _is_ancestor(
        normalized[1], normalized[0]
    ):
        _raise_unsafe_reference(
            "right",
            str(references[1]),
            "has a file/ancestor conflict with the left Hand reference",
        )
    return references[0], references[1]


def _normalized_parts(path: Path) -> tuple[str, ...]:
    return tuple(os.path.normcase(part) for part in path.parts)


def _is_ancestor(
    possible_ancestor: tuple[str, ...], possible_descendant: tuple[str, ...]
) -> bool:
    return (
        len(possible_ancestor) < len(possible_descendant)
        and possible_descendant[: len(possible_ancestor)] == possible_ancestor
    )


def _ensure_dedicated_target(output_dir: Path) -> None:
    if _is_link_or_reparse_point(output_dir):
        raise ValueError(
            f"Schema output must be a dedicated Schema 3 sample directory: "
            f"{output_dir}"
        )
    if not output_dir.exists():
        return
    if not output_dir.is_dir():
        raise ValueError(
            f"Schema output must be a dedicated Schema 3 sample directory: "
            f"{output_dir}"
        )

    controlled_paths = {Path("body.json")}
    body_path = output_dir / "body.json"
    try:
        existing_body = json.loads(body_path.read_text(encoding="utf-8"))
        if isinstance(existing_body, dict):
            hands = existing_body.get("hands")
            if isinstance(hands, dict):
                reference_values: list[str] = []
                for side in ("left", "right"):
                    hand = hands.get(side)
                    if not isinstance(hand, dict):
                        break
                    reference = hand.get("file")
                    if not isinstance(reference, str):
                        break
                    reference_values.append(reference)
                if len(reference_values) == 2:
                    try:
                        references = _validate_hand_reference_pair(
                            (reference_values[0], reference_values[1])
                        )
                    except Schema3Error as error:
                        raise ValueError(
                            "Schema output must be a dedicated Schema 3 sample "
                            "directory; existing Body contains an unsafe Hand "
                            f"file reference: {error}"
                        ) from error
                    controlled_paths.update(references)
    except (OSError, UnicodeError, json.JSONDecodeError):
        pass

    controlled_directories = {
        parent
        for path in controlled_paths
        for parent in path.parents
        if parent != Path(".")
    }
    unexpected: list[Path] = []
    for path, is_link in _walk_target_entries(output_dir):
        relative = path.relative_to(output_dir)
        if is_link:
            unexpected.append(relative)
        elif relative in controlled_paths and path.is_file():
            continue
        elif relative in controlled_directories and path.is_dir():
            continue
        else:
            unexpected.append(relative)
    if unexpected:
        rendered = ", ".join(str(path) for path in sorted(unexpected))
        raise ValueError(
            "Schema output must be a dedicated Schema 3 sample directory; "
            f"unrelated entries would be removed: {rendered}"
        )


def _walk_target_entries(root: Path) -> Iterator[tuple[Path, bool]]:
    pending = [root]
    while pending:
        directory = pending.pop()
        for path in directory.iterdir():
            is_link = _is_link_or_reparse_point(path)
            yield path, is_link
            if not is_link and path.is_dir():
                pending.append(path)


def _is_link_or_reparse_point(path: Path) -> bool:
    junction_check = getattr(path, "is_junction", None)
    if callable(junction_check) and junction_check():
        return True
    if path.is_symlink():
        return True
    if os.name != "nt":
        return False
    try:
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
    except FileNotFoundError:
        return False
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attributes & reparse_flag)


def _raise_unsafe_reference(side: str, reference: str, reason: str) -> None:
    raise Schema3Error(
        phase=Schema3Phase.LOAD,
        code=Schema3ErrorCode.UNSAFE_FILE_REFERENCE,
        message=f"Hand file reference {reason}",
        field_path=f"hands.{side}.file",
        expected="distinct safe relative JSON path inside the sample",
        actual=reference,
    )


def _commit_staged_directory(
    staging_dir: Path,
    output_dir: Path,
    backup_dir: Path,
    failed_new_dir: Path,
) -> None:
    had_existing_target = output_dir.exists()
    try:
        if had_existing_target:
            output_dir.replace(backup_dir)
        staging_dir.replace(output_dir)
    except BaseException as commit_error:
        rollback_error = _restore_backup(
            output_dir,
            backup_dir,
            staging_dir,
            failed_new_dir,
            had_existing_target=had_existing_target,
        )
        if rollback_error is not None:
            _attach_rollback_error(commit_error, rollback_error, backup_dir)
        raise

    if backup_dir.exists():
        _cleanup_residue(backup_dir, "recoverable backup")


def _restore_backup(
    output_dir: Path,
    backup_dir: Path,
    staging_dir: Path,
    failed_new_dir: Path,
    *,
    had_existing_target: bool,
) -> BaseException | None:
    if not had_existing_target or not backup_dir.exists():
        return None
    try:
        if output_dir.exists():
            destination = staging_dir if not staging_dir.exists() else failed_new_dir
            output_dir.replace(destination)
        backup_dir.replace(output_dir)
    except BaseException as rollback_error:
        return rollback_error
    return None


def _attach_rollback_error(
    commit_error: BaseException,
    rollback_error: BaseException,
    backup_dir: Path,
) -> None:
    try:
        commit_error.__dict__["recovery_backup"] = backup_dir
    except (AttributeError, TypeError, KeyError):
        pass
    _attach_secondary_error(
        commit_error,
        rollback_error,
        attribute="rollback_error",
        note=f"rollback also failed; recoverable backup: {backup_dir}",
    )


def _attach_secondary_error(
    primary: BaseException,
    secondary: BaseException,
    *,
    attribute: str,
    note: str,
) -> None:
    try:
        setattr(primary, attribute, secondary)
    except (AttributeError, TypeError):
        pass
    try:
        primary.add_note(f"{note}: {secondary}")  # pyright: ignore[reportAttributeAccessIssue]
    except AttributeError:
        pass
    try:
        primary.__context__ = secondary
    except (AttributeError, TypeError):
        pass


def _cleanup_residue(path: Path, description: str) -> None:
    if not path.exists():
        return
    try:
        shutil.rmtree(path)
    except BaseException as cleanup_error:
        try:
            warnings.warn(
                f"Could not remove {description} at {path}; retained for recovery: "
                f"{cleanup_error}",
                RuntimeWarning,
                stacklevel=2,
            )
        except BaseException:
            pass


def create_estimator(
    backend: str,
    *,
    model_path: Path,
    hamer_root: Path | None = None,
    hamer_checkpoint: Path | None = None,
    device: str = "cuda",
) -> Hand3DEstimator:
    """Create an estimator without importing optional HaMeR dependencies early."""
    if backend == "mediapipe":
        return MediaPipeEstimator(model_path)
    if backend == "hamer":
        if hamer_root is None or hamer_checkpoint is None:
            raise ValueError(
                "--backend hamer requires --hamer-root and --hamer-checkpoint"
            )
        return HaMeREstimator(
            model_path,
            hamer_root=hamer_root,
            checkpoint_path=hamer_checkpoint,
            device=device,
        )
    raise ValueError(f"Unknown backend: {backend}")


def detect_image(
    image_path: Path,
    hand_model_path: Path,
    pose_model_path: Path,
    *,
    sign_language: str,
    symbol: str,
    backend: str = "mediapipe",
    hamer_root: Path | None = None,
    hamer_checkpoint: Path | None = None,
    device: str = "cuda",
) -> Schema3Documents:
    """Run the configured Hand backend and MediaPipe Pose on one image."""
    with _create_sign_detector(
        hand_model_path,
        pose_model_path,
        backend=backend,
        hamer_root=hamer_root,
        hamer_checkpoint=hamer_checkpoint,
        device=device,
    ) as detector:
        return detector.detect(
            image_path,
            sign_language=sign_language,
            symbol=symbol,
        )


def _create_sign_detector(
    hand_model_path: Path,
    pose_model_path: Path,
    *,
    backend: str,
    hamer_root: Path | None,
    hamer_checkpoint: Path | None,
    device: str,
) -> SignDetector:
    hand_estimator = create_estimator(
        backend,
        model_path=hand_model_path,
        hamer_root=hamer_root,
        hamer_checkpoint=hamer_checkpoint,
        device=device,
    )
    try:
        pose_estimator = MediaPipePoseEstimator(pose_model_path)
    except BaseException as setup_error:
        try:
            hand_estimator.close()
        except BaseException as cleanup_error:
            _attach_secondary_error(
                setup_error,
                cleanup_error,
                attribute="cleanup_error",
                note="Hand estimator cleanup also failed after Pose setup failure",
            )
        raise
    return SignDetector(hand_estimator, pose_estimator)


def convert_dataset(
    input_dir: Path,
    output_dir: Path,
    hand_model_path: Path,
    pose_model_path: Path,
    *,
    sign_language: str,
    limit: int | None = None,
    limit_per_class: int | None = None,
    overwrite: bool = False,
    backend: str = "mediapipe",
    hamer_root: Path | None = None,
    hamer_checkpoint: Path | None = None,
    device: str = "cuda",
    detector_factory: Callable[[], SignDetector] | None = None,
) -> dict[str, int]:
    """Convert labelled images into extensionless Schema 3.0 sample directories."""
    if not input_dir.is_dir():
        raise NotADirectoryError(f"Could not find dataset directory: {input_dir}")

    resolved_input = input_dir.resolve()
    resolved_output = output_dir.resolve()
    if resolved_output == resolved_input:
        raise ValueError("Dataset output directory must differ from the input directory")
    output_is_nested = resolved_output.is_relative_to(resolved_input)
    images = sorted(
        path
        for path in input_dir.rglob("*")
        if (
            path.is_file()
            and path.suffix.lower() in IMAGE_EXTENSIONS
            and not (
                output_is_nested
                and path.resolve().is_relative_to(resolved_output)
            )
        )
    )
    root_images = [
        path
        for path in images
        if len(path.relative_to(input_dir).parts) < 2
    ]
    if root_images:
        raise ValueError(
            "Dataset images must be inside a class directory; root-level image: "
            f"{root_images[0]}"
        )
    sample_directories = _sample_relative_directories(input_dir, images)
    if limit_per_class is not None:
        selected = []
        class_counts: dict[str, int] = {}
        for path in images:
            relative = path.relative_to(input_dir)
            label = relative.parts[0] if len(relative.parts) > 1 else "_root"
            if class_counts.get(label, 0) >= limit_per_class:
                continue
            selected.append(path)
            class_counts[label] = class_counts.get(label, 0) + 1
        images = selected
    elif limit is not None:
        images = images[:limit]

    stats = {
        "found": len(images),
        "converted": 0,
        "upgraded": 0,
        "skipped": 0,
        "no_hand": 0,
        "failed": 0,
    }
    if detector_factory is None:
        def default_detector_factory() -> SignDetector:
            return _create_sign_detector(
                hand_model_path,
                pose_model_path,
                backend=backend,
                hamer_root=hamer_root,
                hamer_checkpoint=hamer_checkpoint,
                device=device,
            )

        detector_factory = default_detector_factory

    with detector_factory() as detector:
        for index, image_path in enumerate(images, start=1):
            relative_path = image_path.relative_to(input_dir)
            sample_dir = output_dir / sample_directories[image_path]

            if sample_dir.exists() and not overwrite:
                if _has_current_schema(sample_dir):
                    stats["skipped"] += 1
                    continue
                stats["upgraded"] += 1

            symbol = relative_path.parts[0]
            try:
                documents = detector.detect(
                    image_path,
                    sign_language=sign_language,
                    symbol=symbol,
                )
                _write_dataset_sample(documents, sample_dir)
            except DatasetImageError:
                stats["failed"] += 1
            else:
                stats["converted"] += 1
                if (
                    documents.left_hand["data_status"] == "default"
                    and documents.right_hand["data_status"] == "default"
                ):
                    stats["no_hand"] += 1

            if index % 100 == 0 or index == len(images):
                print(f"Processed {index}/{len(images)} images")

    return stats


def _write_dataset_sample(documents: Schema3Documents, sample_dir: Path) -> None:
    try:
        write_schema3_sample(documents, sample_dir)
    except (Schema3Error, OSError, UnicodeError, ValueError) as error:
        raise Schema3OutputError(
            f"Could not write Schema 3.0 sample: {sample_dir}"
        ) from error


def _sample_relative_directories(
    input_dir: Path, images: list[Path]
) -> dict[Path, Path]:
    groups: dict[Path, list[Path]] = {}
    for image_path in images:
        relative_stem = image_path.relative_to(input_dir).with_suffix("")
        groups.setdefault(relative_stem, []).append(image_path)

    sample_directories: dict[Path, Path] = {}
    used_destinations: set[str] = set()
    for relative_stem, collisions in sorted(
        groups.items(), key=lambda item: str(item[0])
    ):
        if len(collisions) == 1:
            sample_directories[collisions[0]] = relative_stem
            used_destinations.add(os.path.normcase(str(relative_stem)))

    for relative_stem, collisions in sorted(
        groups.items(), key=lambda item: str(item[0])
    ):
        if len(collisions) == 1:
            continue
        for image_path in sorted(collisions):
            extension = image_path.suffix.removeprefix(".").lower() or "image"
            base_name = f"{relative_stem.name}__{extension}"
            candidate = relative_stem.with_name(base_name)
            ordinal = 2
            while os.path.normcase(str(candidate)) in used_destinations:
                candidate = relative_stem.with_name(f"{base_name}_{ordinal}")
                ordinal += 1
            sample_directories[image_path] = candidate
            used_destinations.add(os.path.normcase(str(candidate)))
    return sample_directories
