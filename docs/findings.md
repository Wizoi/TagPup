# Findings

This file records every review finding, bug report and known problem: what was found, and where it stands. A finding that exists only in a conversation gets lost, and a decision that is not written down gets made again.

**This file holds the open findings.** A closed row (status starting `fixed`, `built`, `decided`, `closed`,
`accepted`, ...) is moved, byte for byte and with its number, to
`history/findings_closed_0001-0250.md` and so on ([index](history/README.md)) -- one file per 250 numbers.
A reference such as "#726" is found by its number there. The owner's decisions are collected in
[DECISIONS.md](DECISIONS.md); the rules that came out of findings are in [INVARIANTS.md](INVARIANTS.md).

- **Add a row when something is found**, before fixing it.
- **Severity** *(owner, 2026-10-09; CLAUDE.md, "Keeping the project small")*: start the Finding with `data:` (can lose or
  corrupt data), `wrong:` (a wrong result the owner sees) or `low:`. Only `data` and `wrong` block a merge; `low` rows are
  batched. Older rows carry none.
- **Status** is one of:
  - `open`
  - `fixed`: give the commit, by its hash or, for a row added in the same commit, its subject.
  - `not reproduced`: say what was tried.
  - `left as is`: say why.
  - `tabled`: say until when.
  - `planned`: give the phase in [ARCHITECTURE.md](ARCHITECTURE.md).
  - `watching`: nothing to do until it is reported again or reproduced *(owner, 2026-11-02)*. The row is moved by
    `tools/add_findings.py --watch N "why"` to [watching.md](watching.md): not counted open, not brought up in a report;
    **read watching.md when an issue is reported**, to see whether it is one of those. A reproduced one goes back here by hand.
- **Queued work** *(owner, 2026-11-24)*: a row whose Finding starts `work:` is work to do or in flight, kept here instead
  of a prose handoff. It never blocks a merge and `--open` does not list it; `tools/add_findings.py --work` does. Its status
  is `queued`, `claimed: <branch> <date>` (`--claim N`, refused when already claimed, closed or blocked; a claim over a day
  old whose branch has no commit in the last day is shown STALE and may be claimed again) or `blocked: #NNNN` /
  `blocked: owner decides <question>`; it closes (`fixed:`, `decided:` ...) and is archived like any row.
  `--note N "text"` appends a dated line to `work/N.md` (never rewritten); closing the row moves the notes to
  `history/work/N.md`. A branch's `B-n` row has no notes: `--take` it first.
  **Who does what**: the main session claims, on the trunk, before it launches a worker (`--claim N --branch <the
  worker's branch>`, committed); a claim made inside a worktree edits this table and conflicts on merge. A worker only
  notes (`--note N`), which writes a file of its own and merges cleanly, and records in a note what did not work and any
  follow-up. When it finishes, its last note is `metrics: agent=<type> model=<m> effort=<e> turns=<n> review-rounds=<n>`,
  so a phase end can tell whether a worker's size and effort paid off (a convention, not parsed). `--work` lists the rows
  that can be started first (`queued`, then `claimed`, then `blocked`; a row blocked on a closed `#NNNN` is shown
  UNBLOCKED and listed with the queued). A session starts with `--work`, not a handoff memory; a handoff is written only
  when a session must stop right now, and says so.
- **Decisions the owner makes** are marked *(owner, date)*. Don't reopen them without a new fact.
- **Never put real names here.** The library is photographs of real people.
- **Numbering is the main session's.** A worker does not number rows into this file (two branches that both do collide on
  merge). It writes `| ? |` rows with `tools/add_findings.py rows.md --branch-file docs/findings_pending/<branch>.md`
  (provisional `B-1`, `B-2`; never write a `B-n` into code or a commit message) and the main session, merging the branch,
  runs `tools/add_findings.py --take docs/findings_pending/<branch>.md`, which numbers the rows after the highest number
  in this file **and the archives**, and removes the file. `tools/add_findings.py --status N "fixed: abc"` sets a status
  (in the archive if the row is there); `--archive` moves the rows whose status closed.

Findings fixed before 2026-09-23 are in the git log (`git log --grep="^fix"`). This file starts with what was still open or decided on that day.

