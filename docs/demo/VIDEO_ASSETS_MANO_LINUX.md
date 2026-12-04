# Video → MANO → static and dynamic assets

This source addition is based on Mr-tree `8a291951b136a1f885ee13e7196b8dbab5a3c524`.
It retains Qwen key requests and the FFmpeg export approach from Kaiyi
`1f0e90c4da8fa898da7df8da2627ebdb861020de`. It uses real MANO topology and full
MANO rotations, rather than substituting the FPS hand rig for MANO.

## Required flow

```text
local video → select timestamp(s) → existing editable 3D skeleton
→ existing HaMeR initialization and constrained MANO fitting
→ completed full MANO pose(s) → frozen shaded/structure references
→ explicit Qwen PNG generation for each key (or import existing PNG)
→ direct local vectorization of each AI PNG into an immutable SVG key
→ keep exact SVG keys; RIFE v4.6 interpolates their rasterized drawings at source timestamps
→ vectorize each RIFE intermediate and assemble all SVG frames (no MANO contour redraw)
→ static: JPEG + static SVG
→ dynamic: single animated SVG + silent MP4
```

Static mode extracts **one** video frame and needs one PNG key. Dynamic mode
defaults to **5 MANO and AI keys per imported action**. Choose the
**5 / 10 / 15 AI keyframes** preset to set the total target, or save additional
source frames manually. Upgrading 5→10 keeps the five existing keys and suggests
only the missing five; 10→15 adds another five. Lowering the preset never deletes
saved keys or images. Presets select a total number of source poses, not output
FPS, and do not trigger cloud generation. Every new pose still requires the
existing skeleton/MANO generation and explicit AI confirmation/import steps.
For unchanged completed inputs, successive 5→10→15 upgrades therefore generate
5+5+5 images in total, rather than 5+10+15. Going directly from 5 to 15 needs ten
missing images. Each confirmation uses the actual missing count; changed references
or manually added keys can change that count.
Upgrades retain the original MANO scene-scale anchor when its full pose is unchanged,
including when an earlier source frame is added. The frozen `motion.json` records
`calibration_source_time_s`, so subsequent upgrades keep the same anchor. This
preserves existing reference images without deleting earlier-frame suggestions.
The limit is the source frame count (at most 1800), rather than eight keys.
Motion analysis includes the first and last source frames, prioritizes timed
landmark deviations, and fills straight-motion intervals to reach the selected target.
Manually saved keys are retained; clips shorter than the target use every source frame.
Each suggestion needs a completed skeleton/MANO model and its own AI image;
there is no mandatory manual model approval step.
The original photograph is primary pose evidence for AI; MANO depth and placement
are approximate guides, and visible mesh artifacts must not be copied.
Full MANO rotation replay, interpolation and collision checks remain available for
geometry review, but do not redraw or deform final illustration contours.
Dynamic export defaults to **RIFE v4.6**. Original AI SVG paths are retained at
their exact timestamps; RIFE estimates appearance only between those drawings.
Each intermediate PNG is vectorized with the existing checked tracer. SVG and
MP4 use the resulting vector frames at the original presentation times. This is
image interpolation, not fresh three-dimensional pose reconstruction, and may
produce finger/contact artifacts. **Hold original keys — comparison** retains the
previous direct-switch behavior. Both modes preserve the source video hash,
actual selected frame timestamps, full MANO parameters and camera.

## Desktop workflow

1. Install dependencies with `uv sync --frozen --all-packages --extra video --group desktop --group dev`.
   Install system FFmpeg including `ffprobe`. `imageio-ffmpeg` alone does not supply
   `ffprobe`; `D01_FFPROBE` can select its absolute executable path.
2. Configure `.d01.local.json` or `D01_CONFIG` as described in the main README.
   `native_python`, `hamer_root`, `mano_models`, MediaPipe resources and an output
   directory must resolve **on the machine/container doing the work**. Windows
   `D:/...` paths do not work inside Linux. Never commit this configuration or keys.
3. Start `python -m scripts.demo_d01.app`. Open **Tools → Video input — static /
   dynamic assets…**, choose static/dynamic and import a local video. Limits:
   30 seconds, at most 1800 decoded input frames, maximum 4096 pixels per side.
