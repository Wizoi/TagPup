# Stopped change follows faces: a change of photo files that stops part-way still names or unnames the faces of the files it wrote
Status: BUILT 2026-12-09: merged 261a43ef (#4222), with the stopped undo's unnaming before it (45ed5feb, #4216)

Live count: 0 changes of photo files `planned` or `writing` in the six library files under data/ (photo_index 140 `conflict`,
harbour_parkrun 5, the rest none; counted read-only 2026-12-09 by the reviewer of fix-4216-stopped-undo-unnames). Finding #4222
(wrong). User action: take a person off 300 selected photos in the bulk edit and press Cancel after the first chunk: 100 files
are written and journaled done, the change applied and undoable, the reply refused ("Stopped as asked") -- and the 100 photos'
faces keep the person whose tag is gone, so the next tags-from-faces puts the tag back. The same for a share that stops
answering, Ctrl+C in the CLI, a kill or an update's hand-over (the last two finished later by a settle).

Domains: Files (the journaled file-write path, `file_changes`), People (what a change does to faces, `face_people`);
integration reviews the seam (the replies' `unnamed_faces` / `renamed_faces` / `faces_problem`).

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
|---|---|---|---|
| What a change of photo files does to its photos' faces | `face_people.follow_change` (from the change's own files: a file not written is not touched; a second pass finds nothing) | People | existing: unchanged |
| When a FORWARD change is followed | `file_changes.finish_forward` -- every forward finish goes through it (`_write_fields` at a stop or the end, `_settle_stopped`, convert), and `_finish`'s forward arm is made to call it instead of `file_journal.finish` directly | Files | existing: widened |
| When an UNDO is followed | `file_changes._faces_follow(..., undone=True)` (#4216) | Files | existing: the forward follow is the same function with `undone=False` |
| Said in the reply | the write's Result details, as `tagging.follow_people` says them today (`unnamed_faces`, `renamed_faces`, `faces_changes`, `faces_problem`; never raises) | Files | existing: moved |
| Deleted | `tagging.follow_people` and its two calls (`save_photo`, `change_tags_of`), the `moved` argument if the follow runs before save_photo's rename with the row still at the old path | Files | removed |

Decided (main session, 2026-12-09): a stop that applied files follows the faces of the files it applied, as a whole write does;
no new meaning, the existing rule (#908) reached on every path. The follow runs after the write loop's held connections,
`_audit_batch` and `fields.together()` have closed (it writes through journal.apply and reads the photos' tags), never inside
them: if `finish_forward` is called inside them, it hands the follow back to the loop's caller to run after they close.

Steady-state writer: every forward change finishes in `finish_forward`; no command.
One-offs: none (no change is pending in any library).

Cut (one merge, `tagpup-worker`, Domain: files): the follow moved into the one finish, `follow_people` deleted; the scenario
test "a bulk edit taking a person off, stopped after its first chunk (Cancel; a share that stops answering; killed and settled),
leaves the written photos' faces unnamed and the unwritten ones named", run against the old code first; the reply shapes
unchanged (tests/test_face_people_follow_file_changes.py and the page tests that read `unnamed_faces`).

How it fails: stopped between chunks (Cancel), a share stall, killed part-way then settled at the next start, a save of one
photo renamed in the same save (`moved`), two writes at once (the batch lock), a follow that raises (the files are written all
the same, `faces_problem` said), a change that wrote nothing (ERASED: nothing to follow).
