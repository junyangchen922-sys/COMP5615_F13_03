# M02-RV: Native Vectorization of the Same 2048 PNG

**Conclusion: RV-B native processing has clear local benefits but cannot wholly replace frozen settings. RV-C2 adds little and is not adopted.** Long-wrist bumps decrease and folded-junction white holes better match PNG; whole-image differences at 1024 are small. B/C2 still close two subpixel white gaps into holes and fail structure checks. No PNG/gesture/3D/default changes or generation calls.

![Same image/scale: original PNG, frozen A, B, C2](../../output/mano-m02rv/review/hands-same-scale.png)

All columns crop whitespace in shared canvas coordinates, without independently fitting hands. [Full gallery](../../output/mano-m02rv/review/index.html) includes native 2048 renders, canvases, five fixed crops, coverage differences, and failures.

[Actual RV-A SVG](../../output/mano-m02rv/RV-A/final.svg) · [Actual RV-B candidate, unaccepted](../../output/mano-m02rv/RV-B/candidate-0.svg) · [Actual RV-C2 candidate, unaccepted](../../output/mano-m02rv/RV-C2/candidate-0.svg) · [Reproduction](../../scripts/mano_m02rv/README.md)

No fabricated `final.svg` for B/C2. Gallery shows each preset-primary attempt 0, not the prettiest failed attempt. Complete native PNG remains in M02-R.

## Fixed input, code, and scope

Input: `output/mano-m02r/comparison/actual-original-2048.png`.
SHA-256：`0b1b84fd30f28670037f953961c10c0a184fba456529ac53fdb26c71c6d65e80`。
Matches saved M02-R request `72f62f03-a5fd-96c7-bd27-ff25a969549c`. No new PNG or tracing from screenshots/thumbnails.

Actual PNG: RGB, 2048×2048, 291815 bytes; RGBA alpha always 255, white corners, max channel difference 8, no ICC. Not assumed perfectly grayscale: OpenCV weighted grayscale retains native RGB/grayscale. Generic loader explicitly composites transparency on white; this opaque image remains RGB-identical.

Read M02/M02-S/M02-R reports/code. M02-S is not baseline; only its path **parser** is reused for independent self-intersection checks, not refitting. No applicable AGENTS.md found in root, parents, scripts, or docs.

Frozen M02 v04 config/actual SVG retained; RV-A reruns original entry with exact path-attribute match to M02-R. New source/C configs/protocol saved independently, old source untouched. F RV-B paths also exactly match frozen RV-A, supporting unchanged core behavior at 1024.

Started `experiment/mano-m02r-native-resolution-v01`; independent `experiment/mano-m02rv-native-vector-v01`; both HEAD `72269fdb2b67ea93629795e6238711728b4eee97`. No commit/push/history rewrite.

## Actual processing chain

| Stage | Frozen RV-A | RV-B/C2 |
|---|---|---|
| Original decode | 2048×2048 | 2048×2048 |
| Bitmap normalization | Lanczos→1024 | None |
| RGB, grayscale, structure mask | 1024 | 2048 |
| Binary-contour identity sampling | Nearest expansion to 4096 | Nearest expansion to 8192 |
| Final grayscale boundary source | 1024 grayscale | Original 2048 grayscale |
| Boundary/fitting coordinates | 1024 source pixels | 2048 native pixels, float64 |
| Main structural rerender | Original 1024; additional shared 2048 check | 2048 |
| SVG viewBox | 512×512 | 512×512 |
| Report preview | 1024 | 1024, output preview only |
| 4× crops | Actual SVG rendered at 4096 then cropped | Same |

Nearest expansion only localizes existing binary-contour identity, not new information. B/C2 have no low-resolution mask; final normal probes bilinearly sample original 2048 grayscale with floating coordinates. OpenCV's initial integer contour indices are support locations, not integer final boundaries. No super-resolution, sharpening, blurred redraw, or maximum-edge truncation.

SVG viewBox is independent of tracing resolution. Existing 512 serialization scales all native geometry uniformly by 0.25 with five decimals, without first resizing PNG. Coordinate roundtrip max error ≤0.000021 native pixels.

B removes an unused full-frame interpolation array and extra old-polygon comparison render, reusing serialization, binary filtering, curve sampling, crossing checks, and Qt. Core remains error-checked periodic cubic spline→Bézier. This overhead difference is separate; lower memory does not prove native tracing intrinsically cheaper.

## Pixel-parameter scaling

Let s=native width/1024, here s=2. Not every parameter is doubled.

