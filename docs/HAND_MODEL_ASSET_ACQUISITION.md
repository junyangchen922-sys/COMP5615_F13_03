# V2 Hand Model Asset Acquisition and Acceptance Guide

## 1. Current asset status

As of 2026-09-07, the ready-made CC0 FPS Arms asset has been converted and installed at
hand-assets/opengameart-fps-arms-cc0-v1. The runtime asset contains:

- Separate left/right hand and short-forearm triangle meshes;
- 42 left/right hand, metacarpal, and phalangeal bones;
- At most four skin weights per vertex;
- MediaPipe 21-point mapping;
- CC0 provenance, the original archive SHA-256, and hashes of all runtime files.

Strict asset loading, 21-point retargeting, CPU LBS, free-camera projection, and SVG silhouettes are connected.
The ready-made model provides no reusable crease curves, so the runtime crease file remains empty; the current renderer generates
finger-joint, palm, and thenar detail lines from the 21-point pose and records procedural-hand-details-v1
style metadata. At the current monocular 2D scope, front/back occlusion between hands is not inferred; output remains marked
publication_ready=false, pending human review of hand anatomy, contact gestures, and line style.

## 2. Zero-cost ready-made asset screening

The project does not use paid custom modeling. On 2026-09-07, the following candidates were screened for being free, modifiable, redistributable, and supplied with a mesh and
rig.

### Downloaded integration preference: OpenGameArt FPS Arms (Rigged Only)

- Page: https://lpc.opengameart.org/content/fps-arms-rigged-only
- Author: para; base mesh from MakeHuman, with mesh and rig cleanup by the author
- License: CC0
- Contents: T-pose and example animation, each in `.blend`/`.fbx` format, with textures
- Download SHA-256: `31F6C7BD5CAEA8856C4AAFCA8461F38A3C8BFDD3D8F05C898E403B9475E54562`
- Local location: `output/hand-model-candidates/opengameart-fps-arms`
- Blender 5.2 offline inspection: 1 two-arm mesh, 4, 103 vertices, 8, 152 triangles, 1 armature, 50 bones, 48 vertex groups
- Hand structure: each side has a wrist/hand, four finger metacarpals and three phalanges per finger, and three thumb bones; the mesh has an armature modifier
- Known issues: 40 non-manifold edges and 5 loose vertices need localization; forearms/upper arms require offline trimming; no ready-made palm crease curves

The asset requires no account, its topology falls within the V2 plan's 5k–20k triangle range, and both hands have complete bone names. It is the current zero-cost integration baseline; finish automatic retargeting, silhouette extraction, and multiview verification before deciding whether a higher-quality CC0 mesh is needed.

### Preferred visual-quality comparison: BlendSwap Hands Rigged

- Page: https://blendswap.com/blend/22269
- Author: SparrowHawk
- License: CC0
- File: Blender 2.7x / Cycles, approximately 8.83 MB
- Contents: separate left and right hands, working armature, per-finger controls, no textures
- Strengths: directly provides both hands and a rig; the author explicitly confirmed commercial use on the page
- Risks: the left hand is more feminine and the right more masculine; the old Blender file needs conversion in a newer Blender version;
  thumb controls, vertex weights, manifoldness, and joint deformation still require inspection of the actual file
- Download restriction: BlendSwap requires a free account; free accounts can download at most 5 assets per day

This is the current preference for a later visual-quality comparison. Retain the original archive, a screenshot of the page's license, and SHA-256 after downloading;
do not directly modify the only copy.

### Second candidate: BlendSwap Accurate Hand Rigg

- Page: https://blendswap.com/blend/31577
- Author: Frazprg
- License: CC0
- File: Blender 3.0x / Eevee, approximately 26.7 MB
- Features: helper bones simulating muscles and tendons supplement the standard skeleton, targeting bends, sharp angles, and compression
- Risks: public documentation does not confirm separate left/right hands; verify after downloading; helper bones increase
  MediaPipe 21-point mapping complexity

If the preferred model collapses at the MCP or thumb base, compare this model's weights and helper-bone design.

### Downloaded integration fallback: OpenGameArt Low Poly Arms (Rigged)

- Page: https://opengameart.org/content/low-poly-arms-rigged
- Author: DevMops
- License: CC0
- Contents: arms_low_poly.blend, arms_low_poly.fbx, and Hand Texture.png
- Download SHA-256: A685CD52D98F884565AE2D0B29D93CECEBEFF614C4EE7F57055502267A86887A
- Local location: output/hand-model-candidates/opengameart-low-poly-arms

This model can be downloaded without an account and is suitable for validating import, bone mapping, LBS, and silhouette extraction. It is low-poly
and cannot become the official illustration asset without passing silhouette checks from three views.

### Excluded

- Sketchfab Hand Topology Study: description says CC0, but the platform license field says CC Attribution;
  the license records conflict.
- MANO: the standard license prohibits redistribution.
- Free Fab VR Hands: the page does not show clear, auditable license text.
- CC-BY-NC assets, or free marketplace models that prohibit source-asset redistribution: excluded from the Windows package.

## 3. Ready-made asset processing routes

### MakeHuman/MPFB core assets (if ready-made candidates fail)

MakeHuman's official documentation states that core assets and exported models use CC0 and allow modification, commercial use, and distribution.
Use only the core assets bundled with the installer; separately downloaded community clothing, topology, or other assets may use
CC-BY or other licenses and must be reviewed individually.

Acquisition steps:

