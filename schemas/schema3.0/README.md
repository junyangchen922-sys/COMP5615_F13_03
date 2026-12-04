# Schema 3.0 JSON contract

`body.schema.json` and `hand.schema.json` are JSON Schema Draft 2020-12
descriptions of one static, single-frame sign sample. The production loader adds
deterministic semantic, geometry, path, and cross-file validation that JSON Schema
alone cannot express.

## Sample layout and entry point

A logical sample consists of exactly one Body entry document and the two Hand
documents it references. Consumers ignore unrelated sibling entries in the
containing directory; the production writer separately requires a dedicated
output directory before replacement. Producers use these default names:

```text
ASL_A/
  body.json
  left_hand.json
  right_hand.json
```

Consumers accept the sample directory or its file named exactly `body.json`.
`body.json`'s `hands.left.file` and `hands.right.file` values are authoritative;
Hand files may use other safe relative `.json` paths.

## Body document

Required top-level fields are:

| Field | Exact contract |
| --- | --- |
| `schema_version` | string constant `"3.0"` |
| `type` | string constant `"sign_pose"` |
| `sign_language` | non-whitespace string |
| `symbol` | non-whitespace string |
| `coordinate_system` | exact `signer_world_v1` object below |
| `hands` | objects `left.file` and `right.file` |
| `body` | `data_status` plus `landmarks` |

`metadata` is the only optional top-level extension object. Unknown properties in
core objects are rejected.

`body.landmarks` must contain each of these IDs exactly once and no other ID:

| ID | Meaning |
| ---: | --- |
| `11` | left shoulder |
| `12` | right shoulder |
| `13` | left elbow |
| `14` | right elbow |
| `15` | left wrist |
| `16` | right wrist |
| `23` | left hip |
| `24` | right hip |

## Hand documents

Each referenced Hand document requires:

| Field | Exact contract |
| --- | --- |
| `schema_version` | string constant `"3.0"` |
| `type` | string constant `"mediapipe_hand"` |
| `handedness` | `"left"` for the left role, `"right"` for the right role |
| `data_status` | `"detected"` or `"default"` |
| `coordinate_system` | exact `signer_world_v1` object below |
| `landmarks` | exactly IDs `0` through `20`, each once |

`metadata` is the only optional top-level extension object. Anatomical handedness
must match the Body reference role; file names alone do not establish handedness.

Every landmark in every file has exactly `id`, `x`, `y`, and `z`. Coordinates must
be finite, non-boolean JSON numbers. Strings, `null`, booleans, `NaN`, `Infinity`,
and `-Infinity` are invalid; strict JSON parsing rejects the non-standard numeric
tokens before semantic validation.

## Exactly 50 points

A valid assembled sample always contains:

```text
8 Body + 21 anatomical-left Hand + 21 anatomical-right Hand = 50 points
```

Canonical consumer order is Body IDs `11,12,13,14,15,16,23,24`, left Hand IDs
`0..20`, then right Hand IDs `0..20`. The training feature vector flattens XYZ in
that order and therefore has exactly 150 values.

## `signer_world_v1`

All three documents must repeat this exact coordinate object:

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

When Pose is usable, the producer derives the origin from the hip midpoint, +X
from left hip to right hip, +Y from hips toward shoulders after orthogonalisation,
and +Z by the right-handed cross product. Hand shapes are fitted to their metric
reference, transformed into this frame, and anchored at the corresponding Body
wrist.

The Body shoulder width and each Hand bounding-box diagonal must exceed `1e-6`
metres. Hand landmark 0 must be within `0.03` metres of its corresponding Body
wrist.

## Detection provenance and defaults

Each Body or Hand component independently declares:

- `"detected"`: a usable estimator result produced that component's geometry.
- `"default"`: the producer substituted the deterministic, non-degenerate neutral
  template because the detection was missing, malformed, non-finite, degenerate,
  unassigned, or had incompatible handedness.

`default` is provenance, not absence or invalidity. Both Hand files and all 50
points remain mandatory. Default hands are mirrored, scaled neutral templates
anchored exactly to the corresponding Body wrist. The default Body raises both
elbows slightly and places both wrists forward at chest height. If Body defaults
but a Hand is detected, the detected Hand is anchored to the default Body wrist.
If everything is absent, the producer still writes a complete all-default sample.