| Parameter/meaning | Frozen 1024 | RV-B native 2048 | Classification/explanation |
|---|---:|---:|---|
| Component area filtering | <3 px² | <12 px² | Canvas area ×s² |
| Unconditional tiny-path polygon fallback area | <8 px² | <32 px² | Canvas area ×s², no hole deletion |
| Normal-boundary arclength step | 0.9 px | 1.8 px | Canvas length ×s |
| Normal probe radius | 0.75 px | 1.5 px | Same spatial search ×s |
| Probe samples | 31 | 31 | Dimensionless; range sets spacing |
| Bidirectional sampled fitting error | 0.8 px | 1.6 px | Canvas length ×s |
| Smoothing RMS budget | 0.5 px | 1.0 px | Canvas length ×s, not image blur radius |
| Fitting arclength step | 0.65 px | 1.3 px | Canvas length ×s |
| Original-curve error sample step | 0.2 px | 0.4 px | Canvas length ×s |
| Fitted-curve sampling density | 6 points/px | 3 points/px | Same samples per spatial length |
| Minimum evaluations per closed loop | 50 | 50 | Dimensionless |
| Component identity overlap | ≥3 px² | ≥12 px² | Area ×s²; separate strict shared ≥1-pixel check |
| Grayscale support/boundary level | 200/128 | 200/128 | Grayscale values unscaled |
| Binary identity upsampling factor | 4 | 4 | Native-pixel localization precision, no downsampling |
| Pixel-center offset | 0.5 px | 0.5 px | Native sampling convention, unscaled |
| Tangent index span | 2 sample points | 2 sample points | Spatial span follows arclength step |
| Duplicate-point numeric distance | 1e-8 px | 2e-8 px | Vector length, no integer rounding |
| Spline t/knot-difference tolerance | [0, 1]/1e-12 | Unchanged | Dimensionless |
| Neighbor merging/morphological connection | None | None | No gap bridging |
| Minimum path-length filtering | None | None | No short-cue deletion by length; only <3 vertices cannot close |
| Output coordinate precision | 5 decimals | 5 decimals in native and viewBox | Numeric precision, no integer reduction |

B has no local-width-relative budget and does not claim one. C2 only attempts curves for paths <32 native px²: error≤0.2 native px, RMS≤0.12, arclength step 0.325, error sampling0.1; large contours identical to B. This is an **additional parameter/small-path strategy change**, not pure resolution benefit.

Native B still filters one isolated 1-pixel region by fair scaling of frozen rules; no evidence certifies it as semantic noise. Original/filter statistics remain; C2 does not restore it, so complete small-detail protection is not claimed. Remaining holes are retained with explicit fallback on failure, not deleted to optimize counts.

## Initial RV-A / RV-B findings

![Long outline](../../output/mano-m02rv/review/long_outline/comparison.png)

Native B reduces two wrist-outline bumps and better matches PNG curvature, without hiding them by shrinking. Fine palm-line tapers improve; nail holes/main finger gaps remain. Whole-image 1024 differences are limited, with benefits mainly enlarged.

![Folded-finger junction and white hole](../../output/mano-m02rv/review/junction_micro/comparison.png)

PNG contains a narrow elongated white hole; A downsampling makes stepped microholes, while B's native samples recover a more continuous outline. This does not repair finger ownership or real contact.

Shared 2048 checks find 14 ink components after native threshold200/filtering; A yields 13 by merging original components1/2, B retains 14 without merged/lost whole ink components. A also loses one white component. A's historical 1024 binary pass does not imply no native 2048 information loss; retain historical conclusions without rewriting acceptance.

**B still fails:** primary candidate closes two tiny exterior-connected white gaps into isolated holes. Three preset smoothing attempts produce7/6/4 white 8-connected regions versus source5 including background, all unaccepted. Rejection is not merely node count or IoU≠1.

![Failure: white gap at thin-edge junction](../../output/mano-m02rv/review/failure-B-3.png)

![Failure: white gap at palm-line tip](../../output/mano-m02rv/review/failure-B-4.png)

These are **nearest×4 enlargements of 2048 raster diagnostics**, for connectivity rather than smoothness; actual curve-quality images rerender SVG at 4096. Regions near native(844, 897),(1172, 996) have weak grayscale connections affected jointly by binarization/128-boundary estimation/fitting. Locations were added after running for diagnosis only.

OpenCV hierarchy hole counts differ from white8 components at diagonal contacts: native mask has 7 hierarchy holes versus5 white8 regions including background. Definitions remain separate. Original threshold100/128/160/200/220 ink counts are 22/20/19/15/14 unfiltered, demonstrating no unique binary truth for subpixel connections. Conservative gates do not define gesture truth from one threshold.

## RV-C: bounded candidates, failures, fallback

C1 tried tighter whole-contour native error0.35, RMS0.3 and denser sampling; primary contour severely overfit, attempt0 had34227 C commands/~2.13 MB. **Edge displays it, Qt isValid but blank**, ink IoU0: actual compatibility failure, not naturalness. Exact underlying complexity limit unlocalized; no invented proven Qt threshold. All three attempts retained in `RV-C/`, ~61.41 seconds, explicitly rejected.

One narrowing followed: C2 restores B large-path parameters and tries bounded curves only for small paths. It displays normally, replacing68 L commands with curves, without primary fitting fallback; visual difference from B is tiny and white-gap failure persists, so rejected. No third configuration search or silent substitution of old SVG.

