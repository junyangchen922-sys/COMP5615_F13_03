# Windows Demo automated test results — 2026-09-06

## Verdict

The non-manual release checks completed successfully for package integrity,
launcher startup, real BSL/B inference, Schema output, automatic joint edit and
reviewed save, image-plane fallback layout, recovery, stability, lint and type
checking.

This is **not full product acceptance**. One test contains a hard-coded checkout
folder name and fails in the actual `COMP5615_F13_03` folder. Manual interaction,
visual image-plane assessment and clean-machine acceptance remain open.

## Tested build and environment

| Item | Observed value |
|---|---|
| Branch commit | `0c721c852bf10cc6f9b51fb27b217d3ebdb4ef3d` |
| Packaged source | `565efb67aa4ce95c476e8943fd8c7d9df7b23354` |
| Package SHA-256 | `e96ca8693ff8ac32c76e2a9cb0fbd202a32a4e5607d6df8c39a2f2f51ed2c99f` |
| OS | Windows 11 Pro x64, build 26200 |
| PowerShell | Windows PowerShell 5.1.26100.9168 |
| Python | 3.11.15 in locked `.venv` |
| Qt | PySide6 6.11.2 |
| Evidence root | `output/demo-acceptance-20260906-0845/` |

The source checkout was ahead of `origin/Kejia_Cao` by the two Kaiyi commits.
Only the untracked test plan was present before execution. Model files copied
from the hash-verified package into the gitignored local `models/` directory for
source-mode tests. Dataset and package sources were not modified.

## Package and launcher

| Check | Result | Evidence |
|---|---|---|
| Six part hashes | Pass; all equal `manifest.json` | `logs/source-model-hashes.txt` and command record |
| Combined archive/extraction | Pass | `logs/package-cold.txt` |
| Isolated cold preparation | Pass, 25.786 s | `logs/package-times.txt` |
| Cache reuse | Pass, 0.195 s | `logs/package-times.txt` |
| Actual `Run-Demo.cmd` entry | Pass, command exit 0; probe process ended normally in 4.27 s | `logs/run-demo-cmd-summary.json` |
| Corrupt part | Pass; copied `part001` rejected before extraction | `logs/corrupt-part-rejection.txt` |

The corruption test used only a disposable copy under `output`; all six tracked
release part hashes still match the manifest afterward.

## Packaged real-image probe

Input: `test/B/B (2).JPG`, SHA-256
`f723e8e39791f8394305521291663703982f49a2cfed3c398bb3d7a32a6837b7`.

| Assertion | Result |
|---|---|
| Body / Left / Right | detected / detected / detected |
| Inference | 1461.3 ms in the first recorded package probe |
| Joint edit saved | true |
| Reviewed strict reload | true |
| Original output unchanged | true |
| Window and skeleton screenshots | saved |

Evidence: `packaged-b-probe/probe-report.json` and its sample directories.

## Image-plane fallback gate

Real MediaPipe inference was run for B2, E1, F1 and M1. All four produced Body
`default`, both Hands `detected`, and applied `shared_image_xy_v1`.

| Case | Image size | 42 image observations | Z unchanged | Wrist alignment | Strict reload / 50 points / PNG |
|---|---:|---|---|---|---|
| B2 (`B/B.JPG`) | 441×250 | Pass | Pass | Pass | Pass |
| E1 (`E/E-.JPG`) | 362×279 | Pass | Pass | Pass | Pass |
| F1 (`F/F-.JPG`) | 441×346 | Pass | Pass | Pass | Pass |
| M1 (`M/M-.JPG`) | 386×362 | Pass | Pass | Pass | Pass |

Each result also records `depth=unchanged` and `metric_calibrated=false`.
Evidence: `real-fallback-results.json` and `real-fallback/<case>/skeleton.png`.
Whether the resulting hand relationship looks sufficiently faithful to the input
is a manual visual acceptance item and is not inferred from these assertions.

The packaged B2 probe also generated valid fallback JSON and screenshots in 677.2
ms. Its overall probe status is `failed` because the current probe requires all
three components to be `detected`; this is a probe limitation, not an inference
failure.

## Error and recovery checks

| Check | Result |
|---|---|
| G1 no-hand image | `NO_HAND_DETECTED`; no output directory; screenshot saved |
| Corrupt JPEG | Rejected at image selection; no output directory |
| B1 after both failures | Pass; edit/save/reload/original-unchanged all true |

Automated unit and UI tests additionally cover blank labels, duplicate Generate,
partial fallback, invalid geometry, output/write/reload failures, worker shutdown,
retry, pending coordinate commits and Save/Discard/Cancel branches.

## Stability

Twenty independent packaged B1 cycles completed. Every cycle performed real
inference, automatic wrist editing, reviewed save, strict reload, original-byte
preservation and screenshot creation.

| Measurement | Minimum | Average | Maximum |
|---|---:|---:|---:|
| Whole probe | 4.65 s | 4.784 s | 4.96 s |
| Model inference | 614.9 ms | 660.6 ms | 700.6 ms |

Result: 20/20 passed, with no residual Demo process. This restarts the packaged
application per cycle; it does not replace a same-process memory-soak test.

## Source regression and static analysis

| Gate | Result |
|---|---|
| Core/Schema | 360 passed, 1 optional HaMeR skip, 4 subtests; 20.46 s |
| Viewer (serial) | 84 passed; 19.74 s |
| Desktop (serial) | 482 passed, 1 failed; 38.51 s |
| Explicit real model | 1 passed; inference 751.9 ms; strict sample and 50-point PNG |
| Ruff | All checks passed |
| Pyright | 0 errors, 0 warnings, 0 information |

The Desktop failure is
`test_installed_source_package_locates_checkout_without_cwd`. Resource discovery
succeeds, but the test then asserts that the checkout folder is literally named
`COMP5615_F13_03_Kaiyi`; this checkout is correctly named `COMP5615_F13_03`.
This should be changed to assert the discovered repository/resource identity,
not one developer's directory name.

Pyright initially reported 19 Viewer interface errors because the non-editable
installed `schema3-viewer` copy was stale. Reinstalling that local workspace
package from the same checkout resolved the issue; the final run is clean.

A concurrent run of real-model rendering and Qt/VTK tests caused one native
OpenGL access violation. The official suites were then run serially: Viewer
passed completely and Desktop completed with only the deterministic hard-coded
folder assertion above. Release testing should keep native GUI/VTK suites serial.
VTK emitted known `wglMakeCurrent` teardown warnings after some passing tests.

## Defects and test-tool gaps

| ID | Severity | Finding | Effect |
|---|---|---|---|
| TEST-001 | S3 test portability | Resource test hard-codes `COMP5615_F13_03_Kaiyi` | Full suite cannot be green in a normally named checkout |
| TEST-002 | S3 test harness | Packaged smoke probe treats expected fallback as failure and skips edit/save assertions | Cannot use it alone to accept Body-default samples |
| TEST-003 | S3 test stability | Concurrent Qt/VTK processes can cause native access violation | Run graphical suites serially |
| DOC-001 | S4 documentation | Historical acceptance text says two-hand placement is deferred | Clarify that XY mapping exists; depth/contact remains deferred |

No S1 or S2 defect was found by the completed non-manual tests.

## Remaining acceptance

The release remains conditionally unaccepted until the manual and clean-machine
items in `DEMO_TEST_PLAN.md` are completed and recorded.
