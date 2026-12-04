# Demo: HaMeR Initialization, Constrained MANO Editing, and Default 2048 Output

2026-09-10. This route is connected as the independent Demo's official photo-editing entry. Integration does not imply natural-hand, contact, or customer visual acceptance. No cloud image generation, remote push, or EXE rebuild.

## Launch and operation

Run `D:/Code/COMP5615-demo-next/Run-D01-Demo.cmd` locally, the official source launcher for this Demo. The integration workspace's old `Run-Demo.cmd` was removed to avoid launching an outdated packaged build; the original project, historical packages, and old EXEs remain.

1. Select a photo with Choose Image, enter manual language/symbol labels, and click **Build editable hand model**.
2. The original MediaPipe editor retains torso, arm, and hand points. Recognition automatically opens Studio, runs local HaMeR in the background, and displays MANO surfaces. Missing models or inference failures are reported without substituting old models or samples.
3. Edit points in the original editor and click **Update 3D preview** in Studio. Points are constraint targets; the model retains standard shape and bone lengths rather than stretching arbitrarily. Updates take seconds and do not rerun inference on mouse movement. Failure retains the previous model with a failure message; old outputs remain stale.
4. Camera dragging changes only the viewing angle; **Use current view** freezes the output camera. After Reset view, use the current view again to change the output camera.
5. **Preview line drawing** generates local structure SVG from current MANO. Only **Generate AI illustration** explicitly submits a cloud request; default size is **2048*2048**, with 1024 optional. Startup, import, editing, and session reopening do not call the image API.
6. **Save editing session** saves complete pose and camera. After reimporting the same photo, use **Resume saved editing session** to open `session.json` in the saved directory, restore, and continue constrained editing without rerunning HaMeR.
7. Switch the current output using SVG / Original PNG buttons and export the displayed result. Pregenerated/external PNGs are always separately labeled and not associated with the current pose.

The original Preview SVG now opens Studio, avoiding silently mapping MANO points back to FPS Arms. The original JSON save button is labeled **Save point targets (JSON)**: it saves point targets, not a complete-pose session. Use Studio to save complete sessions. Pending point targets block session saving, preventing an old model from being saved as a new edit.

## Current technical pipeline

Photo → MediaPipe detection/original editor → HaMeR complete local and global rotations → MANO standard shape → constrained editing from the current complete pose → frozen pose and camera → local structure SVG, or photo + same-state shaded reference + structure reference → Qwen PNG → frozen vectorization → SVG.

- Original HaMeR rotation matrices, predicted shape, and camera data are cached locally. Display uses MANO v1.2, `betas=0`, without 21-point compression/recovery or adding the mean pose twice.
- First import retains HaMeR global/local rotations, fitting only overall orthographic-camera scale and XY translation to palm 2D observations. Each hand gets one fixed overall scale; later edits optimize neither scale nor per-bone scaling.
- This round reuses M01-B MANO loading, asset anatomical axes, rotation conversion, objective, and limits. An independent adapter adds current-pose and depth continuity; only edited finger chains are unlocked, while changed palm targets permit global rotation/XY. Unedited fingers retain their local rotations.
- Equal displacement across a hand uses rigid layout movement; camera changes do not change pose. Rejected M01-B1 collision/combined optimization is not included.
- Editor coordinates are `schema3-signer-right-up-away`: signer's right, up, away from the front viewer. Explicit transforms connect original-image XY and MANO native coordinates; left hands use the validated right-hand prediction followed by mirroring, not right parameters directly in a left model.
- Equal initial wrist depths are only a display convention for unknown inter-hand depth, not a measurement. True relative depth and skin contact remain unsolved. MANO lacks full forearms; wrists are not stretched to fabricate arms, and torso/arms remain in the original skeleton window.
- `native-state.json` saves complete rotations, full solver state, observations/edit targets, camera mapping, layout, model hashes, and diagnostics. `solver-protocol.json` saves the base protocol and adapter code hashes. Recovery does not rely solely on 21 points.

## Acceptance boundaries and known limitations

Edit candidates must be finite and preserve bone lengths; exceeding fixed target-error limits, nonconvergence, increased motion-limit violations, or increased detected cross-region intersections rejects them. The UI reports substantial remaining target error. Retaining an old mesh does not mean the new edit succeeded.

Current error limits are maximum 15 mm and RMS 5 mm at fixed scene scale: engineering limits for approximate editing, not photo measurement accuracy or naturalness guarantees. The small B index-target test still had maximum 7.3 mm residual and is not exact point-by-point dragging. Editing changes only that finger chain; unedited fingers retain complete local rotations.

Initial HaMeR poses may contain existing folds and cross-region intersections and explicitly require inspection. Predictions are not forced into neutral open hands merely to pass limits. Update rejection does not guarantee removal of initial problems.

Intersection checks reuse M01-A: VTK nonadjacent triangle candidates plus independent strict crossing tests, with regions approximated by dominant skin weights. Open wrists, coplanarity, grazing, containment, and adjacent folds may be missed; counts are not penetration depths. Acceptance currently compares cross-region counts and may miss relocated intersections with unchanged counts; it does not test inter-hand collision. No intersection-free claim is justified.

