# M03-T: Thumb Readability and Input Provenance Diagnosis

**Conclusion: the main evidence points to insufficient structural lines; projection foreshortening contributes, and Qwen did not resolve it and redrew root cues. SVG introduces local losses but is not the earliest source of the short-looking thumb. No evidence supports lengthening bones.**

![Photo, actual Hands Rigged shading, actual structure, Qwen PNG, M02 SVG, RV-B](../../output/mano-m03t/review/five-stage-thumb.png)

The photograph uses a separate corresponding region, **unregistered and displayed at a different scale**. The following five columns share normalized 1024 coordinates, crop and 4x magnification. SVGs were rerendered from paths at 4096. PNG resampling is for display only, without changing originals or generating new images. This includes the thumb root; the initial preview ROI was extended downward to 620 to show the CMC, solely for documented diagnosis.

[Full gallery](../../output/mano-m03t/review/index.html) · [Five-stage full images](../../output/mano-m03t/review/five-stage-full.png) · [Reproduction entry](../../scripts/mano_m03t/README.md).

## Actual Provenance Verified

The conclusion does not rely on a directory named “mano”. G01-B prepared data, M02-R prepared/state, referenced files and locked hashes were checked individually. The actual route is:

Original photograph `D:/Code/BSL-Fingerspelling-Dataset/test/E/E- (2).JPG`
→ Hands Rigged candidate v1 full pose and line reference
→ Native Qwen 2048 PNG
→ Frozen M02 or RV-B vectorization.

- Original JPEG: 362×279, SHA-256 `a0d1b7c49a23c4900435df4c42b336107a5eb3a313ed2a847cb92e1c21c7ff1b`.
- Request photograph: 1024-square letterbox, scale approximately 2.8287×2.8280, offset (0, 117), SHA `301048b78969a0a81baca6568ce4cf2fa2d6d0b7fd19a3272283c9f8bab1b09a`.
- Actual shaded reference: `output/line-readability/shaded.png`, SHA `a2314a09478c6ee8afa30facb99f2bbdf205003291cbdd419dccc835ca74b411`.
- Actual structure reference: Qt-rendered PNG of `structure-conservative.svg`, SHA `e6f1e104742b373573a631791139985355955e06e7956383064782aa1bb50e71`. This was not final.svg with palm lines; although final.svg existed in historical preparation, it was not among the three request references.
- Hands Rigged asset manifest SHA `45a72f1a886a7edcfc9300b123ed5ea74301ea2404537190cc86b6b9d0a0e167`; full 44×4×4 skinning matrices SHA `97efd22f6db87c2a3bef54991eedb43a3e9bee4b2abc13be17d6f9cc34b6d4ca`.
- Native 2048 PNG SHA `0b1b84fd30f28670037f953961c10c0a184fba456529ac53fdb26c71c6d65e80`.
- Recorded request model `qwen-image-2.0-pro-2026-06-22`, Singapore, request_id `72f62f03-a5fd-96c7-bd27-ff25a969549c`; the response provided no actual model version, which remains null. Only historical state was read this round; **0 calls**.
- Corresponding M02 uses frozen v04 with Lanczos normalization to 1024; RV-B traces native 2048 and remains unaccepted. No failed RV1 candidate was used.

Full paths, recorded/measured hashes and status are in [provenance.json](../../output/mano-m03t/provenance.json), [evidence.json](../../output/mano-m03t/review/evidence.json) and [supplement.json](../../output/mano-m03t/review/supplement.json). Historical prepared/config hashes match. No key was read or printed.

**Recovery reliability:** each side has 69825 vertices/139456 triangles. Recovery with the existing loader/full matrices yields maximum vertex difference 0, identical faces and projections matching historical frozen arrays. Rerendered shading differs by at most 1 channel level, not identical PNG bytes; geometry and camera match without guessed poses. Orthographic projection, 737.5 SVG units/m, 512 viewBox, 1024 display, shoulder anchor (256, 160), focus and parallel_scale are preserved.

