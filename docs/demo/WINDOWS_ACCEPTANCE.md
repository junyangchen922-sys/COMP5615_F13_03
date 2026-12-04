# Windows Demo acceptance

## Branch-distributed rebuild (2026-09-06)

Current package source: `565efb67aa4ce95c476e8943fd8c7d9df7b23354`.
The tracked `releases/windows-x64/manifest.json` identifies six package parts
totalling 274,300,883 bytes. Combined SHA-256:
`e96ca8693ff8ac32c76e2a9cb0fbd202a32a4e5607d6df8c39a2f2f51ed2c99f`.
Run `Run-Demo.cmd` from a complete Kaiyi checkout. Build reproduction is in
historical distribution notes, which are not included in this source copy.

Fresh observed checks:

- PyInstaller build completed successfully in a new `team-20260906` directory.
- Rebuilt EXE real BSL/B image probe passed in 10.32 seconds: all components
  detected, wrist edit saved, reviewed strict reload successful, original output
  unchanged and skeleton PNG exported.
- Windows PowerShell 5.1 prepared the package from an isolated directory
  containing only launcher/package files, with Python and Qt environment paths
  removed. Repeated preparation reused the cache successfully.
- That extracted executable passed the same real-image/edit/save probe in
  9.10 seconds with the restricted environment.
- A deliberately corrupt package part was rejected before extraction.
- Launcher parsed without errors; package splitting helper passed Ruff.

Logs are local under `output/team-*` and `output/repackage-*`. This is
development-machine evidence, not a clean-device or manual mouse-interaction
acceptance claim. Clean Windows 11 x64 acceptance remains pending.

## Previous release record (2026-09-05)

Status: final rebuild from source commit
`42801c6c4b7dc7be1f6828b5e6c618c1dbb31b6f` passed the development-machine
release checks on 2026-09-05. This package supersedes `joint-editor-20260905-task7-r2`,
which predates the final review and drag-stability fixes. Human editor clicks,
live on-screen rendering and clean Windows 11 x64 acceptance remain pending.
An automated probe alone is not full product acceptance.

## Final source validation (2026-09-05)

| Gate | Exact observed result |
|---|---|
| Source commit | `42801c6c4b7dc7be1f6828b5e6c618c1dbb31b6f` |
| Core `python -m pytest tests -q` | 346 passed, 2 skipped, 4 subtests passed in 8.77 s; exit 0 |
| Complete Viewer + desktop suites | 566 passed, 1 skipped in 71.30 s; exit 0 |
| Focused final drag regression | 32 passed, 42 deselected in 35.46 s; exit 0 |
| Explicit real-model regression | 1 passed in 4.09 s; 1,214.899 ms inference; body and both hands detected; strict reload and 50-point render passed |
| Ruff on all three source/test roots | All checks passed; exit 0 |
| Explicit-path Pyright on all three source/test roots | 0 errors, 0 warnings, 0 informations; exit 0 |

Core and explicit real-model checks were rerun for this release. The complete
Viewer/desktop, focused regression and static-check results are the final-fix
verification of the same source revision immediately before this rebuild.
Their logs, plus fresh build/release logs, are retained under the ignored
`.superpowers/sdd/2026-09-05-drag-depth-stability-fix/` ledger. The two core skips
are unavailable Windows file-symlink privilege and opt-in HaMeR integration.
The combined-suite skip is the explicit local model gate, which passed separately.

The reviewed fixes preserve the camera while refreshing clipping for changed
geometry, enforce +/-5 m on all resulting joint coordinates, enable actual
right-drag camera rotation, and preview collapsed connectors without allowing
invalid saving. Planar dragging uses the fixed world plane from mouse-down;
repeated unchanged cursor samples stay stable across clipping updates. A
stationary click creates no history, while distinct tiny movement remains an
edit. Camera reorientation or roll during a drag cancels and rolls back the
gesture, including queued movement; near-parallel ray/plane intersections also
cancel. The angular cutoff is `abs(cosine) <= 1e-6`.

