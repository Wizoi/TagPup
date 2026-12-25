# Closed findings 5751-6000

Rows moved byte for byte from [findings.md](../findings.md) when their status closed (fixed, built, decided, accepted, ...); their numbers never change. Open rows are in findings.md.

| # | Found | Finding | Status |
|---|---|---|---|
| 5751 | 2026-12-24 tagpup-owner-views-ai on AR1 | low: Recent runs (web/activity/runs.js:115-117) reads `/api/activity/timeline?limit=50`, the journal's changes among the 50, and drops them on the page, so after an afternoon of tagging in one library the Jobs tab opens on "No run among the last 50 things done." with every run behind More, though the sentence is true. The cut belongs to the one reader of the timeline, `services/activity` (a kinds filter or a runs-only read), not the page. user action: opening Status's Jobs tab after 50 or more tag edits since the last run | fixed: same fix as the first row: `activity.timeline_and_children(changes=False)` behind the route's `kinds=runs` |
