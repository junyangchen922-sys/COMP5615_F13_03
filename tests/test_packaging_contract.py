from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packaging" / "FingerspellingAssetGenerator.spec"


def test_pyinstaller_spec_has_entrypoint_resources_and_gui_mode():
    text = SPEC.read_text(encoding="utf-8")
    assert "fingerspelling_asset_generator/__main__.py" in text.replace("\\", "/")
    assert 'name="FingerspellingAssetGenerator"' in text
    assert "console=False" in text
    assert '"models"' in text
    assert "hand_landmarker.task" in text
    assert "pose_landmarker_full.task" in text
    assert '"schemas/schema3.0"' in text
    assert "THIRD_PARTY_NOTICES.txt" in text
    assert '"icuuc.dll", "icudt78.dll"' in text


def test_pyinstaller_spec_collects_runtime_dependency_families():
    text = SPEC.read_text(encoding="utf-8")
    for package in ("mediapipe", "pyvista", "vtkmodules", "PySide6", "pyvistaqt"):
        assert f'"{package}"' in text
    assert 'f"{qt_binding}.QtSvg"' in text
    assert 'f"{qt_binding}.QtSvgWidgets"' in text


def test_build_and_smoke_scripts_pin_known_artifact_names():
    build = (ROOT / "scripts" / "build_demo.ps1").read_text(encoding="utf-8")
    smoke = (ROOT / "scripts" / "smoke_demo.ps1").read_text(encoding="utf-8")
    assert "FingerspellingAssetGenerator.spec" in build
    assert "FingerspellingAssetGenerator-Windows-x64.zip" in build
    assert "FingerspellingAssetGenerator.exe" in smoke
    assert "FAG_STARTUP_PROBE" in smoke
