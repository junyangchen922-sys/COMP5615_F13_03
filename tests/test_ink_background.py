"""Offline regression for dark line art on a nonwhite AI-generated canvas."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from scripts.demo_d01.common import sha


def line_art(path, background):
    image = Image.new("RGB", (256, 256), background)
    draw = ImageDraw.Draw(image)
    draw.ellipse((60, 25, 196, 230), outline="black", width=4)
    draw.line((100, 65, 100, 150), fill="black", width=2)
    draw.line((115, 65, 115, 150), fill="black", width=2)
    draw.line((135, 160, 165, 165), fill="black", width=2)
    image.save(path)
    return image


def test_colored_background_is_removed_without_losing_lines_or_holes(tmp_path):
    from scripts.demo_d01.ink_background import prepare_ink
    from scripts.demo_d01.vectorization import StructureGate

    source = tmp_path / "original.png"
    original = line_art(source, (109, 132, 163))
    before = sha(source)
    clean, record = prepare_ink(source, tmp_path / "background", 200)
    assert sha(source) == before
    assert record["method"] == "border-estimated-black-ink-matte-v1"
    assert record["source_png_sha256"] == before
    with Image.open(clean) as result:
        rgba = np.asarray(result.convert("RGBA"))
    expected = np.asarray(original).max(2) == 0
    assert rgba[0, 0, 3] == 0 and rgba[100, 100, 3] == 255
    assert StructureGate(expected).check(rgba[:, :, 3] > 55)
    assert (tmp_path / "background/manifest.json").is_file()


@pytest.mark.parametrize("alpha", [False, True])
def test_white_or_true_transparent_input_keeps_existing_trace_signal(tmp_path, alpha):
    from scripts.demo_d01.ink_background import prepare_ink

    source = tmp_path / "original.png"
    im = line_art(source, "white")
    if alpha:
        a = np.asarray(im).copy()
        rgba = np.zeros((*a.shape[:2], 4), dtype=np.uint8)
        rgba[:, :, 3] = 255 - a[:, :, 0]
        Image.fromarray(rgba).save(source)
    clean, record = prepare_ink(source, tmp_path / "background", 200)
    assert clean == source and record is None
    assert not (tmp_path / "background").exists()


@pytest.mark.parametrize("background", [(10, 10, 10), (255, 255, 255)])
def test_blank_or_unsupported_dark_canvas_is_not_made_into_valid_art(tmp_path, background):
    from scripts.demo_d01.ink_background import prepare_ink

    source = tmp_path / "original.png"
    Image.new("RGB", (256, 256), background).save(source)
    clean, record = prepare_ink(source, tmp_path / "background", 200)
    assert clean == source and record is None


def test_multicolor_scene_is_not_silently_matted(tmp_path):
    from scripts.demo_d01.ink_background import prepare_ink

    source = tmp_path / "photo.png"
    image = line_art(source, (109, 132, 163))
    ImageDraw.Draw(image).rectangle((60, 70, 190, 190), fill=(230, 30, 30))
    image.save(source)
    clean, record = prepare_ink(source, tmp_path / "background", 200)
    assert clean == source and record is None


def test_saved_download_is_vectorized_locally_with_original_and_ledger_retained(tmp_path, monkeypatch):
    import requests
    from PySide6.QtWidgets import QApplication

    from scripts.demo_d01.common import read, svg_raster, validate_svg, write
    from scripts.demo_d01.generation import finish_download

    app = QApplication.instance() or QApplication([])
    assert app is not None
    def no_network(*args, **kwargs):
        pytest.fail("Local vectorization must not make HTTP requests")
    monkeypatch.setattr(requests.sessions.Session, "request", no_network)
    ledger = tmp_path / "downloaded"
    ledger.mkdir()
    original = ledger / "image.png"
    line_art(original, (109, 132, 163))
    write(ledger / "state.json", {
        "status": "downloaded", "post_attempts": 1, "http_status": 200,
        "request_id": "saved-request", "generated_images": [{"file": "image.png"}],
    })
    before = {p: sha(p) for p in ledger.iterdir()}
    result_dir = tmp_path / "local-recovery"
    result_dir.mkdir()
    result = finish_download(result_dir, {"input_id": "retained-image"}, ledger)
    assert result["status"] == "complete" and result["request_id"] == "saved-request"
    assert {p: sha(p) for p in ledger.iterdir()} == before
    assert sha(result_dir / "original.png") == before[original]
    svg = result_dir / result["svg"]
    text = validate_svg(svg)
    assert "<image" not in text and "<rect" not in text
    raster = np.asarray(svg_raster(svg, (256, 256)))
    assert raster[0, 0, 3] == 0 and raster[:, :, 3].max() == 255
    assert read(result_dir / "trace-background/manifest.json")["ai_requests"] == 0


def test_background_instruction_is_explicit_in_static_and_video_prompts():
    from scripts.demo_d01.prompts import base_prompt
    from scripts.demo_d01.video_pipeline.provider import key_prompt

    prompt = key_prompt({"settings": {"label": "test"}}, {
        "source_time_s": 0.0, "first_reference_role": "original source",
    })
    for text in (base_prompt(), prompt):
        assert "#FFFFFF" in text and "Never copy" in text
        assert "checkerboard" in text and "local exporter" in text
