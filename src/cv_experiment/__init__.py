from __future__ import annotations

import argparse
import unicodedata
from collections.abc import Sequence
from pathlib import Path, PurePosixPath, PureWindowsPath

from .pipeline import SignDetector as SignDetector
from .pipeline import convert_dataset, detect_image, write_schema3_sample
from .processing import (
    ComponentStatus as ComponentStatus,
)
from .processing import (
    ProcessImageRequest as ProcessImageRequest,
)
from .processing import (
    ProcessImageResult as ProcessImageResult,
)
from .processing import (
    ProcessingError as ProcessingError,
)
from .processing import (
    ProcessingErrorCode as ProcessingErrorCode,
)
from .processing import (
    ProcessingPhase as ProcessingPhase,
)
from .processing import process_one_image as process_one_image

_WINDOWS_FORBIDDEN_COMPONENT_CHARACTERS = frozenset('<>:"/\\|?*')
_WINDOWS_RESERVED_COMPONENT_STEMS = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{index}" for index in range(1, 10)}
    | {f"LPT{index}" for index in range(1, 10)}
)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Convert Hand and Pose estimates to three-file Schema 3.0 samples."
    )
    parser.add_argument("input", type=Path, help="input image or dataset directory")
    parser.add_argument(
        "--backend",
        choices=("mediapipe", "hamer"),
        default="mediapipe",
        help="3D estimator backend (default: mediapipe)",
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=Path("hand_landmarker.task"),
        help="MediaPipe .task model path (default: hand_landmarker.task)",
    )
    parser.add_argument(
        "--pose-model",
        type=Path,
        required=True,
        help="required MediaPipe Pose Landmarker .task model path",
    )
    parser.add_argument(
        "--sign-language",
        default="ASL",
        help="body.json sign language identity (default: ASL)",
    )
    parser.add_argument(
        "--symbol",
        help="body.json symbol identity (required for a single image)",
    )
    parser.add_argument(
        "--hamer-root",
        type=Path,
        help="official HaMeR repository root (required for HaMeR)",
    )
    parser.add_argument(
        "--hamer-checkpoint",
        type=Path,
        help="official pretrained HaMeR checkpoint (required for HaMeR)",
    )
    parser.add_argument(
        "--device",
        default="cuda",
        help="HaMeR torch device, e.g. cuda or cpu (default: cuda)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="sample directory, or dataset output root in dataset mode",
    )
    limit_group = parser.add_mutually_exclusive_group()
    limit_group.add_argument(
        "--limit",
        type=int,
        help="process only the first N dataset images (useful for testing)",
    )
    limit_group.add_argument(
        "--limit-per-class",
        type=int,
        help="process the first N images from every class directory",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace JSON files that already exist",
    )
    args = parser.parse_args(argv)

    if not args.model.is_file():
        parser.error(f"Hand model does not exist: {args.model}")
    if not args.pose_model.is_file():
        parser.error(f"Pose model does not exist: {args.pose_model}")
    if not args.sign_language.strip():
        parser.error("--sign-language must contain a non-whitespace character")
    if args.backend == "hamer":
        if args.hamer_root is None or not args.hamer_root.is_dir():
            parser.error("--backend hamer requires an existing --hamer-root")
        if args.hamer_checkpoint is None or not args.hamer_checkpoint.is_file():
            parser.error("--backend hamer requires an existing --hamer-checkpoint")

    if args.input.is_dir():
        output_dir = args.output or Path("data/interim/landmarks_json")
        stats = convert_dataset(
            args.input,
            output_dir,
            args.model,
            args.pose_model,
            sign_language=args.sign_language,
            limit=args.limit,
            limit_per_class=args.limit_per_class,
            overwrite=args.overwrite,
            backend=args.backend,
            hamer_root=args.hamer_root,
            hamer_checkpoint=args.hamer_checkpoint,
            device=args.device,
        )
        print("Dataset conversion complete:")
        for name, value in stats.items():
            print(f"  {name}: {value}")
        print(f"Schema 3.0 sample directory: {output_dir.resolve()}")
        return

    if args.symbol is None or not args.symbol.strip():
        parser.error("--symbol is required for a single image")
    output_dir = args.output or _default_sample_output(
        parser,
        args.sign_language,
        args.symbol,
    )
    documents = detect_image(
        args.input,
        args.model,
        args.pose_model,
        sign_language=args.sign_language,
        symbol=args.symbol,
        backend=args.backend,
        hamer_root=args.hamer_root,
        hamer_checkpoint=args.hamer_checkpoint,
        device=args.device,
    )
    body_path = write_schema3_sample(documents, output_dir)

    print(
        "Component status: "
        f"body={documents.body['body']['data_status']}, "  # type: ignore[index]
        f"left={documents.left_hand['data_status']}, "
        f"right={documents.right_hand['data_status']}"
    )
    print(f"Schema 3.0 body written to: {body_path.resolve()}")


def _default_sample_output(
    parser: argparse.ArgumentParser,
    sign_language: str,
    symbol: str,
) -> Path:
    for option, identity in (
        ("--sign-language", sign_language),
        ("--symbol", symbol),
    ):
        if not _is_safe_identity_component(identity):
            parser.error(
                f"{option} is unsafe for a default output path; provide --output"
            )

    root = Path("output/schema3")
    output = root / f"{sign_language}_{symbol}"
    try:
        resolved_root = root.resolve()
        resolved_output = output.resolve()
    except OSError as error:
        parser.error(f"default output path could not be resolved: {error}")
    if not resolved_output.is_relative_to(resolved_root):
        parser.error("default output path escapes output/schema3; provide --output")
    return output


def _is_safe_identity_component(value: str) -> bool:
    if value in {"", ".", ".."}:
        return False
    windows_path = PureWindowsPath(value)
    posix_path = PurePosixPath(value)
    if (
        windows_path.drive
        or windows_path.root
        or posix_path.root
        or len(windows_path.parts) != 1
        or len(posix_path.parts) != 1
    ):
        return False
    if value.endswith((" ", ".")):
        return False
    if any(
        character in _WINDOWS_FORBIDDEN_COMPONENT_CHARACTERS
        or unicodedata.category(character) in {"Cc", "Cf", "Cs"}
        for character in value
    ):
        return False
    windows_stem = value.split(".", maxsplit=1)[0].upper()
    return windows_stem not in _WINDOWS_RESERVED_COMPONENT_STEMS
