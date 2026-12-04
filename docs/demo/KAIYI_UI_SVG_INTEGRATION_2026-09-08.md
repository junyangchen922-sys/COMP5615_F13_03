# Kaiyi UI and Local SVG Integration Record (2026-09-08)

## Scope and recovery points

- Original development branch: `Kejia_Cao`; original HEAD: `0c721c852bf10cc6f9b51fb27b217d3ebdb4ef3d`.
- Source: `origin/Kaiyi` at `cca4cf38a0e60e857c3552fa5beebedc5a73acf3`, original commit title `ui优化` (UI improvements), author caoky2003. Only this commit differs from original HEAD (22 files, including six UI installer parts). Retrieved with fetch, not pull.
- Integration branch: `integration/kaiyi-ui-svg-20260908`.
- SVG WIP: `1f050be147eeda77919810ba97b1d36671bc3194`; retained branch `backup/svg-wip-20260908`.
- Original state: 15 tracked modifications, empty index, no unfinished merge, one worktree. No applicable AGENTS.md found in repository/parents.
- Full recovery directory: `D:/Code/COMP5615/recovery/ui-svg-20260908-163955/`. `recovery.json` records original branch/commit, 144 explicitly selected WIP files, per-file SHA-256, and backup ownership; `worktree.patch`, `index.patch`, and original index also retained.
- `work-in-progress.zip` retains original bytes of source, docs, tests, runtime models, and golden files. `experiment-output.zip` separately stores 8, 041 outputs, including E_05, Phase 4.5, original Hands Rigged/license, and candidate comparisons. Both ZIPs were read and verified per-file. Rebuildable `output/tools` and matching isolated browser caches were excluded; original paths unchanged.
- No blanket add, untracked cleanup, reset --hard, remote push, or PR action.

Restore into a new directory or clean recovery branch, never directly unzip over an active worktree. WIP commit provides source history; verified ZIPs provide exact original bytes. Final merge/fast-forward hashes are in recovery-directory `integration-result.json`.

## Conflicts and required adaptations

1. `main_window.py`: merged SVG CameraSnapshot / SvgExportDialog and new theme imports. New layout retains Preview SVG, Export SVG, post-save export gate, current camera, and all signals.
2. `widgets.py`: merged CameraSnapshot with SceneGuide / COLORS. SVG still receives camera snapshots; grid is excluded from skeleton data, picking, framing bounds, and SVG graphics.
3. `test_main_window.py`: retained original SVG save/export tests and Kaiyi's six coordinate-step-button tests, rather than selecting one whole file.
4. New UI hides empty errors. Reproduced corrupt-image, invalid-path, and camera errors remaining hidden, then restored visibility on direct error paths, including folder-open failure. No relaxed validation.
5. New theme produced black-on-black SVG dialogs under Windows dark mode. After actual screenshots/forced-dark-palette reproduction, gave QDialog a white UI background. Assets remain currentColor, not hardcoded colors.
6. `Run-Source-Demo.cmd` pause previously masked nonzero exits; now retains Python exit status and skips key waiting for failed automated probes. Actual success returns 0; existing safe-area export failure returns 1.
7. `.gitattributes` disables newline conversion for hand-assets and illustration_golden. Initial WIP staging under text=auto changed some CRLF to LF; restaged intact original bytes. These index changes restore byte identity, not model/golden content. All 61 asset/golden index entries match local originals.

No pose-solving, constraint, hierarchy, coordinate, default-model, or SVG algorithm changes. Each hand still has 21 points, totaling 50 editable records with body. Input remains static images; neither Kaiyi nor this merge adds video.

## Verification

| Check | Result |
|---|---|
| Pre-merge UI / SVG / Viewer / packaging contracts | 676 passed, 1 skipped, 97.33 seconds |
| Same full scope post-merge plus new UI/error checks | 689 passed, 1 skipped, 93.21 seconds |
| Main-window / SVG-preview / packaging recheck after dialog background fix | 70 passed, 42.83 seconds, including new dark-palette regression |
| Affected product Ruff / Pyright | Passed; 0 type errors/warnings |
| Three runtime model load/hash/contracts | All passed; active_asset remains opengameart-fps-arms-cc0-v1 |
| Teammate installer integrity | All six parts and combined archive SHA-256, 274, 311, 601 bytes match |
| Conflict markers, unmerged paths, diff format | No residual conflicts; CRLF resources checked as original bytes |
| Original-work preservation | No missing files among 8, 185; only expected README, main_window, widgets, test_main_window content changes |