## Thumb Identity and Layer-by-Layer Findings

The target is the thumb of the **subject's left hand, the open hand on screen right**, runtime `thumb.01.L / .02.L / .03.L`, diagnostic joints 1→2→3→4 (CMC→MCP→IP→tip). It is not the folded thumb of the screen-left pointing hand. Historical detection identity, photograph palm/thumb layout and model labels agree; no metadata establishes whether the photograph was mirrored before capture, so detection labels are not anatomical ground truth.

![Same-pose displays: shading / outline / actual structure / semantic thumb region / full joints](../../output/mano-m03t/review/display-control.png)

1. **Photograph:** the thumb faces the viewer and joins the palm; parts of the root are explained by shading rather than clear edges. A 2D photograph supplies neither true bone lengths nor full joint angles. Independent crop sizes cannot measure model bone lengths.
2. **3D:** the final two thumb segments are moderately foreshortened, but bones extend into the palm, so a short exposed outline is not their full length. The thenar transition has an existing groove, attributable to the old asset/pose; no model repair was made.
3. **Structure reference:** the tip outline exists, but palm volume, shading near the IP and the continuous root transition are substantially lost. The historical thumb/palm boundary retains only one short chain of about 9 SVG units; several roughly 0.333-unit fragments were filtered. The retained line is disconnected from the tip and cannot explain the full pad. The original structure input contains no skin details. Absence of a nail on the palmar thumb is not automatically a missed detection: nails must obey surface orientation, not be added solely for recognition.
4. **Qwen:** the exposed thumb bend and short outline resemble the structural reference; the root becomes forked short marks and palm lines without clearly connecting root and pad. Volume expression differs from the photograph. Evidence supports “uncorrected result with redrawn cues”; **one multi-reference result cannot establish which reference causally dominated**.
5. **SVG:** M02/RV-B retain the PNG's main thumb contour with minor boundary/short-line differences. Global corresponding-edge search for the local region gives 95% distance 1 native px and maxima about 7.62/6.71 px, mainly around nearby fine edges/tapers; this is not strict semantic registration error. Initial crop-only nearest-edge search inflated RV-B's maximum to 46.87 px at the ROI edge; that metric was discarded in favor of supplement's global search. Statistics do not replace inspection or dismiss small-detail losses.

## Geometric Length, Projection and Visible Outline

| Bone segment | Posed model length mm | Projected length mm | Retained proportion | Acute angle to viewing axis |
|---|---:|---:|---:|---:|
| CMC→MCP | 24.63 | 24.61 | 99.9% | 87.58° |
| MCP→IP | 38.40 | 32.11 | 83.6% | 56.75° |
| IP→tip | 24.07 | 18.46 | 76.7% | 50.10° |

Total 87.10→75.19 mm, retaining 86.3%; palm width from index MCP to pinky MCP is about 65.52 mm. These are metric asset coordinates, **not measurements of the photographed subject**. The total includes metacarpals and cannot be compared with free exposed finger length. MCP-to-tip 3D chord is 61.55 mm, baseline screen chord 73.11 px; chord and bone-polyline lengths also differ.

**Actual sampling is 1024×1024:** semantic thumb projection covers 4330 pixels, with no detected pixels covered by other palm/finger regions or the other hand. Depth tolerance is 1e-6 m. This measures external coverage only for the frontmost thumb surface per ray; **it excludes back-facing thumb area and does not guarantee subpixel visibility**. Thus “the other hand hides most of the thumb” is not supported as the main cause.

The raster outline polyline near the display label is about 183.47 px long and includes the thenar side, not just the free thumb. The root boundary is ambiguous; manually chosen PNG points were not used to claim accurate visible length. Estimated protocol anchors have ±5 px uncertainty and served only as early diagnostic annotations, not optimization or quantitative evidence.

## Controlled Comparisons and Candidate Decisions

