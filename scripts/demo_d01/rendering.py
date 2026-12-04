"""Same frozen meshes and orthographic camera for shaded and vector references."""

import json
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator.illustration_fidelity import _rounded_command
from fingerspelling_asset_generator.surface_details import clip_detail_paths
from fingerspelling_asset_generator.surface_structure import depth_buffer, visible_structure

from scripts.g01b.common import qt_render

from .common import validate_svg, write


def camera_basis(camera):
    d = np.asarray(camera["focal_point"], dtype=float) - camera["position"]
    d /= np.linalg.norm(d)
    right = np.cross(d, camera["view_up"])
    right /= np.linalg.norm(right)
    up = np.cross(right, d)
    return d, right, up


def render(meshes, camera, dest, metadata):
    import pyvista as pv

    dest = Path(dest)
    d, right, up = camera_basis(camera)
    center = np.asarray(camera["focal_point"])
    scale = 256 / float(camera["parallel_scale"])
    q = [
        np.column_stack(
            [256 + (m.vertices - center) @ right * scale, 256 - (m.vertices - center) @ up * scale]
        )
        for m in meshes
    ]
    plot = pv.Plotter(off_screen=True, window_size=(1024, 1024))
    try:
        plot.set_background("white")
        for m in meshes:
            poly = pv.PolyData(
                m.vertices, np.column_stack([np.full(len(m.faces), 3), m.faces]).ravel()
            )
            plot.add_mesh(
                poly, color="#cdc6ba", smooth_shading=True, ambient=0.4, diffuse=0.6, specular=0
            )
        plot.camera.position = camera["position"]
        plot.camera.focal_point = camera["focal_point"]
        plot.camera.up = camera["view_up"]
        plot.enable_parallel_projection()
        plot.camera.parallel_scale = camera["parallel_scale"]
        plot.reset_camera_clipping_range()
        plot.screenshot(str(dest / "shaded.png"))
    finally:
        plot.close()
    viewbox = (0.0, 0.0, 512.0, 512.0)
    depths = [
        depth_buffer(p, m.vertices, m.faces, d, viewbox) for p, m in zip(q, meshes, strict=True)
    ]
    combined = np.minimum.reduce(depths)
    ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", ns)
    root = ET.Element(
        "{" + ns + "}svg",
        {"viewBox": "0 0 512 512", "role": "img", "aria-labelledby": "title desc"},
    )
    ET.SubElement(root, "title", {"id": "title"}).text = "Structural hand preview"
    ET.SubElement(
        root, "desc", {"id": "desc"}
    ).text = (
        "Current frozen pose and view. Approximate structure; gesture and contact require review."
    )
    ET.SubElement(root, "metadata").text = json.dumps(
        {
            **metadata,
            "publication_ready": False,
            "details": "disabled; no fallback textures",
            "visibility": "baked locally visible vector fragments",
        }
    )
    diag = {}
    for idx, (m, p, z) in enumerate(zip(meshes, q, depths, strict=True)):
        outlines, _ = lr._projected_union_outlines(p, m.faces, viewbox, true_union=True)
        visible = np.full(z.shape, 255, np.uint8)
        for j, other in enumerate(depths):
            if j == idx:
                continue
            present = np.isfinite(z) & np.isfinite(other)
            hidden = np.zeros(z.shape, bool)
            hidden[present] = (other[present] < z[present] - 0.00002) | (
                (abs(other[present] - z[present]) <= 0.00002) & (j < idx)
            )
            visible[hidden] = 0
        outlines = clip_detail_paths(
            outlines,
            visible,
            viewbox,
            pixels_per_unit=3,
            minimum_fragment_length=1.5,
            samples_per_unit=6,
        )
        structure, di = visible_structure(p, m, d, combined, z, viewbox)
        diag[str(idx)] = di
        for lines, width, kind in (
            (outlines, 2.2, "outer-contour"),
            (structure, 1.5, "visible-structure"),
        ):
            for line in lines:
                ET.SubElement(
                    root,
                    "path",
                    {
                        "d": _rounded_command(line),
                        "fill": "none",
                        "stroke": "currentColor",
                        "stroke-width": str(width),
                        "stroke-linecap": "round",
                        "stroke-linejoin": "round",
                        "data-layer": kind,
                    },
                )
    path = dest / "structure.svg"
    path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf8")
    validate_svg(path)
    qt_render(path.read_text(encoding="utf8"), dest / "structure.png", 1024)
    write(
        dest / "render-diagnostics.json",
        {"structure": diag, "details_fallback": False, "contact_validated": False},
    )
    return path