The passing Qt/VTK suite emitted existing `wglMakeCurrent` error 6 messages at
window teardown; the process exited 0 without a crash. The explicit model gate
emitted upstream feedback-tensor/NORM_RECT warnings. These are retained as
observed limitations, not hidden failures or clean-machine acceptance evidence.

## Final packaged validation (2026-09-05)

| Field | Observed value |
|---|---|
| Build | PyInstaller 6.22.2; exit 0; 76.730 s wall time (build log completed at 76.389 s) |
| Actual BundleRoot | `dist/joint-editor-20260905-final-r3/FingerspellingAssetGenerator` |
| Startup probe | Exit 0; 9.13 s |
| Real-image/reviewed probe | Exit 0; 6.08 s total; 998.784 ms inference; all three components detected |
| Reviewed checks | `joint_edit_saved=true`, `reviewed_strict_reload=true`, `original_output_unchanged=true` |
| Left wrist X | -0.11051247531125173 m -> -0.10951247531125173 m (+0.001 m target) |
| Reviewed output | `output/joint-editor-20260905-final-r3-probe/samples/BSL_B_20260905_214311_reviewed_20260905_214313` |
| PNG evidence | `window.png`: 1220 x 820, 124,212 bytes; `skeleton.png`: 517 x 477, 19,261 bytes |
| Manual-mode process check | Process 6228; title `Fingerspelling Asset Generator`; nonzero handle; responding; normal close accepted; exit 0 |
| Manual editor actions / live view | Pending human confirmation; no interactive clicking or live display acceptance claimed |
| ZIP | `dist/joint-editor-20260905-final-r3/FingerspellingAssetGenerator-Windows-x64.zip` |
| ZIP size / SHA-256 | 274,285,393 bytes / `92608F2B7F1F5C7B5016E01EA4CA12E3CB0130973F64A99E89060544CDC5BF07` |
| Uncompressed onedir | 2,983 files, 720,865,514 bytes (687.5 MiB) |
| ZIP integrity | CRC check passed; all file names, sizes and total bytes match the onedir |
| Resource audit | Only the two intended MediaPipe model files, with registered hashes; notices present; 37 bundled library image assets have no registered B-photo hash match |
| Source/data audit | 36 project modules in the build analysis resolve to current repository source roots; no dataset or `test_image.jpg` build input; no dataset/photo/model added to Git |

The original and reviewed samples each contain exactly three Schema files and
both strictly reload. Reviewed metadata records the source sample, timestamp,
editor and `edit_count=1`. The native Viewer PNG visibly contains the skeleton
and selected wrist. `QWidget.grab()` captured controls and the reviewed-status
text, but its OpenGL region is black; `skeleton.png` supplies the automated render
evidence. This capture does not establish the actual on-screen surface contents.
No QtCore import/DLL error occurred in either automated probe. Manual mode was
observed only through process/window APIs and closed gracefully with exit 0.

Fresh reports are under `output/joint-editor-20260905-final-r3-probe/`:
`probe-report.json`, `release-audit.json`, `manual-startup-report.json`,
`release-artifacts.json` and `zip-verification.json`. The real-model source
evidence is under `output/joint-editor-20260905-final-r3-real-model/真实 输出/`.
These local artifacts are ignored by Git. The pre-existing tracked
`test_image.jpg` is unchanged and is not bundled. The only bundled model resources
are `_internal/models/hand_landmarker.task` and
`_internal/models/pose_landmarker_full.task`, both matching the registered hashes.

The previous cleanup-style build was rejected by automatic approval review with
`blocked by policy` and did not run. This final rebuild directly invoked the
existing spec after verifying the resolved new work/dist paths were inside the
repository and absent. No previous build, package or ZIP was deleted or
overwritten. Frozen full-environment sync checked 135 packages before the build.

