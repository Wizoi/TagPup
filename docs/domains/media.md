# Media (clips): the state of the domain

The domain's charter is `.claude/agents/tagpup-owner-media.md`: its Scope, the contract the other domains rely on, its
invariants and guards, and its scenarios C1 to C9 (C for clips: M2 to M7 are the video milestones' labels). It was
carved out of Files and sync, with two scenarios of Views, on 2026-11-13 (#2926, DECISIONS 2026-11-13): no product code
moved. This page states each of the seven conditions of health (docs/OWNERS.md) with its evidence and date. A
condition not met is the domain's queue.

## What the domain holds (counted 2026-11-13, read-only, `db.readonly_uri`)

| Library | Photos | Clips | .mp4 | .mov | .m4v | Of an old format (.wmv, .mpg, .avi) | Clips never read |
|---|---|---|---|---|---|---|---|
| photo_index | 59,319 | 2,910 | 1,733 | 1,174 | 3 | 0 | 0 |
| kr-track | 2,181 | 5 | 5 | 0 | 0 | 0 | 0 |
| renton_parkrun | 1,309 | 0 | 0 | 0 | 0 | 0 | 0 |
| another library file in `data/` | 2,065 | 5 | 5 | 0 | 0 | 0 | 0 |

A clip is a row of `photos` with `kind = 'video'`; its row, journal and write door are a photo's. No clip of an old
format is left in any library (Convert has run). Counted 2026-11-13, read-only: photo_index 62,229 photos, 2,910 of
them clips (.mp4 1,733, .mov 1,174, .m4v 3; none of an old format, none never read; schema 39), kr-track 5 clips,
renton_parkrun 0; 2,823 of photo_index's 2,910 clips hold a non-empty XMP field in their row (a lower bound), none
elsewhere. How many a browser cannot play is not counted: `clip_plan` asks ffprobe of the file, and the shares do not
answer for a count.

## What the domain answers

| Rule | Where | Scenario |
|---|---|---|
| A clip's frames and its streams' codecs are read only through ffmpeg in `files/video_frames` (never raising into the caller, no child left running) | `tagpup/files/video_frames.py` | C1, `tests/test_frames_of_a_video.py` |
| A clip's tags, title and Date Taken are patched in place into its XMP (`clip_patch` says where; `in_place.patch_clip` writes; Files uses `clip_patch` twice besides: `field_values.clip_date_refused` asks `clip_patch.holds_date`, and `in_place.headers_held` reads `clip_patch.header_dates`), never by ExifTool's rewrite; one the patch cannot place is refused before anything is written | `tagpup/files/clip_patch.py`, Files' `in_place.py` | C2, C5, C6 |
| A video is played by `/api/video-file`, named by its id or -- a clip of a folder no library holds -- its path (`services.photos.video_at`, the one rule of which clip a path names and whether it is served; DECISIONS 2026-12-04): a range at a time, at most `VIDEO_SPAN` (4 MiB), 206 / 416 / 404 / 503 / 409 as the route's docstring says, to this PC only; a stream that cannot go on ends short; a share not answering is one bounded look (`services.photos.video_bytes`) | Files' `services/photos.py`, `files/shares.read_span` | C8 (`tests/test_playing_a_video.py`) |
| A clip the browser does not play (an error, or its sound with no picture: `videoWidth` 0 once its first data is loaded) is asked of `/api/clip/convert-plan`, and the photo panel says the server's sentence while that clip is still the one shown (`web/tagpup/media.js`); the plan is `files/convertible.plan_for` of the codecs one bounded ffprobe run finds (`services.photos.clip_plan`, `video_frames.streams`): NOTHING or REENCODE, an older format always REENCODE; it writes nothing (DECISIONS 2026-11-09) | `tagpup/files/convertible.py`, `web/tagpup/media.js` | C8 (`tests/test_what_a_clip_needs_to_play.py`, `tests/frontend/video-viewer.test.mjs`) |
| A clip's picture in the grid is its poster, the middle frame ffmpeg takes (`files/video_frames.poster`), kept as a photo's thumbnail is; ffmpeg is a prerequisite checked at start (DECISIONS 2026-11-06) | Files' `files/thumbs.py` (`poster`), Views' `services/thumbnails.py` | C9 (`tests/test_a_clip_shows_its_poster.py`) |
| Convert and Make smaller: one journaled change never undone, the copy on its disk before it is recorded, the original deleted for good last; the original's XMP packet put whole into the copy before it is verified (`field_values.packet_held` and `packet_given`, the pair; no read-back), what it carries written over it (a clip's Date Taken into its XMP dates and its QuickTime headers in one patch, as a save writes it: DECISIONS 2026-11-13), every other property kept (owner 2026-11-13, #2938); a clip holding XMP no patch reads (two XMP boxes) refused before ffmpeg runs, an old format holding none to carry; a clip named by its id or -- a clip of a folder no library holds -- its path (`/api/clip/convert`, DECISIONS 2026-12-04): its change the open library's, its file recorded with no photo and settled by its path, a row the index makes meanwhile followed to the MP4 (`_followed`), one conversion of a file at a time in the process (`paths.key`), refused while its folder waits or runs in the library's index queue | `tagpup/services/convert.py`, `tagpup/files/clip_convert.py`, `web/tagpup/clip-convert.js` | C7 (`tests/test_a_clip_converted.py`, `tests/frontend/clip-convert.test.mjs`) |

- **A clip's identity** (DECISIONS 2026-11-28, A CLIP CARRIES AN IDENTITY, amending 2026-11-02 item 7): the index's
  bake gives a clip it recorded this run whose row records no DocumentID an `xmp.did:` one (`identity.to_give`, its guard
  `field_values.clip_whole`: the boxes a patch understands), patched into its XMP under the index's internal change; an
  old clip of the folder it did not record is written nothing (DECISIONS 2026-11-28, clips minted by the index: only
  those it recorded), the existing ones the one-off K1's (docs/plans/clip-identity.md). With a DocumentID, counted
  2026-11-28 read-only: 70 of photo_index's 2,921 clips, 0 of kr-track's 5 and of mu_dance's 4. A clip moved and
  renamed outside TagPup is then paired by it as a photo is; Convert and Make smaller carry it into the copy
  (`tests/test_a_new_clip_is_given_an_identity.py`).
- **A clip's Date Taken** (DECISIONS 2026-11-08, A5 (D) REVISED) is written into its exif:DateTimeOriginal, and
  into its xmp:CreateDate only where it holds one (`fields.held_dates`, decided when the write is planned: 41
  photo_index clips held one, counted 2026-11-08). The same save sets the creation time of every QuickTime header (the
  movie's, each track's, each media's; `fields.CLIP_HEADER_DATES`) in the one patch, each at its box's width (version 0
  or 1) and as the local date's digits (a header TagPup wrote is local-as-UTC; a camera's stays UTC, DECISIONS
  2026-11-02 item 8): a box holding the date already is skipped, a clip whose XMP holds the date and whose headers hold
  zeros has them written (#3002), and a header is never written without its XMP date beside it (`field_values.clip_refused`).
  A date before 1904, after early 2040, or not to the second is refused before anything is written
  (`field_values.clip_date_refused`); the page's minute-only value is given its seconds (`fields.date_taken_value`).
  Reads of the three header fields are TagPup's own walk (`in_place.headers_held`), per box, since ExifTool answers one
  value per kind. The index dates a clip by its XMP dates first (`dates.CLIP_XMP_DATE_FIELDS`), then its QuickTime ones
  (the reader prefers XMP). Convert's carry writes the QuickTime headers with the XMP date, as a save does (DECISIONS 2026-11-13). The rows dated before that rule (photo_index 80
  of its 2,179 clips then, none by its year; kr-track and renton_parkrun none) were dated again from their own raw_metadata
  by a one-off, applied on photo_index as the journal's "rederive clip dates" (undone from History as any change of
  rows: `journal.RETIRED`) and deleted once no clip was apart (#2734). The one-off `scripts/date_clip_headers.py` wrote
  each clip's own Date Taken into its headers through this same save (photo_index, 2026-11-14, after the backup
  `data/backups/photo_index.before-date-clip-headers-20261114_083139.db`: change 8891 wrote 1 clip, change 8892 wrote
  777, 0 failed: 778 in all, 680 whose headers were zero or absent and 98 from the owner's reviewed list; the 11 clips
  about 9 hours off were left out and keep their camera's header, true UTC; a second dry run said 0 left); it was
  deleted with `tagpup/services/clip_headers.py`, and the change is undone from History as a save is (`journal.RETIRED`;
  undoing 8892 opens every clip once on the share). C5: `tests/test_a_clip_dated_through_the_journal.py`.
- **A clip whose file holds no date** (its QuickTime dates zeros, no XMP date) is dated by the whole date in its file
  name at midnight (`dates.name_date`: `YYYY-MM-DD`, `YYYY_MM_DD`, `YYYY.MM.DD`, `YYYYMMDD`), never by its folder's
  name (DECISIONS 2026-11-13). Its year is the year of its Date Taken alone (`dates.photo_year`): a clip with no Date
  Taken has no year, neither its folder's nor a year alone in its name, so the owner finds it among the undated to date
  it by hand (DECISIONS 2026-11-13, #2941); a photo keeps its year from its file or folder names. The one-off
  `scripts/date_undated_clips.py` wrote the name's date into each such clip's XMP and dated the rows again (photo_index
  change 8261, 2026-11-13: wrote 669 clips; a second dry run said 0 to date, 0 to clear; 11 clips were left undated,
  680 in all; the split between clips appended and clips patched in place cannot be recounted, the journal erasing a
  done patch record); it was deleted, and the change is undone from History as a save is. C5: `tests/test_a_clip_dated_by_its_name.py`.

## The seven conditions (first stated 2026-11-13, at the carve)

1. **No reach-ins.** Met for what the carve moved: Media calls Files' write door (the Integration charter's contract
   row 1) and adds none; its clip modules are reached by Files' index (row 73, `video_frames.frames`), the viewer
   (row 69) and the thumbnails (row 74, the poster), each a row with its guard. The clip parts of Files' modules
   (the charter's "Not yours" line) stay Files' code, reviewed by both owners: a shared review, not a second owner.
2. **No rule written twice.** Met: whether a browser plays a clip is `convertible`'s alone; where a patch goes,
   `clip_patch`'s; ffmpeg runs in `video_frames` (reads) and `clip_convert` (the one write).
3. **No hidden coupling.** Met (2026-11-13): a clip's patch, its settle and the packet Convert carries change together
   by test (C2, C5, C7: `tests/test_a_clip_converted.py` among them). Media's reach into Files' packet is the one pair
   `field_values.packet_held` / `packet_given` (with `PACKET_UNREAD` and `NotAnswered`), contract row 77.
4. **No concept that could collapse.** Met: a clip is a photo row of another kind, not a second table or write path.
5. **No branch without an instance.** Met (2026-11-13): the old-format arm of Convert has 0 rows left in every library
   (counted above) and stays for its user action: adding a folder that holds a .wmv, .mpg or .avi (`images.VIDEO_TYPES`
   indexes them), which the arm then converts.
6. **Scenario tests, each file owned and mapped.** Met: C1 to C9 each have files in `tests/owners.py` (Media's test
   files, counted 2026-11-13: 18 scenario, 3 unit), `tests/test_the_test_map.py` green.
7. **No open data or wrong finding.** Met (`tools/add_findings.py --open`, 2026-11-13: 4 open, all low).

## History

- 2026-11-13: the domain carved out of Files (F12 to F17 and F19 became C1 to C7) and Views (V15 and V16 became C8 and
  C9); the clip patch tests moved from F1 to C2; the clip Date Taken section moved here from docs/domains/files.md and
  the play, plan and poster rows from docs/domains/views.md (#2926).
