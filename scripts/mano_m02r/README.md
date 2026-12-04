# M02-R v01: native-resolution Qwen verification

Completed Plan A: one real 2048*2048 PNG received; no further calls authorized by this run.
Request: 72f62f03-a5fd-96c7-bd27-ff25a969549c. Original PNG SHA-256:
0b1b84fd30f28670037f953961c10c0a184fba456529ac53fdb26c71c6d65e80.
Read docs/demo/MANO_M02R_NATIVE_RESOLUTION_2026-09-09.md and output/mano-m02r/index.html.
Partial visual improvement; no anatomy, production or visual acceptance implied.

## Frozen protocol

Historical E G01-B 1024 PNG versus one new native2048 PNG. Exact dated Qwen model,
Singapore, reference bytes/order, prompt, negative_prompt, seed7391, prompt_extend=false,
watermark=false retained. Only HTTP parameters.size changed. Reference is historical
Hands Rigged, not new MANO. Local max_total_images=1; budget is already consumed.
protocol.json locks original request fingerprint, inputs, and M02/G01-B helper hashes.
Same seed is not cross-size determinism. Palm/wrist lines changed in the actual result.

## Offline reproduction

Dependencies: existing .venv with Pillow, NumPy, SciPy, OpenCV, PySide6, requests, pytest;
actual browser check additionally requires installed Microsoft Edge.
Uses frozen scripts/mano_m02 and scripts/g01b; do not edit them to match a newer baseline.
HEAD alone lacks the uncommitted experiment tools. Recover the recorded source snapshots
and legally obtained inputs before attempting a new-machine replay.

From repository root, for existing outputs, inspection/checks only:

    $env:PYTHONDONTWRITEBYTECODE='1'
    $py='.venv/Scripts/python.exe'
    & $py scripts/mano_m02r/experiment.py status
    & $py -m pytest scripts/mano_m02r/test_m02r.py -q -p no:cacheprovider --basetemp output/mano-m02r/unit-recheck-new
    & $py scripts/mano_m02r/review.py

review.py updates only M02-R review panels, audit and index from existing results.
In a NEW isolated local recovery copy with authorized original sources, the stages are:

    & $py scripts/mano_m02r/experiment.py prepare
    & $py scripts/mano_m02r/compare.py offline
    # Restore the saved real request ledger and PNG; do NOT issue a new generation.
    & $py scripts/mano_m02r/compare.py evaluate
    & $py scripts/mano_m02r/review.py

prepare/offline/evaluate refuse existing stage directories; do not remove reservations
or original output folders to rerun. Use a separate recovery checkout. Existing PNG is
sufficient for all offline stages. No new request is necessary for reproduction.

## Request protection and evidence

The user verified 98 currently usable images and authorized this run. The previously
explicit effective Free Quota Only confirmation was less than24h old at execution.
Exact expiry is unknown/null; account bills and post-call balance were not queried.
This is user-verified account evidence, not an independent console/billing query.

quota_check retains shared free-only/region/key/model/balance checks. If expiry is supplied,
it must be timezone-aware and >5min ahead. Unknown expiry requires a fresh <=15min usable
balance assertion plus explicit effective-guard evidence <=24h. Neither is inferred from
public pricing. The template is intentionally invalid. No paid or regional fallback.

The completed call used experiment.py call --confirmation <ignored-local-evidence>.
Do not execute it again: the fixed ledger permits one POST; unknown outcomes reserve budget.
A received-success/download-failure can only use resume-download (GET-only), never new POST.
No such recovery is needed now. Signed temporary URLs remain in the ignored private file.
API key was read from local DASHSCOPE_API_KEY; never copied to configuration or logs.

## Evaluation and limits

Native PNG bytes and independent raw GET copy match. Actual output is2048x2048; no local
upscale is represented as native generation. The2048-to1024 image is separately labelled
Lanczos. Frozen M02 v04 normalizes to1024 before tracing; this is not a native2048 tracer.
M02-S is not adopted. Curves/thresholds were not tuned for the new result.

The five evaluation regions were fixed before calling. Same-spatial4x PNG comparison uses
nearestx4 for1024, nearestx2 for2048. SVG is actually rendered at4096 then cropped.
Native pixel crops use1:1 pixels and therefore different physical footprints.
Shared display crop[240,320,740,810] removes common blank margins without individual scaling.
No registration, 3D mask clipping, pose change, prompt change or manual raster/path retouch.

Actual XML/currentColor/transparent rendering and Edge/Qt checks are recorded. New SVG has
six protected tiny-region polygon fallbacks; microholes can be stepped. The frozen manifest
path_cubic_segments label includes fallback segments; svg-audit.json separately counts actual
C and L commands. Topology against each thresholded image is not anatomy validation.

## Protection and storage

Branch experiment/mano-m02r-native-resolution-v01; baseHEAD72269fdb2b67ea93629795e6238711728b4eee97.
No commit or push. Existing M02/M02-S work and1243 protected files retain original hashes.
New source/report remain uncommitted; all output/mano-m02r files are ignored/local only.
Before-live source/report and source-snapshot-live-final are local snapshots, not offsite backup.
Do not upload photos, licensed assets, derivatives, model weights or credentials without permission.
The run is complete and stopped; no new model calls or default changes follow automatically.
