"""Read saved/interpolated geometry without starting detection, fitting or AI."""

import bisect
import math
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from ..common import read, sha
from ..skeleton_view import DemoSkeletonView
from ..view_camera import front_camera
from .config import load_package, local_file
from .key_revisions import key_data, targets


def interpolate_targets(first, second, weight):
    from cv_experiment.schema3 import DataStatus, Vec3

    def point(a, b):
        return Vec3(*(getattr(a, axis) * (1 - weight) + getattr(b, axis) * weight
                      for axis in ("x", "y", "z")))

    body = replace(first.body, data_status=DataStatus.DEFAULT, **{
        field.name: point(getattr(first.body, field.name), getattr(second.body, field.name))
        for field in fields(first.body) if field.name != "data_status"
    })
    return replace(first, body=body, **{
        side: replace(getattr(first, side), data_status=DataStatus.DEFAULT, landmarks=tuple(
            point(a, b) for a, b in zip(getattr(first, side).landmarks,
                                      getattr(second, side).landmarks, strict=True)
        )) for side in ("left_hand", "right_hand")
    })


def load_model_preview(selection):
    if not selection.get("package"):
        raise ValueError("No saved model package is linked to this static asset")
    package = Path(selection["package"])
    data = load_package(package)
    motion = read(local_file(package, "motion.json"))
    if motion["model_sha256"] != data["models"]["mano_sha256"]:
        raise ValueError("Saved MANO model identity changed")
    time_s = selection["source"]["source_time_s"]
    if not math.isfinite(time_s):
        raise ValueError("Invalid source timestamp")
    keys = data["keys"]
    times = [key["source_time_s"] for key in keys]
    exact = next((key for key in keys if abs(key["source_time_s"] - time_s) < 1e-7), None)

    def skeleton(key):
        name = key["directory"] + "/native-state.json"
        state = read(local_file(package, name)) if name in data["files"] else {}
        return targets(package, key, state)

    can_edit, photo = False, None
    if exact:
        pose, origin = skeleton(exact)
        photo = local_file(package, exact["directory"] + "/photo.png")
        try:
            key_data(package, exact["frame"])
            can_edit = True
        except (OSError, ValueError, KeyError, TypeError):
            pass
        kind = "original"
        description = "Saved original key; no new detection or fit. Skeleton: " + origin + ". "
        description += ("Complete editing parameters available. " if can_edit else
                        "Read-only: complete editing parameters are unavailable. ")
    else:
        left = max(0, bisect.bisect_right(times, time_s) - 1)
        right = min(left + 1, len(keys) - 1)
        weight = 0.0 if left == right else min(1.0, max(
            0.0, (time_s - times[left]) / (times[right] - times[left])
        ))
        first, first_origin = skeleton(keys[left])
        second, second_origin = skeleton(keys[right])
        pose = interpolate_targets(first, second, weight)
        origin = first_origin + "; " + second_origin
        kind = "interpolated"
        description = (
            f"Read-only at {time_s:.3f}s. Skeleton targets interpolated between "
            f"{times[left]:.3f}s and {times[right]:.3f}s; not re-detected. "
            "Saved interpolated MANO mesh; not refitted. "
            "RIFE/SVG appearance is computed separately and may differ from the 3D pose. "
        )
    if "fallback" in origin.lower() or str(pose.body.data_status) == "default":
        description += "Body contains fallback estimates. "
    description += "Geometry/contact review remains required. 0 AI requests."
    # Never present a nearby mesh as the mesh for this timestamp.
    frame = next((f for f in motion["frames"] if abs(f["time_s"] - time_s) < 1e-7), None)
    original_mesh = exact["directory"] + "/meshes.npz" if exact else None
    if original_mesh and original_mesh in data["files"]:
        mesh = local_file(package, original_mesh)
    elif frame:
        mesh = local_file(package, frame["file"])
        if sha(mesh) != frame["sha256"]:
            raise ValueError("Saved MANO mesh changed")
    else:
        raise ValueError("No saved MANO mesh at this exact timestamp")
    return {"kind": kind, "can_edit": can_edit, "mesh": mesh, "skeleton": pose,
            "description": description, "time_s": time_s, "photo": photo,
            "frame": exact["frame"] if exact else None, "package": package}


