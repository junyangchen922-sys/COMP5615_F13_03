# Fingerspelling Asset Generator v2.0

> **Portfolio copy:** This is a snapshot of a team University of Sydney project. The original Git history is not included in this ZIP-based copy; its single import commit and GitHub contributor count do not represent the team's contributions. Historical reports, meeting notes, sample images, and the Windows installer bundle were omitted from this public source copy. Some historical packaging instructions below refer to those omitted files.

v2.0 provides a Linux-tested desktop workspace for video and photo inputs,
editable MediaPipe skeletons and MANO hand models, AI-assisted illustration,
and static or animated asset export. See the [v2.0 release notes](docs/releases/v2.0.md)
for the current workflow, verification and delivery limitations.

The Dynamic video panel opens by default. Use Video input / 3D models to choose
a video, Video keyframes to inspect its results, and Static image to upload a
photo or reuse an animation frame. Generate AI illustrations only after reviewing
the additional usage confirmation. Existing images, models and saved video versions
are reused where compatible.

Start on Linux with `python -m scripts.demo_d01` after configuring the local
runtime and licensed models. See [Linux deployment](docs/demo/VIDEO_ASSETS_MANO_LINUX.md).
API credentials and external model weights are not included in this source release.

The following guide retains details of the earlier photo workflow where applicable.

## Photo workflow background

Demo v1.1 provides an integrated desktop workflow from a photograph to an editable
MediaPipe 3D skeleton, a MANO hand preview, and exportable SVG and PNG illustrations.
It combines **Fingerspelling Photo Editor** for input and joint editing with
**Hand Illustration Studio** for viewing, line drawing, AI illustration and export.

**Start the current source Demo with `Run-D01-Demo.cmd`.** A fresh Git checkout
also needs the local environments, models and configuration described below.
The v1.1 name describes this source workflow; it does not imply that every branch
contains it or that a new v1.1 installer/EXE has been built.

The source now also includes **Tools → Video input — static / dynamic assets**:
video frame selection through the existing skeleton/MANO editor, then JPEG/static
SVG or animated SVG/MP4 export. See the [video workflow and Linux validation limits](docs/demo/VIDEO_ASSETS_MANO_LINUX.md).

## Contents

