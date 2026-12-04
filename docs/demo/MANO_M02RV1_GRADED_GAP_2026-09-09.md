# M02-RV1: Narrow-Gap Protection and Graded Acceptance (2026-09-09)

**Conclusion C: insufficient added benefit; neither repair candidate adopted; RV-B, frozen settings, and defaults remain.** Neither target is effectively repaired. First is conservatively level-1 structural loss; second retains level-2 grayscale connectivity ambiguity. Stop without a third candidate.

![Identical 1024 canvas crops: PNG/A/B/candidate 1/candidate 2](../../output/mano-m02rv1/review/hands-same-scale.png)

[Full browser page, actual SVGs, native rerenders, seven crop groups](../../output/mano-m02rv1/review/index.html).
Images/output are local, not uploaded with Git. Full display is 1024×1024, this round's stated preview size, not a measurement of every UI. All columns share scale/crop. 4× crops rerender SVG at 4096, not enlarged screenshots. PNG enlargements are labeled native-pixel or grayscale-interpolation diagnostics, not new information.

## Earliest changes at the two locations

![First: grayscale coverage estimate/binary boundary/unfitted grayscale/B/candidate 2](../../output/mano-m02rv1/geometry-check/gap1/geometry.png)
![Second: same sequence](../../output/mano-m02rv1/geometry-check/gap2/geometry.png)

These SVG crops are rerendered at 8× native pixels; 2×/16× and thresholds 100/128/160/200/220 also saved. Grayscale column is only original bilinear coverage estimation, not unknown true hand structure.

| Region (native coordinates, diagnosis only) | Earliest evidence and fitting effect | Grade/status |
|---|---|---|
| (844, 897) | Binary boundary has no separate white hole; **grayscale localization creates one before fitting**, then fitting thickens its ink closure. At 16×, interpolated grayscale/binary boundary have no isolated hole at all five thresholds, but unfitted/B/candidate 2 do. | **Level 1, conservatively rejected**: repeatable pipeline-created closure; native diagonal ambiguity does not downgrade it to a microdifference. Hand-semantic importance still needs human judgment. |
| (1172, 996) | Binary boundary has no isolated hole; unfitted grayscale closes at 160/200/220, fitted B at all five. Original grayscale interpolation has a hole only briefly at 200. | **Level 2, human review pending**: strong diagonal/subpixel and threshold sensitivity. Real geometric change must not be ignored; original does not uniquely define connectivity. |

**Correction to initial hypothesis:** 2048 rerenders initially showed no second unfitted hole and digital-connectivity sensitivity at the first, suggesting fitting as main cause. Higher-magnification vector renders revealed earlier grayscale-boundary changes. Neither fallback fixes the cause; reverting to the same unreliable extracted boundary is not repair.

Local evidence: tiny hole contours skip grayscale localization while parent contours move independently, without joint contact protection; fitting enlarges ink separation. Sampled minimum distances binary→grayscale→fitted: first about 0.010→0.176→1.104 native px; second 0.004→0.009→0.268 px. These are **unsigned sampled distances**, not exact signed crossing measures, especially near numerical/sampling limits at the second. [clearance.json](../../output/mano-m02rv1/diagnostics-v02/clearance.json).

Levels 1/2/3 were preregistered in [protocol.json](../../scripts/mano_m02rv1/protocol.json). FG8/BG4 and FG4/BG8 are saved separately; never mix counts. Native 4/8 differences do not automatically pass/fail. Level 3 applies only to small coverage/curvature differences without changed confirmed structure; unresolved closures were not assigned level 3.

All stages saved: RGB/grayscale, binary components, hierarchy, unfitted/fitted boundaries, native SVG rendering, original grayscale values. Valid diagnostics: `diagnostics-v02/`. Initial `diagnostics/` had overly dense binary polylines causing blank Qt, retained as failure; v02 only compresses strictly collinear vertices and verifies nonempty output.

## Two bounded candidates and rejection reasons

Shared native 2048 input and RV-B grayscale/fitting; only automatically found local events, no letter, diagnostic coordinate, or path-ID inputs. No morphology, image edits, or hole deletion. Maximum local movement 1 native px, nodes at most 1.5×B; limited polylines allowed. No RV-C1/C2 or M02-S adoption.

