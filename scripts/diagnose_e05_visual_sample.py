"""Fixed-camera geometry diagnostics. No image synthesis or hand tracing."""

import json
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from fingerspelling_asset_generator import line_art_renderer as lr
from fingerspelling_asset_generator import pose_retarget as pr
from fingerspelling_asset_generator.hand_asset import load_rigged_hand_asset
from fingerspelling_asset_generator.mesh_deform import linear_blend_skin
from fingerspelling_asset_generator.pose_constraints import (
    contact_constraints_from_image_observations,
)
from fingerspelling_asset_generator.svg_asset import CameraSnapshot, SvgRenderOptions
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from cv_experiment.schema3 import load_sign_skeleton

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/e05-visual-sample"
OUT.mkdir(exist_ok=True, parents=True)
ASSET = load_rigged_hand_asset(ROOT / "hand-assets/opengameart-fps-arms-cc0-v2")


def raster(svg, path):
    im = QImage(1536, 1536, QImage.Format.Format_ARGB32)
    im.fill(0xFFFFFFFF)
    p = QPainter(im)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    im.save(str(path))


def data(case="E_05"):
    fixture = ROOT / "fingerspelling-asset-generator/tests/fixtures/illustration_golden/v2" / case
    skeleton = load_sign_skeleton(fixture / "source")
    expected = json.loads((fixture / "expected.json").read_text(encoding="utf8"))
    body = json.loads((fixture / "source/body.json").read_text(encoding="utf8"))
    contacts = contact_constraints_from_image_observations(
        skeleton,
        tuple((c["left_landmark"], c["right_landmark"]) for c in expected["contact_candidates"]),
        body["metadata"]["image_observations"],
    )
    pose = pr.retarget_pose_constrained(ASSET, skeleton, contacts)
    assert pose.render_skeleton is not None
    meshes = [
        linear_blend_skin(m, pose.bone_transforms) for m in (ASSET.left_mesh, ASSET.right_mesh)
    ]
    camera = CameraSnapshot(**json.loads((fixture / "camera.json").read_text(encoding="utf8")))
    return pose.render_skeleton, meshes, camera


def basis(sk, cam, art):
    dr = np.array(cam.direction)
    dr /= np.linalg.norm(dr)
    right = np.cross(dr, cam.view_up)
    right /= np.linalg.norm(right)
    up = np.cross(right, dr)
    anchor = np.array(
        [[getattr(p, k) for k in "xyz"] for p in (sk.body.left_shoulder, sk.body.right_shoulder)]
    ).mean(axis=0)
    return dr, right, up, anchor


def diagnostics(sk, meshes, cam, name, illustration=None):
    art = (
        illustration.art if illustration is not None else lr.project_mesh_line_art(sk, cam, *meshes)
    )
    dr, right, up, anchor = basis(sk, cam, art)
    projs = [
        lr._project_vertices(m.vertices, anchor, right, up, art.scale, art.anchor) for m in meshes
    ]
    size = 1536
    mult = 3
    skeleton = np.full((size, size, 3), 255, np.uint8)
    colors = [(80, 100, 205), (185, 125, 50)]
    chains = [
        [0, 1, 2, 3, 4],
        [0, 5, 6, 7, 8],
        [5, 9, 10, 11, 12],
        [9, 13, 14, 15, 16],
        [13, 17, 18, 19, 20],
        [17, 0],
    ]
    for side, c in zip(("left", "right"), colors, strict=False):
        pts = np.array(
            [[getattr(p, k) for k in "xyz"] for p in getattr(sk, side + "_hand").landmarks]
        )
        xy = np.rint(
            lr._project_vertices(pts, anchor, right, up, art.scale, art.anchor) * mult
        ).astype(int)
        for chain in chains:
            for a, b in zip(chain, chain[1:], strict=False):
                cv2.line(skeleton, tuple(xy[a]), tuple(xy[b]), c, 3, cv2.LINE_AA)
        for i, p in enumerate(xy):
            cv2.circle(skeleton, tuple(p), 5, c, -1, cv2.LINE_AA)
            cv2.putText(
                skeleton,
                str(i),
                tuple(p + np.array([5, -5])),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.4,
                c,
                1,
                cv2.LINE_AA,
            )
    cv2.imwrite(str(OUT / f"{name}-skeleton.png"), skeleton)
    shade = np.full((size, size, 3), 255, np.uint8)
    wire = shade.copy()
    faces = []
    light = -dr + 0.45 * right + 0.65 * up
    light /= np.linalg.norm(light)
    for n, (mesh, _proj) in enumerate(zip(meshes, projs, strict=False)):
        tri = mesh.vertices[mesh.faces]
        normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-12)
        depths = (tri @ dr).mean(axis=1)
        bright = 0.4 + 0.55 * np.abs(normals @ light)
        for i in range(len(tri)):
            faces.append((depths[i], n, i, bright[i]))
    for _z, n, i, brightness in sorted(faces, reverse=True):
        poly = np.rint(projs[n][meshes[n].faces[i]] * mult).astype(np.int32)
        color = tuple(int(x * brightness) for x in ((195, 202, 215) if n == 0 else (215, 202, 190)))
        cv2.fillConvexPoly(shade, poly, color, cv2.LINE_AA)
        cv2.fillConvexPoly(wire, poly, color)
        cv2.polylines(wire, [poly], True, (110, 110, 110), 1, cv2.LINE_AA)
    cv2.imwrite(str(OUT / f"{name}-shaded.png"), shade)
    cv2.imwrite(str(OUT / f"{name}-wire.png"), wire)
    opt = SvgRenderOptions(name, "BSL E", "Fixed-camera visual diagnostic", "both")
    for suffix, a in [("outline", replace(art, left_details=(), right_details=())), ("final", art)]:
        if illustration is None:
            svg = lr.render_bezier_line_art_svg(a, opt)
        else:
            from fingerspelling_asset_generator.illustration_fidelity import render_fidelity_svg

            svg = render_fidelity_svg(illustration, opt, textures=suffix == "final")
        (OUT / f"{name}-{suffix}.svg").write_text(svg, encoding="utf8")
        raster(svg, OUT / f"{name}-{suffix}.png")
    (OUT / f"{name}-diagnostics.json").write_text(
        json.dumps(art.diagnostics, indent=2), encoding="utf8"
    )
    # Identical crop, taken after SVG rasterization at identical 3x scale.
    panels = [
        cv2.imread(str(OUT / f"{name}-{k}.png"))[450:1200, 330:1200]
        for k in ["skeleton", "shaded", "outline", "final"]
    ]
    cv2.imwrite(
        str(OUT / f"{name}-diagnostic-board.png"),
        np.vstack([np.hstack(panels[:2]), np.hstack(panels[2:])]),
    )
    return art


if __name__ == "__main__":
    from fingerspelling_asset_generator.illustration_fidelity import prepare_fidelity_illustration

    sk, old, cam = data()
    diagnostics(sk, old, cam, "original")
    sample = prepare_fidelity_illustration(ASSET, sk, cam)
    diagnostics(sk, sample.meshes, cam, "sample", sample)
