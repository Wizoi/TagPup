# A caption field for a photo
Status: BUILT 2026-12-04: cut 1 (76ca5a3c), cut 2 (b85e16f5), cut 3 (2a39d97d), cut 4 the phone's box (e25baa5a); the title pass before it merged as 543b3d53

As first written: planned 2026-12-03, hold lifted 2026-12-04 (the title pass, #3671, is done). Choices answered. Nothing built. Swept by the Files owner (write semantics) and the Integration owner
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
IPTC only; longest 616 characters, none over 2,000; 5 with a line break. ridge-track 52 (51 equal the title), dance_school 585 (all
equal the title), harbour_parkrun 0. No photo holds a third text in EXIF ImageDescription or XPComment. A Description is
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


## Cut 4: the phone's caption box (planned 2026-12-04 with the Views owner; the owner chose it, DECISIONS 2026-12-04)

Live (read-only, 2026-12-04): the phone opens the box on 9,030 captioned photos (photo_index 8,393, ridge-track 51, dance_school 585,
youth-orchestra 1); 663 hold a caption equal to the title; 5 hold a line break, 1 a CRLF; longest 616 characters; no clip holds one.

- **The control**: a "Caption" toggle (`aria-expanded`) on the Title label's line opens `<textarea id="edit-caption">` directly under
  Title, above Date Taken (3 rows, growing to about 8, then scrolling inside; Enter is a new line, never a save). Closed by default;
  it opens itself when `record.caption` is not empty or a kept draft holds one; the toggle will not close it over typed, unsaved text
  (`wirePencil`'s waits). Hidden when `record.writes` lacks `"caption"` (a clip: the server's list, no branch of the phone's). The one
  Save writes it.
- **One place for each rule**: `sameCaption` (CRLF folded), `captionWithoutTitle` and the two sentences move out of
  `web/tagpup/caption-box.js` into `web/common/photo-write.js` (Files', both pages' write module, already owns `base.caption`);
  `caption-box.js`, `edits.js`, `grid.js` and the F16 test import them from there, no re-export left behind. The phone never imports
  caption-box.js (it pulls the PC's elements.js and state.js). `showGroup`/`wirePencil` stay in `edit-toggles.js`; its PC-only
  `wireEditToggles` (and its elements.js import) moves to the PC's wiring so the phone can import the toggle.
- **Sent**: `fields.caption` only when `!sameCaption(box, record.caption)`, trimmed as the PC sends it; `base.caption` from `baseSent`
  (no new write code). A caption typed on a photo showing its Description as its title is promoted by the server (choice (i)).
- **Decided (main session, where the Views and Integration owners might differ)**: (1) the phone checks NOTHING before sending, as
  for its title today: it sends and shows the server's 400 sentence ("Not saved: ..."), so the phone holds no rule copy beyond
  `sameCaption`; no before-send note or disabled Save (parity is not worth about 40 lines). (2) The shared rules go into
  `photo-write.js`, not a new `caption.js` module (one concept fewer). (3) `interactive-widget=resizes-content` in mobile.html's
  viewport meta (it changes every phone screen) is decided only after a look on the owner's phone in a sandbox server shows the box
  covered by the keyboard; the box sits under Title, not at the foot, to avoid it. (4) The cut also fixes #3754 (below): a field that
  no longer holds what was sent is left as typed after a Save.
- **Fails how**: stale base 409 (read again, sent once more by `postOrSendAgain`; refused again, the sheet's sentence shows and
  `readRecord(true)` keeps the typed caption, the box open); a share not answering or no connection ("Not saved: ..." with the text
  kept; Back keeps it as a draft); rapid taps (`edit.saving` makes Save one send; a double tap on the toggle cannot close it over
  text); text typed while a Save is out (kept); text waiting when the sheet closes (`edit-caption` joins `TYPED`: `editDirty`,
  `keepDraft`/`putDraftBack` which reopens the box, `beforeunload`, Close's confirm "Close without saving the title, caption and
  date?"); a CRLF caption (the textarea gives LF; `sameCaption` says no edit, nothing sent, Close does not ask); #3753 closes
  (emptying both saves; emptying the title alone shows the server's sentence, now doable on the phone).
- **Tests**: one scenario file `tests/frontend/scenario-writing-a-caption-on-the-phone.test.mjs` on phone-page.mjs and the harness,
  mapped in tests/owners.py to a new Views scenario V36; refusals taken from `SAVE_REPLIES` (the real route's). First fix #3752 (the
  harness `saved()` invents `caption: ""`: leave caption undefined when neither the save nor `own.base` names it), or the "a title
  save does not wipe the caption" case proves nothing.
- **Size**: about 330-400 lines. Reviewed by the Views owner (the phone, edit-toggles.js, the scenario), the Files owner (the move of
  the rules into photo-write.js and the F16 import), the Integration owner (the contract and scenario-list diff only).