Direct SVG remains a structure diagnostic, without old-model face IDs or palm anchors. Current E folded-finger boundaries remain short/fragmented, approaching fingertips have broken lines, and palm/back cues are insufficient. Qt/browser agreement is not illustration acceptance.

AI defaults to 2048, but local vectorization still uses frozen M02 v04, including 1024 bitmap normalization. Rejected RV/RV1 configurations were not adopted; preserving every native 2048 detail in SVG is not claimed. All output remains `publication_ready=false`; SVG uses real paths and `currentColor`.

## Local resources

Copy `scripts/demo_d01/local-config.example.json` to `.d01.local.json`, or point `D01_CONFIG` at external configuration. Do not commit local configuration, models, photos, or caches.

| Configuration | Actual local source | Purpose |
|---|---|---|
| python | `D:/Code/COMP5615_F13_03/.venv/Scripts/python.exe` | Python 3.11, Qt, renderer |
| native_python | `D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe` | Python3.10、PyTorch、HaMeR/MANO |
| resource_root | `D:/Code/COMP5615_F13_03` | MediaPipe models and Schema |
| hamer_root | `D:/Code/third_party/hamer` | Existing official code and weights |
| mano_models | `D:/Code/mano_v1_2/mano_v1_2/models` | Legally obtained MANO assets |
| hamer_device | `cuda` | Local RTX5070; CPU requires explicit configuration |
| output_root | `D:/Code/COMP5615-demo-next/output/d01` | Routine Demo results and complete prediction cache |
| historical_ah_runs | Original project `output/mano-m01ah/real-v01` | Optional; reused only for exact photo, hand identity, and crop matches |

MANO_RIGHT SHA-256：`45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767`。
HaMeR weights SHA-256: `e5cc06f294d88a92dee24e603480aab04de532b49f0e08200804ee7d90e16f53`.
HaMeR configuration SHA-256: `0e5eeb82752e47dfd01db8e13ccc4c5eba9bf83f53da8285523b8d3e87247aa3`.

Weights are not downloaded automatically. Prepare new machines using `docs/HAMER_SETUP.md` and existing M01-A/AH licensing/environment instructions; all paths above are configurable and need not use the original project directory. Restricted MANO/HaMeR assets are not distributed through Git. Caches record full file hashes and verify official-mesh/full-parameter replay agreement before first write; subsequent reads check file hashes and valid rotations.

Cloud generation still uses the existing Singapore Bailian client and free-quota protection; keys are read only from the secure local environment and never displayed or saved. No new billing verification or cloud generation occurred. Changing default size is not renewed real-2048 generation acceptance.

## Verification and reproduction entry

These files are under workspace `output/d02/`, ignored by Git and stored locally only; document image links require local resources.

| Check | Actual result/evidence |
|---|---|
| Local HaMeR on new photo B | `verify-b/verification.json`: 2 real local forwards for two hands, initial worker about 16.77 seconds; this early coordinate-adapter version is preserved. |
| Final coordinate/edit verification | `verify-b-final/verification.json`: reused prediction cache; complete replay, rigid XYZ displacement, small index XYZ edits, unreachable-target rejection, and copied-session restoration passed. |
| Complete-pose restoration | Every mesh array is exactly equal after save/restore; unedited fingers retain full local rotations; bone lengths and edit scale remain fixed. |
| Actual Qt workflow | `qt-accepted-build/verification/exercise.json`: real E recognition→MANO preview→camera freeze→structure SVG→edit update→offline historical PNG conversion/export/reopen→complete-session save/restore; event loop responded to 91 timer checks. |
| Qt window images | [MANO framebuffer](../../output/d02/qt-accepted-build/verification/03-hand-preview-3d-framebuffer.png), [desktop Studio](../../output/d02/native-studio.jpg). The right side of the desktop image is a labeled external historical G01-B SVG, not a new MANO-generated result. |
| Current MANO SVG | [Actual SVG](../../output/d02/qt-accepted-build/references-64562fcc98a5/structure.svg), [Edge rendering](../../output/d02/mano-svg-browser-check/edge.png). Actual same-color Qt/Edge renders: ink IoU about 0.9875, mean RGB difference about 0.0504; visually inspected, without obvious renderer-specific missing lines. |
| Regression | `regression-final.log`: 93 passed, including old main window, SVG preview, integration, old/new task states, and mocked API failures. After final residual messaging and stale-session save protection, 23 relevant checks passed again, including the new save-protection counterexample. |
| Differentiable edit residual | `gradient-check.json`: directional finite differences versus autograd on the actual asset, maximum difference about 3.78e-9. |
| Final entry check | `final-startup.json`: 2048 default, redirected old SVG entry, hidden old export, and point-target save label. |

The Qt workflow mainly used programmatic controls and file-selection stubs within a real event loop, plus desktop capture to verify actual 3D display; it was not manual customer acceptance. Early OpenGL failure logs from incorrect worker-callback threading remain; scheduling now uses a GUI timer and the final exercise passed. Whole-window capture may miss OpenGL, so actual 3D framebuffers are also saved rather than replaced with synthetic images.

Final B timings (seconds, this machine; not interaction-latency guarantees):

| Operation | Total worker | Constraint solving | Actual mesh intersection checks |
|---|---:|---:|---:|
| Cached import | 6.03 | 0 | 0.80 |
| Complete replay | 2.96 | 0 | 0.80 |
| Rigid layout | 2.86 | 0 | 0.80 |
| Small XYZ edit | 7.79 | 4.49 | 0.78 |
| Unreachable edit (rejected) | 12.72 | 9.06 | 0.79 |

