# D01 — Independent Demo Integration and Operating Instructions

> Subsequent entry-point change: HaMeR + MANO is now connected to the independent Demo photo-editing flow, with generation defaulting to 2048. See [current instructions](DEMO_HAMER_MANO_PHOTO_EDITING_2026-09-10.md). The following preserves historical behavior and verification scope at D01 completion.

2026-09-10. Source integration and an offline operating exercise are complete; this does not constitute customer visual acceptance or real AI end-to-end acceptance.

## Start the demonstration

On this machine, double-click **`D:/Code/COMP5615-demo-next/Run-D01-Demo.cmd`**.
This is the official source entry point for this Demo. The current integration branch removed `Run-Demo.cmd`, which launched the old packaged build; old EXEs and packages remain, and no new package was built. The rest of this document records initial D01 behavior; see the [latest Demo record](DEMO_HAMER_MANO_PHOTO_EDITING_2026-09-10.md) for current interaction.
Local resource configuration is in this workspace's `.d01.local.json` (ignored, not in Git).

1. Import a photo with Choose Image, enter language and symbol, and click Generate 3D Skeleton.
2. Inspect torso, arms, and hand joints in the original editor; Edit joints, coordinate inputs, Undo, Reset, Swap, and Save Reviewed Version remain.
3. Open the independent workspace with Open 3D Illustration Studio at the top (or Ctrl+Shift+I); click Update 3D preview.
4. Drag to view and zoom; **Use current view** freezes the output camera. Reset view resets only the viewing camera; use Use current view again to change output.
5. Preview line drawing outputs local structure lines. Generate AI illustration is a separate explicit action: current photo + current frozen shaded hand model + structure image → Bailian PNG → local SVG.
6. Switch among shaded references, direct SVG, original PNG, and vector SVG in the result list; Export selected result exports original files and a provenance manifest. Preview recoloring does not overwrite the original SVG.

The original editor's old Preview SVG still uses its original flow; Preview line drawing in the new workspace is associated with the new hand preview. Their names and uses differ; the old button's output is not presented as output from the current mesh in the new workspace.

## Connected features and explicit limitations

| Area | Actual behavior in this phase |
|---|---|
| Recognition and original editor | Original MediaPipe flow and 50-point structure retained; recognition runs in a subprocess, while the original editor loads and edits. Failures do not create substitute data; detector fallbacks such as body default are explicitly labeled. |
| Hand preview | Continues to use FPS Arms V1 from active_asset.json. Reuses full-pose FK, bound metacarpal offsets, and skinning; one overall scale is determined per hand at first import, with no per-bone stretching during later edits. |
| Pose quality | This is a direction-driven approximate preview, **not a new constrained solver**. Fixed bone lengths do not establish anatomical constraints or valid contact. Maximum E target offset here was about 29.2 mm; contact is not approved. |
| Edit failure | Unsupported or degenerate targets reject the update; the previous valid mesh remains with a failure message. It is not labeled as a result for the new target. |
| Layout | Uses existing wrists and whole-hand movement semantics; no free mesh-vertex editing. Torso/arms remain in the skeleton editor; the hand window shows both hands and the asset's short forearms, without fabricating long MANO forearms. |
| Camera and versions | Initial viewing camera inherits the skeleton editor; gesture updates do not automatically reset viewing/output cameras. Free viewing and frozen output are separate; changing targets, frozen camera, or output size marks old results stale. |
| Deterministic SVG | Shaded and structure images share mesh, orthographic camera, and layout; local depth filtering directly exports visible path fragments without clipPath. No old-topology palm/nail anchors or generic invented-detail fallback. |
| MANO | Read-only experimental window for saved complete MANO poses only. Displays cached surfaces and checks full-parameter fields; unrelated to the currently imported photo, no arbitrary 21-point edits, no HaMeR call, and no rejected B1 collision optimization. |
| AI | Client, current-state reference preparation, background requests, downloading, PNG retention, and vectorization are wired up; **no real request in this round**. Mocked interface tests do not establish account or real generation end-to-end acceptance. |
| Vectorization | Frozen M02 `trace-v04.json` / `m02-arclength-isophote-cubic-v04`, including existing 1024 bitmap normalization. 2048 is only a generation-size option; RV/RV1 were not silently adopted, and preservation of all native 2048 samples is not claimed. |
| Offline samples | Open pregenerated sample explicitly labels results pregenerated/external; it does not associate an unrelated 3D pose. Retry selected PNG → SVG performs local conversion only. |
| Saving | Original SVG/PNG files and manifest; no new JPEG support. SVG retains currentColor, publication_ready=false, and real paths without embedded PNG. Historical results can be read after restart; missing files produce a message. |

Video recognition, arbitrary MANO editing, two-hand contact solving, polished illustration guarantees, and a new installer are not connected.

