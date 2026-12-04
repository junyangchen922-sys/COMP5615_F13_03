# Demo acceptance samples

Dataset root used for local validation:
`D:\学习\semester2\COMP5615\Dataset\BSL-Fingerspelling-Dataset`.
The user authorized this dataset for local development/testing. No broader
redistribution permission has been inferred, and no dataset photos are committed
or included in the application ZIP.

Observed with MediaPipe 1.0.1 on 2026-09-04:

| Case | Dataset-relative image | Explicit label | Body | Left hand | Right hand | Outcome |
|---|---|---|---|---|---|---|
| Full success | `test/B/B (2).JPG` | BSL / B | detected | detected | detected | Three files, strict reload, 50-point render |
| Partial fallback | `test/A/A (2).JPG` | BSL / A | default | default | detected | Saved with fallback warning |
| No hand | `test/G/BSL G flip.jpg` | BSL / G | default | default | default | `NO_HAND_DETECTED`; no sample saved |

SHA-256 values:

| Image | SHA-256 |
|---|---|
| B | `f723e8e39791f8394305521291663703982f49a2cfed3c398bb3d7a32a6837b7` |
| A | `eebd214053e0aba094eb77e3ce9c072316e8a47563ee0e302709804209abee27` |
| G | `0f9b5bbacefd4ff1d0a009fcc52f6a93564dd3919ea40c3ef545c9f26f5b2357` |

The deliberately corrupt fixture is a `.jpg` containing these exact UTF-8 bytes
(including the final LF):

```text
Fingerspelling Asset Generator deliberately corrupt JPEG fixture
```

Its SHA-256 is `4ffbd64259e6a5d401283b50b5bba721aa78bd14d81ccc7e4735c6712590eea2`.
It is generated locally under `output/acceptance-probe/deliberately-corrupt.jpg`;
the UI must reject it without enabling generation. This synthetic fixture is
created by the project and contains no dataset material.

Model hashes:

| Model | SHA-256 |
|---|---|
| `hand_landmarker.task` | `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` |
| `pose_landmarker_full.task` | `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad` |

Source-path B inference took 914 ms in the recorded vertical-slice probe; A took
728 ms. These are individual development-machine observations, not performance
guarantees. Source evidence is under `output/demo-smoke/` and
`output/acceptance-probe/` and is intentionally ignored by Git.

## Final joint-editor release record, 2026-09-05

Packaged source commit: `42801c6c4b7dc7be1f6828b5e6c618c1dbb31b6f`.
This rebuild includes the final review and drag-stability fixes and supersedes
the earlier `task7-r2` package.

Tested image (local only):
`D:\学习\semester2\COMP5615\Dataset\BSL-Fingerspelling-Dataset\test\B\B (2).JPG`.
Its image/model SHA-256 values match the tables above. The source real-model gate
passed with all three components detected, strict reload and 50-point rendering;
inference took 1,214.899 ms. Evidence is under
`output/joint-editor-20260905-final-r3-real-model/真实 输出/`.

Packaged executable:
`dist/joint-editor-20260905-final-r3/FingerspellingAssetGenerator/FingerspellingAssetGenerator.exe`.
The automatic image probe passed in 6.08 s total (998.784 ms inference), changed
the left wrist by +0.001 m in X through the actual joint editor, and saved:

- Original: `output/joint-editor-20260905-final-r3-probe/samples/BSL_B_20260905_214311`
- Reviewed: `output/joint-editor-20260905-final-r3-probe/samples/BSL_B_20260905_214311_reviewed_20260905_214313`
- Report: `output/joint-editor-20260905-final-r3-probe/probe-report.json`
- Captures: `output/joint-editor-20260905-final-r3-probe/window.png` and `skeleton.png`

Both sample directories contain exactly `body.json`, `left_hand.json` and
`right_hand.json`; both strictly reload. The wrist X coordinate changed from
-0.11051247531125173 to -0.10951247531125173 m, with review metadata
`edit_count=1`. `joint_edit_saved`, `reviewed_strict_reload` and
`original_output_unchanged` are all true. The original files were compared byte
for byte before/after. Dataset photos remain outside Git and the bundle; the
registered B photo is visible only in the local probe's window capture.

The native 517 x 477 Viewer PNG (19,261 bytes) visibly renders the skeleton and
selected wrist. The 1220 x 820 whole-window capture (124,212 bytes) shows the
controls and reviewed status, but
its OpenGL region is black because this capture path does not establish the
on-screen native surface contents. Human observation of the live view remains
pending; this is not recorded as an observed black application window.

ZIP: `dist/joint-editor-20260905-final-r3/FingerspellingAssetGenerator-Windows-x64.zip`,
274,285,393 bytes; SHA-256
`92608F2B7F1F5C7B5016E01EA4CA12E3CB0130973F64A99E89060544CDC5BF07`.
The onedir contains 2,983 files totaling 720,865,514 bytes. ZIP CRC and inventory
checks passed. The bundle audit found only the two intended model resources and
no B-photo hash match among its 37 library image assets.

Manual mode was launched on the development machine. Process 6228 had title
`Fingerspelling Asset Generator`, a nonzero window handle and `Responding=true`;
a normal window-close request ended the process with exit code 0. Details are in
`output/joint-editor-20260905-final-r3-probe/manual-startup-report.json`.

| Packaged manual check | Result |
|---|---|
| Startup, responsive process, normal close | Observed by process/window APIs |
| Select the B image and generate by human clicks | Pending human confirmation |
| Wrist, shoulder, elbow, MCP, PIP and fingertip selection/drag hierarchy | Pending human confirmation |
| X/Y/Z input, depth adjustment and hip midpoint preservation | Pending human confirmation |
| Stationary-click history, repeated-preview stability and camera-change cancellation | Pending human confirmation; automated source regressions passed |
| Depth visibility, collapsed-joint previews and descendant coordinate limits | Pending human confirmation; automated source regressions passed |
| Undo, Reset Joints and Swap Hands | Pending human confirmation |
| Save Reviewed Version and Open Output Folder by human clicks | Pending human confirmation; automatic reviewed path shown above |
| Invalid-save prevention and Save / Discard / Cancel prompts | Pending human confirmation |
| Camera rotation, zoom and live on-screen rendering | Pending human confirmation |
| Original-directory preservation after a manually edited save | Pending human confirmation; automatic byte preservation passed |
| Clean Windows 11 x64 machine without development dependencies | Pending |

Human sequence: Generate -> Edit Joints -> select/drag or enter X/Y/Z -> adjust
depth -> Undo/Reset/Swap -> Save Reviewed Version -> open the reviewed sibling.
Record the tester, actual clicked cases, timestamp and manually saved reviewed
path here once observed. Do not infer manual passes from the source tests or
automatic probe. Automated two-hand contact/HaMeR remain deferred.