After setting the Unicode-safe `PYTHONPATH` below, the final build used:

```powershell
$env:UV_NO_EDITABLE = '1'
uv sync --frozen --all-packages --all-groups
# Both resolved paths were checked to be inside the repo and absent.
.\.venv\Scripts\python.exe -m PyInstaller `
  --workpath build/joint-editor-20260905-final-r3 `
  --distpath dist/joint-editor-20260905-final-r3 `
  packaging/FingerspellingAssetGenerator.spec
$bundle = 'dist/joint-editor-20260905-final-r3/FingerspellingAssetGenerator'
.\scripts\smoke_demo.ps1 -BundleRoot $bundle
.\scripts\smoke_demo.ps1 -BundleRoot $bundle `
  -ImagePath '../Dataset/BSL-Fingerspelling-Dataset/test/B/B (2).JPG' `
  -ReportDirectory output/joint-editor-20260905-final-r3-probe
.\scripts\smoke_demo.ps1 -BundleRoot $bundle -Manual
Compress-Archive -LiteralPath $bundle `
  -DestinationPath 'dist/joint-editor-20260905-final-r3/FingerspellingAssetGenerator-Windows-x64.zip' `
  -CompressionLevel Optimal
```

For another build, select new absent work/dist/ZIP paths, resolve them and verify
that they remain inside the repository. The existing `scripts/build_demo.ps1`
uses a cleanup/build flow; it was not invoked for this final release. The source
commit above identifies the packaged code; the subsequent release-record commit
contains documentation only.

## Previous development-machine record (2026-09-04)

| Field | Observed value |
|---|---|
| Date | 2026-09-04, Australia/Sydney |
| OS | Windows 11 Pro, build 26200 |
| NVIDIA GPU / driver | GeForce RTX 5070 / 32.0.16.1062 |
| Other display adapters | AMD Radeon(TM) Graphics; OrayIddDriver Device |
| Python / Qt | 3.11.15 / PySide6 6.11.2 |
| PyVista / VTK / PyVistaQt | 0.46.5 / 9.5.2 / 0.11.4 |
| MediaPipe / PyInstaller | 1.0.1 / 6.22.2 |
| Ordinary automated tests | Core 344 passed, 2 skipped, 4 subtests; Viewer 73 passed; desktop 32 passed, 1 opt-in skipped |
| Full-success source model probe | BSL/B; all three components detected; strict reload and 803 x 477 Viewer PNG passed; 0.897 s inference |
| Release onedir real-image probe | Passed in 5.15 s total; 1.075 s inference; three components detected; JSON, whole-window PNG, and Viewer PNG saved |
| Release ZIP | 274,222,165 bytes; SHA-256 `891DF23F13E8899C0EA58BC4831894654870D93B56050A57FE11A238985B5D12` |
| Uncompressed onedir | 687.4 MiB |
| Clean-machine tester | Pending |
| Clean-machine result | Pending; Windows Sandbox executable is unavailable on this host |

The startup build initially failed because a Poppler ICU DLL on the build host's
PATH was copied under the unversioned Windows ICU name. The spec excludes this
incompatible copy and uses Windows 11's system ICU. It also explicitly includes
the `rfc3987_syntax` grammar data used by jsonschema's optional format support.
The corrected release candidate was extracted and executed from
`output/打包 验证/发布候选 onedir 20260904`. Its input and report paths also
contained Chinese characters and spaces. The original `QtCore` DLL dialog did
not recur.

## Accepted limitation deferred on 2026-09-05

When Pose returns `Body: default`, independently reconstructed hands are anchored
to the default Body wrists. The resulting skeleton can preserve each local hand
shape while losing the image's hand-to-hand placement or fingertip contact. The
current development dataset often omits a clear complete upper body, so it is not
suitable for reliable acceptance of this relationship. The client workflow uses
a sign-language expert to review and standardize the video before republication;
the team therefore deferred HaMeR integration and joint two-hand/contact
optimization. Reopen this item when representative upper-body interaction data
and expert acceptance criteria are available.

## Clean-machine checklist

Use Windows Sandbox, a clean VM, or another Windows 11 x64 computer without
Python, VS Code, or this repository's dependencies. Do not install development
dependencies to make the package pass. Record tester, OS build, GPU/driver,
timestamp, cold-start time, inference time, peak memory, and pass/fail notes.

- [ ] Extract the complete ZIP under a directory containing Chinese characters and spaces.
- [ ] Start the EXE without a console traceback, resource error, or missing DLL dialog.
- [ ] Select the registered B photo; preview keeps its aspect ratio.
- [ ] Enter BSL and B manually; Generate is disabled for a blank label.
- [ ] Generate while confirming the window remains responsive and duplicate starts are disabled.
- [ ] Confirm Body, Left Hand, and Right Hand all display `detected`.
- [ ] Inspect exactly three JSON files and the matching label in the output directory.
- [ ] Rotate, zoom, and reset the 3D camera.
- [ ] Open Output Folder and confirm it opens the current sample.
- [ ] Enable Edit Joints and select wrist, shoulder, elbow, MCP, PIP and fingertip.
- [ ] Drag each selected joint and verify descendants translate together; the fingertip moves alone.
- [ ] Enter X/Y/Z in metres, commit with Enter/focus-out, and adjust Depth in millimetres.
- [ ] Verify either wrist record keeps the Body wrist and complete Hand together.
- [ ] Verify a hip move keeps the midpoint of the two hips at the signer-frame origin.
- [ ] Hold the cursor still through repeated drag previews; verify no drift or jump on release.
- [ ] Click without moving; verify no dirty state or new Undo step.
- [ ] Change camera orientation during a drag; verify cancellation and complete rollback.
- [ ] In editing mode, right-drag rotates the camera and the wheel zooms.
- [ ] Move a wrist in depth; verify the hand stays visible while camera pose/zoom stay fixed.
- [ ] Move a parent so a descendant exceeds +/-5 m; verify saving is blocked.
- [ ] Collapse adjacent joints; verify the preview remains editable and saving is blocked.
- [ ] Undo a complete drag in one step; Reset Joints restores the original inference and is undoable.
- [ ] Swap Hands exchanges local hand shapes/statuses while preserving current Body wrists.
- [ ] Save Reviewed Version, strictly reopen its three files, and check the review metadata.
- [ ] Open Output Folder now opens the reviewed sibling; original JSON bytes remain unchanged.
- [ ] Make invalid geometry; confirm a validation message and disabled Save Reviewed Version.
- [ ] Test Save / Discard / Cancel before choosing another image, generating again and closing.
- [ ] Confirm an invalid/failed Save keeps edits and prevents the pending transition.
- [ ] Confirm camera rotation, zoom and Reset Camera work, and joint edits preserve camera/zoom.
- [ ] Generate the registered A photo and confirm the partial-fallback warning.
- [ ] Try the registered G photo and corrupt fixture; confirm recoverable errors.
- [ ] Generate B again after failure and confirm a new successful sample.
- [ ] Close during processing; confirm a normal deferred shutdown and no QThread crash.
- [ ] Restart the application and complete another successful generation.

## Reproducible automated checks

```powershell
$env:UV_NO_EDITABLE = '1'
$env:PYTHONPATH = @(
  (Resolve-Path 'src').Path,
  (Resolve-Path 'schema3.0viewer/src').Path,
  (Resolve-Path 'fingerspelling-asset-generator/src').Path
) -join ';'
Remove-Item Env:QT_QPA_PLATFORM, Env:QT_STYLE_OVERRIDE -ErrorAction SilentlyContinue
# Invoke the locked environment directly to keep build dependencies installed.
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pytest schema3.0viewer/tests fingerspelling-asset-generator/tests `
  -o 'markers=real_models: explicit local MediaPipe release validation' -q
.\.venv\Scripts\ruff.exe check src tests schema3.0viewer/src schema3.0viewer/tests fingerspelling-asset-generator/src fingerspelling-asset-generator/tests
.\.venv\Scripts\pyright.exe -p '.superpowers/sdd/2026-09-05-joint-editor-implementation/final-fix-pyright.json' `
  src tests schema3.0viewer/src schema3.0viewer/tests fingerspelling-asset-generator/src fingerspelling-asset-generator/tests