Run from this workspace with the configured UI Python and a new output directory:

```powershell
python -m scripts.demo_d01.verify_mano --photo '<existing local photograph>' --output 'output/d02/verify-new-run'
python -m pytest -q -p no:cacheprovider scripts/demo_d01/test_mano.py scripts/demo_d01/test_state.py scripts/demo_d01/test_offline.py
```

`verify_mano` uses real local models and may run local HaMeR initially, never cloud generation; it is not general acceptance for arbitrary photos. The Qt entry is `python -m scripts.demo_d01.exercise`; set `D01_TEST_IMAGE` and point `D01_CONFIG` to independent test output to avoid reusing historical screenshot directories. `D01_EXERCISE_HOLD=1` keeps the test window open.

## Branch, rollback, and backup

Feature commit `a81c3f44ae5f17eb29199db9ebd7a1d27a5266de` (created locally this round, not pushed). The complete Qt exercise preceded two final messaging/save-protection changes; those received only relevant regression checks, not a fabricated new UI exercise.

Independent branch `integration/demo-hamer-mano`, starting at `c196e74c8a3e0a16d0efd29224c225a6bb99676b`. Original `integration/demo-next` and archive branch remain; no main merge, push, historical experiment changes, or restricted-asset changes.

Use an independent worktree to inspect the pre-change version only when the directory is unused:

```powershell
git worktree add --detach D:/Code/COMP5615-demo-before-mano c196e74c8a3e0a16d0efd29224c225a6bb99676b
```

Configure local resources separately in the new worktree. Do not overwrite current edits with reset or cleanup. Commits exclude `.d01.local.json`, HaMeR/MANO weights, original photos, full predictions, meshes, screenshots, and sessions; these lack off-machine backup. Hash inventories are not backups.


## Photo-selection crash fix (2026-09-10)

Pre-fix version `a138cef`: Windows recorded a `0xc00000fd` stack overflow in Qt6Gui. Selecting the existing 1534×1768 portrait `test/M/BSL M.jpg` through a real file dialog in a 1040×820 window reproduced the crash, exit `-1073741571`; maximized windows could open it. Disabling only photo preview eliminated the crash for the same file/window.

The root cause was `ImagePreview`'s vertical Expanding policy using the scaled QLabel image's size hint, creating circular layout feedback with the scroll container. The minimal fix ignores image size hints on both axes while preserving minimum display size and stretch ratios. Original images, aspect ratio, and resizing remain; the file dialog was not bypassed and model/generation settings were unchanged.

Verification:

- Same file and 1040×820 window selected successfully after the fix; real MediaPipe and local HaMeR then completed a MANO preview, still defaulting to 2048. No cloud request.
- New isolated-process test `scripts/demo_d01/test_photo_selection.py` uses a real Qt file dialog for portrait/landscape, Chinese filenames, four successive window sizes, and cancellation: 1 passed. ML/3D assets are isolated to prevent native crashes from interrupting the entire test process.
- 114 original-window, widget, SVG-preview, integration, and Demo-state regressions passed. VTK context-cleanup warnings remain on exit, code 0; this must not be described as entirely clean graphics logs.
- Native desktop capture shows `M_ (2).JPG` correctly in the actual window. The new full exercise used `BSL M.jpg` above; the two records are not the same photo.

Local evidence: `output/d02/image-selection-crash/`: `before-small.log`, `no-preview.log`, `after-policy.log`, `regression.log`, `end-to-end.json`, and `end-to-end-mesh.png`. An early driver timed out by opening a modal dialog within the same timer; independent scheduling fixed the driver, not the app. Caught COM exceptions are recorded separately from this stack overflow; the word “fatal” does not determine exit outcomes.

Rerun `python -m pytest -q -p no:cacheprovider scripts/demo_d01/test_photo_selection.py` in this workspace using configured UI Python and project import paths. Original failure logs, diagnostics, and screenshots remain local, uncommitted/unpushed. Restart the same `Run-D01-Demo.cmd` to load the fix; the old EXE was not rebuilt.


## No-hand-detected error-message fix (2026-09-10)

Original logs for user task `output/d01/detection-41345c46ccca/` show MediaPipe ran normally but detected neither hand in `B- (2).JPG`; processing raised `NO_HAND_DETECTED`. The 380×167 photo has blurry hands and strong highlights, but appearance alone does not uniquely explain detection failure. The subprocess adapter rewrote all nonzero exits as `INFERENCE_FAILED` and left queued status, misleadingly suggesting program failure. This was not the Qt stack overflow and had not reached HaMeR.

Fixed `scripts/demo_d01/inference.py`: the detection subprocess writes structured errors and running/failed/complete states; the parent retains specific error codes, stages, and sources. Native crashes, unknown failures, and timeouts remain separately reported, without automatic retry or substitute skeletons. MediaPipe thresholds, HaMeR, MANO, and image-generation settings were unchanged.

