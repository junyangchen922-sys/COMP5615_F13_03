# Fingerspelling Asset Generator · UI Design Guide

Scope: the PySide 6 desktop generator and embedded 3D editing viewport on the `Kaiyi` branch. Updated: 2026-09-07.

## 1. Design direction

Use a quiet studio aesthetic: warm-white backgrounds, light-gray functional areas, blue-gray actions, and gentle tonal transitions.
The interface supports “upload photo → generate skeleton → inspect and adjust joints → save”; the skeleton and photo should receive the largest visual area.

Refer to the [Apple Mac page](https://www.apple.com/mac/) for spacing, text hierarchy, and restrained neutral colors,
while retaining the information density of a desktop editor. Do not copy marketing-page oversized headings, full-screen promotional areas, or excessive whitespace.

- Colors communicate purpose: primary actions, current mode, coordinate axes, and selected joints each have a defined role.
- Large backgrounds may use only low-saturation, low-contrast gradients; buttons and forms use stable solid colors.
- No neon colors, strong purple/blue gradients, glowing borders, gaming HUDs, heavy shadows, or layered glass blur.
- Do not add unrelated decorative icons, floating objects, metric cards, or continuous animations.
- Prefer native Qt controls to preserve keyboard operation, focus, and system input support.

## 2. Typography and hierarchy

The current font sequence is `Segoe UI → Microsoft YaHei UI → sans-serif`.
Prefer Segoe UI for the English Windows UI; Chinese relies on Microsoft YaHei and system glyph fallback. Do not bundle SF fonts merely to imitate Apple.
A future macOS release should use the local system font and recheck dimensions, rather than transplanting web fonts directly into Qt.

| Role | Size (Qt logical px) | Weight | Usage |
| --- | --- | --- | --- |
| Application title | 26 | 600 | Main in-window title, kept on one line |
| Section title | 14 | 600 | Input photo, 3D skeleton, Interaction |
| Body, forms, steps | 13 | 400; steps 600 | No long all-caps button or label text |
| Supporting text | 12 | 400 | Instructions, coordinate semantics, status |
| Text inside 3D view | 9 pt | Regular | WORLD SPACE and grid spacing; rendered by VTK |

Coordinates retain four decimal places and explicitly show `m`; Depth explicitly shows `mm`. Placeholders must not replace field labels.
Continue the existing English product UI, with development guidance written in Chinese. Future localization may wrap text rather than reducing font size to fit long copy.

## 3. Color system

Color and style entry points in code:
[`theme.py`](../fingerspelling-asset-generator/src/fingerspelling_asset_generator/theme.py)。
New UI should use these semantic tokens first; changes to the primary color must also check disabled, hover, focus, and selected states.

| Token / purpose | Color | Rule |
| --- | --- | --- |
| `canvas` / base background | `#F5F5F3` | Warm white |
| Window gradient | `#FAFAF8 → #EDF0F3` | Top left to bottom right, slight luminance change |
| `surface` / primary section | `#FFFFFF` | Input and display areas |
| `surface_soft` / secondary background | `#F0F2F3` | Empty photo state and hover |
| Editor background | `#F7F8F9` | Slight distinction from primary sections |
| `text` / body | `#252A30` | Avoid large areas of pure black |
| `muted` / supporting text | `#606872` | Readable; avoid gray close to the background |
| `border` / container boundary | `#D8DDE1` | Decorative grouping border |
| `control_border` / input boundary | `#87939E` | Stronger than container borders; clearly identifies controls |
| `action` / primary action | `#425F78` | Primary buttons; white text |
| `action_hover` / primary hover | `#354E64` | Darken rather than increase saturation |
| `step` / step badge background | `#E3EAF0` | Step 1, Step 2; text `#354E64` |
| Focus border | `#416F9A` | Keep keyboard focus visible |
| Disabled background / text | `#ECEFF1` / `#707982` | Muted but mode names remain legible |
| `danger` / error | `#A13F42` | Always accompanied by specific error text |
| Viewport top / bottom | `#F6F7F8` / `#DDE3E8` | Light vertical gradient |
| Grid | `#B5BFC8`, 55% opacity | Spatial reference, visually weaker than the skeleton |
| X / Y / Z | `#9C5553` / `#4B7565` / `#486B92` | Muted red, green, blue; labels required |
| Body / left hand / right hand | `#526E8A` / `#97705E` / `#507D78` | Blue-gray, terracotta, gray-green |
| Selected joint | `#B9852D` | Warm gold and an enlarged joint sphere; name also shown in dropdown |

Target at least 4.5:1 contrast for ordinary text and 3:1 for important control boundaries and focus.
The decorative grid does not serve as text or the sole interaction cue; do not increase its contrast until it dominates the skeleton.
Color alone must not indicate mode, coordinate axes, or errors.

## 4. Layout, spacing, and shapes

- Two primary areas follow the workflow: photo input on the left, skeleton viewing/editing on the right.
- Default main window: `1220 × 820`; minimum: `1040 × 740` logical pixels. Smaller sizes severely compress photo and 3D interaction areas and should be prevented.
- Initially allocate approximately 320 px to the left panel, adjustable via splitter; the editing sidebar is 270 px, with remaining width prioritized for the 3D viewport.
- Allow vertical scrolling in the input area and editing sidebar; photos, fields, and buttons must not overlap.
- Window margins: 24 px horizontally, 20 px top, 18 px bottom; major group gap 16 px; local gaps 8–12 px.
- Corner radii: main containers 14 px, ordinary buttons 7 px, inputs 6 px, segmented-control frames 9 px.
- Use thin borders for hierarchy without stacked heavy shadows. Keep generation the clearest primary action in the input stage.
- Empty errors and output paths occupy no layout space; actual errors and paths may wrap.

## 5. Step labels

Always use `Step 1` and `Step 2` instead of standalone `01` and `02`.
Place each step in a separate blue-gray badge with the function name beside it. Badges are not buttons and must not suggest clickable navigation.

Both badges use `64 × 34` logical pixels, 13 px text, and weight 600.
Both sections use 20 px internal padding and top-align badges in the title row so the right-side Reset Camera button cannot shift a badge by increasing row height.
Both are generated by `_step_heading()` in `main_window.py`; do not maintain separate handwritten styles.

## 6. Browse / edit modes

Use two clickable segmented buttons, `Browse` / `Edit joints`, instead of the old checkbox.
A white bordered selected segment indicates the current mode; both names remain visible. Switch immediately without a sliding animation.

| State | Mouse behavior | UI feedback |
| --- | --- | --- |
| No skeleton | Mode buttons disabled; Browse by default | Retain mode names and instructions |
| Browse | Left-drag rotates; wheel zooms | Coordinate editing controls disabled |
| Edit joints | Left-drag edits joints; right-drag rotates; wheel zooms | Coordinate inputs, Depth, and edit actions enabled according to session state |
| Switch to Browse during a drag | Cancel the uncommitted drag | Model and form roll back together, without a spurious undo entry |

Clicking the current mode keeps it selected; clicking the other switches immediately. Support Tab focus and Space activation.
Switching modes does not modify the model. Existing undo, reset, swap, and save rules remain controlled by the editing session.

Instructions appear in both the sidebar and below the viewport and change with the mode. Do not retain static “left-drag to rotate” text in editing mode.

### Coordinate inputs and stepping

X/Y/Z fields no longer embed arrow buttons; place separate increment/decrement buttons to the right, each `28 × 34` logical pixels.
Manual input still commits on Enter or focus loss. External buttons adjust by `0.001 m` and update the model immediately; holding them repeats steps.
Buttons do not first take focus from the input, so typing a value and immediately clicking an arrow commits only one final value.
Every valid step is undoable; reaching a coordinate limit creates no invalid edit. Buttons are disabled in Browse mode, without a selected joint, or while busy.
Buttons support Tab focus and Space activation and have clear axis and step-size descriptions.

## 7. 3D spatial references

Implementation: [`scene_guide.py`](../fingerspelling-asset-generator/src/fingerspelling_asset_generator/scene_guide.py).

The background combines a light gradient and a world-coordinate XZ-plane grid. The grid sits below the skeleton and provides perspective cues;
it is neither a body ground plane nor world Y=0. Grid spacing follows the 1/2/5 series according to sample scale, with actual meters shown at the top left.

The lower-left XYZ indicator follows camera rotation, with `+` signs for positive directions. Coordinate semantics follow the project's `signer_world_v1`:

- `+X`: the signer's own right, projected toward screen left in the default front-facing view.
- `+Y`: up.
- `+Z`: away from the front viewer.

Rotating the camera changes world-coordinate screen projections, not the labels' meaning.
**Depth moves along the current camera direction and must not be called a Z-axis slider.**

The grid is not pickable, is excluded from camera framing bounds, and does not enter Schema data.
Refit the grid only when loading a new sample; keep it stable during dragging, coordinate input, and undo.
`Reset Camera` retains the original front view and coordinate interpretation.
Viewport screenshots include the reference grid and orientation indicator; the standalone Schema Viewer retains its compatible default theme.

## 8. State and interaction quality

- Explicitly cover default, hover, pressed, disabled, focus, and selected button states.
- Numeric inputs and sliders have accessible names; keyboard input offers an alternative to dragging.
- Escape cancels an active joint drag.
- Disable conflicting actions during generation while preserving existing progress and failure feedback.
- Keep buttons approximately 34–44 px high; do not reduce mode controls to tiny hard-to-click icons.
- Scrolled content must be keyboard-accessible; long joint names can be read in the expanded dropdown without forcing a wider sidebar.
- Explain the purpose of any new animation; add none by default. Animation must not be a prerequisite for updating state.

## 9. Development, preview, and acceptance

Double-click `Run-Source-Demo.cmd` at the repository root to load the current branch's source.
`Run-Demo.cmd` launches the packaged release; it was rebuilt on 2026-09-07 with the UI described in this guide.

Run `.venv/Scripts/python.exe scripts/preview_ui.py` to generate empty, browse, edit,
default-size, and minimum-size screenshots under `output/ui-preview/`. Previews use explicitly labeled template skeletons, not model inference results.

Check after changes:

1. Both Step badges are clear in the empty state, and disabled modes remain recognizable.
2. Mouse and keyboard mode switching agree with instructions, control availability, and mouse behavior.
3. Skeleton and form remain synchronized during joint edits, drag cancellation, undo, reset, and save.
4. The XYZ indicator follows camera rotation, while the grid does not jump during edits.
5. Default and minimum windows have no overlapping controls; long sidebar content is reachable by scrolling.
6. Separately check 200% system scaling, long Chinese labels, and screen readers on the target device; screenshots and automated tests do not replace these checks.

Implementation reference: [PyVista orientation widgets](https://docs.pyvista.org/api/plotting/_autosummary/pyvista.plotter.add_axes).
External references provide visual or API background only; project source defines product coordinates and interaction rules.

### Verification record for this change

- Used the current checkout's `src`, generator `src`, and Viewer `src` in `PYTHONPATH`, avoiding an old released package in the virtual environment.
- Final run: `pytest fingerspelling-asset-generator/tests schema3.0viewer/tests -m 'not real_models' -q`: 578 passed; 1 real-model test not run. The real-model flow was separately verified in the packaged EXE.
- Changed files passed Ruff, Pyright, and `git diff --check`.
- Actual Windows Qt/VTK screenshots were inspected for empty, browse, edit, and minimum-window states; tests cover mouse/Space mode switching, drag cancellation, undo, and camera preservation.
- Main text contrast: body/white 14.46:1, supporting text/white 5.64:1, white/primary action 6.69:1, Step text/badge 7.13:1.
- Windows VTK OpenGL-context cleanup diagnostics occurred on test exit; all tests passed, and the standalone preview script rendered and exited normally. Tests also reported an existing unregistered root-level `real_models` marker warning.
- Windows EXE and release parts were rebuilt on 2026-09-07. A real BSL/B photo passed: body and both hands detected, joint editing, reviewed-version save, strict reload, and PNG export succeeded; original output was unchanged.
- No acceptance check for 200% system scaling or screen readers. Preview/verification files in `output` were removed during cleanup and can be regenerated with preview or release-verification scripts.
- Coordinate-button and Step-alignment iteration: 77 editor-panel/main-window tests passed, covering immediate refresh from six axis buttons, undo, no duplicate commit after typing then stepping, and numeric bounds; actual screenshots were rechecked, Ruff and Pyright passed.
