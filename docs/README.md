# Project documentation

## Current Demo v1.1 preparation

- [Use the current Demo](demo/DEMO_V1_1.md): photo input, editing, preview,
  AI refinement and PNG/SVG/JSON saving.
- [Configure a fresh checkout](demo/LOCAL_ENVIRONMENT_SETUP.md): environments,
  external model assets and local credentials.
- [Frontend implementation record](demo/FRONTEND_SIMPLIFICATION_2026-09-13.md).
- [Cleanup and main-integration preparation](archive/DEMO_V1_1_CLEANUP_2026-09-13.md).

Start **Run-D01-Demo.cmd**. v1.1 is the intended next integration version;
this documentation update does not merge main or publish an installer.

## Technical contracts

- [Frozen XYZ preview fitting](demo/PREVIEW_XYZ_FIT.md).
- [Read-only source skeleton](demo/READ_ONLY_SKELETON.md) and
  [camera fusion](demo/SOURCE_SKELETON_FUSION.md).
- [Collision refinement limits](demo/COLLISION_REFINEMENT.md).
- [HaMeR environment](HAMER_SETUP.md), [asset acquisition](HAND_MODEL_ASSET_ACQUISITION.md).
- [Schema 3.0](../schemas/schema3.0/README.md), [standalone Viewer](../schema3.0viewer/README.md).
- [Original desktop package](../fingerspelling-asset-generator/README.md),
  [UI design foundations](UI_DESIGN_GUIDE.md), [runtime assets](../hand-assets/README.md).
- [CLI pipeline](../README.md#end-to-end-command-line-quick-start).

The current guide supersedes older button names and launcher instructions.
The frozen XYZ contract supersedes the intermediate XY-only
[contact-import investigation](demo/CONTACT_IMPORT_FIX.md).

## History and research

- [v1.0 checkpoint](demo/DEMO_V1_0.md), [initial D01 integration](demo/D01_DEMO_INTEGRATION.md).
- [Initial photo-editing integration](demo/DEMO_HAMER_MANO_PHOTO_EDITING_2026-09-10.md).
- [Version register and recovery](archive/VERSION_REGISTER.md),
  [historical corrections](archive/HISTORICAL_ERRATA.md).
- [Historical Windows acceptance](demo/WINDOWS_ACCEPTANCE.md),
  [retired package test-plan lookup](demo/DEMO_TEST_PLAN.md).
- [Meetings](meetings/), [initial project plan](planning/INITIAL_PLAN.md),
  [team process](process/XP_summary.md).
- [Earlier cleanup and recovery](archive/CLEANUP_2026-09-10.md).

Frozen experiment reports, fixtures and checkpoint blobs retain their original
paths and bytes. They preserve rejected outcomes as well as successes, and are
not current product instructions. Some output/ files are inputs used by the
Demo or another worktree; never delete output/ as a whole.