Real rerun: the same `B- (2).JPG` still returns NO_HAND_DETECTED; `B_.JPG` detects both hands with labeled default body data. The real Qt window first shows “No hand was detected. Choose a clearer image.” and stays usable, then changing to B_.JPG reaches MANO preview at default 2048. No manual hand-box entry exists, so the first photo still cannot automatically generate a hand model; better messaging is not improved recognition.

13 error/state checks and 65 original-main-window checks passed. Real-model/Qt evidence: `output/d02/detection-error/verification.json`, `ui-verification.json`, `ui-no-hand.png`, `ui-recovered-mano.png`; original failures remain untouched. No cloud requests; photos, parameters, and images remain local only. Restart the source Demo for new messages; no EXE rebuild.


## Current result area simplification (2026-09-10)

At the user's request, removed the historical-result dropdown and stopped reading/updating `result-history.json`. Preview retains only the latest operation's SVG and original PNG, without accumulating repeated formats. New results replace old UI results; changing photos clears preview. Pose/camera changes for the same photo still mark old outputs stale.

Late or no-longer-awaited background tasks do not enter current preview; internal shaded references no longer mix into user results. Two explicit buttons switch current PNG/SVG; export targets the displayed file. Opening offline files remains explicit, without automatic restoration. Historical outputs, request recovery records, and experiments were not deleted; this is not disk cleanup or backup deletion.

27 state/result regressions passed. Actual offline Qt exercise covered selection, MANO, direct SVG, current PNG/SVG switching, export/reopen, theme, and resizing; default 2048, 0 cloud calls. An old-SVG history index planted before startup left the UI empty and remained unchanged afterward. Local unuploaded evidence: `output/d02/current-results-ui/`. Reproduction remains `scripts.demo_d01.exercise`; new rules are checked by `scripts/demo_d01/test_current_results.py`.


## Centered hand model and independent rotation control (2026-09-10)

The user reported off-screen models after skeleton updates. Root cause: `show_mesh` reused old camera center, position, and scale when a preview existed, while `home_camera` initialized only once; new geometry could be off-center and reset returned to the old center. New interaction requirements replace the old preserve-view-on-update policy; pose, standard shape, and solver are unchanged.

Every successful load/update reframes using the joint bounding-box center of all hand vertices, following the Schema front-view convention (camera at negative Z, Y up). It does not force each palm toward the camera; relative layout, gesture, and bone lengths remain. Orthographic framing accommodates viewport aspect and square output, with margins and horizontal space for vertical-axis rotation. Reset view recalculates front-centered framing from current geometry/viewport, not the old model center.

Added Rotate model, 0–360°, changing viewing direction around the hand group's center. Left/middle/right mouse dragging, including Shift/Ctrl, now pans within the viewport; wheel zoom remains. Rotation preserves screen pan and zoom without drifting around an old focal point. Sliders, drag, and reset do not alter skeleton, mesh, or frozen output camera; Use current view updates output, with PNG/SVG stale marking retained. Successful model updates reset the slider to 0°.

Verification: 22 camera/state/MANO-boundary/current-result checks passed. An actual Qt/VTK exercise used existing E geometry: mouse events confirmed pan-only behavior; 0/90/180/270/360° rotation; reset; reloading a diagnostic mesh translated by 1, 2, 0.5 meters confirmed the new center; small-window/dark-theme display worked. Original mesh hash remained unchanged. Window grabs may show black OpenGL regions, so actual VTK framebuffers were separately saved rather than claiming black captures as valid model images.

The full offline flow passed again: real recognition, HaMeR/MANO, skeleton edits/updates, slider view selection/freeze, direct SVG, local PNG vectorization, export/reopen, theme/resizing, and complete-pose save/restore. Default 2048, 85 event-loop checks, 0 real API calls. This is not acceptance of local model shape or gesture naturalness.

Reproduce with configured UI Python: `python -m pytest -q -p no:cacheprovider scripts/demo_d01/test_view_camera.py scripts/demo_d01/test_current_results.py scripts/demo_d01/test_mano.py scripts/demo_d01/test_state.py`. Camera exercise: `python -m scripts.demo_d01.exercise_camera --mesh <existing-preview-directory>/meshes.npz --out <new-local-verification-directory>`; full flow remains `scripts.demo_d01.exercise`, with `D01_MANO_SESSION_CHECK=1` for session restoration.

Evidence: `output/d02/view-controls/` (camera records, actual framebuffers/UI images) and `output/d02/view-controls-flow/verification/` (full exercise/exported.svg). Restricted derivative outputs are ignored and local only; no upload or off-machine-backup claim. Code committed locally on `integration/demo-hamer-mano`, not pushed. Restart workspace `Run-D01-Demo.cmd`; no EXE rebuild.


## Left-panel rotation bar and delayed sinking fix (2026-09-10)

The rotation bar is now a child of the left hand-model panel, below its 3D view; it follows that panel's width instead of spanning SVG results. Existing 0–360° rotation, drag-pan, and wheel-zoom remain.

Sinking was neither physics animation nor camera behavior. In exact failure `output/d01/preview-2de3d72f67b4/`, skeleton JSON declares a hip-midpoint origin; initial right/left wrist Y is 0.389761/0.370239 m. The HaMeR adapter instead formed scene_points around photo center with fixed photo width 0.5 m; `synchronized_skeleton` directly wrote these to body wrists, producing −0.073846/−0.111741 m. This happened when background modeling completed, explaining initially correct positions followed by sinking. Old coordinates also enlarged inter-hand distance. Camera centering cannot fix these data.

