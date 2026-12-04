"""Risk-based offline RV tests. No network or model dependencies."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap import ROOT, read, sha
from curves import fit
from fitting import fit_native
from native_trace import image_native, parameters, structure


def test_original_download_and_native_decode():
    p = read(ROOT / "scripts/mano_m02rv/protocol.json")
    image = ROOT / p["input"]
    assert sha(image) == p["input_sha256"]
    rgb = image_native(image)
    assert rgb.size == (2048, 2048)
    assert np.array_equal(np.asarray(rgb), np.asarray(Image.open(image).convert("RGB")))


def test_scaled_native_fit_matches_canonical_fit():
    t = np.linspace(0, 2 * np.pi, 140, endpoint=False)
    p = np.column_stack([20 + 12 * np.cos(t), 20 + 5 * np.sin(t)])
    _, _, a = fit(p, error=0.8, sigma=0.5)
    _, _, b = fit_native(p * 2, 2, 1.6, 1.0)
    assert a.shape == b.shape
    assert np.allclose(a, b / 2, atol=1e-6)


def test_area_and_raw_sampling_have_distinct_scaling():
    a, b = parameters(1024), parameters(2048)
    assert b["min_component_area"] == 4 * a["min_component_area"]
    assert b["error"] == 2 * a["error"]
    assert b["mask_sampling"] == a["mask_sampling"]
    assert b["fit_samples_per_pixel"] == a["fit_samples_per_pixel"] / 2


def test_new_gap_closure_rejected():
    a = np.zeros((40, 40), np.uint8)
    a[5:35, 5:15] = 1
    a[5:35, 17:27] = 1
    b = a.copy()
    b[19:21, 15:17] = 1
    assert not structure(a, b)["pass"]


def test_equal_count_hole_replacement_rejected():
    a = np.ones((50, 50), np.uint8)
    a[10:15, 10:15] = 0
    b = np.ones_like(a)
    b[30:35, 30:35] = 0
    assert not structure(a, b)["pass"]


def test_short_line_loss_rejected():
    a = np.zeros((40, 40), np.uint8)
    a[10, 10:14] = 1
    a[20:30, 20:30] = 1
    b = a.copy()
    b[10, 10:14] = 0
    assert not structure(a, b)["pass"]


def test_png_not_resized_during_native_boundary_extraction(monkeypatch):
    import cv2
    import native_trace

    p = parameters(2048)
    gray = np.full((2048, 2048), 255, np.uint8)
    gray[900:916, 1000:1030] = 0
    mask = (gray < 200).astype("uint8")
    resize = cv2.resize
    seen = []

    def spy(src, *args, **kwargs):
        out = resize(src, *args, **kwargs)
        assert out.shape[0] >= src.shape[0] and out.shape[1] >= src.shape[1]
        seen.append((src.shape, out.shape))
        return out

    monkeypatch.setattr(cv2, "resize", spy)
    source, _ = native_trace.boundaries(gray, mask, p)
    assert seen == [((2048, 2048), (8192, 8192))]
    assert min(source[0][:, 0]) > 990


def test_native_to_svg_affine_round_trip():
    import re

    from smooth_trace import transform_command

    cmd = "M 1876.12345,0.00001 C 1860.12500,30.53125 1859.99999,30.00000 1800.31250,55.12500 Z"
    output = transform_command(cmd, 512 / 2048)
    a = np.array([float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", cmd)])
    b = np.array([float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", output)])
    assert np.max(abs(a - b * 4)) <= 0.000021
