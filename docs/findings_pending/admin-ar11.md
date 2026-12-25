# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 admin-redesign AR11 | low: the line that names what could not be read ("X could not be read: why") is spelled twice in the workbench, `unreadLine` in `web/workbench/admin.js` (`admin-unread`) and `unreadLines` in `web/workbench/activity-parts.js` (`activity-unread`); user action: the admin opens the overview, or Activity, with a library held | fixed: B-6 folds it into activity-parts.unreadLines |
| B-2 | 2026-12-25 admin-redesign AR11 | low: `/api/history` still answers `undoable` (`tagpup/web/history_routes.py`, `why_not is None`), which no page reads since Changes and History both offer Undo by `why_not`; live: 1 key of the reply | open |
| B-3 | 2026-12-25 tagpup-reviewer on AR11 | low: the branch deletes `web/workbench/usage.js` but `tagpup/web/usage_routes.py:8` and `tagpup/web/auth.py:152` still send a reader there; the readers are `web/workbench/looked.js` and `recording.js`. user action: a worker briefed on `/api/usage/*` follows the docstring to a gone file | fixed |
| B-4 | 2026-12-25 tagpup-owner-views-ai on AR11 | low: the same two comments (`auth.py:152`, `usage_routes.py:8`) name the deleted module; live: 2 | fixed |
| B-5 | 2026-12-25 tagpup-owner-views-ai on AR11 | low: `tests/frontend/scenario-the-usage-view.test.mjs` is named for a removed view; it tests Admin's Looked at and Recording (I31, I67); live: 1 file | fixed: unreadLines is the one place, admin.js imports it |
| B-6 | 2026-12-25 tagpup-owner-views-ai on AR11 | low: the "X could not be read: why" line spelled in `web/workbench/admin.js` `unreadLine` and `activity-parts.js` `unreadLines`; the one place is `unreadLines`, `admin-unread` folded into `activity-unread`; user action: the admin opens the overview or Activity while a library is held | fixed |
| B-7 | 2026-12-25 tagpup-owner-integration on AR11 | low: `/api/usage/*` is not in `roots_gate.LET_THROUGH`, so Looked at on a chosen library this PC does not place answers 409 with X-TagPup-Roots-Problem and raises the page's banner naming neither; `/api/photo-file` is an image src, never announced. user action: the admin chooses in Looked at a library the PC's map does not place | fixed: "/api/usage" in roots_gate.LET_THROUGH; test_roots_scenarios failed on the old code first |
| B-8 | 2026-12-25 tagpup-owner-integration on AR11 | low: contract row 26 names `api.inLibrary(name)` for one caller; AR11 adds Changes, Looked at, a photo file and `stampChanged(kind, library)`; wording to be widened, no code change; live: 4 callers | fixed: row 26 widened in the integration owner charter |
