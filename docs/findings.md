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
- **A merge carries its own rows** *(retro 2026-12-10, #4267)*: no findings-only commit after it. The main session runs
  `git merge --no-ff --no-commit <branch>`, then one `tools/add_findings.py --take docs/findings_pending/<branch>.md
  --status N "fixed: <the branch's commit>" ... --archive`, stages docs/findings.md, docs/history/ and the removed
  pending file, and commits the merge: its rows numbered, its rows closed and archived in the commit that brings the fix.
  A finding recorded before its fix (a review's, a bug the owner hit) is still a commit of its own.

Findings fixed before 2026-09-23 are in the git log (`git log --grep="^fix"`). This file starts with what was still open or decided on that day.

| # | Found | Finding | Status |
|---|---|---|---|
| 5571 | 2026-12-20 connections-per-admin C2 fix round | work: the browser tests' page helpers in one tests module beside `Browser` (tests/test_a_stranger_sees_the_shared_page_in_a_browser.py): `answer` (ten copies, each routing this PC's door alone or two doors through their own test clients, so one helper taking the doors), `shot` and `press` (two copies each, tests/test_a_gathering_s_cards_in_a_browser.py and tests/test_the_admin_s_accounts_in_a_browser.py), every browser test importing them. A branch of its own: it touches ten browser tests of several owners. | queued |
| 5708 | 2026-12-23 owner ("how come camera metadata missing, anything else missing after a shrink?") | data: Convert and Make smaller replace the original with ffmpeg's copy, which keeps only its title (`-map_metadata 0`) of the container's own metadata: measured 2026-12-23 on four photo_index clips copied to a scratch folder, ExifTool before and after `clip_convert.arguments`: a Pixel clip loses its keys (com.android.manufacturer/model/capture.fps: QuickTime:AndroidMake/Model) and its udta (c)xyz location (ffmpeg writes a loci box TagPup does not read: Composite GPS gone); an iPad clip its keys com.apple.quicktime.make/model/creationdate/software and udta (c)mak/(c)mod/(c)swr; a Canon EOS clip its whole CNTH (EXIF Make, Model, lens, both dates, serial). `-movflags +use_metadata_tags` is no fix: it carries com.android.* keys verbatim but renames Apple's (com.apple.quicktime.make -> make), turns (c)xyz into a keys `location` no reader of TagPup's reads, moves the title out of the item list TagPup reads and writes, and adds major_brand/minor_version/compatible_brands keys. Live (photo_index, counted 2026-12-23): 416 clips with Android camera keys, 746 with QuickTime Make/Model; the 081 and 091 concert clips made smaller 2026-12-23 already lost theirs (their originals deleted). Fix: the copy carries the original's camera and location boxes, placed by TagPup's own box writer (Media; plan first). | open |
| 5709 | 2026-12-23 CK plan review, Files owner | wrong: docs/plans/conversion-keeps-camera-metadata.md did not order the carry's rewrite before `services/convert._packet_carried`, whose XMP uuid is appended at the temp's end: moved after it, mdat would be written over it. | open |
| 5710 | 2026-12-23 CK plan review, Files owner | wrong: the plan appended the carried moov/meta after the copy's udta; `clip_fields._tag` answers the last copy in file order, so a clip holding its location in udta (c)xyz and keys ISO6709 could read back the other one and `verified` refuse a good conversion. | open |
| 5711 | 2026-12-23 CK plan review, Media and Files owners | wrong: the plan had `verified` read the temp "by clip_fields"; the temp's name (`.mp4.tagpup-convert`) is no clip's, so `fields.read_one` refuses it and every conversion would be refused, or a second caller of `clip_fields.row` be added. | open |
| 5712 | 2026-12-23 CK plan review, Media owner | wrong: the plan called `clip_carry` pure and had it move mdat in the temp: a clip's bytes are written by Media's named writers only (`clip_convert` owns the temp's writes). | open |
| 5713 | 2026-12-23 CK plan review, Files owner | low: the plan's refusal rule for an original whose boxes do not walk whole respelled `clip_patch.understood`, and left a carried trak/meta's own `broken` unchecked. user action: Convert or Make smaller of such a clip. | open |
| 5714 | 2026-12-23 CK plan review, Files owner | low: the plan's udta carry did not exclude `containers.TITLE_ITEM` (a second title makes `Video.title_item` None) nor name the carry as a writer of the temp under `shares.bounded`. user action: Convert of a clip holding a udta title. | open |
| 5715 | 2026-12-23 CK plan review, Media owner | low: with the original's `chpl` carried, ffmpeg would also write its own (no `-map_chapters -1`). live: 1 | open |
| 5716 | 2026-12-23 CK plan review, Media owner | low: the plan's exclusion list restated `containers.XMP_UUID`, `FREE_TYPES`, `XTRA`, `ITEM_LISTS`; and a carried keys `com.apple.quicktime.title` would keep a stale title (to count in CK1). user action: Convert of an Apple clip. | open |
| 5717 | 2026-12-23 CK plan review, Media owner | low: the plan's privacy reason for not carrying into a playable copy was false: a playable original and the replacing copy are streamed byte for byte, location boxes included. user action: open a share link to a clip. | open |
| 5718 | 2026-12-23 CK plan review, Media owner | low: the plan put the MadeSmaller scenario in tests/test_an_hevc_clip_played_from_its_copy.py; it belongs with the conversion's in tests/test_a_clip_converted.py. user action: Make smaller. | open |