| Output | Method/result | Control nodes / bytes | Single additional processing time |
|---|---|---:|---:|
| Frozen RV-A | Original PNG downsampled to 1024; frozen SVG compared unchanged | 3219 / 67980 | Fitting not rerun here |
| Original RV-B | Exact replay, 21 subpaths attribute-identical to saved output | 2402 / 50821 | Native extraction/fitting replay about 4.565 s |
| RV1-1 | Same-pixel original/unfitted external-white evidence; finds only first event. 2 local fallback segments, key segment blocked; target not improved | 2407 / 51218 | 1.267 s |
| RV1-2 | Final candidate: 1.5 px association to unfitted boundary; consecutive affected curves combined for local fallback. Finds both, changes 5 segments; targets not improved | 2428 / 52251 | 2.038 s |

Additional timings include reading, native grayscale boundaries, events, local rewrite, and 1024/2048/4096 Qt renders; exclude browser/report. Not directly comparable to B core fitting or interactive acceptance.

Candidate 2 applied arc displacements about 0.302/0.154 px; key segments required 1.568/1.482 px, exceeding preregistered bounds and skipped. Raising budgets is not success; grayscale root cause also means looser fallback lacks reliable targets. Manifest records events, paths, segments, locations, original boundary indices, application/rejection; these are diagnostics, not hardcoded runtime IDs.

Candidates alter only 22/72 native-render pixels: local changes, **not effective repair**. Normal 1024 readability has no clear gain and closures remain; choose C, retain failures.

## Other details and actual display

- Both candidates match B's native render in long-wrist, tip/nail-hole, main finger-gap, and folded-junction regions. Candidate 2 palm-line crop includes the second location and changes locally without fixing closure.
- No new loss of entire fine lines; unchanged paths retained. Thick tip joins, ambiguous edges, and junction structure already exist in PNG; no gesture/count/occlusion edits. Existing PNG→A/B fine-tip/short-mark differences remain; full protection is not claimed.
- F regression uses identical generic candidate-2 logic: 0 events/changes, 4856 nodes unchanged. It shows no alteration when untriggered, not gap-repair ability.
- Four end-to-end constructed cases: clear open gap, closed small hole, adjacent short lines, weak grayscale diagonal link. B→RV1 triggers no changes; multithreshold data retained. Constructs do not replace real-hand acceptance.
- All four SVG groups render nonempty in actual Edge headless and application QSvgRenderer, without visible missing lines; parent blue CSS, black/blue, and transparency pass. Ink IoU about 0.9803–0.9816 with antialiasing differences, not pixel identity; no manual Demo interaction acceptance.
- XML, finite coordinates, real paths, currentColor, publication_ready=false checked; no bitmap/scripts/external resources. Sampled self-intersections 0, **not exact continuous-curve proof**. Seven targeted tests/code checks in final record are not visual acceptance.

## Stop and next step

Stop tuning; no third candidate. Minimum later fix would **jointly handle parent boundary and small-hole/diagonal contacts during grayscale localization**, then reuse fitting, rather than densifying everything or deleting holes. Suggested only, not implemented.

A separate genuine MANO-reference generation comparison can evaluate PNG content, but RV1 is not approved final vectorization; retain unresolved/ambiguous marks. No generation or next experiment started. More subpixel tuning solely to evaluate PNG generation has insufficient benefit. Thick joins/ambiguous finger edges are PNG-content problems beyond this repair.

## Reproduction and local state

[Entry/dependencies](../../scripts/mano_m02rv1/README.md); [final verification](../../output/mano-m02rv1/final-verification.json).

Fixed PNG: `output/mano-m02r/comparison/actual-original-2048.png`, RGB, 2048×2048, opaque, SHA-256:
`0b1b84fd30f28670037f953961c10c0a184fba456529ac53fdb26c71c6d65e80`。

Branch `experiment/mano-m02rv1-gap-protection-v01`; HEAD `72269fdb2b67ea93629795e6238711728b4eee97`. Created from actual RV branch, no commit/push. Existing untracked M02/M02-S/M02-R/M02-RV code/reports retained without ownership assumptions/deletion; only RV1 code/report/output added. Production defaults unchanged.

`output/mano-m02rv1/` ignored/local only. Protection inventory, candidate-1 runtime source, final snapshot are local records; **hashes/local copies are not off-machine backup**. New code/report uncommitted; historical untracked dependencies also need saving, so HEAD alone cannot reproduce. Original PNG/all old baselines untouched.
