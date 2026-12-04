# Schema 3.0 Viewer Redesign

## 1. Background and Goals

Existing `caoky2003/3dhand-viewer` is a Python + PyVista/VTK desktop app combining
Schema 2.x compatibility, legacy MediaPipe conversion, sample discovery, animation and rendering.
Rather than adding more compatibility logic, create a new
`schema3.0viewer/` subproject in `COMP5615_F13_03` as an internal visualization/acceptance tool.

The new Viewer aims to:

- Accept only static single-frame Schema 3.0;
- Load only from a sample directory or its `body.json`;
- Validate structure, references, coordinates and cross-file relationships before rendering;
- Assemble Body/left/right hands into one immutable `SignSkeleton`;
- Display a complete upper-body3D skeleton using PyVista;
- Support interactive GUI and headless PNG output;
- Share Schema, Validator and domain models with the main project instead of duplicating contracts.

Also upgrade the production output adapter to Schema 3.0, adding MediaPipe Pose
Landmarker, unified coordinates and deterministic default skeleton templates. Existing MediaPipe/HaMeR hand
inference algorithms are not rewritten, and the separate `3Dhand` repository is not deleted.

## 2. Confirmed Product Boundaries

- Viewer is an internal tool, without browser deployment.
- Stack: Python + PyVista/VTK.
- Viewer lives in independent `schema3.0viewer/` within the target repository; standalone operation outside it is not required.
- Keep directory `schema3.0viewer`; Python distribution is
  `schema3-viewer`, import package `schema3_viewer`.
- Load one sample at a time, without library browsing or previous/next navigation.
- Both Hand files are mandatory, each exactly 21 3D landmarks; missing detections use
  deterministic nondegenerate neutral templates explicitly marked `data_status: "default"`.
- Missing Body uses a deterministic neutral upper-body template, distinguished from detections by
  `data_status`. No nulls, all-zero points, `present: false` or missing slots.
- Static single-frame skeleton only, no animation/playback.
- No Schema 1.x/2.x or legacy migration inside Viewer.

## 3. Chosen Approach

Rewrite Viewer independently while reusing the shared Schema layer.

Copying and gradually trimming the old approximately 800-line monolith was rejected because
input compatibility, animation, scanning, UI and rendering are interwoven and may retain Schema 2.x
behavior. Viewer is also not placed directly in `cv_experiment`, because PyVista UI is a development
aid, not a mandatory dependency for core detection/training.

Use the old repository only as reference for mature camera, skeleton drawing and offscreen algorithms, not its app structure.

## 4. Repository Structure

```text
COMP5615_F13_03/
├── schemas/
│   └── schema3.0/
│       ├── body.schema.json
│       ├── hand.schema.json
│       ├── README.md
│       └── fixtures/
│           ├── valid/ASL_A/
│           ├── invalid_missing_left_hand/
│           ├── invalid_missing_landmark/
│           ├── invalid_wrong_schema_version/
│           ├── invalid_wrong_handedness/
│           ├── invalid_coordinate_system/
│           └── invalid_broken_reference/
├── src/cv_experiment/
│   └── schema3/
│       ├── __init__.py
│       ├── constants.py
│       ├── models.py
│       ├── errors.py
│       ├── loader.py
│       ├── validator.py
│       ├── assembler.py
│       ├── adapters.py
│       ├── templates.py
│       └── connections.py
├── src/cv_experiment/estimators/
│   └── mediapipe_pose.py
├── tests/
│   └── schema3/
└── schema3.0viewer/
    ├── pyproject.toml
    ├── README.md
    ├── src/schema3_viewer/
    │   ├── __init__.py
    │   ├── app.py
    │   ├── renderer.py
    │   ├── camera.py
    │   ├── ui.py
    │   └── cli.py
    └── tests/
```

The root registers `schema3.0viewer` in `uv workspace`. Its distribution depends on
workspace `cv-experiment` and declares PyVista separately so non-Viewer
core work need not install VTK.