4. Select a time and click **Load selected frame into Photo Editor**. In the
   existing editor, set language/symbol, detect and inspect the skeleton, correct
   targets if needed, then generate MANO in Studio. A `default` detection component
   remains labelled as fallback. A failed MANO fit cannot be saved.
5. Return to the video window and **Save current MANO key**. Repeat for
   dynamic keys in increasing time order. Saving the same timestamp replaces that
   key; static mode retains one. Both hands must retain their side identities.
   **Suggest keys including motion turns** uses the **5 / 10 / 15** preset (initially 5)
   and analyzes the source without generating MANO or
   calling AI. Choose a suggestion, load its frame and generate its model.
   Capture the opening pose too: the first SVG is held from the clip start until
   its source timestamp if that first key was captured later. The final SVG is
   held from its source timestamp to the source clip end.
6. Set Studio's output view, then **Prepare frozen MANO references**. Every output
   sample is checked using the existing MANO triangle collision diagnostics.
   Collapsed surfaces and invalid models remain errors. GUI-generated packages
   record intersections diagnostically without a manual approval gate. Failed
   jobs retain diagnostics and do not overwrite earlier results.
   After adding a key, prepare again: existing AI images are copied into the new
   package only when source video, model, camera, current MANO state and all three
   reference hashes match. Only missing/changed keys need new images. Previous
   packages and their images remain untouched, including images that no longer
   match the current references; those can be reviewed separately. A prepared
   package opened with **Open prepared package** is also available as a reuse
   source for the current video session.
   Preparing/exporting an undersized package is blocked for the selected preset
   until its source poses have been saved; clips with fewer source frames use all
   available frames. Selecting a higher preset does not silently export the old
   lower-count package. Unchanged matching references reuse their existing PNGs;
   an upgrade does not promise only five new calls if earlier references changed.
7. Click **Review AI allowance → generate missing images → preview…**. The
   confirmation shows verified total, reusable and missing image counts, service,
   model, upload scope and at most one image-generation request per missing key.
   Token counts, prices and the account's balance are not queried or estimated.
   Confirmation remains disabled until the user checks sufficient remaining image
   allowance and the server's **Free Quota Only** setting. Cancel sends no request.
   Approval is bound to the exact references, prompt and configuration; changed
   inputs require a new confirmation. Requests run sequentially and stop at the
   first rejection, error or uncertain outcome, keeping completed images. Existing
   payload consent, quota ledger and no-auto-retry behavior remain in effect.
   Importing a square PNG and single-image generation remain available for manual
   work; recovery downloads an existing request rather than generating again.
8. A completed batch exports and opens the animation preview automatically. For
   imported/already completed images, select **RIFE v4.6 — smooth intermediate
   frames**, then **Export / preview (no AI requests)**. The preview plays the
   exported SVG frame sequence on the original source clock and can open the actual
   MP4. Keep the result, or select **Upgrade to 10 / 15 keys**. Upgrade buttons show
   estimated reuse/new counts; selecting them sends no AI request. Review missing
   source poses/MANO and prepare references again to obtain verified counts and a
   new confirmation before generation. Changed references can increase usage.
   More AI keys add source pose detail, not output FPS, and do not guarantee better
   finger or contact quality. Earlier result directories remain unchanged and the
   version selector switches between results exported in the current window.
   This also works with an existing prepared package containing a frozen
   original timeline. Missing RIFE/runtime, failed inference or rejected SVG
   tracing stops the job; it never silently substitutes holds or blended frames.
   Prepared packages can be reopened through
   **Open prepared package…**. Raw sessions and keys remain on disk; the current
   GUI does not reopen unfinished raw video sessions after restarting.

Outputs use the selected label (`asset` by default):

| Mode | Required files | Additional review files |
| --- | --- | --- |
| Static | `asset.jpg` (JPEG), `asset.svg` | `asset.png`, each key's `final.svg`, manifest |
| Dynamic | `asset.svg` (single vector SMIL animation), `asset.mp4` | poster SVG/PNG, JPEG, each key's `final.svg`, manifest and encoding checks |

