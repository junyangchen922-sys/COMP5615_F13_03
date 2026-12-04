# M02-R: Qwen Native High-Resolution Validation — Actual Results

**Conclusion: native 2048 output verified; this sample's PNG sampling/fine lines improve, but one sample does not justify a universal 2048 default.** Palm/wrist lines and local connections also change. Frozen M02 SVG retains some benefits but still has long-edge bumps, sharp fine-line junctions, and stepped microholes. Not pose, gesture, or product acceptance.

![Full hands at equal scale: old PNG/new PNG/old SVG/new SVG](../../output/mano-m02r/comparison/hands-same-scale.png)

All columns share 1024-canvas crop `[240,320,740,810]`, removing common whitespace without independent sizing/posing/framing. New PNG display copy uses Lanczos downsampling; original download unchanged.

[Full gallery/native-pixel crops](../../output/mano-m02r/index.html) · [original 2048 PNG](../../output/mano-m02r/comparison/actual-original-2048.png) · [historical1024 PNG](../../output/mano-m02r/comparison/historical-original-1024.png) · [actual SVG](../../output/mano-m02r/comparison/vector-2048/final.svg) · [entry](../../scripts/mano_m02r/README.md)

These artifact links require local output and do not imply GitHub upload.

## Visual changes and remaining problems

Regions were fixed in normalized coordinates beforehand. Old PNG nearest×4/new PNG nearest×2 show equal spatial4×; SVG is rerendered at 4096 then cropped. Separate native1:1 crops have differing footprints and must not be confused with equal-scale comparisons.

![Long silhouette: old/new PNG, old/new SVG](../../output/mano-m02r/comparison/regions/long_outline-spatial4x.png)

- **Long silhouette:** finer sampling steps at equal spatial4× and more continuous outer wrist in new PNG. SVG retains small bumps, showing frozen fitting does not fully preserve smoothness. New wrist lines joining the outline are content changes, not sampling gains.

![Palm and wrist lines](../../output/mano-m02r/comparison/regions/fine_marks-spatial4x.png)

- **Fine palm/wrist lines:** clearer with width variation/taper retained, not merely uniformly thickened; new SVG long palm lines have fewer oscillations. Positions, lengths, junctions, wrist shapes change, limiting resolution attribution. Upper palm junction has sharp wedges/microholes and is not ideal illustration structure.

![Finger gaps](../../output/mano-m02r/comparison/regions/narrow_gap-spatial4x.png)

- **Narrow gaps:** two main visible gaps remain open and short joint cues readable. New SVG does not wholly merge neighboring extended fingers in this crop, but retains tiny base fragments; gap shapes/base cues already differ in generation. Not all gaps are proved repaired.

![Fingertip contact](../../output/mano-m02r/comparison/regions/tip_turn-spatial4x.png)

- **Tips/nails:** sharper PNG edges and retained nail hole. Overall meeting-index gesture and screen laterality remain; nail/contact boundaries change and the contact node remains thick, not proof of correct occlusion/contact.

![Folded fingers, junctions, microholes](../../output/mano-m02r/comparison/regions/junction_micro-spatial4x.png)

- **Folds/microholes:** folded joint outlines remain, but upper junction gaps become multiple tiny white holes. SVG polygon fallback on tiny regions creates visible4× steps. Thick junctions/ambiguous separation originate in PNG, with extra stepping from threshold/frozen fallback; larger generation cannot fix everything.

Against the photo, screen-left pointing, screen-right open palm, and tip proximity broadly remain; no obvious extra whole finger or global mirror observed. This is sample-specific visible inspection, not full count/gesture certification. Fold ownership/contact nodes need human review. Added/redrawn joint cues and wrist arcs are not faithful recovery of original detail; true two-hand depth/contact is out of scope.

## Actual request and cost evidence

Plan **A**: historical E1024 reference, exactly one new 2048 request for one image. Complete; no second image or quality retry.

User explicitly verified **98 available images** for this model and authorized testing; prior effective Free Quota Only confirmation at `2026-09-08T23:27:34.277848+00:00` was less than 24h old at call. Current confirmation: `output/mano-m02r/current-quota-confirmation.json`. Exact expiry unavailable and null, not invented; no request used to probe billing.

Independent M02-R gate still requires same Singapore region, dated model, free_only, valid protection confirmation, and sufficient quota. Available-balance claims lacking exact expiry require fresh confirmation within 15min and explicit protection evidence within 24h; this is not an independent console query. Shared client/paid-fallback behavior unchanged.

**No billing query or post-generation balance query.** No measured-zero-cost claim or console-confirmed97 inferred from 98−1. Only returned one-image usage and user-verified precall rights recorded. No model/region/provider switch or extra material upload.

| Item | Actual record |
|---|---|
| Requested model | qwen-image-2.0-pro-2026-06-22 |
| Region | Singapore, existing dashscope-intl address |
| Returned model identity | Not supplied; null, no guessed backend version |
| Old request_id | ff1becb1-8027-9769-ae6d-d85859e76ada |
| New request_id | 72f62f03-a5fd-96c7-bd27-ff25a969549c |
| This round requests/returns | 1 POST / 1 image, downloaded |
| New original | PNG, 2048×2048, 291815 bytes |
| API usage | image_count=1，width=2048，height=2048 |
| New PNG SHA-256 | 0b1b84fd30f28670037f953961c10c0a184fba456529ac53fdb26c71c6d65e80 |
| Old PNG SHA-256 | 540eb3b2926c97625543ae413d496dbf4f25574f07b0033a070bd31d7f9e361d |

Raw GET response bytes retained under request `raw-downloads/`, matching downloaded PNG hash. This confirms service delivery at 2048 without client interpolation, not internal service architecture.

