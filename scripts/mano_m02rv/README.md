# M02-RV v01: native PNG tracing, offline only

Result: partial native-resolution benefit; B and C2 fail conservative micro-connectivity
checks on the2048 main image. C1 overfit and renders blank in Qt. No candidate is adopted.
See docs/demo/MANO_M02RV_NATIVE_VECTOR_2026-09-09.md and output/mano-m02rv/review/index.html.

## Inputs / dependencies

Original: output/mano-m02r/comparison/actual-original-2048.png
SHA256: 0b1b84fd30f28670037f953961c10c0a184fba456529ac53fdb26c71c6d65e80.
No new API calls or model assets. Existing .venv: Pillow, NumPy, SciPy, OpenCV, PySide6,
psutil, pytest, ruff; Edge installed for actual browser checks.
Existing frozen M02/G01-B helpers are required. The M02-S path decoder is used only by
check_outputs.py, never its candidate refitting algorithm. No new dependencies downloaded.

## Reproduce in a separate recovery checkout

Recover legally held input PNG, frozen M02 config/source, and this source version first.
HEAD alone does not contain the currently uncommitted M02/M02-S/M02-R/M02-RV tools.
All run directories refuse overwriting. Do not clear original directories to rerun.
No generation command exists in this experiment.

    $env:PYTHONDONTWRITEBYTECODE='1'
    $py='.venv/Scripts/python.exe'
    & $py scripts/mano_m02rv/native_trace.py A
    & $py scripts/mano_m02rv/native_trace.py B
    & $py scripts/mano_m02rv/native_trace.py C
    & $py scripts/mano_m02rv/native_trace.py C2
    & $py scripts/mano_m02rv/evaluate.py
    & $py -m pytest scripts/mano_m02rv/test_rv.py -q -p no:cacheprovider --basetemp output/mano-m02rv/unit-new

C reproduces the rejected expensive C1 experiment (about61s), not the chosen strategy.
C2 changes only tiny contours relative to B. C1/C2 configuration records explain order.
Each command runs offline. Rejected routes retain candidate-N.svg and native renders;
no final.svg is created. Return code0 means run completed, NOT quality accepted: inspect
manifest.status and attempts. The gallery deliberately displays candidate0 for each route.

Optional F regression, do not include in the same-image resolution comparison:

    & $py scripts/mano_m02rv/native_trace.py A --image output/g01b/deliverables/F_05/candidate.png --output output/mano-m02rv/regression-F/A
    & $py scripts/mano_m02rv/native_trace.py B --image output/g01b/deliverables/F_05/candidate.png --output output/mano-m02rv/regression-F/B
    & $py scripts/mano_m02rv/native_trace.py C2 --image output/g01b/deliverables/F_05/candidate.png --output output/mano-m02rv/regression-F/C2
    & $py scripts/mano_m02rv/check_outputs.py

check_outputs requires the main A/B/C1/C2 runs and F results. It performs actual browser,
Qt color/alpha and sampled path checks and writes only new checks folders.
Additional F tiny diagnostic crop is recorded in review/regression-F/tiny-region.json;
it is not a tracing parameter. Native output quality panels render SVG at4096, not upscale
1024 screenshots. Failure connectivity panels separately label native raster nearestx4.

## Contract

image_native composites transparency on white, keeps actual2048 samples, no thumbnail.
Boundaries use original grayscale interpolation; binary nearest expansion tracks identities.
Fitting uses native coordinates with explicit area/length/raw-sampling scale rules.
Output viewBox512 is only a final vector transform, not source bitmap resolution.
Native parameters and stage sizes appear in every B/C manifest; fitting.py exposes scales
that were implicit constants in frozen M02. Shared files are not modified.

Tests cover native decode, grayscale sample dimensions, scaled fitting equivalence,
coordinate round trip, merged gap, relocated equal-count hole and short-line deletion.
Structure gates use both black and white8-connected identities. Contour-hierarchy hole
counts differ at diagonal contacts; multiple grayscale thresholds are recorded, none is
anatomy truth. Sampled self-crossing checks are not continuous/cross-path guarantees.

## Local state / backup

Branch experiment/mano-m02rv-native-vector-v01, HEAD72269fdb2b67ea93629795e6238711728b4eee97.
No commit/push. All prior uncommitted work remains. output/mano-m02rv is ignored/local only.
protection.json is a hash audit, not backup. source-snapshot-final is local recovery material,
not an offsite copy. Never upload licensed models, source photos or private API data.
Default UI, models, solvers and production SVG behavior remain unchanged. Stop after this run.
