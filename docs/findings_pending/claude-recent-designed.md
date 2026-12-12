# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 | low: Recent's cloud counts photos, not folders (the plan said folders); it reuses Today's cloud scoring, one rule for both pages. user action: open Recent and read a cloud item's number | decided: one cloud rule for Today and Recent; the number is photos, as on Home |
| B-2 | 2026-12-12 | low: Recent narrowed to a cloud item reads the item's photos by its tag index and sorts them (temp B-tree) instead of walking idx_photos_taken; bounded by the item's photos. user action: press a cloud item on Recent | decided: the cheaper plan for a narrowing; the unnarrowed walk stays a SEARCH that stops (tests/test_library_view_plans.py) |
| B-3 | 2026-12-12 | wrong: a failed Show more on Recent empties the whole page: the error handler is the first read's, so `reply` is set to null and the stage and wall are drawn from nothing (web/tagpup/recent-page.js askRecent). | open |
| B-4 | 2026-12-12 | wrong: Recent's Slideshow can open after Recent has closed, or for the folder pressed first: its ids read is not numbered and does not check that Recent is still open on that library (web/tagpup/recent-wall.js showFolder). | open |
| B-5 | 2026-12-12 | low: the slideshow can step once after Pause: an arrow pressed before the cards reply sets two timers and only the last is tracked (web/common/slideshow.js showAt). user action: press an arrow as the show opens, then Pause | open |
| B-6 | 2026-12-12 | low: a failed cards read in the slideshow is kept and never asked again until the show is reopened (web/common/slideshow.js cardsFor). user action: one failed read while a show is open | open |
| B-7 | 2026-12-12 | low: Recent reopened keeps an earlier narrowing and its old cloud (web/tagpup/recent-page.js openRecent). user action: narrow, open a folder in Browse, come back to Recent | open |