Dynamic SVG contains timed groups of vector paths, without embedded raster frames.
Use a browser supporting SVG SMIL; reduced-motion CSS displays the last frame.
MP4 uses the same actual SVG frames at the original input frame presentation times,
retains the complete source clip duration and omits source audio. The final sample
keeps its original exposure; export does not append a frame interval. It is decoded
again and its timestamps, duration and final image are independently checked.
`timeline.json` records source/key times and `keyframe-sources.json` records the AI
PNG and traced SVG hashes; no MANO outline or transported ink replaces those SVGs.
`interpolation.json` records executable/model hashes, CPU/GPU selection and the
number of estimated frames. `frame-checks.json` maps every output PTS to its two
input keys, interpolation weight and final SVG hash. Intermediate PNGs, inference
logs and trace records remain in `intermediates/` for review. Exact AI key SVGs
remain in `keyframes/`. Old prepared packages without a frozen original timeline
must be prepared again to capture it.
Neither format guarantees correct
sign-language motion. Results remain `publication_ready=false` for human review.

## Linux environments

`packaging/Dockerfile.linux` installs the UI/video environment and graphics system
libraries. Its default entry point uses Xvfb for headless execution; a visible
desktop needs an X11/VNC display supplied by the deployment. Build from repository
root with `docker build --platform linux/amd64 -f packaging/Dockerfile.linux -t comp5615-video .`.
The Docker image does **not** include licensed MANO assets, HaMeR weights, API keys
or the separate native inference environment. Do not interpret a successful UI
startup as full model readiness.

Use `docker run --init` for the Xvfb entry point. In the tested Docker/Rosetta
environment, running Xvfb directly as PID 1 hung before Python started; `--init`
resolved it. Mount actual MediaPipe models at `/app/models`, persist the configured
output directory, and supply Linux-native paths for the other model resources.
For example, this starts a **headless** UI, not a browser-accessible service:

```bash
docker run --rm --init --platform linux/amd64 \
  -v "$PWD/models:/app/models:ro" \
  -v "$PWD/output/linux-d01:/root/Documents/FingerspellingAssetGenerator/d01" \
  comp5615-video
```

The independent Linux CPU replay check used Python 3.10.20, Torch 2.11.0+cpu,
NumPy 1.26.4, SciPy 1.15.3, smplx 0.1.28 and chumpy 0.70. Install pip/setuptools,
wheel and NumPy before building chumpy with `--no-build-isolation`: its old setup
script has undeclared build dependencies. Keep this native environment separate
from the Python 3.11 UI. CPU is sufficient for video decoding, mesh replay,
interpolation, vectorization and encoding. Fresh HaMeR inference has additional
dependencies/weights and may be slow without GPU. Qwen generation requires its
configured service; it does not use the local GPU.

### RIFE runtime

Use the official [rife-ncnn-vulkan release 20221029](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029)
and its `rife-v4.6` model folder, matching the earlier ASL J interpolation. The
external runtime is not bundled into this repository or Docker image. Mount it
and add these machine-local configuration fields:

```json
{
  "rife_binary": "/opt/rife/rife-ncnn-vulkan",
  "rife_model": "/opt/rife/rife-v4.6",
  "rife_device": -1
}
```

`-1` runs on CPU; a nonnegative index explicitly selects a GPU. The adapter uses
temporal TTA (`-z`) and the actual source-time fraction (`-s`) for each intermediate.
It verifies the official v4.6 weights before running and records actual file
hashes. The official Windows parameter text has CRLF, Linux has LF; only that
line-ending difference is normalized for the pinned parameter hash. Weight bytes
are checked without normalization. CPU inference does not require a Vulkan GPU;
the executable still links the Vulkan loader, installed by the Dockerfile.

CLI export supports `render --interpolation rife` (default) or `--interpolation
hold` for comparison. Static JPEG/SVG export does not require RIFE.

## Per-key 3D review and model revisions

Click an AI key image (or **View / edit 3D**) to restore its photograph, saved
skeleton targets and full MANO pose in the main window. **3D Skeleton** uses the
existing joint editor; **MANO** displays the saved mesh with its view controls.
Browsing a saved key starts neither inference nor an AI request. Legacy packages
without a full Schema 3 snapshot restore the saved hand targets and explicitly
mark the body as fallback; fitted MANO joints do not replace detector targets.

