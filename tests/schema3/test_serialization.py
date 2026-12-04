from __future__ import annotations

from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import (
    default_sign_skeleton,
    documents_from_skeleton,
    load_sign_skeleton,
)


def test_documents_from_skeleton_round_trips_strictly(tmp_path):
    original = default_sign_skeleton("BSL", "B")
    documents = documents_from_skeleton(
        original,
        metadata={"review": {"status": "reviewed", "edit_count": 3}},
    )

    body_path = write_schema3_sample(documents, tmp_path / "reviewed")

    assert load_sign_skeleton(body_path) == original
    assert documents.body["metadata"] == {
        "review": {"status": "reviewed", "edit_count": 3}
    }


def test_documents_from_skeleton_copies_nested_metadata():
    metadata = {"source": {"backend": "mediapipe"}}

    documents = documents_from_skeleton(
        default_sign_skeleton("BSL", "B"), metadata=metadata
    )
    metadata["source"]["backend"] = "changed"

    assert documents.body["metadata"]["source"]["backend"] == "mediapipe"
