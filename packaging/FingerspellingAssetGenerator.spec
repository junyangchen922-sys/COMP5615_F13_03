# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_submodules,
    copy_metadata,
)


repo_root = Path(SPEC).resolve().parent.parent
desktop_entrypoint = "fingerspelling-asset-generator/src/fingerspelling_asset_generator/__main__.py"
entrypoint = repo_root / Path(desktop_entrypoint)

datas = [
    (str(repo_root / "models" / "hand_landmarker.task"), "models"),
    (str(repo_root / "models" / "pose_landmarker_full.task"), "models"),
    (str(repo_root / "schemas" / "schema3.0"), "schemas/schema3.0"),
    (str(repo_root / "packaging" / "notices" / "THIRD_PARTY_NOTICES.txt"), "notices"),
]
hand_assets_root = repo_root / "hand-assets"
if any(hand_assets_root.glob("*/asset_manifest.json")):
    datas.append((str(hand_assets_root), "hand-assets"))
binaries = []
hiddenimports = []
datas += collect_data_files("rfc3987_syntax")

def is_runtime_submodule(name):
    blocked = (".benchmark", ".conftest", ".examples", ".test", ".tests", ".trame")
    return not any(part in name for part in blocked)


for package in ("mediapipe", "pyvista", "pyvistaqt"):
    package_datas, package_binaries, package_imports = collect_all(
        package, filter_submodules=is_runtime_submodule
    )
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_imports

# Built-in PyInstaller hooks collect the Qt and VTK binaries used by imports. These
# explicit module collections cover their dynamically loaded Python namespaces.
vtk_runtime = "vtkmodules"
hiddenimports += collect_submodules(f"{vtk_runtime}.qt")
qt_binding = "PySide6"
hiddenimports += collect_submodules(f"{qt_binding}.QtOpenGL")
hiddenimports += collect_submodules(f"{qt_binding}.QtOpenGLWidgets")
hiddenimports += collect_submodules(f"{qt_binding}.QtSvg")
hiddenimports += collect_submodules(f"{qt_binding}.QtSvgWidgets")

for distribution_name in (
    "cv-experiment",
    "fingerspelling-asset-generator",
    "mediapipe",
    "numpy",
    "opencv-python",
    "PySide6",
    "PySide6-Addons",
    "PySide6-Essentials",
    "pyvista",
    "pyvistaqt",
    "schema3-viewer",
    "shiboken6",
    "vtk",
    "jsonschema",
    "matplotlib",
    "scipy",
    "Pillow",
    "lark",
    "rfc3987-syntax",
):
    datas += copy_metadata(distribution_name)

a = Analysis(
    [str(entrypoint)],
    pathex=[
        str(repo_root / "src"),
        str(repo_root / "schema3.0viewer" / "src"),
        str(repo_root / "fingerspelling-asset-generator" / "src"),
    ],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["IPython", "jupyterlab", "matplotlib.tests", "pytest"],
    noarchive=False,
)
# The Codex host PATH contains Poppler's version-suffixed ICU 78 DLL. PyInstaller
# mistakes it for the unversioned Windows ICU ABI used by Qt and copies it into
# the bundle, where it masks the compatible Windows 11 system DLL.
incompatible_host_icu = {"icuuc.dll", "icudt78.dll"}
a.binaries = [entry for entry in a.binaries if entry[0].lower() not in incompatible_host_icu]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FingerspellingAssetGenerator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="FingerspellingAssetGenerator",
)
