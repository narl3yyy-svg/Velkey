# Design note: merging databases

Velkey 0.2 merges a changed database file instead of only warning about it. The code is
[`velkey/merge.py`](../../velkey/merge.py) (pure Python, no GTK); tests are in
[`tests/test_merge.py`](../../tests/test_merge.py).

## When it runs

- **Ctrl+S over a file another program changed**: *Merge and Save* (default), *Overwrite*, *Cancel*.
  The file on disk is opened with the master key already in memory (`Database.open_like`). If that
  key no longer opens it (master key changed elsewhere), Velkey says so and suggests *File → Merge
  From Database…*, where the other key can be typed.
- **Automatic saves** never merge or overwrite on their own; they leave a notice and wait for Ctrl+S.
- **File → Merge From Database…** merges any `.kdbx` into the current tab; the result is saved by the
  next save.

The open database is always the *target*: its master key, cipher, KDF and other settings are kept.

## Rules (KeePassXC-compatible)

| Situation | Result |
|---|---|
| Entry/group only on one side | Copied in, unless the other side's `DeletedObjects` deleted it at or after its last change or move |
| Entry changed on both sides | Newer `LastModificationTime` wins; the losing version goes into History |
| Same time, different data | Target kept, the other version added to History |
| Histories | United; one version per modification time; target's `HistoryMaxItems` / `HistoryMaxSize` applied (oldest dropped) |
| Location | Newer `Times/LocationChanged` decides the parent group; the merged entry keeps the newest `LocationChanged` |
| Group properties (name, notes, icon…) | Newer `LastModificationTime` wins; children are merged separately |
| Deletion on the other side | Applied if the object was not changed or moved after the deletion time; groups only once empty |
| `DeletedObjects` | United, latest time per UUID; existing records updated in place (so undo of an unsaved deletion still works) |
| Attachments | Copied into the target's binary pool (deduplicated on save) |
| Custom icons | Copied when used or not deleted in the target |
| Recycle bin | If the target has none and the source's recycle bin group came across, it becomes the target's |
| Unrelated databases (different root UUID) | Source root's children are merged under the target root |

Not merged: database-level metadata (name, description, settings, custom data); the target's win.

## Why the open database is the target

The unlocked tab holds unsaved state (pending deletions with undo, selection, open dialogs). Merging
the disk copy *into* it keeps object identity for everything that did not change, so the UI and undo
logs stay valid, and the final write goes through the normal atomic save.
