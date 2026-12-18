# Timeline scrubber: a year/month strip on the grid's edge, desktop and phone; a tap or drag jumps the view to that month by Date Taken, one request

Status: built 2026-12-18 (claude/scrubber at 4e3d6cc72; scenario V58). Approved by the owner 2026-12-13 ("year/month strip on the grid edge (desktop + phone), jump by Date Taken, one per-month counts request"); planned by the Views owner 2026-12-18 from a read-only sweep of main at 9b349627a. Presentation defaults taken by the main session (owner may change them on sight): the rail on the right edge of the grid, years labelled and months on hover (desktop) or as ticks with a bubble (phone); no "No date" entry when a view has no undated photos.
Live count: photo_index 60,401 photos in 436 months, 37 undated, biggest month 661, biggest person 15,969 photos (counted read-only 2026-12-18); the other five libraries 1,284-2,187 photos in 3-22 months. 0 photos whose Date Taken text is not "YYYY:MM"-shaped. Largest collection 307, largest folder 400: no strip there.
Domains: Views (all three cuts); integration reviews the seam: two fields added to the /api/library/ids reply.

**What the sweep found.** The page already holds the whole ordered id list of a view (`GET /api/library/ids`, `MAX_IDS` 200,000; `web/tagpup/library-source.js` `loadLibraryIds`, `lib.ids`), and both grids are the same `createVGrid` with `scrollToIndex(index, 'start')` (`web/tagpup/vgrid.js`; desktop `grid.js`, phone `mobile-grid.js`). So a jump is `grid.scrollToIndex(offset)` into the list already held: no new server request, no cursor, no new ordering. In the Date Taken orders the list is `ORDER BY p.taken[ DESC], p.id[ DESC]` with the undated after, by id, both directions (`tagpup/store/library_view.py` `_ids_of`; `source_ids`/`view_ids` one transaction). A month is a prefix of `taken`, so each month's photos are one contiguous run of the list: per-month counts are the run lengths of the listed ids' month key, read beside the ids in the same statement, exact against the list by construction.

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
|---|---|---|---|
| The per-month counts of a view: run lengths of the listed ids' month key, read beside the ids in the one Date Taken statement of the one transaction (the viewer's withheld photos out, the Photos/Videos filter applied, a cut list's counts of the ids sent) | `tagpup/store/library_view.py` `_ids_of` (TAKEN, TAKEN_DESC), returned through `view_ids`; `services.library_view.ids` adds `months: [{"month": "YYYY-MM", "count"}]` in the list's order and `undated` | Views | existing: extended; `[]`/0 for the other orders |
| The month key of a Date Taken text ("2019:06:14 ..." -> "2019-06") | `library_view.py` `month_of(taken)` beside `month_range`; `date_counts` reads through it, its inline check deleted | Views | new function; one copy fewer |
| The order itself (Date Taken, then id; undated after, by id; never mtime) | `_ids_of`, unchanged (DECISIONS 2026-09-28, 2026-12-12) | Views | existing: reuse |
| How a jump lands: the cumulative offset of the months before the one chosen, in list order, into the id list the page holds; `grid.scrollToIndex(offset, 'start')` | `web/tagpup/date-strip.js` (new; one module for both pages, given a host {grid(), scroller, lib()}), using vgrid.js `scrollToIndex` and `lib.ids`, `lib.months` | Views | new page module; no new request |
| Which month the view is at, as it scrolls | date-strip.js from `grid.extent().viewFrom` against the same offsets | Views | existing: reuse |
| A month's words ("June 2019") | library-source.js `memberLabel({kind:'month', value})` | Views | existing: reuse |
| A photo deleted from the open view | library-source.js `dropPhotos` also takes one off the run holding the dropped index; the strip, like the list, is of the list as read until Refresh view | Views | existing: extended |
| The strip's place on the page | desktop: a thin vertical rail at the right edge of the grid column (index.html, style.css); phone: a 24 px rail on the right of the Grid screen, years labelled, months as ticks, a bubble naming the month under a finger (mobile.html, mobile.css), `touch-action: none` on the rail alone | Views | new |

