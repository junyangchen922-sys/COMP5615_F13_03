# GitHub checkout: current Demo environment setup

Run **Run-D01-Demo.cmd** for the current source Demo. Pulling the Git repository
does not install Python dependencies, copy model files, configure credentials,
or restore generated results. The old packaged EXE is not this Demo.

This guide describes the repository's current implementation, not a promise
that every machine, pose or GPU has been validated.

## What Git supplies, and what each machine must supply

| Item | From Git | Local preparation |
|---|---|---|
| Demo code, schemas, scripts and prompts | Yes | Checkout the intended branch; do not mix files from older Demo copies |
| Main Python environment | No | Python 3.11 environment with workspace and desktop/vector dependencies |
| Native HaMeR/MANO Python environment | No | Separate Python 3.10 environment; Torch, compatible GPU stack, MANO and HaMeR dependencies |
| MediaPipe models | Not guaranteed; treated as external assets | Actual Hand and Pose .task files, not placeholders |
| HaMeR checkout/configuration/checkpoint | No | Official checkout plus complete downloaded assets |
| Licensed MANO model | No | Obtain lawfully from the official provider; use the verified matching model |
| .d01.local.json | No; intentionally ignored | Create separately on every machine AND every independent worktree |
| DASHSCOPE_API_KEY | No | Set in the local process or Windows user environment; never put it in JSON or Git |
| Photos, generated PNG/SVG, complete poses and caches | No | Use authorized local inputs; back up separately if required |

MANO source/licence: https://mano.is.tue.mpg.de/
HaMeR source: https://github.com/geopavlakos/hamer
Follow [HaMeR setup](../HAMER_SETUP.md) for its pinned checkout and preparation.
Do not use unofficial model mirrors or upload restricted weights to GitHub.

## 1. Prepare the two Python environments

From the repository root, in CMD, follow the existing locked workspace setup:

```bat
set UV_NO_EDITABLE=1
uv sync --frozen --all-packages --all-groups
```

The main environment runs Qt, VTK/PyVista, MediaPipe, SciPy and local vectorization.
The recorded desktop versions are in
[requirements-tested.txt](../../scripts/demo_d01/requirements-tested.txt);
this file is an overlay, not a complete replacement for the workspace setup.
Build a separate native environment using the existing
[HaMeR environment instructions](../HAMER_SETUP.md). That document contains
PowerShell commands: use them in PowerShell, not verbatim in CMD.
It records Python 3.10, Torch/torchvision, smplx, chumpy and the official HaMeR
checkout; it also explains the Windows pickle compatibility dependencies.
The current Demo additionally imports SciPy for fitting. Verify with the checker
below. Choose a Torch/CUDA build compatible with the target GPU and driver.
Do not blindly copy another computer's virtual environment folder.

The old CLI guide describes a 21-point output adapter. The current Demo uses
the same external runtime/assets but preserves full MANO pose parameters.
Do not replace this Demo's native worker with that historical CLI pipeline.

## 2. Put real model files at the expected locations

```text
<resource_root>/
  models/hand_landmarker.task
  models/pose_landmarker_full.task
  schemas/schema3.0/body.schema.json
  schemas/schema3.0/hand.schema.json

<hamer_root>/
  hamer/...
  _DATA/hamer_ckpts/checkpoints/hamer.ckpt
  _DATA/hamer_ckpts/model_config.yaml
  _DATA/data/mano/MANO_RIGHT.pkl
  ...other assets required by the official HaMeR configuration

<mano_models>/
  MANO_RIGHT.pkl
```