First import now creates an explicit photo-to-editor-world transform: both hands share one positive scale and XY translation; separated wrists use least-squares wrist-distance calibration, while a single hand or nearly coincident wrists use median wrist-to-MCP projected length. Original wrist Z is retained as a layout convention, not true inter-hand depth. Complete local rotations, betas, and native meshes remain; no per-bone scaling. Slight wrist-direction differences retain traceable calibration residuals rather than rotating gestures or stretching each hand to eliminate them.

`native-state.json` saves scene_origin_xy_m, pixel_scale, and scene_alignment; replay, inverse edit-coordinate conversion, whole-hand movement, and session recovery use the same transform without re-estimating scale. Old sessions missing these fields retain old coordinates to avoid silently migrating edits; fix previously sunken imports by restarting/reimporting the photo, not restoring an old erroneous session. Historical failures remain.

Exact B rerun reused verified HaMeR cache without new inference/cloud calls: common scale 0.5111149729, XY origin approximately (0.001791, 0.427428) m; new right/left wrist Y 0.389684/0.370316 m, each about 0.077 mm from input in 3D. Complete pose x and hand_pose remain elementwise identical. Original/old-sync/new-sync skeleton images at fixed camera directly show sinking removed, without camera/scale tricks. Translating both hands by (0.01, 0.02, 0.03) m also preserves complete rotations/scale and gives correct positions.

Verification: 27 coordinate/camera/MANO-boundary/state/result checks passed; actual Qt mouse/rotation tests also assert the bar belongs to the left panel, sits below its view, and is shorter than the window. E offline flow covered import, background synchronization, point edits, SVG, save/reopen, and full-pose recovery; wrist midpoint stays fixed, with approximately 0.9 mm single-wrist calibration residual recorded. Naturalness and cross-hand contact still require review.

Local evidence: `output/d02/world-alignment-b/` contains comparison.json and skeleton-01-original.png, skeleton-02-before.png, skeleton-03-fixed.png; `output/d02/world-alignment-b-layout/` checks whole-hand movement; `output/d02/world-alignment-flow/verification/` records the Qt flow; `output/d02/compact-view-controls/` contains layout/VTK framebuffers. Black OpenGL window-grab regions are capture limitations; separate framebuffers verify models. Photos/derivatives are ignored and unuploaded; hashes are not backups.

Code checks: `python -m pytest -q -p no:cacheprovider scripts/demo_d01/test_scene_alignment.py scripts/demo_d01/test_mano.py scripts/demo_d01/test_state.py scripts/demo_d01/test_view_camera.py scripts/demo_d01/test_current_results.py`. UI reruns use exercise/exercise_camera with new output directories. Local commits on integration/demo-hamer-mano, no push; restart Run-D01-Demo.cmd, no old-EXE rebuild.


## Vertical rotation, loading animation, and AI entry (2026-09-10)

Added a vertical Tilt 0–360° slider to the right of the left model panel; bottom horizontal rotation remains. Camera direction and view_up are computed together to avoid undefined orientation at 90°/270° when sight and up align; pan/zoom remain. Update and Reset view zero both sliders. Pose, bone lengths, and mesh are unchanged.

While modeling runs, the left preview switches to a spinning ring and prominent Generating 3D hand model message, without fake percentages; background process/editor continue. Completion/failure restores preview, retaining the previous valid model on failure. The animation timer stops when leaving the loading page. Actual Qt verification confirms loading is visible during work and switches back afterward.

AI previously required a manually maintained quota JSON valid within 24 hours and inherited the early two-image cumulative budget. The user authorized access after personally checking allowance. Automatic approval rejected an initial proposal to permanently remove quota/upload authorization; the final design uses specific per-request image consent, not permanent upload permission: Generate prepares references offline, then shows photo/shaded/structure inputs, service domain/model/size. Clicking “I checked allowance and free-only — Generate” confirms quota and server Free Quota Only, authorizing one image for this payload. Cancel sends nothing.

Confirmation binds input version, three image hashes, prompt/config, then the actual request fingerprint. Changed configuration/input is rejected. Background checks retain credentials, region, validity, and user-confirmed free-only protection; the app does not query actual server balance/protection, so local confirmation is not billing evidence. Singapore comes from explicit project configuration; conflicting region environment fails rather than guessing location. Demo permits one explicitly authorized request at a time without the historical two-image cumulative block. Cross-restart fingerprint deduplication, rate-limit cooldown, no automatic POST retry after timeout, download recovery, and no paid model/region fallback remain. Historical G01-B without per-payload consent retains its original cumulative cap; frozen settings/results are unchanged. Valid quota files for saved tasks can still be checked through the original path.

0 real generation calls this round. Only local key presence and region consistency were checked and passed; no secrets printed or balances queried. 39 relevant checks passed, with one unrelated old-model geometry case not run; historical G01-B/new consent checks totaled 21 passes, including 3 repeated across batches. Mock requests verified three separately authorized payloads, duplicate rejection, incorrect-input consent rejection, retained credential/region/free-only limits, and no repeat POST after failure. The actual consent dialog was shown and cancellation/test-driver acceptance verified without generation.

