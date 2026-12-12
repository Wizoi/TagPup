# Usage statistics and edit audit: the admin sees which photos and folders the family looks at, and who edited what

Status: agreed by the owner 2026-12-12 (answers at the end); cuts 1 and 2 merged; cut 3 built (below, "Cut 3 as built").
Live count: photo_index holds 60,403 photos (counted 2026-12-12 through the MCP server); changes name their actor since
migration 41 (change 15230, 2026-12-11), every earlier change has a NULL actor.
Domains: Views (what a grid and the viewer report seen), Data (a new home-level file), Integration (a route, its role,
the writer thread); People is untouched. The security reviewer reads cut 1.

## What is recorded, and what is not

- **Seen**: a photo's card at least half on screen for one second in a grid (library grid, Recent, On This Day, the
  phone's grid). Counted once per photo per page load, so scrolling back and forth does not inflate it. Fast scrolling
  past counts nothing.
- **Opened**: a photo shown large (viewer, lightbox, phone photo, a slideshow frame), with how long it stayed on screen,
  paused while the tab is hidden, capped at 5 minutes a view.
- **Visits: dropped for good** (cut 2): a person's timeline, "recently opened", is one line a folder a day, read from
  `seen_days`; there is no `visits` table, no `usage.visit`.
- **Edits**: already recorded. Every journal change carries `changes.actor` (the login, NULL for this PC); the audit is
  History with filters, not a second log.
- Not recorded: addresses, user agents, anything but "phone" or "desktop" for a visit; the local door at all (owner,
  2026-12-12): the page reports nothing there, and the route records nothing for this PC (`actor.login()` is None).

The thumbnail and photo routes cannot count this: the browser keeps a thumbnail a year and a photo a day
(`THUMB_CACHE_SECONDS`, `PHOTO_CACHE_SECONDS`), so most views never reach the server. The page counts, and reports in
batches.

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| Who is looking | `tagpup.core.actor.login()` | Integration | existing: reuse |
| Seen and opened, in a page | `web/common/usage.js`: `usage.watch(card, photoId)`, `usage.opened(photoId)`; one IntersectionObserver per page, batches flushed every 30 s, at 200 items and on `pagehide` through `api.fetch` (keepalive) | Views | new |
| The report | `POST /api/usage` (any signed-in role and the local door; `X-TagPup` like every write), answers 204 at once | Integration | new route |
| Folding reports into the file | `tagpup/services/usage.py`: an in-memory queue and one writer thread, one transaction every 5 s; a full queue drops and counts what it dropped | Integration | new |
| The file | `tagpup/store/usage.py`, `data/usage/usage.db` (a folder of its own, as accounts: the picker offers every `.db` in `data/`); opened only through `tagpup.store.db` | Data | new |
| Popular, people, quiet areas | `tagpup/services/usage.py` reads; folders from the library's `photo_folder` read-only at read time, so a moved photo counts in its folder now | Views | new |
| Edit audit filters | `tagpup.services.journal` history: `by` (exists), plus operation kind, a date range and a folder | Data | existing: extended |
| Admin screens | a Usage entry on the left rail (`web/common/rail.js` RAIL_ENTRIES, at the foot above History, `needs: 'admin'`, a new `chart` icon in the sprite) opening the workbench's `#usage` view with three tabs: Popular, People, Recording; History gains the filter bar | Views, Integration (the rail) | new entry and view, History extended |

## The data model

`data/usage/usage.db`, never inside a library: browsing must never take a library's write lock, a library copied to
another machine must not carry who looked at what, and its retention is its own.

```
seen_days (library TEXT, photo_id INTEGER, who TEXT, day TEXT, seen INTEGER, opened INTEGER, ms INTEGER,
           PRIMARY KEY (library, photo_id, who, day)) WITHOUT ROWID
           -- who: a login; one row per photo, person and day, upserted
seen_months (same columns, month instead of day)  -- what seen_days folds into after the detail period
INDEX seen_days(library, day)
```

Photo ids are the library's (`photos.id`, AUTOINCREMENT, never reused); a photo forgotten from the library leaves rows
that join to nothing and are skipped, and the nightly fold deletes them.

**Retention**: detail (`seen_days`) 90 days by default, then folded into `seen_months`, kept while the photo
exists. The fold is event-driven: the writer's first flush of a new UTC day runs it, with the deletion of rows whose
photo the library no longer has (as built in cut 1; no schedule). **Visits are dropped for good** (cut 2): "recently opened" is
read from `seen_days`, one line a folder a day. Counts are reported by each person's browser, so Popular says
so; a contributor's views of hidden-tag photos are recorded, since they are shown them. Deleting a person deletes their rows; disabling keeps them.

**Size**: a heavy sitting sees about 2,000 photos. Seven people at that every day is 14,000 rows a day, 1.3 M in 90
days, about 60 MB; the family's real use will be a small part of that.

