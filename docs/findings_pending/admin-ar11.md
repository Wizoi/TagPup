# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 admin-redesign AR11 | low: the line that names what could not be read ("X could not be read: why") is spelled twice in the workbench, `unreadLine` in `web/workbench/admin.js` (`admin-unread`) and `unreadLines` in `web/workbench/activity-parts.js` (`activity-unread`); user action: the admin opens the overview, or Activity, with a library held | open |
| B-2 | 2026-12-25 admin-redesign AR11 | low: `/api/history` still answers `undoable` (`tagpup/web/history_routes.py`, `why_not is None`), which no page reads since Changes and History both offer Undo by `why_not`; live: 1 key of the reply | open |
