"""Train a baseline classifier from generated Schema 3.0 samples."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .schema3 import SignSkeleton, load_sign_skeleton
from .schema3.residue import is_within_writer_residue


def skeleton_features(skeleton: SignSkeleton) -> np.ndarray:
    """Flatten Body, left Hand, and right Hand XYZ values in canonical order."""
    coordinates = [
        coordinate
        for point in skeleton.all_points()
        for coordinate in (point.x, point.y, point.z)
    ]
    try:
        features = np.asarray(coordinates, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(
            "Skeleton features require coordinates representable as finite float64 values"
        ) from error
    if not np.isfinite(features).all():
        raise ValueError("Skeleton features require finite float64 coordinates")
    return features


def _group_id(label: str, source_path: str) -> str:
    """Keep flips and nearby sequential frames in the same split."""
    stem = Path(source_path).stem
    base_stem = re.sub(r"\s+flip$", "", stem, flags=re.IGNORECASE)
    match = re.search(r"(\d+)$", base_stem)
    if match:
        frame_number = int(match.group(1))
        return f"{label}/sequence_block_{frame_number // 50}"
    return f"{label}/{base_stem}"


def load_dataset(json_dir: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, int]]:
    features: list[np.ndarray] = []
    labels: list[str] = []
    groups: list[str] = []

    for body_path in sorted(json_dir.rglob("body.json")):
        if is_within_writer_residue(body_path, json_dir):
            continue
        skeleton = load_sign_skeleton(body_path)
        features.append(skeleton_features(skeleton))
        labels.append(skeleton.symbol)
        groups.append(_group_id(skeleton.symbol, body_path.parent.as_posix()))

    if not features:
        raise ValueError(f"No usable skeleton JSON found in: {json_dir}")

    return (
        np.stack(features),
        np.asarray(labels),
        np.asarray(groups),
        dict(Counter(labels)),
    )


def stratified_group_holdout(
    labels: np.ndarray,
    groups: np.ndarray,
    *,
    validation_fraction: float = 0.2,
    random_state: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Select whole groups per class while retaining every class in both sets."""
    rng = np.random.default_rng(random_state)
    validation_groups: set[str] = set()

    for label in np.unique(labels):
        label_groups = np.unique(groups[labels == label])
        if len(label_groups) < 2:
            raise ValueError(f"Class {label!r} needs at least two independent groups")
        rng.shuffle(label_groups)
        group_count = min(
            max(1, round(len(label_groups) * validation_fraction)),
            len(label_groups) - 1,
        )
        validation_groups.update(label_groups[:group_count].tolist())

    validation_mask = np.isin(groups, list(validation_groups))
    return np.flatnonzero(~validation_mask), np.flatnonzero(validation_mask)


def train_baseline(
    json_dir: Path,
    model_path: Path,
    metrics_path: Path,
) -> dict[str, Any]:
    x, y, groups, data_stats = load_dataset(json_dir)
    train_indices, validation_indices = stratified_group_holdout(y, groups)

    model = Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "classifier",
                LogisticRegression(
                    max_iter=2000,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ]
    )
    model.fit(x[train_indices], y[train_indices])
    predictions = model.predict(x[validation_indices])
    classes = sorted(np.unique(y).tolist())

    metrics: dict[str, Any] = {
        "dataset": data_stats,
        "train_samples": int(len(train_indices)),
        "validation_samples": int(len(validation_indices)),
        "classes": classes,
        "split_strategy": "per_class_20pct_group_holdout_sequence_blocks_of_50",
        "accuracy": float(accuracy_score(y[validation_indices], predictions)),
        "balanced_accuracy": float(
            balanced_accuracy_score(y[validation_indices], predictions)
        ),
        "macro_f1": float(
            f1_score(y[validation_indices], predictions, average="macro")
        ),
        "classification_report": classification_report(
            y[validation_indices],
            predictions,
            labels=classes,
            output_dict=True,
            zero_division=0,  # pyright: ignore[reportArgumentType]
        ),
        "confusion_matrix": confusion_matrix(
            y[validation_indices], predictions, labels=classes
        ).tolist(),
    }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": model,
            "classes": classes,
            "feature_schema": "schema3_sign_skeleton_xyz_v1",
            "feature_count": int(x.shape[1]),
        },
        model_path,
    )
    metrics_path.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train a BSL skeleton baseline.")
    parser.add_argument("json_dir", type=Path, help="skeleton JSON dataset directory")
    parser.add_argument(
        "--model-output",
        type=Path,
        default=Path("output/models/bsl_baseline.joblib"),
    )
    parser.add_argument(
        "--metrics-output",
        type=Path,
        default=Path("output/metrics/bsl_baseline.json"),
    )
    args = parser.parse_args()

    metrics = train_baseline(args.json_dir, args.model_output, args.metrics_output)
    print(f"Classes: {', '.join(metrics['classes'])}")
    print(f"Train samples: {metrics['train_samples']}")
    print(f"Validation samples: {metrics['validation_samples']}")
    print(f"Accuracy: {metrics['accuracy']:.4f}")
    print(f"Balanced accuracy: {metrics['balanced_accuracy']:.4f}")
    print(f"Macro F1: {metrics['macro_f1']:.4f}")
    print(f"Model written to: {args.model_output.resolve()}")
    print(f"Metrics written to: {args.metrics_output.resolve()}")


if __name__ == "__main__":
    main()
