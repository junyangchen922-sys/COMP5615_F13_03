# Initial MANO import: preserve editor fingertip separation

## Full-hand follow-up and regression dataset

The first contact-only patch was insufficient: B.JPG had approximately 12 mm
between the closest 3D fingertips and never entered the 6 mm contact gate.
Initial imports now fit all 21 editor XY targets for each hand after scene
alignment. Fixed MANO shape/scale and anatomical constraints remain in force;
the full HaMeR pose supplies rotation continuity and a weak depth prior
(20 mm scene sigma). Editor monocular Z is not treated as measured depth.
The close-contact placement correction described below runs after this fit.

The native solver rejects nonfinite geometry, changed bone lengths or a worse
XY fit. Reaching the evaluation budget alone does not discard an improved
candidate; `numerical_converged` remains false in its diagnostics. This is
MANO fitting, not HaMeR weight fine-tuning, and it cannot establish true 3D
contact from a single photograph.

`scripts/demo_d01/regression_cases.py` freezes locally observed two-hand cases
by photo/request hashes and replays them with the current native environment.
Both hand statuses must be `detected`; failed downstream previews are retained,
duplicate photos are removed, and prior-pose edits are excluded. These cases
are explicitly development regressions with no 3D ground-truth claim. Do not
reuse them as an independent held-out test set after tuning against them.

Example from the repository root:

```powershell
.\.venv\Scripts\python.exe -m scripts.demo_d01.regression_cases `
  --manifest output/two-hand-regression/cases.json `
  --collect "$env:USERPROFILE/Documents/FingerspellingAssetGenerator/d01"
.\.venv\Scripts\python.exe -m scripts.demo_d01.regression_cases `
  --manifest output/two-hand-regression/cases.json `
  --run output/two-hand-regression/new-run
```

Use a new output directory for each run. Compare per-hand XY fitting error,
closest projected fingertip separation, convergence flags and no-op replay
drift in `report.json`. A passed regression means fitting improved and replay
remained stable; it does not certify anatomical or visual correctness.

Local run `output/two-hand-regression/run-01` completed all three cases. Final
XY RMS errors (millimetres in editor scene coordinates, not measured accuracy):

| Case | Left before / after | Right before / after |
| --- | --- | --- |
| B.JPG | 9.52 / 4.93 | 17.28 / 7.06 |
| B (2).JPG | 18.35 / 8.55 | 14.28 / 8.23 |
| A (2).JPG | 57.03 / 3.70 | 29.61 / 3.02 |

All three no-op replays were stable (maximum difference 5.56e-17 m).
B (2) left reached the iteration budget without numerical convergence, despite
improved fit. It remains a review case. The 19 lightweight tests and two native
adapter tests also passed. No HaMeR training or cloud generation was performed.

## Earlier contact-only investigation

The first preview imported the full HaMeR pose with MANO beta=0, then used a
shared wrist-span scale and translation to place the hands in Schema 3 space.
It did not fit the finger targets or preserve interhand contact. Studio then
replaced the editor landmarks with the imported MANO points, making this
disagreement visible in both windows. Initial target error was reported as zero
because diagnostics only read the optional edit error metric.

The local B example (`preview-3300883a7bd0`) reproduced a change from 2.1028 mm
to 32.2911 mm between left landmark 12 and right landmark 8.

The initial import now preserves the closest pair of editor fingertips when
their 3D separation is within 10% of the smaller palm length, capped at 6 mm.
It applies equal and opposite rigid translations and retains the original
separation vector, rather than forcing points to coincide. Per-hand movement
over half the smaller palm length rejects the candidate. XY overlap alone
does not qualify. Rotations, betas, native vertices and bone lengths are
unchanged. Projection translation and depth placement store the correction
so replay and subsequent editing use the same geometry. All imports report
actual landmark error against the supplied targets.

Validation on 2026-09-10:

- Replayed the local photo with its existing HaMeR prediction cache: corrected
  separation 2.1028 mm, no native rejection; each hand translated 15.1538 mm.
- Replayed the resulting complete pose without edits: maximum mesh/point
  drift 5.56e-17 m.
- 18 tests passed across contact alignment, scene alignment, initial edits
  and MANO integration, including separated-depth hands, single hands,
  excessive movement and rigid geometry preservation.
- Inspected local rendered before/after comparison in
  `output/contact-regression/comparison.png`.

This is a bounded layout correction, not a full joint fit or a guarantee of
surface contact, anatomy or absence of interhand intersections. It preserves
one close fingertip pair; multiple simultaneous contacts and differences
between the inferred skeleton and fixed-shape MANO need further fitting.
Wrists may move with the rigid correction. Existing previews keep their saved
geometry: re-detect the photo to exercise the corrected initial import.