## 5. Responsibilities and Data Flow

Only this data flow is permitted:

```text
Sample directory or body.json
    -> Schema3Loader
    -> Schema3Validator
    -> Schema3Assembler
    -> SignSkeleton
    -> ViewerApp
    -> SkeletonRenderer
```

Module responsibilities:

- `Schema3Loader`: normalize entry, read JSON, resolve Hand references and enforce path safety.
- `Schema3Validator`: JSON Schema and cross-file business validation.
- `Schema3Assembler`: validated data to `SignSkeleton`.
- `Schema3Adapter`: inference/default templates to unified Schema 3.0 coordinates.
- `MediaPipePoseEstimator`: extract8 required Body landmarks from the same image.
- `ViewerApp`: coordinate loading, errors, statuses and Scene lifecycle.
- `SkeletonRenderer`: only `SignSkeleton -> PyVista actors`.
- `CameraController`: initial/reset views from complete skeleton bounds.

`cv_experiment.schema3` has no PyVista dependency. Viewer does not read raw JSON fields; Renderer
does not load files, judge schemas, repair data or guess coordinates. Production Adapter handles conversions
and default templates. Viewer renders `detected`/`default` identically while explicitly
showing provenance in status.

## 6. Schema 3.0 Contract

### 6.1 Files

A sample directory contains:

```text
ASL_A/
├── body.json
├── left_hand.json
└── right_hand.json
```

Hand filenames may differ but must be explicitly referenced by `hands.left.file` and
`hands.right.file` in `body.json`; both references are mandatory.

### 6.2 Fixed Fields and Coordinates

All three files have string `schema_version` `"3.0"`. `body.json` type is
`sign_pose`; Hand type is `mediapipe_hand`, with anatomical handedness fixed to
`left` and `right` respectively.

Initially only this coordinate declaration is accepted:

```json
{
  "space": "world",
  "frame": "signer_world_v1",
  "units": "meter",
  "origin": "midpoint(left_hip,right_hip)",
  "x_axis": "signer_right",
  "y_axis": "up",
  "z_axis": "away_from_viewer",
  "axis_handedness": "right-handed"
}
```

`axis_handedness` denotes coordinate chirality, not anatomical Hand `handedness`.
Coordinate declarations must match exactly across all files. `world` means the project's unified
`signer_world_v1`, not raw MediaPipe Hand world landmarks.

`signer_world_v1`: origin at left/right hip midpoint, +X toward the signer's
right, +Y up, +Z away from viewer/camera, meters, right-handed. For a camera-facing
signer this Z matches the cross product of `+X signer_right` and `+Y up`. Adapter must
translate detected/default Body so hip midpoint is exactly `(0, 0, 0)`; declaring only
`right-handed + y_axis up` is insufficient.

### 6.3 Sample Identity and Directory Names

`body.json` requires string `sign_language` and `symbol`, each containing at least one non-whitespace
character; no implicit trim or case conversion on reading:

```json
{
  "schema_version": "3.0",
  "type": "sign_pose",
  "sign_language": "ASL",
  "symbol": "A"
}
```

JSON is the sole source of sample identity. Directory naming `<sign_language>_<symbol>`,
such as `ASL_A/`, is recommended only for human organization. Loader does not compare names with JSON;
renaming directories does not change identity.

### 6.4 Landmark Constraints

`body.json` holds provenance status and landmarks as follows:

```json
{
  "body": {
    "data_status": "detected",
    "landmarks": []
  }
}
```

`data_status` is only `detected` or `default`. Schema 3.0 Body landmarks contain
exactly the following 8 MediaPipe Pose IDs, each once, with no others:
Body landmark：

- 11 `left_shoulder`
- 12 `right_shoulder`
- 13 `left_elbow`
- 14 `right_elbow`
- 15 `left_wrist`
- 16 `right_wrist`
- 23 `left_hip`
- 24 `right_hip`

Each Hand also requires `data_status: "detected" | "default"` and exactly IDs
0 through20 once each. All `x`, `y`, `z` are finite numbers; booleans, strings,
`null`, NaN and Infinity are invalid.

