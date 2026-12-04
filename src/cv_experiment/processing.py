"""Qt-free single-image application use case for the desktop Demo."""

from __future__ import annotations

import hashlib
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from time import perf_counter
from types import MappingProxyType
from uuid import uuid4

from .pipeline import (
    IMAGE_EXTENSIONS,
    Schema3OutputError,
    detect_image,
    write_schema3_sample,
)
from .schema3 import Schema3Documents, Schema3Error, SignSkeleton, load_sign_skeleton
from .schema3.residue import writer_residue_path

_WINDOWS_FORBIDDEN = frozenset('<>:"/\\|?*')
_WINDOWS_RESERVED_STEMS = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{index}" for index in range(1, 10)}
    | {f"LPT{index}" for index in range(1, 10)}
)


class _StrEnum(str, Enum):
    def __str__(self) -> str:
        return str(self.value)


class ProcessingPhase(_StrEnum):
    VALIDATING_INPUT = "validating_input"
    RUNNING_INFERENCE = "running_inference"
    WRITING_SCHEMA = "writing_schema"
    LOADING_RESULT = "loading_result"
    RENDERING_RESULT = "rendering_result"
    COMPLETE = "complete"


class ProcessingErrorCode(_StrEnum):
    INVALID_IMAGE = "INVALID_IMAGE"
    INVALID_LABEL = "INVALID_LABEL"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    INFERENCE_FAILED = "INFERENCE_FAILED"
    NO_HAND_DETECTED = "NO_HAND_DETECTED"
    OUTPUT_FAILED = "OUTPUT_FAILED"
    SCHEMA_FAILED = "SCHEMA_FAILED"
    RENDERING_FAILED = "RENDERING_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


_USER_MESSAGES: Mapping[ProcessingErrorCode, str] = MappingProxyType(
    {
        ProcessingErrorCode.INVALID_IMAGE: "Choose a supported, readable image file.",
        ProcessingErrorCode.INVALID_LABEL: "Enter both Sign Language and Symbol.",
        ProcessingErrorCode.MODEL_NOT_FOUND: "The required inference model is unavailable.",
        ProcessingErrorCode.INFERENCE_FAILED: "The image could not be processed.",
        ProcessingErrorCode.NO_HAND_DETECTED: "No hand was detected. Choose a clearer image.",
        ProcessingErrorCode.OUTPUT_FAILED: "The output sample could not be saved.",
        ProcessingErrorCode.SCHEMA_FAILED: "The generated sample failed validation.",
        ProcessingErrorCode.RENDERING_FAILED: (
            "The saved sample could not be displayed. Update the graphics driver and try again."
        ),
        ProcessingErrorCode.INTERNAL_ERROR: "An unexpected processing error occurred.",
    }
)


class ProcessingError(Exception):
    def __init__(
        self,
        code: ProcessingErrorCode,
        phase: ProcessingPhase,
        message: str,
        path: Path | None = None,
        cause: BaseException | None = None,
    ) -> None:
        self.code = code
        self.phase = phase
        self.message = message
        self.path = Path(path) if path is not None else None
        self.cause = cause
        super().__init__(message)

    @property
    def user_message(self) -> str:
        return _USER_MESSAGES[self.code]

    def __str__(self) -> str:
        location = f" path={self.path}" if self.path is not None else ""
        return f"{self.code}: {self.message} (phase={self.phase}{location})"


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    phase: ProcessingPhase
    message: str


@dataclass(frozen=True, slots=True)
class ProcessImageRequest:
    image_path: Path
    sign_language: str
    symbol: str
    output_root: Path
    hand_model_path: Path
    pose_model_path: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "image_path", Path(self.image_path))
        object.__setattr__(self, "output_root", Path(self.output_root))
        object.__setattr__(self, "hand_model_path", Path(self.hand_model_path))
        object.__setattr__(self, "pose_model_path", Path(self.pose_model_path))
        object.__setattr__(self, "sign_language", self.sign_language.strip())
        object.__setattr__(self, "symbol", self.symbol.strip())


@dataclass(frozen=True, slots=True)
class ComponentStatus:
    body: str
    left_hand: str
    right_hand: str


@dataclass(frozen=True, slots=True)
class ProcessImageResult:
    sample_id: str
    output_dir: Path
    skeleton: SignSkeleton
    components: ComponentStatus
    backend: str
    model_sha256: Mapping[str, str]
    elapsed_ms: float
    completed_with_fallback: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "output_dir", Path(self.output_dir))
        object.__setattr__(
            self,
            "model_sha256",
            MappingProxyType(dict(self.model_sha256)),
        )


Detector = Callable[..., Schema3Documents]
Writer = Callable[[Schema3Documents, Path], Path]
Loader = Callable[[Path], SignSkeleton]


@dataclass(frozen=True, slots=True)
class ProcessingDependencies:
    detector: Detector = detect_image
    writer: Writer = write_schema3_sample
    loader: Loader = load_sign_skeleton
    clock: Callable[[], datetime] = datetime.now
    suffix: Callable[[], str] = lambda: uuid4().hex[:8]
    timer: Callable[[], float] = perf_counter


