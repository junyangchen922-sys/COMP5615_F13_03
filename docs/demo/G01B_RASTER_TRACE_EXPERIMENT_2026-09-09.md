# G01-B: preparation, API adapter and raster-to-vector experiment

Route: `generative-3d-guided-raster-trace-v0.1`

Starting commit: `6b192bb76274e9a839478f7988433982da4147b3`

Branch: `experiment/g01b-raster-trace-v0.1`

Status: **offline implementation verified; real generation blocked on confirmed effective free-quota protection.
The standard API key variable is present in the ADMIN user environment;
credential validity has not been tested with a network call. No visual acceptance claimed.**

## Evidence first

Local gallery: `output/g01b/index.html`.

- E full comparison: `output/g01b/E_05-offline-control.png`.
- F full comparison: `output/g01b/F_05-offline-control.png`.
- Local original/observation overlay/shaded reference/structure reference:
  `output/g01b/prepared/{E_05,F_05}/`.
- Actual vector tracing controls: `output/g01b/controls/{E_05,F_05}/final.svg`.
- Qt/Edge screenshots and measurements: `output/g01b/browser/`.
- Per-input source, full-pose, camera, asset/config/prompt/reference hashes:
  `output/g01b/prepared/{E_05,F_05}/prepared.json`.

**The lower-right line drawings are traced controls from the existing renderer,
not Qwen candidates.** Real API-generated PNG/SVG comparison is not available.
No fake response or test image has been copied into the experiment's request folder.
No external API request or image upload was performed; API cost is zero.

## Current conclusions

1. The independent adapter and vector tracing path run locally. Its availability
   does not establish that a generative model will preserve gesture semantics.
2. E still shows known thenar/curled-digit geometry artifacts in its 3D reference.
   F retains uncertain overlap/depth. They remain explicitly labelled soft references.
   The original photograph is primary evidence; neither 3D nor 21 points is truth.
3. The model and source photo have different framing. Both are letterboxed without
   changing their own proportions; transforms are recorded. This is multi-image
   guidance, **not registered ControlNet-style or hard geometric conditioning**.
4. The tracer preserves the existing thin strokes and gaps in these two controls.
   This preserves existing defects too; it does not improve their hand anatomy.
   Fourfold boundary sampling avoids noticeable erosion at the 1024px test scale.
   At larger magnification, polygonal raster boundaries remain a quality limitation.
5. Filled ink outline paths, holes, `currentColor`, accessibility metadata and
   a 512-square viewBox are real SVG. No `<image>` or `clipPath` is used. The
   representation is not a hand-part hierarchy or centreline illustration editor.
6. Full-canvas normalization does not guarantee consistent generated hand size or
   placement. Layout drift must be reviewed before a later standardized asset stage.

## Implementation and reproducibility

`scripts/g01b/` contains independent configuration, prompt, case selection, CLI,
preparation, synchronous HTTP adapter, tracing, Qt/Edge checks and gallery.
See `scripts/g01b/README.md` for exact setup and commands.

The HTTP adapter uses the documented synchronous multimodal-generation endpoint
and fixed `qwen-image-2.0-pro-2026-06-22` request name. n=1, 1024-square, fixed seed,
no prompt rewriting. Actual returned model information is recorded if supplied;
otherwise it remains null. There is no invented async task polling.

Free-only policy: Singapore explicitly configured; no key printed or serialized.
A current account/model quota and effective Free Quota Only confirmation is required
before any POST. Account entitlement is not inferred from public pricing or location.
The international-site public offer and Chinese-site offer are documented separately.
Local request fingerprint reservations prevent repeated POSTs; uncertain/failed calls
consume the conservative two-image pilot allowance. 429 creates a cooldown across
requests. No POST retries occur. Only known generated-image downloads may be resumed,
with bounded GET attempts and format/size/hash checks. Temporary signed URLs stay in
an ignored private recovery file and never enter public manifests or reports.

Source photographs and prior full-pose/render evidence are local ignored dependencies.
Only code/config/prompt/docs/tests belong in the new Git change. A new clone needs
those inputs separately; the gallery is not protected by a code commit.

## Verification

Initial focused suite: **17 tests passed**, covering credential/region/free-quota
blocking, stale confirmations, changed inputs, duplicate calls, timeout uncertainty,
429 cooldown, 403/5xx states, malformed responses, download-only recovery, unsafe
output hosts, reserved-image cap, hole/thin-gap preservation, and blank/dense rejection.
All new source passes the existing Ruff rules. Tests use fake transports explicitly;
they do not validate actual account access or real API behavior.

| Local control | Trace time | Vector size | Threshold-mask vs Qt ink IoU | Edge vs Qt ink IoU |
|---|---:|---:|---:|---:|
| E | 0.179 s | 83,001 bytes | 1.000 | 1.000 |
| F | 0.168 s | 41,831 bytes | 1.000 | 1.000 |

These are final offline-run measurements, not generation timings, perceptual quality
scores or comparisons with the unknown real gesture. Browser antialiasing differs
slightly: mean RGB absolute difference E 0.058, F 0.065 on the 0-255 scale. Parent CSS
color inheritance was verified in actual Edge and QSvgRenderer. No interactive UI
acceptance was performed.

## Remaining evidence and manual acceptance

- Confirm the actual Singapore account can access the snapshot, has remaining free
  image quota, and the server's Free Quota Only guard is effective. The local key
  has been detected and safely loaded into a child process; no permanent variables changed.
- Generate one actual candidate for each of E/F, download promptly, inspect PNG, then
  trace and compare. Do not substitute controls if API access is unavailable.
- Review finger count including occluded digits, thumb identity, bend direction,
  left/right relationships, meaningful contact, overlap termination, palm/back/nails,
  framing/scale and visual clarity against the photograph.
- Separately review whether PNG-to-SVG conversion joins gaps, loses fine marks or
  introduces jagged curves. Technical similarity cannot establish correct hand signs.
- Source/output licence and consultant approval remain unresolved: `NOASSERTION`,
  sign-off pending, `publication_ready=false`.

All three runtime assets passed the existing asset validator; active FPS Arms V1 loads.
The initial G01-B controls are retained in `controls-initial/` and `browser-initial/`.

No default UI, asset, solver, old renderer, historical evidence or golden fixture was
changed. No remote push, publication, model purchase or paid generation was performed.