```

All Python/test commands run from the repository root with the three resolved
source paths above. `python -m pytest` also makes the repository's shared test
factories importable for the Viewer suite; the console-script package invocation
failed collection with `ModuleNotFoundError: tests`. Keep Pyright scoped to these
source/test directories because `dist/` and `output/` contain packaged third-party
dependencies, not project sources.

Use the normal Windows Qt platform for the full desktop suite and packaged app.
Forcing `QT_QPA_PLATFORM=offscreen` produced a native VTK access violation in the
QtInteractor camera test on this host; the same suite passed after unsetting it.
PyVista's separate `pv.Plotter(off_screen=True)` rendering remains covered.

Run the explicit model gate with the existing registered local files:

```powershell
$env:FAG_RUN_REAL_MODELS = '1'
$env:DEMO_REAL_IMAGE = (Resolve-Path '../Dataset/BSL-Fingerspelling-Dataset/test/B/B (2).JPG').Path
$env:DEMO_HAND_MODEL = (Resolve-Path 'models/hand_landmarker.task').Path
$env:DEMO_POSE_MODEL = (Resolve-Path 'models/pose_landmarker_full.task').Path
$env:DEMO_SMOKE_OUTPUT = Join-Path (Get-Location).Path 'output/joint-editor-20260905-final-r3-real-model'
.\.venv\Scripts\python.exe -m pytest fingerspelling-asset-generator/tests/test_real_models.py -v -s
Remove-Item Env:FAG_RUN_REAL_MODELS, Env:DEMO_REAL_IMAGE, Env:DEMO_HAND_MODEL, Env:DEMO_POSE_MODEL, Env:DEMO_SMOKE_OUTPUT
```

The test reads the three `DEMO_*` input variables; setting only
`FAG_RUN_REAL_MODELS` would skip it and does not satisfy the gate. MediaPipe emits
upstream feedback-tensor/NORM_RECT warnings during this passing regression.

Before building, run `uv sync --frozen --all-packages --all-groups` again, then
invoke the build script or PyInstaller directly without another minimal-group
`uv run` sync. The spec collects `lark` / `rfc3987-syntax` metadata and grammar
data from the locked full environment. A build attempted before this sync failed
with `PackageNotFoundError: lark`; this was an environment preparation issue.

The recorded Pyright command uses an ignored local config with the three resolved
source roots and repository/test-helper import paths; it is retained with the
local evidence. A fresh checkout can use the explicit source/test command with
its own correctly resolved import paths.

The packaged manual workflow follows:

```text
Generate -> Edit Joints -> select/drag or enter X/Y/Z -> adjust depth -> Undo/Reset/Swap
-> Save Reviewed Version -> open the reviewed sibling folder.
```

Automated coverage uses a fixed +1 mm X left-wrist edit through the real
MainWindow editor signals, `JointEditSession`, reviewed saver and strict loader.
Its success report must include `joint_edit_saved=true`,
`reviewed_strict_reload=true` and `original_output_unchanged=true`, a reviewed
sibling path, and non-empty `window.png` / `skeleton.png`. The original output
and reviewed output each contain `body.json`, `left_hand.json`, `right_hand.json`.
Manual acceptance additionally exercises the full checklist above; use
`scripts/smoke_demo.ps1 -BundleRoot <actual-bundle-root> -Manual` and record each
observed result in [ACCEPTANCE_SAMPLES](ACCEPTANCE_SAMPLES.md).