First tests had setup errors because the command's temporary parent directory did not exist; creating it yielded a valid baseline without changing expectations. Both full runs emitted existing Windows Qt/VTK COM/OpenGL cleanup diagnostics and returned 0, not acceptance on every GPU. The skipped case is explicit opt-in real-model gating; real-photo checks follow.

### Actual windows and dialogs

Through actual MainWindow, VTK scene, and SvgExportDialog, a controlled template skeleton exercised photo selection, generation callback, 1 mm stepping on left point 8, Undo, camera retention, Preview SVG, hand-filter refresh, Save Reviewed Version, and Export SVG. Preview was valid 512×512, exported Manifest hashes matched. The template isolates UI behavior and is not real-photo reconstruction or human visual acceptance.

Evidence in `output/ui-integration-checks/qt-workflow-final/`:

- [Window](../../output/ui-integration-checks/qt-workflow-final/window.png)
- [Actual VTK scene](../../output/ui-integration-checks/qt-workflow-final/scene.png)
- [Actual SVG export dialog](../../output/ui-integration-checks/qt-workflow-final/export-dialog.png)
- [Automated operation record](../../output/ui-integration-checks/qt-workflow-final/report.json)

System window grabs may omit native VTK child content, so the actual scene renderer separately saved PNG; no compositing to impersonate a full native capture.

### Existing real-photo blocker

Ran `Run-Source-Demo.cmd` on `D:/Code/BSL-Fingerspelling-Dataset/test/B/B (2).JPG`. Body/both hands detected and edits produced reviewed data, but current default V1 SVG geometry exceeded safe canvas and export rejected with `selected hand geometry is outside the SVG safe area`.

Extracted an independent WIP source copy without switching/changing other worktrees and checked the same reviewed skeleton: before/after merge both/left/right all return the same error. Camera direction, position, target, and up match; new scene initialization changes parallel_scale approximately 0.361→1.0, but it is unused by SVG normalization, so cameras must not be called wholly identical. SVG scale still derives from skeleton/shoulder width, not viewport zoom.

Evidence: `baseline-actual/result.json`, `merged-actual/result.json`, `source-probe/probe-report.json` in this round's output. Failure retained; no safe-area relaxation or hand shrinking. Real B photo→SVG acceptance remains failed for a confirmed pre-merge reason.

### Original SVG experiment reproduction

Recalled official export_svg_asset with the same saved input, camera, canvas, widths, and export settings:

- FPS v2: E_05 front/oblique, F_05 front, M_05 front.
- Hands Rigged candidate: same four samples.

All 8 new SVGs exactly match original SHA-256, retain currentColor and clipped visible fragments without clipPath; new manifests/files saved together. publication_ready=false retained. Old samples/golden files untouched.

[Reproduction results/timings](../../output/ui-integration-checks/svg-replay/results.json). Script: `output/ui-integration-checks/replay_svg.py`; other checks share that directory. They use independent outputs; choose a new directory before repeating.

Original candidate converter and frozen snapshots remain. Original prepare_hands_rigged_comparison still rejects source drift, including UI files; protection was not removed. Strict historical reproduction requires frozen source or recovery ZIP. This round compares official-API outputs under matching conditions, not altered snapshots.

## Usage and pending acceptance

Run this merge via root **Run-Source-Demo.cmd**. Run-Demo.cmd still launches Kaiyi's prebuilt package; its six archive parts were not rebuilt and do not contain unreleased SVG development.

Still needs human review: mouse rotation/zoom/finger-drag feel, contact readability, DPI/multimonitor layout, unsaved prompts, clean-Windows package acceptance, and real B safe-canvas limits. Automated Qt/rendering success is not manual UI or hand-shape acceptance.

UI integration is safe within this round; SVG research/candidate visual decisions remain unchanged. No Phase 5 expansion, default-model replacement, or remote push.
