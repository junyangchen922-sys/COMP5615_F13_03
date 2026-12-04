from scripts.demo_d01.common import read, write
from scripts.demo_d01.regression_cases import collect


def test_collect_deduplicates_photos_and_keeps_failed_two_hand_cases(tmp_path):
    for name, photo, right, prior in (
        ("a", b"photo-a", "detected", None),
        ("b", b"photo-a", "detected", None),
        ("c", b"photo-c", "fallback", None),
        ("d", b"photo-d", "detected", "old-pose"),
        ("e", b"photo-e", "detected", None),
    ):
        p = tmp_path / ("preview-" + name)
        write(p / "native-request.json", {"prior": prior})
        write(p / "targets/left_hand.json", {"data_status": "detected"})
        write(p / "targets/right_hand.json", {"data_status": right})
        write(p / "targets/body.json", {})
        write(p / "status.json", {"status": "failed"})
        (p / "photo.png").write_bytes(photo)
    manifest = tmp_path / "cases.json"
    collect(tmp_path, manifest)
    cases = read(manifest)["cases"]
    assert len(cases) == 2
    assert all(c["split"] == "development-regression" and not c["ground_truth_3d"] for c in cases)