Real offline Qt flow covered selection, background model/loading, edit updates, line drawing, local vectorization, export, themes/resizing, and complete-pose save/restore. Local evidence: `output/d02/vertical-loading/` and `output/d02/vertical-loading-flow/verification/`, including animation frames, consent dialog, VTK framebuffer, and records. Images, output, and original models are not in Git and remain local; no billing query or real-AI/zero-bill acceptance claim.

Restart Run-D01-Demo.cmd. Default remains 2048×2048; a request occurs only after explicit consent for that upload. Code is locally committed on integration/demo-hamer-mano, not pushed.


## Right-side AI/SVG loading and PNG-only failure explanation (2026-09-10)

The result area reuses the spinning ring with actual stages: Preparing reference images / Generating AI illustration / Converting PNG to SVG / Retrieving saved AI result. Only after PNG download and persisted vectorizing state does the UI show local conversion, without fake percentages. Format switching/export are temporarily disabled to avoid treating old results as new; completion restores current results, while failure/late/stopped-wait states restore existing viewable ones. The ring timer stops on exit.

Flow: Generate AI illustration → original PNG → automatic local vectorization → SVG. Success displays SVG by default and explains selecting SVG then Export current result. “Retry current PNG → SVG locally” becomes “Convert current PNG to SVG”; it converts saved PNG only, without another AI call. Vectorize saved PNG selects another disk PNG.

Actual user task `output/d01/generate-0f71cfeac620/` records HTTP 200, 2048×2048, image_count=1, post_attempts=1, and saved PNG. Frozen M02 v04 component/hole/identity checks rejected vectorization, so no final.svg. Local retry `trace-55acb673d6aa` on the same image was also rejected; generic Task failed obscured PNG/SVG status. Rejection now has a specific type: generation and local conversion retain PNG and return png_ready_vector_failed/structure_rejected, explaining that PNG is exportable, identical conversion may fail again, and another AI call is unnecessary. Frozen vectorizer, thresholds, and acceptance remain; candidates/old SVGs do not impersonate final output.

Offline replay of the same PNG at `output/d02/ai-result-loading/offline-replay/trace-915741618923/` remains structurally rejected with unchanged input hash. This proves neither a semantically wrong hole nor repaired vectorization; the input requires separate diagnostics. Historical generation/failure files were not overwritten.

`exercise_result_loading` uses actual Qt windows and mocked task states to check the right ring, generation→vectorization transition, PNG-only failure, display of an existing valid SVG, and old-result restoration. The success test uses another previously valid SVG to test UI only, not claim a result for the failed PNG. Screenshots/checks.json are under `output/d02/ai-result-loading/`; black OpenGL grabs remain a known capture issue, while the ring is actual Qt UI. Relevant state/result/mocked-API checks passed; no real AI calls. Images/models/output remain ignored and local only.

Reproduce: `python -m scripts.demo_d01.exercise_result_loading --png <existing-PNG> --svg <existing-valid-SVG> --mesh <existing-meshes.npz> --out <new-local-directory>`. Local commit, no push; restart Run-D01-Demo.cmd. This image can export as PNG; disabled SVG means conversion failed, not that repeated AI generation is necessary.

## Generate the hand model after manual skeleton confirmation (2026-09-10)

Added a blue “Confirm and generate 3D preview” button at the main page's lower right, matching the left primary button. Detection stays in the skeleton editor; the existing 500 ms timer only updates button availability and no longer opens Studio or starts HaMeR. Confirmation freezes current edited targets, opens Studio, and updates the model; disabled while busy to prevent duplicates.

Previously first import used only photo-predicted local pose and could not fully reflect finger edits before confirmation. First confirmation now saves raw detections and current targets: if edited, it privately builds full HaMeR pose then reuses MANO constrained editing. Whole-hand movement preserves local pose; single-point changes are explicit targets, with initialization continuity for unedited points. initial-edit-intent.json records provenance; the private seed is never displayed as the edited result. Constraint failure remains explicit; arbitrary reachability is not guaranteed and bone lengths/thresholds are unchanged.

Verification: 22 relevant tests passed for target propagation, rigid movement, missing hands, states, and coordinates. A real offline Qt exercise used existing E, moved the left wrist 10 mm after detection, waited 2 seconds to verify no automatic Studio/skeleton change, then clicked confirmation and completed updates, further edits, SVG export, themes/resizing, and complete-session save/restore. The English button fully displays at 1040 px width. 0 real API calls.

Local evidence: output/d02/confirm-preview-flow/verification/exercise.json and adjacent screenshots; complete models/edit intent are in that experiment output. Code checks: python -m pytest -q -p no:cacheprovider scripts/demo_d01/test_initial_edits.py scripts/demo_d01/test_mano.py scripts/demo_d01/test_state.py scripts/demo_d01/test_scene_alignment.py. Actual exercise remains scripts.demo_d01.exercise; D01_PRECONFIRM_EDIT=1 enables preconfirmation edits and requires local resources/independent output.

Images, complete poses, and outputs are ignored, local only, with no off-machine backup. Local commit, no push. Restart Run-D01-Demo.cmd; no EXE rebuild.

## Preserved skeleton targets and current-view line drawing (2026-09-10)

