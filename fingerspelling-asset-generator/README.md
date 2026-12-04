# Fingerspelling Asset Generator

This workspace package contains the PySide6 desktop shell for the Windows 11
Demo. It coordinates the Qt user interface and background processing while
reusing `cv-experiment` for inference and Schema 3.0 and `schema3-viewer` for
3D rendering.

## Preview the current branch UI

With the local development environment installed, double-click
`Run-Source-Demo.cmd` in the repository root. It loads this checkout's source
directly. `Run-Demo.cmd` still opens the existing packaged release; source edits
appear there only after rebuilding the release.

UI typography, colors, scene orientation, and interaction conventions are in
[the UI design guide](../docs/UI_DESIGN_GUIDE.md).
For reproducible screenshots with an explicitly labelled template skeleton, run
`.venv/Scripts/python.exe scripts/preview_ui.py` from the repository root.

## Run the Windows package

The Kaiyi archive merged on 2026-09-08 contains the updated UI, but does not
include the unfinished local SVG pipeline. Use `Run-Source-Demo.cmd` to run
the integrated UI + SVG development build; the SVG steps below apply to that
source build. This integration did not rebuild or publish the Windows archive.

Use Windows 11 x64 with a graphics driver supporting OpenGL 3.2 or newer. Python
and development tools are not required for the packaged application.

1. Extract the complete `FingerspellingAssetGenerator-Windows-x64.zip`.
2. Open `FingerspellingAssetGenerator/FingerspellingAssetGenerator.exe`. Keep its
   `_internal` directory beside the EXE.
3. Choose one JPG, JPEG, PNG, BMP, or WebP photo.
4. Enter **Sign Language** (for example `BSL`) and **Symbol** (for example `B`).
   These are your labels; the Demo does not recognize or infer the letter.
5. Click **Generate 3D Skeleton**. Processing runs in the background. Rotate by
   dragging, zoom with the wheel, and use **Reset Camera** to restore the view.
6. Save a reviewed version, choose the desired camera angle, then use **Preview
   SVG** and **Export SVG** to inspect a normalized development
   outline and Manifest.
7. Use **Open Output Folder** to inspect the reviewed sample and its `assets`
   directory.

### Edit and save a reviewed skeleton

```text
Generate -> Edit Joints -> select/drag or enter X/Y/Z -> adjust depth -> Undo/Reset/Swap
-> Save Reviewed Version -> open the reviewed sibling folder.
```

Click **Edit joints** in the Browse / Edit joints segmented control, then pick a joint
in the 3D view or select it in the
dropdown. All 50 records are available: 8 Body points and 21 points per hand.
Drag a selected joint in the current view plane, enter **X/Y/Z (m)** and press
Enter or leave the field, or adjust **Depth (mm)** along the current camera
direction. The separate up/down buttons beside each coordinate apply 0.001 m
steps immediately; hold a button to repeat. Each applied step supports Undo.
While editing, right-button dragging rotates the camera and the wheel
zooms. Click **Browse** to restore ordinary camera dragging. **Reset
Camera** changes the view without changing joint coordinates.

The reference floor shows its grid spacing in metres. The corner XYZ indicator
rotates with the camera: +X is the signer's right, +Y is up, and +Z is away from
the front viewer. These are world directions, so they change their screen
orientation when you rotate the view. Depth follows the current camera, not
the fixed world Z axis.

A drag stays in the view plane captured when it starts, even when the visible
depth range changes after a preview. A stationary click creates no edit or Undo
step. If the camera orientation changes during a drag, including through a
keyboard shortcut, the current gesture is cancelled and its movement rolled
back. Release the mouse and start a new drag from the new view.

Parent moves translate descendants by the same amount, preserving their local
shape. Shoulder moves carry the elbow, wrist and entire hand; elbow moves carry
the wrist and hand; moving either the Body wrist or its Hand wrist carries the
whole hand and keeps the two wrist records together. Within each finger, MCP
moves carry PIP, DIP and tip; PIP moves carry DIP and tip; moving a tip changes
only that tip. Thumb moves follow its own four-joint chain. Moving one hip moves
the other by the opposite displacement, preserving the signer-frame origin.

**Undo** reverses one edit or completed drag. **Reset Joints** restores the
original inference skeleton and can itself be undone. **Swap Hands** exchanges
the hands' local shapes and detected/default status at their current Body
wrists, keeping left/right identities and Body coordinates. Camera position and
zoom remain stable while editing.

