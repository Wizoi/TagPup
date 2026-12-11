# Own metadata library: TagPup reads and writes every photo's and clip's fields itself, ExifTool only in the tests
Status: BUILT 2026-12-07 (stage X complete): L0a (6f3d16ad, a723cb27), L0b (4e79c3d9), R (13c56b41), L0c (477c417b, 9ad4dd8a), T1 (482cc3bd, b3d7fe5a, 427e0065), M (e3f53e75), B1 (a06fe572), K (86c5a3d2), K1 (899009ab), G (244b99db), B2 (cf5fa458; run 2026-11-29, deleted 2d643106), J1 (8a42601d), J2 (7228deed, c866d731, 26895c62), J3a (20f42ba1, f1ff380c), J3b (69d95d75), J3c (d600b1c6, f00b47f2, 2baf7d6f), P1 (75494a1d, ab90bb86, 61fa0d83), C1 (e1657edc, 266af3f7, 28fba315, 142e6a5e, 39c88b9a), X (see metadata-step-x.md). B1's and K1's one-offs (`scripts/mint_identities.py`) ran on the live libraries and were deleted, with their arms of the bake (dry run 0 left, 2026-12-10, photos and clips, on photo_index, ridge-track, dance_school, youth-orchestra and harbour_parkrun)
Live count (counted read-only, 2026-11-26, `db.readonly_uri`; the segment census of every JPEG of the four,
`scripts/census_segments.py --sample 100000`, and a second pass this revision over every JPEG and clip): four libraries,
65,134 rows. photo_index 60,355: 57,392 JPEG, 2,921 clips (.mp4 1,745, .mov 1,173, .m4v 3), 25 PNG, 17 TIFF; ridge-track
2,186: 2,181 JPEG, 5 clips; harbour_parkrun 1,309: 1,308 JPEG, 1 PNG; dance_school 1,284: 1,280 JPEG, 4 clips. JPEG 62,161
(95.4%), clips 2,930, PNG 26, TIFF 17, WebP 0, HEIC 0, a clip of an old format (.wmv, .mpg, .avi, .mod) 0. Photos with
no DocumentID: 56,272 (photo_index: 56,254 JPEG, 1 PNG, 17 TIFF; 0 photos in the other three). Rows holding a bare
(ungrouped) key: 10,423 (5,665 / 2,169 / 1,305 / 1,284). What each format holds, and every case the library must take or
refuse: section 3.
Domain: Files
Domains: Files (the library, JPEG, PNG, TIFF), Media (clip reads, stage C1), Data (the row's shape, the mint's journal
shape and the two backfills: stages R, M, B1, G, B2), integration (the entry points, the settings and the install: stage
X); integration reviews the seams

Work row #3376. Inputs: docs/history/work/3376.md (the workers' notes and decisions), docs/history/work/3376-sweep.md (the Files owner's
sweep, 2026-11-24; where it is stale, section 0 here is the trunk's), docs/PLAN_OWN_METADATA.md (M1-M7: the own patch,
built), docs/domains/files.md ("JPEG segment census, 2026-11-03"), the owner's decisions of 2026-11-26 (section 7) and
the four owners' second review (section 9). Owner's requirement (2026-11-26): the library CENTRALIZES all tag reading and
writing (one library, one interface, one access path) AND the tests (one corpus, one oracle, one conformance suite).

**What the owner decided (DECISIONS 2026-11-26).** The library is TagPup's own, for every format the libraries hold: every
partial and whole read and write of a photo's or a clip's fields, XMP first, every other EXIF, IPTC and box byte a file
holds retained untouched. ExifTool leaves the product: a development tool for the tests and the checks (the oracle, the
conformance suite, metadata-check on copies, all under `tools/` from X), never a fallback. A file the library cannot
read or write is refused with a sentence, never handed to ExifTool. Not urgent. A gate is the test corpus and its
conformance suite, never a production library. The reviews' decisions D1-D5: section 7.

Steady-state writer: none new. Every read and write of a photo's or clip's fields goes through `Fields` (section 2); a
photo added or changed afterwards is read by the index and written by `file_changes.write_fields` as today, and from
stage M a photo the index records (new or changed, decoded in full) is minted by the index's bake, the one writer that
already writes a field of every indexed photo. Two one-offs, each briefed with its steady state first (CLAUDE.md):
**B1** (after M) mints the 56,272 photos that hold no DocumentID (a photo added or changed afterwards: M's bake mints it,
no command run); **B2** (after G) strips the bare keys from the 10,423 rows that hold them (a row read afterwards: G's
recorders record grouped names only, no command run). Each is a `scripts/` program calling the service, never a copy of
it: dry run by default, a backup, `--apply`, the owner's go-ahead after its counts, deleted when its dry run says 0 left
(the merge's line `<name>: dry run 0 left`). No migration, no stamp.

## 0. Where it stands (trunk c45fd4e6, 2026-11-26; L0a merged)

No product file changed since 9e377388 (the trunk the line numbers below were read on): `git log 9e377388..c45fd4e6`
touches docs, tests and the queue only. **L0a is built** (a723cb27; docs/work/3376.md): `field_values.opened` ->
`Fields` (`read`, `whole`), opened per operation, ExifTool started at its first command; `runtime.fields(library)`
(runtime.py :354); `Oracle.whole`; `MetadataExtractor` deleted; every read site opens `Fields`; the rule
"ExifToolSession constructed outside field_values" (`tests/test_rules_have_one_owner.py` :100-124) with its `ALLOWED`
list of the three write sites L0b takes (file_changes :1938, file_only :92, tagging :284). Kept from its workers: (1)
dead for good after a timeout is `read`'s rule for ONE call; (2) `Fields.read` RAISES a failed start (sync would pair
nothing on "every photo Unreadable") while `whole` answers NOT_STARTED, unread: transitional, gone at X; (3) `also` +
`records` until G; (4) `read_one` and (5) the save's shared session at L0b.

**What is still ExifTool's in the product**, by place:
- **Sessions outside `opened`**: `field_values.session(` at 8 sites in 4 modules (bake_after_index :149, convert :344,
  :559, :659, file_changes :463, :1750, :2044, metadata_check :323), the three `ALLOWED` lines, `IdentityWriter._session`
  (field_values.py :863). `StaysDead` wrapped by hand at bake_after_index :150, file_changes :467 and :1751. `et` is a
  parameter of 26 functions outside field_values (120 uses in 8 files); `exiftool_path` of 85 (227 uses).