Steady-state writer: none needed. The counts are read from the id list's own statement at each read of the view (open, Refresh view); no derived table; a photo added, dated, shifted or deleted afterwards is in the next read as the list is.
One-offs: none.

Where it shows: the desktop library grid in every view kind (all, folder with subfolders, keyword, person, year, union, search) and the phone's Grid, only in the two Date Taken orders and only when the list has two or more months. Not on a folder read from disk (no server id list; a page-side count would be a second owner), Recent, On This Day, collections or albums.
Undated photos: after every dated, by id, in both directions (unchanged). The strip shows them as its last entry, "No date (N)", when N > 0; a tap lands on the first undated.
Orders other than Date Taken: the server sends `months: []`; no strip.

Query plan (photo_index, warm, statement time): all photos `SEARCH p USING COVERING INDEX idx_photos_taken (taken>?)`, 35.9 ms against 23.5 for ids alone, plus 8.5 ms run counting; a keyword of 15,969 unchanged plan (`idx_photo_tags_tag`, temp B-tree for ORDER BY), +7 ms; year `idx_photos_year`, 0.3 ms. Rejected: a second `GROUP BY substr(taken,1,7)` statement (22-59 ms, temp B-tree, and a second statement that must agree with the list by convention). No BLOB selected.

How it fails:
- A view of 200,000 photos: live 0 (largest 60,401). About +70 ms at 200,000 by the measured rate, under the 300 ms budget with the ids read. A cut list's strip ends where the list ends (`complete: false` as today). Measured as a click in cut 2 (open All photos, sandbox, browser, baseline first).
- A library switched while the view loads: the months travel in the ids reply and are dropped with it (library-source.js `current()`). No new race, no new request.
- Rapid drags: page-only; pointer moves coalesced to one `scrollToIndex` an animation frame; the cards are asked as any scroll asks them (FETCH_DELAY_MS, two batches in flight, left-behind ones cancelled). Test: a drag through 60,000 indexes asks for at most two batches.
- The phone at 390 px: 24 px rail, years alone labelled; the rail takes no vertical scroll of the grid.
- Oldest first: the server sends the runs in the list's order; the page sums in that order. No direction rule on the page.
- A viewer: the list is the viewer's (store.withhold at `_open`); the counts are of it.
- A date edited or a time shift: the list is not reordered until Refresh view (SPEC); neither is the strip.
- A failed ids read: no strip, as no grid.

Cuts (each Views, within budget, each worker brief cites `Plan: docs/plans/timeline-scrubber.md`):

| Cut | Delivers | Lines |
|---|---|---|
| 1 | Server: `_ids_of` reads `(p.id, substr(p.taken,1,7))` in the Date Taken orders and counts runs; `view_ids` and `services.library_view.ids` answer `months` and `undated`; `month_of` beside `month_range`, `date_counts` through it; SPEC_TAGPUP_GUI.md says the two fields; the contract-table row. Scenario V58 in tests/test_library_views_scenarios.py (equal dates across a month and a page boundary; undated last both directions; Videos filter; a viewer's withheld photos; oldest first; a cut list's months sum to the ids sent); test_library_view_plans.py traces the statement on idx_photos_taken. | ~250 |
| 2 | Desktop: web/tagpup/date-strip.js, index.html rail, style.css; library-source.js keeps `months`/`undated`, `dropPhotos` adjusts; wired at the end of main.js; charter and docs/OWNERS.md scope name date-strip.js. tests/frontend/scenario-jumping-by-date.test.mjs (V58). Browser timing of "open All photos" and "jump to a month" in a sandbox, baseline first. | ~500 |
| 3 | Phone: mobile-grid.js wires date-strip.js with the phone host; mobile.html rail; mobile.css at 390 px; the phone scenario test extended. | ~350 |
