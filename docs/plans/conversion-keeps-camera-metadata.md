# A converted clip keeps its camera: Convert and Make smaller carry the original's camera, lens and location boxes into the copy that replaces it
Status: built 2026-12-23, CK1 merged 5010d4256 (#5708 fixed). Planned 2026-12-23 by the main session (finding #5708); reviewed by the Media and Files owners 2026-12-23 (4 wrong
and 6 low, all folded in here); CK1 decided 2026-12-23
Live count (counted read-only 2026-12-23, the main session): the 3,334 clips of the seven libraries, every one walked by
`containers.read` (3,333 a moov clip, 1 not): moov/meta with an `mdta` handler (Apple's and Android's keys) in 1,627;
moov/udta children other than `meta`, `free` and `Xtra`: CNCV 1,163, CNTH 967, CNDM 967 (Canon), (c)day 729, SDLN/smrd/smta
109 (Samsung), (c)TIM/(c)TSC/(c)TSZ 102, (c)xyz 93 (a phone's location), auth 58, stvd 46, (c)fmt/(c)inf/FFMV/MVTG 42
(Fujifilm), vhdr 39, manu/modl/urat 26, (c)mak/(c)mod/(c)swr 3, type 2, chpl 1; a `uuid` in moov (Canon's CNTH) 40. What
would be carried: median 341 bytes, largest 1,048,531, 1,049 clips over 64 KB. In photo_index: 416 clips hold Android's
camera keys, 746 QuickTime Make/Model. Past conversions are not repaired (owner, 2026-12-23: "i don't care about past clips").
Domains: Media (the conversion, what is carried, the rewrite of the temp); Files (the layout it is read from, `containers`;
the fields read back, a `field_values` read). No route, page or job changes: Integration is not asked.

## What was measured (2026-12-23, scratchpad census of four photo_index clips, ExifTool before and after)
Today's `clip_convert.arguments` keep the container's title (`-map_metadata 0`) and nothing else the camera wrote: a Pixel
clip loses `com.android.manufacturer`/`model`/`capture.fps` and its udta (c)xyz (ffmpeg writes a `loci` box no reader of
TagPup's reads, so its location is gone); an iPad clip its `com.apple.quicktime.make`/`model`/`creationdate`/`software` keys
and udta (c)mak/(c)mod/(c)swr; a Canon EOS 70D clip its whole CNTH (EXIF Make, Model, lens, both dates, serial). Its tags,
title, Date Taken and DocumentID come through, written by convert's own carry step (`services/convert._carrier`).
`-movflags +use_metadata_tags` is no fix: it renames Apple's keys (`com.apple.quicktime.make` becomes `make`), turns
(c)xyz into a keys `location`, moves the title out of the item list TagPup reads and writes, and adds
`major_brand`/`minor_version`/`compatible_brands` keys. ffmpeg cannot be told to keep boxes it does not know.
No census box type holds an absolute file offset (CNTH and MVTG are self-contained TIFFs; chpl, SDLN, (c)TIM and the keys
are text), and ffmpeg's plain MP4 writes no sidx, saio or trun: only `stco`/`co64` move (Media owner, 2026-12-23).

## Decisions
Decision for CK1: owner, 2026-12-23: "Yes" (asked: build it, one unit)
Main session, 2026-12-23 (reversible): only the copy that REPLACES the original carries (Convert, Make smaller). A playable
copy (`clip_makings`) carries nothing: it is derived, nothing reads its fields, and it is remade from the original. (This
keeps no location from anyone: a playable original, and the copy this plan makes, are streamed byte for byte to a viewer
and a share link, its location boxes included. Whether a share link should stream them is Integration's question, not
decided here.)
Main session, 2026-12-23: ffmpeg's `-moov_size` (room reserved after the moov, grown into as clip_patch grows a box into its
free run, no mdat moved) is not used: its size must be given before the encode, a long clip's sample tables are not known
then, and a reserve too short fails the mux.

| Mechanism | The ONE place it lives | Its owner | New or existing |
| What is carried, and where it goes | a new PURE module `tagpup/files/clip_carry.py`: given the original's `containers.Video` and moov bytes and the copy's, it answers the copy's new moov bytes, the shift, and the `(offset, bytes)` rewrites of every `stco`/`co64` of every track; it opens no file. Carried: the original's moov/meta (`mdta`) and every moov `uuid` that is not `containers.XMP_UUID`, placed among the copy's moov children in the original's relative order (meta before or after udta as the original had it: `clip_fields._tag` answers the last copy in file order, and a clip holding both udta (c)xyz and keys ISO6709 must read back as its original does); every moov/udta child of the original but an item list's meta (`containers.ITEM_LISTS`: ffmpeg's, the title), `containers.TITLE_ITEM` (a second title would make `Video.title_item` None), an XMP box (`Box.is_xmp`), `containers.XTRA` (its Windows Tags are carried as tags by the carry step) and `containers.FREE_TYPES`, appended to the copy's udta (made when it has none); the first video track's `meta` (a lens's keys, 5 live) into the copy's video track, the trak and every parent re-serialized with its size recomputed. No byte of a carried box is changed. The tables: found through `containers.boxes_in` (trak/mdia/minf/stbl; CONTAINERS is not deepened), an `stco` whose shifted entry would pass 4 GiB made a `co64`, the shift recomputed for the grown moov until it holds (3 live clips are over 4 GB) | Media (Files reviews: it reads `containers`) | new |
| Writing the temp | `clip_convert`, which already owns the temp's writes (ffmpeg, `_flushed`, `removed`) and is named in its module doc as the temp's writers (ffmpeg, the carry's rewrite, then `field_values.packet_given`): ffmpeg writes the moov at the end (no `+faststart`), then `clip_convert` writes `clip_carry`'s moov at the front and moves mdat after it in the temp, from its end backwards in bounded chunks, each under `shares.bounded`, asking `stop` and the deadline between chunks, and on a problem returns it with the temp removed as `_watched` does. One rewrite, as ffmpeg's own faststart is today: no second temp, no extra room (`room_for` unchanged). It runs inside `clip_convert.convert`, on the temp as ffmpeg left it (ftyp, mdat, moov), BEFORE `services/convert._packet_carried`, whose XMP uuid is then appended after the moved mdat as today | Media | new step, existing owner |
| The seam | `clip_convert.convert(..., carry=None)`: the original's `Video` (and its moov bytes) from `services/convert.py`; None from `clip_makings.py` (ffmpeg's `+faststart`, as today). `arguments(..., carry)`: with it, no `+faststart`, `-metadata location=` (the carried (c)xyz is the location; ffmpeg's `loci` would be a second) and `-map_chapters -1` (the carried `chpl` is the chapters); `-map_metadata 0` (the title) kept | Media | existing, one argument |
| The camera fields compared | a `field_values` pair beside `packet_held`/`packet_given`: one record of a path's camera fields (`QuickTime:Make`, `Model`, `AndroidMake`, `AndroidModel`, `LensModel`, `CreationDate`, `Composite:GPSLatitude`/`GPSLongitude`, `clip_fields.CAMERA_EXIF`), read of the original in `_ready`'s existing read (a `CAMERA_READ` tuple, never added to `CARRY_READ`, which `write_fields` plans) and of the temp through `Fields.whole(..., kinds={temp: "video"})` (the temp's name is no clip's: `fields.read_one` refuses it). A small Files change in CK1, reviewed by Files | Files (Media asks) | existing reader, one pair |
| The check that it was carried | `clip_convert.verified`, one more sentence: the temp's camera record equals the original's, field for field; else the temp is refused and the original kept, as for any copy that fails its check. A field the original holds and no reader reads is carried with its box, unchecked | Media | existing check, extended |
| An original whose boxes do not walk whole | carried only when `clip_patch.understood(original)` and no carried box is itself `broken` (a trak/meta's own children: `headers_whole` does not look inside it); else `NOT_CARRIED`, "its camera details could not be read whole; nothing was converted" (1 of 3,334 is no moov clip; how many are refused is counted in CK1 before the arm is written: 0 closes it as not built) | Media | new sentence, existing rule |
| A conversion cut short in the carry | nothing new: the carry runs before `temp verified` (convert.STEPS) with `made` unset, so a crash, a stop or a drain mid-shift leaves a temp `_stale_temp_removed` takes, and a second click is refused `UNDER_WAY`/`TEMP_TAKEN` meanwhile; the original is never touched before its copy is verified | Media | existing |
| A clip with no moov (AVI, WMV, MPG) | nothing to carry: its title comes as today (`-map_metadata 0`), and its moov is still put first by the rewrite (no boxes added) | Media | existing |

Counted in CK1 before its branch is written, each `live: 0` closing its arm as not built: a moov/meta
`com.apple.quicktime.title` (TagPup reads only (c)nam: one carried would keep a stale title after a title save); an original
refused by the walk rule.

Steady-state writer: every Convert and Make smaller (`services/convert.py` -> `clip_convert.convert(..., carry=video)` ->
`clip_carry` and the rewrite); the row follows the copy as today (`rows followed`), so the camera column keeps its camera. A
clip converted later needs no command.
One-offs: none (owner, 2026-12-23: past clips are not repaired).

How it fails, and the owner's scenarios (the brief carries them): stopped or drained mid-shift (temp removed, original kept;
`test_a_held_clip_shown_and_played_in_review`'s stop tests); a share that stops answering mid-shift (bounded chunks, the
deadline); two conversions of one clip (the temp's claim, unchanged); a clip just under 4 GiB whose shifted offsets pass it
(co64); a Canon clip whose CNTH is 1 MB; a phone clip holding its location in udta and in keys; Make smaller of a Pixel 4K
HEVC clip (the owner's case: AndroidMake/Model and the location read back from the copy and in its row's camera); an update
while a conversion runs (the drain stops it, unchanged).

Tests (scenario, Media, all in `tests/test_a_clip_converted.py`): a Pixel-shaped HEVC clip with its keys and (c)xyz made
smaller, a Canon-shaped .MOV with CNTH and an Apple-keyed .MOV converted: every camera field read back by TagPup and by
ExifTool (the oracle), the moov first and the clip playing (ffprobe and a decoded picture, as `verified` asks), the tags,
title and XMP still carried; a stop mid-shift leaves no temp; an stco table near 4 GiB shifted past it becomes co64 (on a
synthetic moov, never a 4 GB file, in `clip_carry`'s own cases). Each fixture's box layout is captured from a real clip of
the owner's (its moov/udta/meta tree, sizes and order, no bytes of the picture) before the fix.

Cuts: CK1, one merge, one worker (Media, Files reviewing the `field_values` pair), about 800 lines with its tests:
`clip_carry.py` (new), `clip_convert.py` (`arguments`, `convert`'s rewrite step, `verified`, its module doc),
`field_values.py` (the camera pair), `services/convert.py` (`_ready`'s read, passes the original's layout), the test file.
