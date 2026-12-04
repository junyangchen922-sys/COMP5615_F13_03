import os
import tempfile
import unittest
from pathlib import Path

from cv_experiment.pipeline import detect_image, write_schema3_sample
from cv_experiment.schema3 import DataStatus, load_sign_skeleton


class HaMeRIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(
        all(
            os.environ.get(name)
            for name in (
                "HAMER_ROOT",
                "HAMER_CHECKPOINT",
                "MEDIAPIPE_MODEL",
                "POSE_MODEL",
                "HAMER_TEST_IMAGE",
            )
        ),
        "Set HaMeR, MediaPipe Hand/Pose, and smoke-image environment variables",
    )
    def test_official_pretrained_smoke(self) -> None:
        documents = detect_image(
            Path(os.environ["HAMER_TEST_IMAGE"]),
            Path(os.environ["MEDIAPIPE_MODEL"]),
            Path(os.environ["POSE_MODEL"]),
            sign_language="ASL",
            symbol="smoke",
            backend="hamer",
            hamer_root=Path(os.environ["HAMER_ROOT"]),
            hamer_checkpoint=Path(os.environ["HAMER_CHECKPOINT"]),
            device=os.environ.get("HAMER_DEVICE", "cuda"),
        )
        with tempfile.TemporaryDirectory() as directory:
            body_path = write_schema3_sample(documents, Path(directory) / "sample")
            skeleton = load_sign_skeleton(body_path)

        self.assertEqual(skeleton.schema_version, "3.0")
        self.assertEqual((skeleton.sign_language, skeleton.symbol), ("ASL", "smoke"))
        self.assertEqual(len(skeleton.all_points()), 50)
        self.assertIn(
            DataStatus.DETECTED,
            (skeleton.left_hand.data_status, skeleton.right_hand.data_status),
        )
        self.assertEqual(documents.body["hands"]["left"]["file"], "left_hand.json")
        self.assertEqual(documents.body["hands"]["right"]["file"], "right_hand.json")


if __name__ == "__main__":
    unittest.main()
