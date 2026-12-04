# Demo v1.0

This checkpoint identifies the current integrated demonstration as **Demo v1.0**.
It consolidates the existing Demo implementation; it does not rebuild the historical EXE.

## Start

Run `Run-D01-Demo.cmd` from the repository root. It is the official entry point.
Configure the local Python environment and external resources as described in
[the Demo guide](DEMO_HAMER_MANO_PHOTO_EDITING_2026-09-10.md).
Local configuration remains in the ignored `.d01.local.json`; API credentials
must remain in the supported local environment or secure configuration.

## Technical workflow

Photo -> MediaPipe skeleton observations -> manual point editing -> explicit
confirmation -> HaMeR full-pose initialization and fixed-shape MANO constrained
editing -> 3D preview -> current-view deterministic SVG or explicitly requested
AI PNG generation -> checked local vectorization -> SVG export.

- Skeleton and hand previews have horizontal/vertical rotation sliders and pan controls.
- AI output defaults to 2048 x 2048; generation requires an explicit user action.
- PNG-to-SVG conversion retains real vector paths, currentColor and publication_ready=false.
- Saved PNGs can be converted locally without another AI request.
- Loading indicators, stale-result handling and editing-session persistence are included.

## Scope and verification

Code baseline before this version note: `1d12207` on `integration/demo-hamer-mano`.
Publication target: `Kejia_Cao` in `kcao0888/COMP5615_F13_03` on github.sydney.edu.au.
The target was an ancestor of this checkpoint at pre-push inspection; no force push
or rewrite is required. Existing intermediate commits and research history remain intact.

Pre-push checks: 28 tests passed for task/result state, camera math, vector structure
checks, current result selection and upload consent. The initial attempt encountered
an inaccessible shared pytest temp directory; rerunning in a fresh local directory
passed without code changes. Existing actual Qt camera and PNG-to-SVG validation
is documented in the Demo guide. No new inference or image-generation API request
was made for this publication.

This version label does not imply natural hand-shape, contact, or product acceptance.
Known MANO deformation/contact limitations remain. There is no newly built installer.
Models, HaMeR weights, photos, generated outputs, credentials and local environments
are not included in this push. Code availability is not a complete output backup;
`output/d01/` and `output/d02/` remain local ignored data.