ProgressCallback = Callable[[ProgressEvent], None]


@dataclass(frozen=True, slots=True)
class _OutputReservation:
    output_dir: Path
    lock_dir: Path
    created_output_root: bool


def process_one_image(
    request: ProcessImageRequest,
    *,
    progress: ProgressCallback | None = None,
    dependencies: ProcessingDependencies | None = None,
) -> ProcessImageResult:
    """Process, atomically save, and strictly reload one labelled image."""
    services = dependencies or ProcessingDependencies()
    started = services.timer()
    _emit(progress, ProcessingPhase.VALIDATING_INPUT, "Validating input")
    _validate_request(request)
    model_hashes = _model_hashes(request)
    reservation = _reserve_output_directory(request, services)
    try:
        return _process_reserved(
            request, services, reservation.output_dir, model_hashes, started, progress
        )
    finally:
        _release_output_reservation(request.output_root, reservation)


def _process_reserved(
    request: ProcessImageRequest,
    services: ProcessingDependencies,
    output_dir: Path,
    model_hashes: Mapping[str, str],
    started: float,
    progress: ProgressCallback | None,
) -> ProcessImageResult:

    _emit(progress, ProcessingPhase.RUNNING_INFERENCE, "Running Hand and Pose inference")
    try:
        documents = services.detector(
            request.image_path,
            request.hand_model_path,
            request.pose_model_path,
            sign_language=request.sign_language,
            symbol=request.symbol,
            backend="mediapipe",
        )
        components = _component_status(documents)
    except ProcessingError:
        raise
    except Exception as error:
        raise ProcessingError(
            ProcessingErrorCode.INFERENCE_FAILED,
            ProcessingPhase.RUNNING_INFERENCE,
            "Hand and Pose inference failed",
            request.image_path,
            error,
        ) from error

    if components.left_hand == "default" and components.right_hand == "default":
        raise ProcessingError(
            ProcessingErrorCode.NO_HAND_DETECTED,
            ProcessingPhase.RUNNING_INFERENCE,
            "Both Hand components used fallback data",
            request.image_path,
        )

    _emit(progress, ProcessingPhase.WRITING_SCHEMA, "Saving Schema 3.0 sample")
    try:
        body_path = services.writer(documents, output_dir)
    except Schema3OutputError as error:
        error_code = (
            ProcessingErrorCode.SCHEMA_FAILED
            if isinstance(error.__cause__, Schema3Error)
            else ProcessingErrorCode.OUTPUT_FAILED
        )
        raise ProcessingError(
            error_code,
            ProcessingPhase.WRITING_SCHEMA,
            "Generated Schema 3.0 sample could not be committed",
            output_dir,
            error,
        ) from error
    except Schema3Error as error:
        raise ProcessingError(
            ProcessingErrorCode.SCHEMA_FAILED,
            ProcessingPhase.WRITING_SCHEMA,
            "Generated Schema 3.0 data was rejected",
            output_dir,
            error,
        ) from error
    except OSError as error:
        raise ProcessingError(
            ProcessingErrorCode.OUTPUT_FAILED,
            ProcessingPhase.WRITING_SCHEMA,
            "Schema 3.0 output could not be written",
            output_dir,
            error,
        ) from error
    except Exception as error:
        raise ProcessingError(
            ProcessingErrorCode.INTERNAL_ERROR,
            ProcessingPhase.WRITING_SCHEMA,
            "Unexpected output failure",
            output_dir,
            error,
        ) from error

    _emit(progress, ProcessingPhase.LOADING_RESULT, "Validating saved sample")
    try:
        skeleton = services.loader(body_path)
    except (OSError, Schema3Error) as error:
        failed_output = _quarantine_failed_output(output_dir)
        raise ProcessingError(
            ProcessingErrorCode.SCHEMA_FAILED,
            ProcessingPhase.LOADING_RESULT,
            "Saved Schema 3.0 sample could not be reloaded",
            failed_output,
            error,
        ) from error
    except Exception as error:
        failed_output = _quarantine_failed_output(output_dir)
        raise ProcessingError(
            ProcessingErrorCode.INTERNAL_ERROR,
            ProcessingPhase.LOADING_RESULT,
            "Unexpected strict reload failure",
            failed_output,
            error,
        ) from error

    _emit(progress, ProcessingPhase.COMPLETE, "Processing complete")
    elapsed_ms = max(0.0, (services.timer() - started) * 1000.0)
    return ProcessImageResult(
        sample_id=output_dir.name,
        output_dir=output_dir,
        skeleton=skeleton,
        components=components,
        backend="mediapipe",
        model_sha256=model_hashes,
        elapsed_ms=elapsed_ms,
        completed_with_fallback="default" in (
            components.body,
            components.left_hand,
            components.right_hand,
        ),
    )