| # | Found | Finding | Status |
|---|---|---|---|
| 3376 | 2026-11-24 | work: retire ExifTool's READS of a JPEG's owned fields with a reader TagPup owns (owner, 2026-11-24: "strongly for retiring the tool where we can"). Today every JPEG field read is ExifTool (`field_values.read`, 15 call sites: the pre-write plan, read-back, undo checks, bake plan, the index's whole read); the own writer replaced only the write command. Sweep first (Files owner): which fields each site needs, owned vs not, the live counts, what a reader must handle; then a plan in docs/plans/ naming the ONE reader and what stays ExifTool (non-JPEG, fields TagPup does not own). Also speeds the suite (80% of ExifTool starts in the undo matrix are product reads). Plan: docs/plans/fast-trustworthy-test-suite.md (cut 2 findings, docs/work/3375.md notes 11-14). | claimed: own-metadata-l0a 2026-11-26 |
| 3495 | 2026-11-27 | low: B1's --apply refuses a running app server (launcher.running) and a second run of itself (a byte lock beside the library, `<library>.db.mint-identities.lock`, left in the data folder after), but not an index started by hand in TagPup CLI: the two processes share no lock for a file's write (file_changes.exclusively is per process). A photo both would mint at once: each reads the file again just before its write and keeps an id found then (_mint_kept), so the window is one ExifTool write: both processes read "no id" before either's replace, each writes its own id, the second replace wins, and the first's row then names an id the file no longer holds. The script's docstring and its refusal say to run it with TagPup closed and no `TagPup CLI` index running meanwhile. Not built: no live instance, and the index mints a photo holding its bake only when it recorded it this run (D1). user action: the owner runs the CLI's index of a folder of photo_index while the one-off writes it | open |
| 3516 | 2026-11-28 | low: #3514 (a clip left by its layout told from one held open by the write's error sentence in bake_after_index._give_clips) is not made typed in K1, whose --apply line now reads those counts: Result.errors holds strings (core/result.py `fail`), so a typed reason needs a Refused subclass in in_place and in field_values, a new details key in file_changes beside WRITER_REFUSED, and the reader in _give_clips, about 14 lines over four files (the brief's bound was 10). The counts are a line's, never a write's: a reworded sentence counts the clip failed, the clip itself written nothing either way. user action: a clip held open, or refused at its patch, during --clips --apply | open |
| 3542 | 2026-11-29 | low: the audit keys owed files by machine path (file_changes._audit records paths.stored(row.path)); a root moved to another drive or share (roots_location.change_location) leaves every owed record not reached, said once each, owed forever. user action: move a root after writes. live: 0 audit records (3 libraries hold rooted rows: 106,653 of 108,105 change_files rows in photo_index) | open |
| 3593 | 2026-11-30 | low: `Fields.write` and `_write` route a file to the clip arm by its name (`images.is_clip`), where every read since J2b routes by its first bytes (`in_place.header_held`): a clip named .jpg or a JPEG named .mp4 is read as what it is and written as what its name says. Media's to route; not widened in J2b. user action: a file renamed with another program's extension | open |
| 3616 | 2026-11-30 | low: the sentences of a forward write that stopped at a photo whose share did not answer say "ExifTool stopped answering" (`file_changes._share_stopped`: the photo's error and both refusals), but `_Stalled` is raised for the library's own patch (`PATCH_NOT_ANSWERED`) and, since J3a, its rewrite (`REWRITE_NOT_ANSWERED`) too, which start no ExifTool: most JPEG saves now. The remedy said (check the share or drive) is right. Not a one-line change: the three sentences are kept in four page fixtures (`tests/frontend/fixtures/batches.json`, `shift_replies.json`, `tags_replies.json`) and matched by two page tests (`bulk-edit.test.mjs`, `shifting-a-folders-date-taken.test.mjs`), the Pages owner's. user action: a share stops answering during a save of a JPEG the library patches or rewrites | open |
| 3632 | 2026-11-30 | low: `refresh_rows.reread` (sync.py ~634) runs in the same after-the-walk phase as the read #3628 gave progress, and tells nothing: a whole sync after a bulk change of files made outside TagPup (thousands of changed rows) re-reads them on the share with no progress and will be called stuck the same way (activity.STUCK_AFTER). user action: files rewritten by another program in bulk, then a sync. | open |
| 3637 | 2026-11-30 | low: `segment_edits._extension_kept` leaves to ExifTool a write naming a property the photo's extended XMP holds (the copy ExifTool's read answers over the main packet's); 0 of the 2,586 live extended-XMP JPEGs (2,489 / 85 / 7 / 5, photo_index / kr-track / mu_dance / renton_parkrun) hold one of the properties a write names (counted 2026-11-30). user action: ExifTool's rewrite of a packet that outgrows its 64 KB segment (J3b-2's split, ExifTool's until then: 69 / 37 / 61 operations of the J3a census) can move the largest properties into the extension | open |
| 3645 | 2026-11-30 | low: tests/test_log_runs.py test_a_job_that_logs_nothing_still_shows_its_start_under_its_run fails run alone (`[] is not true`): it relies on an earlier test leaving the root logger at INFO; the new sync start-line test there sets its logger's level itself. user action: run that one test by name | open |
| 3646 | 2026-11-30 | low: long steps whose run log says nothing while they run (#3629, "should there be more data put into the logs as it progresses?"): the indexer's metadata, faces and vectors phases (tagpup_cli.py _say: progress to the parent's pipe only, none to indexer-*.log); the daily picture review (picture_scrub.review, up to an hour: only notable files and its end line); a snapshot (services/snapshots.take, store backup: no line at start or end, the job's start line its only one); the sync's pairing read is #3628's. user action: the owner opens Logs for this run on a long index or picture review | open |
| 3654 | 2026-11-30 | low: `metadata_check`'s KNOWN list of layout differences does not know the IFD0 XMP packet deviation (the library writes a copy ExifTool leaves stale, #3651); a check over a photo with an IFD0 packet reports it as an unknown difference. user action: Check on a photo holding an XMP packet in IFD0 (live: 39 photos, counted 2026-11-30 by the sample check). | open |
| 3656 | 2026-11-30 | low: #3640's scatter of layout refusals is widened by `xmp_packet.split` (one more place that refuses a layout); J3c makes layout refusals one `Refused` owner. user action: a write to a photo whose XMP packet cannot be split (live: none counted). | open |
| 3657 | 2026-11-30 | low: `_xmp_segments` spells the XMP segment by hand beside `_segment_of`; one reader of "which segment is the packet" should own it. user action: any write that edits an XMP packet (every XMP write). | open |
