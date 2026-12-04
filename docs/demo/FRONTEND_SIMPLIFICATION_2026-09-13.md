# Demo frontend simplification (2026-09-13)

Scope: D01 navigation and presentation only. The model, inference, fitting,
collision rules, deterministic renderer, vectorizer, API transport and quota
protection are unchanged. No real AI requests were made.

## Main workflow

1. Choose Image, then **Detect 3D Skeleton**.
2. Edit joints using the existing editor.
3. **Generate 3D Preview** opens Studio and generates the mesh.
   After target edits this becomes **Update 3D Preview**.
   When the preview already matches the targets it becomes **View 3D Preview**
   and reopens the window without repeating fitting.
4. Rotate/pan the preview, then **Preview line drawing** or
   **Generate AI illustration**. Both use the current camera on click.
5. Select SVG or Original PNG, then **Export current result**.

Studio no longer presents Update 3D Preview, Use current view, or historical
MANO viewing as main-page buttons. The original internal methods remain
available for saved-session workflows and regression tools.

## Relocated functions

| Function | Location |
| --- | --- |
| Open saved SVG/PNG | Main File > Open illustration result; Studio File > Open result |
| Convert an external PNG | Tools > Convert PNG file to SVG (either window) |
| Open observation output folder | Main File > Open output folder |
| Save edited skeleton JSON | Main Advanced > Save point targets (JSON) |
| Save/restore complete editing session | Studio File menu |
| Pregenerated sample | Studio Examples menu, only if demo_png is configured and exists |
| Recover last AI download after restart | Studio Tools > Check last AI request / resume download |

Saved-result viewing and local PNG conversion remain accessible without
detecting a skeleton or generating a mesh. Moving the controls did not change
the underlying save/export formats.

## Contextual controls

- Convert current PNG to SVG appears when the current result has PNG but no SVG.
- Stop waiting appears while a job is running and local waiting has not stopped.
  It does not cancel a submitted server request.
- Request recovery appears for an unresolved current generation. The inline
  button is bound to that task; the Tools menu retains workspace-level recovery.
- Dark/Light background changes only the SVG preview background and preview ink.
  The PNG, 3D background, main-window theme and stored SVG bytes are unchanged.
- Saving an editing session now records the actual viewing camera, without
  requiring the removed Use current view button.

## Validation

- Demo suite: 92 passed, 2 skipped (UI environment lacks torch/smplx for those
  model tests). No model changes were made.
- Real Qt photo dialog: select, resize, reselect, cancel.
- Real Qt navigation: initial generation dispatch, reopening without another
  fit, update after target changes, menu access, conditional recovery, busy
  controls, animated loading, dark SVG, export byte preservation.
- Existing Qt/VTK exercise: actual joint drag, pan, yaw/pitch, reset and resizing.
- Cached MANO workflow: real local line worker used the current camera;
  a saved real generated PNG was converted by the unchanged local worker,
  displayed as SVG, exported and reopened. Full session files were saved and
  hash-checked; restore validation/dispatch was checked without a new fit.
- Source skeleton and original PNG were unchanged.
- Ruff and scoped git diff whitespace checks pass.
- No live API or new inference run: these checks do not claim fresh model or
  remote generation acceptance.

Run the focused navigation regression from the repository root:

```bat
set PYTHONPATH=.;src;scripts;fingerspelling-asset-generator/src;schema3.0viewer/src
set PYTHONDONTWRITEBYTECODE=1
.venv\Scripts\python.exe -m pytest scripts/demo_d01/test_product_navigation.py -q -p no:cacheprovider --basetemp=output/frontend-check-NEW-UNIQUE-NAME
```

Startup remains Run-D01-Demo.cmd. Restart the running application to load edits.

Local verification artifacts are in
D:/Code/COMP5615/frontend-cleanup-review-20260913/.
The workflow/checks.json and exercise_workflow.py describe the cached-input
exercise. These files and restricted cached assets have not been uploaded or
backed up remotely. QWidget screenshots omit the VTK framebuffer on this
machine; separate *viewport.png images verify the actual 3D render.

Work started on Kejia_Cao at bd1ed1c63a54f260e76cfc868ea5cce47506a70f.
Existing README/ignore/setup/document cleanup changes and inaccessible FPS
asset paths were left untouched. This frontend change does not resolve or
stage their pre-existing Git status.

## Per-generation instructions

Generate AI illustration now shows the frozen base prompt read-only, followed
by an optional Additional instructions field in the upload confirmation dialog.
Chinese and English are supported. The text is appended to the base prompt;
blank input preserves the original prompt. Each dialog starts blank so a
correction is not silently applied to another photo.

The same three references are uploaded; the previous AI result is not added.
Describe the hand, finger and desired visible boundary explicitly. This is a
new generation with extra instructions, not an edit of the previous PNG, and
does not guarantee correct anatomy or occlusion.

The existing 4,000-character combined prompt budget is checked before approval.
The accepted text is frozen in job.json and prepared/prompt.txt, with supplemental
metadata in prepared/prompt-settings.json. Consent binds the exact prompt hash.
Different instructions produce a different payload; identical duplicate POSTs
remain blocked. Cancel does not submit a generation request.

