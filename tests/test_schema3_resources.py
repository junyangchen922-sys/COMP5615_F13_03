import json
import sys
from types import SimpleNamespace

import pytest

from cv_experiment.schema3 import validator


def test_frozen_schema_lookup_uses_bundle_instead_of_cwd(tmp_path, monkeypatch):
    bundle = tmp_path / "应用 程序" / "_internal"
    expected = bundle / "schemas" / "schema3.0"
    expected.mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    assert validator._find_schema_root() == expected


def test_missing_frozen_schemas_do_not_fall_back_to_checkout(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    with pytest.raises(RuntimeError, match="schemas/schema3.0"):
        validator._find_schema_root()


def test_noneditable_install_finds_checkout_from_metadata_outside_cwd(tmp_path, monkeypatch):
    checkout = tmp_path / "源码 checkout"
    expected = checkout / "schemas" / "schema3.0"
    expected.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(validator, "__file__", str(tmp_path / "site-packages" / "validator.py"))
    metadata = SimpleNamespace(read_text=lambda name: json.dumps({"url": checkout.as_uri()}))
    monkeypatch.setattr(validator, "distribution", lambda name: metadata, raising=False)
    assert validator._find_schema_root() == expected.resolve()
