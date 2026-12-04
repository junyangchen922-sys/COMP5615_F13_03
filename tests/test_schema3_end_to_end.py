from pathlib import Path

from schema3_viewer.cli import run


def test_fixture_loads_and_headless_viewer_writes_png(tmp_path: Path) -> None:
    valid_asl_a = Path("schemas/schema3.0/fixtures/valid/ASL_A/body.json")
    output = tmp_path / "ASL_A.png"

    result = run(
        [
            "--no-gui",
            "--input",
            str(valid_asl_a),
            "--output",
            str(output),
        ]
    )

    assert result == 0
    assert output.is_file()
    assert output.stat().st_size > 0