**Save Reviewed Version** creates a sibling named
`<sample>_reviewed_YYYYMMDD_HHMMSS` (with a suffix if needed), containing the three
Schema files and review metadata. The original directory and files remain
unchanged. The new files are validated and strictly reloaded before success;
**Open Output Folder** then opens this reviewed directory. The detection labels
continue to describe the original inference. Further saves create new reviewed
siblings of the original sample.

### Preview and export a static SVG

After saving a reviewed version, freely rotate the 3D view to the required
presentation angle and click **Preview SVG**. The preview uses a shared
`viewBox="0 0 512 512"`, shoulder-centred placement and shoulder-width scale.
Camera rotation changes the asset view; camera zoom and pan do not change its
standardized size or position.

Click **Export SVG** and select `left`, `right` or `both`. An optional lowercase
variant distinguishes multiple views. Enter a simple SPDX licence identifier,
consultant review status and ID when approved, plus the pipeline and pose-dataset
versions. Export is disabled when the skeleton has unsaved edits or has not been
saved as reviewed. Out-of-safe-area geometry is rejected without partial files.

The exporter writes `{language}-{letter}-static-{hand}[-{variant}].svg` and
`assets/manifest.json` under the reviewed sample. SVG colour is inherited from
web CSS through `currentColor`; no fixed width, height, colour, background,
arrow or ghost frame is emitted. Each file includes `<title>`, `<desc>` and
provenance metadata. The Manifest records camera and normalization data, review
fields and SHA-256 hashes for all three source JSON files and the SVG. Re-exporting
the same asset ID replaces its record; different variants coexist.

The current debug renderer creates one continuous procedural outline from each hand's 21
landmarks. It validates the complete layout, UI, audit and file contracts but is
explicitly marked `publication_ready=false` and is not publication-quality
anatomical artwork. That quality requires the planned
licensed, rigged hand-mesh renderer while preserving the same exporter contract.

V2 development now includes a strict redistributable hand-asset loader, pose
validation, approved export-view resolution and packaging preflight. The
repository does not yet contain an approved rigged hand mesh, so these V2
components are not connected to the visible exporter. See
../docs/HAND_MODEL_ASSET_ACQUISITION.md for the missing resource contract,
licence boundary and acquisition workflow.

Temporary invalid geometry may be displayed while editing, but its validation
message disables saving; correct it, Undo or Reset before saving. The +/-5 m
coordinate limit applies to every joint, including descendants moved with a
parent. Coincident points may be previewed with their collapsed connectors
omitted, but invalid geometry cannot be saved. Choosing
another image, generating again or closing with unsaved joint edits prompts
**Save / Discard / Cancel**. A failed or invalid save keeps the edits and cancels
the requested transition. Saving a review clears the unsaved state; Reset after
a save can make it unsaved again if it differs from that review.

Outputs are written to your Windows Documents directory under
`FingerspellingAssetGenerator/outputs/`. Each new sample has a unique directory
containing `body.json`, `left_hand.json`, and `right_hand.json`. Files are staged,
validated, atomically committed, and strictly reloaded before the UI reports
success. No outputs are written into the extracted application directory.

**Body / Left Hand / Right Hand** each show `detected` or `default`. A `default`
component is deterministic fallback geometry, not a successful measurement.
Partial detection produces a visible fallback warning. If neither hand is
detected, the operation fails with `NO_HAND_DETECTED` and no new sample is saved.
Formal full-success acceptance requires all three components to be `detected`.

The Demo accepts one static photo at a time. It does not provide webcam/video,
batch processing, letter classification or model training.
Landmarks inferred from a single photo are estimates and need human inspection.

### Image-plane fallback layout

When Body is `default` and both hands have usable detected shapes and visible
2D landmarks, the source pipeline now maps all 42 hand X/Y coordinates from the
same input image with one shared linear transform. This preserves the visible
inter-hand spacing, including projected fingertip contact, instead of separating
the hands at the default Body wrists. Body wrist positions follow Hand wrists;
the rest of the default Body stays unchanged. Body remains labelled `default`.

The transform uses one estimated metres-per-pixel scale from projected hand
bones, corrects for image width/height, and centres the observed wrist midpoint
at the default wrist midpoint. It does not reconstruct metric distance, infer
contact or occlusion, or change any Z coordinates. In this fallback mode, image
X/Y determines the projected hand shape as well as hand placement. A visible gap
stays a gap; hands are never snapped together. A detected Body retains the existing
Pose-based placement.

