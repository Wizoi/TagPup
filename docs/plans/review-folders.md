# Folders to review are answered in Admin, at once; and the Resources graphs say what is high

Status: built 2026-12-25 (kept-list d2a4c1496, resource-graphs 8e5229cd7, in-admin c5260f7b3). Three units; no migration. Built on the trunk after the stage of
[after-admin.md](after-admin.md) closes (its address-wording edits the same pages' tests and docs).

The owner, 2026-12-25, of "2 folders waiting for review" in Needs attention: "saw a note about new folders. clicked on it
and it jumped to faces with this prompt that took a long time to load." (#5846, #5847). And of the Resources tab: "These
graphs do not have a vertical axis, and no idea if those bars that reach to top are High or normal, we should have a
yellow/red line and some simple vertical naming." (#5848)

Live count (2026-12-25, read-only): of 8 libraries, 1 has folders to review: 2 folders, 5 photos; the most in any kept
record is 2. Its newest whole sync took 62 s; of the 200 records kept for it, 9 could not look at every folder. Resources,
the week's most against the ceiling: TCP held 35 of 2,000; TIME_WAIT 21 of 4,000; UDP 4 of 200; processes started 61 of 200;
handles 6,866 of 40,000; ports listened on 31, no ceiling. 25 events are marked, each a full-height bar in each graph.

Domains: Files and sync, with Data (kept-list); Integration and apps, with People (in-admin); Integration (resource-graphs).

Decision for kept-list: the owner's report of 2026-12-25 above, "took a long time to load" (#5847).
Decision for in-admin: the owner's report of 2026-12-25 above, "it jumped to faces" (#5846).
Decision for resource-graphs: the owner's words of 2026-12-25 above, "we should have a yellow/red line and some simple
vertical naming" (#5848).

## Who owns what

| Rule | Its one owner |
|---|---|
| Which folders wait to be reviewed | the list in the record of the whole sync begun last that saw every folder (`tagpup.store.job_runs`), less what is ignored, held or, in a library with roots, under none of them now (`tagpup.services.sync`) |
| Walking a library's folders again | a sync of the whole library: "Sync now" in its row, the nightly job, the watcher's catch-up |
| A folder chosen for the library | `tagpup.services.libraries.add` (recorded as added, then queued); Include goes through it |
| Why an Ignore would be refused | `tagpup.services.settings.ignore_refusal` |
| Which ceiling a graph's figure is held to, its words, unit, where it warns and how the most of the days stands | `tagpup.services.resource_health` (FIGURES, LIMITS), from `tagpup.core.resources` |

## kept-list: the count and the list come from the newest whole sync's record (#5847)

A whole sync already finds the folders to review and keeps them in this process's memory for the count. The record it
writes in `job_runs` holds the count alone, so a restart, or a sync by another process, loses the list; and the list the
owner opens is a second walk.

- **The record holds the list.** `job_runs.record_sync` is given `[{path, photos}]` by a whole sync that looked at every folder
  and keeps it in the row's JSON under a key of its own, each path as a stored path is (`store.roots.to_row`, read back by
  `from_row`: a library with roots keeps `@root/rel`). `_sync` takes the key out, as it does `in_step`, so no reader of a
  sync's counts meets a path; one reader gives it: among the whole
  syncs that hold a list, the one with the latest `started`, the later record on a tie (not the newest id, which is the
  one that finished last). The sentences that say
  the column never holds a path (`job_runs.py`, `services/sync.py`, docs/DATABASE.md) are changed to say this.
- **One answer.** The folders to review are that list less what is ignored, held or, in a library with roots, under none of them now;
  `waiting_for_review` is its length, None (never 0) before a record with a list. `_reviewed`, its lock, `remember_review`, the
  walk in `runtime.review` and the fallbacks to a bare number go. `/api/activity/sync` carries it for each library beside
  `review_folders`: when it was looked for, and each folder's path, photos and `ignore_refused`. GET `/api/sync/review`
  answers from it, at once, until in-admin deletes the route with its one reader.
- **Include is an Add.** Today it only queues the folder, so it waits in the count and the list until the indexer starts it.
  After its own checks it goes through `libraries.add`, which records the folder as added and then queues it: the library
  holds it at once. As for any Add, a share lost between the two, a queue cancelled or an index that failed leaves a held
  folder whose files the next whole sync queues. The route's `queued` is still what the queue took
  (`details["queued"]`), not how many folders were newly recorded.