## Local resources and new-machine preparation

Copy `scripts/demo_d01/local-config.example.json` to workspace `.d01.local.json` and fill in actual paths; D01_CONFIG may point to external configuration and D01_PYTHON may select Python.

- `python`: Python 3.11 environment. This machine reuses the original project's `.venv/Scripts/python.exe`; the environment is not copied.
- `resource_root`: directory containing `models/hand_landmarker.task`, `models/pose_landmarker_full.task`, and `schemas/schema3.0/{body,hand}.schema.json`. It may be a separately prepared, legally obtained resource directory, not necessarily the original development directory.
- `output_root`: locally writable result directory.
- `demo_png`: optional existing generated PNG authorized for local use.
- `mano_pose`: optional NPZ containing raw_vertices, faces, hand_pose, global_orient, and betas; the read-only entry reports when missing.
- `quota_confirmation`: optional path to a local confirmation file filled in only after manually verifying account entitlements. The example is invalid by default and cannot directly enable calls.

Prepare the environment using the original repository documentation first. D01-tested additional/relevant versions are listed in `scripts/demo_d01/requirements-tested.txt`; this neither downloads models nor fully locks the environment. Do not add restricted MANO/HaMeR assets to Git.

Local external resources were referenced without copying all output:

| Resource | Source/local location | SHA-256 |
|---|---|---|
| Hand task | Original project `models/hand_landmarker.task` | fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1 |
| Pose task | Original project `models/pose_landmarker_full.task` | 4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad |
| Pregenerated PNG | Original project `output/g01b/deliverables/E_05/candidate.png` | 540eb3b2926c97625543ae413d496dbf4f25574f07b0033a070bd31d7f9e361d |
| Read-only MANO cache | Original project `output/mano-m02/frozen-v01/open/input.npz` | e8688d17bd9c879c80309c3f819f7e0fe98a94c9df60e70f233ba65291d31643 |

The source photo is E- (2).JPG from the existing BSL dataset, hash a0d1b7c49a23c4900435df4c42b336107a5eb3a313ed2a847cb92e1c21c7ff1b. No photos, caches, weights, or renderings were uploaded. Complete local resource inventory: `output/d01/verification/local-resources.json`.

## Cost, background work, and recovery

Read DASHSCOPE_API_KEY only from the process/current-user environment, supporting the existing local spelling DASHCOPE_API_KEY. Never write keys into configuration templates, UI, logs, Git, or manifests. DASHSCOPE_REGION must explicitly be singapore, matching the frozen model configuration.

Reuse the G01-B client without changing model/region/provider. It requires an account confirmation file recording region, exact model, remaining quota, and effective server-side Free Quota Only, retaining that client's existing 24-hour confirmation window; D01 adds no time limit. The old “98 images” statement is not permanent entitlement, and real POSTs must not probe billing. This machine currently has no valid confirmation file; the AI button refuses locally.

- One image per click; persistent request registration permits at most two images. Repeated clicks, restart, or ambiguous timeouts do not automatically resend POSTs.
- Timeouts retain identifiers (if returned by the server) and unknown status. The synchronous interface is not disguised as a task-query API; unknown outcomes require registry and server-console verification.
- Check last AI request / resume download resumes GET downloads only for records with confirmed generation success; unknown/rejected states do not retry generation.
- Stop waiting stops current local waiting while the background still saves results; it does not claim server cancellation or waived usage.
- Closing the main window waits for existing tasks to save results; it does not kill QProcess and silently resend.
- Successful PNGs remain when SVG fails; local vectorization can be retried separately.
- Results arriving after target/output-camera changes are saved only to history and cannot overwrite current state; version changes during reference preparation stop subsequent AI submission.

Minimum real end-to-end acceptance plan: reverify free entitlements and quota-only enforcement for the specified Singapore model, then separately authorize one 1024 candidate using the current frozen photo/shaded/structure triplet. D01 did not execute this, inspect billing, or claim a zero bill.

## Verification and actual evidence

2026-09-10 verification: 71 original UI/SVG checks plus 16 D01 risk checks, **87 passed / 32.92 s**; after improving error messages, D01 risk checks increased to 17, all passing (2.03 s), followed by another passing camera exercise. D01 lint passed. Coverage includes mocked success, authentication rejection, rate limiting, quota rejection, unknown timeout, download failure, PNG success/vectorization failure, duplicate requests, late results, close-wait behavior, fixed bone lengths, and complete-pose recovery. All API responses were mocked.

The offline Qt exercise actually ran photo recognition → 3D mesh → frozen view → structure SVG → left-index target moved 2 mm → stale result marking → fixed-scale update → vectorization of an existing real PNG → export/reopen → light/dark themes/window resizing → read-only MANO cache display. 48 main-event-loop ticks continued; expensive computation was not started on every mouse move.

