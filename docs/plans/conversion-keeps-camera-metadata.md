# A converted clip keeps its camera: Convert and Make smaller carry the original's camera, lens and location boxes into the copy that replaces it
Status: planned 2026-12-23 by the main session (finding #5708); to be reviewed by the Media and Files owners; no unit decided yet
Live count (counted read-only 2026-12-23, the main session): the 3,334 clips of the seven libraries, every one walked by
`containers.read` (3,333 a moov clip, 1 not): moov/meta with an `mdta` handler (Apple's and Android's keys) in 1,627;
moov/udta children other than `meta`, `free` and `Xtra`: CNCV 1,163, CNTH 967, CNDM 967 (Canon), (c)day 729, SDLN/smrd/smta
109 (Samsung), (c)TIM/(c)TSC/(c)TSZ 102, (c)xyz 93 (a phone's location), auth 58, stvd 46, (c)fmt/(c)inf/FFMV/MVTG 42
(Fujifilm), vhdr 39, manu/modl/urat 26, (c)mak/(c)mod/(c)swr 3, type 2, chpl 1; a `uuid` in moov (Canon's CNTH) 40. What
would be carried: median 341 bytes, largest 1,048,531, 1,049 clips over 64 KB. In photo_index: 416 clips hold Android's
camera keys, 746 QuickTime Make/Model. Past conversions are not repaired (owner, 2026-12-23: "i don't care about past clips").
Domains: Media (the conversion, what is carried, the check); Files (the box layout it is read from: `containers`, and the
fields read back: `clip_fields`). No route, page or job changes: Integration is not asked.

## What was measured (2026-12-23, scratchpad census of four photo_index clips, ExifTool before and after)
Today's `clip_convert.arguments` keep the container's title (`-map_metadata 0`) and nothing else the camera wrote: a Pixel
clip loses `com.android.manufacturer`/`model`/`capture.fps` and its udta (c)xyz (ffmpeg writes a `loci` box no reader of
TagPup's reads, so its location is gone); an iPad clip its `com.apple.quicktime.make`/`model`/`creationdate`/`software` keys
and udta (c)mak/(c)mod/(c)swr; a Canon EOS 70D clip its whole CNTH (EXIF Make, Model, lens, both dates, serial). Its tags,
title, Date Taken and DocumentID come through, written by convert's own carry step (`services/convert._carrier`).
`-movflags +use_metadata_tags` is no fix: it renames Apple's keys (`com.apple.quicktime.make` becomes `make`), turns
(c)xyz into a keys `location`, moves the title out of the item list TagPup reads and writes, and adds
`major_brand`/`minor_version`/`compatible_brands` keys. ffmpeg cannot be told to keep boxes it does not know.

## Decisions
Decision for CK1: (not yet: the owner decides the unit after reading this plan)
Main session, 2026-12-23 (reversible): only the copy that REPLACES the original carries (Convert, Make smaller). A playable
copy (`clip_makings`) and a held clip's copy carry nothing: they are served to a browser, and a phone's location has no
business in a copy made to be shown.

| Mechanism | The ONE place it lives | Its owner | New or existing |
| What is carried, and where it goes | a new pure module `tagpup/files/clip_carry.py`: from the original's `containers.Video` and the copy's, the copy's new moov: the original's moov/meta (`mdta`) and every moov `uuid` that is not XMP appended to the copy's moov; every moov/udta child of the original but `meta` (the item list is ffmpeg's: the title), `XMP_` (convert's carry writes the XMP), `Xtra` (its Windows Tags are carried as tags by the carry step) and `free` appended to the copy's udta (made when it has none); the first video track's `meta` (a lens's keys, 5 live) into the copy's video track. No byte of a carried box is changed | Media (Files reviews: it reads `containers`) | new |
| Putting the moov first | `clip_carry`, replacing ffmpeg's `+faststart` for a replacing conversion only: ffmpeg writes the moov at the end (one pass, as it does before its own faststart), then the carry writes the new moov at the front and moves mdat after it IN the temp (from its end backwards, in bounded chunks, asking `stop` and the deadline between them), and adds the shift to every `stco`/`co64` entry; an `stco` entry that would pass 4 GiB makes that table a `co64` (3 live clips are over 4 GB). One rewrite of the file, as ffmpeg's faststart is today: no second temp, no extra room (`room_for` unchanged) | Media | new; ffmpeg's faststart kept for playable copies |
| ffmpeg's arguments | `clip_convert.arguments(..., carry=False)`: with `carry`, `+faststart` is left out and `-metadata location=` is added (the carried (c)xyz is the location; ffmpeg's `loci` copy of it would be a second one). `-map_metadata 0` (the title) is kept | Media | existing, one argument |
| The check that it was carried | `clip_convert.verified` (one more sentence): the copy's fields read by `clip_fields` (`QuickTime:Make`, `Model`, `AndroidMake`, `AndroidModel`, `LensModel`, `CreationDate`, the GPS, the CNTH's EXIF Make, Model, dates and lens) equal the original's, field for field; else the temp is refused and the original kept, as for any copy that fails its check. A field the original holds and `clip_fields` does not read is carried with its box, unchecked | Media (Files reviews: `clip_fields`) | existing check, extended |
| A conversion cut short in the carry | nothing new: the carry runs before `temp verified` (convert.STEPS), so a crash, a stop or a drain mid-shift leaves an unfinished temp the settle removes; the original is never touched before its copy is verified | Media | existing |
| An original whose boxes do not walk whole | refused, not converted without its camera: a moov/udta/meta that is `broken`, a `tail` before the moov, or two moov (`Video.headers_whole` and the walk) is `NOT_CARRIED`, "its camera details could not be read whole; nothing was converted" (1 of 3,334 is no moov clip; how many are broken is counted in CK1 before the branch is written: 0 closes the arm as not built) | Media | new sentence |
| A clip with no moov (AVI, WMV, MPG) | nothing to carry: its title comes as today (`-map_metadata 0`), and its moov is still put first by the carry (no boxes added) | Media | existing |

Steady-state writer: every Convert and Make smaller (`services/convert.py` -> `clip_convert.convert(..., carry=...)` ->
`clip_carry`); the row follows the copy as today (`rows followed`), so the camera column keeps its camera. A clip converted
later needs no command.
One-offs: none (owner, 2026-12-23: past clips are not repaired).

How it fails, and the owner's scenarios (the brief carries them): stopped or drained mid-shift (temp removed, original kept;
`test_a_held_clip_shown_and_played_in_review`'s stop tests); a share that stops answering mid-shift (the stall/deadline as for
ffmpeg; every look and write through `shares.bounded`); two conversions of one clip (the temp's claim, unchanged); a clip just
under 4 GiB whose shifted offsets pass it (co64); a Canon clip whose CNTH is 1 MB; Make smaller of a Pixel 4K HEVC clip (the
owner's case: AndroidMake/Model and the location read back from the copy and in its row's camera); an update while a
conversion runs (the drain stops it, unchanged).

Tests (scenario, Media): `tests/test_an_hevc_clip_played_from_its_copy.py` `MadeSmaller` (a Pixel-shaped clip with its keys
and (c)xyz, made smaller: camera and location read back, by TagPup and by ExifTool, the oracle); `tests/test_a_clip_converted.py`
(a Canon-shaped .MOV with CNTH and an Apple-keyed .MOV converted: every carried field read back; the moov first and the
clip plays: ffprobe and a decoded picture, as `verified` asks; an stco table near 4 GiB shifted past it becomes co64, built
on a synthetic moov, never a 4 GB file). Each fixture's box layout is captured from a real clip of the owner's (its
moov/udta/meta tree, sizes and order, no bytes of the picture) before the fix.

Cuts: CK1, one merge, one worker (Media), about 700 lines with its tests: `clip_carry.py` (new), `clip_convert.py`
(`arguments`, `_encoded`'s call, `verified`), `services/convert.py` (passes the original's layout), the two test files.
