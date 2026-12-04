# M02: frozen MANO direct SVG / generated-raster tracing experiment

Independent CLI only. Default UI, assets, solver and production SVG are unchanged.
The original source checkout is `72269fdb2b67ea93629795e6238711728b4eee97` on
`experiment/mano-m02-vector-generative-v01`. No commit/push is performed by this experiment.

## Evidence and current boundary

Read `docs/demo/MANO_M02_VECTOR_GENERATIVE_2026-09-09.md` and
`output/mano-m02/final-v01/index.html`. M02-V and offline smoothing are implemented.
New M02-G requests remain blocked until current two-image free quota and effective
Free Quota Only protection are confirmed. Historical G01-B PNGs are tracing controls,
not MANO-conditioned M02 results. No visual/product acceptance is implied.

## Inputs / provenance

`protocol.json` selects AH-2 E left open / E right pointing, and frozen M01-B B-H F
right as failure stress evidence. No rejected B1 candidate is used. Full local/root
rotations and betas=0 remain intact; no 21-point rebuilding or new inference.
`output/mano-m02/frozen-v01/lock.json` freezes actual input files, source hashes,
projection, crop and display scale. Native model: MANO_RIGHT v1.2 SHA-256
`45d60aa3b27ef9107a7afd4e00808f307fd91111e1cfa35afd5c4a62de264767`.
Left physical winding/reflection follows the already verified AH contract.

Needed local dependencies: lawful `D:/Code/mano_v1_2/mano_v1_2/models`, original
`output/mano-m01a/audit-v01/right_neutral.npz`, the AH/B complete-pose NPZ/JSON and
photos named in the protocol, plus `output/g01b/deliverables/{E_05,F_05}/candidate.png`.
Obtain MANO from https://mano.is.tue.mpg.de/ with its licence; do not redistribute
models, full parameters, meshes, photographs or derived outputs without permission.
This experiment does not need new HaMeR inference or weight downloads.

Use the existing repository `.venv/Scripts/python.exe` with NumPy, SciPy, OpenCV,
Pillow, PyVista/VTK, PySide6, requests, pytest and ruff. Rendering imports existing
project code through `common.py`; it does not initialize a production UI. Compute
or cache generation on a new machine follows the M01-A/AH/B README prerequisites.

## Reproduction

