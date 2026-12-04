# G01-B: 3D-guided raster edit and true-vector trace

Route: `generative-3d-guided-raster-trace-v0.1`. Independent experiment. No default
UI, hand model, solver, production SVG exporter or old baseline changes. No training.
No fixed-letter drawing rules: `cases.json` selects evidence; prompt/trace logic
never branches on the case name. E/F are pilot cases, not product templates.

## What is implemented and what is not established

- Frozen local source-photo / shaded-model / structure-SVG preparation and hashes.
- Synchronous DashScope HTTP adapter; fixed requested snapshot, secret-free status,
  durable request reservation, timeout/error state, limited GET download recovery.
- Real vector ink outlines with transparent holes and `currentColor`; no PNG embedding.
- Qt / Edge rendering comparison and separate offline-control / real-candidate galleries.
- No claim of correct finger count, gesture, anatomy, 3D reconstruction or contact.
- No real Qwen candidate was produced during the initial offline implementation.
  The existing-renderer PNG controls are NOT simulated API or quality evidence.

## Actual pilot follow-up

After the user confirmed free quota and effective server protection, the real pilot
completed: E and F each returned one PNG (HTTP 200), and both were traced to SVG.
See `docs/demo/G01B_REAL_CANDIDATES_2026-09-09.md` and
`output/g01b/deliverables/`. This does not change the historical offline-control claim.
The two-image ledger is exhausted; do not send additional POSTs without a new scope.

Final packaging reads labels from the hash-verified observation source, not from
case-name drawing logic, and changes metadata only. It preserves all vector paths.
Use a fresh destination:

```powershell
.venv/Scripts/python.exe -m scripts.g01b.package --dest output/g01b/deliverables-replay
```

`review-regions.json` contains display crops only, applied equally to old SVG,
actual generated PNG and actual traced SVG. They never affect generation or vectors.
Full uncropped comparisons accompany them. Exact output hashes, request IDs, timing,
Qt/Edge checks, pending consultant review and unknown licence are in per-asset manifests.
No generated PNG or signed URL is committed to Git.

## Dependencies and safety

Use the project's `.venv` (Python 3.11, requests, Pillow, NumPy, OpenCV and PySide6).
No model weights or additional vectorizer are downloaded. Microsoft Edge is used
only for headless SVG rendering in an isolated output profile. SVG tracing is
filled polygon outlines of ink, not separate anatomical layers/centerline strokes.

The current request authorizes **free quota only**, Singapore. `config.json` caps
the entire pilot ledger at two reserved images, one per POST (E/F). Reservations
include uncertain and rejected calls: conservative protection, not billing accounting.
Neither a local count nor this client can enforce the provider's bill. A recent,
explicit confirmation that the server's Free Quota Only guard is effective is
mandatory. No fallback to paid calls, other regions, aliases or another model.

## Credentials and account setup (do not put keys in files or chat)

In Windows, open **Edit environment variables for your account**, then add user
variables `DASHSCOPE_API_KEY` (your Singapore API key) and `DASHSCOPE_REGION`
(value `singapore`). Restart the terminal/Codex so child processes inherit them.
The implementation reads the environment only and does not load `.env` files.
Never paste the key into this repository, a command that might enter shell history,
a manifest, screenshot, report or chat.

Open the actual account's Singapore Model Studio console. Confirm access to
`qwen-image-2.0-pro-2026-06-22`, remaining image quota and expiry, and that
**Free Quota Only / free quota used up then stop** is enabled **and effective**
for that model. Changes can take time; do not call while enabling is pending.
Copy `free-quota-confirmation.example.json` to
`output/g01b/free-quota-confirmation.json` and record the actual check time,
remaining images, account site and true confirmations only after checking.
This record has no key and does not itself activate the provider guard.

Public documentation cannot verify your account's entitlement or remaining quota.
Chinese-site and international-site free-tier offers differ. International-site
Singapore pricing currently lists 100 trial images (subject to eligibility and
90-day validity) and US$0.075/output after the trial; the Chinese pricing page
lists Beijing trial quota and Singapore CNY0.550443/output. Do not infer either
entitlement from geographic location. Paid use is not authorized in this experiment.

## Reproduce, from repository root

```powershell
.venv/Scripts/python.exe -m scripts.g01b prepare --output output/g01b/prepared
.venv/Scripts/python.exe -m scripts.g01b preflight --confirmation output/g01b/free-quota-confirmation.json
```