- **Every read of a photo's fields** but a clip's three QuickTime header dates (once `_read_headers` -> `in_place.headers_held`; since C1 cut 1b the clip reader's, since cut 2b in the one open of `in_place.header_held` -> `clip_fields`).
  The Orientation a decode declares is Pillow's (`images._boxes_turn`, images.py :84): the decode's own answer, it stays.
- **The read-back** before `done`: `file_changes._verified` -> `_read_whole` -> `read_whole` -> `field_values.read`.
- **The rewrite** (as built, P1 cut 2b): the library's (`field_values._rewritten` -> `in_place.rewrite` of
  `segment_edits.new_file`, `new_png` or `new_tiff`, the new file beside the photo, the picture check `_landed` over
  each format's picture spans, `containers.picture_of`) is every JPEG write the own patch does not take, every write
  given no `saving` (`file_only`, the index's mint) and every PNG and TIFF write, none unchecked; ExifTool's rewrite
  (`_oracle_written`, `-o` beside the photo, the same check) is the oracle's write alone (`by_exiftool`:
  metadata-check's ExifTool side and the tests'). A clip is never ExifTool's to write (`_clip_written`).
- **The mint**: `IdentityWriter` (field_values :802) built at tagpup_cli.py :621 around `file_changes.OutsideWrites`,
  given per photo mid-batch, the batch read again by `tagpup_cli._read_again` (:1228); INVARIANTS exception (1).
- **Around the face and outside `tagpup/files`**: listed by line in X's brief (section 4).

**The own parts already built**: the own patch of a journaled JPEG write that fits (`segment_edits.new_header` over
`xmp_packet`, `exif_block`, `iptc_block`, laid by `in_place.patch_jpeg`; 4d), and a clip's whole write
(`segment_edits.new_packet`, `in_place.patch_clip`, `clip_patch`; M7). `containers` lays out a JPEG (segments, EXIF IFDs,
maker notes, 8BIM, IPTC records) and a clip (`containers.Video`). The three block editors read 9 + 9 + 3 fields.

**Tests**: `ExifToolSession(` in 53 test files, `fake_exiftool` (a table of fields, no bytes; it turns
`PATCH_IN_PLACE` off) in 26, `corpus` in 25; 175 granular format tests in six files (section 5); record/replay (#3375,
`tests/exiftool_replay.py`) answers ExifTool from kept answers; the suite is 297 s with it.

## 1. Mechanisms: the ONE place each lives

| Mechanism | The ONE place (module, function) | Current owners | Guard that fails on a second |
|---|---|---|---|
| Open the library for an operation | `field_values.opened(...)` -> `Fields` (built), opened per operation, never kept on the Runtime; an entry point through `runtime.fields(library)`. Takes `exiftool_path` until X, nothing after | built; the write sessions until L0b | LINE_RULE "ExifToolSession constructed outside field_values" (built), its ALLOWED list emptied by L0b; at X a rule that nothing under `tagpup/` imports `exiftool` or `exiftool_session` |
| Which code answers a file | By its format, read from its first bytes (`in_place.header_held`, in the one open of a JPEG's read, J2, over `containers.FIRST_TYPES` and the JPEG/PNG/TIFF magic, which stay in `containers`): a format's reads are wholly ExifTool's (not moved yet) or wholly the library's; a JPEG's writes move in three merges (J3a-J3c), routed by the header's layout and the fields named, decided before any write, deleted by J3c. Never an "own, else ExifTool" arm | implicit | conformance step 4 (section 5): a file of a moved format the library refuses starts no ExifTool (ExifToolSession patched to raise); no `ExifTool` name in a moved format's arm |
| Dead after a timeout | `read`'s own rule, ONE call (built: `stalled` ends the call, the next call answers again). The one wider scope is `Fields.together()` (L0b), a block its caller opens for one journaled write or one bake run, never a `Fields`' life and never across ffmpeg (Convert opens `Fields` per operation: its reads and its carry are minutes of ffmpeg apart). The library's own reads are bounded by `in_place._Lent.bounded` / `shares.bounded` | `StaysDead` by hand at bake_after_index :150, file_changes :467, :1751 | no `StaysDead(` outside field_values (L0b); conformance step 3 |
| A write refused before its record | `Fields.ready_to_write()` (L0b), called by `file_changes.write_fields` before `file_journal.plan`: starts ExifTool while a format of the change is ExifTool's and refuses the change whole, one sentence, when it cannot; deleted at X | implicit: the start at `with` | a named scenario in the F3 file `tests/test_bulk_edits_stalled_exiftool.py` (L0b; fails on the old code): ExifTool will not start, the whole change refused before its record, nothing journaled |
| A read that fails | `Fields.whole` (R): a transient failure (held open by another program: `lock_owners.looks_held`; a share that does not answer) left unread, no stamp, read at the next index; a lasting one (a refusal, a damaged file) stamped, its sentence logged. `store.photos.record_indexed` (the row's one writer, reached through `services/search.py` `build_or_update` -> `_record`) keeps tags, captions and raw_metadata when the record carries `read_error` | `whole` stamps every failure; `record_indexed` writes the empty record | R's scenario test (Files F6's file): a held file and a refused file each keep their row's fields; fails on the old code |
| Read named fields | `Fields.read` / `read_one` | `field_values.read` / `read_one` | existing `.get_tags(` rule; the session rule |
| Read a file whole, as the index records it | `Fields.whole` (built) over metadata's record functions | built | `tests/test_layers.py`; an import cycle fails at import |
| Read a write back (before `done`; the settle) | `Fields.read_back(path, wanted, *, whole=False)` (L0b): the library's own reader once the format is moved (Q10, A+C), after the write path validated what it built | `_verified` / `_read_whole` over ExifTool | `tests/test_a_file_holds_what_exiftool_kept.py`; conformance step 2 (the oracle confirms what the read-back said) |
| Validate what a write built, before a byte | `xmp_packet.checked(packet, old, changes)` (J2b-2, built), called by `segment_edits` on every packet it gives `in_place`: a strict XML parse, the namespaces declared, every owned property read back as given, `&` `<` `>` escaped, no C0 character, UTF-8; one that fails is no write (Refused) | `xmp_packet.edit` parses its edit again | conformance items `&` in a keyword and a keyword outside cp1252; a packet failing the check writes no byte |
| Shape a row's raw_metadata | `tagpup/files/metadata` (`structured` / `raw_metadata`) for a whole read; `store.photos.follow_fields` for a follow; grouped names only from G | four places: metadata.structured, follow_fields, fields.record_keyword_fields, IdentityWriter.give | G deletes the bare-copy rule; `tests/test_tag_writes_keep_the_index_true.py` |
| Which names a reader reads | `core/fields.py` (TITLE_COPIES, DESCRIPTION_COPIES, HIERARCHY_FIELDS, KEYWORD_COPIES), `core/dates.py` (DATE_TAKEN_FIELDS), `core/photo_meta.py` (MAKE/MODEL/LENS/LENS_MAKE_FIELDS; `store/search_index.GEAR_FIELDS` is theirs), grouped names only from G | bare names beside grouped in each | G's guard: no reader list names a field without its group |
| SourceFile in a whole record | `Fields.whole` emits `paths.exiftool_spelling(path)` whatever reads the file; `store.roots.raw_to_row` makes it `@<root>/...` | ExifTool's own spelling | conformance step 1: SourceFile equals the oracle's |
| Write fields into a file | `Fields.write`: the own patch where the change fits (built), else the library's rewrite beside the photo, compared and moved (J3a for JPEG, P1 for PNG and TIFF); a clip's patch (built) | the own patch; ExifTool's rewrite | existing rules (`.set_tags(`, `-TAG=` execute, `patch_jpeg(` / `patch_clip(` outside field_values, `field_values.write(` outside file_changes); J3c deletes `_command` |
| The picture check | `field_values._landed` (built, bounded: `CHECK_SECONDS`): every rewrite's new file compared with the photo from its first picture byte, then moved; a PNG's first IDAT to its end and a TIFF's strips from P1 | `_landed` (JPEG only) | `tests/test_a_file_holds_what_exiftool_kept.py`; P1 adds PNG and TIFF items |
| A rewrite's scratch file | `exiftool_session.scratch_of` (the name `<photo>_exiftool_tmp`, #2180) until X, then the library's own constant of the same name, so a scratch of an older version is still recognised; read by `file_changes.removed_scratch` (`SCRATCH_STALE`, file_changes.py :1119) and the watcher (jobs/watching.py :434) | ExifTool's convention | J3a's brief names both readers; X keeps the suffix (a test plants an old scratch and sees it settled) |
| Mint a photo's identity | A field of the index's bake (Q5): `bake_after_index` adds `XMP-xmpMM:DocumentID` to the plan of a photo the index recorded this run, once per `PhotoAt`, written by `file_changes.write_fields` under `baking.INDEX_OPERATION` alone (M) | IdentityWriter, ensure_document_id, OutsideWrites, _read_again | `tests/test_photo_identity.py` re-keyed: `identity.mint_document_id(` only in `services/bake_after_index.py` |
| Map a field to where it lives in a file, both ways | `segment_edits` (`new_header`, `new_packet`, `held` new J1): `fields.EDITED_AS` read and written alike; DocumentID joins it at M, the bake's fields at J3c | segment_edits (write side) | `tests/test_the_block_editors_have_one_caller.py` |
| A JPEG's container | `containers` (`read`, `exif_tiff`, `photoshop_resources`, `iptc_records`) | containers; `read` called by field_values, in_place (2), metadata_check (1), segment_census (1) | J1 extends the block-editors guard: `containers.read(` only in tagpup/files and the layout tools under `tools/` |
| A JPEG rewritten whole | `segment_edits.new_file(layout, header, values)` (new, J3a): the header rebuilt with segments grown or made, every other segment and every byte from the first scan copied | ExifTool `-o` | conformance step 2: every non-target segment byte-equal, picture bytes equal |
| Extended XMP | `xmp_packet` (`joined`, J2; `split`, J3b) | ExifTool | corpus items with an extension (section 5) |
| PNG and TIFF containers | `containers.Png` and `containers.Tiff` (new, P1) | ExifTool | conformance items, P1 |
| A clip's boxes | `containers.Video` (layout; its walk, `CONTAINERS` containers.py :36, extended at C1 to moov/meta and udta's items), `in_place.header_held` / `packet_held`, `clip_patch` (built); the clip reader (C1, Media; `header_held` reads through it since cut 2b) | Media, beside Files | existing patch_clip rule; C1's items |
| Field precedence (keywords XMP then IPTC, title, caption, DATE_TAKEN_FIELDS, the clip rule, DocumentID keys, gear) | `core/fields.py`, `core/dates.py`, `core/photo_meta.py` (G's grouped names; nothing else changes) | core | `tests/test_keyword_fields.py`, `test_vocabulary.py` |
| The oracle (ExifTool's whole read `-j -G0:1 -a -all:all` under `-n`, with `-validate`) | `field_values.oracle` -> `Oracle.whole` (built); at X moved to `tools/` with `exiftool_session`, `metadata_check` and the census | built | the X rule; `tests/test_exiftool_answers_kept_for_tests.py` |
| The check on copies | `metadata_check` (a `tools/` program from X; the CLI's `metadata-check` command dropped): from J3c one writer, the library, on sandbox copies, the oracle reading each copy before and after | two writers compared | `tests/test_the_two_writers_compared_on_copies.py`, renamed for what it then tests |
| Record/replay of ExifTool for the tests | `tests/exiftool_replay.py`: reads and writes until J3c, then reads only (the oracle's); its write half deleted with J3c's last ExifTool write | built | `tests/test_exiftool_answers_kept_for_tests.py` |

Concepts the plan removes: `field_values.session`, `file_changes.read_whole`, `IdentityWriter`, `ensure_document_id`,
`OutsideWrites`, `_read_again`, the hand wraps of `StaysDead`, `et` and `exiftool_path` as parameters, the bare-copy rule
(three recorders and every reader list), `inspect._by_field`, the clip rule "a clip's QuickTime Subject is never a
keyword" (core/fields.py :121, :247-249; DECISIONS 2026-11-07: no bare Subject is asked once G lands), `_read_headers`'
special case, ExifTool's JPEG rewrite (`_command`, `_refuse_dropped`, `_dropped`, `NOT_WRITTEN`, `WRITE_OPTIONS`),
`BAKE_PARAMS`, `MIME_TYPE`, `READ_ERROR_KEYS`, `fake_exiftool`, `PATCH_IN_PLACE`, the ExifTool settings group and
`paths.exiftool` as a setting read, `runtime.exiftool`, `config.exiftool_path`, the CLI's `metadata-check`, replay's
write half. Concepts it adds: `Fields` (built), `Fields.together`, `read_back`, `ready_to_write` (gone again at X), the
format readers and the rewrite (`held`, `new_file`, `Png`, `Tiff`, the clip reader), `xmp_packet.checked`.

### Contract-table and charter diff (each stage's brief carries its part)

Integration charter (`.claude/agents/tagpup-owner-integration.md`): row 50 changed at L0a and again at R (an unread
record for a transient failure: `file_read: false`); row 70 (the settle's `field_values.session` at file_changes :1750
and :2044 becomes `opened`) at L0b; row 1 ("identity minting" among the exceptions to the journaled path) at M; row 16
(the CLI index: its arguments unchanged; it mints no identity mid-batch) at M; row 18 (`runtime.library_settings`:
`paths.exiftool` no longer read) and row 24 (the MCP tool: "read with ExifTool" becomes "read as the indexer reads it")
at X; row 12 unchanged (a refusal is a `Result` or `Refused`, never a new exception). Files charter: item 9 changed at
L0a; `Scenario ids:` gains F12 at T1. Worker charter (`.claude/agents/tagpup-worker.md`, "ExifTool through
`ExifToolSession`" becomes "through `field_values.opened`") at L0b and again at X. docs/INVARIANTS.md: :20 (the
ExifToolSession row) at L0b and X; exception (1) deleted and :51 ("the indexer writes no identity into a photo that does
not decode") re-owned to `services/bake_after_index.py` at M; :44 and :45 (the journaled path, the patch's record) at X;
the read-back row restated as Q10's at J2. CLAUDE.md's "Never construct ExifToolHelper or ExifTool" line (the main
session's edit, at X: "ExifTool is the tests' and `tools/`', through the oracle"); ARCHITECTURE; `tests/test_layers.py`
PROGRAMS_TODAY `tagpup_cli.py` 6 -> 5 at M (its `IdentityWriter` import, tagpup_cli.py :66, leaves);
`tests/test_photo_looks_have_one_owner.py` (file_changes' os.stat exemption loses "the identity mint's carry") at M.

## 2. The public interface

```python
# tagpup/files/field_values.py -- the one face. Nothing else in tagpup/ reads or writes a photo's or a clip's fields.

def opened(exiftool_path) -> Fields          # built (L0a); from X: opened(), no argument
    """The library for ONE operation (a batch read, a journaled write, a bake run, a look), in a `with` block, never
    kept on the Runtime. Opening never raises and starts nothing: ExifTool, while a format is still its, starts at the
    first command that format needs, always with the bake configuration."""

class Fields:
    def read(self, paths, wanted, *, also=None, records=None) -> dict[key, dict[field, list[str]] | Unreadable]
        """Built. The fields `wanted` of each file. NotAnswered: the share did not answer; it and every later file of
        THIS call unread; the next call answers again. A start that fails is raised (L0a; until X). `also`/`records`
        leave at G (every user then answers by field)."""
    def read_one(self, path, wanted) -> dict[field, list[str]]                  # L0b; raises Unreadable
    def whole(self, paths, *, people=None, bakes=False) -> list[Record]
        """Built. Each file as the index records it: stamp before the read, tags, captions, taken, document_id,
        raw_metadata (grouped names only from G), read_error, unread; `bakes`: record["baked"]. From R: a file held open
        by another program or on a share that does not answer is UNREAD (no stamp); one refused or damaged carries its
        sentence as read_error, stamped, and its row keeps the fields it had (store.photos.record_indexed)."""
    def read_back(self, path, wanted, *, whole=False) -> dict[field, list[str]]    # L0b
        """What a write just made (or, `patched`, what a patch's record says it reached: the settle). The library's
        reader once the format is moved (J2 for JPEG), after the write path's own check of what it built."""
    def together(self) -> ContextManager[Fields]                                # L0b
        """Dead for good from the first timeout to the block's end: one journaled write, one bake run; never a span
        that holds ffmpeg."""
    def ready_to_write(self) -> None                                            # L0b; deleted at X
    def write(self, path, values, *, saving=None, scratch_written=None, again=None) -> tuple[field, ...]
        """L0b (today's write / written_once_more). `values` into the file: a patch where it fits, else a rewrite
        beside, compared, moved; Refused with a sentence where the library does not write the file's shape (section 3).
        Returns the fields left stale."""
    def left_as_they_were(self, values, path) -> tuple[field, ...]              # L0b, the unchanged rule

def oracle(exiftool_path) -> ContextManager[Oracle]      # built; from X in tools/, development only
class Oracle:
    def whole(self, paths) -> dict[key, dict[tag, value]]
        """ExifTool's whole read with -validate's words: the conformance suite's and metadata-check's expected answers,
        never a product answer."""

# unchanged module-level names callers keep: Unreadable, NotAnswered, PictureChanged, CHANGED_TWICE, writes(path),
# clip_refused, clip_date_refused, packet_held, packet_given (Convert's).
```

**Fields keeps working per operation at every stage**: a stage changes what answers behind a method, never its
signature (L0c and X change callers, both deletion only). **A caller never sees** ExifToolSession, `et`, pyexiftool's
exceptions, `-struct` / `-G` / `-n` / `-m` / `-o`, `File:MIMEType`, `READ_ERROR_KEYS`, which code read or wrote, a
container's layout, a scratch file's name. **A caller still gives** `exiftool_path` to `opened` until L0c collapses it
with `et` into one parameter `fields`; `runtime.fields(library)` stays the entry points' door and stops naming ExifTool
at X.

## 3. What the library must take, or refuse with a sentence

The rule (DECISIONS 2026-11-26, Q6/Q7): with no fallback, the library takes every case ExifTool takes today, or refuses
it with a sentence. A case with a live instance is taken; a case with none is one refusal arm, never a branch written
for its shape (CLAUDE.md). Counts: photo_index / ridge-track / harbour_parkrun / dance_school; the segment census of every JPEG
(every file read, none away); the PNG and TIFF files read whole (43); the clips' rows and boxes (every clip read).

**JPEG: the shapes of the file** (all 62,161 read)

| Case | Live count | What ExifTool does today | What the library does (stage) |
|---|---|---|---|
| A change that does not fit its segment (XMP padding short, EXIF slack small, IPTC rarely padded) | XMP slack 0: 302 / 16 / 2 / 2 (under 2 KB: 543 / 16 / 2 / 6); EXIF slack under 64 bytes: 44,864 / 2,181 / 1,305 / 1,280; IPTC padded: 2,787 / 0 / 0 / 0 | rewrites the file, the segment grown, XMP padded 2,425 bytes afresh | rewrite beside, the segment grown, XMP padding laid as ExifTool lays it (`xmp_packet.RESERVE`), EXIF grown by appending (no pointer moves), compared and moved (J3a) |
| A change for a segment or an entry the photo lacks | no EXIF 0 / 0 / 3 / 0; no IPTC 853 / 4 / 3 / 0; an APP13 with no IPTC block (0x0404) 18 / 2 / 3 / 0; no XMP 0 in all four; no EXIF:DateTimeOriginal in the row 60 / 0 / 3 / 0 (20 + 3 of them hold no EXIF field at all) | makes the segment or the entry | the rewrite makes it where the census's commonest layouts hold it (EXIF first after SOI or JFIF; IPTC and XMP before the tables), the oracle's read of the corpus item the judge (J3a); a date or a turn that replaces an entry always patches, one that adds an entry is a rewrite |
| A rewrite refreshes every copy (DECISIONS 2026-11-03) | every rewrite | writes every copy | the rewrite writes every copy `fields` names (J3a) |
| IPTC with no 1:90 charset; a value outside cp1252 | 1:90 absent 15,444 / 4 / 0 / 0; values outside ASCII 124 / 0 / 0 / 0 | writes UTF-8 and adds 1:90 | `iptc_block`'s rule (built): cp1252 when every value fits and the file had no marker, else 1:90 UTF-8 (J3a for the grown block) |
| IPTC bytes after the last 8BIM | 2 / 2 / 3 / 0 | rewrites the block | kept byte for byte after the resources the editor rewrites (J3b) |
| IPTC datasets cut short or garbage | 251 / 0 / 0 / 0 | reads what it can | read as the oracle reads them (a corpus item laid from one file's layout); a write keeps every dataset the oracle reads and the unreadable tail (25 NUL bytes then whole datasets no reader reads) byte for byte (J1 read, J3b write) |
| Two APP13 segments | 0 / 2 / 0 / 3 | reads both, writes one | read as the oracle reads them (Photoshop's split, the join walked whole), the split APP13 joined and the segment holding 0x0404 edited in place, the other kept byte for byte (J3b) |
| Two EXIF segments | 73 / 0 / 0 / 0 | reads the first, writes the first | the first read; each written, as ExifTool's write gives each the values (J3b) |
| Two XMP main segments (the patch refuses two of any patched kind: in_place.py :236) | 0 in all four (the census's "XMP segments 1" is every JPEG read: 57,392 / 2,181 / 1,308 / 1,280) | not checked (no file holds one) | refused with a sentence: one arm, no branch (J2 read, J3a write) |
| An EXIF block the walk cannot follow (`containers.exif_tiff` answers no IFD0) | 7 / 0 / 0 / 0 | reads what it can | J2 reads them, as the oracle reads them (J1 refuses them with a sentence, the corpus items exif_value_outside, exif_count_overflow and exif_cut_mid_ifd laid from the layouts); `containers.walk` marks the entry it cannot follow in its `Tiff`, and the reader goes on from that mark: no second walk; a date or a turn of one refused with a sentence, its keywords and captions (XMP's) written (J2 read, J3a write) |
| An XMP packet whose root is rdf:RDF with no x:xmpmeta, inside a whole xpacket wrapper | 225 / 0 / 0 / 0 (counted 2026-11-29) | reads it; writes it keeping the root (XMP_NO_XMPMETA) | J1 reads it; J3c edits it, its root kept as found, as ExifTool's write keeps it; an extended packet split from it laid in an x:xmpmeta, as ExifTool lays every one (J1 read, J3c write) |
| An IPTC block holding two 1:90 datasets, both the UTF-8 marker (ESC % G) | 3 / 0 / 0 / 0 (counted 2026-11-29: all three are the same two markers, not Latin text; the block's other datasets are 1:0, 2:0 and 2:5, 2:25, 2:55, 2:60) | reads it | J1 refuses it with a sentence ("not one UTF-8 marker"); J2's brief decides once for this block, the 7 EXIF blocks and any other: refuse the file, or leave the block's fields out with a `read_error` (ExifTool's way) (J2) |
| Extended XMP (an extension segment) | 2,488 / 85 / 5 / 7 | joins it on read; on write keeps it, or splits a packet over a segment into one | read joined by its GUID (J2); main packet edited and the extension kept, a packet over a segment split, GUID and MD5 laid (J3b); a main packet with no wrapper beside one (46 / 7 / 0 / 0, a phone's motion photo) joined and split with no wrapper and no padding, as ExifTool's write keeps it (XMP_NO_XPACKET; J3c) |
| Extended XMP whose GUID or MD5 does not match (the main packet's `xmpNote:HasExtendedXMP` against the segments' GUID; the joined bytes' MD5 against it) | 0 of the 2,585 files with an extension (2,488 / 85 / 5 / 7): every GUID the main packet names, every MD5 its bytes' | reads it, with a warning | refused with a sentence: one arm, no branch (J2) |
| XMP packet of 60 KB or more (a bake near the segment's limit) | 202 / 40 / 5 / 9 | splits on growth | J3b's split |
| An EXIF segment of 60 KB or more (little room to grow) | 234 / 0 / 0 / 0 | grows it to the limit | a rewrite whose EXIF copy of a keyword or caption would pass 64 KB leaves that copy stale, XMP holding the value, answered as a stale field (`fields.as_patched`), as a patch does today; a date or a turn that replaces an entry always fits (J3a) |
| An XMP packet in IFD0 (0x02BC) beside APP1's | 39 / 0 / 0 / 0 | reads both; writes both | read as the oracle answers (corpus item laid from one file's layout); written in both, patch or rewrite (J3b-2; ExifTool's own write leaves the IFD0 one stale) |
| An XMP segment holding no packet (NUL bytes) | 3 / 0 / 0 / 0 | reads no XMP; refuses a write ("Invalid XMP", #2349) | reads as no XMP; a write lays a new packet in its place (J3a) |
| XMP with no packet wrapper | 52 / 7 / 0 / 0 | reads it | read and edited (the editor takes it today) |
| XMP as UTF-16, with a DTD, a target property twice or as an attribute, two rdf:about values; not well-formed beyond the NUL segments | 0 in all four (the census's "not well-formed" 3 / 0 / 0 / 0 match the 3 NUL segments in number; J2's brief confirms they are the same files) | reads; writes with `-m` | refused with a sentence: one arm (J2 for reads, J3a for writes) |
| MPF (a second picture after the first's EOI) | 2,811 / 14 / 0 / 0 | rewrites its offsets | offsets are from the MPF header to bytes after the first EOI: kept when no segment after MPF changes length, adjusted by the length change when one does (J3a) |
| Bytes after the last EOI (a trailer, a phone's motion clip) | 46 / 3 / 0 / 0 | kept | copied byte for byte with the picture (J3a) |
| IFD1 thumbnail, maker notes (Canon footer, Sony moved), GPS and Interop IFDs | thumbnail 52,306 / 2,178 / 1,304 / 1,280; maker notes 32,892 / 1 / 0 / 0 (photo_index: Canon moved by the footer's shift 10,716, the footer wrong 68; Sony moved 5,108; entries skipped 5,001) | rewrites the EXIF block, adjusting maker-note offsets | no pointer moves: new values appended at the block's end, the thumbnail, the note and the IFDs left where they are (built for the patch, J3a for growth) |
| Other APPn (JFIF, ICC, Adobe, APP11, COM, unknown) | ICC 19,925 / 2,180 / 1,308 / 1,280; APP11 1,622 / 7 / 0 / 0; COM 2,468; APP15 1,049; APP4 866; APP5 838; APP2 (not ICC or MPF) 456 / 1 / 0 / 0; APP3 136; JFXX 56; APP10 36; APP12 11 | kept | copied byte for byte, in order (J3a) |
| A file whose picture is not found, or not a JPEG under a .jpg | 0 in all four; user action: a copy cut short | reads; refuses the write (NO_PICTURE) | read refused with a sentence; write refused as today (`NO_PICTURE`) |
| A file another program holds open (no sharing) | user action: an editor holding it; TagPup's own patch holds a photo alone while it writes (`in_place._alone`) | fails the read or the write | a read is left unread, no stamp, read again at the next index (R); a write is Refused (`OPEN_ELSEWHERE`, as the patch's today) |

**JPEG: the fields** (every row's raw_metadata, 2026-11-26)

| Case | Live count | Library (stage) |
|---|---|---|
| The owned fields (keywords, captions, title, dates, Orientation, DocumentID, PreservedFileName) | every JPEG | read by the three editors' read arms (`segment_edits.held`, J1) |
| Camera and lens (EXIF Make/Model, LensModel/LensMake; XMP's) | rows with a lens 746 / 1,412 / 2 / 1,280 | J1 (IFD0 0x010F/0x0110, Exif IFD 0xA434/0xA433, XMP tiff:Make/Model, exifEX:LensModel/LensMake) |
| Rating (Q8 keeps it) | 55,695 / 172 / 4 / 817 | J1 (EXIF 0x4746, xmp:Rating) |
| GPS (Q8 keeps it) | 1,552 / 1 / 0 / 0 | J1 (GPS IFD, refs and rationals answered as signed decimals) |
| The bake (XMP-tagpup fields, mwg-rs:RegionInfo) | 62,158 of 62,161 JPEGs | J2 read (to `bake.region_text`'s canonical text), J3c write |
| Composite:LensID, MakerNotes:LensModel (Q4 drops them) | the lens they alone name: 6 photos | not read: those 6 lose a lens name at their next re-read (Q4's cost) |
| Location (Q8 drops it) | 3 rows (photo_index; no reader reads it: nothing shown changes) | not asked from G; B2 leaves the stored keys (they are grouped) |
| A DocumentID two rows share | 2 pairs (1 / 1 / 0 / 0) | nothing changes; a doctor count is optional (Data, not built unless asked) |
| MIME, read errors | every file | the format by its first bytes; a refusal's sentence as `read_error` (J2) |

**PNG (26: photo_index 25, harbour_parkrun 1) and TIFF (17, photo_index), read whole**

| Case | Live count | Library (P1) |
|---|---|---|
| PNG XMP in an iTXt `XML:com.adobe.xmp` chunk before IDAT, not compressed, its packet ending `<?xpacket end='r'?>` (26 of 26, counted 2026-12-06; ExifTool lays `end='r'` in every PNG it writes, no read-only mark: a read takes it, an edit takes it and keeps its letter, P1 cut 2a) | 26 of 26 | read and written by `xmp_packet`, the chunk's CRC laid |
| PNG EXIF in an eXIf chunk, holding YCbCrPositioning (0x0213) and XPKeywords (0x9C9E) alone, 96 to 184 bytes (14 / 7 / 3 of 96 / 154 / 184, counted 2026-12-06) | 24 | read by `containers.exif_tiff`; Orientation and dates written into it, an Exif IFD made in it for a date (0 of the 24 hold one: `exif_block._made`, as ExifTool's write makes one) |
| PNG IPTC in a zTXt `Raw profile type iptc` chunk (8BIM in hex, deflated) | 24 | read and written, every copy a write names: a PNG's write is the library's rewrite, never a patch, and leaves no copy stale (`field_values.left_as_they_were` answers `()`) |
| PNG with a C2PA box (caBX) | 1 | copied byte for byte |
| TIFF, little-endian, one IFD, XMP in tag 700, an Exif IFD, XPComment, Rating, Orientation; SubIFDs in 4; XPKeywords in 5; no IPTC (no IPTC-NAA 33723, no Photoshop 34377), IFD0 and every value it points at before the first strip (17 of 17, counted 2026-12-06); ExifTool's write of a keyword, a caption or a title lays IPTC-NAA (33723, LONG) | 17 of 17 | IFD0 and the Exif IFD read; a write appends each new value and repoints its entry, every strip and SubIFD where it is |
| A turn of a PNG with no eXIf | 2 | refused with a sentence: a turn makes no segment in a PNG |
| A PNG or TIFF write's picture | 43 | compared and moved as a JPEG's is: a PNG's first IDAT to its end, a TIFF's strips' bytes (open item 2) |

**Clips (3,095: photo_index 2,927, youth-orchestra 159, ridge-track 5, dance_school 4; every one .mp4, .mov or .m4v; recounted by the C1 census, 2026-12-06, section 4)**

| Case | Live count | Library (C1, Media) |
|---|---|---|
| XMP (uuid box or moov/udta XMP_) | one top-level uuid packet in each of the 3,094 read (53 with no xpacket wrapper); udta XMP_ 0 | read by the patch's own walk (`in_place.packet_held`, built) through `xmp_packet` |
| QuickTime CreateDate, the track and media dates | 3,095 | the header walk (built) |
| Apple's keys (moov/meta, handler `mdta`: keys + ilst; make, model, creationdate, ISO 6709 location) | moov/meta in 1,415 clips (Apple's make and model keys 721, Android's 527, creationdate 13, location 7); QuickTime:Make/Model 746 rows, QuickTime:CreationDate 13 | `CONTAINERS` (containers.py :36) walks moov's children udta and trak only: C1 adds moov/meta and reads the keys' numbered items |
| QuickTime's user data items in udta (0xA9 xyz GPS, mak, mod, day) | xyz 86, day 205, mak 3, mod 3; Adobe's TIM/TSC/TSZ 93 | C1 reads udta's items beside its meta (today only `udta/meta/ilst` is walked) |
| QuickTime Title | 2,687 rows (ilst's ©nam 2,687) | the title the patch frees and gives back (built for writes); read from ilst's item or udta's (c)nam (C1; udta's 0 live, as ffmpeg titles a .mov) |
| The camera's EXIF inside a clip | EXIF:Make 987 rows (254 with no QuickTime copy), a lens 647; boxes: moov/udta/CNTH holding CNDA (Exif) 920, moov/udta/MVTG 42, Canon's moov/uuid holding CNTH 25 (named by the C1 census) | CNTH/CNDA is a JPEG holding Exif: read by J1's `exif_block` arm; MVTG is a bare IFD, no TIFF header: the same IFD walker given a start and a byte order; Canon's moov/uuid CNTH as udta's |
| GPS | 98 rows; boxes: udta xyz 86, ilst's xyz 5, the keys' location 7 | the location key, udta's xyz or ilst's xyz (ISO 6709) answered as signed decimals |
| Windows Tags (Xtra, `Microsoft:Category`) | asked by a clip save's read of its before; written by the patch | `containers.Video.xtra` (built) |
| A clip of 4 GB or more | 3 (photo_index) | read and patched as any clip: the patch refuses only a free box of 4 GB or more (0; clip_patch.py :38) |
| An old format (.wmv, .mpg, .avi, .mod) | 0 rows; user action: a folder holding one added, then Convert | refused with one sentence, no reader (owner, 2026-12-07: decision 4 dropped, DECISIONS 2026-12-07); Convert carries none of its fields (C1 cut 2b) |

**Neither**: WebP (0 rows, an indexable type) and HEIC (0, not indexable): a WebP's fields are refused with a sentence,
its row recorded with it as read_error; no branch for either.

## 4. Stages (each one merge, about 1,200 added lines or fewer, the trunk whole after each)

Order: L0a (done), L0b, R, L0c, T1, M, B1, K, K1 (docs/plans/clip-identity.md), G, B2, J1, J2, J3a, J3b, J3c, P1, C1, X. JPEG first, then PNG and TIFF,
clips last (Q6/Q7). B1 and B2 are one-offs the owner runs; no stage after them waits on their `--apply`. None is urgent
(DECISIONS 2026-11-26). **Every gate is the corpus**: `tests/corpus.py`'s items, the conformance suite (section 5) and
the scenario files a stage names, under replay, plus one `--real-exiftool` run for every J stage and any other stage
that changes code shaping ExifTool's commands or the oracle's items (CLAUDE.md). The live libraries are census inputs: a
stage's brief counts, read-only, the shapes it meets and turns each into a corpus item, a real file's layout captured as
a fixture where the shape matters (its texts replaced by fictional values of the same length). A sandbox copy checked
before an install (`metadata-check`) is the owner's option, never a merge gate. Each stage names what it deletes; a
stage that moves a format deletes ExifTool's arm for it in the same merge or the one after.

**L0a. One face for the reads: DONE** (section 0).

**L0b. One face for the writes** (Files; about 300 added lines). `Fields.read_one`, `write`, `read_back`, `together`,
`ready_to_write`, `left_as_they_were`; every write site opens `Fields` (file_changes :463, :1750, :1938, :2044,
file_only :92, tagging :284, bake_after_index :149, convert :344, :559, :659, metadata_check :323);
`file_changes.read_whole` and `field_values.session` (as a public name) deleted with their importers; the hand wraps of
`StaysDead` become `together()` (file_changes :467, the settle :1751, bake_after_index :150); the session rule's ALLOWED
list emptied. The brief lists the callers whose one session spans several operations and what each keeps: tagging :284
(a save's read, the caption check, then `write_fields` given its `Fields`: `together()` ends at the write),
bake_after_index :149 (one `together()` a run: a share away ends the run at that folder, as `baked.stalled or et.dead`
does today), file_changes :463 (one a journaled write); Convert opens one `Fields` per operation (the read at :344, the
read-back at :559, the settle at :659), never one across ffmpeg. "ExifTool will not start" joins the F3 file
`tests/test_bulk_edits_stalled_exiftool.py` as `AnExifToolThatWillNotStart.test_the_change_is_refused_before_its_record`:
`ready_to_write` refuses the whole change, nothing journaled.
`IdentityWriter` stays inside field_values until M. Contract row 70; worker charter; INVARIANTS :20. Gate: the suite
under replay and one `--real-exiftool` run; the new scenario fails on the old code and passes. Rollback: a revert.

**R. A read that fails never empties a row** (Files and Data; about 150 added lines; owner's decision 2). Today
`Fields.whole` stamps every failed read with an empty record (field_values.py :332-334) and `store.photos.record_indexed`
(store/photos.py :572-581) writes its empty tags, captions and raw_metadata over the row's. From R: `whole` asks one
bounded open of a file whose read failed; held by another program (`lock_owners.looks_held`) or not answering, the file
is UNREAD (no stamp; `metadata.HELD`, a new reason beside NOT_ANSWERED, NO_STAT, NOT_STARTED), read at the next index;
else it is a lasting failure, stamped, its sentence in the index's log (the row has no read_error column; no migration).
`services/search._record` passes `read_error` to `record_indexed`, which then keeps the row's tags, captions and
raw_metadata (and builds the derived rows, people and face names from the kept tags); a new row with a lasting failure
is recorded empty, as today. What the owner sees: a photo open in an editor while the index runs keeps its tags and is
read next time. Gate: a scenario test in the F6 file (a held file and a refused file each keep their row's fields;
fails on the old code), the conformance case "a file held open by another program" (T1 adds it to step 3). Contract
row 50. Rollback: a revert.

**L0c. `et` and `exiftool_path` collapsed into `fields`** (Files and integration; deletion only, Q9, never over budget).
The 26 functions outside field_values taking `et` and the 85 taking `exiftool_path` take one parameter `fields`, a
`Fields` opened per operation by the service that starts it or by the entry point through `runtime.fields(library)`.
Never a long-lived `Fields` on the Runtime. `scripts/clear_duplicate_captions.py` (:105 `runtime.exiftool`) is deleted
first, with its line `clear_duplicate_captions: dry run 0 left`, or the brief names it among the callers. Before T1 and
M, so neither is written against a parameter about to go. Gate: the suite; the diff adds no line beyond the rename.
Rollback: a revert.

**T1. One corpus and one conformance suite** (Files; about 700 added lines, measured before it merges; about 45
granular tests lifted and deleted, about 800 lines: section 5). Scenario F12, added to `tests/owners.py` SCENARIOS and
the Files charter's `Scenario ids:` line in the same commit (`tests/test_the_test_map.py`). Written against `Fields`, so
every later stage is judged by the same suite with nothing changed but what answers behind the face; the oracle is
ExifTool, replayed, real under `--real-exiftool`. Every conformance write is deterministic (the mint seeded under replay,
`exiftool_replay.seeded_mint`). Before M, whose gate is its step 2 for a mint. Gate: green under replay and
`--real-exiftool`; a measured fast-tier time, baseline first, read from a second run. Rollback: a revert (tests only).

**M. The mint as a field of the index's bake** (Files and Data; about 300 added lines, more deleted; Q5, owner's
decision 1). The mint is planned by `bake_after_index._planned`, never by `baking.plan_photo`: for a photo decoded in
full that holds no DocumentID, `XMP-xmpMM:DocumentID` is added to its final plan once, after its second `photo.plan`
(`_planned` plans a photo twice, :223-225), so a `PhotoAt` is minted once. The bake's read (`FolderRead`) asks
DocumentID beside `bake.WRITTEN`. A photo the bake writes anyway (`ToBake`) gets the id in that write whether or not the
index recorded it this run (DECISIONS 2026-11-27: no write and no decode more; as first built, a photo a stopped bake
left was baked by the next index, which handed it nothing, and never minted). A photo whose bake is `Current` and holds
no id, not recorded this run (`handed`, decoded by the index), is NOT minted: a write for the id alone is B1's. A photo
recorded this run whose bake is `Current` is planned with the id alone (a current bake is
never rewritten: DECISIONS 2026-10-27). The bake's follower (`baking.follower`) cannot give it its fingerprint row (it
puts one only from a Fingerprint written), so the row comes after the write, from the write's report (done or held
already, at the stamp it recorded; or failed on a read-only file), by `_adopt`; a write that failed or never ran (a
share stalled, a kill before its plan) leaves it owed. As first built the row came before the write, and such a stop
left the photo with a row, no id and nothing owed. The write is the folder's internal change under `baking.INDEX_OPERATION` alone (`file_journal.INTERNAL`: one
change a folder, in no History, never undone), recorded by `follow_fields` (`DOCUMENT_ID_KEYS` -> `document_id`),
carried over a done rename by `_follow_rename`; no other operation journals an identity (the undo matrix's `a_bake`,
which journals a bake under the retired `baking.OPERATION`, writes none). The mint's rules move with it: never into a
photo that did not decode in full; and nothing, neither its bake nor its id, into one whose tail is zeros (#407:
`images.incomplete`, the one rule, of the zeros the photo's decode counted -- the index's, handed beside its digest,
or the bake's own -- asked of every photo the bake would write, `_incomplete`; as built, asked only of a photo to
mint, it let that photo's bake through, and the tail was read again). M does not need the own writer's growth path: `fields.EDITED_AS` gains `XMP-xmpMM:DocumentID`, so a
mint alone patches where XMP has room, else ExifTool's rewrite as today until J3a; a mint beside the bake's fields is
part of the bake's write (ExifTool's rewrite until J3c). Deletes `IdentityWriter`, `ensure_document_id`,
`OutsideWrites` with `file_journal.renamed_fingerprints`, `_read_again` and `given`, the index loop's `give`, INVARIANTS
exception (1), the CLI's `field_values` and `refresh_rows` imports (PROGRAMS_TODAY 6 -> 5). Behaviour changes, named
for the owner: the mint is written after the folder's batches are recorded, inside the bake; an index with
`--skip-faces` mints nothing; a photo the bake cannot plan is minted when it can be; a photo ending in zeros gets
neither its bake nor its id, and is counted on the bake's line as a possibly incomplete copy. Before
it merges: a read-only dry count of the photos it would mint per library, told the owner (Q5's condition, a census).
Gate: conformance step 2 for a mint; `tests/test_a_rename_stopped_part_way.py` (`AnIdentityTheIndexGivesTheRenamedPhotos`,
faces stood in); `tests/test_no_writes_to_damaged_photos.py` re-pointed at the bake; `tests/test_photo_identity.py`
re-keyed; `a_bake` asserts no DocumentID journaled. Contract rows 1 and 16. Rollback: a revert (the mints are ordinary
DocumentIDs).

**B1. One-off: mint the photos with no DocumentID** (Files and Data; a `scripts/` program, about 150 lines, deleted at 0
left; owner's decision 1). Live: 56,272 photo_index photos (56,254 JPEG, 1 PNG, 17 TIFF), 0 in the other three. Cause
unknown; likely photos indexed before the mint of 2026-09-21 and never read again since. Steady state: a photo added or
changed after M is minted by M's bake, no command run. The script calls M's service (the folder's bake write under
`INDEX_OPERATION`, the photo decoded in full and its tail checked, as M asks of a recorded photo), never a copy: dry run
by default (per library, per folder: how many it would mint, how many refused as not decoding), a backup, `--apply`
through the CLI (a long run: hours of decoding), the owner's go-ahead after the dry run's counts; a PNG or TIFF by
ExifTool's rewrite until P1, as M's mint of one is. Deleted when its dry run says 0 left. Gate: a scenario test on a
corpus library (a photo with no id minted once; a second run mints nothing). Rollback: none needed (ordinary ids).

**G. Grouped names only; location and LensID dropped** (Data and Files; about 200 added lines, more deleted; ONE-WAY,
decided: Q3, Q4, Q8, owner's decision 3). ExifTool is asked grouped names only, raw_metadata records what it answers,
and every reader reads grouped names only, in one branch. `METADATA_FIELDS` becomes the grouped names the readers read
and those held for the owner (XMP:Rating, EXIF:Rating; Composite:GPSLatitude/GPSLongitude), and gains by name what a
bare ask brought that a reader reads: XMP:CreateDate (DATE_TAKEN_FIELDS, CLIP_XMP_DATE_FIELDS), XMP:Make, XMP:Model,
XMP:LensMake, and the clip's QuickTime:CreateDate (2,930), QuickTime:Title (2,623), QuickTime:Make and QuickTime:Model
(746 rows; 13 clips whose camera only they name), QuickTime:LensModel (5), with QuickTime:CreationDate (13) as today;
the brief counts each. The readers lose their bare names: TITLE_COPIES ("Title", "ObjectName"), DESCRIPTION_COPIES
("Description", "Caption-Abstract"), HIERARCHY_FIELDS ("HierarchicalSubject"), DATE_TAKEN_FIELDS ("DateTimeOriginal",
"CreateDate"), photo_meta's MAKE/MODEL/LENS/LENS_ID/LENS_MAKE_FIELDS (search_index.GEAR_FIELDS with them), which gain
QuickTime:Make/Model/LensModel; `fields.scan_reads` reads its group's name alone. A guard: no reader list names a field
without its group. Location (3 rows) and Composite:LensID / LensID leave. Deletes `structured`'s bare loop, the bare
branches of `follow_fields` and `record_keyword_fields`, `also` + `records` (Smart Rename and the caption check answer
by field), and the clip rule at core/fields.py :121 and :247-249. `tests/photo_rows.py`'s docstring (#247) inverts: a
read records grouped names only. The brief checks what `tests/test_a_clip_converted.py` asserts of an old clip's row
title (a .wmv's ASF title and an .avi's RIFF title come today through the bare "Title"; 0 live rows): the assertion is
restated, no name asked for it. What the owner sees: nothing, but 6 photos' lens (Q4). Counted on every row: under
grouped names no photo's date, title, caption, hierarchy, identity or camera changes, a clip's date is its clip rule's.
Gate: conformance step 1 (the whole record's keys are the grouped list); `tests/test_tag_writes_keep_the_index_true.py`;
a scenario test that a clip's camera, title and date read the same from a row read under G. Rollback: a revert (rows
read under G read the same by every reader, before and after).

**B2. One-off: strip the bare keys from the stored rows** (DONE 2026-11-29: the owner ran `--apply` on the four libraries, 8,807 / 2,169 / 1,305 / 1,284 rows, changes 15084-15114, 1963-1964, 1250, 92; a second dry run said 0 left; the script and its service deleted, `strip_bare_keys: dry run 0 left`; the journal kind is in `journal.RETIRED`) (Data; a `scripts/` program, about 100 lines, deleted at 0
left; owner's decision 3). Live: 10,423 rows (5,665 / 2,169 / 1,305 / 1,284). Steady state: G's recorders record
grouped names only, so no row gains a bare key again, no command run. Rows only, no photo file touched: each row's
raw_metadata rewritten without its keys that hold no group, through the store's writer of the column (the Data owner's
brief names it, never a second spelling of the rule: G's `metadata.raw_metadata`), in one transaction a batch. Dry run
by default (per library: rows and keys it would strip, and that no grouped key changes), a backup, `--apply`, the
owner's go-ahead. `inspect._by_field` went early, with a6dbe109, not in the deletion merge: `photo_against_file` compares by grouped name, and a bare key is only `only_in_row`. B2's live row count is 13,565 (8,807 / 2,169 / 1,305 / 1,284), not 10,423, because `raw_metadata` also drops grouped keys no reader reads (findings pending B-1). Gate: a scenario test on a corpus library
(a row with bare keys stripped, its grouped keys equal; a second run strips nothing). Rollback: the backup.
B2 notes (the G review, 2026-11-29; findings #3555, #3553, #3554): the rule is `metadata.raw_metadata`, NOT "keys that hold no group": that would strip `SourceFile` (every row, 65,134 of 65,134; `store/roots.py` `_source` rewrites it at a root's move) and scan_reads keys; `raw_metadata` keeps those and strips Composite:LensID (1,731 / 1,412 / 1,280 / 2 rows), the location (3) and TagPup:ReadGeneration. The dry run's check is "no grouped key changes"; its count drifts (a page save's read-back drops a row's bare keys, a bulk tag keeps them). Run with TagPup closed and the pre-G installed copy gone (its `structured` writes bare keys back). Its rewrite refreshes the gear index of the 6 photos that lose their lens (`search_index.refresh` runs in a writer's transaction). F15's `older_shape` row is its fixture.

**J1. The JPEG reader** (Files; about 650 added lines; no product caller until J2: one feature cut in two for the
budget, the conformance suite its caller in between). `segment_edits.held(layout, header, wanted)` over the three block
modules' read arms, which gain EXIF Make/Model (IFD0 0x010F/0x0110), LensModel/LensMake (0xA434/0xA433), Rating
(0x4746), the GPS IFD (0x8825), XMP xmp:Rating, exifEX:LensModel/LensMake, tiff:Make/Model; a record in `Fields.whole`'s
shape (grouped names, SourceFile). The lens in XMP is CIPA's exifEX namespace, not aux:Lens: ExifTool 13.59 answers
XMP:LensModel and XMP:LensMake from exifEX alone, and aux:Lens under XMP-aux:Lens, a name no field reads (counted on the
J1 probe, 2026-11-29). The IFD walker takes a start and a byte order (C1 reuses it for a clip's MVTG). Not the bake
fields, not extended XMP (J2). The `containers.read` guard. Gate: conformance step 1 for every JPEG item; a census item
per shape it reads (section 3); `--real-exiftool`. Measures (told the owner only as counted, baseline first): ms a photo
against ExifTool batched (2026-11-03: 23 against 28; counted 2026-11-29, 500 seeded-random photo_index JPEGs in place: ExifTool batched 74.8 then 119.7 ms a photo, the own reader 39.0 then 47.5, 483 of the 484 it answered equal to ExifTool's whole read, 16 refused, 0 failed). Rollback: a revert.

**J2. JPEG reads are the library's** (Files; about 600 added lines; deletes ExifTool's JPEG read arm). The bake's fields
(XMP-tagpup values and Bags, mwg-rs:RegionInfo to the structure `bake.region_text` canonicalises), extended XMP joined
by its GUID (the GUID/MD5 arm of section 3), the IFD0 packet, the two-XMP refusal, every layout of
section 3's JPEG table read, MIME by the first bytes, the refusal sentences (section 6). Then every `Fields` read of a
JPEG (`read`, `read_one`, `whole`, `read_back`) is the library's: the plan's read, the undo's check, the settle, Smart
Rename, relink, a look, the bake's `FolderRead`, the index's whole read. A JPEG it cannot read is Unreadable with its
sentence, never ExifTool's: in a journaled write its refusal lands in the reply's `conflicts` ("could not be read: "
and the sentence, file_changes.py :1202-1205), the photo as it was. With it, `xmp_packet.checked` (Q10), and the
read-back of a JPEG is the library's (A+C). Deletes the JPEG arm of `read` over ExifTool, for JPEG only (PNG, TIFF
and clips keep theirs until P1/C1), `BAKE_PARAMS` for JPEG, the MIME filter. What the owner sees: a save of a JPEG that is patched starts no ExifTool; one that needs a rewrite still
does (J3a). Gate: conformance steps 1-4 for every JPEG item; `tests/test_an_index_reads_a_bake.py`,
`tests/test_a_bake_is_planned_from_the_library.py`, `tests/test_a_file_holds_what_exiftool_kept.py` with the oracle on;
a packet failing the check writes no byte; `--real-exiftool`. Rollback: a revert (reads only). J2 reads the 225 rdf-root packets and the 7 unfollowed EXIF blocks, never refuses them (section 3); one decision in its brief, made once for the 3 IPTC blocks too: a block the reader cannot take refuses the file, or its fields are left out with a `read_error`, ExifTool's way.

**J3a. The JPEG rewrite** (Files; about 700 added lines). `segment_edits.new_file`: a whole-file rewrite beside the photo,
compared by the picture check and moved, never over the photo: a segment grown (XMP padded as ExifTool pads it, EXIF
grown by appending, IPTC grown), a segment or an entry made where the photo has none (a date or a turn the EXIF lacks),
every copy refreshed, IPTC's charset rule, MPF offsets kept or adjusted, every other segment and every byte from the
first scan copied. The new file is written through one bounded call (`shares.bounded`, as `_landed`'s check is): a share
that hangs leaves the photo as it was and a part-written scratch beside it under the scratch name (`<photo>_exiftool_tmp`,
#2180), which `file_changes.removed_scratch` settles (one younger than `SCRATCH_STALE`, file_changes.py :1119, is left
and the owner told to try again; an older one removed); the brief names `SCRATCH_STALE` (today ExifTool's
`DEFAULT_TIMEOUT`: J3a gives it its own value) and the watcher's rename-onto-a-photo rule (jobs/watching.py :434) as
readers of the writer's convention. It takes every JPEG write of the fields `EDITED_AS` names that the patch does not
fit, every write given no `saving` (`file_only`), and an XMP segment holding no packet. The layouts J3b takes and the
bake's fields (J3c) stay ExifTool's rewrite until their stage, decided by the header's layout and the fields named
before any write. Gate: conformance step 2 for every JPEG item and operation (picture bytes equal, every non-target
segment byte-equal, idempotent); `tests/test_a_file_holds_what_exiftool_kept.py`; the crash scenarios
(`tests/test_a_photo_written_by_its_own_editors.py`); a share that hangs mid-rewrite (the scratch settled);
`--real-exiftool`. Rollback: a revert.

*J3a as built (2026-11-30), cut at the rewrite of what the photo already has; its census the input of J3a-2.*
`segment_edits.new_file` grows a segment, makes an IPTC block, gives a NUL XMP segment a blank packet and moves the
MPF's offsets; it makes no EXIF entry and no segment but IPTC. **J3a-2** (the next branch) makes what the census
finds: an IFD0 entry (Orientation for a turn, 21,605; ImageDescription / XPComment for a caption set, 2). Stay
ExifTool's rewrite (the main session, 2026-11-30): the 3 photos with no EXIF segment (the 225 rdf-root packets are no longer ExifTool's rewrite for any field: J3c's editor keeps their root, DECISIONS 2026-12-01). An
XPKeywords or DateTimeOriginal entry to make, and an XMP segment to make, are 0 in the census: J3a-2 builds them only
with a live count or the user action that makes one. A block an editor
built that does not read back is `Refused`, never rewritten (Q10, `Refusal(fault=True)`).

*J3a-2 as built (2026-11-30).* `exif_block` makes an IFD0 entry where data follows IFD0's table by moving the table
whole to where a new value goes (the slack, else the block's end grown), its old bytes zeroed: the TIFF header's offset
of IFD0 is the one pointer changed, every other IFD, value, MakerNote, thumbnail and MPF offset left where it was, so no
offset is repointed; the read-back and the walk of `_kept` check it. A turn of a photo holding no Orientation, and a
caption rewritten into one holding no ImageDescription or XPComment, are the library's rewrite (a patch where the
slack holds the moved table). An Exif IFD entry to make (DateTimeOriginal, 0 in the census) stays refused, ExifTool's
rewrite; an XPKeywords entry is IFD0's, made by the same move, no branch of its own. Corpus items `no_orientation`
(a turn, a mirror, a caption) and `maker_note_no_orientation` (a turn beside a moved Canon note); the conformance suite
now also holds the library's rewrite to no new ExifTool warning, as it held the patch.

Census of every JPEG of the four libraries (read-only, the branch's code, counted 2026-11-30): 62,137 read
(photo_index 57,392, ridge-track 2,181, dance_school 1,256 of 1,280 (24 unreadable), harbour_parkrun 1,308). Each operation
planned as the app plans it (`tagging._keywords_plan` over the tags held, `fields.caption_fields`,
`photos.date_shift_plan(90)`, `photos.rotate_plan("right")`) and given to `new_header`, then `new_file`:

| Writer, and why | keyword added | last keyword off | keywords cleared | caption set | caption cleared | Date Taken shifted | turned right |
|---|---|---|---|---|---|---|---|
| the patch in place | 59,135 | 55,538 | 55,336 | 59,143 | 13,746 | 59,375 | 37,592 |
| **the library's rewrite** | 6 | 1,874 | 1,880 | 4 | 41 | 0 | 3 |
| nothing to write | 0 | 1,764 | 1,764 | 0 | 48,176 | 53 | 0 |
| refused, a block at fault | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **ExifTool's rewrite**, all reasons | 2,996 | 2,961 | 3,157 | 2,990 | 174 | 2,709 | 24,542 |
| - an IFD0 entry to make (J3a-2) | 0 | 0 | 0 | 2 | 0 | 0 | 21,605 |
| - no EXIF segment (stays ExifTool's) | 0 | 0 | 0 | 0 | 0 | 0 | 3 |
| - an rdf-root packet, no x:xmpmeta (stays ExifTool's) | 225 | 225 | 225 | 225 | 0 | 0 | 225 |
| - XMP over its 64 KB segment (J3b's split) | 69 | 37 | 0 | 61 | 0 | 0 | 0 |
| - EXIF over its 64 KB segment | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| - an XMP packet in IFD0 (J3b) | 39 | 39 | 39 | 39 | 35 | 39 | 39 |
| - an EXIF block not followed (the editor refuses) | 0 | 0 | 7 | 0 | 7 | 7 | 7 |
| - an IPTC block with bytes no whole dataset (J3b) | 0 | 27 | 250 | 0 | 9 | 0 | 0 |
| - an IPTC 1:90 that is not one UTF-8 marker | 0 | 0 | 3 | 0 | 0 | 0 | 0 |
| - extended XMP (J3b) | 2,583 | 2,558 | 2,558 | 2,583 | 58 | 2,583 | 2,583 |
| - two EXIF segments (J3b) | 73 | 73 | 73 | 73 | 64 | 73 | 73 |
| - two APP13 segments (J3b) | 5 | 0 | 0 | 5 | 0 | 5 | 5 |
| - APP13 bytes after its last resource (J3b) | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| - an APP13 resource not 8BIM (J3b) | 1 | 1 | 1 | 1 | 0 | 1 | 1 |

The turn's entry to make, by library: 16,967 / 2,092 / 1,249 / 1,297 (photo_index / ridge-track / dance_school /
harbour_parkrun); the 3 photos with no EXIF are harbour_parkrun's. A keyword write made no XPKeywords entry and a date
shift no DateTimeOriginal (a shift moves only the dates a photo holds; a Date Taken set on a photo holding none is no
operation the census ran). An EXIF copy over 64 KB is 0 in every operation, so the stale-copy answer section 3 gives it
is not built (no instance). The census script is the worker's scratch (`census.py`), not merged.

**J3b. The JPEG layouts** (Files; about 600 added lines). Extended XMP kept on an edit of the main packet, a packet over
a segment split (`xmp_packet.split`: GUID, MD5, chunk offsets); the IFD0 packet written with APP1's; two APP13 read and
written as the oracle reads them; two EXIF, the first written and the second kept; bytes after the last 8BIM, and an IPTC block's unreadable tail, kept. Gate: a corpus item for each, laid from a
census class, conformance step 2; `--real-exiftool`. Rollback: a revert.

*J3b as built (2026-11-30), cut at the layouts the editors keep; a packet's split and the IFD0 packet are J3b-2.*
An extended XMP is kept byte for byte and the main packet patched or rewritten (`segment_edits._extension_kept`); a
write naming a property the extension holds stays ExifTool's. Two EXIF segments are each given the write, as
ExifTool's write gives each (not "the first written and the second kept": ExifTool's read answers the later copy, so
both must hold the value); the read stays on the first, no live later copy differing in a name read. Of two APP13 the
one holding the IPTC block is edited and the other kept byte for byte, taken when their bodies, joined after their
heads as ExifTool's read joins them, walk whole (`in_place._app13_kept`, `containers.joined_resources`): every live
one is Photoshop's split, a thumbnail cut where the first segment ends, whose head the edit keeps at that segment's
end. The IPTC editor keeps where they were a resource not 8BIM (PHUT), bytes after the last resource, bytes after
the last whole dataset (ExifTool's write drops these; its read stops at them, so both read alike), and a 1:90 held
twice. Corpus items: extension_reordered (now written), extension_holds_subject, two_exif, two_app13 (laid as the
split), iptc_tail, iptc_utf8_marked_twice, app13_phut, app13_stray.

Census of every JPEG of the four libraries (read-only, the branch's code, counted 2026-11-30; read 57,392 / 2,181 /
1,256 of 1,280 / 1,308, photo_index / ridge-track / dance_school / harbour_parkrun):

| Layout | photo_index / ridge-track / dance_school / harbour_parkrun | Writer now |
|---|---|---|
| extended XMP | 2,489 / 85 / 7 / 5 | the library's (main packet); its extension holding a property a write names 0 / 0 / 0 / 0 |
| two EXIF segments | 73 / 0 / 0 / 0, every pair adjacent | the library's (each written); a later copy differing in a name read: 0 (52 byte for byte alike) |
| two APP13 segments | 0 / 2 / 0 / 3, every pair adjacent, each a thumbnail split across them | the library's |
| APP13 bytes after its last resource | 1 / 2 / 0 / 3 (5 of them the split's) | the library's (the one alone, a 0x0421 cut short, ExifTool's write refuses) |
| an APP13 resource not 8BIM (PHUT) | 1 / 0 / 0 / 0 | the library's |
| IPTC bytes after the last whole dataset | 251 / 0 / 0 / 0, every one 25 NUL bytes then 7 whole datasets (1:90 UTF-8 marker, 2:80 By-line, 2:120 Caption-Abstract ...) that no reader reads (ExifTool: "Bad IPTC data tag", marker 0x0); none a dataset cut short | the library's |
| IPTC 1:90 held twice, each the UTF-8 marker | 3 / 0 / 0 / 0 | the library's |
| **J3b-2**: an XMP packet over its 64 KB segment (the split) | 69 / 37 / 61 operations (keyword added / last keyword off / caption set) of the J3a census | the library's (J3b-2 as built) |
| **J3b-2**: an XMP packet in IFD0 (0x02BC) | 39 / 0 / 0 / 0 | the library's (J3b-2 as built) |
| an EXIF block the walk cannot follow | 7 / 0 / 0 / 0 | ExifTool's until J3c |

A sample of copies of live photos of each built class (25 of two EXIF, of extended XMP and of IPTC tails; every
two-APP13, APP13-stray, PHUT and 1:90-twice photo), each of metadata_check's operations written by ExifTool's rewrite
and by the library, compared by `metadata_check._Run` (segments outside metadata and the picture, the fields read
back, ExifTool's whole read tag for tag, its validation): the library's patch or rewrite on every operation, no
difference but the MPF second image's offset of extended-XMP photos, which ExifTool's rewrite moves with the header's
length and the patch keeps (80 operations); the one photo ExifTool's write refuses written by the library alone.

*J3b-2 as built (2026-11-30).* Cut 1: a packet grown past its segment is laid as ExifTool's write lays one
(`xmp_packet.split`: its padding dropped, else whole rdf:Descriptions moved into an extended packet, GUID and MD5 laid;
`parts` and `joined`); a write repeated after a split changes no byte (`_extension_kept`). Cut 2: the XMP packet an
EXIF's IFD0 holds is given the APP1 packet's changes in the same patch or rewrite (`segment_edits._ifd0_packet`,
`exif_block.PACKET` a field, BYTE, edited only where IFD0 holds one), checked as the APP1 packet is; blanks after a
packet's wrapper's end kept by an edit. The plan's premise that ExifTool writes both was wrong: its write leaves the
IFD0 packet as it was, and its read answers that copy's dates and orientation, so the library goes beyond it here
(main session, 2026-11-30); F12 reads the IFD0 packet back alone through ExifTool (`-b IFD0:ApplicationNotes`).

Census (read-only, the branch's code, 2026-11-30; read 57,392 / 2,181 / 1,256 of 1,280 / 1,308). IFD0 packets: 39 /
0 / 0 / 0, every one type 1 in IFD0 itself, one EXIF segment, no extension, its EXIF read by the editor, 2-4 KB, none
ExifTool's layout, padding under 100 bytes in 27 (each with blanks after the wrapper's end) and under 2,425 in 12;
holding exif:DateTimeOriginal 24, tiff:Orientation 3, dc:subject 39. APP1 packets of 56 KB or more: 328 / 70 / 22 / 6
(20 / 1 / 0 / 0 beside an extension), every one ExifTool's layout, the largest description TagPup's bake in 334. Each
operation of the J3a census on these two classes (all four libraries):

| Class | keyword added | last keyword off | keywords cleared | caption set | caption cleared | Date Taken shifted | turned right |
|---|---|---|---|---|---|---|---|
| IFD0 packet (39): patch / library's rewrite | 12 / 27 | 19 / 20 | 39 / 0 | 12 / 27 | 35 / 0 (4 nothing) | 29 / 10 | 18 / 21 |
| 56 KB or more (426): patch / library's rewrite | 351 / 70 | 347 / 48 (27 nothing) | 388 / 11 (27 nothing) | 359 / 62 | 26 / 0 (400 nothing) | 426 / 0 | 160 / 266 |
| 56 KB or more: ExifTool's (grown past its segment beside an extension it holds) | 5 | 4 | 0 | 5 | 0 | 0 | 0 |

None of either class is ExifTool's for J3b-2's reasons now (J3a census: 69 / 37 / 61 split operations and 39 IFD0
photos on every operation). Not done in this cut: the sample check on copies of live photos (scripted, not run).

**J3c. The bake's write; ExifTool leaves the JPEG path** (Files; about 500 added lines, more deleted). `xmp_packet` writes
mwg-rs:RegionInfo and TagPup's namespace, so `EDITED_AS` names every field a writer writes; `metadata_check` becomes one
writer (the library) with the oracle's read of each copy before and after. Deletes ExifTool's JPEG write (`_command`,
`_refuse_dropped`, `_dropped`, `NOT_WRITTEN`, `WRITE_OPTIONS`, the `.set_tags(` rule's last instance), replay's write
half, `fake_exiftool`'s JPEG users moved to corpus copies. Gate: conformance step 2 for a bake of 0, 1 and many faces
(enough to force extended XMP); `tests/test_an_index_reads_a_bake.py`, the undo matrix's `a_bake`; `--real-exiftool`.
Rollback: before the deletion merge, a revert of J3c alone restores ExifTool's bake write. What the owner sees: no JPEG
read or write starts ExifTool.

*J3c as built (2026-12-01), cut 1 and cut 2a; cut 2b deletes ExifTool's JPEG write.* Cut 1: `xmp_packet` writes the
bake (TagPup's namespace, MWG's regions), its field names spelled once in `fields.py`, and takes the two layouts
ExifTool's write kept as found (an rdf:RDF root, 225 / 0 / 0 / 0; a main packet with no wrapper beside an extension,
46 / 7 / 0 / 0); a JPEG's bake is the library's alone. Cut 2a: every JPEG write is the library's alone, decided before
any write (`field_values._write`): a patch, else its rewrite, else `Refused(JPEG_NOT_WRITTEN)` with the library's
sentence -- a field no editor writes, a layout `in_place._header_of` refuses, a block an editor refuses, a value it
cannot spell -- nothing written and no ExifTool started (`BAKE_NOT_WRITTEN` folded into it). ExifTool writes a JPEG
only when asked by name (`by_exiftool`, metadata-check's oracle side). `Fields.ready_to_write(paths)` starts none for
JPEGs alone; a change, a settle and an undo pass their files; the index's bake asks before it plans a folder holding a
PNG or a TIFF (42 in 5 folders), a refusal ending the run once, not before its first folder (a folder of JPEGs starts
none). `exif_block` makes what a write needs: an EXIF
segment a photo lacks (`blank(names)`, laid after the APP0 as ExifTool lays one: 0 / 0 / 3 / 0, all APP0, XMP, ICC;
corpus `no_exif`), holding an empty Exif IFD when the write holds a date, and the fields written alone: ExifTool's own
rewrite gives an IFD it makes the tags the standard requires (IFD0's resolution and YCbCrPositioning; the Exif IFD's
ExifVersion, ColorSpace, image size...), so its validation warns of them and metadata-check counts them a difference
(a finding of the branch). A packet naming two rdf:about values, which ExifTool wrote with `-m`, is now refused (0 live,
section 3). The census of every JPEG (2026-12-06) decided the rest: an EXIF segment holding no Exif IFD is 0 in the
four libraries, so no Exif IFD is made in a block another program wrote (a date of one is refused with a sentence);
2,904 (2,903 / 0 / 1 / 0) hold DateTimeOriginal and no CreateDate in an Exif IFD that data follows (the Padding Windows
writes, or DateTimeOriginal's value), so the Exif IFD's table moves as IFD0's does (J3a-2), IFD0's ExifOffset the one
pointer changed (corpus `exif_ifd_padded` and `exif_ifd_date_after`, two captured layouts; `no_taken` an Exif IFD
holding no date, as its 60 / 0 / 3 / 0 are).
Cut 2b, first part (2026-12-06): what ExifTool writes now is a PNG's and a TIFF's fields (43 live, until P1) and a
JPEG's only when asked by name (`by_exiftool`, metadata-check's oracle side); a clip's never. So `_command`,
`_refuse_dropped`, `_dropped`, `NOT_WRITTEN` and `WRITE_OPTIONS` are not dead: they are that write's, and go with P1
and the oracle's write; replay's write half answers the same writes in the tests. The tests that stood a JPEG in for
ExifTool's write (`PATCH_IN_PLACE` off) run on the library's rewrite (`rewritten` declines the patch) or on a real
PNG; the switch's one reader left is `tests/fake_exiftool.py`, whose 19 test files of JPEGs held in a table move to
real JPEGs (the plan's "corpus copies") before the switch goes.

**P1. PNG and TIFF** (Files; about 700 added lines; 43 rows). `containers.Png` (chunks) and `containers.Tiff` (IFD0, the
Exif IFD, XMP in tag 700); reads of every field section 3 names; writes beside (bounded, as J3a's), compared (IDAT,
strips) and moved: a PNG's iTXt packet rewritten with its CRC, its IPTC profile edited by the #2433 rule, its eXIf where
it holds a field; a TIFF's new values appended and their entries repointed. A turn of a PNG with no eXIf refused with a
sentence. Deletes the PNG/TIFF arm of ExifTool's read and write and "a TIFF or PNG is written unchecked" (open item 2).
Gate: a corpus item per class of section 3's PNG/TIFF table, conformance steps 1-4. Rollback: a revert.

P1 cut 1 as built (2026-12-06): the library READS a PNG's and a TIFF's fields; ExifTool still WRITES them until
cut 2. `containers.read` answers `Png` (its chunks to IEND: tEXt, zTXt, iTXt compressed or not, and eXIf read and
CRC-checked, every other chunk passed by its length) and `TiffFile` (its first page's IFDs read by seeking each where it
lies, `walk`'s `pages`: IFD0's next IFD is a later page and is not followed; the values of the tags a read keeps,
`segment_edits.TIFF_KEPT`, and of IPTC-NAA 33723 and Photoshop's 34377 read where they lie, each at most
`TIFF_HEAD_MOST`, and laid again as an EXIF block's TIFF). Their `blocks` give the JPEG read arms an EXIF, an IPTC (a
PNG's ImageMagick profile; a TIFF's IPTC-NAA as one 0x0404 resource, or its Photoshop resources) and an XMP body, read
by `segment_edits.held_in` as a JPEG's `held` (a PNG's two packets joined by `_xmp_held`'s one rule), through
`field_values._own_row` in one open (`in_place.header_held`). A read takes a packet ending `end='r'` (`xmp_packet._END`,
its letter captured); an edit refuses one in its own words (`xmp_packet.READ_ONLY`). Refused with a sentence, the
photo stamped and its row kept: a chunk whose CRC fails (PNG_CRC), a PNG cut short (PNG_CUT), a text chunk that does
not inflate, another raw profile (PNG_PROFILE_UNREAD: exif, xmp, APP1 or 8bim; 0 of the 26 PNGs), a block held twice
and IPTC held in both 33723 and 34377 (TWO_OF: ExifTool keeps the two copies in step; what the library does with two is P1 cut 2's to decide), a TIFF whose IFD or value
lies past its end, is over `TIFF_HEAD_MOST` or is of no TIFF type (TIFF_UNFOLLOWED)
(tests/test_a_png_or_tiff_read_by_the_library.py). No picture byte is read. A later page's field is not read (0 of the
17 TIFFs has a second page, counted 2026-12-06). The switch: the 43 live files read by both (read-only, 2026-12-06,
again after the review round): 43 of 43 alike in every field and bake field, none refused by either, no stored row's
tags or captions changed. Corpus items from real layouts (png_exif_iptc, png_c2pa, tiff_thumbnail_icc, tiff_subifds)
are written by S2 through ExifTool and read back; Pillow's TIFFs (tiff_lzw, tiff_deflate: the picture first;
tiff_pages: a second page) and tiff_photoshop (33723 beside 34377) are READ_ONLY. ExifTool's still: a PNG's and a
TIFF's write and read back (cut 2: its picture check compares IDAT and the strips), a BigTIFF (`II+` / `MM+`) and any
file of no format `containers.format_of` tells, and a clip's read (C1).

P1 cut 2a as built (2026-12-06): the library WRITES a PNG's fields; ExifTool still writes a TIFF's until cut 2b. A
PNG's write is the library's rewrite alone, never a patch (`segment_edits.new_png`, through `field_values._rewritten`):
`containers.Png.held`, the one walk of its field chunks (a read's `blocks` and a write's), gives each block and the
chunk holding it; each edited chunk is replaced where it stands, its CRC laid; a block it lacks is made and laid before
the first IDAT, in ExifTool's order (XMP's iTXt, IPTC's zTXt, eXIf). It writes EVERY copy of a field (`()` stale, as
any rewrite: no XMP-only patch). Its XMP packet closing `end='r'` (26 of 26) is edited as any other, keeping its
letter, its padding reserve `containers.XMP_PADDING_LEAST` (`xmp_packet.READ_ONLY` gone); its IPTC is the IPTC
editor's, laid again as ImageMagick's hex profile as the 24 live ones are; its eXIf the EXIF editor's, which makes an
Exif IFD for a date when it may grow the block (`exif_block._made`: 24 of the 24 live eXIf hold none, ExifTool's write
of a date makes one; one rule for a JPEG and a PNG, `NO_EXIF_IFD` gone). A turn of a PNG holding no eXIf is refused
with its sentence (`segment_edits.PNG_TURN_REFUSED`, in `WRITE_REFUSED`, which `JPEG_NOT_WRITTEN` became: 2 of the 26).
`in_place.rewrite` is the one rewrite writer of a JPEG and a PNG, given splices; `containers.Jpeg.picture` and
`Png.picture` the one picture span (a PNG's: its first IDAT chunk to the file's end, as a JPEG's is its first scan to
its end, so every byte the rewrite copies whole is checked) that the rewrite copies, the picture check compares and the
daily review's CRC reads. `Fields.ready_to_write` starts no ExifTool for JPEGs and PNGs
alone. The proof (2026-12-06, read-only, on copies of the 26 live PNGs: 25 / 0 / 1 / 0, every original unchanged by
hash): each operation written by the library on one copy and by ExifTool on another, both read by the oracle; wrote
26 keyword added, 25 last keyword taken off (1 held it already), 26 person added, 26 caption set, 0 caption cleared (0
hold a caption), 1 Date Taken shifted (25 hold no date), 24 turned and 24 mirrored (2 refused, the two with no eXIf),
26 preserved name set, 26 Date Taken set, and of each writer's caption and date written first, 26 caption cleared and
26 Date Taken shifted: 0 differing, but two named: the one PNG holding a C2PA box, whose EXIF dates after a Date Taken
ExifTool's reader does not read from either writer's copy (both lay the eXIf after the box; the library's reader reads
them), and a caption cleared from ExifTool's caption write on the two PNGs with no eXIf (ExifTool's clear writes
IFD0's YCbCrPositioning into the eXIf it made; the library writes the fields alone, DECISIONS 2026-12-01); the
conformance suite's PNG items (S2.4: no difference allowed) and tests/test_a_png_written_by_the_library.py. Cut 2b
then owned ExifTool's write, a TIFF's alone, and deleted it (below).

P1 cut 2b as built (2026-12-06): the library WRITES a TIFF's fields, and ExifTool writes nothing of the app's. A TIFF's
write is the library's rewrite alone, never a patch (`segment_edits.new_tiff`, through `in_place.rewrite` and
`field_values._rewritten`): its tags edited as an EXIF block's are (`exif_block` on `TiffFile.exif`, an Exif IFD made
for a date where IFD0 points at none), its XMP as IFD0's packet (tag 700, 17 of the 17; made where it holds none), its
IPTC by the IPTC editor, laid where the file holds it. `_tiff_laid` lays each change: a new value no longer than the one
it replaces is written where that one lay, the rest zeroed, else appended at the file's end from an even offset and its
entry repointed; a table keeping its count of entries is rewritten where it lies, one that gains or loses an entry (or
is made) is appended and the pointer at it repointed, the old one left; a replaced value's old bytes are zeroed where
nothing else shares them, so a caption cleared leaves no copy of its text. The strips never move: no strip, tile,
SubIFD or value of a tag no write names is written (ExifTool's rewrite lays the strips anew). Each later page's packet
(`TiffFile.pages`) is given the write's XMP changes, as ExifTool's write gives them (its read answers a property from the
last packet holding it); a chain of pages that loops refuses the file (`TIFF_UNFOLLOWED`: a write would leave the loop
reaching IFD0's old table). Its edit is bounded by what a read follows (`TIFF_MOST`, `containers.TIFF_HEAD_MOST`), not by
a JPEG segment's 64 KB (a bake of 40 faces is about 80 KB; the most faces on a live TIFF is 4). IPTC held in both
IPTC-NAA (33723) and Photoshop's resources (34377), the same datasets, is written to both alike, and one holding neither
is given an IPTC-NAA as ExifTool's write gives one; two that differ are refused (`TIFF_IPTC_DIFFERING`; #3807 decided:
ExifTool keeps the two in step). It writes every copy of a field (no stale, as a PNG's). The picture check and the
daily review read a TIFF's strips or tiles span for span (`TiffFile.picture`: IFD0's in their order, then each SubIFD's;
`containers.picture_of`), the CRC over the spans in order; a TIFF whose strips are not found is refused
(`in_place.NOT_REWRITTEN`). A BigTIFF and a WebP are refused `NOT_REWRITTEN`, never sent to ExifTool (0 of either in any
library, counted 2026-12-06). Gone: `_command`, `_refuse_dropped`, `_dropped`, `NOT_WRITTEN`, `WRITE_OPTIONS`,
`PATCH_IN_PLACE`, `_OnFirstUse`, `_exiftool_written` (ExifTool's rewrite is `_oracle_written`, asked by name alone:
`Fields.write(by_exiftool=True)`), the picture check's "written unchecked" arm, and the corpus test's per-format write
ANSWERS. ExifTool still does: a clip's read until C1, with the ExifTool start in `ready_to_write` kept for a clip's read
back (3,095 clips in the six libraries, counted 2026-12-06); a BigTIFF's and an unknown format's read; and the oracle's
write `_oracle_written`, which `metadata_check` uses, until X. The fake (tests/fake_exiftool.py) still holds its write
hooks, and replay its write half, until the fake's redesign. The proof (2026-12-06, read-only, on copies of the 17 live
TIFFs of photo_index, every original unchanged by sha256): each operation written by the library on one copy and by
ExifTool on another; wrote 17 of 17 for each of keyword added, last keyword taken off, person added, caption set,
caption cleared, Date Taken set, Date Taken shifted, turned right, mirrored and preserved name set; the strips' bytes
unchanged in 17 of 17 by both writers; a second identical save changed 0 bytes in 17 of 17; the own reader read the two
copies alike in every field of every operation; ExifTool's whole read (`metadata_check._tags_differing`) differed only
in StripOffsets (IFD0's; a SubIFD's on one file), where ExifTool's rewrite laid the strips anew and the library left
them where they lay: 7 keyword added, 4 last keyword off, 7 person added, 1 caption set, 4 caption cleared, 0 dated,
0 shifted, 0 turned, 0 mirrored, 1 preserved name set. tests/test_a_tiff_written_by_the_library.py (scenario F12) and
the conformance suite's TIFF items, each written by the library and compared with ExifTool's write.

**C1. Clip reads** (Media, beside Files; about 900 added lines, cut in two at the census's classes if it passes the
budget). First step, before the brief: a full read-only census of the 3,095 clips' boxes (kinds and counts, no paths),
each class a corpus item, the rows section 3 leaves unaccounted named by their box. The clip reader over
`containers.Video`: `CONTAINERS` extended to moov/meta (Apple's `mdta` keys and their numbered ilst items: make, model,
creationdate, ISO 6709 location) and udta's items (0xA9 xyz, mak, mod, day); XMP (the patch's walk), QuickTime dates
(the header walk, built), Title, Xtra; the camera's EXIF from CNTH/CNDA (a JPEG holding Exif: J1's `exif_block` arm)
and MVTG (a bare IFD: J1's walker given a start and a byte order); a .wmv's top-level ASF XMP object (decision 4). The
first-bytes rule stays `containers.FIRST_TYPES`. `_read_headers`' special case becomes the reader's answer. Convert:
`_short_of` (convert.py :554-566) reads the copy back before the original is deleted for good; with the library both
writer and reader (A+C), the independent check of that irreversible step is conformance step 2 for every clip item and
`clip_convert.verified` (ffprobe), and C1's brief says so. Deletes ExifTool's clip read: from here ExifTool reads and
writes nothing in the product. Gate: clip items (moov first and last, uuid XMP, udta XMP_, Xtra, keys, udta items, CNTH,
MVTG, a clip of 4 GB or more, a .wmv with ASF XMP), conformance steps 1 and 3; the clip scenario files (C2, C5, C6) and
`tests/test_a_clip_converted.py`. Rollback: a revert.

*C1 cuts 1b and 2a as built (2026-12-07).* 1b: the clip reader is the index's, a refresh's and a save's read of a MOV, MP4
or M4V, ExifTool asked only a clip's camera until cut 2. 2a: the camera's QuickTime Make and Model and EXIF (CNTH's
CNDA through `segment_edits.held`, MVTG's bare IFD through `held_in`) read by the library and owned by it (3,094 clips
read, 0 differ from their stored rows); ExifTool asked only a clip's IPTC copies until 2b.

*C1 cut 2b-1 as built (2026-12-07).* ExifTool leaves the clip read. A clip is told by its first bytes in the one open of
its read (`in_place.header_held`; `containers.FIELD_FORMATS` holds "clip"), its boxes read by `clip_fields.read` from
the same handle and answered by `clip_fields.row` in `field_values._own_row`, asked none of the copies a clip does not
hold (`fields.asked_of_a_clip`, XMP_ONLY's leaves: IPTC's three, EXIF's XPKeywords, ImageDescription and XPComment;
the real ExifTool's read answers none of the six for any of the 3,094 live clips read, 298 holding a blank
ImageDescription in the camera's EXIF); a field the reader does not read raises in the suite, never ExifTool's.
`ready_to_write` starts no ExifTool for a clip; the conformance suite's EXIFTOOLS is empty. Gone: `_clips_read`,
`_clip_row`, `_clip_read`, `_CLIPS_READ`, `NOT_A_CLIP_READ`, `in_place.clip_held`, `clip_fields.owns`, the clip split
of `_exiftool_read`, `FIRST_TYPES`' skip (every one of the 3,094 live clips read starts with ftyp). An older format (.wmv, .mpg, .mpeg, .avi, .mod) is
`field_values.OldFormat`, "TagPup reads no metadata from this format; convert it to an MP4 first.", and Convert carries
none of its fields but its name (owner, 2026-12-07; D4 dropped; ffmpeg itself may still carry the container's title into the copy). Live, read-only, through the routed read
(`_own_row`, every field of `METADATA_FIELDS`): 3,095 clips (photo_index 2,927, youth-orchestra 159, ridge-track 5, dance_school 4,
harbour_parkrun 0), 3,094 read, 0 differing from their stored raw_metadata, 1 file gone; 0 rows of an old format.
Timing (read-only, the indexer's read, `Fields.whole(bakes=True)`, of 150 clips on the share, trunk 6ab13bef and the
branch alternating, three runs each): trunk 97.1 (cold), 49.1 and 46.8 ms a clip, the branch 15.3, 15.1 and 15.2: no
ExifTool started, no command sent. Convert's independent ExifTool check exists on the test side
(`tests/test_a_clip_converted.py`: the real ExifTool reads the copy before the original is deleted, an .mp4 holding its own
XMP and one the carry writes the XMP of); left for cut 2b-2 and X: the census, that check's move to `tools/`, ExifTool out of
`tagpup/`.

*C1 cut 2b-2 as built (2026-12-07).* The census retired, because `clip_fields` replaces it: a clip added or changed
afterwards is read by `clip_fields` in the one open of its read, no command run. `tagpup/services/clip_census.py`,
`scripts/census_clips.py` and their test gone; the layouts' builder is `tests/clip_layouts.py` (the two clip-field
tests read the 12 classes through it), their guard `tests/test_the_clip_layouts_hold_no_value_of_a_clip.py` (the
leak scan and the dates, #3848; the census-classing test gone with the census). What only the census read of
`clip_fields` went with it: ftyp's brands (ftyp is no longer read), a meta box's offset, size, handler, children and
keys (`Meta` gone: `Held.items` is every item read, of the meta boxes and of udta, in file order), an atom's type,
language, country, place and length (an `Atom` is whether it is in the default language and its text). Left for X:
Convert's ExifTool check's move to `tools/`, ExifTool out of `tagpup/`.

**C1 census (2026-12-06)** (read-only through `db.readonly_uri`, every clip, counts only: `scripts/census_clips.py`
over `tagpup.services.clip_census`, both retired in cut 2b-2; one real clip of each class, its values masked, in
`tests/fixtures/clip_layouts.json`, built back by `tests/clip_layouts.py`).
- Clips: 3,095 rows (photo_index 2,927, youth-orchestra 159, ridge-track 5, dance_school 4, harbour_parkrun 0); 3,094 read, 1 file gone.
  Extensions .mp4 1,918, .mov 1,173, .m4v 3. Major brand qt 1,173, isom 1,271, mp42 635, M4V 9, MSNV 6.
- Top level: moov after mdat 1,055, first 2,039. Orders: ftyp mdat moov uuid 889, ftyp moov free mdat uuid 710, ftyp
  moov mdat free uuid 628, ftyp moov mdat uuid 603, ftyp moov uuid free mdat 64, ftyp free mdat moov uuid 61, ftyp uuid
  mdat moov uuid 59, ftyp uuid free mdat moov uuid 43, ftyp moov uuid mdat 29, ftyp uuid moov free mdat uuid 4, ftyp free
  mdat moov free uuid 3, one with a top-level scmb. Other top-level uuids: d8fec3d6 225, 5ca708fb 53, f27db304 13, PROF
  6, 3241332c 4; no top-level meta.
- moov's children: mvhd 3,094, trak 3,094, udta 2,967, meta 1,415, free 1,003, iods 137, uuid 39. Track handlers vide
  3,094, soun 3,101, tmcd 654, meta 638, text 4. Version 1 headers: mvhd 31, tkhd 63, mdhd 8; 6 clips whose headers are
  all zero, 119 with some zero.
- moov/meta (mdta) keys: com.apple.quicktime.make and .model (utf8) 721 each, rating.user (float32) 708,
  com.android.capture.fps (float32) 654, com.android.manufacturer and .model (utf8) 527 each, com.android.version 151,
  creationdate 13, software 13, location.ISO6709 7, location.accuracy.horizontal 5, full-frame-rate-playback-intent
  (int) 5, photos.originating.signature 3, android.video.temporal_layers_count 2 (a data type not recognised), artwork
  (jpeg) 1, is-montage 1. trak/meta keys: camera.lens_model 5, focal_length.35mm_equivalent 5, camera.identifier 3,
  framereadouttimeinmicroseconds 3.
- udta/meta (mdir) holds an ilst in 2,916: ©nam 2,687 (QuickTime:Title), ©too 849, ©ART 83, ©cmt 23, ©gen 5, ©xyz 5,
  ©day 3, cprt 2, a free item 10; one meta holds two ilst boxes.
- udta's items: ©day 205, ©TIM/©TSC/©TSZ 93 (Adobe's export), ©xyz 86, ©fmt/©inf 42, ©mak/©mod/©swr 3, Xtra 180, CNTH
  920, CNCV 1,116, CNDM 920, MVTG 42, FFMV 42, SDLN/smta/smrd 101, auth 49, stvd 37, vhdr 30, manu/modl/urat 25, chpl 1,
  free 2,084. ©xyz's values (each digit 9): +99.9999-999.9999/ 62, +99.9999-99.9999/ 12, +99.9999+9.9999/ 11,
  +99.9999+999.9999/ 1.
- XMP: exactly one packet in each of the 3,094, always a top-level uuid box; 0 in udta's XMP_, 0 clips with two, no
  .wmv. Its end 'w' 3,041; 53 with no xpacket wrapper at all (each under 2 KB). Sizes under 1 KB 17, under 16 KB 3,074,
  under 64 KB 2, under 1 MB 1. Properties: xmpMM:DocumentID 3,094, dc:subject and lr:hierarchicalSubject 2,926,
  exif:DateTimeOriginal 822, dc:title 295, Adobe's set 93 (xmp:CreateDate, ModifyDate, MetadataDate, tiff:Orientation,
  xmpMM:History, xmpDM:*), creatorAtom and xmpDM:projectRef 46, exif:DateTimeDigitized 44, xmpMM:PreservedFileName 44,
  GCamera 9; 0 of dc:description, xmp:Rating, exif:GPS*, the bake's fields.
- ExifTool's names across all 3,095 rows' raw_metadata: QuickTime:CreateDate 3,095; XMP:DocumentID 3,094;
  XMP:Subject and HierarchicalSubject 2,927; QuickTime:Title 2,687; EXIF:Make, Model, DateTimeOriginal and CreateDate
  987; XMP:DateTimeOriginal 823; QuickTime:Make and Model 746; EXIF:LensModel 647; XMP:Title 274;
  Composite:GPSLatitude and GPSLongitude 98; XMP:CreateDate 93; QuickTime:CreationDate 13; QuickTime:LensModel 5. A
  sample of 368 clips read again by `Fields.whole(bakes=True)` agrees; the save's read of Microsoft:Category 6 and 6; 0
  baked fields.
- Odd shapes: a 64-bit mdat 788; 4 GB or more 3; a zero-filled tail 1 (.mov); a udta of 64 KB or more 976 (CNTH's
  thumbnail); empty boxes: free 716, udta/Xtra 74, udta/meta/ilst 81, wide 22. 0 of: a box of size 0, a tail cut short,
  a box past its parent's end, children that do not parse, two moov or two ftyp, two udta, a key not ASCII.
- Classes (family, the box the camera's make is in, moov's place): qt CNTH moov first 920; mp4 no camera box moov first
  909 (youth-orchestra 18; the 3 .m4v); mp4 Android keys moov last 644 (photo_index 524, youth-orchestra 111, ridge-track 5, dance_school 4); mp4
  no camera box moov last 201; qt no camera box moov last 196; mp4 Adobe ©TIM moov first 93 (youth-orchestra 23); mp4 Android
  keys moov first 49; qt MVTG moov first 42; mp4 CNTH in moov/uuid moov first 25; qt Apple keys moov last 13; qt no
  camera box moov first 1; qt other keys (Apple's montage) moov last 1.
- The rows section 3 left unaccounted, named: the 25 EXIF rows are Canon MP4s whose moov holds a uuid box
  85C0B687-820F-11E0-8111-F4CE462B6A48 holding CNCV, CNDM and CNTH (its CNDA), and CNOP in 18; those 18 are the 18
  EXIF:LensModel rows with no camera box in udta, and their QuickTime:Make and Model come from udta's manu and modl. So
  every EXIF:Make row has its box: CNTH 945 (udta 920, moov/uuid 25) + MVTG 42 = 987. The 98 GPS rows: udta's ©xyz 86
  + ilst's ©xyz 5 + the location key 7. QuickTime:LensModel 5: trak/meta's camera.lens_model.
- MVTG (FujiFilm) is an IFD0 with no TIFF header, 16 bytes into the box's content, little-endian, its offsets counted
  from there; tags 010f 0110 0132 0201 0202 8298 8769 in all 42.
- CNTH (Canon, 945: udta 920, moov/uuid 25) holds one CNDA first, a JPEG holding Exif, and after it: zeros 647, bytes
  that are no boxes (a size of 0 first) 290, a size running past CNTH's end 8 (moov/uuid 7, udta 1). The reader takes
  the first CNDA and nothing after it, and refuses none of the 298 (counted 2026-12-06, read-only, every CNTH).
- The cut into two merges (as built, cut 2 became 2a and 2b: 2a, built 2026-12-07, is the camera's Make and Model and
  EXIF, `owns` flipped to them; 2b is routing by first bytes, ExifTool's clip read deleted, the census retired): (1) ftyp and the brand, XMP from the uuid box (wrapped or not), the header dates, udta/meta's
  ilst (©nam, ©xyz), udta's ©xyz and ©day, Xtra, Apple's and Android's keys under moov/meta, trak/meta's lens key; (2)
  the camera's EXIF: CNTH/CNDA in udta and in Canon's moov/uuid through J1's `exif_block`, MVTG's bare IFD through J1's
  walker given a start and a byte order, udta's manu and modl.

**X. ExifTool leaves the product: COMPLETE (2026-12-07)** (owner's decision 5; built as the cuts X1 to X5 of
docs/plans/metadata-step-x.md, whose "As built" paragraphs are the record). No library names an ExifTool; the
oracle and its session are `tests/oracle.py`, `metadata_check` is `tools/metadata_check.py`, the JPEG segment
census is retired, `pyexiftool` is the tests' requirement, and nothing under `tagpup/` imports it (the guard in
`tests/test_rules_have_one_owner.py`). The scratch suffix `_exiftool_tmp` stays recognised (a constant of the
library's own). DECISIONS 2026-12-07 (THE EXIFTOOL SETTING IS GONE; THE ORACLE AND ITS EXIFTOOL SESSION LIVE IN
`tests/`).

One migration or stamp: none. One-way choices, each decided: M (the mint into the bake), G (the row's shape, the dropped
fields), B1 and B2 (the owner's go-ahead after their counts). Each is restated in its brief before it is built.

## 5. Tests: one corpus, one oracle, one conformance suite

**One corpus** (`tests/corpus.py`, extended, not a second module). Items named by recipe, made by the real writer and
kept across runs. A **shape recipe** for each live class of section 3, laid over a synthetic picture (PIL noise,
`damaged_photos.whole_jpeg`), never an owner photo: extended XMP (and its GUID/MD5 class where the census holds one);
MPF; bytes after EOI; two EXIF; two XMP (one refusal item); no EXIF, no IPTC, no XMP, no DateTimeOriginal entry; Canon and
Sony maker notes moved; IPTC with no 1:90 and with UTF-8; IPTC datasets cut short; an APP13 with no IPTC block; two
APP13; bytes after the last 8BIM; an EXIF block the walk cannot follow; IFD0 XMP; unknown APPn; an XMP segment of NULs;
a packet with no wrapper; a bake of 0, 1 and many faces; a GPS IFD; a Rating in EXIF and XMP; a keyword holding `&` and
one outside cp1252 (the faults a same-author read-back would hide, Q10); PNG (iTXt XMP, eXIf, zTXt IPTC, caBX); TIFF
(XMP 700, Exif IFD, SubIFDs); clips (C1's census classes). Where a class exists only in owner files, its layout is
captured from one file as the fixture, every text replaced by fictional values of the same shape and length. Each recipe
names the live count that justifies it: no count, no item (a shape with census 0 is one item for its refusal arm).

**One oracle**: ExifTool, through `field_values.oracle` (from X in `tools/`), replayed in the normal run and real under
`--real-exiftool`. An item's expected answer is never written by hand: it is what the oracle reads. Hand-written
expectations stay only where TagPup decides (precedence, `fields.as_patched`, a refusal's sentence).

**One conformance suite** (`tests/test_a_photos_fields_read_and_written.py`, owner Files, scenario F12 "a photo's fields
read and written as the oracle reads them"). For every corpus item, through `Fields`:
1. read every METADATA_FIELD and bake field: equal to the oracle's, or a refusal whose sentence the item names; `whole`'s
   keys are the grouped list (from G) and its SourceFile the oracle's;
2. for each operation (add or remove a keyword, a caption, a title, Date Taken, a shift, a turn, a mint, PreservedFileName,
   a bake, an undo of each): write, then the oracle reads the target fields as `fields.as_patched` says and every other
   tag as before; the picture bytes equal; every non-target segment byte-equal; idempotent; the write's `read_back`
   agrees with the oracle;
3. the failure cases: a truncated copy; a file held open by another program (no sharing: unread, no stamp, its row's
   fields kept; a write Refused); a batch with one bad file; a share that does not answer (the Away stand-ins): it fails
   the file and every later file of THAT call, and the next call answers (inside `together()`, every later call of the
   block fails at once);
4. a file of a moved format the library refuses starts no ExifTool (ExifToolSession patched to raise), and its refusal
   is the item's sentence.
A stage that moves a format is done when every item of the format passes, or is refused with the sentence it names.

**What is lifted and deleted** (by test name; T1's brief confirms each). A test goes when its claim is "this layout reads
as these fields" or "this write changes the target fields only, and twice nothing" (steps 1-2 make it); it stays when
its claim is TagPup's own decision inside a segment, a refusal's reason, or damaged bytes (the fuzz loops).

| File | Tests | Go | Stay | What goes |
|---|---|---|---|---|
| test_container_layout | 26 | about 8 | 18 | clip layouts ExifTool and an append leave, the JPEG layouts no XMP / two XMP / extended XMP; stay: header versions, the > 4 GB sparse clip, fragmented clips, slack accounting, the 9 damage walks |
| test_xmp_packet_edits_what_it_owns | 23 | about 10 | 13 | owned properties read back, all nine set with every other byte kept, the 200 KB Premiere packet; stay: padding, namespaces, no wrapper, escaping, refusals, the 3 damage loops |
| test_exif_block_edits_what_it_owns | 15 | about 6 | 9 | fields read in either byte order, XP tags as UCS-2, maker notes that keep their pointers; stay: slack and grow, where a new tag is laid, refusals, the damage loops |
| test_iptc_block_edits_what_it_owns | 16 | about 5 | 11 | datasets read in their charset, a keyword added changes only the block; stay: the dummy resource, the charset rule, refusals, the hostile-bytes loop |
| test_segment_edits_choose_what_to_write | 25 | about 12 | 13 | XMP-only saves, the last keyword off every copy, a save twice, a date in every copy; stay: the map covers every writer, every "no patch" refusal, the header-length check, a clip's refusals |
| test_metadata_extraction | 70 | about 4 | 66 | the batch reads that survive one bad file: step 3; stay: TagPup's own decisions over a record |
| **the six** | **175** | **about 45** | **130** | |

The three scenario files stay (crashes, undo, two at once, the journal, the read-back); of them only "a turn reads as
ExifTool's write of it reads" and the IFD0-packet pair restate a conformance claim and may go. `fake_exiftool` (26
users) stays the stand-in below `Fields` while a format of its users is ExifTool's; its users move to corpus copies as
each format moves, and it is deleted at X. The tests whose claim is ExifTool's own behaviour go at X (its list). Effect
on the 297 s suite: not claimed; T1's brief sets the conformance suite's fast-tier budget from a measured run.

## 6. Failure modes

- **A share that does not answer**: per call (built): the library's reads go through the bounded open
  (`in_place._Lent.bounded`, `shares.bounded`) and ExifTool's, while a format is still its, through the deadline;
  NotAnswered for that file and every later file of the call; the next call answers, so a CLI index run that met one
  hiccup reads its next batch. Inside `together()` every later call of the block fails at once. A rewrite's new file is
  written in one bounded call and checked in another (`CHECK_SECONDS`): a share away leaves the photo as it was and the
  scratch beside it for the #2180 rules.
- **Interrupted part way**: reads write nothing. A patch keeps today's rule (its record committed before the first byte,
  settled by bytes: INVARIANTS, "Writes"). The library's rewrite writes beside the photo and moves the checked file over
  it with one `os.replace`: a kill leaves the photo whole and a scratch file the scratch rules settle; an extended-XMP
  split is part of the one rewrite. A mint (M) is a field of the folder's internal bake change: a kill mid-folder is
  settled at the next start as a bake is. B1 and B2 stopped part way leave what they finished; their next dry run counts
  the rest.
- **Two at once**: two reads of one file: harmless. TagPup's own patch opens the photo alone, with no sharing
  (`in_place._alone`): a read during it, TagPup's or another program's, fails to open the file (a sharing violation),
  never sees half a header; from R that read is left unread, no stamp, and read at the next index (the patch changes the
  stamp anyway). Another program writing a file while sharing it may leave a header that does not parse: Unreadable,
  stamped, its row's fields kept (R); that program's write changes the stamp, so the next index reads it again. Writes
  keep the per-file lock and the scratch rule (a scratch file beside the photo is a rewrite under way: no patch is made).
  A mint races a save as a bake does: the bake reads each file again just before its write, and one changed since is a
  conflict.
- **A read that fails** (R): transient (held, not answering) is unread and retried; lasting is stamped with its sentence
  logged, and the row keeps its tags, captions and raw_metadata; a plan's read that fails fails that file's write with
  the sentence, never a plan from nothing (a plan from nothing would clear a field).
- **A file the library refuses, by entry point**: a save refuses with the sentence in its message (tagging :284-295, as a
  changed-on-disk or caption problem is); a bulk edit fails that file with the sentence in History and writes the others;
  the bake counts it among `baked.cannot` under its own kind, once a run, never a failure line repeated each run (the
  stamp keeps the index from reading it again); Smart Rename's read (`names.read_for_renaming`, which raises on ONE
  unreadable photo) refuses the whole selection with that photo's sentence, and a PreservedFileName write the library
  refuses leaves that photo out of the renames; an undo undoes what it can and fails the refused file, a partial undo as
  today; Convert answers its UNREADABLE sentence before ffmpeg runs.
- **A write the library does not make**: Refused, one sentence, nothing written, the photo as it was.
- **ExifTool will not start** (until each format moves): in a read, `read` raises (L0a; until X) and `whole` answers each
  file NOT_STARTED, unread; in a write, `ready_to_write` refuses the change whole before its record. For a moved format
  nothing starts ExifTool; after X it exists only in `tools/` and the tests.
- **The refusal sentences** (each a constant beside its arm, named in the corpus item that proves it; no path in any):
  "Its XMP is not one TagPup reads (written as UTF-16, or not well-formed XML); nothing was read from it" (0 files); "It
  holds two XMP segments; nothing was read from it" (0);
  "Its XMP names the same property twice; nothing was written" (0); "Its EXIF block cannot be followed; nothing was
  written" (a date or a turn of the 7); "It starts as a JPEG but holds no picture data that could be found; nothing was
  written" (NO_PICTURE); "TagPup reads no fields of a .webp file" (0 rows); "Its turn is kept in its EXIF, which this PNG
  does not hold; nothing was written" (2 PNGs, on a turn); "The packet this write built did not read back as written;
  nothing was written" (`xmp_packet.checked`, 0 expected). Each stage's brief adds the sentences of the shapes it
  refuses, each with its live count.
- **What the owner sees**: nothing at L0b, L0c, T1. At R: a photo held open during an index keeps its tags. At M:
  identities appear after the folder's batches are recorded, none from a `--skip-faces` index. B1 and B2: their counts,
  then their runs. At G: 6 photos lose a lens name (Q4). From J2: saves that patch start no ExifTool; from J3c, no JPEG
  read or write does; from C1, nothing does; at X, no ExifTool setting in the settings dialog.

## 7. Decisions (the owner's answers, 2026-11-26; docs/DECISIONS.md)

Q1 the library is TagPup's own for every format; ExifTool development-only, never a fallback. Q2 void: every gate is the
corpus. Q3 raw_metadata records grouped names only (G; widened by D3). Q4 LensID dropped: 6 photos lose a lens name (G).
Q5 the mint a field of the index's bake write, its dry count before M merges (narrowed by D1). Q6 PNG and TIFF after
JPEG (P1). Q7 clips' reads last (C1, Media). Q8 location dropped, Rating and GPS kept (G); the row says location is held
by 0 rows: recounted, 3 photo_index rows hold a location key and no reader reads one, so nothing shown changes (the main
session may amend the row). Q9 `et` and `exiftool_path` collapsed into `fields` (L0c, after L0b). Q10 A+C: the library's
own read-back after the strict check (`xmp_packet.checked`, J2); ExifTool confirms in the suite and metadata-check.

**From the four owner reviews (DECISIONS 2026-11-26, "OWNER DECISIONS FROM THE FOUR OWNER REVIEWS", items 1-5)**:
- **D1** M mints only the photos the index records (new or changed, decoded in full), through the bake's write; it does
  not mint the 56,272 photos with no DocumentID as a side effect of indexing; B1, a separate one-off, does, after M.
- **D2** A read that fails never empties a row (stage R): `record_indexed` keeps tags, captions and raw_metadata when a
  record carries read_error (DECISIONS names the caller, `build_or_update`); a transient failure is unread with no stamp,
  a lasting refusal stamped with its sentence; the conformance suite holds a file held open by another program.
- **D3** G drops the bare names from every reader list as well as the recorders, with a guard; `inspect._by_field` goes;
  B2 strips the bare keys from the 10,423 stored rows (rows only).
- **D4** DROPPED (owner, 2026-12-07; DECISIONS 2026-12-07): 0 rows and 0 files of an old format; such a file is refused
  with one sentence and Convert carries none of its fields (C1 cut 2b).
- **D5** X moves `metadata_check`, the census, the oracle and `exiftool_session` to `tools/` and drops the CLI's
  `metadata-check`; nothing under `tagpup/` imports exiftool; pyexiftool a development requirement, with a guard;
  `bake.py` spells its own read arguments; the scratch name `_exiftool_tmp` of older versions still recognised.

Also decided: none of it is urgent; with no fallback, the library takes every case the ExifTool rewrite takes today or
refuses it with a sentence (section 3).

### Open for the owner

1. **A clip's camera, from the EXIF a camera puts inside it** (987 clips hold EXIF:Make, 254 with no QuickTime copy; 647
   a lens): C1 reads it from the boxes the census found (CNTH/CNDA, MVTG), or a clip's camera is QuickTime's alone and
   those 254 clips lose it from Image Details and the gear search at their next re-read. **Recommended, and planned so
   in C1: read it**: shown and searched today; the readers are J1's (exif_block, the IFD walker).
2. **A PNG or TIFF write checked like a JPEG's** (DECISIONS 2026-11-03 item 2 writes them unchecked). **Recommended:
   checked**: the same rule for every photo, no cost worth naming at 43 rows.
3. **The rewrite's padding**: XMP's padding as ExifTool lays it (2,425 bytes) and no EXIF reserve, or an EXIF reserve
   too so a date or a turn the EXIF lacks patches next time. **Recommended: XMP's padding as today, no EXIF reserve**: a
   file grows no more than now, and a date or a turn that replaces an entry already patches (63 JPEGs lack the entry).
4. **An .mpg, .avi or .mod after C1** (decided 2026-12-07, owner: refused with a sentence, a .wmv too; 0 rows of any old format; `tests/test_a_clip_converted.py` converts a .wmv, an .mpg
   and an .avi): with no ExifTool, Convert's `_ready` reads the source through the library. The library answers such a
   file as holding no field TagPup reads (a record with no fields: Convert carries no tags, date or title from it, the
   copy dated by its name) or refuses it (Convert of one refused with its sentence). **Recommended: no fields held**:
   Convert keeps working for the formats it exists for, and no reader is written for a container with no live file.

**Risks.** (1) A plan read that misses a field records a wrong `before`, and the write and its undo use it: hence J2
only once every JPEG item passes step 1, and the read-back is checked by the oracle in the suite. (2) The corpus agreeing
with the code that made it: shapes are laid from census classes and judged by the oracle, never by the reader under
test. (3) A stale replay answer after an ExifTool upgrade: excluded by the version key; the oracle's real run is the
gate's. (4) With no fallback, a shape the census missed is refused on the owner's photo: its sentence says so and the
stage's census is counted again before the brief. (5) Gains are mostly structural (23 against 28 ms batched): the case
is ownership and removing the rewrite and the process, not speed. (6) R keeps a row's fields for a file it could not
read: the row then says what the file last told (F6's "a row never claims more than was read" holds for the stamp, not
the fields; R's brief restates the rule for this case).

## 8. Checked against (this revision, 2026-11-26, trunk c45fd4e6)

Verified by grep and reading the code, and counted read-only this revision:
- No product file the plan names changed since 9e377388 (git log). L0a as built (field_values.py :245-344).
- R: `record_indexed` (store/photos.py :539-598; ON CONFLICT :572-581), called from `services/search.py` `_record` :506
  (`build_or_update` :482); no read_error column (store/schema.py :211); `in_place._alone` :204 (NO_SHARING);
  `lock_owners.looks_held` :314. M: `_planned` plans twice (bake_after_index.py :222-225), `_adopt` :260, `_write` :282;
  `baking.follower` :240, `OPERATION` retired :37; the undo matrix's bake under it (test_undo_after_every_later_kind.py
  :193-218). G: core/fields.py :17-65, :121, :247-261; dates.py :28-52; photo_meta.py :30-38; search_index.py :242;
  inspect.py :176-182; photo_rows.py :3-9. Convert: convert.py :344-349, :554-566; clip_convert.py :356;
  test_a_clip_converted.py :92-102, :200-208. X: every line of its brief read; install_app.py, launcher.py and
  tools/doctor.py name no ExifTool; contract rows 1, 12, 16, 18, 24, 50, 70 read.
- Counts (every row of the four): photos with no DocumentID 56,272 (photo_index: 56,254 JPEG, 1 PNG, 17 TIFF; 0 photos
  elsewhere); rows holding a bare key 5,665 / 2,169 / 1,305 / 1,284; location 3 / 0 / 0 / 0; DocumentIDs two rows share
  1 / 1 / 0 / 0; JPEG rows with no EXIF:DateTimeOriginal 60 / 0 / 3 / 0; clip rows: QuickTime:Make 746, Model 746,
  CreationDate 13, LensModel 5, Title 2,623, EXIF:Make 987 (254 with no QuickTime:Make), EXIF:LensModel 647, GPS 93.
- Files read this revision (a scratch script, read-only, bounded, background priority, counts only): every JPEG's XMP
  segments and extended-XMP GUID/MD5 (62,161 of 62,161 read; no second XMP segment, no GUID or MD5 mismatch in the 2,585 with an extension); every clip's moov/meta, udta items and sizes (2,929 of 2,930 read, one photo_index clip not answered; mdta keys 1,298, CNTH 920, MVTG 42, udta xyz 81, 4 GB or more 3, a free box of 4 GB or more 0).
- Relayed, not recounted: the segment census of the earlier pass (section 3's JPEG table but the two rows above), the 43
  PNG and TIFF files' chunk and IFD kinds, schema 39 in all four, the `et` / `exiftool_path` function counts.
- Not verified: each stage's line estimate (each brief counts its own; T1's measured before it merges); how ExifTool
  answers a file whose IFD0 and APP1 packets differ (J2's corpus item).

## 9. Review log

**First round** (2026-11-26, Files, integration and Data owners, on the first design; every point folded or made moot by
the owner's answers): F1 read-back (Q10, A+C); F2, I6 `Fields.identity` (moot: M); F3 `_caption_problem` (G removes
`also`); F4 the drops before the reader (G before J1; GPS on J1's list); F5 Pillow's Orientation (stays); F6 the import
cycle (built, L0a); F7, I1 dead for good (per call; `together()`); F8 the sunset (gone with Q1); I2 the contract diff;
I3 Q9 (L0c); I4 a lazy start after the record (`ready_to_write`); I5 `-config` (built); I7 F12; I8 `opened(None)`
(built); I9 decided up front; D1 live-library gate (void: corpus); D2, D3 (Q3, Q5); D4 four shapers (G); D5 SourceFile.
Rejected: none. The rewrite after the owner's answers renamed the library for every format, made section 3 what the
library takes or refuses, and set every gate on the corpus.

### Review log (second round)

2026-11-26: the owner's decisions 1-5 and the four owners' reviews of the rewrite. Each point was checked on trunk
c45fd4e6 before it was folded; a count named was counted this revision.

Owner's decisions. D1 folded (M, B1; 56,272 confirmed, 0 photos elsewhere). D2 folded as stage R; the row's writer is
`store.photos.record_indexed` (DECISIONS names its caller, `search.build_or_update`); section 6's "half a header" was
the wrong failure: the patch opens with no sharing (`in_place._alone`), so a read during it fails to open. D3 folded (G,
B2; 10,423 confirmed); `_by_field` goes in B2's deletion merge, since until B2 has run a row holding bare keys would
compare stale. D4 folded (C1, section 3); found: an .mpg, .avi or .mod (0 rows) has no reader after C1 and Convert's
tests convert all three: open item 4. D5 folded (X), `end_with_this_process` ExifTool's alone, the scratch suffix named.

Files owner, all folded: two XMP main segments (section 3 row: 0 live, a refusal arm); extended XMP with a GUID/MD5 mismatch (row
and arm: 0 live, a refusal arm); "dates and turns always fit" reworded (63: 60 + 3, counted); the rewrite's copy over a share
bounded, the #2180 scratch rules and their readers (J3a, section 6); T1 before M (and L0c before both, so neither is
written against a parameter about to go); M's mint-alone write carries `baking.follower`; a refused file per entry
point (section 6); `--real-exiftool` for every J stage; M needs no growth path (said in M).

Data owner, all folded: the mint INDEX_OPERATION's alone, once per `PhotoAt` (planned in `_planned` after its second
plan, never in `plan_photo`), `a_bake` journals no identity (verified: two `photo.plan` calls, the retired operation);
location 3 rows, not 0 (counted 3 / 0 / 0 / 0; sections 3, 7); the doctor count of shared DocumentIDs optional (2
pairs); `paths.exiftool` left unread, retired by the next settings migration (X); photo_rows' docstring inverts (G); the
QuickTime names kept by name (G), with XMP:CreateDate, XMP:Make, XMP:Model, XMP:LensMake found the same way.

Media owner, all folded: `CONTAINERS` walks neither moov/meta nor udta's items (section 3, C1; recounted: keys 1,298, udta xyz 81, CNTH 920, MVTG 42, 25 unaccounted);
the camera's EXIF in clips, a full census first (C1, open item 1); clips of 4 GB or more read and patch (3; a free box of 4 GB or more 0);
`together()` never spans ffmpeg, Convert opens per operation (L0b); `_short_of`'s independence moves to conformance step
2 and `clip_convert.verified` (C1); G deletes the clip Subject rule; `containers.FIRST_TYPES` stays (section 1).

Integration owner, all folded: X's deletions by line, install, launcher and doctor unchanged (X; SPEC_TAGPUP_CLI.md
:268 and `runtime.exiftool`'s callers :78, :672 added); ExifTool's own tests with owners.py, tiers.py and `STAYS_REAL`
in one commit (X; `STAYS_REAL` is in tests/exiftool_replay.py, named there); replay keeps reads, its write half dies at
J3c; "ExifTool will not start" in the F3 file with a named id (L0b); contract rows 24, 18, 16, 50, 12 (section 1; 12
unchanged); clear_duplicate_captions :105 (L0c); the dead-for-good scope ONE call, `together()` the one wider scope, a
block (section 1); `Fields.read`'s raised start transitional until X; J2's refusal lands in `conflicts`
(file_changes.py :1202-1205); T1 is F12 in SCENARIOS and the charter in one commit, its size measured before it merges.

Rejected: none.