## Fair comparison and interface verification

[Protocol/locked hashes](../../scripts/mano_m02r/protocol.json) includes photo, three references, prompt, original config/shared code. Reconstructed historical full fingerprint matches `22fb7e5ad0d4507c8550940ad5724e193b70227edfe45d76646266b215869729`.

Only HTTP-body difference: `parameters.size: 1024*1024 → 2048*2048`. Order photo→shaded→structure, model, negative_prompt, prompt, seed=7391, prompt_extend=false, watermark=false, n=1 unchanged. Historical references are **Hands Rigged**, not substituted MANO; not a new M02-G reference experiment.

New fingerprint: `a14fe48f94d4508dfd39673a842f413319c1ea710601070ddd50e338344b484f`. Randomness/service-time differences remain; identical seeds do not guarantee cross-size content identity, as palm lines/junctions demonstrate.

On2026-09-09 the [official image-edit API](https://www.alibabacloud.com/help/zh/model-studio/qwen-image-edit-api) confirmed dated-model/size support and 2048² within area limits. [International pricing](https://www.alibabacloud.com/help/en/model-studio/model-pricing) and [free-quota rules](https://www.alibabacloud.com/help/en/model-studio/new-free-quota) describe public rules, not account entitlements. Expiry depends on account/[validity adjustments](https://www.alibabacloud.com/help/en/model-studio/new-free-quota-validity-adjustment); no personal expiry inferred.

## Frozen vectorization benefits and limitations

Reuses `m02-arclength-isophote-cubic-v04` without config/algorithm changes; M02-S not adopted. Historical replay paths match original M02 SVG.

**Frozen M02 first Lanczos-normalizes to 1024, then estimates/fits boundaries.** New native sampling is finer, but the test remains a1024-normalized vectorizer, not native2048 tracing. Local boundary/tip/microhole losses remain limited by this convention.

| Metric | Historical1024 replay | New2048 through frozen tracing |
|---|---:|---:|
| PNG bytes | 173213 | 291815 |
| Normalized ink bbox | [273, 345, 707, 785] | [274, 341, 705, 788] |
| Hand width/height as canvas fraction | 42.5%/43.1% | 42.2%/43.8% |
| Actual SVG bytes | 91326 | 68199 |
| SVG path elements/subpaths | 1/21 | 1/21 |
| Actual C/L commands | 1445/0 | 1018/144 |
| Tiny-curve fallback count | 0 | 6 |
| Normalized binary source components/holes | 18/3 | 13/8 |
| SVG rerender components/holes | 18/3 | 13/8 |
| Source binary ink versus own SVG IoU | 0.97576 | 0.97640 |
| Tracing/local checks | 1.806 seconds | 1.796 seconds |
| Historical/new generation time | 29.666 seconds | 60.161 seconds |
| Download time | 1.623 seconds | 1.444 seconds |

Equal subpath counts do not mean equal content: new holes/connections differ. Topology preservation refers to each normalized binary source, not complete native2048 detail. Filtering below 3 pixels remains original M02, not relaxed. Smaller SVG is not greater accuracy; metadata also changes replay byte sizes slightly, with path identity checked separately.

Frozen manifest `path_cubic_segments` includes fallback segments and is easy to misread; table reparses actual d commands to separate C/L without changing manifest. Roughly doubled generation time is one cross-time observation, not stable throughput/billing measurement.

## Verification, decision, and stop

- 7 targeted tests passed: size-only change, single-call budget, missing/expired/wrong-scope confirmation blocks, wrong-size raw-byte retention, no invented expiry from balance, balance cannot bypass free protection.
- Both actual SVGs passed XML, Qt validity, currentColor black/blue, transparency, no bitmap/scripts/external dependencies.
- Actual Edge headless/Qt same-size blue renders show no missing lines; new SVG ink IoU0.98032, mean RGB difference0.0443, with edge antialiasing differences. Not full interactive acceptance.
- New output `publication_ready=false`, `anatomy_validated=false`; no 3D-mask clipping or manual retouch.

**Answers to five questions:**

1. **Actual native2048?** Yes: API usage, dimensions, raw response bytes corroborate.
2. **Equal-scale edge/fine-line gains?** Some clear gains here, especially sampling steps/palm lines; changed content limits attribution.
3. **Future default?** Retain as candidate size; one pair does not justify universal default, and production is unchanged.
4. **Errors/time/complexity?** About60 s versus historical30 s; smaller SVG but new microholes/144 L commands, not uniformly simpler. Contact nodes/fold ownership need review.
5. **Next minimum bottleneck?** Isolate1024 normalization and microhole polygon fallback losses on this existing2048 image; no new generation or simultaneous prompt changes. Generated thick junctions/ambiguity remain separate; vectorization cannot certify/fix gesture.

Stop after this round: no prompt optimization, super-resolution, M02-G requests, UI, pose, or collision development.

## Git, source snapshots, and backup

Branch `experiment/mano-m02r-native-resolution-v01`, HEAD `72269fdb2b67ea93629795e6238711728b4eee97`. Existing M02/M02-S uncommitted work retained; M02-R source/report added, uncommitted/unpushed. Final audit: `output/mano-m02r/live-verification.json`.

Original paused report/precall source in `before-live/`; call/delivery source in `source-snapshot-live-final/`. All1243 protected files unchanged; original PNG/SVG/frozen code untouched. Gallery index updates only this round's M02-R result entry.

All `output/mano-m02r/` ignored; PNG/full inputs/responses/SVG/comparisons/source snapshots local only. Hashes are not backup; prior GitHub backup excludes this new generation, and HEAD alone cannot restore uncommitted M02/M02-S/M02-R tools. No restricted material/secrets uploaded.
