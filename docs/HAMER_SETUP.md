# Official HaMeR backend setup on Windows

The default project environment uses Python 3.11. HaMeR is optional and runs
in a separate Python 3.10 environment because its official dependency stack
includes older MANO/chumpy packages.

```text
image -> MediaPipe 2D/handedness/box -> official HaMeR 3D
      -> mediapipe_hand_21 -> shared JSON v2/validation/renderer/training
```

## Verified versions

- Python 3.10.20
- PyTorch 2.11.0+cu130
- torchvision 0.26.0+cu130
- MediaPipe 1.0.1
- NumPy 1.26.4
- HaMeR commit `3a01849f4148352e9260b69bf28b65d1671a4905`

The CUDA wheels above were verified on an NVIDIA RTX 5070. Select a PyTorch
build compatible with the local GPU and driver when using different hardware.

## Create the isolated environment

Run from the project root:

```powershell
$env:UV_NO_EDITABLE = "1"
uv python install 3.10.20
uv venv --python 3.10.20 .venv-hamer

uv pip install --python ./.venv-hamer/Scripts/python.exe .
uv pip install --python ./.venv-hamer/Scripts/python.exe `
  torch==2.11.0 torchvision==0.26.0 `
  --index-url https://download.pytorch.org/whl/cu130
```

## Install official HaMeR

Keep HaMeR and its multi-gigabyte assets outside this repository. Set the path
for the current shell rather than hard-coding a developer-specific drive.

```powershell
$ProjectPython = (Resolve-Path ./.venv-hamer/Scripts/python.exe).Path
$ThirdPartyRoot = [IO.Path]::GetFullPath((Join-Path (Get-Location) "../third_party"))
New-Item -ItemType Directory -Force -Path $ThirdPartyRoot | Out-Null
$HamerRoot = Join-Path $ThirdPartyRoot "hamer"
git clone --recursive https://github.com/geopavlakos/hamer.git $HamerRoot
git -C $HamerRoot checkout 3a01849f4148352e9260b69bf28b65d1671a4905

uv pip install --python ./.venv-hamer/Scripts/python.exe `
  gdown pyrender pytorch-lightning scikit-image smplx==0.1.28 `
  yacs timm einops pandas webdataset pip
uv pip install --python ./.venv-hamer/Scripts/python.exe `
  --no-build-isolation chumpy==0.70
uv pip install --python ./.venv-hamer/Scripts/python.exe `
  --no-deps $HamerRoot

Push-Location $HamerRoot
$env:PYOPENGL_PLATFORM = "win32"
& $ProjectPython -c `
  "from hamer.models import download_models; download_models()"
Pop-Location
```

The non-editable installs above are intentional: they remain reliable when the
project or HaMeR path contains non-ASCII characters on Windows.

The official `[all]` extra also installs detectron2, mmcv and ViTPose. They are
not needed by this hybrid adapter because MediaPipe supplies the hand boxes.
The minimal environment is not suitable for the unmodified official demo or
for HaMeR training.

## Licensed MANO asset

Register at the official MANO website, accept its licence, and download the
right-hand model. Place or link the file exactly here:

```text
<HaMeR root>/_DATA/data/mano/MANO_RIGHT.pkl
```

Do not download the file from a mirror, commit it, redistribute it, fabricate
it, or substitute a dummy file.

## Verify and run

```powershell
$env:HAMER_ROOT = $HamerRoot
$env:HAMER_CHECKPOINT = Join-Path $HamerRoot `
  "_DATA/hamer_ckpts/checkpoints/hamer.ckpt"
$env:HAMER_DEVICE = "cuda"
$env:MEDIAPIPE_MODEL = (Resolve-Path hand_landmarker.task).Path
$env:PYOPENGL_PLATFORM = "win32"

& ./.venv-hamer/Scripts/python.exe -m cv_experiment.env_check
& ./.venv-hamer/Scripts/python.exe -m unittest discover -s tests -v

& ./.venv-hamer/Scripts/python.exe -m cv_experiment test_image.jpg `
  --backend hamer `
  --model $env:MEDIAPIPE_MODEL `
  --hamer-root $env:HAMER_ROOT `
  --hamer-checkpoint $env:HAMER_CHECKPOINT `
  --device cuda `
  --output output/backend_comparison/hamer.json
```

HaMeR model-space values are labelled `model_unit` and
`equivalent_to_mediapipe_world: false`. Both backends use the same
wrist-relative, wrist-to-middle-MCP canonical normalization downstream.