## Hand-reference path rules

Each `hands.<side>.file` value must be a non-empty, relative JSON path. The loader
rejects:

- absolute paths, drive-qualified paths, URLs, and network locations;
- `..` traversal or any resolved target outside the sample directory;
- non-`.json` references, missing targets, and directory targets;
- symlink or junction escapes from the resolved sample directory.

Producer references must additionally be distinct, must not collide with
`body.json`, and must not have file/ancestor conflicts with one another. The
writer only replaces a dedicated Schema sample directory; it refuses a target
containing unrelated entries that would otherwise be removed.

All documents are UTF-8 strict JSON. Loading is read-only: it neither repairs nor
migrates a sample.

## Fixtures

`fixtures/valid/ASL_A` is a deterministic complete sample. Its Body and left Hand
use default placeholders, while its dominant right Hand is a non-coplanar,
MediaPipe-detected ASL A handshape. `fixtures/valid/DOUBLE_THUMBS_UP` is a
fully detected, non-coplanar `GESTURE` sample with both hands raised at the
chest. Each `invalid_*` directory contains one named contract break covering
missing files or landmarks,
unsupported version, wrong handedness, coordinate mismatch, or an invalid file
reference. Negative fixtures exist to prove rejection and are not supported input
examples.


## Image-plane observations and fallback placement

The producer supplies the decoded image size to `build_schema3_documents`.
When present, `body.json.metadata.image_observations` records:

- `version: 1`, `image_width_px`, `image_height_px` and the input-image coordinate
  convention (top-left origin, X right, Y down; before the signer-frame sign flip).
- `hands.left/right.available`; available hands contain all 21 `landmarks`
  with `id`, `x_normalized`, `y_normalized`, `x_px`, `y_px`.
- `right_minus_left_wrist_px` when both observations are available. Left/right
  are anatomical estimator assignments, never a sort by image X.
- `layout.applied`, plus either a skip `reason` or the applied transform:
  `method`, `scale_m_per_px`, `scale_source`, `image_anchor_px`, `world_anchor_m`,
  `x_sign`, `y_sign`, `depth`, `body_anchor`, and `metric_calibrated`.

Pixel coordinates are continuous image coordinates: `u = x_normalized * width`,
`v = y_normalized * height`. Only finite X/Y inside [0,1] are eligible; image Z
is not used or serialized. Both hands use the same input-image frame. A missing
observation is recorded with `available: false`, never fabricated from a template.

With Body `default` and both Hand components `detected`, usable observations are
mapped by `shared_image_xy_v1`:

```text
c = midpoint(left image wrist, right image wrist) in pixels
A = midpoint(default Body wrists) in world X/Y
s = median(existing projected hand bone length / corresponding pixel bone length)
X = A.x - s * (u - c.x)
Y = A.y - s * (v - c.y)
Z = existing Z (unchanged)
```

The ratio pool contains non-degenerate standard edges from both hands. The shared
scale respects image aspect ratio and preserves every cross-hand pixel offset
up to the common scale/sign flip, including projected contact. It is an estimated
display scale, not a calibrated metric reconstruction. All 42 X/Y positions use
this transform, including local finger shapes. Body wrists are updated to match;
Body hips, shoulders, elbows and statuses are retained. A degenerate resulting
edge, non-finite coordinate or coordinate outside +/-5 m rejects the correction
as a whole and retains the original skeleton with a skip reason.

Detected Body, missing/unusable hands and missing scale evidence keep the existing
placement. Calls without `image_size` retain the legacy output without added
observations. Existing Schema 3.0 readers remain compatible because the extension
uses the existing optional metadata object and the 50-point model is unchanged.
The shared Loader continues to read the already corrected world coordinates;
no viewer-side coordinate conversion is needed.

Observations describe the original inference image, not subsequent joint edits.
Reviewed versions retain them alongside separate review metadata. No temporal
tracking, visibility inference, depth recovery or automatic contact constraint
is introduced. Image-plane coincidence does not assert physical 3D contact.
