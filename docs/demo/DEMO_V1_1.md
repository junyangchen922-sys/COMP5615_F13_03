# Demo v1.1 - integration preparation

This guide describes the current local Demo intended for the upcoming main
integration. It is not a claim that main has been updated or a new EXE released.
Start this source version with **Run-D01-Demo.cmd** from the intended checkout.

## Set up a GitHub checkout

Complete [local environment setup](LOCAL_ENVIRONMENT_SETUP.md) first.
Git supplies source, schemas, tests and prompt templates. It does not supply
the two Python environments, licensed MANO assets, HaMeR weights, API credentials
or your saved results. Keep each checkout's .d01.local.json separate.
Run the offline setup checker before using a new machine.

## Photo to illustration

1. **Choose Image**, or drop one local image onto the photo area.
2. Enter **Sign Language** and **Symbol**, for example BSL and B. Both start
   empty; the grey examples are placeholders. These are user labels, not an
   automatically recognized letter.
3. Click **Detect 3D Skeleton**. Inspect detection/fallback status and edit the
   joint targets when necessary. Rotation sliders control yaw/tilt; browsing
   drag pans and the wheel zooms. Edit mode retains joint dragging.
4. Click **Generate 3D Preview** after editing. It becomes **Update 3D Preview**
   after target changes, or **View 3D Preview** when the result is already current.
   MANO fitting runs on explicit updates; no repeat fit is needed just to reopen.
5. In Studio, rotate/pan/zoom and select **Preview line drawing** for a local
   structural SVG, or **Generate AI illustration** for a cloud request.
   Both use the current output view when clicked. Camera changes do not edit bones.
6. Generation uploads the displayed photo, shaded reference and structure
   reference, returns PNG, then converts it locally to SVG. Default generation
   size is 2048 x 2048. Confirm the actual request and your free-only allowance
   before sending; presence of a key does not verify account entitlement.
7. Select **SVG** or **Original PNG**, then **Export current result**.

The main window opens wider to give the skeleton more space; the input and
coordinate side panels retain their widths. Studio preserves SVG aspect ratio
when resizing. Background switching changes only SVG preview colours, not the
original files.

## Improve an existing AI result

**Refine AI illustration** edits the selected saved AI PNG. Choose the hand,
part and change, with an optional short detail. **Preview full prompt** reveals
the assembled text; **Edit full prompt** permits complete editing.

The previous PNG is primary, with its verified original photo optionally second.
Refinement does not rerun MediaPipe, HaMeR, MANO or reference rendering.
It still makes a new explicitly confirmed AI request. Each result retains its
own PNG and SVG; **Compare versions** lets you choose before/after without
requesting another image. A detached SVG alone is insufficient for refinement:
keep the AI PNG and its local provenance.

If PNG succeeds but SVG conversion fails, keep the PNG and use
**Convert current PNG to SVG**. This is local and does not spend another
generation request. The model is not being asked to write SVG path code.

## Saving and reopening

| What you want to keep | Action | Saved data |
| --- | --- | --- |
| Current SVG or PNG | Studio: choose the format, then Export current result | Chosen file plus a provenance .manifest.json; choose the destination |
| Existing image result | File > Open result (Studio), or Open illustration result (editor) | Opens SVG/PNG; does not recreate missing 3D state |
| Edited 21-point targets and body | Editor: Advanced > Save point targets (JSON) | body.json, left_hand.json, right_hand.json in a new sibling _reviewed_<timestamp> directory |
| Full editable MANO state | Studio: File > Save editing session | New hand-session-* folder containing full state, meshes, photo, camera and associated local metadata |
| Resume a full state | Studio: File > Open editing session | Requires the compatible local models/runtime; this is different from opening a PNG |
| Find saved target JSON | Editor: File > Open output folder | Opens the current saved observation/review directory |

Target JSON preserves edited skeleton targets; it is not a full MANO session.
Repeated reviewed saves make new directories. An editing session does not bundle
the entire AI revision history. Keep job/result folders if that history matters.

## Failure and review boundaries

- Loading indicators distinguish active 3D work from active AI work.
- An unsuccessful fit retains the prior usable preview and reports failure.
- Earlier results remain saved, but must not be mistaken for the current settings.
- Stop waiting only stops local waiting; it does not cancel a submitted server job.
- Request recovery resumes known status/downloads instead of blindly repeating POST.
- Anatomical naturalness, intersections, gesture identity and occlusion still need
  review. Refinement can change unrequested regions; soft references are not
  geometric guarantees.
- SVG remains real vector geometry with currentColor and publication_ready=false.
- Local operation without an API key includes editing, configured MANO preview,
  deterministic SVG and saved-PNG conversion. Model resources are still required
  for model-dependent operations.

## Development and release scope

The older [v1.0 record](DEMO_V1_0.md), [integration evidence](D01_DEMO_INTEGRATION.md)
and [experiment register](../archive/VERSION_REGISTER.md) remain historical.
Their test counts and candidate decisions are not current product acceptance.

The [frontend change record](FRONTEND_SIMPLIFICATION_2026-09-13.md) contains
implementation-specific evidence; use this page for the current user workflow.
See [cleanup and verification](../archive/DEMO_V1_1_CLEANUP_2026-09-13.md) for
the local preparation state, exclusions and pending main integration.

No new installation package has been built for v1.1. Do not distribute a
historical EXE under this version name. Local output, models, photos and credentials
remain excluded from Git; a future code push will not back them up.
