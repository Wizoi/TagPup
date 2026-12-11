# On This Day: the owner opens TagPup on "Today" and sees this day, week or month across past years, hides what should not show, and exports one picture of it
Status: BUILT 2026-12-08: cuts 1 (24f4c881), 2 (dccbad0d), 3 (8055b590), 4 (349aa7c0), 5a (46e6dfd7, a55ff8c3), 5b (a62f8fcb, 1fa0ca81), 6 (c533ade9), 7 (80f9ef93), 8 (e0b57eed) merged; lows and #3937 after them (a1de88d3, fc4ccb56)

As first written: planned 2026-12-07, design LOCKED by the owner 2026-12-06 (styles B and D with the chosen treatments, review
questions Q1-Q16 all answered). Nothing built. Builds after the metadata work (C1, X) and after the Workbench first slice
("one header, one look"); the backend cuts 1-4 do not wait for the chrome, the page cuts 5a-8 are built on its tokens.
Mockups: [on-this-day-mockups/](on-this-day-mockups/) (`index.html`, `style-b.html`, `style-d.html`, `treatments.html`,
`treatments-notes.md`, copied from the design session; their people are fictional; the index links to style A and C and
to screenshots that were not copied). The mockups are a look, not code: they build with `innerHTML` and `Math.random`,
which the port may not.

Live count: counted read-only 2026-12-07 through `db.readonly_uri`, the six libraries; past years only, 2026 left out as
Today leaves it out:

| | photo_index | ridge-track | youth-orchestra | dance_school | harbour_parkrun | app_store |
|---|---|---|---|---|---|---|
| photos (clips) | 60,390 (2,927) | 2,187 (5) | 1,935 (159) | 1,284 (4) | 1,309 (0) | 19 (0) |
| undated / this year (left out) | 74 / 1,779 | 0 / 1,055 | 6 / 426 | 0 / 698 | 4 / 655 | 0 / 19 |
| dates holding past-year photos | 4,075 | 18 | 23 | 2 | 4 | 0 |
| month-days with no photo: day / week (+-3) | 0% / 0% | 95.1% / 78.4% | 93.7% / 71.3% | 99.5% / 97.8% | 98.9% / 92.3% | 100% |
| fallback reached, of 366 days: day / week / month / nearest | 366 / 0 / 0 / 0 | 18 / 61 / 104 / 183 | 23 / 82 / 200 / 61 | 2 / 6 / 22 / 336 | 4 / 24 / 63 / 275 | busiest days (no past year) |
| photos a day across years: median (p10-p90, max) | 137 (62-275, 947) | 0 (max 216) | 0 (max 175) | 0 | 0 | - |
| a week: median (p90); a month: median (min-max) | 1,046 (1,646); 4,889 (2,815-7,832) | 0 (72); 15.5 | 0 (102); 98.5 | 0; 0 | 0; 0 | - |
| years on one month-day: median (max) | 11 (35) | | | | | |
| photos in a minute shared with another (burst) | 52.3% (11,692 minutes) | 76.2% | 80.8% | 95.6% | 91.3% | |
| a card's best photo has a face (median faces, p90) | 94.3% (4, 20) | 100% | 82.6% | 100% | 100% | |
| clips a month-day: median (p90); days with a clip | 6 (17); 91.8% | 0; 0.5% | 0; 4.9% | 0 | 0 | 0 |

