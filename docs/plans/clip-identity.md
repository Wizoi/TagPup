# Plan: a clip carries an identity (stages K and K1 of own-metadata-library)
Status: BUILT 2026-11-28: K merged (86c5a3d2) and K1 merged (899009ab, `scripts/mint_identities.py --clips`; #3496 closed decided 83020683). K1 ran on the live libraries and was deleted (`scripts/mint_identities.py`, with its arms of the bake: dry run 0 left, 2026-12-10, on photo_index, ridge-track, dance_school, youth-orchestra and harbour_parkrun)

Owner decision 2026-11-28 (DECISIONS; finding #3496): a clip (MP4, MOV, M4V) holds an XMP `DocumentID` as a photo does, so a
clip moved or renamed outside TagPup keeps its row, tags and history by the pairing a photo has. This amends DECISIONS
2026-11-02 item (7) ("a video gets no DocumentID"). Designed 2026-11-28 by a read-only design agent; the owners review each cut.

Live, counted 2026-11-27 read-only (document_id NULL, kind video): photo_index 2,851 (.mp4 1,675, .mov 1,173, .m4v 3),
ridge-track 5, dance_school 4; 70 clips of photo_index hold one. Each brief re-takes: clips with no XMP box / with an XMP box and
no id / with an id; by patch class (in place, grown, appended, refused by layout); clips with a tail, size 0, fragmented,
two XMP; clips of 4 GB or more; clips whose folder answers. With no XMP key in their row, of those with no id (read-only
2026-11-28): photo_index 0 of 2,851, ridge-track 5 of 5, dance_school 0 of 4 (the clip one-offs of 2026-11-09..14 gave
photo_index's an XMP); only ridge-track's are appended.

## Order (serial)
M, B1 (photos), **K**, **K1**, G, B2, J1, ... K does not wait for C1: a clip's XMP is already written by our own patcher
(`in_place.patch_clip`, `clip_patch`, `segment_edits.new_packet`; `field_values._clip_written`: ExifTool is not asked);
C1 changes only the reader. C1's brief gets one line and corpus items: the id in each XMP class (Adobe-wrapped uuid, bare
Description, TagPup-appended box, `.mov` XMP_ in udta, Pixel `ilst XMP_`, Premiere attribute-form packets, the two-XMP refusal).

## K. The index's bake gives a new clip its identity (about 350 lines, Files and Media)
- **Steady state, no command run.** `bake_after_index.bake_folders` gets a second pass per folder: the clips the index
  recorded this run (`handed`) whose row's `document_id` is NULL (a rows-only read); an old clip of the folder it did not
  record is written nothing (DECISIONS 2026-11-28: K1's). One `file_changes.write_fields` per folder with `{DOCUMENT_ID: [minted]}`, through
  the existing `_write` and `_mint_kept`, under `baking.INDEX_OPERATION` (one internal change, in no History, never undone: a
  user save's undo would give back "no id"). `write_fields` reads the file again before it writes; a clip that gained an id
  meanwhile is kept and its row follows.
- **One rule.** `identity.to_give(held_id, whole)` in `tagpup/files/identity.py` returns a new id only when the file holds
  none and the caller's guard says the file is whole: a photo's guard is its full decode plus `images.incomplete` (today's
  `_minted`, which now calls it); a clip's is `clip_patch._understood` (a zeros-only tail is allowed). The id's form stays
  `xmp.did:<uuid>`.
- **Admission.** `fields.CLIP_IDENTITY = (DOCUMENT_ID,)`; `clip_refused` and `_clip_admitted` accept it only when the
  operation is `INDEX_OPERATION`; no page's `writes()` names it. `EDITED_AS` already maps it, so a later tag write edits
  the packet and keeps the id.
- **A clip the patcher leaves** (no moov, two moov, fragmented, a broken child, two XMP, a non-blank tail, a last box of
  size 0), held open, away or in conflict is counted by reason and never stamped, and keeps no id until a bake that hands
  it (K1's bake of every clip, or its file changing so an index records it again): an index hands only the clips it
  records, and a clip, owed by its stamp alone, has no fingerprint row to make it owed. No whole-file
  rewrite of a clip exists in the library (DECISIONS 2026-11-05), so a refused clip stays without an id, paired by name,
  size and time. The bake's line gains "clips given an identity N, left N (layout), held N".
- **Readers.** Sync pairing is kind-blind (`relink_photos.claims_of`): no code change; a scenario test with a moved and renamed
  clip. Convert and Make smaller carry the packet (`packet_held`/`packet_given`), so an id travels and the old file is
  deleted (test that an id survives both; check `convert._short_of`). Doctor: no new check. Amend DECISIONS 2026-11-02 (7),
  docs/domains/media.md and files.md ("With a DocumentID" counts), INVARIANTS and the integration charter rows.
- **Gate.** A scenario test on a corpus library: a clip with no XMP, a bare Description, a free run and a tail each handled
  as above; a second run mints nothing; the row's `document_id` and stamp follow; a moved and renamed clip is paired by id;
  the mint journals no History row. ExifTool under replay, plus one `--real-exiftool` run (K adds a clip read shape).
- **Fixtures.** The classes above, each a captured box layout with texts replaced by fictional values of the same length.

## K1. One-off: give the existing clips their identity (about 150 lines, deleted at 0 left)
Steady state: a clip added afterwards gets its id from K's pass, no command. K1 calls that same service for every folder owed
(a rows-only list `folders_owing_clips`), never a copy: `scripts/mint_clip_identities.py` (a sibling of
`scripts/mint_identities.py`, same scaffold, byte lock, `launcher.running()` refusal, no CLI index meanwhile, snapshot via
`snapshots.before_a_long_write`). Dry run by default: per library and folder, to give / patchable how (in place, grown,
appended) / left by layout / held / not answered, from the boxes only. `--apply` after the owner's go-ahead, `--limit` first
so the owner can look at a clip. Ctrl+C stops after the folder under way; the next open settles the file under way by its
bytes (`in_place.held`: OLD, TORN, NEW; a torn grown file is put back). A clip a player holds open is counted held and tried
again, never waited for; a clip in Convert's flight is skipped. `wrote N` counts clips whose write reported done and whose
stamp is recorded, and a second line counts rows given an id their file already held. Deleted when its dry run says 0 left
(clips refused by layout stay counted for the owner).
K1's brief decides whether, once K1 has run on the existing clips, the index also gives an id to any id-less clip of a
folder it touches (`mint_current` and `clips` folded into one flag, the None arm and CLIPS_RECORDED/CLIPS_ALL deleted: a
clip K left, held open or away, then gets its id from the next index of its folder); and the Files owner advises that K1
extend `scripts/mint_identities.py` (one lock, one snapshot, one go-ahead) rather than a sibling script copying its scaffold.

## Risks to tell the owner
- The patch changes each minted clip's size and mtime; the row's stamp and vectors follow (`embeddings.restamp`), but a
  clip's poster cache name holds the mtime, so each is made again once, on its next view (ffmpeg).
- About 2,860 clips across shares: only header and tail bytes are touched; the cost is opens.
- A copy in Explorer duplicates its id: two claimants stay unpaired (ambiguous), as for photos. An editor that rewrites a
  clip's XMP (Premiere on export) may drop the id, as for photos.
- Convert and Make smaller keep the id on the copy (the original is deleted, so no id is ever shared); Adobe would mint a new
  id with OriginalDocumentID, here the clip keeps its row.
- A refused layout leaves a clip without an id: the census gives the number; the brief does not promise 100%.