Use the existing [source-deployment guide](../../README.md#deploy-from-source)
for MediaPipe acquisition. resource_root can be this checkout if its models
are present. A different root must contain BOTH models and schemas.

The current Demo uses the verified MANO v1.2 right-hand model and its established
left-hand mirror convention. It does not require MANO_LEFT.pkl in this path.
HaMeR's copy and the constrained editor's MANO_RIGHT.pkl must match.
The validated SHA-256 is:

```text
45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767
```

Do not change the expected hash merely to silence a mismatch: validate the asset
version and parameter conventions first. A Git LFS pointer or empty placeholder
does not count as an installed model. No weights are downloaded by the launcher.

## 3. Create .d01.local.json in this checkout

Copy the tracked template only when the local file does not already exist:

```bat
if not exist .d01.local.json copy scripts\demo_d01\local-config.example.json .d01.local.json
notepad .d01.local.json
```

Replace paths with this machine's ABSOLUTE paths. Forward slashes in JSON avoid
backslash escaping. A minimal configuration is:

```json
{
  "python": "D:/your-project/.venv/Scripts/python.exe",
  "resource_root": "D:/your-project",
  "output_root": "D:/your-local-results/demo",
  "native_python": "D:/your-native-env/Scripts/python.exe",
  "hamer_root": "D:/your-assets/hamer",
  "mano_models": "D:/your-assets/mano/models",
  "hamer_device": "cuda",
  "mano_sha256": "45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767",
  "historical_ah_runs": []
}
```

- python: the main UI interpreter, NOT the HaMeR interpreter.
- native_python: the interpreter with the native Torch/HaMeR/MANO dependencies.
- output_root: a writable local directory for jobs, logs, poses, caches and results.
- hamer_device: cuda for a compatible GPU environment; cpu requires a compatible
  installation and may be too slow for the existing worker timeout.
- demo_png and mano_pose in the larger example are OPTIONAL historical sample
  shortcuts. Remove them if you have no corresponding authorized local samples.
- historical_ah_runs may remain empty; historical experimental outputs are not
  required to process a new photo.

Do not store API keys, passwords or quota authorizations in this JSON.

Configuration selection: D01_CONFIG overrides the default root .d01.local.json.
The launcher selects UI Python from D01_PYTHON, then the JSON python field, then
the checkout's .venv. Avoid leftover environment overrides pointing at another
checkout. Model-related environment variables from the old CLI setup do NOT
replace the native_python/hamer_root/mano_models fields used by this Demo.

Restart the application after setup. Use Run-D01-Demo.cmd from THIS checkout.

## 4. Verify offline before a demonstration

```bat
.venv\Scripts\python.exe -B -m scripts.demo_d01.check_setup
```

If your main environment is external, use that Python executable instead.
The checker uses the configured paths, reads required small model/configuration
files, checks the MANO hash and paired copies, imports UI/native dependencies in
their respective interpreters and checks CUDA availability when requested.
It does not reveal API keys, download models, submit images, load the large
HaMeR checkpoint or prove that output_root is writable.

Then run Run-D01-Demo.cmd, select an authorized photo, build the skeleton, edit
as needed, and click Generate 3D Preview. Check the actual hand mesh.
Generate a local line preview before trying cloud generation.
A valid setup is not a guarantee that every pose can satisfy the fitting or
collision acceptance rules.

## 5. Optional AI generation configuration

No API key is needed for photo detection, local MANO preview, deterministic
line preview or conversion of an already saved PNG.

For cloud generation, run Configure-Qwen.cmd. Its hidden prompt stores
DASHSCOPE_API_KEY and the configured region in the Windows USER environment.
Alternatively use Windows Environment Variables settings. Do not paste the key
into commands, documentation, screenshots, issue reports, commits or chat.
Restart the application after changing environment settings.

This Demo's request configuration is scripts/g01b/config.json: currently
Singapore, qwen-image-2.0-pro-2026-06-22. UI requests override the historical
config's size to the selected size, with 2048*2048 as the Demo default.
Use a key for the matching account/region. API key presence does not prove
remaining free quota or effective account-side Free Quota Only protection.
Check these in the provider console before explicitly consenting in the UI.
Setup/check commands do not send a generation request or verify billing.

The first-generation AI flow uploads the current photo, shaded PNG and structural PNG, generates
a PNG, then runs local vectorization. It does not ask the model to emit SVG path
code. Respect the input photo's permission and licence.
For refinement of an existing AI PNG, the prior PNG is primary and the original
photo is optional; there is no new 3D reconstruction. See the
[current Demo workflow](DEMO_V1_1.md) for short guided prompts and full-prompt editing.

## Troubleshooting and backup boundaries

| Symptom | Check |
|---|---|
| Skeleton works, MANO immediately fails: Configure local native_python | Local JSON missing, wrong worktree, wrong D01_CONFIG, or absent native runtime |
| Configure local hamer_root / mano_models | Missing local path, not a missing API key |
| Required local model file missing | Exact checkpoint/MANO/MediaPipe filename and full file contents |
| MANO hash mismatch | Wrong model version; do not bypass the hash |
| Local HaMeR/MANO worker failed | The job's native.log and native-failure.json; check dependencies, GPU and checkpoint |
| Adjustment rejected after inference | Review fitting/collision diagnostics; environment configuration alone cannot fix geometry |
| PNG saved but SVG failed | Preserve PNG; inspect the local trace result and retry local conversion, not AI generation |
| Works in another worktree | Each checkout needs its own local JSON; compare selected interpreters and asset roots |

For a failed preview, inspect <output_root>/preview-*/status.json,
local-error.txt and native.log when present. Keep previous failures intact.

Check git status before committing. .d01.local.json, output/, environments and
model files must remain local; never use git add . for setup. Templates and this
guide can be committed. Git synchronization is not a backup of generated images,
full poses, restricted assets or caches. Store permitted backups separately.

## Local verification record (2026-09-13)

The previously failed photo was replayed in a new local preview directory after
configuration was supplied. The real HaMeR/MANO worker completed in 65.84 seconds,
producing meshes and full pose state. No cloud request was made. Maximum target
errors remained 13.89/14.27 mm with surface intersections; geometry_accepted=false
is retained. This verifies the configuration repair, not natural hand-shape
acceptance. Original failures and replay outputs remain local, outside Git.