After editing joints, use **Update 3D Preview** to run the existing constrained
MANO solver. **Save new version** stores an independent per-key revision; the
Version selector restores original or saved poses, including after restarting.
Switching keys, replacing the image or closing with unsaved edits offers Save,
Discard and Cancel. A model must match the current skeleton before it is saved.
Surface intersection findings remain recorded in saved revisions and do not
disable **Update animation**. Missing, stale or invalid models remain errors.

For a saved revision, **Update animation** forks the source keys, checks the
whole motion again, retains the frozen camera and prepares new references. Old
model/AI/video packages remain untouched. Unchanged matching images are reused;
changed references require new images. The existing AI confirmation displays the
verified reusable/new counts before any upload or generation. Cancellation sends
no AI request. RIFE/SVG/MP4 regeneration remains local after the images are ready.
The version history retains the explicitly linked earlier animation results.

## Validation and remaining acceptance

On 2026-10-27, the guided-generation revision passed **52 tests in 57.94s** in the
existing Linux amd64 container (Xvfb, PySide6 6.11.2, Python 3.11.15). This focused
run included `test_video_guidance.py`, the video/export/UI/RIFE tests and `test_g01b.py`.
It exercised the real CPU RIFE runtime; cloud responses in the generation tests
were simulated and consumed no live AI allowance. Approval cancellation/staleness,
reuse-only generation, partial failure, quota rejection, uncertain requests,
automatic export dispatch, preview upgrades and retained result versions passed.
An independent real-editor interaction opened the saved five-key/33-frame/1.32s
result, selected the 10-key upgrade (estimated reuse 5/new 5), switched two existing
result versions, cancelled a verified budget (6 total/reuse 5/new 1), then imported
and extracted video through the real QProcess worker. Existing asset hashes stayed
unchanged. This validates interaction and export machinery, not newly generated
10/15-key artwork or hand-shape quality. No real cloud generation ran in this check.

The dated validation records below describe earlier versions. In particular, an
earlier successful file-export check did not validate AI SVG keyframe ownership or
original-video motion fidelity. The direct-SVG revision adds tests for exact path
preservation, turning-point suggestions and irregular presentation timestamps,
including the final frame duration. Real asset quality remains a separate check.

The Linux implementation checks run in a `python:3.11-bookworm` linux/amd64
container under Apple Silicon emulation, with Xvfb/Mesa software rendering and
FFmpeg. Tests cover real decoding/timestamp selection, the Qt editor and worker
handoff, static JPEG/SVG, animated SVG/MP4, complete rotation interpolation,
frozen-file tampering and rejected MANO previews. The export integration fixture
explicitly injects a synthetic planar mesh and synthetic ink PNG: it verifies the
export machinery, **not** real hand or AI quality. Browser playback independently
showed three SVG groups becoming visible at their respective times.

The selected regression run completed with **380 passed, 3 skipped and 4 subtests
passed** in 39.44 seconds. The skips cover Windows directory junctions. It included
the new video tests, Schema 3 tests and existing inference, editing-state,
consent/prompt, vectorization, MANO, photo-drop and navigation tests; it was not a
claim that every experiment in the repository passed. A focused rerun uses:

```bash
LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a uv run --extra video --group desktop --group dev \
  pytest -q tests/test_video_assets.py tests/test_video_assets_ui.py
```

The user's remote Windows desktop supplied the licensed MANO model and two saved
full-pose previews. The model hash was
`45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767`.
Linux CPU replay checked every saved raw key mesh against regenerated MANO vertices
within the configured 2e-6 tolerance and generated three double-hand frames. Side
identity was preserved even though the detector returned the hands in different
orders. However, **both original previews have `geometry_accepted=false`**, and
every replay sample reports surface intersections. They were used only in a
separate parameter-replay diagnostic; their status was never changed to approved.

Outstanding acceptance blockers:

- Supply a representative hand video and obtain valid, reviewed MANO keys from
  its selected frames. The two existing failed photo previews cannot establish
  video tracking or pose quality and cannot pass the normal key-saving gate.