The user reported MediaPipe fingertips separating again after modeling. Root cause: Studio.finished wrote MANO scene_points back to JointEditSession and body wrists; the detector was not rerunning. Removed this automatic writeback: original/confirmed skeleton targets and complete MANO pose are saved separately; displaying a model neither adds edit history nor changes targets. The model may still differ from targets; this is not completed two-hand contact solving.

Later edits compare last-confirmed targets with current targets and apply only explicit user displacement to the complete pose, preserving model continuity elsewhere; rigid hand movement leaves local rotations unchanged. Inherent MediaPipe/HaMeR differences are not treated as fresh user edits. edit-intent.json records both targets and conversion; editor-target-residuals.json separately records per-point model-versus-editor residuals. Preconfirmation edits retain prior rules. Shape, bone lengths, constraints, tolerances, and intersection acceptance are unchanged.

Initial verification found that merely stopping writeback while constraining subsequent 2 mm edits to absolute MediaPipe points caused E to exceed existing tolerances and reject; evidence remains in output/d02/preserved-targets-current-view/. With incremental adaptation, the full exercise passed in output/d02/preserved-targets-current-view-v2/, without relaxed thresholds. Existing large model/skeleton offsets remain explicit; this is not naturalness or exact-gesture acceptance.

New editing sessions contain independent targets and hashes; recovery restores both targets and complete models, checking elementwise mesh equality. Old sessions containing only model joints retain that historical content on explicit restore; missing original MediaPipe targets cannot be invented. Historical files are unchanged.

Preview line drawing now captures the camera at click time, including horizontal/vertical rotation, pan, and zoom; Use current view is unnecessary. Result identity compares the current viewing camera; further movement marks results stale, and old-camera background results cannot replace current ones. AI references use the same mechanism, but no AI call occurred. Tasks still freeze actual camera and square canvas; nonsquare preview margins may differ from output.

Actual Qt exercise covered E detection, preconfirmation 10 mm left-wrist movement, unchanged skeleton after confirmation, 2 mm incremental finger edit, model update, SVG, theme/resize, and complete-session save/restore. Direct line preview at 25°/18° matched the request camera; further rotation marked results stale. Reused user B cache output/d01/preview-6f45f224ff46 at screenshot angles 227°/248° to generate real SVG: output/d02/preserved-targets-b-large-angle/verification.json records mesh hash, camera, and result; actual Qt SVG/framebuffer orientations agree. No reinference, generation request, or mesh/skeleton changes for B; internal SVG gaps remain and artistic acceptance is not claimed.

Main reproduction: configure independent D01_CONFIG output, D01_TEST_IMAGE, D01_PRECONFIRM_EDIT=1, D01_MANO_SESSION_CHECK=1; run python -m scripts.demo_d01.exercise. Unit checks cover no writeback, incremental targets, original coordinates/camera, late results, and duplicates. All experiment images/inputs/models remain ignored locally without off-machine backup. Local commit, no push/API call; restart Run-D01-Demo.cmd.

## User rejected separate skeleton/model editing; synchronization restored (2026-09-10)

User testing showed that 74260db preserved MediaPipe points without improving model fit, leaving two differing views that hindered editing. This interaction is rejected; earlier tests verified implementation, not user acceptance. Under authorized rollback, restored 796dab7's post-model skeleton synchronization, later full-pose editing, and session recovery without rewriting history or failure evidence. mano_bridge.py, initial_edits.py, and related original tests match 796dab7.

Retained the independently useful 74260db camera fix: Preview line drawing uses click-time current view and marks old results stale after changes. Manual confirmation before Studio, both rotation sliders, loading animation, and 2048 also remain. After successful updates, the main editor displays fitted-model joints for further adjustment; this does not guarantee initial photo contact, pull hands together, or change bone lengths/contact solving.

Verification remains scripts.demo_d01.exercise, now checking all 21 points per hand against native-state.json scene_points elementwise on initial modeling, subsequent edits, and save/restore, while retaining no preconfirmation automatic changes and current-camera line checks. Independent evidence: output/d02/restore-synchronized-editing/; 35 relevant unit checks passed. Ignored local-only outputs; no AI/push. Restart Run-D01-Demo.cmd; no EXE rebuild.

## Repeated PNG-to-SVG failure diagnosis and repair (2026-09-10)

Both current generate-463b0f568f35 and previous generate-0f71cfeac620 saved 2048 PNGs successfully (historical HTTP 200); failure was offline vectorization, not AI/credentials. Original SHA-256 values are ac818de61c9c0283bed5513ac5cad5d8ee84daf5f400ff941c872ae71b5448bb and 0e9023507ac5eb2a77f2ea2b3820c68d644579231645826c8672c2145b1ea058. Originals and failed outputs remain.

Frozen M02 v04 normalizes to 1024, estimates grayscale boundaries, and fits curves. The first two smooth attempts changed holes 17→18 and 44→45 respectively, with foreground components unchanged at 4 and 2 and none lost. BG4 identity matching shows a white region split into a 1-pixel hole, not a new-finger judgment: normalized coordinates (584, 468) for current and (183, 289) for previous. Coordinates are diagnostic only. The default threshold 200 versus boundary isovalue 128 was tested as a single factor; changing to 200 rescued only one image and added more microholes to the old image, so was rejected.

