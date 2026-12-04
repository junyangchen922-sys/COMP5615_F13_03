"""Local black-ink matting for a nearly uniform AI canvas; never edits the source."""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from .common import sha, write


def prepare_ink(source, destination, threshold):
    source, destination = Path(source), Path(destination)
    with Image.open(source) as image:
        rgba = ImageOps.exif_transpose(image).convert("RGBA")
    rgb = np.asarray(Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba))[:, :, :3]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # Keep the established white/transparent tracing signal exactly as it was.
    if (gray < threshold).mean() < .35:
        return source, None
    pixels = rgb.astype(float)
    rim = max(1, min(rgb.shape[:2]) // 32)
    border = np.concatenate((pixels[:rim].reshape(-1, 3), pixels[-rim:].reshape(-1, 3),
                             pixels[:, :rim].reshape(-1, 3), pixels[:, -rim:].reshape(-1, 3)))
    background = np.median(border, axis=0)
    if background.mean() < 64 or np.quantile(np.linalg.norm(border - background, axis=1), .95) > 24:
        return source, None
    shade = (pixels @ background) / (background @ background)
    residual = np.linalg.norm(pixels - shade[:, :, None] * background, axis=2)
    # Only a dominant flat canvas and dark strokes are supported, not photo matting.
    if ((np.linalg.norm(pixels - background, axis=2) < 32).mean() < .65
            or np.quantile(residual, .99) > 24):
        return source, None
    # Unmix black against the measured canvas, suppress its small texture variations,
    # and retain partially opaque edge pixels. No dilation, closing or invented lines.
    alpha = np.rint(np.clip((.85 - shade) / .65, 0, 1) * 255).astype(np.uint8)
    ink_fraction = float((alpha > 255 - threshold).mean())
    if not .0001 < ink_fraction < .35:
        return source, None
    destination.mkdir(parents=True, exist_ok=False)
    clean = np.zeros((*alpha.shape, 4), dtype=np.uint8)
    clean[:, :, 3] = alpha
    target = destination / "ink.png"
    Image.fromarray(clean).save(target)
    record = {
        "method": "border-estimated-black-ink-matte-v1",
        "source_png_sha256": sha(source), "ink_png_sha256": sha(target),
        "background_rgb": background.tolist(), "ink_fraction": ink_fraction,
        "transparent_png": "ink.png", "original_preserved": True,
        "ai_requests": 0, "morphology": "none", "publication_ready": False,
    }
    write(destination / "manifest.json", record)
    return target, record
