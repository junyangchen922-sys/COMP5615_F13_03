# Source skeleton camera fusion

This correction runs in `build_schema3_documents`, before the source skeleton is
handed to the editor. MANO, preview, drawing and AI remain downstream consumers;
none receives permission to overwrite the source skeleton.

## Root cause

Detected bodies previously bypassed `preserve_image_layout`. Each independently
estimated hand was anchored to a Pose-estimated wrist. Pose wrist displacement
and depth are not constrained by the two Hand detector image observations.
Consequently a successful body detection could actually destroy inter-hand
image relationships. Default-body processing only preserved signer XY, which
also cannot represent the camera plane for a rotated detected torso.

In the supplied A_.JPG, the raw Hand world index chain already bent about 55 and
46 degrees. Image chain turns were about 12 and 9 degrees. This is upstream of
MANO and is not a MANO mesh fitting regression.

## Correction

- Both usable hands share one isotropic image-pixel scale, whether a body was
  detected or defaulted. Convert through the actual camera-to-signer matrix;
  update hand roots and body wrists together. Other body landmarks are retained.
- Preserve existing estimated depth except for two explicitly recorded priors.
  For a long projected finger with both turns <=15 degrees, chord/path >=0.98,
  and projected/spatial length >=0.75, interpolate internal depth by image arc
  length. Preserve XY and endpoint depths. Exclude the thumb, visibly bent,
  short and foreshortened chains; reject corrections over 30% of chain length.
- For tips within 30% of geometric-mean projected palm length, require both
  distal directions to approach the other tip. Exact overlaps require opposed
  directions. Reject conflicting near-equal candidates and excessive depth
  corrections (>250 mm or two projected palm lengths). Translate whole hands
  oppositely in camera depth to align the selected candidate. Never snap XY.
- Record `shared_camera_plane_v2`, corrected chains, contact hypothesis/rejection
  and uncertainty in `metadata.image_observations.layout`. Contact hypotheses
  require review: proximity and approach in one image do not prove 3D contact.
- Invalid/missing observations or degenerate output retain the prior safe
  geometry. No changes are made to the estimator arrays.

These thresholds are conservative engineering priors, not trained parameters
or validated estimates of anatomical accuracy. Scale is not camera-calibrated.
A finger can look straight in projection while bending in depth; monocular
ambiguity is reduced by the gates, not eliminated.

## Validation on 2026-09-10

62 dataset images: all A/B variants and first two images of each other available
class. 16 had two usable assigned hands and passed fusion eligibility; 46 kept
the safe existing behavior. Six cases used the depth-contact hypothesis.
The camera projection consistency residual was below 1e-12 m. This verifies
coordinate consistency, NOT ground-truth 3D accuracy. No training was performed.

For A_.JPG, estimated left-index/right-thumb distance changed from 123.2 mm to
18.7 mm; left index turns changed from 55.2/46.1 to 11.2/9.0 degrees. The 18.7 mm
residual is the detector's approximately 29-pixel tip gap. It is intentionally
retained: exact contact needs improved 2D evidence or explicit user annotation.

273 relevant tests passed; one Windows symlink-privilege test was skipped.
Coverage includes rotated torso frames, image resizing, visible separation,
curved/foreshortened fingers, conflicting/unsupported contacts, excessive depth,
captured real detections, input immutability and read-only preview regressions.
The actual isolated production detector also wrote and reloaded a valid 50-point
Schema 3.0 sample for A_.JPG. Ruff checks passed for changed source/test files.

The captured numeric detections are saved as a regression fixture under
`tests/schema3/fixtures/source_layout_a.json`; they are not ground truth.
Local full evidence (ignored by Git): `output/source-layout/regression/report.json`,
per-case raw/baseline/fused JSON, `output/source-layout/comparison.png`, and
`output/source-layout/production/result.json`.

Reproduce in PowerShell from the repository:

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m pytest tests/schema3 scripts/demo_d01/test_readonly_skeleton.py scripts/demo_d01/test_collision_acceptance.py -q
.\.venv\Scripts\python.exe -m scripts.demo_d01.source_layout_regression --dataset '../Dataset/BSL-Fingerspelling-Dataset/test' --output output/source-layout/regression
```

Restart the app and click **Build editable hand model** to run the corrected
source stage. Updating a previous 3D preview or loading an old editing session
intentionally leaves its existing source skeleton intact.
