# Skeleton is the authoritative input

After detection or an explicit editor action, the Schema 3 skeleton is read-only
to the Studio pipeline. Preview fitting, line rendering, AI generation, export
and MANO session restoration must not replace the editor session, its current
skeleton, original skeleton, undo history or saved input documents.

The flow is one-way:

```text
Detection / user joint editing -> frozen skeleton snapshot
                              -> MANO fit -> preview -> line / AI output
```

`Studio.finished` updates only the downstream mesh and preview state. It no
longer calls `synchronized_skeleton`, `_apply_edit`, `_sync` or refreshes the
editor skeleton. `resume_mano` also leaves the editor untouched.

Each native state stores `editor_targets` separately from fitted `scene_points`.
For repeated previews, the bridge compares the current editor to that snapshot.
No editor changes means exact full-pose replay, even when fitting residuals are
nonzero. A whole-hand editor translation becomes the same rigid translation
of the mesh. Joint edits target changed points while keeping the other fitted
points as continuity constraints. These are private worker targets; the source
skeleton stays unchanged. Displayed fitting error is still measured against
the editor snapshot, not against the adapted worker targets.

New saved sessions carry the snapshot in native-state.json. Older jobs can use
their original targets/ documents. Old exported sessions lacking both are
rebuilt from the current editor rather than guessing an input skeleton from
fitted joints. Restoring a session cannot restore or overwrite editor joints.

Validation on 2026-09-10:

- 30 automated tests passed across downstream read-only handling, session
  restore, MANO integration, user edits, failures and stale results.
- Three real two-hand cases ran through the native bridge and the Studio
  completion handler with the original skeleton retained. Coordinate data,
  session identity, history and original JSON file hashes were unchanged.
- Repeated preview maximum mesh drift was 5.56e-17 m.
- Local evidence: output/readonly-regression/report.json.

This contract does not require the fitted MANO model to exactly match all
input points. A fit discrepancy belongs to the preview and its diagnostics;
it must never be hidden by rewriting the source skeleton.
