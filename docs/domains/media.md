# Media (clips): the state of the domain

The domain's charter is `.claude/agents/tagpup-owner-media.md`: its Scope, the contract the other domains rely on, its
invariants and guards, and its scenarios C1 to C12 (C for clips: M2 to M7 are the video milestones' labels). It was
carved out of Files and sync, with two scenarios of Views, on 2026-11-13 (#2926, DECISIONS 2026-11-13): no product code
moved. This page states each of the seven conditions of health (docs/OWNERS.md) with its evidence and date. A
condition not met is the domain's queue.

## What the domain holds (counted 2026-12-09, read-only, `db.readonly_uri`)

| Library | Photos | Clips | .mp4 | .mov | .m4v | Of an old format (.wmv, .mpg, .mpeg, .avi, .mod) | Clips never read | Clips with a DocumentID |
|---|---|---|---|---|---|---|---|---|
| photo_index | 57,463 | 2,927 | 1,751 | 1,173 | 3 | 0 | 0 | 2,926 |
| ridge-track | 2,182 | 5 | 5 | 0 | 0 | 0 | 0 | 5 |
| harbour_parkrun | 1,309 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dance_school | 1,280 | 4 | 4 | 0 | 0 | 0 | 0 | 4 |
| another library file in `data/` | 1,776 | 159 | 159 | 0 | 0 | 0 | 0 | 159 |

A clip is a row of `photos` with `kind = 'video'`; its row, journal and write door are a photo's. The table is of
2026-12-09. Counted 2026-12-30 over the eight library files: 3,335 clips, .mp4 2,110, .mov 1,221, .m4v 3 and .mpeg 1,
a clip of an old format, never read (its row holds no field); 19 rows hold no XMP field (18 .mp4 and the .mpeg). No
clip of photo_index, ridge-track, harbour_parkrun or dance_school is undated; 2 of the other library file's are. How many a browser cannot play is
not counted: `clip_plan` asks ffprobe of the file, and the shares do not answer for a count.

## What the domain answers

| Rule | Where | Scenario |
|---|---|---|
| A clip's frames and its streams' codecs are read only through ffmpeg in `files/video_frames` (never raising into the caller, no child left running) | `tagpup/files/video_frames.py` | C1, `tests/test_frames_of_a_video.py` |
| A clip's tags, title and Date Taken are patched in place into its XMP (`clip_patch` says where; `in_place.patch_clip` writes; Files asks `clip_patch` besides: `field_values.clip_date_refused` its `holds_date`, `field_values.clip_whole` its `understood` (the guard of a clip's identity), and `clip_fields.read`, through `in_place.header_held`, its `header_dates`), never by ExifTool's rewrite; one the patch cannot place is refused before anything is written | `tagpup/files/clip_patch.py`, Files' `in_place.py` | C2, C5, C6 |
| A clip's fields are read from its boxes, as ExifTool 13.59 reads them, only by `files/clip_fields` (stage C1 of docs/plans/own-metadata-library.md), for the index, a refresh and a save alike: `field_values._own_row` over `in_place.header_held` is the one caller of `clip_fields.read` and `row`, a clip told by its first bytes in the same open and asked none of the copies a clip does not hold (`fields.asked_of_a_clip`: IPTC's, EXIF's XPKeywords, ImageDescription and XPComment). ExifTool is asked nothing of a clip; a file named as a clip that starts as none (an older format) is refused with one sentence (`field_values.NOT_READ_OLD_FORMAT`, `OldFormat`). `read` is what its metadata boxes hold, from a handle the caller opens and bounds on a share (never mdat: a clip over 4 GB costs what any does), `row` the fields asked; what it holds that is not read is a sentence in `unread`; a read that fails raises. Its XMP packet is read in one place, `clip_fields.packet` (in_place's too), an item's data atoms in one, `clip_patch.data_atoms`. Files' pieces it uses: `segment_edits.held_in` (the packet read as a PNG's or a TIFF's; MVTG's bare IFD, `exif_block.held`'s `bare`) and `held` (a CNTH's JPEG, as a photo's header), `containers.boxes_in` (a CNTH's boxes by their headers), `segment_edits.answered` and `exif_date`, `containers.listed`, and the walk's `ITEM_LISTS` (live, read-only 2026-12-07, through the index's read: 3,094 clips read, 0 differing from their stored raw_metadata) | `tagpup/files/clip_fields.py`, Files' `segment_edits.py`, `containers.py` | C10 (`tests/test_a_clips_fields_read_from_its_boxes.py`), C11 (`tests/test_an_index_reads_a_clips_fields_from_its_boxes.py`) |
| A video is played by `/api/video-file`, named by its id or by its path (any clip this PC reaches, one of a folder no library holds included: `services.photos.video_at`, the one rule of which clip a path names and whether it is served; DECISIONS 2026-12-04): a range at a time, at most `VIDEO_SPAN` (4 MiB), 206 / 416 / 400 / 404 / 503 / 409 as the route's docstring says, to this PC only; a stream that cannot go on ends short; a share not answering is one bounded look (`shares.reachable_stamp`), and the bytes are read only through `shares.read_span` (`services.photos.video_bytes`) | Files' `services/photos.py`, `files/shares.read_span` | C8 (`tests/test_playing_a_video.py`) |
| A clip the browser does not play (an error, or its sound with no picture: `videoWidth` 0 once its first data is loaded) is asked of `/api/clip/convert-plan`, by its id or its path, and the status line says the server's sentence while that clip is still the one shown (`web/tagpup/media.js`); the plan is `files/convertible.plan_for` of the codecs one bounded ffprobe run finds (`services.photos.clip_plan`, `video_frames.streams`): NOTHING or REENCODE, an older format always REENCODE; it writes nothing (DECISIONS 2026-11-09) | `tagpup/files/convertible.py`, `web/tagpup/media.js` | C8 (`tests/test_what_a_clip_needs_to_play.py`, `tests/frontend/video-viewer.test.mjs`) |
| A held clip in an event gathering's review (`services/held_clips.ask`, docs/plans/event-gathering.md F8): answered at once, its making (`services/clip_makings`, keyed by its destination, the holding area's `made/` copy; an update's drain stops and waits for every making, docs/plans/hevc-playable-copy.md H2a) on a thread of its own, one a clip in the process (two asks join it); its poster (`thumbs.poster`) and, for a clip `convertible` says a browser does not play, a copy converted and verified by `clip_convert`, both kept in the holding area's `made/` beside the held file and removed with it (`holding.remove` stops the reads of it under way, waits for them, then removes); an HEVC or H.264 clip plays as it is; a file's problem (cut short before its index) said once; import copies the held original. No gathering is live yet (no gather file in the data folder, counted read-only 2026-12-15) | `tagpup/services/clip_makings.py`, `tagpup/services/held_clips.py`, Files' `files/holding.py` | C12 (`tests/test_a_held_clip_shown_and_played_in_review.py`) |
| A clip's picture in the grid is its poster, of five moments ffmpeg takes the sharpest frame that is not dark (`files/video_frames.poster`; DECISIONS 2026-12-11), kept as a photo's thumbnail is; ffmpeg is a prerequisite checked at start (`config.ffmpeg_problem`; DECISIONS 2026-11-06) | Files' `files/thumbs.py` (`poster`), Views' `services/thumbnails.py` | C9 (`tests/test_a_clip_shows_its_poster.py`) |
| Convert and Make smaller: one journaled change never undone, the copy on its disk before it is recorded, the original deleted for good last; Make smaller's copy that comes out no smaller is removed and the clip left as it is (`NOT_SMALLER`); the original's XMP packet put whole into the copy before it is verified (`field_values.packet_held` and `packet_given`, the pair; the packet not read back), what it carries written over it (a clip's Date Taken into its XMP dates and its QuickTime headers in one patch, as a save writes it: DECISIONS 2026-11-13), every other property kept (owner 2026-11-13, #2938); a clip holding XMP no patch reads (two XMP boxes) refused before ffmpeg runs, an old format holding none to carry; a clip named by its id or -- a clip of a folder no library holds -- its path (`/api/clip/convert`, DECISIONS 2026-12-04): its change the open library's, its file recorded with no photo and settled by its path, a row the index makes meanwhile followed to the MP4 (`_followed`), one conversion of a file at a time in the process (`paths.key`), refused while its folder waits or runs in the library's index queue (`IndexQueue.covering`); the page asks in TagPup's own dialog (`dialog.js` `askYes`) | `tagpup/services/convert.py`, `tagpup/files/clip_convert.py`, `web/tagpup/clip-convert.js` | C7 (`tests/test_a_clip_converted.py`, `tests/frontend/clip-convert.test.mjs`) |

- **A clip's identity** (DECISIONS 2026-11-28, A CLIP CARRIES AN IDENTITY, amending 2026-11-02 item 7): the index's
  bake gives a clip it recorded this run whose row records no DocumentID an `xmp.did:` one (`identity.to_give`, its guard
  `field_values.clip_whole`: the boxes a patch understands), patched into its XMP under the index's internal change; an
  old clip of the folder it did not record is written nothing (DECISIONS 2026-11-28, clips minted by the index: only
  those it recorded); the clips recorded before were given theirs by the one-off K1 (docs/plans/clip-identity.md),
  deleted at 0 left, 2026-12-10. With a DocumentID, counted 2026-12-09 read-only: 2,926 of photo_index's 2,927 clips,
  and every clip of the other libraries. A clip moved and renamed outside TagPup is then paired by it as a photo is;
  Convert and Make smaller carry it into the copy (`tests/test_a_new_clip_is_given_an_identity.py`, Files' F3).
- **A clip's Date Taken** (DECISIONS 2026-11-08, A5 (D) REVISED) is written into its XMP's exif:DateTimeOriginal, and
  into its xmp:CreateDate only where it holds one (`fields.held_dates`, decided when the write is planned). The same
  save sets the creation time of every QuickTime header (the movie's, each track's, each media's;
  `fields.CLIP_HEADER_DATES`) in the one patch, each at its box's width (version 0 or 1) and as the local date's digits
  (a header TagPup wrote is local-as-UTC; a camera's stays UTC, DECISIONS 2026-11-02 item 8): a box holding the date
  already is skipped, a clip whose XMP holds the date and whose headers hold zeros has them written (#3002), and a
  header is never written without its XMP date beside it (`field_values.clip_refused`). A date before 1904, after
  early 2040, or not to the second is refused before anything is written (`field_values.clip_date_refused`, asking
  `clip_patch.holds_date`); the page's minute-only value is given its seconds (`fields.date_taken_value`). Reads of the
  three header fields are the clip reader's (`in_place.header_held`, `clip_fields`), per box, since ExifTool answers
  one value per kind. The index dates a clip by its XMP dates first (`dates.CLIP_XMP_DATE_FIELDS`), then its QuickTime
  ones (`dates.CLIP_DATE_FIELDS`; the reader prefers XMP). Convert's carry writes the QuickTime headers with the XMP
  date, as a save does (DECISIONS 2026-11-13). The clips dated or written before these rules were put right by
  one-offs since deleted (#2734): photo_index's "rederive clip dates" is undone from History as a change of rows is,
  its "date clip headers" (changes 8891 and 8892, 778 clips) as a save is (`journal.RETIRED`; undoing 8892 opens 777
  clips on the share). C5: `tests/test_a_clip_dated_through_the_journal.py`.
- **A clip whose file holds no date** (its QuickTime dates zeros, no XMP date) is dated by the whole date in its file
  name at midnight (`dates.name_date`: `YYYY-MM-DD`, `YYYY_MM_DD`, `YYYY.MM.DD`, `YYYYMMDD`, the first that is a day of
  its year), never by its folder's name (DECISIONS 2026-11-13). Its year is the year of its Date Taken alone
  (`dates.photo_year`): a clip with no Date Taken has no year, neither its folder's nor a year alone in its name, so
  the owner finds it among the undated to date it by hand (DECISIONS 2026-11-13, #2941); a photo keeps its year from
  its file or folder names. Two one-offs, since deleted, dated the clips undated when the rules came: "date clips by
  their names" (photo_index change 8261, 669 clips) and, once, "date undated photos by their folders" (DECISIONS
  2026-11-15, photo_index changes 10630 and 10631: an undated clip in a folder named with a full date; not a standing
  rule). Each is undone from History as a save is (`journal.RETIRED`). C5: `tests/test_a_clip_dated_by_its_name.py`.

## The seven conditions (first stated 2026-11-13, at the carve; checked against the trunk 2026-12-09)

1. **No reach-ins.** Met: Media calls Files' write door (contract row 1, `docs/domains/integration-contracts.md`) and adds none, and
   reaches out through two rows besides: Files' packet pair (row 77) and Integration's index queue (row 87,
   `IndexQueue.covering`). Its clip modules are reached by Views' `services/search.PhotoIndex` (row 73,
   `video_frames.frames`: the frames of a clip the index, `embed-photos` and Suggest make its vectors of), the viewer
   (row 69) and the thumbnails (row 74, the poster through `thumbs.poster`), each a row with its guard. The clip parts
   of Files' modules (the charter's "Not yours" line) stay Files' code, reviewed by both owners: a shared review, not a
   second owner.
2. **No rule written twice.** Met: whether a browser plays a clip is `convertible`'s alone; where a patch goes,
   `clip_patch`'s; a clip's fields read from its boxes, `clip_fields`' (its packet `clip_fields.packet`, an item's data
   atoms `clip_patch.data_atoms`); ffmpeg reads a clip in `video_frames` and writes one in `clip_convert` (which reads
   its temp's length with ffprobe, `length_of`, to verify it); the moov a conversion's copy carries (its original's
   camera, lens and location boxes, #5708) is laid in `clip_carry`, which reads the original's and the copy's layout and
   moov alike (`clip_carry.held`), and put at the front of the temp by `clip_convert`; the camera fields checked are
   `clip_fields.CAMERA_READ`, made from its camera readers; `config.ffmpeg_problem` runs `-version` alone, the
   prerequisite check.
3. **No hidden coupling.** Met: a clip's patch, its settle and the packet Convert carries change together by test (C2,
   C5, C7: `tests/test_a_clip_converted.py` among them). Media's reach into Files' packet is the one pair
   `field_values.packet_held` / `packet_given` (with `Unreadable` and `NotAnswered`), contract row 77;
   `packet_held` answers the moov the copy carries from the same walk, and `camera_held` / `camera_given` the camera
   record `clip_convert.verified` compares, read back by the conversion's own Fields.
4. **No concept that could collapse.** Met: a clip is a photo row of another kind, not a second table or write path.
5. **No branch without an instance.** Met (1 row of an old format, a .mpeg never read, counted 2026-12-30 above: the
   instance of the old-format arm and of the `None` camera record `clip_convert.verified` is given for it; on disk,
   2026-12-07, before it, walking every root location on this machine: 0 .wmv, .mpg, .mpeg, .avi, .mod, .3gp, .asf, .mts or
   .mkv; 3,255 MOV, MP4 and M4V, .mp4 2,078, .mov 1,174, .m4v 3, the first box of every one ftyp): the old-format arm of
   Convert stays for its user action: a folder holding a .wmv, .mpg, .mpeg, .avi or .mod (`images.VIDEO_TYPES`) added
   to a library, then Convert. The read of such a file is refused (`field_values._own_row` raises `OldFormat`), which
   `convert._ready`'s `except OldFormat` answers by converting it carrying its name alone.
6. **Scenario tests, each file owned and mapped.** Met: C1 to C11 each have files in `tests/owners.py` (Media's test
   files, counted 2026-12-09: 21 scenario, 4 unit), `tests/test_the_test_map.py` green.
7. **No open data or wrong finding.** Met (`tools/add_findings.py --open`, 2026-12-09: 2 open, both low, neither
   Media's).