Preregistered comparisons comprise two ±10° camera deviations and two ±8° thumb-direction variants. Assets, bone lengths and other joints stay fixed; camera and pose are not changed together. The axis is explicitly the frozen palm normal, not a claimed native anatomical flexion axis. The same rigid rotation around the CMC premultiplies all three thumb skinning matrices. Full transforms are saved and recoverable.

![Camera detail](../../output/mano-m03t/review/camera-local.png)
![Thumb-direction detail](../../output/mano-m03t/review/thumb-local.png)

The gallery also includes complete gestures, not just crops.

| Comparison | MCP→tip screen length px | Whole-gesture/contact observations and decision |
|---|---:|---|
| Baseline | 73.11 | Preserve original input; the pointing/open index bone-point distance is 14.90 mm, not validated skin contact. |
| Camera −10° | 72.32 | Length −1.1%; local surfaces and projected hand overlap change without clear improvement. Projection diagnosis only; not adopted. |
| Camera +10° | 75.02 | Length +2.6%; palm/thenar orientation changes without resolving readability. The deviated view is not presented as the photograph's view. |
| Thumb −8° | 74.86 | Length +2.4%; approaches folded fingers of the pointing hand, suggesting new contact unsupported by the photograph. **Rejected as a new reference**. |
| Thumb +8° | 71.62 | Length −2.0%; approaches its own index finger and accentuates the thenar groove without clear benefit. **Not adopted**. |

All bone lengths/non-thumb matrices match, and the original index-to-index bone-point distance is unchanged. VTK triangle checks find 0 intersection segments for “target thumb vs the other four fingers” and “target thumb vs the other whole hand”, with zero tolerance/all-contact mode. **Continuous palm-root neighbors are excluded; local thenar folds are unverified, with no penetration-depth or skin-contact guarantee**. Camera variants do not alter geometry; pose variants are rejected for gesture expression despite zero detected cross-finger intersections. Zero counts are not acceptance.

## MANO Is Preparation for Later References Only

The [existing MANO AH2 photograph/shading/structure board](../../output/mano-m03t/review/MANO-preparation-only.png) uses M01-AH `E_05/01_left/left_AH2.npz`, betas=0 and the full HaMeR pose, not rejected B1 collision/combined candidates. Decoded input photograph pixels exactly match the historical JPEG. Source pose, MANO asset and prepared-image hashes were verified again and saved in `MANO-reference.json`.

This MANO thumb is more open and its exposed contour easier to distinguish; **shape, pose, perspective and crop all differ, so the benefit cannot be attributed solely to changing models**. Thenar transitions, mesh faceting and missing useful internal cues remain; no evidence yet shows that Qwen improves with MANO guidance.

**Smallest M03-G recommendation:** for a later single-hand thumb study, freeze the AH2 open reference above and preserve the photographed left palm, four extended fingers and thumb direction; do not put nails on the palmar surface or add contact with the pointing hand's folded fingers. Inspect continuous tip→IP→palm-root explanation and the index/thumb boundary. A complete E two-hand comparison first needs paired MANO references with frozen shared layout; independently predicted depths/contact remain unaccepted, and the current single-hand board **is insufficient for a strict same-layout two-hand comparison**. Preserve the original index-fingertip approach/contact rather than silently changing it to thumb contact. Use historical Hands Rigged as baseline, not this round's direction variants. M03-G/V were not run.

## Checks and Storage Scope

Actual branch `experiment/mano-m03t-thumb-provenance-v01`, HEAD `72269fdb2b67ea93629795e6238711728b4eee97`. New code/report are uncommitted; all existing untracked M02–RV1 files are retained without guessing other modifications' authors. No push, API calls or default UI/model/solver/SVG changes.

The [final checks](../../output/mano-m03t/verification.json) record full-pose save/recovery, bone-length/other-joint protection, provenance hashes, inverse local-rotation recovery and historical-file protection. Protected-file hashes are not backups. Git ignores `output/mano-m03t/`; it remains local only, and the new source snapshot is not an off-machine backup.

**Stop here. Further tuning of the two white gaps or SVG smoothing cannot restore thumb-volume cues missing from the generated PNG/structural reference.**
