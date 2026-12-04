# M02-S: Existing-PNG Vector Smoothing and Structure Preservation

![E tips: original PNG, old SVG, M02, S1, S2; SVGs actually rendered4×](../../output/mano-m02s/review/E_05/tip_turn.png)

![E long outline: residual small oscillations](../../output/mano-m02s/review/E_05/long_outline.png)

**Conclusion: partial improvement; retain S2 but do not directly replace M02 settings.** Small E tip corners/some long curves smoother, F tiny polygons expressed as curves; whole-image changes at normal size are small. E wrist bump/fine-line waviness remain. Fewer nodes are not visual acceptance or repair of PNG gestures.

[Equal-scale full images, ten fixed crops, actual SVGs](../../output/mano-m02s/review/index.html) · [Reproduction](../../scripts/mano_m02s/README.md)

## Fixed inputs and actual versions

Date2026-09-09. Started experiment/mano-m02-vector-generative-v01; HEAD
72269fdb2b67ea93629795e6238711728b4eee97. Existing uncommitted M02 source/report retained.
Independent experiment/mano-m02 s-smooth-structure-v01, no new commit/push.

Original PNGs from output/g01b/deliverables, matching real Bailian requests; no other candidates mixed in:

| Input | Original PNG SHA-256 |
|---|---|
| E_05/candidate.png | 540eb3b2926c97625543ae413d496dbf4f25574f07b0033a070bd31d7f9e361d |
| F_05/candidate.png | e282afd37fac61259f057f3ca1c2d6edc780d47e7cd26d2791cd0bb998fe46e3 |

Old polygons use actual G01-B deliverables final.svg; M02 uses actual offline-trace-v04 final.svg.
Original manifest config.version retains a v02 string; actual implementation equals later explicit v04, verified by M02 replay. Historical record unchanged.
Source/report/config/hashes: [freeze](../../output/mano-m02s/freeze.json) and [preregistered protocol](../../scripts/mano_m02s/protocol.json).

Main canvas1024, SVG viewBox512, original composition. Five region categories fixed per image before running:
long outline, tip/turn, gap, fine cue, junction/tiny region. Coordinates are evaluation-only; algorithm receives neither crops nor letter names.
SVG crops rerender paths at 4096; original PNG nearest4× exposes native pixels without claiming recovered detail.

## Causes and changes

1. **Old polygon steps** come from binary tracing, already greatly improved by M02; not counted as new gains.
2. **Long-outline residual waves** partly originate in M02 boundary estimates and dense knots. Refitting reduces unnecessary turns but cannot recover more accurate grayscale edges from existing boundaries alone.
3. **F tiny polygons** are explicit M02 small-region fallbacks. Closed curves now fit them too, retaining hole/component identities rather than area deletion.
4. **Fine-line waves** reflect low resolution, antialias coverage, and thresholds. Natural width variation is not all noise; uniform thickening is not smoothing.
5. **PNG ambiguous junctions, occlusion, missing boundaries** are semantics vectorization cannot decide/repair; retained.

Minimal implementation reuses M02 serialization, sampling, crossing checks, Qt/browser interfaces.
Independently reads M02's actual M/L/C/Z paths as already grayscale-estimated boundaries and applies local tangents/recursive cubic Bézier fitting.
No rewritten grayscale tracing framework or rebinarization followed by mass line deletion.

Local movement budget is the smaller of a shared cap and 12% of nearest nonadjacent-boundary clearance, with numeric floor0.025 source pixels.
Nearby samples on the same closed boundary are not treated as opposite skin edges. Clearance is geometric approximation, not exact stroke width/anatomical labels.
Tips/gaps typically get tighter budgets; tips, junctions, small regions have no fixed-coordinate handling.

Only two shared parameter settings:

| Candidate | Maximum nominal movement (source px) | Purpose | Both E/F run? |
|---|---:|---|---|
| S1 | 0.30 | Conservative refit to reduce dense knots | Yes |
| S2 | 0.55 | More long-contour simplification; thin areas still clearance-limited | Yes |

Sampled bidirectional distance/self-crossing checks include0.13 px reverse-sampling allowance, not continuous analytic guarantees.
All contours retained; neither setting actually needed local fallback. Code can explicitly report failed contours, not silently substitute old SVG as success.

## Visual and structural results

![F long outline](../../output/mano-m02s/review/F_05/long_outline.png)

![E fine palm lines: local waves remain](../../output/mano-m02s/review/E_05/fine_marks.png)

![F short cues/nails](../../output/mano-m02s/review/F_05/fine_marks.png)

| Region | Observation | Remaining issue |
|---|---|---|
| E tip | S2 top corner smoother; nail hole retained | Fitting does not validate overlap |
| E wrist outline | Some fine waves reduced | One obvious bump remains |
| E finger gaps | Neither setting closes them; short joint cues retained | M02 width/local unevenness persists |
| E palm lines | Fine lines not deleted, main arc readable | Fine-end jaggies/unevenness largely unchanged |
| F long outline | Slightly smoother, overall action unchanged | PNG lines only a few pixels wide; enlargement uncertain |
| F microholes/junctions | Tiny polygons become curves, no whole-component loss | Ambiguous original connectivity does not establish gesture semantics |