1. Follow MakeHuman's official installation instructions to the releases page, download the Windows ZIP, and fully extract it.
2. Create a neutral adult model with naturally spread fingers and a non-self-intersecting wrist.
3. Installing MPFB in Blender and importing via MHM is recommended. MakeHuman's official documentation describes this as
   the more reliable current Blender import route; do not treat legacy FBX imports as a trustworthy rig.
4. Duplicate the source file in Blender and retain an untouched version; then keep only the left/right hands, wrists, and short forearms.
5. Remove unnecessary separate objects such as clothing and nails; inspect manifoldness, normals, and the actual left/right topology.
6. Apply meter units, preserve the signer-world convention, and create separate left and right objects.
7. Build the project hand rig, limit each vertex to four influencing bones, and normalize weights.
8. Mark a small set of finger-gap, joint, and palm creases with surface points; these lines must deform with the skin.
9. Export the authoring file to glTF/GLB as an interchange asset and retain the original Blender file.
10. Use the project's offline converter to create the runtime directory in Section 5. That converter is the next development step
    and is not implemented yet; do not fabricate NPZ files or manifests by hand.

Official references:

- MakeHuman license: https://static.makehumancommunity.org/about/license.html
- MakeHuman exported-model FAQ: https://static.makehumancommunity.org/makehuman/faq/can_i_sell_models_created_with_makehuman.html
- MPFB/MakeHuman import routes: https://static.makehumancommunity.org/mpfb/docs/makehuman/import_paths.html
- Blender download: https://www.blender.org/download/
- Blender glTF skinning export: https://docs.blender.org/manual/en/dev/addons/scene_gltf2.html

### MANO (controlled research comparison only)

MANO requires registration on the official website and each user must accept the license before downloading. The current official license grants only
noncommercial scientific research, educational, or noncommercial artistic use and explicitly prohibits providing or distributing the software and data to third parties.
Therefore MANO_RIGHT.pkl must not be committed to Git, placed in the Windows ZIP, or converted and redistributed as the project's
hand asset.

For retarget-quality comparisons on an authorized research machine only:

1. Register at https://mano.is.tue.mpg.de and accept the license;
2. Place your personally downloaded MANO_RIGHT.pkl as described in docs/HAMER_SETUP.md;
3. Keep the file outside the repository and run only local HaMeR/MANO experiments;
4. Official packaging must still use route A or a verified CC0 route B asset.

Commercial licensing requires a separate application through the contact provided on MANO's official license page:
https://mano.is.tue.mpg.de/license.html

## 4. Unacceptable assets

- Static OBJ/STL-only models without a rig and weights;
- A single hand passed off as the opposite hand through runtime negative scaling;
- Downloads without an identified author, source, SPDX identifier, or redistribution rights;
- Purchased marketplace assets whose terms prohibit distributing the source mesh with software;
- MANO pickles, HaMeR checkpoints, or their restricted derivatives placed directly in a release package;
- Large data unrelated to line art, such as faces, bodies, or textures;
- Automatically generated meshes with no documented training/output licensing provenance.

## 5. Ready-made model conversion acceptance checklist

Each version must deliver:

- source/standard_hands_v1.blend；
- exchange/standard_hands_v1.glb；
- Separate left_hand and right_hand;
- 5k to 20k triangles per hand, with fixed topology after triangulation;
- A natural wrist and short-forearm opening; only that opening may have boundary edges;
- Wrist and five-finger MCP/PIP/DIP/tip mappings;
- At most four nonnegative weights per vertex, summing to 1;
- Separate left/right checks for open, fist, B, E, F, and M poses;
- Crease curves with semantic IDs;
- LICENSE.txt, source URL, author, modification record, and SPDX;
- Orthographic screenshots from three approved views and the Blender version.

Project acceptance also checks consistent normals, no unintended non-manifold geometry, self-intersection risks, joint edge loops,
volume under finger bending, and recognizability from three viewing angles at near and far distances.

## 6. Windows runtime asset format

Installation location:

    hand-assets/<asset-version>/
        left_hand.npz
        right_hand.npz
        rig.json
        joint_mapping.json
        crease_curves.json
        material_profile.json
        LICENSE.txt
        asset_manifest.json

Each NPZ may contain only the following numeric arrays; pickle is disabled on load:

| Array | Shape | Meaning |
| --- | --- | --- |
| vertices | N x 3 float | Coordinates in meters |
| faces | M x 3 int | Triangle vertex indices |
| joint_indices | N x 4 int | Influencing bones per vertex |
| joint_weights | N x 4 float | Nonnegative, each row summing to 1 |

asset_manifest.json must store SHA-256 for every runtime file and explicitly specify:

- schema and asset_version;
- units as meter;
- coordinate_system as signer_world_v1;
- SPDX、source_url、license_file；
- redistributable as true.

The strict loader is located at
fingerspelling-asset-generator/src/fingerspelling_asset_generator/hand_asset.py。
Missing files, hash mismatches, out-of-range faces, invalid bone references, abnormal weights, invalid creases, or lack of explicit
redistribution permission cause failure.

## 7. Local and release acceptance

Run after installing the asset:

    .venv\Scripts\python.exe scripts\validate_hand_assets.py --require

Official V2 Windows builds use:

    powershell -ExecutionPolicy Bypass -File scripts\build_demo.ps1 -RequireRiggedHandAsset

The ordinary build_demo.ps1 can still build the old skeleton-only Demo when resources are missing, with an explicit message.
Once an asset_manifest exists under hand-assets, packaging includes the verified resources in its internal directory.

Passing automatic preflight means only that files, license declarations, and basic geometry contracts are valid. B/E/F/M deformation, two-hand contact,
silhouettes from the three approved views, crease style, and sign-language recognizability still require review by a 3D artist and sign-language adviser.