- Internal background timings: hand generation about 0.37–0.41 s; shading/structure about 1.04–1.06 s; PNG vectorization about 2.07–2.17 s. These exclude process startup and total UI waiting; realtime interaction is not claimed.
- Separate desktop checks verified file selection, label input, real-photo recognition, and the skeleton window. Native-window screenshots show actual OpenGL hands, not merely existing files.
- Mouse clicks from the available desktop automation tool were not delivered reliably; import/recognition used keyboard input, while edits/camera states were exercised through actual Qt controls and callbacks. **Continuous mouse-drag feel and customer-machine display still require on-site review**; full manual acceptance is not claimed.
- Edge headless and Qt rerendered actual structure and smooth SVGs at equal sizes without observed missing lines; foreground IoU was approximately 0.9854/0.9809 and mean RGB difference approximately 0.049/0.041 (0–255). These support rendering compatibility, not visual-quality acceptance.
- The archived smoke_probe reported failed for this photo: subsequent save/SVG steps require all_components_detected, and body default prevented them from running. This is not a proven save/SVG regression. The original report remains at `output/d01/archived-processing-probe/probe-report.json`.
- Adding a toolbar to the original window once caused a native crash related to available height; the independent entry preserves enough editing space, uses Qt file dialogs, and fixes dialog colors under the system dark theme. The precise underlying crash cause remains unconfirmed; old failure logs are retained. Original tests also emit nonfatal Windows COM diagnostics but exit successfully; expectations were not changed to hide failures.

The following images/logs exist only locally and are not included on GitHub:

- [Actual photo and skeleton window](../../output/d01/verification/native-editor.png)
- [Actual hand and dark SVG window](../../output/d01/verification/native-studio-dark.png) (the right side is explicitly an SVG of an old pregenerated PNG, not a new AI result from the left pose)
- [Offline Qt exercise record](../../output/d01/verified-run/verification/exercise.json)
- [Original UI and D01 regression log](../../output/d01/verification/final-regression.log)
- [Actual Qt/Edge rendering results](../../output/d01/verification/browser-results.json)
- [Actual offline exported SVG](../../output/d01/verified-run/verification/exported.svg)

Reproduce (activate the configured environment first, then run from the integration workspace):

```powershell
python -m pytest fingerspelling-asset-generator/tests/test_main_window.py fingerspelling-asset-generator/tests/test_svg_preview.py fingerspelling-asset-generator/tests/test_application_integration.py scripts/demo_d01/test_offline.py scripts/demo_d01/test_state.py -q
$env:D01_TEST_IMAGE = 'absolute path to a legally available local test photo'
python -m scripts.demo_d01.exercise
```

Set a separate D01_CONFIG for reruns under an independent output root, avoiding mixing exercise history with manual demonstrations. Each task has a unique directory with inputs, complete poses, camera, source hashes, and model/vectorization versions; this round's output has no off-machine backup.

## Version protection, rollback, and next steps

Verified `review/demo-preintegration-20260910^{commit}` as **74ab100b003cd0823c230862bcf69cc8d7f0d32c**. Created `integration/demo-next` / `D:/Code/COMP5615-demo-next` from it. Archived UI source has no difference from 1471aa4, so main/Kaiyi was not merged again. The original archive branch remains at 74ab100; default assets, production UI source, solver, original SVG modules, M02 configuration, and golden baselines were unchanged.

This round adds only scripts/demo_d01, the independent launcher, local-config ignore rules, and documentation. Code was committed locally, not pushed.

| Local commit | Scope |
|---|---|
| `5ae1a22aa293d40de33812967403f2baa8d01f23` | Fixed-shape preview, frozen rendering, asynchronous tasks, and protected PNG→SVG foundation |
| `7bac13d36a0eea216623d37e816f5f0935b15669` | Independent UI, launcher, resource example, version states, and offline exercise |
| `eea6649bd772d5c8cf8b266cf3c93a6ddfa04097` | User-facing failure messages and viewing/output-camera isolation verification |

This report was subsequently saved in a separate documentation commit. Query final HEAD with `git rev-parse integration/demo-next`; the source implementation checkpoint is the third commit above. No new release tag, main merge, or remote push in this round.

Safely inspect the rollback point (directory and branch names must be unused):

```powershell
git worktree add --detach D:/Code/COMP5615-demo-before-d01 review/demo-preintegration-20260910
```

This does not change current work. The old entry and archive workspace remain usable; do not use reset --hard to roll back a shared directory.

Only the following next step is suggested: select two or three authorized photos/complete poses/pregenerated results, verify gestures and associations individually, and prepare an offline script; check mouse dragging, screen size, and resource paths on the customer machine before the single real AI acceptance request above. D01 does not proceed automatically.