Data facts the cuts rely on (photo_index unless named): **1970-01-01: 0** in every library (no epoch rule is written).
**The 1st-of-month pile is batch-dated photos**: 1,291 photos on a 1st share one exact second with four or more others
(115 seconds; 875 of the 1,636 photos before 1990 sit on a 1st), about 108 a 1st against a typical day of 137 (79%, far
over the owner's 1% bar); the 1sts without them hold 174 a 1st, in line with other days (156). Midnight 00:00:00 holds
1,459 (dated by folder: real days, kept). **Feb 29**: 73 photos, one year. 00:00:01-03:59: 512 photos; New Year's Eve
after 18:00: 235, Jan 1 00:00:01-03:59: 42. Clips dated by QuickTime CreateDate alone: 2,097 (youth-orchestra 128): the reader
already gives them local time (`core/dates.py`), so review item A10 is closed by the trunk. Screenshots: 1 PNG, 0 named
`Screenshot*` (no screenshot filter is written). Rated 1 star or more: 1,862 (ridge-track 134, youth-orchestra 65, dance_school 306).
Exact copies on one date: 196 by fingerprint, 92 by DocumentID (the minute fold takes them: copies share their `taken`).
The cloud (exact tag nodes, people apart, tally's rule): a day holds median 16 tags and 16 people (12 and 13 with 2 photos
or more; p90 26 and 31), a week 57 and 49 (49 and 40), a month 133 and 124.5 (121 and 109): the 30 / 15 caps bind on week
and month. Group nodes in a day's window: median 2 (37 group nodes on 12,493 photos); nodes hidden from autocomplete: 1
(313 photos); bucket nodes on photos: 0. People a named face gives that `photo_people` lacks: 0 in every window; people
`photo_people` gives with no face: median 2 a day, 7.5 a week, 19 a month (so the cloud counts `photo_people`, as the grid
does: review A6 measured). Unnamed faces a hidden person could hide behind: median 172 a day in photos with a person row,
42 in photos with none. `tally(ALL)` 242 ms warm, `tally` of June across years 31 ms; the day read for Jun 14 (130 rows,
faces counted) 4.3 ms, `EXPLAIN QUERY PLAN`: MULTI-INDEX OR of `idx_photos_taken` ranges, faces by `idx_faces_photo_id`
(with `+f.excluded = 0`). Longest settings value today: 283 characters. Not counted here: the hero bytes and decode time
(review M10): a sandbox browser timing, the first step of cut 5a.

Domains: Views and AI (owner of cuts 1-3, 5a-7); Data (cut 4's storage); People (reviews 3 and 4: persons by id, a hidden
person); Media (reviews 2, 5a, 6, 7: clips as posters, never the hero, played on a tap, exported as the poster; no Media
code); Files (reviews nothing unless cut 5a's timing asks for a mid-size cached copy beside the thumbnail, then that is a
Files change of its own, planned); Integration (routes in cuts 2-4, the page wiring in 5a and 6, the Home tab in 8, the
contract rows and scenario list in every cut).

## Mechanisms and their one place

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| The photos of a range of month-days across a span of years (a window), batch-dated 1sts left out | `tagpup/store/library_view.py`: a member kind `DAY`, `Source(DAY, (md_from, md_to, first_year, last_year))`, one `taken` range a year OR'd as `_months_of` does; a range whose `md_from` is after its `md_to` wraps the year end (Dec 27..Jan 2: Dec of Y and Jan of Y+1) | Views | new kind beside MONTH |
| The window in the page's words and in a URL (chip text) | `tagpup/services/library_view.py` `source_of` / `described` | Views | existing, extended |
| Which window a device date asks for: day, week (the day +-3, wrapping), month (the calendar month); Feb 29 shown on Feb 28 and Mar 1 of a non-leap year; years up to last year | `tagpup/services/today.py` `window_of(md, year, scope)` | Views | new |
| The window's picks in one read: id, taken, kind, size, non-excluded faces counted and the largest box, rating, title | `tagpup/store/today.py` `picks(conn, source, hidden)`, over the `DAY` scope | Views | new |
| A photo's title on a card | `library_view.caption_sql("p.captions")` (the indexed form of `fields.title_of`) | Views | existing, reused |
| Burst fold (one a minute), hero rule (most faces, then largest face, then rating, then id; never a clip), 5 picks a card, card title, fixed per date | `tagpup/services/today.py` | Views | new |
| The fallback: day, week, month, the nearest month-day with past-year photos, then the busiest dates in turn (every year), each with its reason | `tagpup/services/today.py` `story(...)` | Views | new |
| The cloud's counts | `tagpup/store/library_view.py` `tally(conn, ids=the photos Today shows)` against `tally(source=ALL)` | Views | existing, reused |
| The cloud's baseline kept between requests | `tagpup/services/today.py`, keyed by `store/generations.values(conn)` | Views | new cache on the existing counter |
| Which tags the cloud may show: exact nodes, not a person node, not a group node, not hidden from autocomplete (`taxonomy.hidden_tags`) | `tagpup/services/today.py` `cloud` | Views | new filter on existing rules |
| A person over the wire | `person_ids.Directory` (`id:<n>`, the name beside it for the owner's page) | People | existing |
| The hidden photos, people and days, kept in the library, journaled, in History, undoable | three settings `today.hidden_photos`, `today.hidden_people`, `today.hidden_days` declared in `tagpup/core/validation.py` `SETTINGS` (a group whose `app` is `today`, so no gear dialog lists it), written only by `settings.change` with an edit (as `edit_ignored` does) | Data | existing mechanism, three new keys; **no migration** |
| Hide and unhide (a photo by id, a person by node id, a month-day every year) | `tagpup/services/today.py` `hide`, `unhide`, `hidden` | Views, over Data's `settings.change` | new |
| The hidden applied to the picks and the cloud | `tagpup/store/today.py` `picks` (one where clause), the cloud tallying the ids it returned | Views | new |
| Routes: `GET /api/today`, `GET /api/today/cloud`, `GET /api/today/hidden`, `POST /api/today/hide`, `POST /api/today/unhide` | `tagpup/web/tagpup_routes.py`; documented in `docs/SPEC_TAGPUP_GUI.md`; the two writes classified in `name_faces_routes.GUARDED`; all `THIS_PC_ONLY` with the views (the phone
reaches them through Tailscale Serve from this PC's own address, DECISIONS 2026-11-14, as it does `/api/library/*`) | Integration | new routes |
| A hero's bytes (1,600 px desktop, 1,080 px phone) | `/api/photo-file?size=` (`photo_actions.page_copy`) spelled by `web/common/file-addresses.js` | Files | existing, reused |
| Thumbnails and clip posters; a clip played | `/api/photo-thumb` (`services/thumbnails`, `files/thumbs.poster`); `/api/video-file` by `file-addresses.js` | Files, Media | existing, reused |
| The hero's colours and the blurred fill | in the browser from the cached 300 px thumbnail (canvas), `web/common/today-colours.js`; nothing stored | Views | new |
| The treatment's numbers (frame, tilt 5 deg, depth 1, vignette 5%, Ken Burns, parallax, Calm) and the seeded layout (from photo ids and the date, never `Math.random`) | `web/common/today-treatment.js`, read by the CSS variables and by the export painter | Views | new |
| The desktop Today page | `web/tagpup/today-*.js`, state in `state.js`, requests through `api.js`, elements through `dom.js` | Views | new |
| The phone Today screen, the first tab and the opening screen | `web/tagpup/mobile-today.js` as a screen of `mobile-screens.js`; `mobile-tabs.js` (`OPENS`) | Views, Integration | new; existing changed |
| The image export: shape, details, the share sheet or a download | `web/common/today-export.js` (canvas, fed by `today-treatment.js`) | Views | new |
| Home as the first rail tab, the app opening on it, the sidebar hidden on it | the Workbench chrome (`web/common/chrome.js`, after its first slice) | Integration | existing (Workbench) |

**Decided here (the main session, from the owner's answers; no owner question):**
- **Storage of the hidden lists is the library's settings, not a table** (review D1 (i)): no migration, journaled, a
  History line each ("change settings"), undone from History; the page's "Hidden. Undo" is an unhide (a new change), which
  a later hide cannot refuse as a History undo can. A list is ids or `MM-DD` texts on one line, checked by the existing
  `list` rule kind (no new rule type, so `validate.js` needs none). If the Data owner refuses settings at cut 4's review,
  cut 4 owns the feature's ONE migration (`today_hidden(kind, key)`), and waits for "one migration in flight".
- **The current year is left out of the on-this-day windows only.** The last rung of the fallback (a library with no
  past-year photo, app_store's shape) shows the busiest dates of any year in turn, one a day, as owner answer 2 ("a
  one-event library falls back to its busiest days").
- **Fallback threshold N = 1**: a window with no photo widens (Q16: a year needs one photo for a card). photo_index never
  falls back (0 of 366 days).
- **No cap on the years**: every past year holding photos gets a card (photo_index: median 11, at most 35), newest first;
  5 picks a card and "N more".
- **The day's edge is midnight** (512 photos between 00:00:01 and 03:59; owner question 3 below may change it).
- **Batch-dated 1sts leave every Today window** (owner Q11: over 1% of a typical day): a photo on the 1st of a month whose
  exact `taken` second is shared by 5 or more photos. They stay in the Library. Owner question 1 asks whether the Month
  window keeps them.
- **A hidden person is a node id.** A merge leaves the merged-away id hiding nobody; the Hidden list shows it as "no longer
  a person" with Unhide (owner question 2). A hidden photo removed and indexed again is a new id: its hide is gone (said in
  the Hidden sheet's help line). Ids with no row are left out of what the sheet lists, never written away.
- **The cloud counts the photos Today shows** (`tally(ids=...)`), and the grid a click opens (the `DAY` source and the
  item) holds exactly that count, hides or none: the `DAY` source is the window as Today shows it, what the library hides
  from Today one clause of `store.library_view.day_window` (#3942, decided in cut 5b), so a card's "See all N" opens N too.
  The Library still holds the hidden photos in every other view (their month, folder, tags).
  `tests/test_the_today_cloud_opens_its_grid.py` and `tests/test_hiding_from_today.py` state it.
- **"Names never" binds the export**, not the owner's page: every tailnet device is the owner's view today (DECISIONS
  2026-11-14); a viewer role (family-read-only-access-over-tailscale.md) would show Today without names.

**Steady-state writer.** Today is a read; a photo added or changed afterwards is in the index by the indexer and sync as
every photo is, and appears on the next open of Today (Q16: no live refresh). The hidden lists have one writer
(`services/today.hide`/`unhide` through `settings.change`); a snapshot restore puts them back with the library.
**One-offs: none.**

## Cuts, in order (each one concern, within about 1,200 lines; every worker launch cites `Plan: docs/plans/on-this-day.md`)

**Cut 1 as built (2026-12-07).** `store.DAY`, value `(md_from, md_to, first_year, last_year)`, spelt over the wire
"MM-DD..MM-DD,YYYY..YYYY" (`services.library_view.day_of` reads it, `day_text` writes it; the pages' `library-source.js`
reads the same text, its chip and header in words, "June 14, 1990 to 2025"; `navigator-model.js` puts it under Dates).
`store.day_window` makes one `taken` range a year of the years `idx_photos_year` holds, each up to the day after
`md_to`, so a day ends at midnight as the stored text reads; a wrapping window is one range from December of a year to
January of the next, read for each year whose December or next January holds a photo. **How the window kinds are told
apart for the batch-dated 1sts:** the source carries no scope; a batch-dated photo stands for its month, so a window holds
it only when it holds that whole month (its 1st and its longest day, 02-29 for February). So cut 2's `window_of` gives the
Month window as MM-01..MM-<longest> (02-29 in any year), and a day or week window, holding a 1st but never a whole month,
leaves them out. The ranges are asked as `p.id IN (SELECT ...)`: their bare OR under the grid's `ORDER BY p.taken` had
SQLite walk `idx_photos_taken` from the first range to the end of the library (Jun 14 on photo_index: 73 ms, against 0.1
ms sought range by range). Measured read-only on photo_index: Jun 14 130 photos, the week of Dec 30 1,837, June 5,919
(the sum of its MONTH sources), Feb 28..29 165, Feb 29 73; the day windows of the twelve 1sts leave out 1,291 photos.

**Cut 2 as built (2026-12-07).** `store/today.py` `picks(conn, source)` (no `hidden` yet: cut 4 adds it), two statements over `day_window`'s clause, photos and their faces not excluded, no BLOB; the rating is `XMP:Rating`, else `EXIF:Rating`, else 0 (`json_extract` of raw_metadata: no column holds it; integers 0-5 in photo_index). `services/today.py` `window_of`, `story` (one read transaction). Built beyond the table: each card carries `ago` and its own one-year `window` (what its grid opens, so the page builds no window); `title` is the year's most common photo title, `ago` gives "N years ago"; `more` counts the year's photos in the window not picked (the grid's, bursts included); a burst folds photos and clips apart (a clip is never folded under a photo); `fallback` is always present (null when the window asked holds a photo), `shown` the rung, `reason` a sentence; the window's first year is the library's first plausible year held. `/api/today` is in `THIS_PC_ONLY` with the views: Tailscale Serve reaches the server from this PC's own address (DECISIONS 2026-11-14), so the phone is answered as `/api/library/*` is. Read-only on the six libraries, 2026-12-07: photo_index never falls back (Jun 14 day 21 ms, 11 cards; the week of Dec 30 86 ms, 38; June 254 ms cold, 35); ridge-track, dance_school and harbour_parkrun reach the nearest day, youth-orchestra the month, app_store its busiest days.

**Cut 3 as built (2026-12-07).** `services/today.cloud(library, window, raw, limit)`, `GET /api/today/cloud?window=&raw=&limit=`: the page sends the `window` value `/api/today` answered (or a card's), so the fallback ladder is not walked twice and the cloud is of exactly the window shown. The ids are `store.today.picks`' (cut 4's `hidden` reaches the cloud there), tallied by `store.library_view.tally(ids=...)`, which now joins the caller's read transaction: picks, both tallies and the tree are one snapshot. The baseline `tally(ALL)` is a `store.generations.Cache` on photos, faces and taxonomy, keyed by the library file. A "group" is the code's (`person_ids.People.groups`: a node holding faces with nodes under it); the census's 37 "group nodes" are every branch on a photo, of which 33 non-face branches stay as keywords (a finding asks the owner). Each item carries the `source` its grid opens (`keyword_only` of the tag, `person` of the person's tag), so `Search(all_of=(window, source))` holds exactly `count` photos. `limit` is 1 to 30 (none: 30). Read-only on 2026-12-07 (warm; the first ask of a library adds the baseline, about 260 ms on photo_index): photo_index Jun 14 130 photos, 35 items of 2 photos or more, 30 listed, 29 ms; the week of Dec 30 1,837 photos, 116, 30, 63 ms; June 5,919 photos, 263, 30, 170 ms; ridge-track (nearest day) 31 photos, 10 people, 5 ms; youth-orchestra (month) 99 photos, no tag or person, 4 ms.

**Cut 8 as built (2026-12-08).** Home is the rail's first entry (`id: 'home'`, the home icon, `#today`); the page opens on it when its address names no view, no folder and no hash, decided in `today-page.js` beside the rest of Today's reading of the address (the plan's table put it in `chrome.js`, which knows nothing of TagPup's `?view` and `?path`). The sidebar was already put away under Today (`body.today-open`). A new place of the page (`history-entries.js pushEntry`) drops the hash and says so with a `hashchange`, so a grid opened from Home closes it and Back returns to it; a folder's replaced address keeps it, so a refresh under Home does not close it. The gear's Today and the bar's Library button are gone: the rail's Browse is the way out. Every page test's server answers `/api/today` as the real route does a library with no photo (`today_replies.json` `nothing`), and the harness's `openFolder` presses Browse first, as the owner does.

| Cut | Domain (reviewers) | What | Lines | Its "removes as many as it adds" line |
|---|---|---|---|---|
| **1. The window kind** | Views | `DAY` in `MEMBER_KINDS` and `RANGED`, its scope in `_source_scope` and `_union_scope` (one range a year from `idx_photos_year`'s years, wrapping), the batch-dated-1st clause, `source_of` / `described` / the chip text and URL form both pages already read; a plan test beside `tests/test_library_view_plans.py` (a SEARCH, never a SCAN) | ~450 | new feature, owner-requested; adds a kind, no second reader of `taken` |
| **2. The day read and its route** | Views (+ Integration: route; Media: clips) | `store/today.py` `picks`, `services/today.py` (`window_of`, fold, hero, cards, titles, fallback and its reason), `GET /api/today?md=MM-DD&year=YYYY&scope=day\|week\|month` -> `{window: source, years: [{year, title, picks: [{id, kind, width, height, mtime, faces, focus}], more}], hero: id, fallback?: {reason, shown}}`; SPEC | ~800 | new feature |
| **3. The cloud** | Views (+ People) | `services/today.cloud` (tally of the shown ids vs the cached `tally(ALL)`, lift = share here / share overall, score count x log2(lift), a raw-count toggle, the tag filter, at least 2 photos, `limit` 30 or 15), `GET /api/today/cloud`; people as `id:<n>` | ~450 | reuses `tally`: no second counter |
| **4. Hiding** | Data (+ People, Views) | the three settings keys and their group, `services/today.hide/unhide/hidden`, the routes (classified), `picks` dropping hidden photos, every photo whose `photo_people` holds a hidden person, hidden month-days | ~600 | new feature; uses the settings change, no table |
| **5a. Desktop Today: stage and wall** | Views (+ Integration: page wiring) | first the sandbox timing (hero bytes and decode, 1,600 px, local and share, cold; review M10) as the baseline; `today-treatment.js`, `today-colours.js`, `web/tagpup/today-*.js`: stage (full bleed, Ken Burns, parallax, Calm under reduced motion), one collage card a year (taped print, tilt, vignette), date picker and day/week/month, "Today" when the date has passed; a temporary entry until cut 8; captions in the system font | ~1,000 | new feature |
| **5b. Desktop cloud and hide** | Views (+ People) | the cloud under the stage (a click opens the Library grid on `Search(all_of=(the window, the item))`), hide on the lightbox, card and cloud, the Hidden sheet inside Today, the Undo toast | ~600 | new feature |
| **6. Phone Today** | Views + Integration (+ Media) | `mobile-today.js`: year stories (tap through, segmented progress, a swipe that does not fight `swipe.js`), blurred 300 px thumbnails until a story opens, then 1,080 px for the next one only; crop to fill only when the photo's shape is close to the screen's, else fit on the hero's colours; the cloud (15) below the story; the Hidden sheet in the screen's menu; Today the first of five tabs and the opening screen | ~900 | removes the tab bar's "Library opens first" rule it replaces |
| **7. The image export** | Views (+ Media) | `today-export.js`: focus one photo, a year, a day, week or month; the shape (square, mobile 9:16, desktop 16:9); details (date, caption, names) each off by default; `navigator.share({files})` where `canShare` says yes, else a download; the canvas carries no metadata; a clip is its poster | ~900 | the painter and the CSS read one treatment module: no second copy of the look |
| **8. Home in the rail** | Integration (+ Views) | Home the first rail tab (a home icon), the desktop app opening on Home, the sidebar hidden on Home, a deep link still opening its page; on the Workbench chrome | ~150 | removes the temporary entry of cut 5a |

About 5,850 lines in 9 merges. Cuts 1-4 are server reads and writes with no page and do not wait for the Workbench; 5a-8
are built on its tokens after its first slice. Each leaves the trunk whole.

## DECISIONS rows to write when built

| Cut | Row |
|---|---|
| 1-2 | THE ON-THIS-DAY WINDOWS (owner, 2026-12-06, Q1-Q3, Q11, Q16): the device's date; week = the day +-3 wrapping the year end; month = the calendar month; Feb 29 on Feb 28 and Mar 1 of a non-leap year; past years only; one photo makes a card; bursts folded by the minute; hero = most faces, then largest face, then rating, fixed per date, never a clip; the fallback ladder with its line; batch-dated 1sts left out |
| 3 | THE CLOUD (owner, 2026-12-06, Q12): people and tags only, exact nodes, no group or hidden nodes, at least 2 photos, 30 desktop / 15 phone, counted as the grid counts |
| 4 | HIDING FROM TODAY (owner, 2026-12-06, Q4, Q5): a photo, a person (every photo tagged with them, group photos too; untagged faces can still show) and a month-day in every year, per library, in the library's settings, a History line each, undoable; the list lives inside Today |
| 5a | TODAY'S CAPTIONS USE THE SYSTEM FONT (owner, 2026-12-06, Q15): on every page, taped prints keep the tape and lose the handwriting; extends 2026-11-23 THE PHONE KEEPS THE SYSTEM FONT |
| 6 | THE PHONE OPENS ON TODAY (owner, 2026-12-06): Today is the first of five tabs (Today, Library, Photos, Filter, Libraries) and the screen the page opens on; revises phone-redesign.md's answers of 2026-11-23 (four tabs, Library first) |
| 7 | THE EXPORT IS AN IMAGE THE SHARER SHAPES (owner, 2026-12-06, Q3 revised by Q7): no links, nothing hosted; the sharer picks the shape and whether to add the date, the caption and names, each per share, the default carrying none |
| 8 | THE DESKTOP OPENS ON HOME (owner, 2026-12-06, Q9): Home is the first rail tab, the app opens on it, the sidebar is hidden on it |

## How each cut fails, and what settles it

- **Rapid clicks** (5a, 6): date presses and scope switches send a request each; the page draws only the reply to the last
  (a request number in `state`). Two hides of one photo: the second edit finds it listed and changes nothing (`changed` 0).
- **Switching library mid-load** (5a, 6): `api.js` names the library in each URL; a reply for the library left is dropped
  by the page's library check, never drawn over the new one. The cloud's baseline is per library (its own connection and
  generations).
- **Two at once** (2-4): the read is one read transaction (`db.begin`), so picks and counts agree while the indexer writes;
  two tabs or the CLI hiding at once: each hide is an edit applied to what the change reads under the write lock, so both
  land; a hide whose list moved between its read and its write reads it again and edits it again (3 turns, `today._changed`), nothing lost, a History line each.
- **Interrupted part-way** (4, 7): a hide is one transaction, there or not; an export writes nothing on the server, a
  cancelled share sheet leaves nothing.
- **A one-event or sparse library** (2): ridge-track reaches the nearest-day rung on 183 of 366 days, dance_school on 336;
  app_store has no past year: its busiest dates in turn. The line says what is shown and why. A library with no dated
  photo at all says so and offers the Library.
- **Feb 29** (1, 2): 73 photo_index photos; the window on Feb 28 or Mar 1 of a non-leap year holds them (one `taken` range a
  year spans the text "MM:29" whether or not the year had one). On Feb 29 itself the window is that day.
- **The year end** (1, 2): the week of Dec 30 is Dec 27-Jan 2, Jan 1-2 shown under the earlier year.
- **A clip in the day** (2, 5a, 6, 7): 91.8% of photo_index days hold one (median 6): a poster on the wall, played on a
  tap, never the hero, exported as its poster.
- **A hidden person's group photo** (4): every photo whose `photo_people` holds them leaves Today, group photos too; the
  same photo stays in the Library; an untagged face of them can still show (median 42 unnamed faces a day sit in photos
  with no person row): the Hidden sheet says so.
- **Photos indexed while open** (2): appear on the next open; the page keeps its date past midnight and offers "Today".
- **A read that fails** (2, 5a, 6): a library being migrated answers 503 and the page waits (`api.js`); a hero on a share
  asleep keeps its 300 px thumbnail, said by nothing alarming; a thumbnail that cannot be made is the placeholder.
- **The phone over Tailscale** (6, 7): the routes answer the tailnet (none `THIS_PC_ONLY`); Serve's HTTPS makes
  `navigator.share` with files available; the data cost is bounded by Q14 (blurred thumbnails, one 1,080 px ahead).
- **Privacy** (7): the painter is given only the picks the read returned (hidden photos never reach it); text on the image
  is the year and "N years ago" unless the sharer ticks the date, the caption or names for that one export; the file name
  holds no name and no caption, and the date only when the image shows it; a frontend guard checks that no name, tag or
  path reaches the painter's text with the boxes unticked.
- **Determinism** (5a, 7): the tilt and layout are seeded by the photo ids and the date, so a reload and the export show
  what the screen showed.

## Tests (each file owned and mapped in `tests/owners.py`)

`tests/test_today_across_the_years.py` (Views, scenario: "Feb 28 in a non-leap year", "the week of Dec 30", "a burst
folds to one", "ridge-track's shape falls back with its reason", "the same date twice gives the same hero", "a batch-dated
1st is left out"); `tests/test_the_today_cloud_opens_its_grid.py` (Views, scenario: count equals the grid with nothing
hidden, exactly the hidden photos more with a hide); `tests/test_hiding_from_today.py` (Data, scenario: hide a person,
restart, still hidden, their group photo still in the Library; Undo; History lists it; two tabs); the `DAY` plan in
`tests/test_library_view_plans.py`; frontend `scenario-opening-today.test.mjs`, `scenario-today-on-the-phone.test.mjs`,
`scenario-sharing-a-day.test.mjs`. Rows through `tests/photo_rows.py`, a home of their own, replies taken from fixtures the
real routes wrote.

## Questions only the owner can answer

1. The batch-dated 1sts (1,291 photo_index photos, mostly scans dated to a month) leave the day and week windows: should
   the Month window keep them (they are that month), or do they leave Today entirely? Recommended: kept in Month.
2. A hidden person merged into another person: should the hide follow to the person kept? Recommended: no (the
   merged-away id hides nobody and the Hidden sheet says so; hiding the kept person is one press).
3. The day's edge: midnight, or about 4 am so a New Year's Eve party is one day (512 photos fall between 00:00:01 and
   03:59; 235 on New Year's Eve evening, 42 in the small hours of Jan 1)? Recommended: midnight.

## Owner answers (2026-12-07)
- A day ends at midnight in the local user's timezone (the device's), not about 4 am.
- The Month window keeps the batch-dated 1sts; only the day and week windows leave them out.
- A hide does not follow a person merged into another (decided, not asked: a merge is a new person to hide).