## Performance: browsing never waits on it

- The page does no work per scroll frame: the observer's callbacks only add an id to a Set; a 1 s timer per visible
  card, cleared when it leaves.
- One small POST every 30 s at most, sent after the page's own requests (`keepalive`, low priority); a failed report is
  dropped, never retried in a loop, never shown.
- The server answers before it writes; one thread writes, to its own file, so no request ever waits on its lock.
- The admin's screens read `usage.db` with the indexes above and one read of `photo_folder` (60k small rows), timed on
  photo_index before cut 2 merges against a budget of 300 ms for Popular.

## Privacy

- Admin only: the Usage view and its routes are ADMIN in `tagpup.web.auth.NEEDS`; viewers and contributors see no
  one's viewing, their own included (question 2).
- The Privacy page at the remote door gains one plain paragraph: what is recorded, that the admin sees it, how long.
- On Usage's Recording tab (owner, 2026-12-12: Usage is its own button on the rail, not a tab of another page): "Record what people look at" (on by default once built; off records nothing), the
  detail period, and "Clear recorded viewing" for one person or everyone. These are home settings, not a library's:
  they live in `usage.db`'s own settings table, written only by `services/usage.py`.
- Withheld photos: a report naming a photo the person cannot see is dropped (`state.withheld()`), so the counts never
  say a withheld photo exists.
- A contributor's History stays their own changes only (as today).

## Cuts

1. **Record** (Data + Integration): `store/usage.py`, `services/usage.py` (queue, writer, fold, settings),
   `POST /api/usage`, `web/common/usage.js`, wired into the library grid and the viewer (desktop and phone). Security
   review. Tests: two people browsing at once, a report during an update hand-over, a full queue, a withheld id, a
   forgotten photo.
2. **See** (Views): the rail's Usage entry and its view (Popular with areas of interest and quiet areas, People with one person's
   detail, Recording), the Privacy page paragraph. Timed on photo_index.
3. **Audit**: History's filter bar (who, what, when, folder), "Show these photos in TagPup", and a photo's details line
   "Last changed by". Recent and On This Day get `usage.watch` here, after their threads merge.

Steady-state writer: the page reports, `services/usage.py` writes; no command is ever run. No one-off: nothing is
backfilled (views before cut 1 are unknown, and edits before migration 41 stay "before accounts").

## Cut 3 as built (2026-12-12)

- **History's filters** (`services/journal.lines`, `store/journal.history`): who (`by`, the admin's; the people offered
  are those who made a change, from the journal, by the accounts file's names), what (a kind of `UNDO_CHECKS`: the
  migrations are one), when (`days` 1, 7 or 30 by this PC's clock, or `from` and `to`), folder. A contributor is listed
  their own whatever the hash says, and offered no name. The filters live in `#history?...`; a change of one sets the
  hash, and the view is shown again by it; a reply to an earlier ask is dropped.
- **A renamed folder**: a change is found under a folder by its photo's id now (a folder renamed or moved since keeps its
  old changes under its new name) or by the path the change recorded (under the old name, and a photo moved out or
  forgotten since). Not found: a change of face rows alone (a face pass, the indexer's), and an old change whose file
  path was absolute before roots (1,417 of 108,704 file rows, counted 2026-12-12) of a photo now outside the folder.
- **Plans on photo_index** (read-only, 2026-12-12): the folder filter scans `change_files` (no index of its photos;
  108,704 rows, about 315 ms warm, read once a request: changes_under), the photos by `idx_photos_path_nocase`, `change_rows` by `idx_change_rows_row`;
  the last change walks the changes with an actor by `idx_changes_status` and each one's files by
  `idx_change_files_change`: 3 ms today (no change has an actor), about 120 ms for a photo none touched once every
  change has one. An index `change_files(photo_id)` would make both a seek: a migration, the owner's to decide.
- **"Show these photos in TagPup"**: left out. No view of the library by a list of ids exists (store `KINDS`); the
  slideshow takes ids but is no view to browse or edit in. A view kind of ids is a feature of the Views domain of its own.
- **Counting**: Recent's wall pictures, On This Day's prints, the phone's tiles and the stages' photo are seen (a
  stage's by `usage.shown`, while nothing is over it); the lightbox, the slideshow frame and the phone's story pick are
  opened. Opened is a deliberate act (the main session, review of cut 3): a stage turns by itself, and Home left open
  ten minutes once counted 20 opens a hero. The phone's story closes only its own view (`usage.closed(id)`).

## The owner's answers (2026-12-12)

1. This PC's own browsing is not counted, and there is no switch for it.
2. No one sees their own history; admin only.
3. Visit detail 90 days, then monthly totals.
4. One paragraph on the Privacy page says viewing is recorded.
