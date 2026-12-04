"""Common fixed-scale raster diagnostics, using actual VTK and actual SVG paths."""

import json
from pathlib import Path

import cv2
import numpy as np
import pyvista as pv
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator.contour_vectorizer import ContourVectorizationError
from fingerspelling_asset_generator.illustration_fidelity import render_fidelity_svg
from fingerspelling_asset_generator.svg_asset import SvgRenderOptions
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from .metrics import poly
from .projection import render_diagnostic_svg


def raster(svg, path, size=1024):
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    assert renderer.isValid()
    im = QImage(size, size, QImage.Format.Format_ARGB32)
    im.fill(0xFFFFFFFF)
    painter = QPainter(im)
    renderer.render(painter)
    painter.end()
    assert im.save(str(path))


def images(illustration, sk, cam, dest, label, errors=None):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    art = illustration.art
    direction = np.array(cam.direction, float)
    direction /= np.linalg.norm(direction)
    right = np.cross(direction, cam.view_up)
    right /= np.linalg.norm(right)
    up = np.cross(right, direction)
    origin = np.array(
        [[v.x, v.y, v.z] for v in (sk.body.left_shoulder, sk.body.right_shoulder)]
    ).mean(axis=0)
    focus = origin - up * (256 - art.anchor[1]) / art.scale
    scene = pv.Plotter(off_screen=True, window_size=(1024, 1024))
    scene.set_background("white")
    for _side, mesh, color in zip(
        ("left", "right"), illustration.meshes, ("#b2bbc7", "#cbc0b1"), strict=True
    ):
        scene.add_mesh(
            poly(mesh.vertices, mesh.faces),
            color=color,
            smooth_shading=True,
            ambient=0.25,
            diffuse=0.75,
            specular=0.08,
            reset_camera=False,
        )
    scene.camera_position = [focus - direction * 3, focus, up]
    scene.enable_parallel_projection()
    scene.camera.parallel_scale = 256 / art.scale
    scene.screenshot(str(dest / "shaded.png"))
    if errors is not None:
        scene.clear()
        for mesh, delta in zip(illustration.meshes, errors, strict=True):
            scene.add_mesh(
                poly(mesh.vertices, mesh.faces),
                scalars=delta * 1000,
                clim=(0, 30),
                cmap="inferno",
                show_scalar_bar=False,
                reset_camera=False,
            )
        scene.camera_position = [focus - direction * 3, focus, up]
        scene.enable_parallel_projection()
        scene.camera.parallel_scale = 256 / art.scale
        scene.screenshot(str(dest / "deviation-0-30mm.png"))
    scene.close()
    im = np.full((1024, 1024, 3), 255, np.uint8)
    chains = [
        [0, 1, 2, 3, 4],
        [0, 5, 6, 7, 8],
        [5, 9, 10, 11, 12],
        [9, 13, 14, 15, 16],
        [13, 17, 18, 19, 20],
        [17, 0],
    ]
    for side, color in zip(("left", "right"), ((100, 100, 210), (185, 110, 40)), strict=True):
        pts = np.array([[v.x, v.y, v.z] for v in getattr(sk, side + "_hand").landmarks])
        xy = np.rint(
            lr._project_vertices(pts, origin, right, up, art.scale, art.anchor) * 2
        ).astype(int)
        for chain in chains:
            for i, j in zip(chain, chain[1:], strict=False):
                cv2.line(im, tuple(xy[i]), tuple(xy[j]), color, 2, cv2.LINE_AA)
        for i, p in enumerate(xy):
            cv2.circle(im, tuple(p), 4, color, -1, cv2.LINE_AA)
            cv2.putText(
                im,
                str(i),
                tuple(p + [4, -4]),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.35,
                color,
                1,
                cv2.LINE_AA,
            )
    cv2.imwrite(str(dest / "observations.png"), im)
    opts = SvgRenderOptions(label, label, "Phase 0 diagnostic; no human acceptance", "both")
    exports = {}
    for name, textures in [("structure", False), ("final", True)]:
        filename = name + ".svg"
        try:
            svg = render_fidelity_svg(illustration, opts, textures=textures)
            exports[name] = {"status": "baseline-exported", "file": filename}
        except ContourVectorizationError as error:
            filename = name + "-diagnostic.svg"
            svg = render_diagnostic_svg(illustration, opts, textures=textures)
            exports[name] = {
                "status": "baseline-rejected-diagnostic-only",
                "file": filename,
                "error": str(error),
            }
        assert "currentColor" in svg and "clipPath" not in svg
        (dest / filename).write_text(svg, encoding="utf8")
        raster(svg, dest / (name + ".png"))
    (dest / "render-diagnostics.json").write_text(
        json.dumps(art.diagnostics, indent=2), encoding="utf8"
    )
    (dest / "export-status.json").write_text(json.dumps(exports, indent=2), encoding="utf8")
    return exports


def board(groups, dest):
    rows = []
    for g in groups:
        columns = []
        for name in ("observations", "shaded", "structure", "final"):
            im = cv2.imread(str(Path(g) / f"{name}.png"))
            top = np.full((46, 1024, 3), 255, np.uint8)
            cv2.putText(
                top,
                Path(g).name
                + " / "
                + name
                + (" [diagnostic-only]" if (Path(g) / (name + "-diagnostic.svg")).exists() else ""),
                (16, 32),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (25, 25, 25),
                1,
                cv2.LINE_AA,
            )
            columns.append(np.vstack([top, im]))
        rows.append(np.hstack(columns))
    cv2.imwrite(str(dest), np.vstack(rows))