The original per-hand normalized/pixel observations, wrist displacement and
mapping parameters are stored in `body.json` under
`metadata.image_observations`. Reviewed saves preserve these original image
observations; they are not overwritten with manually edited coordinates.
Missing, non-finite, out-of-image or degenerate observations retain the previous
fallback, with a recorded reason. See
[the JSON contract](../schemas/schema3.0/README.md#image-plane-observations-and-fallback-placement).

This operates on each input image (or video frame supplied to the pipeline).
The desktop Demo still accepts one static image; no video import, tracking or
temporal smoothing is added. The 2026-09-06 Windows package includes this change;
pull `Kaiyi` and double-click `Run-Demo.cmd` at the repository root.

## Run from source

From the repository root with Python 3.11 and uv:

```powershell
$env:UV_NO_EDITABLE = '1'
uv sync --frozen --all-packages --all-groups `
  --reinstall-package cv-experiment `
  --reinstall-package schema3-viewer `
  --reinstall-package fingerspelling-asset-generator
$env:PYTHONPATH = @(
  (Resolve-Path 'src').Path,
  (Resolve-Path 'schema3.0viewer/src').Path,
  (Resolve-Path 'fingerspelling-asset-generator/src').Path
) -join ';'
uv run --frozen --package fingerspelling-asset-generator fingerspelling-asset-generator
```

Place the locally supplied models at `models/hand_landmarker.task` and
`models/pose_landmarker_full.task`. They are ignored by Git. Keep
`UV_NO_EDITABLE=1` set for uv commands when the checkout path contains non-ASCII
characters. The explicit Unicode-safe `PYTHONPATH` above runs current workspace
sources, including changes not yet reinstalled into the environment.

## Build and validate

The current package is built from source commit
`565efb67aa4ce95c476e8943fd8c7d9df7b23354`. Pull `Kaiyi` and double-click
`Run-Demo.cmd` at the repository root. It includes Python, Qt/PyVista, models and
schemas; no `.venv` setup is needed. Windows 11 x64 is the target platform.

See the [root installation guide](../README.md#install-the-packaged-windows-demo).
The historical package bundle and its manifest are not included in this source copy.
To prepare without launching and run the automated probe:

```powershell
$bundle = & .\scripts\run_packaged_demo.ps1 -PrepareOnly
.\scripts\smoke_demo.ps1 -BundleRoot $bundle `
  -ImagePath 'path\to\BSL-B-photo.jpg' -ReportDirectory '.\output\packaged-probe'
```

The optional image probe uses the explicit labels `BSL/B`, runs the normal UI
workflow, moves the left wrist by exactly +0.001 m in X through the real editor,
saves a reviewed sibling, strictly reloads it and checks that the original files
are byte-for-byte unchanged. Its `probe-report.json` includes `joint_edit_saved`,
`reviewed_output_dir`, `reviewed_strict_reload`, `original_left_wrist_x` and
`original_output_unchanged`; success requires these checks and non-empty
`window.png` / `skeleton.png` captures. Use the registered B sample
in [ACCEPTANCE_SAMPLES](../docs/demo/ACCEPTANCE_SAMPLES.md). The normal application
does not set or infer these labels automatically.

Run the full desktop suite with the normal Windows Qt platform (unset
`QT_QPA_PLATFORM`); real QtInteractor camera coverage needs a working OpenGL
context even with `off_screen=True`. On this host, forcing Qt's `offscreen`
platform causes a native VTK access violation. The real-model test is opt-in
through `DEMO_REAL_IMAGE`, `DEMO_HAND_MODEL`, and `DEMO_POSE_MODEL`.
See [WINDOWS_ACCEPTANCE](../docs/demo/WINDOWS_ACCEPTANCE.md) for release evidence
and the remaining clean-machine check.

## Troubleshooting

- **Missing resource:** extract the complete ZIP again; do not move the EXE alone.
- **No hand detected:** choose a clearer photo with hands visible and less occlusion.
- **Output failed:** check that your Documents directory is writable and has free space.
- **Render or OpenGL error:** use a current graphics driver and a local desktop
  session. Embedded Qt/VTK rendering is not supported by the automated offscreen
  Qt test platform; standalone PyVista rendering has separate automated coverage.
- **A previous skeleton remains after failure:** it is labelled as the previous
  result; it is not the output of the failed operation.

Third-party terms are listed in `_internal/notices/THIRD_PARTY_NOTICES.txt` and
the bundled package metadata. Dataset photos are not included in the package.