- [Pipeline and implemented features](#pipeline-and-implemented-features)
- [How to use the Demo](#how-to-use-the-demo)
- [Saving SVG, PNG, JSON and editing sessions](#saving-svg-png-json-and-editing-sessions)
- [Deploy from source](#deploy-from-source)
- [Configure AI illustration](#configure-ai-illustration)
- [Offline use and troubleshooting](#offline-use-and-troubleshooting)
- [Developer command-line tools](#end-to-end-command-line-quick-start)
- [Verification](#verification-and-optional-environment-skips)
- [Documentation index](docs/README.md)

## Pipeline and implemented features

```mermaid
flowchart TD
    Photo["Input photograph"] --> MP["MediaPipe hand and body detection"]
    MP --> Targets["3D skeleton: inspect and edit joint targets"]
    Photo --> Hamer["HaMeR: complete MANO pose initialization"]
    Hamer --> Mano["MANO constrained fitting and full-pose preview"]
    Targets --> Mano
    Mano --> View["Choose the output view"]
    View --> Local["Local contours and visible structure"]
    Local --> Direct["Direct vector SVG"]
    View --> References["Frozen shaded and structure references"]
    Photo --> AI["Explicit Qwen image generation"]
    References --> AI
    AI --> PNG["Original PNG: default 2048 x 2048"]
    PNG --> Trace["Local smoothing and vectorization"]
    Trace --> SVG["Vector SVG"]
    PNG --> Refine["Optional refinement with short user instructions"]
    Refine --> AI
```

The two output routes serve different purposes:

| Stage | Current implementation |
| --- | --- |
| Photo input | Choose a local file or drop one image into the photo area. Enter the sign language and symbol yourself. |
| Skeleton | MediaPipe supplies hand observations and body landmarks. Inspect the displayed detection/fallback status, then edit joints and layout. |
| Hand model | HaMeR supplies a complete MANO initialization. The constrained editing path uses the skeleton targets with a fixed standard hand shape (`betas=0`), preserving complete pose parameters for subsequent edits. |
| Local line drawing | The current MANO geometry and selected camera produce deterministic contours and visible structure as SVG. This is a structure preview, not automatically a finished illustration. |
| AI illustration | The photo, current shaded hand reference and structure reference are sent to the configured Qwen image model. It returns a PNG; local vectorization then creates SVG paths. The image model does **not** directly output SVG code. |
| Refinement | Use a saved AI PNG as the next request's main reference, add short instructions and optionally the original photo. Preview or edit the complete prompt before submitting. No skeleton detection or MANO fitting is required for this step. |
| Results | View SVG or original PNG, compare AI versions, export results, and save/reopen complete hand editing sessions. |

The MediaPipe points are observation/edit targets, not a command to stretch each
bone to any length. HaMeR's complete pose is not compressed to 21 points and then
used as the sole pose representation. Updating an existing hand preview continues
from its saved full pose where compatible.

This is a working Demo pipeline with reviewable failure states, not a guarantee
of anatomically correct output for every photo. Occlusion, difficult folds,
intersections, uncertain depth and missing generated lines still need inspection.
The app does not automatically classify the letter or guarantee correct two-hand
contact. SVGs use real vector paths and `currentColor`; result metadata retains
`publication_ready=false`.

## How to use the Demo

### 1. Import a photo and detect the skeleton

1. Start `Run-D01-Demo.cmd` after completing configuration below.
2. Click **Choose Image**, or drag one local JPG/JPEG, PNG, BMP or WebP into the
   photo input area.
3. Fill **Sign Language** (for example, `BSL`) and **Symbol** (for example, `B`).
   Both fields start empty; these are user-supplied labels.
4. Click **Detect 3D Skeleton**. Check the body and hand status: `default` means
   fallback data was used for that component, not a successful detection.

The Studio does not open automatically after detection. You can inspect and edit
the skeleton first.

### 2. Edit the skeleton, then generate the MANO preview

- Use the horizontal and vertical rotation sliders to inspect the skeleton.
  In **Browse**, dragging pans and the wheel zooms.
- Switch to **Edit joints** to drag a joint or change its coordinates. Right-drag
  pans the view; Escape cancels a joint drag. Use undo/reset controls as needed.
- Click **Generate 3D Preview** to open Hand Illustration Studio and build the
  hand model from the current input and edits. Wait for the loading indicator.

The same button becomes **Update 3D Preview** after target edits, or
**View 3D Preview** when the preview is already current. Reopening a current
preview does not start another fit. Fitting runs in the background and can take
substantially longer than MediaPipe detection; it is not a live solve on every
mouse movement.

The source skeleton stays unchanged when fitting completes; fitting affects the
hand preview. Because the standard hand shape can only approximate some targets,
the preview reports the remaining offset. Inspect it before continuing and return
to the skeleton editor for further edits. An unsuccessful adjustment retains the
previous usable preview with a failure message rather than presenting it as a
successful new fit.

### 3. Choose a view and preview local SVG

In Studio, use **Rotate model** and **Tilt** to change the viewing angle, drag to
pan, scroll to zoom, or select **Reset view**. Camera changes do not change bone
lengths or joint targets.

Click **Preview line drawing**. It captures the current view at the time of the
click and produces a local SVG; a separate **Use Current View** step is not needed.
Changing the pose or view afterward makes earlier outputs stale until regenerated.
The square output canvas can have different framing from the rectangular viewport.

Select **SVG** to inspect the result. Resize the window without stretching the
image, and use the light/dark background control to check its appearance. Preview
colour changes do not overwrite the original result.

### 4. Generate an AI illustration and export it

1. Choose the image size. The Demo defaults to **2048 × 2048**.
2. Click **Generate AI illustration**. Review the references and prompt, and add
   any short instruction for this request. Confirm the upload only after checking
   the account's allowance and free-only protection.
3. The first-generation request uses the **photo**, **current shaded reference**
   and **current structure reference**, in that order. The result is downloaded
   and kept locally as the original PNG.
4. Local vectorization attempts to turn that PNG into SVG. Select **SVG** or
   **Original PNG**, then **Export current result** and choose a destination.

AI generation is an explicit cloud action; importing, editing, rotating or opening
a saved result does not submit a request. Both reference generation and line
preview use the current view when clicked. Background results retain their input
version; an older task is not silently presented as the current edited result.

If the PNG succeeds but SVG conversion fails, keep the PNG and use **Convert
current PNG to SVG**. This retries only local conversion. It does not generate
another image, and a repeated structure failure may still require inspection.
For another saved image, use **Tools → Convert PNG file to SVG...**.

### 5. Refine an existing AI result

Select the AI result to revise, then click **Refine AI illustration**. Choose the
affected hand/part and intended change, and add a short phrase such as
“Keep the upper thumb edge visible near the palm.” The app assembles the full
instruction; **Preview full prompt** and **Edit full prompt** remain available.

The selected previous PNG is the main reference. Including the original photo
is optional and is shown in the upload review. Refinement makes a **new explicit
AI request** and saves a new version; it does not overwrite the original or rerun
the 3D pipeline. Use **Compare versions** to inspect before/after results without
another API call. Keep the original PNG and its job metadata: a standalone SVG
does not contain everything needed for this workflow.

## Saving SVG, PNG, JSON and editing sessions

| What you need | Action | Saved content and location |
| --- | --- | --- |
| Final vector illustration | Select **SVG**, then **Export current result** | Choose a file location. Saves the SVG and a neighbouring `.svg.manifest.json` provenance file. |
| Original generated image | Select **Original PNG**, then **Export current result** | Choose a file location. Saves the PNG and a neighbouring `.png.manifest.json`. |
| Edited skeleton data | Photo Editor: **Advanced → Save point targets (JSON)...** | Automatically creates a new sibling `_reviewed_<timestamp>` sample folder beside the source sample. Saves `body.json`, `left_hand.json` and `right_hand.json`; no destination chooser opens. The displayed saved path / **File → Open output folder** locates it. |
| Continue MANO editing later | Studio: **File → Save editing session...** | Choose a parent directory. A new `hand-session-*` folder holds complete MANO state, meshes, the matching photo, camera/settings and job/solver metadata. |
| Resume a session | Import/detect the matching photo, then Studio: **File → Open editing session...** | Select the saved `session.json`. Matching assets and the native runtime are still required; the saved state is validated before resuming. |
| Inspect an exported image | Studio: **File → Open result...**, or Photo Editor: **File → Open illustration result...** | Opens an SVG or PNG for viewing. It does not restore the 3D editing session. |

Point-target JSON is not a full MANO pose or an illustration. An editing session
is not a complete backup of every AI revision. Retain the associated output/job
directories if you need request history, earlier PNGs or refinement provenance.

With the example configuration below, detection samples are under
`<output_root>/observations/`; preview, reference, AI and vectorization jobs have
separate directories under `<output_root>`. Without an `output_root` override,
the application uses the current user's
`Documents/FingerspellingAssetGenerator/d01` directory.

## Deploy from source

The following setup commands use **Windows Command Prompt (CMD)**. Run them from
your checkout unless a different working directory is shown. The older developer
examples further down are explicitly labelled PowerShell.

### 1. Prepare the main application environment

Clone the project using the repository's GitHub **Code** URL and check out the
branch/commit containing Demo v1.1. Do not assume an older `main` or packaged EXE
contains the same features. Install Git and [uv](https://docs.astral.sh/uv/), then:

```bat
set UV_NO_EDITABLE=1
uv sync --frozen --all-packages --all-groups
```

The workspace pins Python **3.11.15** for the main environment. Keep
`UV_NO_EDITABLE=1` for `uv sync`/`uv run` on Windows, especially with non-ASCII
paths. The main environment supplies the Qt/PyVista/VTK interface, MediaPipe and
local rendering/vectorization. The [tested D01 overlay](scripts/demo_d01/requirements-tested.txt)
records additional validated versions; it is not a replacement for the complete
workspace installation.

### 2. Prepare the separate HaMeR/MANO environment

The native hand worker uses **Python 3.10** with its own PyTorch, HaMeR, SMPL-X,
chumpy, NumPy and SciPy dependencies. Do not point `native_python` at an otherwise
unprepared UI environment or copy another machine's virtual environment.

The existing verified Windows setup uses Python **3.10.20**, HaMeR commit
`3a01849f4148352e9260b69bf28b65d1671a4905`, SMPL-X **0.1.28**, chumpy **0.70**,
and NumPy **1.26.4**. Prepare the environment:

```bat
uv python install 3.10.20
uv venv --python 3.10.20 .venv-hamer
uv pip install --python .venv-hamer/Scripts/python.exe .
```

Install PyTorch/torchvision compatible with your GPU and driver. The documented
RTX 5070 setup used `torch==2.11.0` and `torchvision==0.26.0` from the CUDA 13.0
wheel index; this is a hardware-specific tested combination, not a universal
GPU requirement. Follow the [HaMeR setup guide](docs/HAMER_SETUP.md) for its
installation command if that combination matches your machine.

Choose an external asset location, then install the pinned official HaMeR source
and its remaining runtime dependencies (replace the example path):

```bat
set HAMER_ASSET_ROOT=D:/your-assets/hamer
git clone --recursive https://github.com/geopavlakos/hamer.git "%HAMER_ASSET_ROOT%"
git -C "%HAMER_ASSET_ROOT%" checkout 3a01849f4148352e9260b69bf28b65d1671a4905
uv pip install --python .venv-hamer/Scripts/python.exe gdown pyrender pytorch-lightning scikit-image smplx==0.1.28 yacs timm einops pandas webdataset pip scipy numpy==1.26.4
uv pip install --python .venv-hamer/Scripts/python.exe --no-build-isolation chumpy==0.70
uv pip install --python .venv-hamer/Scripts/python.exe --no-deps "%HAMER_ASSET_ROOT%"
```

For an existing HaMeR checkout, first inspect its version and local modifications;
do not overwrite it to follow the example. Use the official model download
procedure in [HAMER_SETUP.md](docs/HAMER_SETUP.md) to obtain its large checkpoint
and companion configuration files. This is a separate download, not part of
launching the Demo. The guide's historical CLI adapter emits 21-point data;
the current Demo instead calls its full-pose native worker.

### 3. Obtain the local model assets

Git does not supply all of these files. Obtain the MediaPipe Hand Landmarker and
Pose Landmarker Full task files from their official distribution. Obtain MANO
through its official registration/licence process, and HaMeR assets through the
official project procedure. Keep the source/licence records with your local assets.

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
  ...other files supplied by the official HaMeR asset package

<mano_models>/
  MANO_RIGHT.pkl
```

The schemas are already in this repository. Setting `resource_root` to the
checkout is convenient once the two `.task` files are placed in its `models/`
directory. An external resource root must also provide the schemas.

The current validated MANO v1.2 right-hand asset has SHA-256:

```text
45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767
```

HaMeR's and the constrained editor's `MANO_RIGHT.pkl` must match. This implementation
uses the verified right-hand/mirror convention for both hands; a separate
`MANO_LEFT.pkl` is not required by this path. Do not change the expected hash just
to bypass an incompatible asset. A placeholder or Git LFS pointer is not a model.

### 4. Create the local configuration

Create `.d01.local.json` in the checkout root without replacing an existing file:

```bat
if not exist .d01.local.json copy scripts\demo_d01\local-config.example.json .d01.local.json
notepad .d01.local.json
```

Use absolute paths valid on **your** machine. A minimal configuration is:

```json
{
  "python": "D:/your-project/.venv/Scripts/python.exe",
  "resource_root": "D:/your-project",
  "output_root": "D:/your-local-results/demo-v1.1",
  "native_python": "D:/your-project/.venv-hamer/Scripts/python.exe",
  "hamer_root": "D:/your-assets/hamer",
  "mano_models": "D:/your-assets/mano/models",
  "hamer_device": "cuda",
  "mano_sha256": "45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767",
  "historical_ah_runs": []
}
```

| Setting | Purpose |
| --- | --- |
| `python` | Main Python 3.11 environment for the interface and local rendering. |
| `resource_root` | Directory containing the MediaPipe models and Schema 3.0 files. |
| `output_root` | Writable local destination for observations, jobs, results and caches. |
| `native_python` | Separate Python 3.10 environment for HaMeR/MANO inference and fitting. |
| `hamer_root` | Official HaMeR source checkout with checkpoint/configuration assets. |
| `mano_models` | Directory containing the compatible licensed MANO model. |
| `hamer_device` | `cuda` for a compatible GPU; `cpu` requires a compatible runtime and can be much slower or exceed job timeouts. |
| `historical_ah_runs` | Optional compatible local prediction caches; `[]` is sufficient for a new machine. |

Remove the template's optional `demo_png` and `mano_pose` entries if you do not
have those local examples. They are not needed for normal photo import.
Never place API keys or quota claims in this file.

Each checkout/worktree needs its own valid configuration. `D01_CONFIG` can select
a different config file. The launcher's UI interpreter precedence is
`D01_PYTHON` → config `python` → the checkout's `.venv`. Restart after changing
configuration or persistent environment variables.

### 5. Check configuration and start the Demo

```bat
.venv\Scripts\python.exe -B -m scripts.demo_d01.check_setup
Run-D01-Demo.cmd
```

The setup check verifies configured paths, relevant imports in both environments,
model/config readability, the MANO hash agreement and CUDA availability when
selected. It does not call AI, download models or run a full HaMeR inference, and
does not establish that every photo can be fitted. Follow it with one local
photo → skeleton → hand preview → line drawing → export check.

For detailed setup diagnostics, see
[Local environment setup](docs/demo/LOCAL_ENVIRONMENT_SETUP.md).

## Configure AI illustration

Local detection, editing, line preview and PNG conversion do not need an API key.
AI generation and refinement require the configured provider account.

1. Run `Configure-Qwen.cmd`. Its hidden prompt stores `DASHSCOPE_API_KEY` and the
   provider region in the current Windows user's environment. Do not paste a key
   into source, JSON, logs, screenshots or Git.
2. Restart the Demo so it receives the updated environment.
3. Review the configured provider/model and confirm your account's remaining
   quota, expiry and **Free Quota Only / stop when free quota is exhausted**
   protection in the provider console before use.
4. Click the generation/refinement action and review the upload and prompt for
   that request. A key being present is not proof of free entitlement.

The existing client configuration is [scripts/g01b/config.json](scripts/g01b/config.json).
The recorded model is `qwen-image-2.0-pro-2026-06-22` in **Singapore**, using
`dashscope-intl.aliyuncs.com`. Use a key valid for that region; do not mix Beijing
and international endpoints. This records the implementation's configuration,
not a live guarantee of account/model availability or remaining free images.

The Demo's selected size overrides the historical request default; current
generation defaults to `2048*2048`. That is the requested PNG output size, not a
promise that vectorization retains every native 2048 detail. The deployed smooth
tracing path still normalizes its working bitmap and may retain conservative
polygon boundaries when necessary to preserve structure. SVG remains scalable
vector geometry, but scaling cannot recover information lost from the PNG/trace.

Generation uses the photo and two rendered references; refinement uses the
selected prior PNG and, if chosen, the photo. Upload only material you are allowed
to send. There is no automatic paid fallback or automatic repeat generation after
a timeout. **Stop waiting** stops local waiting; it does not cancel an already
submitted server request or guarantee that no quota is consumed. Use
**Tools → Check last AI request / resume download** before submitting again.

## Offline use and troubleshooting

Once dependencies and models are installed, you can demonstrate photo import,
skeleton editing, MANO preview, camera controls, local SVG preview, saved-PNG
conversion and export without calling the image API. MANO still requires its
local native environment and assets; opening an exported image alone does not.

| Symptom | What to check |
| --- | --- |
| Demo will not start / resources unavailable | `.d01.local.json`, the selected UI interpreter, both MediaPipe models and schemas. Run the offline setup check. |
| Skeleton contains `default` components | The detector used fallback data. Inspect the photo and skeleton; do not treat fallback as measured body/hand geometry. |
| MANO generation fails | Check `native_python`, HaMeR checkpoint/config, MANO hash agreement and GPU/runtime compatibility. Read the job's `native.log`, `native-failure.json` if present, and `status.json`. |
| MANO is slow or an adjustment is rejected | Native model loading, fitting and geometry checks are slower than detection. A rejected pose is a fit/geometry result, not necessarily an installation error. Inspect the stated reason instead of repeatedly submitting the same edit. |
| PNG exists but SVG is unavailable | Export/retain the PNG; try **Convert current PNG to SVG** locally. Structure checks can reject ambiguous or damaged traces. No new AI request is needed to retry conversion. |
| AI authentication/quota/network failure | Check the configured region and account in the provider console. Retain the request record and use status/download recovery before making a new request. |
| Output no longer matches the view | It belongs to previous settings. Update the hand preview if needed, then click line preview or explicitly submit a new AI generation. |
| Saved session cannot reopen | Import/detect the matching photo, keep the complete session folder, and verify compatible assets/runtime. A PNG/SVG or point-target JSON is not a full session. |

Per-job diagnostics live under `<output_root>`, including `preview-*/native.log`,
`status.json` and `local-error.txt` where produced. These may contain local paths,
input references and pose information; inspect them locally before sharing.

Model weights, licensed assets, source photos, complete prediction/mesh data,
credentials, environments and local output folders are not included simply by
cloning Git. Code commits and file hashes are not backups of those assets. Keep
permitted outputs/session folders in an approved backup location, and do not add
the whole `output/` directory or restricted model files to Git.

## Windows desktop Demo

`Run-D01-Demo.cmd` is the official current **source** entry point. Historical
`Run-Source-Demo.cmd` / `releases/windows-x64` packaging resources do not constitute
a newly built v1.1 application. Do not use an old EXE to validate these features.

### Install the packaged Windows Demo

The [desktop package guide](fingerspelling-asset-generator/README.md) and
[Windows acceptance record](docs/demo/WINDOWS_ACCEPTANCE.md) describe historical
packages. Their controls can differ from the source Demo documented here.

## Build and distribute the Windows Demo

A v1.1 installer requires a separate build and verification on its target machine;
this README does not announce one. For current source usage and project history,
see the [v1.1 workflow guide](docs/demo/DEMO_V1_1.md) and
[v1.0 record](docs/demo/DEMO_V1_0.md). The archived cleanup record is not included here.

## Troubleshooting

See [Offline use and troubleshooting](#offline-use-and-troubleshooting) above and
the [detailed environment guide](docs/demo/LOCAL_ENVIRONMENT_SETUP.md#troubleshooting-and-backup-boundaries).

The sections below retain the repository's developer tools: Schema 3.0 production,
the standalone Viewer and baseline training. Their CLI defaults and historical
HaMeR 21-point adapter are separate from the full-pose desktop Demo workflow.

## End-to-end command-line quick start

Place a MediaPipe Hand Landmarker model at `models/hand_landmarker.task`, a
MediaPipe Pose Landmarker model at `models/pose_landmarker_full.task`, and an input
image at `test_image.jpg`. Then run:

```powershell
$env:UV_NO_EDITABLE = "1"
uv sync --frozen --all-packages --all-groups
uv run cv-experiment test_image.jpg `
  --model models/hand_landmarker.task `
  --pose-model models/pose_landmarker_full.task `
  --sign-language ASL `
  --symbol A `
  --output output/schema3/ASL_A
uv run --package schema3-viewer schema3-viewer --input output/schema3/ASL_A
uv run --package schema3-viewer schema3-viewer `
  --no-gui `
  --input output/schema3/ASL_A/body.json `
  --output output/schema3/ASL_A.png
```

`--output` on `cv-experiment` names a dedicated sample directory, not a JSON
file. The producer validates staged files through the shared loader before it
atomically replaces an existing Schema 3.0 sample.

## Production inference

### MediaPipe Hand and Pose

For one image, `--symbol` is required. `--sign-language` defaults to `ASL` and
`--backend` defaults to `mediapipe`:

```powershell
uv run --frozen cv-experiment path/to/image.png `
  --backend mediapipe `
  --model models/hand_landmarker.task `
  --pose-model models/pose_landmarker_full.task `
  --sign-language BSL `
  --symbol A `
  --output output/schema3/BSL_A
```

If `--output` is omitted for one image, the default is
`output/schema3/<sign-language>_<symbol>`.

### Official HaMeR hands plus MediaPipe Pose

HaMeR is optional and runs in its separately prepared Python 3.10 environment.
It requires the official HaMeR checkout, checkpoint, licensed
`_DATA/data/mano/MANO_RIGHT.pkl`, and a torch device:

```powershell
& .\.venv-hamer\Scripts\python.exe -m cv_experiment path/to/image.png `
  --backend hamer `
  --model models/hand_landmarker.task `
  --pose-model models/pose_landmarker_full.task `
  --hamer-root path/to/hamer `
  --hamer-checkpoint path/to/hamer.ckpt `
  --device cuda `
  --sign-language ASL `
  --symbol A `
  --output output/schema3/ASL_A_hamer
```

Use `--device cpu` only with a compatible HaMeR/PyTorch installation. See
[the HaMeR setup guide](docs/HAMER_SETUP.md) for the pinned checkout, dependency
setup, MANO licence boundary, and environment check.

### Dataset conversion

Dataset images must be below a first-level class directory. The class directory
name becomes `symbol`; each image becomes one Schema 3.0 sample directory:

```text
images/
  A/
    A0.jpg
  B/
    B0.png
```

```powershell
uv run --frozen cv-experiment images `
  --model models/hand_landmarker.task `
  --pose-model models/pose_landmarker_full.task `
  --sign-language ASL `
  --output output/schema3/dataset `
  --limit-per-class 20
```

`--limit` and `--limit-per-class` are mutually exclusive. Existing samples that
already declare Schema 3.0 are skipped unless `--overwrite` is supplied; stale
sample output is re-inferred rather than loaded as an older contract.

## Sample contract

Every sample is complete and has this layout:

```text
ASL_A/
  body.json
  left_hand.json
  right_hand.json
```

`body.json` is the entry point and carries the sign language, symbol, eight Body
landmarks, and authoritative relative references to the two Hand files. Each Hand
file carries its anatomical handedness and exactly 21 landmarks. The assembled
order is Body IDs `11,12,13,14,15,16,23,24`, left Hand IDs `0..20`, then right
Hand IDs `0..20`: exactly 50 3D points.

All three components use `data_status: "detected"` when backed by a usable model
detection and `data_status: "default"` when a deterministic, non-degenerate
fallback was used. A complete default component is always written; missing files,
nulls, zero-filled placeholders, and presence flags are not part of the contract.

Coordinates are metres in `signer_world_v1`: origin at the midpoint of the hips,
+X to the signer's right, +Y up, +Z away from the viewer, right-handed. See the
[Schema 3.0 contract](schemas/schema3.0/README.md) for exact fields, validation,
path-safety rules, and fixtures.

## Viewer

The Viewer loads one directory or `body.json`, validates all three files, builds
one immutable 50-point skeleton, and only then renders it. It does not browse a
dataset or repair input.

```powershell
# Open an empty GUI, then choose a sample.
uv run --package schema3-viewer schema3-viewer

# Load one sample before opening the GUI.
uv run --package schema3-viewer schema3-viewer --input output/schema3/ASL_A

# Render one PNG without a visible window.
uv run --package schema3-viewer schema3-viewer `
  --no-gui `
  --input output/schema3/ASL_A/body.json `
  --output output/schema3/ASL_A.png
```

Headless mode requires both `--input` and a `.png` `--output`; `--output` is not
valid in GUI mode. See the [Viewer guide](schema3.0viewer/README.md) for controls,
status fields, errors, colours, and stable exit codes.

## Training

The trainer recursively discovers only `body.json` entries and uses the shared
loader. Each skeleton becomes 150 finite `float64` features: XYZ for 8 Body
points, 21 left-Hand points, then 21 right-Hand points. Labels come from
`body.json`'s `symbol`, not directory names.

```powershell
uv run --frozen cv-train output/schema3/dataset `
  --model-output output/models/bsl_baseline.joblib `
  --metrics-output output/metrics/bsl_baseline.json
```

Training performs a per-class grouped holdout; each class needs at least two
independent groups. The model artifact records
`feature_schema=schema3_sign_skeleton_xyz_v1` and `feature_count=150`.

## Verification and optional-environment skips

The default verification suite uses committed synthetic fixtures. Run it from a
freshly synchronized environment and use the normal Windows Qt platform for the
desktop tests:

```powershell
$env:UV_NO_EDITABLE = "1"
uv sync --frozen --all-packages --all-groups `
  --reinstall-package cv-experiment `
  --reinstall-package schema3-viewer `
  --reinstall-package fingerspelling-asset-generator
$env:PYTHONPATH = @(
  (Resolve-Path 'src').Path,
  (Resolve-Path 'schema3.0viewer/src').Path,
  (Resolve-Path 'fingerspelling-asset-generator/src').Path
) -join ';'
Remove-Item Env:QT_QPA_PLATFORM, Env:QT_STYLE_OVERRIDE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pytest schema3.0viewer/tests -q
.\.venv\Scripts\python.exe -m pytest fingerspelling-asset-generator/tests -m 'not real_models' -q
.\.venv\Scripts\ruff.exe check src tests schema3.0viewer/src schema3.0viewer/tests `
  fingerspelling-asset-generator/src fingerspelling-asset-generator/tests
.\.venv\Scripts\pyright.exe src tests schema3.0viewer/src schema3.0viewer/tests `
  fingerspelling-asset-generator/src fingerspelling-asset-generator/tests
```

The desktop `real_models` test is intentionally excluded from the default command.
Run it separately by setting `FAG_RUN_REAL_MODELS`, `DEMO_REAL_IMAGE`,
`DEMO_HAND_MODEL` and `DEMO_POSE_MODEL`; see
[Windows acceptance](docs/demo/WINDOWS_ACCEPTANCE.md) for the exact command and
required evidence. If Pyright resolves an older non-editable workspace package,
repeat the three `--reinstall-package` options above before treating its output as
a source diagnostic.

The official pretrained HaMeR smoke test skips unless all of these are set:
`HAMER_ROOT`, `HAMER_CHECKPOINT`,
`MEDIAPIPE_MODEL`, `POSE_MODEL`, and `HAMER_TEST_IMAGE`. `HAMER_DEVICE` is optional
and defaults to `cuda`. A missing HaMeR checkout, checkpoint, MANO licence asset,
GPU, private dataset, or model file must not prevent the normal test suites from
running. On Windows, the path-safety symlink test also skips when the current
account lacks permission to create symbolic links (WinError 1314); junction and
ordinary path-safety coverage still runs.

## Project documentation

- [Initial project plan](docs/planning/INITIAL_PLAN.md)
- [Schema 3.0 Viewer design](docs/superpowers/specs/2026-08-24-schema3-viewer-design.md)
- [Extreme Programming roles](docs/process/XP_summary.md)
- [Meeting records](docs/meetings/)
