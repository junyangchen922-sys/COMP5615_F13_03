"""Offline post-clone setup check. No model downloads or cloud requests."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from .common import ROOT, config, setup_imports

setup_imports()


def main():
    try:
        # Native and UI runtimes intentionally have separate dependency stacks.
        from fingerspelling_asset_generator.resources import locate_resources

        from .mano_bridge import resources

        c = config()
        config_path = Path(os.environ.get("D01_CONFIG", ROOT / ".d01.local.json"))
        if not config_path.is_file():
            raise ValueError(
                "Create .d01.local.json from scripts/demo_d01/local-config.example.json"
            )
        for key in ("python", "native_python", "resource_root", "hamer_root", "mano_models"):
            if not c.get(key) or not Path(c[key]).is_absolute():
                raise ValueError("Configure an absolute local path for " + key)
        ui = locate_resources(Path(c["resource_root"]))
        r = resources()
        files = [
            ui.hand_model,
            ui.pose_model,
            Path(r["hamer_root"]) / "_DATA/hamer_ckpts/model_config.yaml",
            Path(r["hamer_root"]) / "_DATA/data/mano/MANO_RIGHT.pkl",
            Path(r["mano_models"]) / "MANO_RIGHT.pkl",
        ]
        hashes = {}
        for path in files:
            data = path.read_bytes()
            if not data or data.startswith(b"version https://git-lfs.github.com/spec/v1"):
                raise ValueError("Empty or LFS-pointer model: " + str(path))
            hashes[str(path)] = hashlib.sha256(data).hexdigest()
        mano = str(files[-1])
        if hashes[mano] != r["mano_sha256"]:
            raise ValueError("MANO_RIGHT.pkl differs from the validated configured hash")
        if hashes[str(files[-2])] != hashes[mano]:
            raise ValueError(
                "HaMeR and constrained editing reference different MANO_RIGHT.pkl files"
            )
        ui_probe = (
            "import PySide6,pyvista,pyvistaqt,vtk,numpy,scipy,PIL,cv2,mediapipe,requests; "
            "print('UI imports OK')"
        )
        native_probe = (
            "import sys; sys.path.insert(0,sys.argv[1]); "
            "import torch,torchvision,smplx,mediapipe,numpy,scipy,timm,yacs,einops; "
            "assert sys.argv[2]!='cuda' or torch.cuda.is_available(), 'CUDA unavailable'; "
            "print('Native imports OK; CUDA available:',torch.cuda.is_available())"
        )
        for executable, probe, args in (
            (c["python"], ui_probe, []),
            (r["native_python"], native_probe, [r["hamer_root"], r["device"]]),
        ):
            result = subprocess.run(
                [executable, "-B", "-c", probe, *args],
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode:
                raise RuntimeError(
                    "Runtime check failed for " + executable + "\n" + result.stderr[-3000:]
                )
            print(result.stdout.strip())
        output = Path(c["output_root"])
        if not output.is_absolute():
            raise ValueError("Configure an absolute output_root")
        print(
            json.dumps(
                {
                    "status": "passed",
                    "configuration": str(config_path),
                    "output_directory": str(output),
                    "asset_sha256": hashes,
                    "limits": "No inference, output-write test, Qt window or API request. "
                    "Passing does not validate pose quality or account quota.",
                },
                indent=2,
            )
        )
        return 0
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.TimeoutExpired) as exc:
        print("SETUP FAILED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