- Configure a Linux-compatible fresh HaMeR runtime/weights, or perform that
  inference in the existing remote Windows environment. The existing remote
  Windows Python environment cannot be directly executed by the Linux container.
- Run actual Qwen requests from approved references with the existing explicit
  upload/quota confirmation. A configured API key alone is not evidence of a
  completed generation. No real cloud generation was performed in this check.
- Visually review final hand/line quality and temporal consistency on a real sign.
  Passing software tests and mathematical MANO replay is not full acceptance.

No model assets, API keys or remote user configuration belong in this source
change. No commit or push is required to run the worktree.

## Real video pilot, 26 October 2026

The supplied source-research attachment was used to select University of Hamburg's
[Fingeralphabet in ASL (2013), Dan Brubaker](https://lecture2go.uni-hamburg.de/l2go/-/get/v/60483).
The official page provides the MP4 download and CC BY-SA 4.0 licence. Source
attribution, changes, hashes and selected times are retained in the pilot evidence.
This pilot does not claim to validate all five languages in that attachment.

- Original: 38.16 s, 1280×720, 25 fps. A short I/J candidate segment was trimmed and
  re-encoded with audio removed. The requested seek was 11.30 s; the actual first
  retained source frame is 283 at **11.32 s**, verified against decoded source
  frames. The clip has 32 frames, a first encoded PTS of 0.04 s and a container
  duration of 1.32 s. Session times normalize the first frame to zero.
- Static mode extracted one frame; dynamic mode extracted four. All five selected
  images produced Schema 3 skeleton files in Linux, reporting body/left detected
  and right default. The default hand is not a successful detection. The sign label
  and hand convention remain subject to human review.
- The source frame at 11.40 s was fitted using the existing **remote Windows GPU**
  HaMeR/MANO runtime. The native solver and bridge hashes exactly matched this
  worktree's baseline. The native worker finished, with maximum target residual
  7.26 mm, but reported 217 self-intersections, including 188 cross-region pairs,
  and `geometry_accepted=false`.
- Back in Linux, `save_key` rejected this exact preview, retained zero saved keys
  and did not proceed to AI or export. This is evidence of a real input reaching
  the geometry gate and being blocked, not a passed end-to-end asset conversion.
- The new Dockerfile built a clean amd64 image successfully. In that image, all
  **14 video/GUI tests passed** in 29.47 s. With real MediaPipe resources mounted
  and `--init`, the editor and video dialog both opened and a screenshot was saved.
  This supplements the earlier 380-test selected regression run.
- Linux CPU HaMeR imports succeeded after preparing its separate dependencies.
  The full HaMeR checkpoint transfer was incomplete, so fresh Linux HaMeR inference
  was not run. Partial weights are explicitly labelled `.partial` and are not a
  usable model. Remote GPU inference is not recorded as Linux inference.

The next acceptance step is to correct/review usable MANO keys from this real
video, then perform the explicit AI-key requests and visually check the resulting
JPEG/static SVG and animated SVG/MP4. The current pilot has no AI-generated final
asset and is not full Linux-server acceptance.


## Static and dynamic workspace

The D01 app entry point now opens two permanent top-level panels, **Static image**
and **Dynamic video**. Static keeps the photo skeleton editor and embeds MANO /
AI illustration; **Save SVG / PNG / JPEG** exports the selected matching pair
without another AI request. Dynamic embeds **Video keyframes** and **Skeleton /
MANO**. Clicking a gallery card opens that key in the model panel. Its editor is
independent of the static session, so switching panels does not replace the static
photo or model. The existing saved key revisions and 5/10/15-tier library remain
in use. MANO geometry acceptance and AI-usage confirmation are unchanged.

**Export asset ZIP** packages selected static results and/or the selected animation
version, using `fingerspelling-assets/deliverables/<language>/<letter>/<hand>/<version>/`.
Media are grouped under `svg`, `png/{original,256,512,1024}`, `jpeg`, `animated-svg`,
`mp4`, and `poster`, with a per-asset manifest, catalog, CSV index, provenance hashes,
and SHA256SUMS. An animation-only export uses its last SVG frame and matching poster
as its static fallback. Source SVG, selected original PNG and MP4 bytes are preserved. Exported static
PNGs at 256/512/1024 and the motion poster are rendered directly from their SVGs
with transparent backgrounds; JPEG is composited explicitly on white. Individual
Save PNG also re-renders saved white-background results without modifying them.
Static and dynamic selections may use different frames or versions, with separate
provenance; the motion poster belongs to the selected animation, independently of
the static choice. Original source PNGs can retain their original background.
Unknown attribution/license/review values stay null or pending. Packages remain
unapproved drafts; no shared client schema validation is claimed. Runtime config,
API credentials and licensed MANO model files are excluded. Choose a new ZIP
filename to retain older exports. Exporting invokes no provider or inference job.


### Model preview tabs

Static photos and video keys use two prominent, full-width tabs above the viewport:
**MediaPipe 3D Skeleton** and **MANO Hand Model**. Only one preview is visible at a
time; switching back re-enables the existing skeleton editing controls without
reloading or regenerating models. The native skeleton widget keeps its original
parent on Linux. Dynamic embedding removes the duplicate inner window margins
and photo workflow strip to recover preview space. The redundant detection chips
and landmark-count/timing summary are hidden in D01; detection, fallback status,
geometry checks and the existing warning/error messages are unchanged.


### Contextual MANO action

The redundant **Preview & export / View 3D Preview** block is hidden in D01.
The skeleton controls show **Generate MANO model** after skeleton review if no
preview exists, or **Update MANO model** after target changes. A current model has
no extra preview action; use the visible model tabs. The action is hidden in the
MANO tab. Fitting still uses the existing worker; saving an edited key still
requires a matching updated model, and AI/geometry confirmation gates are unchanged.


### Static model workspace

**Static image** now has **Photo / 3D models** and **AI illustration / export**.
The photo stays beside the full-size Skeleton/MANO preview tabs. Switching models
never runs detection, MANO fitting or AI. MANO disables skeleton-only controls;
returning to Skeleton restores joint editing. Missing or stale MANO has a clear
placeholder instead of showing an older model against the current photo/targets.
**Generate / Update MANO model** remains the explicit action in Skeleton controls;
its loading view and completion/error status are visible in the model panel.

The separate illustration tab uses the existing generator and saved SVG/PNG
previews, including SVG light/dark display, refinement, and SVG/PNG/JPEG saving.
The MANO viewport is not duplicated there. AI approval and geometry checks are
unchanged. Browsing and static saving use no new AI requests.


### Choose a video frame as a static asset

After an animation completes, **Choose a frame as static asset** pauses playback
and shows the exact exported SVG on the original timeline. The key gallery is
collapsed while selecting to leave room for the preview. Scrub the timeline or
use **Previous / Next frame**, inspect light/dark SVG, then **Use this frame and view static**. Confirmation opens the matching static result.
Cancel leaves the current selection unchanged. SVG bytes are copied unchanged;
PNG and JPEG are rendered locally from that SVG, with zero AI requests.

Each selection is saved under `video-static-assets/frame-*/` with source frame
time, animation manifest hash, SVG hash and local output hashes. Choosing another
frame creates a new version; choosing the same frame from the same result reuses
its saved files. The active choice and history survive restart. Switching animation
versions keeps the static choice and labels it when it came from another version.

**View static asset** opens **Static image → AI illustration / export**. The
**Static asset source** selector retains photo illustration separately from all
saved video selections; importing a video static does not replace the photo or
its skeleton/MANO. SVG/PNG/JPEG saves and **Export asset ZIP** use the selected
source, with frame provenance included in the ZIP. An exact AI key can open the
frozen package's original skeleton/MANO, not a later unrelated key revision.
An interpolated or held non-key frame has no independent model editing session. Geometry
checks and AI approval are unchanged. Without an explicit static source, a
video-only ZIP still uses its last frame/poster fallback.


Selecting a timeline position is a candidate preview until confirmed. If the user
switches to Static image with a pending video candidate, a highlighted banner
shows the unapplied timestamp and offers **Use <time> and view static**. The
previous selection remains the preview/export source until confirmation; Cancel
keeps it. Confirming in either panel saves/reuses the exact SVG frame and opens
the corresponding static result immediately.


### Static-frame 3D previews

For a selected video static, **Photo / 3D models** now previews that frame inside
Static image; **AI illustration / export** keeps its unchanged SVG/PNG output.
**Static asset source** remains visible in either page. **Preview skeleton / MANO**
is a shortcut from the illustration page. The photo editor session remains separate.

The preview uses two large tabs. Exact saved keys display **Saved 3D Skeleton**
and **Saved MANO**. Other timestamps display **Interpolated 3D Skeleton** and
**Interpolated MANO**, with a read-only badge. Source targets are linearly
interpolated between saved key targets, including explicit body-fallback labeling.
The MANO mesh is read from the frozen motion at the exact timestamp; this does
not rerun MediaPipe, fitting, or AI. Skeleton targets, MANO rotation interpolation
and RIFE image interpolation are separate estimates and can differ. No derived
skeleton is presented as a new detector observation or editable source session.

All embedded views are for inspection. Only an original key with validated full
MANO rotations/model identity, a source photo and usable source targets can open
the existing manual editor. Missing parameters disable editing even when meshes
remain viewable, and the handler independently enforces this gate. Existing
geometry/save/AI gates still apply in the editor. Missing exact timestamps or
changed frozen files show an unavailable message instead of a neighbouring/old
model. Previewing does not modify any source, static result, AI image or video.


### Gallery tier confirmation

Clicking 10 or 15 first displays a modal with the target, reusable-image estimate,
additional image count and extra one-image AI request estimate. Cancel preserves
the current tier and starts neither preparation nor AI. Continue permits local
Skeleton/MANO preparation; the existing exact prepared-reference budget and upload
confirmation still gate every new AI batch. A fully reusable saved tier switches
without an extra AI prompt. Existing illustrations and videos remain saved.


### Explicit progress and stopped states

Loading cards and the main preview now show the worker's actual stage: source
extraction, MediaPipe skeleton, MANO fitting, geometry/contact validation, local
collision refinement, reference rendering, approved AI preparation/response wait,
SVG tracing, RIFE interpolation, SVG composition, MP4 encoding and verification.
The current key/source time or output-frame counter is shown when the worker
reports it. Elapsed job and stage times are observed locally; no percentage or
remaining-time estimate is invented. AI request/download wait is distinguished
from local work; batch progress follows the active image's persisted status.
A failed MANO fit displays an explicit error with no spinner and states that
no AI request was sent. Completed models with surface findings are displayed
directly; the separate AI usage/upload confirmation remains required.


### Direct model preview (2026-10-28)

The automatic GUI flow no longer pauses for a manual geometry approval. Completed
MANO fits and their source skeletons can be viewed before AI illustrations exist,
including models recovered from previously stopped sessions. Surface intersection
reports and `geometry_accepted=false` remain saved; automatic and revised packages
use diagnostic surface reporting and remain `publication_ready=false`. Complete
MANO parameters, source hashes, model identity, finite mesh values and collapsed
surface checks are still required. A failed fit remains an error.

AI uploads and generation still require the separate usage confirmation. Viewing
models and saving snapshots use no AI requests. Existing models, illustrations and
videos are retained.


### Private credentials and live frame progress (2026-10-28)

The optional `dashscope_api_key_file` field in the local D01 configuration points
to a private UTF-8 key file outside the repository and exported assets. Explicit
API-key environment variables take precedence. The current Linux test container
reads a file under `/run/secrets/comp5615/` with permissions 600; the key itself is
never stored in the project configuration or logs. Recreating the container needs
the private file to be provisioned again. Local credential/region/free-only
preflight runs before the image-usage confirmation; it does not query API balance.

Approved batches immediately show request preparation, then the actual worker
stage. Completed skeleton/MANO cards remain visible during processing. Completed
AI PNG thumbnails remain visible while later images generate. Only the active
source-time-matched card spins; pending source frames display Queued. The model
worker reports key positions in the complete planned timeline rather than in the
smaller batch of newly added keys.

Local start errors and stopped jobs show a red inline banner and an error dialog.
Service failures identify the affected key and available HTTP/error code. Existing
images stay saved, and no automatic request retry or paid/model fallback is added.
The confirm button disables on acceptance; running batches disable new starts.