Loader uses strict JSON and `parse_constant` to reject `NaN`, `Infinity` and
`-Infinity` as `INVALID_JSON`. Validator first excludes `bool`,
then accepts `int | float` and checks `math.isfinite`; merely
`isinstance(value, (int, float))` is insufficient because Python `bool` subclasses `int`.

### 6.5 Wrist Alignment

Wrist alignment tolerance is a centralized shared constant:

```python
WRIST_ALIGNMENT_TOLERANCE_M = 0.03
GEOMETRY_EPSILON_M = 1e-6
```

Only after Body/Hand share `signer_world_v1`, check:

```text
distance(body.left_wrist, left_hand[0]) <= WRIST_ALIGNMENT_TOLERANCE_M
distance(body.right_wrist, right_hand[0]) <= WRIST_ALIGNMENT_TOLERANCE_M
```

Schema 3.0 rejects untransformed independent MediaPipe Hand world landmarks. Official Hand
world landmarks use meters but originate near the hand's geometric center and cannot directly compare with Pose
world landmarks. Production Adapter first applies explicit source-axis conversions,
then wrist-relative conversion and anchoring to the corresponding Body wrist. Validator checks already
converted data, never translating/repairing during reading. Renderer preserves coordinates
and draws Body wrist to Hand landmark0.

### 6.6 Missing Detections and Default Templates

Components are all-or-nothing; do not mix individual detected/template points:

- Valid Pose detection with all 8 required points marks Body `detected`; otherwise use a complete neutral
  upper-body template marked `default`.
- Valid21-point Hand detection is adapted/anchored and marked `detected`;
  otherwise use a complete neutral open-hand template marked `default`.
- Hand templates mirror each other with nondegenerate metric lengths, anchored to current Body wrists.
- Detected hands anchor to default Body wrists when Body is missing.
- If Body and both hands are missing, still generate a complete all-default Schema 3.0 sample; three
  `data_status` fields let callers recognize this.

Template coordinates, source-axis conversions and tolerances are centralized, with snapshot, nondegeneracy, mirroring and
wrist-alignment tests. No scattered magic coordinates in Adapter.

### 6.7 Reference Safety

Hand references must be relative JSON paths resolving inside the sample. Reject absolute paths, URLs,
traversal, cross-sample references and non-JSON files. Use `Path.resolve()`
on both sample and target to resolve symlinks/junctions before ancestry checks;
do not use string prefixes. An in-sample symlink pointing outside must raise
`UNSAFE_FILE_REFERENCE` before reading target content.

### 6.8 JSON Schema Version and Extensions