Preparation refuses existing destinations. The current E/F preparation already
exists locally; reuse it, or use a fresh output path. `cases.json` describes source
locations, including prior ignored experimental data. Fresh Git checkout alone
does not contain those source photographs/full poses. Missing or changed inputs
fail explicitly. Existing sources are never overwritten.

Only after the account setup is verified:

```powershell
.venv/Scripts/python.exe -m scripts.g01b generate --prepared output/g01b/prepared/E_05 --confirmation output/g01b/free-quota-confirmation.json
.venv/Scripts/python.exe -m scripts.g01b generate --prepared output/g01b/prepared/F_05 --confirmation output/g01b/free-quota-confirmation.json
```

Each command prints a request directory and state (never key or signed URLs).
The ledger always uses `output/g01b/requests/` across CLI calls. Once downloaded:

```powershell
.venv/Scripts/python.exe -m scripts.g01b trace --request output/g01b/requests/REQUEST_HASH --output output/g01b/requests/REQUEST_HASH/vector
.venv/Scripts/python.exe -m scripts.g01b.review --browser
```

If download fails after a known successful response, use `resume-download` with
`--request` pointing to that same directory. This performs GET only. Signed URLs
expire after 24 hours. They are retained only in the ignored local
`.download-links.private.json`, never in public manifests/logs/Git. Do not share
that private file. Expiry does not authorize another POST.

A POST timeout / 5xx / malformed successful response is **outcome unknown**. A 429
is recorded with Retry-After, with no automatic retry. No speculative task ID or
unsupported async polling is used: this model endpoint is synchronous. Check the
console/request details before any manually authorized new attempt. Do not delete
request directories to bypass duplicate/budget protection. A crashed reservation
lock needs inspection; the client will stop rather than overwrite it.

## Offline checks (no network generation)

```powershell
.venv/Scripts/python.exe -m pytest tests/test_g01b.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m scripts.g01b trace-control --image output/g01b/prepared/E_05/baseline.png --output output/g01b/controls/E_05
.venv/Scripts/python.exe -m scripts.g01b trace-control --image output/g01b/prepared/F_05/baseline.png --output output/g01b/controls/F_05
.venv/Scripts/python.exe -m scripts.g01b.review --browser
```

Use new destinations if controls already exist. `review` can reuse browser evidence
only when its input SVG hash still matches. Test fake responses remain pytest
fixtures, never copied to the experiment result directories.

## Interpretation and review

The photo is primary gesture evidence. The 3D and structure references may contain
intersections, wrong proportions, thenar grooves or uncertain depth. Reference
images are not hard geometric constraints and are not pixel-registered to the
photo. Their own camera/layout is frozen; source-photo letterboxing is separately
recorded. No per-candidate rescaling/cropping is used for comparison. Full 1024px
canvases map to a shared `viewBox="0 0 512 512"`. This standardizes canvas units,
not guaranteed hand size or placement: generator layout drift needs manual review.

Trace threshold and simplification are versioned. Fourfold boundary sampling
reduces thin-line erosion; no morphology or blind gap closure is applied. Holes
use evenodd fill. Tracing cannot repair missing fingers, erroneous hand contact,
poor lines or low-resolution raster jaggies. It may preserve those defects exactly.
Do not interpret high pixel IoU as semantic or visual acceptance.

Review source vs candidate vs SVG for visible/hidden finger count, thumb side,
left/right identity, bend direction, fold boundaries, fingertip contact/occlusion,
palm/back/nail placement, crop/layout drift, line continuity and style. Compare
PNG to SVG separately for lost marks, merged gaps and curve quality. All outputs
retain `publication_ready=false`, consultant approval pending and licence
`NOASSERTION` until output/source rights are resolved. Do not publish automatically.

## Official references, checked 2026-09-09

- [Image-edit HTTP API](https://help.aliyun.com/zh/model-studio/qwen-image-edit-api)
- [International pricing](https://www.alibabacloud.com/help/en/model-studio/model-pricing)
- [International free quota and Free Quota Only](https://www.alibabacloud.com/help/en/model-studio/new-free-quota)
- [Chinese-site pricing](https://help.aliyun.com/zh/model-studio/model-pricing)
- [Get an API key](https://www.alibabacloud.com/help/en/model-studio/get-api-key)

API: 1-3 input images, <=10MB each; PNG preparation at 1024 square; one user message
with image items followed by one text item; Bearer authentication. n=1, seed fixed,
prompt extension disabled. The dated snapshot is requested exactly; if the server
does not return a model version, `model_returned` remains null, never invented.