Run at repository root. Never overwrite a historical output. Fixed preparation
commands refuse existing directories. For a completely fresh end-to-end run, use a
new checkout/worktree with legally restored dependencies; no hard reset or clean.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$py='.venv/Scripts/python.exe'
& $py scripts/mano_m02/freeze.py
& $py scripts/mano_m02/direct.py --output output/mano-m02/direct-v03
& $py scripts/mano_m02/smooth_trace.py
& $py scripts/mano_m02/generation.py prepare
& $py scripts/mano_m02/quality.py
& $py -m pytest scripts/mano_m02/test_m02.py -q -p no:cacheprovider
& $py scripts/mano_m02/deliver.py
```

For an existing checkout, export to an unused folder with `direct.py --output` or
`smooth_trace.py --image <saved PNG> --output <new folder>`. `quality.py --direct`
selects the direct output and `--output` selects a new QA folder. Full reference
preparation/tests target the documented frozen/v03/v04 paths; they are not a generic
production asset manager. `deliver.py` writes a new final-v01 folder and refuses reuse.

## Rendering / trace versions

- `direct-v01`: rejected incomplete internal edge extraction, retained.
- `direct-v02`: existing rest-geodesic frontmost-boundary extraction; includes crossing
  boundary artifacts. Superseded by v03.
- `direct-v03`: same mesh, pose and projection; computed strict triangle-pair crossings
  are separated from anatomical structure and marked in a diagnostic PNG. This does
  **not** correct geometry or prove all intersection-induced errors removed.
- `03-details-unavailable.svg` intentionally equals the final structural SVG. There
  are no validated MANO palm/nail crease anchors; no old model face IDs, generic
  fallback textures or new hand-authored pose templates are applied.
- `offline-trace-v01`: periodic spline on binary contour, residual waviness.
- `offline-trace-v02`: rejected double-expanded coverage; component merging recorded.
- `offline-trace-v03`: topology checks passed, but visual spikes/backtracking failed;
  explicitly rejected in visual-review.json.
- `offline-trace-v04`: accepted technical candidate using uniform arc-length normals,
  local half-coverage isophote estimate and bounded periodic cubic fitting.
  `trace-v04.json` is the current tracing configuration. Tiny regions below 8 source
  pixels in contour area are kept as unsmoothed polygons; explicit fallback counts
  distinguish those from spline-fit fallback. Curves preserve filled-ink thickness,
  not uniform centreline strokes. Residual bumps/thin-line raster uncertainty remain.

Spline error (0.8 source px) is measured against the *estimated* boundary, with
sampled two-way checks and proper self-crossing rejection. Isophote displacement is
separately bounded by 0.75 px; this is not a single analytic global error guarantee
against the original image. Component/hole counts and component identity checks at
1024px protect tested gaps; they do not prove all subpixel features/anatomy correct.
No 3D mask is applied to any generated/traced PNG.

## API preparation, status and safe continuation

`references-v02/{open,point}` contains photo, actual frozen MANO shaded image,
M02-V structure, uniform prompt, config and hashes. `reference-board.png` is a local
review board; only the three separate, unlabelled images are sent. The photo includes
incidental context from another hand; the prompt explicitly selects the single
reference hand. This does not validate interhand contact or relative depth.

Official docs checked 2026-09-09:
- https://www.alibabacloud.com/help/zh/model-studio/qwen-image-edit-api
- https://www.alibabacloud.com/help/en/model-studio/new-free-quota
- https://www.alibabacloud.com/help/en/model-studio/model-pricing

The dated model is still listed; Chinese docs explicitly state the old Singapore
endpoint remains supported while recommending workspace domains. Reuse the existing
DashScope adapter, region and endpoint; no new provider/region fallback. Public
pricing is not proof of an account's remaining free quota. Account quota guard
confirmation must meet the existing preflight contract and be less than 24 hours old.

The ADMIN user key exists but is not inherited by this terminal. To expose it only
to the current process, without printing or storing it in source:

```powershell
$env:DASHSCOPE_API_KEY=[Environment]::GetEnvironmentVariable('DASHSCOPE_API_KEY','User')
$env:DASHSCOPE_REGION='singapore'
# After recording the user's CURRENT confirmation under the existing schema:
& $py scripts/mano_m02/generation.py call --case open --confirmation <local-confirmation.json>
& $py scripts/mano_m02/generation.py call --case point --confirmation <local-confirmation.json>
& $py scripts/mano_m02/generation.py status
```

No confirmation file is fabricated by this experiment. The permanent
`output/mano-m02/requests-v01` ledger admits at most two POSTs; failed/unknown calls
consume the local allowance. Each selected case may be attempted once. Do not delete
reservations or create a replacement ledger to retry poor results. For a successful
response with a failed download, `generation.py resume-download --request <fingerprint>`
retries only GETs. Synchronous unknown-timeout outcomes have no invented task/poll ID;
inspect provider monitoring/support with any saved request ID, never repeat the POST.

On success, keep all candidates and use `smooth_trace.py --image <downloaded PNG>
--output <new folder>`; preserve request/config/input hashes alongside the trace.
Do not claim measured zero cost without billing evidence. No account bills are read.

## Backup / preservation

New source is uncommitted and not pushed. All M02 output and original licensed/cache
inputs remain ignored/local-only. `source-snapshots/pre-format` preserves code bytes
used before style cleanup (including the post-run blank-image guard); historical
trial SVG/PNGs are retained. Output hashes are integrity records, not off-machine
backups. Freeze and reference manifests retain their actual run hash, not the later
formatted source hash. The final manifest records current source and prior snapshots.