`body.schema.json` and `hand.schema.json` use JSON Schema Draft 2020-12:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "additionalProperties": false
}
```

All core objects have `additionalProperties: false`, rejecting unknown/misspelled fields. Extensions
belong only in optional explicit `metadata`, never arbitrary top-level fields.
Existing Schema 3.0 semantics stay frozen; more Body points or changed structures require a new version.

## 7. Shared Domain Model

Use frozen Python `dataclass` with immutable nested collections:

```text
Vec3
CoordinateSystem
HandSkeleton
BodySkeleton
SignSkeleton
```

`HandSkeleton.landmarks` is `tuple[Vec3, ...]`, never appendable `list`; other
sequences are tuples and mappings read-only value objects/immutable representations. `HandSkeleton` stores
handedness, data status and 21 ID-sorted `Vec3`.
`BodySkeleton` stores status and named fields such as `left_shoulder`, `right_shoulder`,
isolating Renderer from numeric IDs. `SignSkeleton` stores Schema version, sign language,
letter, coordinates, Body and both hands.

Assembler accepts only three validated documents. Failure in loading, validation or assembly never
returns a partial model.

## 8. Error Model

All expected errors use shared `Schema3Error`, containing at least:

```text
code
phase
message
file
field_path
expected
actual
```

`phase` is `Literal["load", "validate", "assemble", "render"]`. CLI maps
exit codes from phase, not guesses from error-code strings.

Stable error codes include:

```text
INVALID_JSON
INPUT_NOT_FOUND
MISSING_BODY_FILE
MISSING_HAND_FILE
UNSAFE_FILE_REFERENCE
UNSUPPORTED_SCHEMA_VERSION
INVALID_BODY_SCHEMA
MISSING_BODY_LANDMARK
INVALID_HAND_SCHEMA
INVALID_HANDEDNESS
INVALID_LANDMARK_COUNT
DUPLICATE_LANDMARK_ID
MISSING_LANDMARK_ID
INVALID_LANDMARK_ID
INVALID_COORDINATE
COORDINATE_SYSTEM_MISMATCH
WRIST_ALIGNMENT_ERROR
DEGENERATE_GEOMETRY
ASSEMBLY_ERROR
RENDERING_ERROR
```

GUI/CLI share the same error object. GUI shows code, file, field, reason, expected and actual
values, not console-only messages. CLI uses section9.2 exit codes.

### 8.1 Validation Pipeline and Error Precedence

Fail fast with fixed stages/precedence:

```text
1. Strict JSON parse and file loading
2. Version/type pre-check
3. Basic JSON Schema structure
4. Landmark semantic validation
5. Cross-file validation
6. Geometric validation
```

JSON Schema checks outer structure, required properties, object shapes and unknown fields. Landmark-array
counts, ID range/uniqueness and coordinate legality belong to domain validation for precise
codes rather than collapsing everything into `INVALID_BODY_SCHEMA` / `INVALID_HAND_SCHEMA`.

For multiple errors in one stage, order files Body, Left Hand, Right Hand, then
landmark-array indices and fields. Layer precedence:

```text
INVALID_JSON
  -> UNSUPPORTED_SCHEMA_VERSION
  -> INVALID_BODY_SCHEMA / INVALID_HAND_SCHEMA
  -> COORDINATE_SYSTEM_MISMATCH
  -> DEGENERATE_GEOMETRY
  -> WRIST_ALIGNMENT_ERROR
```

Within each file, landmark semantics use this order:

```text
Body:
    DUPLICATE_LANDMARK_ID
      -> INVALID_LANDMARK_ID
      -> MISSING_BODY_LANDMARK
      -> INVALID_COORDINATE

Hand:
    INVALID_LANDMARK_COUNT
      -> DUPLICATE_LANDMARK_ID
      -> INVALID_LANDMARK_ID
      -> MISSING_LANDMARK_ID
      -> INVALID_COORDINATE
```

If all 8 required Body IDs exist uniquely, count is naturally8; do not add
`INVALID_LANDMARK_COUNT` that masks `MISSING_BODY_LANDMARK`. Check illegal IDs before missing
ones: replacing ID5 with 25 in a21-point Hand consistently returns
`INVALID_LANDMARK_ID`, not the derived `MISSING_LANDMARK_ID`.

### 8.2 Error Phase and CLI Mapping

```text
load -> exit 3
    INPUT_NOT_FOUND
    MISSING_BODY_FILE
    MISSING_HAND_FILE
    INVALID_JSON
    UNSAFE_FILE_REFERENCE

validate -> exit 4
    UNSUPPORTED_SCHEMA_VERSION
    INVALID_BODY_SCHEMA
    MISSING_BODY_LANDMARK
    INVALID_HAND_SCHEMA
    INVALID_HANDEDNESS
    INVALID_LANDMARK_COUNT
    DUPLICATE_LANDMARK_ID
    MISSING_LANDMARK_ID
    INVALID_LANDMARK_ID
    INVALID_COORDINATE
    COORDINATE_SYSTEM_MISMATCH
    DEGENERATE_GEOMETRY
    WRIST_ALIGNMENT_ERROR

assemble -> exit 5
    ASSEMBLY_ERROR

render -> exit 6
    RENDERING_ERROR