def source_photo(selection, info, library, cache):
    """Show source pixels, never an AI drawing or a neighbouring keyframe."""
    if info and info["photo"]:
        return info["photo"], f"Original key photo · {info['time_s']:.3f}s"
    if not selection.get("package"):
        raise ValueError("No source video is linked to this static asset")
    data = load_package(selection["package"])
    digest = data["source_video_sha256"]
    source = library.data.get("source_videos", {}).get(digest) if library else None
    if not source and data.get("source_session"):
        source = read(Path(data["source_session"]) / "session.json")["video"]["path"]
    if not source or not Path(source).is_file():
        raise ValueError("Reopen the matching original video to restore its source preview")
    if sha(source) != digest:
        raise ValueError("Original source video changed")
    from .video import extract_frame, import_video

    session = Path(cache) / digest
    if not (session / "session.json").is_file():
        session.parent.mkdir(parents=True, exist_ok=True)
        import_video(source, session, "static")
    frame = extract_frame(session, selection["source"]["source_time_s"])
    return Path(frame["path"]), f"Original video frame · {frame['time_s']:.3f}s"


class StaticModelPreview(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        from pyvistaqt import QtInteractor

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.kind = QLabel()
        row.addWidget(self.kind, 1)
        reset = QPushButton("Reset view")
        reset.clicked.connect(self.reset_camera)
        row.addWidget(reset)
        layout.addLayout(row)
        self.tabs = QTabBar()
        self.tabs.setExpanding(True)
        self.tabs.setMinimumHeight(48)
        self.tabs.addTab("3D Skeleton")
        self.tabs.addTab("MANO Hand Model")
        self.tabs.setStyleSheet("""
            QTabBar::tab {font-size:16px; font-weight:600; padding:12px 18px;
                background:#e5ebf3; border:1px solid #c5d2e2; margin-right:4px;}
            QTabBar::tab:selected {background:#285d8f; color:white;}
        """)
        layout.addWidget(self.tabs)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.skeleton = DemoSkeletonView()
        self.stack.addWidget(self.skeleton)
        self.mano = QtInteractor(self.stack)
        self.mano.setAccessibleName("Read-only MANO model preview")
        self.mano.set_background("#eef0f2")
        self.stack.addWidget(self.mano)
        self.tabs.currentChanged.connect(self.stack.setCurrentIndex)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.home = None

    def load(self, info):
        import pyvista as pv

        polys = []
        with np.load(info["mesh"], allow_pickle=False) as arrays:
            count = sum(key.startswith("vertices_") for key in arrays.files)
            for i in range(count):
                vertices, faces = arrays[f"vertices_{i}"], arrays[f"faces_{i}"]
                if (vertices.ndim != 2 or vertices.shape[1] != 3 or not len(vertices)
                        or not np.isfinite(vertices).all() or faces.ndim != 2
                        or faces.shape[1] != 3 or not len(faces) or faces.dtype.kind not in "iu"
                        or faces.min() < 0 or faces.max() >= len(vertices)):
                    raise ValueError("Invalid saved MANO mesh")
                polys.append(pv.PolyData(
                    vertices, np.column_stack([np.full(len(faces), 3), faces]).ravel()
                ))
        if not polys:
            raise ValueError("Saved MANO mesh is empty")
        self.skeleton.set_edit_mode(False)
        self.skeleton.show_skeleton(info["skeleton"])
        self.mano.clear()
        self.mano.enable_lightkit()
        for poly in polys:
            self.mano.add_mesh(poly, color="#c5b8a3", smooth_shading=True, render=False)
        points = np.concatenate([poly.points for poly in polys])
        self.home = front_camera(points)
        self.mano.enable_parallel_projection()
        self.reset_mano()
        original = info["kind"] == "original"
        self.kind.setText(
            (("Original key · saved source" if info["can_edit"] else "Original key · read-only")
             if original else "Interpolated frame · read-only")
            + f" · {info['time_s']:.3f}s"
        )
        self.kind.setStyleSheet(
            "font-weight:600; padding:7px; background:"
            + ("#e8f0f8" if original else "#fff2d7")
        )
        self.tabs.setTabText(0, "Saved 3D Skeleton" if original else "Interpolated 3D Skeleton")
        self.tabs.setTabText(1, "Saved MANO" if original else "Interpolated MANO")
        self.note.setText(info["description"] + " Skeleton: sliders rotate; drag pans. "
                          "MANO: drag rotates; scroll zooms. Editing requires the separate editor.")

    def reset_mano(self):
        if self.home:
            self.mano.camera.position = self.home["position"]
            self.mano.camera.focal_point = self.home["focal_point"]
            self.mano.camera.up = self.home["view_up"]
            self.mano.camera.parallel_scale = self.home["parallel_scale"]
            self.mano.reset_camera_clipping_range()
            self.mano.render()

    def reset_camera(self):
        if self.tabs.currentIndex() == 0:
            self.skeleton.reset_camera()
        else:
            self.reset_mano()

    def close_renderers(self):
        self.skeleton.interactor.close()
        self.mano.close()
