import tempfile
import unittest
from pathlib import Path

import numpy as np

from cv_experiment.estimators.base import (
    EstimationResult,
    HandEstimate,
    PoseEstimationResult,
)
from cv_experiment.pipeline import write_schema3_sample
from cv_experiment.schema3 import DataStatus, build_schema3_documents, load_sign_skeleton
from cv_experiment.schema3.templates import DEFAULT_POSE
from cv_experiment.training import skeleton_features


def _estimation(backend: str) -> EstimationResult:
    spatial = np.asarray(DEFAULT_POSE, dtype=np.float32)
    metric_reference = spatial * 0.08
    if backend == "mediapipe":
        spatial = metric_reference.copy()
    image = spatial.copy() * 0.08
    image[:, 0] += 0.5
    image[:, 1] += 0.5
    result = EstimationResult(
        hands=[
            HandEstimate(
                image_joints=image,
                spatial_joints=spatial,
                metric_reference_joints=metric_reference,
                handedness="Right",
                handedness_score=0.99,
                spatial_metadata={
                    "source": backend,
                    "unit": "meter" if backend == "mediapipe" else "model_unit",
                    "equivalent_to_mediapipe_world": backend == "mediapipe",
                },
            )
        ],
        estimator_metadata={
            "backend": backend,
            "image_landmarks_source": "mediapipe",
            "spatial_landmarks_source": backend,
        },
        inference_time_ms=12.5,
    )
    return result


def _missing_pose() -> PoseEstimationResult:
    return PoseEstimationResult(
        world_joints=None,
        estimator_metadata={"backend": "mediapipe_pose"},
        inference_time_ms=0.0,
    )


class BackendContractTests(unittest.TestCase):
    def test_hand_estimate_keeps_legacy_positional_argument_order(self) -> None:
        image = np.zeros((21, 3), dtype=np.float32)
        spatial = np.ones((21, 3), dtype=np.float32)
        spatial_metadata = {"source": "legacy"}
        backend_details = {"trace": "legacy"}

        hand = HandEstimate(
            image,
            spatial,
            "Left",
            0.75,
            spatial_metadata,
            backend_details,
        )

        self.assertEqual(hand.handedness, "Left")
        self.assertEqual(hand.handedness_score, 0.75)
        self.assertEqual(hand.spatial_metadata, spatial_metadata)
        self.assertEqual(hand.backend_details, backend_details)
        self.assertIsNone(hand.metric_reference_joints)

    def test_both_backends_expose_an_independent_metric_reference(self) -> None:
        for backend in ("mediapipe", "hamer"):
            with self.subTest(backend=backend):
                hand = _estimation(backend).hands[0]
                self.assertIsNotNone(hand.metric_reference_joints)
                assert hand.metric_reference_joints is not None
                self.assertAlmostEqual(
                    float(
                        np.linalg.norm(
                            hand.metric_reference_joints[9]
                            - hand.metric_reference_joints[0]
                        )
                    ),
                    0.056,
                    places=6,
                )
                if backend == "hamer":
                    assert hand.spatial_joints is not None
                    self.assertFalse(
                        np.array_equal(hand.spatial_joints, hand.metric_reference_joints)
                    )

    def test_both_backends_share_schema3_normalization_and_features(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            for backend in ("mediapipe", "hamer"):
                with self.subTest(backend=backend):
                    documents = build_schema3_documents(
                        _estimation(backend),
                        _missing_pose(),
                        sign_language="BSL",
                        symbol=backend,
                        metadata={"backend": backend},
                    )
                    body_path = write_schema3_sample(
                        documents, Path(directory) / backend
                    )
                    skeleton = load_sign_skeleton(body_path)

                    self.assertEqual(skeleton.schema_version, "3.0")
                    self.assertEqual(skeleton.sign_language, "BSL")
                    self.assertEqual(skeleton.symbol, backend)
                    self.assertIs(skeleton.left_hand.data_status, DataStatus.DEFAULT)
                    self.assertIs(skeleton.right_hand.data_status, DataStatus.DETECTED)
                    wrist = skeleton.right_hand.landmarks[0]
                    middle = skeleton.right_hand.landmarks[9]
                    self.assertAlmostEqual(
                        float(
                            np.linalg.norm(
                                np.asarray((middle.x, middle.y, middle.z))
                                - np.asarray((wrist.x, wrist.y, wrist.z))
                            )
                        ),
                        0.056,
                        places=6,
                    )
                    self.assertEqual(skeleton_features(skeleton).shape, (150,))


if __name__ == "__main__":
    unittest.main()