```

A nonexistent Hand referenced by `body.json` therefore consistently raises
`MISSING_HAND_FILE + phase=load + exit 3`. Argument-parser errors return
exit2 before these stages; success returns0. A nonexistent input entry returns
`INPUT_NOT_FOUND`; an existing directory missing `body.json` returns
`MISSING_BODY_FILE`。

## 9. Viewer Behavior

### 9.1 Launching

```powershell
# Open GUI, then select a sample
uv run --package schema3-viewer schema3-viewer

# Load a directory or body.json directly
uv run --package schema3-viewer schema3-viewer --input <path>

# Generate a headless acceptance screenshot
uv run --package schema3-viewer schema3-viewer --input <path> --output preview.png --no-gui
```

### 9.2 CLI Arguments and Exit Codes

`--no-gui` requires both `--input` and `--output`. Initially `--output` accepts only
`.png` paths, not other image formats, video or interactive-window redirection. Validate argument combinations
before reading input.

Fixed exit codes:

```text
0 = success
2 = CLI argument error
3 = input/file loading error
4 = Schema validation error
5 = assembly error
6 = rendering/output error
```

### 9.3 GUI

GUI provides only:

- `OPEN SAMPLE`
- `RESET CAMERA`
- Mouse rotation, pan and wheel zoom
- Sample language, letter, Schema version, landmark count and separate Body/Left Hand/Right Hand
  `detected/default` statuses
- Structured error panel

File selection accepts sample directories and `body.json`, without animation, sample lists, previous/next,
depth guides, legacy compatibility or old custom rotation controls.

### 9.4 Rendering

- Distinct fixed colors for Body, left and right hands.
- Spheres for landmarks, lines/tubes for bones.
- Standard MediaPipe Hand connections centralized in shared `connections.py`.
- Body connections include arms, shoulders, torso sides and hips.
- Connect Body wrists to corresponding Hand landmark0.
- Point/bone radii scale to full skeleton bounds.
- After loading, compute bounds/center/radius from all 50 points and fit camera.

Body wrist and corresponding Hand landmark0 are topologically the same joint. Renderer uses centralized
`GEOMETRY_EPSILON_M` for bridges: draw when distance exceeds epsilon;
otherwise create no zero-length line/tube actor.

Load, Validate and Assemble occur outside the current Scene:

- Success: remove old skeleton actors atomically and commit the complete new skeleton.
- Failure: commit no partial new skeleton, clear existing skeleton actors and show structured errors.

Never display skeletons assembled from partially parsed input. This guarantees
transactional loading/no partial render, not preserving the old Scene after failed replacement.

## 10. Testing Strategy

### 10.1 Schema and Validator

Test:

- Valid Schema 3.0;
- Schema 2.x or missing version;
- Fewer/more Body landmarks or IDs outside11–16/23/24, enforcing exactly 8;
- Missing left/right Hand files;
- Hand with 20 or22 landmarks;
- Duplicate, missing or out-of-range IDs;
- Wrong anatomical handedness;
- Missing required Body landmarks;
- String, boolean, `null` and nonfinite coordinates;
- Strict JSON rejection of `NaN`, `Infinity`, `-Infinity`;
- Inconsistent units, space, frame, origin, x_axis, y_axis, z_axis or
  axis_handedness across three files;
- In unified `signer_world_v1`, any Body wrist/corresponding Hand0
  distance exceeding `WRIST_ALIGNMENT_TOLERANCE_M`;
- Independent untransformed MediaPipe Hand world coordinates;
- Degenerate Hand bounding-box diagonal or Body shoulder width at/below
  `GEOMETRY_EPSILON_M`;
- Absolute paths, URLs, traversal, cross-sample references and symlink/junction escape;
- Missing, blank or non-string `sign_language` / `symbol`;
- Draft 2020-12 rejects unknown/misspelled core fields;
- Multifault fixtures consistently return the first established-precedence error.

### 10.2 Production Adapter and Defaults

Test:

- Successful Pose/both hands mark all three `detected`;
- Missing Body, either hand or all detections use complete corresponding `default` templates;
- Hand world coordinates enter the unified frame after axis conversion, wrist-relative conversion and Body anchoring:
  frame；
- Neutral templates are nondegenerate, mirrored, metric and exactly wrist-aligned;
- Existing MediaPipe/HaMeR regression fixtures remain compatible;
- Schema 3.0 output adapter writes three files and passes Loader/Validator/Assembler
  end to end.

### 10.3 Assembler

Complete inputs must deterministically yield immutable `SignSkeleton`, correct hand mapping and named Body fields
from numeric IDs; errors yield no partial model. Attempt nested landmark mutations/appends
to verify frozen dataclasses contain no mutable list/dict escape.

### 10.4 Renderer and Camera

Validate through PyVista offscreen rendering:

- All21 points per hand and 8 Body points appear;
- Correct Hand/arm/torso/wrist connection counts;
- Exact wrists create no zero-length actors; nonzero offsets within tolerance create bridges;
- Camera bounds contain all 50 points;
- Reset restores computed view;
- Reload leaves no old actors;
- Valid fixtures create nonempty PNGs.

Avoid fixed pixel-perfect screenshot assertions vulnerable to VTK/GPU differences.

### 10.5 CLI and UI Controller

- Valid samples succeed;
- Invalid arguments/stages return specified `2/3/4/5/6` codes;
- Every stable error has correct phase/exit mapping;
- Error output includes code, file and field;
- GUI failure clears skeleton actors;
- GUI correctly displays Body/both-hand `detected/default` status;
- File selectors use dependency injection, not automated desktop clicks.

## 11. Acceptance Criteria

Completion requires:

- Committed Schema 3.0 JSON Schemas, shared models, Validator, Assembler and fixtures;
- Viewer accepts only Schema 3.0;
- GUI loads valid `ASL_A` from directory or `body.json`;
- Exactly8 Body +21 per hand =50 points;
- Visible Body, arms, hands and wrist connections;
- Working rotation, pan, zoom, reset and auto-fit;
- CLI creates nonempty PNG from the same fixture;
- Every invalid fixture blocks rendering with expected code;
- Ruff, Pyright, shared/Viewer/existing project tests pass;
- README covers inputs, environment, GUI/headless use;
- No existing MediaPipe/HaMeR inference regression;
- Pose Landmarker, default templates and unified conversion integrated into production;
- Production Schema output upgraded to 3.0, passing existing algorithm regressions and
  new Schema integration tests.

## 12. Implementation and Commit Boundaries

Split into independently reviewable capabilities:

1. Schema 3.0 Draft 2020-12 schemas, valid/invalid fixtures and docs;
2. Shared models/errors, strict JSON and structural validation;
3. Safe Loader, cross-file Validator and Assembler;
4. MediaPipe Pose, unified Adapter and deterministic defaults;
5. Production Schema 3.0 output integration/algorithm regressions;
6. Viewer workspace, Renderer and Camera;
7. GUI, CLI, exit codes and errors;
8. Offscreen tests, end-to-end acceptance and README.

Do not combine Schema, Renderer, UI and all tests into one giant change. Detailed file steps, test
order and commits will be defined in an implementation plan after design approval.

## 13. Technical References

- [Official MediaPipe Hands documentation](https://github.com/google-ai-edge/mediapipe/blob/master/docs/solutions/hands.md?plain=1):
 21 world landmarks in meters, origin near the hand's geometric center.
- [MediaPipe Pose Landmarker Python definitions](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/python/vision/pose_landmarker.py):
  Confirms shoulder, elbow, wrist and hip IDs.
- [Python `json` documentation](https://docs.python.org/3.10/library/json.html): default decoder accepts
  nonstandard NaN/Infinity; `parse_constant` can reject them.
- [Python `bool` documentation](https://docs.python.org/3/library/stdtypes.html#boolean-type-bool):
  `bool` subclasses `int`, so coordinate validation must explicitly reject booleans.