The third zero-smoothing attempt emitted about 11690/17423 C commands and rendered blank in default Qt. Enabling AssumeTrustedSource only in diagnostics restored nonempty rendering, confirming default complexity protection involvement. Production neither disables Qt protection nor relaxes structure checks; privileged rendering is not application compatibility.

Demo adds independent demo-m02-v04-boundary-recovery-v1. Original M02 code/config remain frozen and passing originals are preferred. If smoothing rejects, first verify conservative polygon boundaries pass, then restore candidate smooth curves one boundary at a time. Every combination uses default Qt rendering to check FG8/BG4 counts and bidirectional identity, preventing merging, splitting, and hole swaps; even a new 1-pixel hole rejects. Passing curves remain; failed boundaries use conservative output. No global line deletion, morphology, embedded PNG, or rejected RV1 algorithm. Original rejection records persist alongside actual fallback paths/version/limits. Excess components or unverifiable candidates still fail.

| Saved PNG | New result | Additional conservative treatment versus original candidate | Total conversion time |
|---|---|---|---|
| Current 463b0f568f35 | Actual SVG passes, 4 components/17 holes | 1 boundary; another 8 were already small conservative boundaries | 4.39 seconds |
| Previous 0f71cfeac620 | Actual SVG passes, 2 components/44 holes | 1 boundary; another 30 were already small conservative boundaries | 5.60 seconds |
| Historical G01-B E | Original v04 passes directly; geometry matches old output path by path | No new fallback | 1.75 seconds |
| Historical G01-B F | Original v04 passes directly; geometry matches old output path by path | No new fallback | 1.72 seconds |

25 structure/state/mocked-failure checks passed; 1 unrelated old-model geometry check not run. Actual Qt Convert current PNG to SVG performed background conversion, preview, export/reopen, and dark display for the current PNG. Offline finish_download replay of a downloaded historical response also passed automatic PNG→SVG completion. 0 real API calls. Edge/default Qt displayed all four, with currentColor inheritance verified; transparency/hole interiors were additionally checked on both formerly failing images. Antialiasing differs; pixel identity is not claimed.

Evidence: output/d02/vectorization-repair/final-verification/verification.json, frozen-path-regression.json, transparency.json record main checks; ui/verification.json and ui/exported.svg are actual button/export results; downloaded-replay/ records automatic completion replay. Early integrated/ and consistent-boundary/ remain diagnostic, not substituted final outputs. Black OpenGL screenshots do not imply a 3D-display fix; UI verification here concerns local SVG conversion.

Reproduce: python -m scripts.demo_d01.exercise_vectorization --image <saved-PNG> --image <another-PNG> --output <new-directory> --browser. Core changes are scripts/demo_d01/vectorization.py and worker/generation adapters. Open old PNGs in the new Demo, click Convert current PNG to SVG without generating again; on success select SVG and Export current result.

Limits: conservative treatment applies to a whole closed boundary, not hand-tracing a single pixel, and may look polygonal when enlarged. This repairs usable SVG export/failure handling, not illustration/gesture acceptance. Existing 1024 normalization remains, so full native-2048 preservation is not claimed; geometry/topology checks cover that fixed representation, not every viewing size or arbitrary image. currentColor and publication_ready=false remain.

Code committed locally, not pushed. Output, PNG, screenshots, and SVG are ignored and local only, not off-machine backups. Skeleton synchronization, model, camera, and AI authorization rules are unchanged.

## Demo v0.2.12 — skeleton camera sliders

The main D01 skeleton view adds a bottom horizontal 0–360° slider and right vertical 0–360° slider. Only camera changes, not observations, shape, bone lengths, or solving. Reuses Studio orbit_camera math; preserves skeleton front framing, projection, and zoom rules. New skeleton/Reset Camera zero both; edit refresh preserves camera/angles.

Browse dragging now pans on screen; wheel zoom remains. Edit joints left-drag is still handled by the original filter, right-drag pans; no unrepresented mouse rotation remains. Controls stay within the skeleton area. Changes are limited to the independent Demo subclass; old production SkeletonView is unchanged.

Actual offline Qt/VTK checks used output/d01/preview-6f45f224ff46/targets: full slider rotation/poles, mouse pan without rotation, unchanged skeleton on camera operation, view retained during edits, actual left-drag joints, edit-mode right-pan, mode switching, reset/new-skeleton zeroing passed. 9 existing camera-math tests passed; light/dark and 1040×820 checks completed. Independent VTK framebuffers verified actual skeletons despite potentially black OpenGL window grabs; screenshots do not represent rerun detection. No inference or generation API calls.

Reproduce: python -m scripts.demo_d01.exercise_skeleton_camera --targets <cached-targets-directory> --out <new-output-directory>. Evidence: output/d02/skeleton-camera-controls/, including checks.json and actual framebuffers; ignored local output without off-machine backup. Local commit, no push; restart Run-D01-Demo.cmd.


## Official launcher consolidation

Run-D01-Demo.cmd is the official Demo entry, reading existing local configuration via scripts/demo_d01/launch.ps1 and running scripts.demo_d01.app. Removed integration-branch Run-Demo.cmd, which only invoked scripts/run_packaged_demo.ps1 for the old package without these updates. Old packages, evidence, Run-Source-Demo.cmd, and original archive workspace remain. README distinguishes current entry and historical packages; old launcher names remain in historical records. Local commit, not pushed.
