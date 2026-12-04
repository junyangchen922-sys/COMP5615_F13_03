# M01-AH: Direct HaMeR Full MANO Parameters (Independent Experiment)

No production integration, image-generation API or21-point fitting. Run commands from repository root; use new output directories to preserve evidence.

## Verified Local Environment and Preparation

- Inference/recovery/photo projection: `D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe`, Python 3.10, torch 2.11.0+cu130, smplx 0.1.28.
- Diagnostics/gallery: repository `.venv/Scripts/python.exe`, Python 3.11, PyVista/VTK, Pillow.
- HaMeR: `D:/Code/third_party/hamer`, code `3a01849f4148352e9260b69bf28b65d1671a4905`.
- Weights/config/mean/right MANO under HaMeR: `_DATA/hamer_ckpts/checkpoints/hamer.ckpt`, `_DATA/hamer_ckpts/model_config.yaml`, `_DATA/data/mano_mean_params.npz`, `_DATA/data/mano/MANO_RIGHT.pkl`.
- M01-A models: `D:/Code/mano_v1_2/mano_v1_2/models`; license retained in parent directory.
- Crop detection: repository `models/hand_landmarker.task`; boxes/handedness only, not landmark pose fitting.
- Reuses `scripts/mano_m01a/native.py`, `render.py`, `diagnostics.py`; regional statistics also require original weights in local `output/mano-m01a/audit-v01/right_neutral.npz`.

On a new machine, accept applicable MANO terms at https://mano.is.tue.mpg.de/ and obtain models; prepare HaMeR via `docs/HAMER_SETUP.md`, code https://github.com/geopavlakos/hamer . Nothing was downloaded this round. The local HaMeR downloader's weight URL is in audit.json, not independently authenticated this round. Do not automatically install/download large files. MIT software licensing does not make MANO, weights or photos redistributable. Do not add models, photos or outputs to ordinary Git.

## Reproduction

Prepare UTF-8 `cases.json`, entries `{"id":"sample-01","image":"local real photograph path","category":"description"}`. Exact inputs are in ignored `output/mano-m01ah/cases.json`; photos are not embedded in code configuration.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$nativePython='D:/Code/COMP5615/CV_Experiment/.venv/Scripts/python.exe'
$renderPython='.venv/Scripts/python.exe'
$hamerRoot='D:/Code/third_party/hamer'
$manoModels='D:/Code/mano_v1_2/mano_v1_2/models'

# Check one sample/hand first, then remove --max-hands for the small batch.
& $nativePython scripts/mano_m01ah/infer.py --hamer-root $hamerRoot --models $manoModels --cases output/mano-m01ah/cases.json --output output/mano-m01ah/reproduce-run --max-hands 1
& $nativePython scripts/mano_m01ah/replay.py --run output/mano-m01ah/reproduce-run --models $manoModels --output output/mano-m01ah/reproduce-replay
& $nativePython scripts/mano_m01ah/photo_view.py --run output/mano-m01ah/reproduce-run --hamer-root $hamerRoot --output output/mano-m01ah/reproduce-photo
& $renderPython scripts/mano_m01ah/evidence.py --run output/mano-m01ah/reproduce-run --output output/mano-m01ah/reproduce-visuals
& $renderPython scripts/mano_m01ah/gallery.py --run output/mano-m01ah/reproduce-run --photos output/mano-m01ah/reproduce-photo --visuals output/mano-m01ah/reproduce-visuals --output output/mano-m01ah/reproduce-gallery
& $renderPython -m ruff check scripts/mano_m01ah --no-cache
```

`--max-hands` caps the entire run; new inputs require new directories. CUDA is default; `--device cpu` is explicit and unbenchmarked. `runtime.py` reuses official loading, avoiding current UI/schema imports when the historical environment lacks jsonschema. No production21-point adapter or training code.

## Save and Recovery Contract

- `prediction.npz`: actual raw HaMeR `global_orient(1,3,3)`, `hand_pose(15,3,3)`, `betas(10)`, raw vertices, camera, focal length, network input and diagnostic-only keypoints.
- `parameters.json`: side labels, bbox, crop/inverse transforms, camera, mirroring and requested display transforms.
- `left/right_AH1/AH2.npz`: raw mesh, mirrored physical representation, display mesh, full parameters and photo projection. **raw_vertices** is the direct output before display transforms.
- `replay.py` writes readable `complete_pose.json`, restores matrices from JSON, then independently checks official MANOLayer and M01-A smplx.MANO (axis-angle conversion, no added mean). Recovery needs lawful MANO assets but not HaMeR weights.
- AH1/AH2 differ only in betas; AH2 fixes ten zeros. No camera/pose/scale refit. Native MANO units are unscaled and interpreted conventionally as meters; original package lacks explicit SI metadata.
- HaMeR always uses right MANO; left input mirrors once, output restores once and face winding reverses. Unverified right rotations are not passed to MANO_LEFT.
- Crops are 256 square; the network actually uses middle192 columns. Main back-projection uses crop perspective/exact inverse affine; official full-camera approximation is retained separately. They need not match per vertex at varying depths.
- Fixed palm/side/oblique displays remove common predicted global rotation and use a common beta=0 wrist reference/fixed M01-A camera. These separate display images do not alter photo projections/raw geometry.900×900, parallel_scale=0.125, no per-image scaling.
- Normal interpolation affects lighting only, not vertices. Photo rendering reuses official Renderer but removes automatically added wrist caps, preserving native1538 faces.
- Intersection diagnosis reuses M01-A, excludes shared vertices and independently checks strict crossings. No depth/volume, no guaranteed coplanar/containment/adjacent-fold detection and no two-hand intersection checks.

## Actual Evidence

Main run `output/mano-m01ah/real-v01`; gallery `gallery-v01/index.html`; photo projection `photo-v01`; shading/wireframes/intersections/details `visuals-v01`; independent recovery `replay-v01`.

`smoke-v01` / `confirm-v01` are E-right preliminary/final-entry reruns, not independent samples. `smoke-photo-v01` preserves incomplete rendering from early Windows OpenGL selection error; corrected formal results are in `photo-v01`. No failures were cleaned.

See `docs/demo/MANO_M01AH_FULL_POSE_VALIDATION_2026-09-09.md`. Images, parameters and models are not uploaded/off-machine backed up. M01-A source is also uncommitted; copying this directory alone does not archive the full reproducible environment.
