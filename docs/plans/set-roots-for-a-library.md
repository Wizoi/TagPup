# Set the roots of a library

Status: built (cuts A to C merged 2026-12-04, D is the docs: ARCHITECTURE, INVARIANTS, data.md, DECISIONS 2026-12-03 and 2026-12-04). What the owner's answers dropped: design item 1 and cut 1 (`library.roots` stays), item 6's refusal (a folder under no root is allowed), the CLI `roots set`/`remove`. Item 5's rule "a root's rows are never bare-deleted" and the nesting rule are as built (`roots_convert`). Owners swept it: Data (stored side) and
Integration (routes, pages). Replaces nothing; reopens DECISIONS 2026-10-11 (roots adoption deleted) on a new fact.

## The owner's answers (2026-12-03), which override the recommendations below where they differ

- **Not collapsed.** "There can be multiple root folders to scan for a dog park": a library holds several roots, and `library.roots`
  (the sync's folders) stays. Design item 1 and cut 1 are DROPPED. So that "set the root" writes one thing: setting a
  root (`services/roots.set_root`) adds the root's place to `library.roots` in the same change, and removing a root keeps it (converted back to native; 3685)
  as a walk line, one owner for both (a finding records the coupling for a later look; a library whose two lists differ is left as it is).
- **General functionality, not app_store.** The conversion of rows under a new root is part of the one change (design item
  3), built and tested on test libraries only. No production dog park is touched: nothing here is run on the owner's
  libraries; the owner applies it from the pages when they choose.
- **A folder under no root: allowed with a warning** (as today). Design item 6's refusal is DROPPED; the server still says
  which root a folder is under, or "outside every root", and the page shows it.
- **Undo: refused after a later change of its rows.** No rewriting of later values.
- CLI `roots set`/`roots remove`: not built (decided by the main session: the owner uses the pages; the cheapest correct change).

Cuts now: A the store conversion + `set_root`/`remove_root` services + undo; B creation with a root; C the shared Roots dialog
and routes on both pages, add/remove, and the root shown on each folder when adding; D docs.

## What the owner asked (2026-12-03)

- When making a new dog park (library), a way to set its Root; and a way to update the Root(s) in TagPup (the TagPup page,
  not only TagTuner).
- When adding a folder, make the root explicit, so a subfolder added under a root folder does not cause issues.

## What is wrong today (counted 2026-12-03, read-only)

- A library made by the page has no root, and nothing in the product can add one: `roots adopt` was deleted end to end
  (2026-10-11) because the three older libraries were adopted. app_store: 0 roots, 20 photos with native paths, 4 added
  folders. dance_school: 0 roots, 1,284 native photos (same shape, not the owner's case; counted, not touched).
- The Roots dialog (TagTuner only) lists the library's `roots` rows, so it is empty and offers only Change location.
- "Root" means two things: (a) the `roots` table plus the machine's map (`machine_roots.json`): the path-conversion root;
  (b) the setting `library.roots` ("Root folders"): the folders sync walks. "Folders to review" reads (b); with none
  set it offers nothing. In both libraries that set it, (b) is exactly the row `@<root>` (2 of 2): it carries nothing (a) does not.
- A root added over native rows under its place breaks them at once (every lookup converts its argument to the row form and
  misses the native row; the indexer would make a second row for the same file: the duplicate-faces class); nothing refuses
  the insert today. A root row committed before the map places it makes every request 409.

## Design

1. **One root concept.** A root is a row of `roots`, placed on this machine by the map; sync walks each root's first place;
   `library.roots` is deleted. A new root's rule "every unindexed folder under it is ignored until added"
   (`settings.excluded_under`, 2026-09-26) moves into the set-root change.
2. **Making a library with a root** (no rows, no conversion): `libraries.create(db_path, root=None)` writes the map first
   (`Machine.add`), then one journaled change inserts the row. The page's create step asks for a root folder (a name and a
   folder with Browse...). `/api/databases/create` joins THIS_PC_ONLY (the map is this machine's).
3. **Setting a root on a library that holds rows** (app_store): one transaction under the library's write lock: the row insert
   plus the conversion of every row under the place (`photos.path`, `raw_metadata`, `suggestions.raw`, `change_files`,
   `added_folders`, `library.ignored`), `derived.rebuild_all`, `roots_check.verify` before commit. Dry run first, counts
   by table, refusals as counts (a root of that name; nesting with another root; the place not a folder here; an unfinished
   change; a row that does not round-trip; two rows that would become one; no rows under the place). Lifted from the
   deleted `store/adoption.py` (`git show aad7278a^:tagpup/store/adoption.py`) and the fixture `tests/roots_library.py`
   `convert_to_root`, which becomes a thin call of the store function. Not brought back: the busy marker file, the measured
   backup rate, the full copy under the write lock (a snapshot from the day covers it), repair-address.
4. **Journaled, undoable**: one change `set root: <name>` (a new operation name, never taken for the old adoption's), its
   converted rows ordinary `RowChange`s so a later change of those rows refuses the undo; an operation-specific undo through
   one registry (`journal.OWN_UNDO`), not a hard-coded branch.
5. **Later changes**: add, remove (the inverse conversion, journaled; refused while any row names the root), Change
   location as today (map-only). Roots may nest, as the map's own rule has it (`paths.check_locations`: the deeper root
   wins; the live map nests two roots inside a third); one place is never two roots', and a root is not set over rows
   another of the library's roots holds inside its place (moving rows between roots is not built; review of cut B,
   2026-12-03); a root with rows is never bare-deleted; renaming is remove + add (not offered).
   Refused while any run of the library, or of a library sharing the root, is under way (as Change location is).
6. **Adding a folder**: the server answers which root a folder is under (`Roots.locate`): `/api/folder/subfolders` and
   `/api/folder/membership` carry `root` / `over_root`; Manage folders prints "under <root>" / "outside every root";
   `libraries.add` refuses neither a folder over a root's place nor one under no root: the page says it as a warning (`placer`'s `root_warns`; #3702 decided, DECISIONS 2026-12-04). The page's own
   sync-root wording (`membership.js`) goes; the server's sentence replaces it.
7. **TagPup page**: the Roots dialog moves from `web/faces/roots.js` to `web/common/roots-dialog.js` (both pages), with the
   routes in a shared `tagpup/web/roots_routes.py` (`GET /api/roots`, `change-location`, new `add`, `remove`) and the one
   `Machine` constructor moved to `tagpup/runtime.py` (two copies today). The empty state becomes the add-a-root form.

## Cuts (each one concern, about 600 lines or fewer, in order)

1. One root concept (net negative: `library.roots` deleted, journaled settings change drops the two live lines).
2. The conversion and its undo in the store and `services/roots.set_root` (+ `roots remove`), `journal.OWN_UNDO`.
3. Creation with a root (service, route fields, the create dialog, the welcome opens Manage folders at the root).
4. The shared Roots dialog and routes on both pages; add-a-root and remove; the explicit root on Add.
5. Docs: INVARIANTS "Nothing converts a library's paths" rewritten ("only the set-root change converts, journaled, and
   `roots check` holds rows to the roots"), DECISIONS rows, the ARCHITECTURE map entry, data.md counts.
Live count: app_store 20 rows (one library to run it on). The conversion's steady state: a photo added afterwards is stored
in row form by `paths.to_row` at the database boundary, with no command run.

## Scenarios the tests answer

A library made with a root, a folder added under it, a photo read back as `@root/...` (real server); the same flows as the
adopted twin; a set-root dry run then apply then undo; a crash between the map write and the commit (a map entry for a root
no library has is harmless; the other order would 409 every request); an add while an index runs is refused, not a
`RootsChanged` stop; two libraries holding one folder under roots of two names (refused by the map) and of one name (shared);
rapid double-click on Add sends one request; switching library mid-dialog paints nothing of the first.

## One-way choices (the owner's; asked 2026-12-03)

1. Collapse `library.roots` into the `roots` table: one root concept (recommended).
2. Setting a root converts rows already under its place in one journaled change (recommended); the alternative is refusing
   and re-adding app_store's 4 folders under the root.
3. A folder under no root of a rooted library: refuse with the root to add named (the 2026-10-02 design), or allow native
   with a warning (today; live 304 + 387 rows, 3 + 7 added folders).
4. Undo of set-root: refused after any later change of its rows (recommended), or rewriting later recorded values (about 60 more lines).
5. CLI `roots set` / `roots remove`: build (tests and a hand repair get a non-fixture way) or not.

## Findings raised by the sweeps

Recorded in docs/findings.md: 44 `change_files` rows in photo_index kept native under the root's place (`roots check` kind
NATIVE); `propose_row`/`propose_locations` have no caller (dead since adoption's deletion; the feature uses or deletes
them); docs/domains/data.md counts are stale (five libraries, all at schema 39).