![Fine palm/wrist lines](../../output/mano-m02rv/review/fine_marks/comparison.png)

Most gains already occur in B; C2's zero L commands are not visual victory. Real corners may remain polylines; 100% curves is not the objective.

## Measurements and display validation

Boundary distances use original 2048 grayscale level128 crossings interpolated between neighboring samples, compared to the same definition in actual2048 SVG rerenders, not low-resolution masks. This estimates coverage edges, not hidden geometry. Global means dilute local failures; maxima/locations are in metrics.

| Metric (primary attempt0) | RV-A | RV-B | RV-C2 |
|---|---:|---:|---:|
| PNG→SVG mean boundary distance, native px | 0.1824 | 0.1747 | 0.1747 |
| PNG→SVG p95, native px | 0.5441 | 0.5123 | 0.5123 |
| PNG→SVG max, native px | 6.7919 | 4.5419 | 4.5419 |
| SVG→PNG mean, native px | 0.1536 | 0.1528 | 0.1528 |
| Grayscale MAE inside ink union, 0–255 | 8.6976 | 8.5612 | 8.5613 |
| Actual subpaths | 21 | 21 | 21 |
| C/L commands | 1018/144 | 771/68 | 787/0 |
| Control nodes | 3219 | 2402 | 2382 |
| SVG bytes including respective metadata | 67980 | 50793 | 50817 |
| Complete route seconds | 1.811 | 4.742 | 4.693 |
| Sampled process peak RSS, MiB | 283.4 | 220.5 | 219.4 |

B/C2 timings include three rejected attempts; A passes first under old protocol. B primary fitting ~0.63 s. RSS polls current Python every20 ms, may miss brief peaks, excludes Edge; A additionally builds polygon comparison/unused interpolation arrays, so workloads are not strictly equivalent. All table metrics use the same image, not F.

A/B/C2 are real filled paths with even-odd holes, currentColor, publication_ready=false; XML, finite coordinates, black/blue, transparency pass. Actual blue Edge/Qt foreground IoU about 0.9803/0.9814/0.9814, no observed missing lines. No embedded PNG/scripts/external resources/clipPath. C1 separately fails display.

All21 loops have 0 sampled proper self-intersections at 0.5-native-pixel-equivalent spacing; **not analytic proof or a guarantee against interpath intersections**. Black/white identities and threshold sensitivity retain failures; rendering success is not visual acceptance.

## F regression and reproduction

![F small-path regression](../../output/mano-m02rv/review/regression-F/tiny-comparison.png)

F is historical1024 PNG, regression only. B paths exactly match frozen A; C2 smooths small paths while native-F checks retain12 ink components/11 white8 regions, without merging or whole short-line loss. No obvious global gesture degradation; neither arbitrary-image reliability nor2048 benefit is established by F.

8 risk tests passed: original hash/unchanged decode, native/canonical fitting equivalence, area/sampling scaling, narrow-gap merging, equal-count displaced holes, short-line loss, no read-to-boundary downsampling, native-to-viewBox precision. Final source replayed B/C2 independently with exact candidate-path matches. Formatting checks passed.

## Decision and next minimum step

1. **Does B retain more2048 information?** Yes: specific gains in long contours, narrow long white holes, previously merged ink components; modest boundary-statistic gains, not complete recovery.
2. **Does C improve further?** C1 unusable; C2 improves small-path representation only, with insufficient visual gain and unresolved white gaps; not adopted.
3. **What is still lost?** Weak connections, pixel-scale hole shape, and tip coverage shift; inherited filtering excludes one1-pixel isolated region, so not all structure remains.
4. **Where are the problems?** Thick junctions/ambiguous folded ownership: generated PNG; early-downsample merges/steps: A; remaining closures/local fitting deviations: boundary estimation/fitting; C1 additionally fails actual Qt complex-path display.
5. **Adopt native processing?** Retain as further experimental foundation, not wholesale frozen-config replacement. Next minimum work: grayscale coverage/topological consistency for two existing fine links, retaining native decoding, without new PNGs or pose expansion.

Completed and stopped; no claim of repaired fingers/occlusion/anatomy or default UI/model/solver/production SVG switch.

## Storage and protection

`output/mano-m02rv/` contains actual SVGs, rejected C1/C2 attempts, native boundary NPZs, diagnostics, measurements, F regression, final source snapshot. Ignored/local only; source/report uncommitted; hashes are not off-machine backup. Existing M02-R original PNG/API records unchanged.

Protection/final checks: `output/mano-m02rv/protection.json`, `final-verification.json`. Pre-call source in `source-before-C/`, `source-C1/`; final replay in `replay-final-code/`, no historical overwrite. Initial restricted reads showed FPS linked directories deleted; authorized read-only access found readable directories/no Git deletions, so no restoration or permission change.

Existing M02/M02-S/M02-R uncommitted work retained; only M02-RV added. No push, material upload, or generation calls.