Validation after this addition: 97 passed, 2 model-dependency skips. Real Qt
typing, Unicode, length validation and cancellation were exercised; provider
payload/consent/duplicate tests used simulated transports. No real AI calls.

## Input photo drag and drop

Drop one local image file onto the first window's photo preview. Choose Image
remains available. Supported formats are shared with the existing chooser.
The target highlights during an accepted drag; importing uses the same image
decoder, unsaved-edit prompt and selection state transition as Choose Image.
It never moves/deletes the source or automatically starts detection or AI.

Multiple files, folders, web URLs, missing files and processing-time drops are
rejected. Decode failures leave the prior image intact. Real Qt drag/drop
events and the existing native chooser regression passed, including Unicode
filenames, portrait resizing, unsaved cancellation and unchanged source hashes.

## Refine an existing AI illustration

After an AI PNG is available, **Refine AI illustration** appears in Studio.
This is distinct from Generate AI illustration: it edits the selected saved
PNG rather than rebuilding the three photo/3D/structure references.

Choose **Where**, **Part**, and **Change**. The latter two also accept custom
short text. An optional detail can be a few words in Chinese or English, e.g.
"upper edge near the palm". Image-left/right mean positions in the picture,
not anatomical handedness. Shared instructions preserve the gesture, layout,
occlusion, existing style and already-correct regions as far as the model can.
These are prompt requests, not hard geometric guarantees.

**Preview full prompt** reveals the assembled instructions.
**Edit full prompt** enables complete editing and temporarily disables the
guided fields so they cannot overwrite manual changes. Returning to guided
fields asks before replacing the manual prompt. The existing 4,000-character
request limit is enforced.

Inputs and execution:
- The exact previous AI PNG is first and primary. A hash-verified original photo
  can optionally be included second. Uncheck its box to omit it from the upload.
- No new MediaPipe/HaMeR/MANO fitting or shaded/structure rendering is started.
- The previous PNG's actual square resolution is retained (1024 or 2048).
- Explicit confirmation uses the existing account/free-only protection.
  No balance is queried and no automatic retry or paid fallback is added.
- The existing worker generates a new PNG and then automatically vectorizes it.
  If conversion fails, the PNG remains available for a local-only SVG retry.
- Failed, cancelled-wait or late tasks do not overwrite the selected version.
  A completed refinement is associated with the selected PNG and photo; it
  does not imply a new 3D alignment.

**Compare versions** shows before/after PNGs at matched display scale for this
illustration only. **Use this version** changes the selected PNG/SVG pair
without an AI request or deleting another version. It is possible to refine
again from the selected version. Reopening the latest result with its local
job metadata restores its parent chain. Opening only a detached SVG is
insufficient: a saved AI PNG and verifiable provenance are required.

Local storage:
- refinement-inputs-*/ contains immutable previous.png, optional photo.png and
  source.json. The staging manifest's generation_submitted=false means this
  folder itself is not a provider job; cancellation leaves it as local evidence.
- generate-*/job.json records mode=refine, parent paths/hash, guided fields,
  exact accepted prompt, manual-edit flag and selected reference order/hashes.
  prepared/ contains the actual payload inputs; status.json records execution.
- Each result keeps its own original.png and trace/ output. Export copies the
  selected result through the existing export function.
- Keep these directories together if retaining local revision history. Paths
  and hashes are provenance, not an external backup. Existing report images,
  photos and test outputs have not been uploaded.

Validation (latest): 107 passed, 2 skipped because this UI environment lacks
torch/smplx; no model changes. Nine new checks cover exact previous-PNG payload
and order, optional photo, prompt binding, duplicate-POST prevention, simulated
auth/timeout/download failures, PNG retention and automatic vectorization
dispatch, provenance checks, cancel/busy, actual Qt guided/manual controls,
version restoration and late result isolation. Provider responses and generated
test shapes are explicitly simulated, not evidence of actual AI editing quality.
A previously generated real 2048 PNG was also recognized with its original
photo through saved provenance. No live requests were sent.

Run the focused checks with the same PYTHONPATH shown above:
```bat
.venv\Scripts\python.exe -m pytest scripts/demo_d01/test_refinement.py -q -p no:cacheprovider --basetemp=output/refinement-check-NEW-UNIQUE-NAME
```

Test artifacts: output/refinement-full-tests-20260913-d/ (local/ignored).
UI review copies: D:/Code/COMP5615/refinement-review-20260913/.
Restart Run-D01-Demo.cmd to load the new controls. This work remains local and
uncommitted on Kejia_Cao; no remote push, model change or generation call.

## v1.1 housekeeping note

Use [the current user guide](DEMO_V1_1.md) for the latest controls and layout.
The temporary test fixture directories named above were retired during
[v1.1 cleanup](../archive/DEMO_V1_1_CLEANUP_2026-09-13.md). Concise current Qt check
records were retained under local Codex/demo-v11-cleanup-20260913/retained-checks;
the external UI review screenshots and actual save/reopen audit remain available.
These local paths are not included in a GitHub checkout. Earlier test counts
above describe those historical runs, not the latest full-suite result.
