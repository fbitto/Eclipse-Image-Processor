# L4 — Harden automatic recovery and global edit history

[Long-term plan](README.md) · [Session handoff](../README.md) · Proposed follow-up, no assigned release

## Starting point

The [settings guide](../../settings.md#automatic-recovery) describes a local recovery JSON per instance after about 1.5 seconds of inactivity. Undo and Redo retain up to 60 edits per image. History and comparison slots are session-local. A source-crop dialog has separate history until Apply.

## Proposed work

1. Exercise `gui/edit_session.py` using isolated application data. Simulate interruption before and after the atomic write, read-only storage, a full disk, malformed JSON, multiple instances and a stale session. Never use a real user's recovery directory in tests.
2. Verify a last-good snapshot survives write failures. Keep active sessions isolated. Restore only after the referenced source and companion are resolved and validated. Preserve recovery data across failed attempts. Respect explicit discard and normal close.
3. Test compound edits across source crop, paused export crop, background sample edits, geometry changes, filter settings and radial drags. A completed gesture should have one undo entry. New edits clear redo. Guard against stale calculations replacing a restored state.
4. Preserve version 5 compatibility and the separation between saved projects and crash snapshots. Consider additional local checkpoints only after demonstrating a recovery case the current design cannot address.

## Evidence for completion

Run `test_edit_session`, `test_project_settings`, `test_source_crop`, `test_gui_interactions` and `test_preview_cancellation`. Perform a controlled interruption with a disposable project. Compare restored controls, crop coordinates, masks and output hashes. Verify no paths or pixels enter shared logs inadvertently.

Update the [session log](../README.md#session-log) with results, outstanding risks and the next decision. Use the restored-state tests as prerequisites for [L5](05-comparison-presets.md).