Versus M02, S1/S2 pass component/white-region identity checks at 1024/4096: no detected new merging, hole loss/swaps, or entire short-line deletion.
Not counts alone; crop-edge connectivity is not confused with global topology. All candidates retained, without retuning poor results.

**Supplemental baseline finding: F hole counts are unstable.** Original PNG thresholds128/200 yield13/21 holes;
frozen M02 yields 21/18 at 1024/4096. Some pixel-scale white gaps already opened to exterior or each other from old polygons to M02.
Equal totals do not prove one-to-one identity; old M02 counts are not guarantees that every microhole persists.

![Supplemental audit: PNG, old polygons, M02, S2](../../output/mano-m02s/review/supplemental-F-hole-ambiguity.png)

This region was added after high-resolution checks found an anomaly, for diagnosis only, not tuning.
Locations/white-component mappings: [microhole audit](../../output/mano-m02s/checks/F-preexisting-hole-ambiguities.json).
S1/S2 preserve frozen M02 relationships, **not a uniquely correct complete PNG microtopology**.

## Metrics support visual judgment only

Node counts/file sizes use actual paths. Control nodes count M/L endpoints and three control/endpoints per C, not editable semantic UI nodes.

| Image/version | Closed subpaths | C/L segments | Control nodes | Bytes |
|---|---:|---:|---:|---:|
| E old polygons | 21 | 0 / 4087 | 4108 | 84670 |
| E M02 | 21 | 1445 / 0 | 4356 | 91285 |
| E S1 | 21 | 813 / 0 | 2460 | 51710 |
| E S2 | 21 | 671 / 0 | 2034 | 42907 |
| F old polygons | 33 | 0 / 2941 | 2974 | 62014 |
| F M02 | 33 | 1531 / 230 | 4856 | 101965 |
| F S1 | 33 | 1050 / 0 | 3183 | 66692 |
| F S2 | 33 | 1035 / 0 | 3138 | 65763 |

Mean SVG→PNG distance to original grayscale128 isoboundary (bilinear estimate, not truth):
E: M02 0.097, S1 0.108, S2 0.128 source px; F: M02 0.109, S1 0.117, S2 0.116.
Pixel fit slightly worsens after smoothing, so reconstruction accuracy is not improved. E p95 0.250→0.354; F about 0.354 throughout.
Larger local maxima mainly inherit fine-line/threshold ambiguity; full bidirectional statistics remain in checks.

S2 ink-area change versus M02: E about+0.020%, F−0.170%, without uniform thickening.
4× raster candidate→M02 max boundary distance: E S2 0.559, F S2 0.354 source px, including raster quantization, not analytic Hausdorff bounds.

Single complete candidate run (read, fit, render, structure checks): E S1 1.56 s, S2 2.98 s; F S1 2.64 s, S2 2.97 s.
Detailed fit timings in manifests; browser/gallery excluded. Historical M02 under other loads cannot establish performance victory.

## Display, failures, selection

- XML/real paths, currentColor, publication_ready=false, no embedded PNG/scripts/external resources pass.
- Both E/F settings actually rendered blue/green in Edge/QSvgRenderer; Qt also tested magenta transparency.
- Striped backgrounds rechecked S2 transparency/holes: mean browser/Qt composited RGB differences E0.031, F0.036 (0–255).
- White-background foreground IoU about 0.93–0.98; no isolated ink farther than 1.5 px from the other engine. Not stroke-by-stroke manual proof or default-UI acceptance.
- Initial striped test serialized SVG as prefixed inline HTML and failed to render. Fixed test-page namespace, **candidate SVG unchanged**; failures retained in striped, correct results striped-v02.
- Six risk checks pass: gap merging, equal-count displaced holes, short-line deletion, tiny closed curves, path parsing, local-clearance budget.

S1/S2 were not rejected for new structural loss, but neither was declared visually accepted.
**Selection: retain S2 as the more useful candidate; no automatic replacement, and whole M02-config replacement is not currently recommended.**
Fine palm lines/wrist bump remain, pixel fit slightly worsens, original microtopology ambiguity persists. Fewer nodes/smaller files are insufficient for adoption.
Next minimum direction: inspect grayscale coverage/boundary estimation on one fine line, not more global smoothing. Stop without third-setting search.

## Protection and backup

New code scripts/mano_m02s/; output/mano-m02s/; default UI, models, pose, collision, M02 code unchanged.
Output ignored/local only; no commit, push, restricted upload, or generation call.
New code depends on uncommitted M02 tools; HEAD alone cannot reproduce on a new machine. Preserve source, frozen SVG, original PNG together.
Frozen hashes establish integrity, not off-machine backup. Final protection: output/mano-m02s/final-verification.json.
