# Schema 3.0 Viewer

`schema3-viewer` is the repository-local PyVista viewer for one static Schema 3.0
sample. It uses `cv_experiment.schema3.load_sign_skeleton`, so GUI and headless
rendering share the producer/trainer's strict load, validate, and assemble path.
The renderer receives only a complete immutable `SignSkeleton`; it never repairs
raw JSON or loads an older schema.

## Install

Run from the repository root. On Windows Unicode paths, keep
`UV_NO_EDITABLE=1` set for every uv command:

```powershell
$env:UV_NO_EDITABLE = "1"
uv sync --frozen --all-packages --all-groups
```

## Run from VS Code on Windows

1. In VS Code, choose **File > Open Folder** and open the repository root
   `COMP5615_F13_03_Kaiyi`. Do not open only the `schema3.0viewer` subdirectory,
   because the Viewer depends on the root `cv-experiment` workspace package and
   uses repository-relative sample paths.
2. Choose **Terminal > New Terminal**. Select PowerShell as the terminal profile
   if VS Code opened another shell, then confirm that the prompt is at the
   repository root.
3. Synchronise the workspace in that terminal:

   ```powershell
   $env:UV_NO_EDITABLE = "1"
   uv sync --frozen --all-packages --all-groups
   ```

4. For editor completion and debugging, press `Ctrl+Shift+P`, run
   **Python: Select Interpreter**, and select
   `.venv\Scripts\python.exe` from the repository root.
5. Start an empty Viewer window:

   ```powershell
   $env:UV_NO_EDITABLE = "1"
   uv run --frozen --package schema3-viewer schema3-viewer
   ```

   Or start the Viewer with a valid sample already loaded:

   ```powershell
   $env:UV_NO_EDITABLE = "1"
   uv run --frozen --package schema3-viewer schema3-viewer `
     --input schemas/schema3.0/fixtures/valid/ASL_A
   ```

   To open the other committed example, replace `ASL_A` with
   `DOUBLE_THUMBS_UP`.

`UV_NO_EDITABLE` is scoped to the current PowerShell process, so set it again in
each new VS Code terminal. Because this mode installs non-editable workspace
packages, rerun `uv sync --frozen --all-packages --all-groups` after changing
Viewer or `cv_experiment` source code.

If `schema3_viewer` cannot be imported, reopen a terminal at the repository root
and repeat the synchronisation command. If a relative sample path cannot be
found, check `Get-Location`; it must report the repository root rather than the
`schema3.0viewer` subdirectory.

## GUI mode

Open an empty window and choose a sample later:

```powershell
uv run --package schema3-viewer schema3-viewer
```

Or load a sample directory or its `body.json` before the window opens:

```powershell
uv run --package schema3-viewer schema3-viewer `
  --input schemas/schema3.0/fixtures/valid/ASL_A
```

The Viewer intentionally holds one sample at a time. It has no dataset browser,
previous/next navigation, animation, or playback.

### Controls

- `OPEN SAMPLE` asks whether to choose a sample directory or a `body.json`. A
  successful selection replaces the scene atomically.
- `RESET CAMERA` restores the fitted signer-facing camera for the current complete
  skeleton. It does nothing before a sample has loaded. If camera fitting fails,
  the current skeleton remains available so the reset can be retried; the status
  overlay is cleared and the structured error is updated.

The status overlay shows sign language, symbol, Schema version, the total and
per-component landmark counts, and the Body/left-Hand/right-Hand `data_status`.
A valid sample reports 50 points: Body 8, left Hand 21, right Hand 21.

The render window uses a dark blue-grey background so the light status and control
text remains readable. Body geometry is blue, the anatomical left Hand is pink,
and the anatomical right Hand is orange. Hand landmark spheres are intentionally
smaller than Body landmark spheres. The camera centres the whole skeleton and
looks toward the signer frame; coincident Body and Hand wrist points are not joined
by a zero-length actor.

If loading, validation, assembly, scene cleanup, or rendering fails, the Viewer
clears its current skeleton/status and shows a structured error with code, reason,
file, field, expected value, and actual value. It does not display a partial new
skeleton. A cleanup diagnostic is retained separately when cleanup also fails.
Camera-reset failure is intentionally different: it retains the current skeleton
and scene for retry while clearing the status overlay and replacing the error.

## Headless PNG mode

Headless mode renders off-screen and writes exactly one PNG:

```powershell
uv run --package schema3-viewer schema3-viewer `
  --no-gui `
  --input schemas/schema3.0/fixtures/valid/ASL_A/body.json `
  --output output/ASL_A.png
```

`--no-gui` requires both `--input` and `--output`. The output suffix must be
`.png` (case-insensitive), and the output parent directory must already exist.
`--output` is rejected in GUI mode. A successful write is checked for a non-empty
PNG signature and atomically replaces the requested file.

## Arguments and exit codes

```text
schema3-viewer [--input SAMPLE_DIRECTORY_OR_BODY_JSON]
schema3-viewer --no-gui --input SAMPLE_DIRECTORY_OR_BODY_JSON --output FILE.png
```

| Exit | Meaning |
| ---: | --- |
| `0` | GUI session or headless PNG completed successfully |
| `2` | Invalid CLI arguments or argument combination |
| `3` | Load failure, including a missing entry/file, invalid JSON, or unsafe reference |
| `4` | Structural, semantic, coordinate, geometry, handedness, or cross-file validation failure |
| `5` | Validated documents could not be assembled into the immutable skeleton |
| `6` | Plotter, rendering, camera, cleanup, or PNG write failure |

Structured errors are written to standard error. If `--input` fails in GUI mode,
the GUI first displays the error and returns the corresponding phase exit when the
window closes.

## Tests

```powershell
$env:UV_NO_EDITABLE = "1"
uv run --package schema3-viewer python -m pytest schema3.0viewer/tests -q
```

The suite uses off-screen rendering and does not require a display, GPU, model
files, or private data.
