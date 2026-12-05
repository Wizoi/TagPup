# A caption field for a photo

Status: planned 2026-12-03, hold lifted 2026-12-04 (the title pass, #3671, is done). Choices answered. Nothing built. Swept by the Files owner (write semantics) and the Integration owner
(page, save route, read side). No migration, no Data change, no new table.

## What the owner asked (2026-12-03)

"In the image edit section, a way to set the more lengthy Captions (aside from the title). This is not common, so a small
button to note a caption next to the title that exposes a multi-line caption box, minimized by default." This is the field
DECISIONS 2026-11-06 (THE TITLE AND THE CAPTION ARE TWO VALUES) waits for: the title is XMP:Title / IPTC:ObjectName, the caption
is the Description fields (XMP:Description, IPTC:Caption-Abstract, EXIF:ImageDescription, EXIF:XPComment,
`fields.caption_fields`), "written by no page until a caption field exists".

## Live shape (counted 2026-12-03, read-only)

photo_index: 8,752 photos hold a Description; 8,367 hold an own Title and a different Description (what the box would
show); 26 equal the title; 359 hold a Description and no Title (the page shows it as the title); 8,375 hold the Description in
IPTC only; longest 616 characters, none over 2,000; 5 with a line break. kr-track 52 (51 equal the title), mu_dance 585 (all
equal the title), renton_parkrun 0. No photo holds a third text in EXIF ImageDescription or XPComment. A Description is
already searched by words (`photos.captions`, the word index); sort by caption reads the title.

## Design

- **One rule for what the caption is**: `fields.caption_of(meta)`, beside `title_of`: the first of `DESCRIPTION_COPIES` when the
  photo holds an own title, else "" (that Description IS the title shown). The page record carries `caption` (built in the one
  place, `services/photos.page_record`); the save's `base` compares with the same rule.
- **Page**: a small pencil toggle beside the Title / Caption label (`edit-toggles.js` pattern, `aria-expanded`) opening a
  multi-line box; closed by default; it opens itself when the shown photo holds a caption (otherwise 8,367 captions are
  invisible) and refuses to close while text waits. Enter inserts a newline; Ctrl+S and Save write it. `data-writes="caption"`;
  a clip's box is inert ("Not edited here: caption."); `CACHE_VERSION` 8. The 2,000-byte rule is the existing `validation`
  kind "caption" (IPTC Caption-Abstract's limit), its message shown.
- **Save**: `POST /api/photos/write` op `set` gains optional `caption` (absent = leave the caption alone, today's behaviour) and
  `base.caption` (compared only when the set carries a caption, as `date_taken` is). `save_photo(caption=None)` writes
  `caption_fields` AFTER `_caption_moved` (else the title's promotion clears the new caption), returns `base.caption`; a clip is
  refused before it is planned; the reply and `_told` set `record["caption"]`. One journaled change `save photo`, undo with no
  new code. A cleared caption writes the IPTC copy too (else `_read_copy` falls back to it and the caption returns: 8,375
  live rows hold it in IPTC only). XMP-only when the value is not empty, as every keyword/title save (`XMP_ONLY`). So the owner's answer (iii) "a page save writes XMP and IPTC" is met as: IPTC is in the plan, a patch leaves it as it was while XMP holds a value (DECISIONS 2026-11-03). A caption needs a title (the same save may give one): refused otherwise (#3732, `CAPTION_NEEDS_TITLE`); the page shows that sentence and disables the caption box's save while the title is empty (cut 3). Nor is the title of a photo holding its own title and a caption cleared while the caption stays (`TITLE_UNDER_CAPTION`, 400, nothing planned): its Description would be the title shown and the next save would clear it; clearing both in one save is taken, and so is a save that changes nothing of a photo showing its Description as its title. The page refuses both before sending, in the server's words (the panel, a card; save_replies.json holds the route's two refusals); the phone's title box meets the server's (cut 4).
- **Words**: `rename.js` and `edits.js` say "caption" but mean the title (`names.caption_for_name = title_of`): reworded in the
  same branch. `photo.captions = [newTitle]` (edits.js, grid.js) is dropped for `photo.caption`.
- Not in this feature: the library cards, the MCP. The phone page IS (owner, 2026-12-04): cut 4.

## Cuts (each one concern, about 600 lines or fewer)

1. Read side: `fields.caption_of`, `page_record["caption"]`, `PHOTO_WRITES` + "caption" (index.html `data-writes`, harness
   `PHOTO_WRITES`, `stale.js FIELD_WORDS`: one commit, `tests/test_a_clip_tagged_through_the_journal.py` guard), CACHE_VERSION 8.
2. The save (Files): route keys, `save_photo(caption)`, `base.caption`, clips refused, IPTC copy on clear, spec bullet,
   DECISIONS row, `save_replies.json` entry made by the real route, I15 scenarios including undo and a stale base refused.
3. The page: toggle and textarea, `hasUnsavedEdits`/`takeTyped`/`writeDetailEdits`/Escape/`showPhoto`, `baseSent`'s caption arm,
   one frontend scenario file mapped in `tests/owners.py`.

## Findings the design must close (record as rows when built)

`wrong`: a caption save without `base.caption` overwrites a caption another program changed; caption fields applied before
`_caption_moved` are cleared on a caption-only photo. `low`: the "caption" validation kind (2,000 bytes) is applied to the title
whose IPTC cut is 64; a caption equal to the title is cleared by the duplicate sweep if it runs again (26 / 51 / 0 / 585);
a caption with a line break and `$`/`@` on an ExifTool-written file (TIFF/PNG) errors after the plan is committed.

## The owner's choices (answered 2026-12-04, DECISIONS 2026-12-04)

(i) Promote the shown text to the Title and write the new caption in one change. (ii) The box opens itself when the photo holds a caption. (iii) A page save writes XMP and IPTC; the EXIF copies follow only where the block already holds them. (iv) A cleared caption clears every copy. (v) **The phone page gets the caption box too** (against the recommendation): a fourth cut, planned with the phone viewer's owner before a worker is briefed; the hold is lifted.