A sync that could not see every folder (a share asleep) records no list, so the earlier one stands, with its time. A folder
that appears between two whole syncs is listed at the next one, as it is counted today. A record from before this holds no
list: after the install a library says "not counted yet" until its next whole sync, so the install ends with a Sync now of
the library that has folders waiting (the main session's step). A folder added or changed afterwards: the next whole sync's
record; no command is run. A convert of a library's roots does not follow the list; the next whole sync writes it anew.

`sync.review()`, the dry walk, stays: `settings.excluded_under` and `roots` ask it.

## in-admin: Include and Ignore in the library's own row (#5846)

- Review folders in Needs attention, and any other link to it, goes to `/activity/?review=<library>#libraries`: that library's
  row open, its Folders to review in view and focused. Read once, when the first answers
  that hold the library have come, then taken out of the address, so a poll steals no focus and a reload opens nothing.
  A library no longer there opens nothing.
- The part lists each folder with its photos, Include and Ignore, and "Looked for at <time>. Sync now looks again." There is
  no "List them" and no "Look again" of its own: Sync now is in the same row, walks every folder, asks first, shows
  progress, runs once a library and leaves the record the list is read from. A button beside the list would be a
  second job doing the same work. While Sync now cannot be pressed (it is running, or this server runs no jobs) the row
  says so, as it does today.
- Include and Ignore are the POST routes of today, one press a folder; the folder leaves the list and the count at the next
  answer, asked for at once. What was pressed is kept by library and folder until an answer no longer lists it or the
  press was refused, whatever redraws in between. An Ignore can be undone in History. A refusal is said in the folder's own line.
  `ignore_refused` disables Ignore and says why.
- Deleted: the Faces page's button, notice, dialog and `?review=1` (`web/faces/review.js`), `review_folders` of `/api/sync`,
  GET `/api/sync/review` with `runtime.review`, `state.review` and `listReview` of the Activity page. The Faces page had them
  because the gear went (DECISIONS 2026-12-08); nothing there needs them.

## resource-graphs: each graph says its scale, where it warns, and whether the week was normal (#5848)

- **The link and the judgement are the server's.** FIGURES names each figure's limit (`tcp`: `tcp_held`, and so on) or none; a
  figure with a limit takes its words and unit from LIMITS, so a graph, a tile and a row of the limits call one thing one
  name. Each limit's layer says `warns_at`: half the ceiling where a warning is written at half, which is this PC's server
  alone (`resource_watch`; the half is `resources.NEAR`, never spelled again); a test run is stopped at its ceiling and warned of nothing before it. Each figure carries, for each
  layer and for all, the most in the days, its ceiling and how that stands, in words: no rule of it in the page.
- **Lines.** Red at the ceiling, yellow where it warns, each with its number and word at the axis ("ceiling 2,000", "warns at
  1,000"), told apart by more than the colour. The scale reaches past the ceiling, or past the most when that is higher.
  "Every layer": one pair of lines when the layers' ceilings agree (as every default of a graphed figure does); where
  `ceilings.json` sets one apart, a line for each value, named by its layer; the caption is of the layer nearest its own ceiling.
- **Axis.** A few numbers with their unit, never repeated, nor a fraction for a count. HTML beside the drawing (the drawing is
  stretched, so text in it would be too).
- **Caption.** "Most 35 of 2,000: normal", "near its ceiling", "past its ceiling"; "Most 31, no ceiling"; the card "Most 20.1 of
  24.0 GB", its top the card's size; "not read" when no look read it, never 0.
- **One choice for every graph**: "Up to the ceiling" (first) or "Up to the readings", kept as the page redraws. Zoomed, a
  line above the view is not drawn, and the caption still says the ceiling.
- **Events** are short ticks in a strip of their own under the time axis, their words on each; the list under the graphs stays.

## How it fails

- **Rapid clicks**: Include twice adds and queues once (the queue drops a folder waiting); Include then Ignore: both
  buttons go at the first press; an answer asked before the press does not bring them back.
- **Include or Ignore while a sync runs**: the list is filtered at each ask by what is ignored or held, so a record written
  by a walk begun before the press does not bring the folder back.
- **Two whole syncs at once** (the CLI's and the server's): the one begun last is the list, whichever finished last.
- **A folder ignored in another tab, its root removed**: it leaves the list at the next ask. An Ignore undone, or an
  included folder removed, comes back while the kept list holds it. One renamed or deleted on disk
  stays until the next whole sync, and its Include is refused with its sentence.
- **A share asleep**: showing the list looks at no share. An Include that cannot reach its folder says so, nothing recorded
  (`sync.include` looks before the Add).
- **Two libraries** holding one folder: each row acts on its own library.
- **The public address**: `/activity/` and its routes are not served there.
- **An update while the row is open**: an older page asking the deleted GET is told as for any failed request; the POST
  routes keep their shape. An old `/faces/?review=1` link opens the Faces page and nothing else.
- **Resources**: a peak past the ceiling is inside the drawing; a changed `ceilings.json` moves the lines at the next read;
  a week with no look of a figure draws no line at 0; a tick at an edge of the week stays inside.

## Order

`kept-list` and `resource-graphs` share no product file and run at the same time. `in-admin` needs `kept-list`, and edits
`web/activity/state.js` and `style.css` as `resource-graphs` does, so it follows both.