def _validate_request(request: ProcessImageRequest) -> None:
    if not request.sign_language or not request.symbol:
        raise ProcessingError(
            ProcessingErrorCode.INVALID_LABEL,
            ProcessingPhase.VALIDATING_INPUT,
            "Sign Language and Symbol must contain non-whitespace text",
        )
    if (
        not request.image_path.is_file()
        or request.image_path.suffix.lower() not in IMAGE_EXTENSIONS
    ):
        raise ProcessingError(
            ProcessingErrorCode.INVALID_IMAGE,
            ProcessingPhase.VALIDATING_INPUT,
            "Input must be an existing supported image file",
            request.image_path,
        )
    for model_path in (request.hand_model_path, request.pose_model_path):
        if not model_path.is_file():
            raise ProcessingError(
                ProcessingErrorCode.MODEL_NOT_FOUND,
                ProcessingPhase.VALIDATING_INPUT,
                "Required model file does not exist",
                model_path,
            )
    if request.output_root.exists() and not request.output_root.is_dir():
        raise ProcessingError(
            ProcessingErrorCode.OUTPUT_FAILED,
            ProcessingPhase.VALIDATING_INPUT,
            "Output root is not a directory",
            request.output_root,
        )


def _model_hashes(request: ProcessImageRequest) -> Mapping[str, str]:
    hashes: dict[str, str] = {}
    for name, model_path in (
        ("hand", request.hand_model_path),
        ("pose", request.pose_model_path),
    ):
        try:
            digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
        except OSError as error:
            raise ProcessingError(
                ProcessingErrorCode.MODEL_NOT_FOUND,
                ProcessingPhase.VALIDATING_INPUT,
                "Required model file could not be read",
                model_path,
                error,
            ) from error
        hashes[name] = digest
    return MappingProxyType(hashes)


def _component_status(documents: Schema3Documents) -> ComponentStatus:
    try:
        body = str(documents.body["body"]["data_status"])  # type: ignore[index]
        left = str(documents.left_hand["data_status"])
        right = str(documents.right_hand["data_status"])
    except (KeyError, TypeError) as error:
        raise ProcessingError(
            ProcessingErrorCode.INFERENCE_FAILED,
            ProcessingPhase.RUNNING_INFERENCE,
            "Inference returned component status in an invalid shape",
            cause=error,
        ) from error
    if any(status not in {"detected", "default"} for status in (body, left, right)):
        raise ProcessingError(
            ProcessingErrorCode.INFERENCE_FAILED,
            ProcessingPhase.RUNNING_INFERENCE,
            "Inference returned an unknown component status",
        )
    return ComponentStatus(body, left, right)


def _reserve_output_directory(
    request: ProcessImageRequest,
    services: ProcessingDependencies,
) -> _OutputReservation:
    timestamp = services.clock().strftime("%Y%m%d_%H%M%S")
    base_id = "_".join(
        (
            _safe_component(request.sign_language),
            _safe_component(request.symbol),
            timestamp,
        )
    )
    created_output_root = not request.output_root.exists()
    try:
        request.output_root.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ProcessingError(
            ProcessingErrorCode.OUTPUT_FAILED,
            ProcessingPhase.VALIDATING_INPUT,
            "Output root could not be created",
            request.output_root,
            error,
        ) from error
    for attempt in range(101):
        if attempt == 0:
            candidate = request.output_root / base_id
        else:
            suffix = _safe_component(services.suffix())[:16] or uuid4().hex[:8]
            candidate = request.output_root / f"{base_id}_{suffix}"
        lock_dir = request.output_root / f".{candidate.name}.reservation"
        try:
            lock_dir.mkdir()
        except FileExistsError:
            continue
        except OSError as error:
            raise ProcessingError(
                ProcessingErrorCode.OUTPUT_FAILED,
                ProcessingPhase.VALIDATING_INPUT,
                "Output directory could not be reserved",
                candidate,
                error,
            ) from error
        if candidate.exists():
            lock_dir.rmdir()
            continue
        return _OutputReservation(candidate, lock_dir, created_output_root)
    raise ProcessingError(
        ProcessingErrorCode.OUTPUT_FAILED,
        ProcessingPhase.VALIDATING_INPUT,
        "Could not allocate a unique output directory",
        request.output_root,
    )


def _release_output_reservation(
    output_root: Path, reservation: _OutputReservation
) -> None:
    try:
        reservation.lock_dir.rmdir()
    except OSError:
        pass
    if reservation.created_output_root:
        try:
            output_root.rmdir()
        except OSError:
            pass


def _quarantine_failed_output(output_dir: Path) -> Path:
    quarantine = writer_residue_path(output_dir, "failed-new", uuid4().hex)
    try:
        output_dir.replace(quarantine)
    except OSError:
        return output_dir
    return quarantine


def _safe_component(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    safe = "".join(
        "_"
        if character in _WINDOWS_FORBIDDEN
        or unicodedata.category(character) in {"Cc", "Cf", "Cs"}
        else character
        for character in normalized
    ).rstrip(" .")
    if not safe:
        safe = "_"
    if safe.split(".", maxsplit=1)[0].upper() in _WINDOWS_RESERVED_STEMS:
        safe = f"_{safe}"
    return safe[:64].rstrip(" .") or "_"


def _emit(
    callback: ProgressCallback | None,
    phase: ProcessingPhase,
    message: str,
) -> None:
    if callback is not None:
        callback(ProgressEvent(phase, message))
