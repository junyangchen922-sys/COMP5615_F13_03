"""Minimal official HaMeR loader; mirrors existing adapter setup without eager UI/schema imports."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np


class OfficialRuntime:
    def __init__(self, detector_path, *, hamer_root, checkpoint_path, device, rescale_factor):
        # Original-pickle compatibility reused from M01-A, process-local only.
        from mano_m01a import native  # noqa: F401

        sys.path.insert(0, str(hamer_root))
        if sys.platform == "win32":
            os.environ.setdefault("PYOPENGL_PLATFORM", "win32")
        import mediapipe as mp
        from hamer.configs import get_config
        from hamer.datasets.vitdet_dataset import ViTDetDataset
        from hamer.models import HAMER
        from hamer.utils import recursive_to
        from mediapipe.tasks.python import BaseOptions, vision

        previous = Path.cwd()
        try:
            os.chdir(hamer_root)
            cfg = get_config(
                str(checkpoint_path.parent.parent / "model_config.yaml"), update_cachedir=True
            )
            cfg.defrost()
            if cfg.MODEL.BACKBONE.TYPE == "vit" and "BBOX_SHAPE" not in cfg.MODEL:
                assert cfg.MODEL.IMAGE_SIZE == 256
                cfg.MODEL.BBOX_SHAPE = [192, 256]
            if "PRETRAINED_WEIGHTS" in cfg.MODEL.BACKBONE:
                cfg.MODEL.BACKBONE.pop("PRETRAINED_WEIGHTS")
            cfg.freeze()
            model = (
                HAMER.load_from_checkpoint(
                    str(checkpoint_path), strict=False, cfg=cfg, init_renderer=False
                )
                .to(device)
                .eval()
            )
        finally:
            os.chdir(previous)
        self._model = model
        self._model_cfg = cfg
        self._dataset_type = ViTDetDataset
        self._recursive_to = recursive_to
        self._mp = mp
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=Path(detector_path).read_bytes()),
            running_mode=vision.RunningMode.IMAGE,
            num_hands=2,
            min_hand_detection_confidence=0.3,
        )
        self._detector = vision.HandLandmarker.create_from_options(options)

    def detect(self, rgb):
        raw = self._detector.detect(
            self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        )
        return SimpleNamespace(
            hands=[
                SimpleNamespace(
                    image_joints=np.array([[p.x, p.y, p.z] for p in pts], np.float32),
                    handedness=raw.handedness[i][0].category_name,
                    handedness_score=float(raw.handedness[i][0].score),
                )
                for i, pts in enumerate(raw.hand_landmarks)
            ]
        )

    @staticmethod
    def _boxes(hands, width, height):
        boxes = []
        for hand in hands:
            xy = np.clip(hand.image_joints[:, :2], 0, 1)
            boxes.append([*(xy.min(0) * [width, height]), *(xy.max(0) * [width, height])])
        return np.asarray(boxes, np.float32)

    def close(self):
        self._detector.close()


def read_rgb(path):
    import cv2

    result = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if result is None:
        raise ValueError(f"Unreadable image: {path}")
    return cv2.cvtColor(result, cv2.COLOR_BGR2RGB)
