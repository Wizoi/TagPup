# Plan: TagPup owns its JPEG metadata reads and writes
Status: BUILT, superseded by plans/own-metadata-library.md (stage X complete 2026-12-07): M1-M4 and 4d (efe92d1f), M5 as J3 (20f42ba1 ...), M7 the clip patcher (d24e3f1d, 32d69cd3, b180a9bb); M6 dropped

As first written: planned 2026-11-03 (owner direction and Fable planner). Numbers below marked "relayed" come from older DECISIONS or
findings rows and were not counted for this plan; the M1 census recounts them.

## Why

Photos meet few outside programs: SmugMug, Windows Live Photo Gallery (WLPG) and a few online services. If those stay
happy, TagPup can do the small set of reads and writes ExifTool does for it, while keeping the camera and other fields
ExifTool keeps. Owning the writer removes the ExifTool rewrite (a whole-file copy on the share), its %TEMP% header copy
(#2399), its dropped-field warnings and its scratch file, and lets a rewrite lay a reserve so later edits patch in place.

## Scope (owner 2026-11-03: staged cut)

- **Own writer: JPEG.** Edit only the EXIF APP1, Photoshop APP13 (IPTC) and XMP APP1 segments; copy every other byte.
- **Stays on ExifTool:** every non-JPEG write (TIFF 17 rows, PNG 2 rows, counted 2026-11-03; HEIC 0), the indexer's whole read
  into `raw_metadata` (Composite GPS and LensID exist only there), bakes (namespace config), `-validate`, and a shadow
  comparison while the bar below is met.
- **Unchanged:** `file_changes.write_fields` is the one journaled writer; `field_values.write` the one entry; the patch
  record (`in_place.record` / `held` / `put_back`, `file_journal.save_patch`) and the picture check (`_landed`).

## The fields (today's, `core/fields.py`)

Keywords: XMP:Subject, IPTC:Keywords, EXIF:XPKeywords (UCS-2), XMP:HierarchicalSubject. Captions: XMP:Description,
IPTC:Caption-Abstract, EXIF:ImageDescription, EXIF:XPComment. Dates: EXIF/XMP DateTimeOriginal, EXIF CreateDate,
SubSecTime*, XMP CreateDate on a shift. Orientation (XMP tiff:Orientation follows). Identity: XMP-xmpMM DocumentID,
PreservedFileName. Bake: XMP-tagpup fields and MWG RegionInfo (stay on ExifTool).

## Preservation spec (JPEG)

- Byte for byte: every other segment (JFIF, ICC, MPF, Adobe, DQT/DHT/SOF, COM, unknown APPn) in order, and everything from
  the first SOS to the end (picture, MPF second images, Motion Photo video, trailers).
- EXIF: edit IFD0 and ExifIFD entries only; never move MakerNotes, IFD1 and its thumbnail, the GPS or Interop IFDs, or an
  unknown tag. New value data goes in the slack or segment end; the segment grows only when it has no MakerNote or the census shows its offsets are not affected (M3 decides, from the census classes in docs/domains/files.md).
  A structure that cannot be followed is "not mine" and goes to ExifTool.
- XMP: an XML-preserving textual edit of the properties TagPup owns; other namespaces kept as bytes; UTF-8, keep the
  `<?xpacket>` wrapper and its padding and the first `rdf:about`. A text property in attribute form is read and edited where it
  stands (2026-11-05); a packet where a target property occurs twice (or a Bag/Alt in attribute form), or is not
  well-formed, is refused to ExifTool or with a plain sentence. Extended XMP: main packet edited,
  extension untouched (111 of 3,000 in photo_index, 80 of 2,065 in ridge-track, counted 2026-11-03).
- IPTC: rewrite only 8BIM 0x0404 (2:25, 2:120, 2:05, 1:90 charset); the 8BIM 0x0425 IPTCDigest is left alone (owner 2026-11-03, DECISIONS);
  keep every other 8BIM resource; pad with the dummy resource (`PAD_RESOURCE` 0x0DAC).
- Nothing foreign is dropped; TagPup adds, never removes.
- Dates: EXIF as 19-char local wall clock, no zone invented; XMP ISO 8601 keeping an existing offset; OffsetTime* untouched.
- IPTC charset: no marker means cp1252; write cp1252 when every value fits and the file had no marker, else 1:90 UTF-8.

## Verification bar (before any live file is touched)

1. Copies of 3,000 random JPEGs per library, in a sandbox home (`own_home_environment`), never the originals.
2. For each operation (add/remove keyword, caption, date, shift, rotate, mint id, preserved name), own write against
   ExifTool's on a copy: picture bytes equal; every non-target segment equal; EXIF entries other than targets equal with
   MakerNotes offset unchanged; ExifTool `-G -n -struct` read of both equal on the field set plus MakerNotes, ICC, MPF;
   `-validate` adds no warning; Pillow decodes; Windows property system agrees.
3. (Dropped by the owner, 2026-11-16: no round trip through outside programs; the gate is the check tool's run.)
4. Fuzz: truncation, flipped segment headers, two XMP, two EXIF, zero slack, IPTC without charset, UTF-16 packet, full
   64 KB XMP: refuse or clean, never bytes.
5. Idempotence: write, read, write: no changed range.
6. Shadow first, then on: the check tool reports counts; built off, turned on by 4d (below; the flag `OWN_WRITER` is gone, `PATCH_IN_PLACE` is the one name); `metadata-check` stays for the first weeks.

## Build order (each merge about 1,200 lines or fewer, trunk whole)

- **M1** census and corpus tool (read-only): `scripts/census_segments.py` and a `metadata-check` skeleton; counts into
  docs/domains/files.md. Confirms the format split and the extended-XMP scope.
- **M2** XMP packet editor (pure; shared with the clip patcher).
- **M3** EXIF and IPTC block editors (IPTCDigest, charset).
- **M4** wire into `in_place.patch_jpeg` with shadow comparison; the %TEMP% header copy went with the flip (4d, below).
  Merge 4b-1 built `segment_edits.new_header` (no caller). Wiring hazards for 4b-2 (files owner, 2026-11-05):
  (a) `field_values.write`'s `if patched: return ()` must return new_header's stale tuple, even when the patch changes
  no byte; (b) new_header takes the journal's values keyed by field (`EXIF:Orientation`), not the ExifTool params keyed
  by `WRITTEN_AS`; (c) the shadow comparison includes a packet holding tiff:Orientation and an EXIF with an IFD1
  Orientation. 4b-2 wired it (the patch record keeps the fields left stale; a settle and the planner compare against
  `fields.as_patched`) and deletes nothing: while the flag was off, the %TEMP% header copy
  (`field_values._exiftool_header`), `in_place.fitted` and `_fitted` were the live patch, and deleting them first would
  have made every JPEG write a rewrite. They go, and `PATCH_IN_PLACE` and `OWN_WRITER` become one, in the commit that
  turns the own writer on (4d; main session, 2026-11-05).
  **4d built (2026-11-16)**: the own writer is the one writer of a patch in place. Deleted: `OWN_WRITER`,
  `field_values._exiftool_header` (ExifTool's header-copy patch, its `tagpup-patch-*` folder in %TEMP%),
  `in_place.fitted`/`_fitted`/`EOI` (the fit of ExifTool's segments), and `write()`'s `own_writer` argument; the tests of
  ExifTool's patch and its fit went with them. `own_writer` was deleted, not kept: its False arm only meant "no patch",
  which a write given no `saving` already is. `PATCH_IN_PLACE` stays as the one name (True). `metadata-check` stays for
  the first weeks of shadow mode, its ExifTool side always ExifTool's rewrite. The gate (4d gate on photo_index,
  `--sample 3000`, 2026-11-16): 166 differences, none the own writer's: 40 on ExifTool's side, 120 MPF offsets by
  design, 6 Canon rows that are ExifTool's rewrite (#3108 and #3109, found by the gate, closed). A write the own
  writer does not reach is ExifTool's rewrite: `file_only`, `ensure_document_id` and the bake fields.
  Merge 4c built `metadata-check` (the shadow comparison on copies) and removes nothing: it is the 4d gate's
  verification tool. 4d decided: `own_writer` deleted with the flip, `metadata-check` kept for the first weeks of shadow mode. Its first run on a library is `--sample 50`:
  `KNOWN` holds only tags seen to differ by design, and camera JPEGs (MakerNotes offsets) may add some, grown only from
  output seen. What the gate did not cover (undo, a time shift and a turn, extended XMP, the bulk paths) is pinned by
  `tests/test_a_photo_written_by_its_own_editors.py` and `tests/test_a_file_holds_what_exiftool_kept.py`.
- **M5** own whole-file JPEG rewrite beside the photo, with the reserve (XMP already carries ExifTool's padding, 2,425 bytes (`xmp_packet.RESERVE`), in 4,355 of 4,366 wrapped packets, counted 2026-11-03, so the reserve is mostly EXIF, which never has 64 bytes of slack: 0 of 6,373 sampled);
  `_refuse_dropped` arms go for JPEG; MPF files kept length-stable or refused. The 512 B reserve branch is closed.
- **M6** optional own read for the journal's field reads, dropped: M1 timed a header read at 23 ms against ExifTool at 52 ms for one photo and 28 ms in a batch (warm cache, 2026-11-03).
- **M7** MP4/MOV clip patcher on the same XMP editor.

## Risks ExifTool protects us from today

MakerNotes (all 1,239 sampled Canon notes and 251 of 258 Sony notes in photo_index were already moved by another program, #2409; M3 trusts no stored shift except the Canon footer, Canon only); MPF offsets; vendor trailers; XMP/RDF variants (a mis-located property
shows two titles); IPTCDigest semantics (wrong either way makes WLPG or Lightroom discard or overwrite); UCS-2/Latin/UTF-8
encodings (mojibake in Explorer); the minor errors `-m` swallows (our writer refuses rather than guesses; the fallback to
ExifTool stays for anything not fully understood); Composite fields (the indexer's read stays on ExifTool). The hardware
fault behind #2377 is addressed by neither writer; the picture check stays.

## Open for the owner

Rewrites grow each file about 2 KB (M5); whether bakes move off ExifTool; the SmugMug round trip; extended-XMP scope after the census; do stale EXIF/IPTC keyword copies matter (owner 2026-11-03: no,
so an XMP-only keyword write stays an open option). Answered: the IPTCDigest is left alone, not refreshed (owner
2026-11-03, DECISIONS; revisit only with a WLPG test on copies showing a stale digest costs something).
