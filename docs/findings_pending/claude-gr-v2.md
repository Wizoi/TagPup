# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 | low: the brief placed the moved sender in web/tagpup/, but the workbench page is served only its own modules and common/ (tagpup/web/app.py _page_routes; tests/frontend/harness.mjs fileFor), and the sender read the workbench's own state.js: it is in web/common/gather-decide.js, each page passing its decisions (`g`) and `shown(id)`, its `decide` renamed decideCandidates (the Faces page's decide.js declares one). V4 may move it to web/tagpup/ once the workbench's Gather is gone. live: 2 pages use it | gr-v2 | open |
| B-2 | 2026-12-18 | wrong: library-source.js refetchCards asked /api/library/cards without the view's kind, so in a gathering's view every card asked again after an edit (a rotate, a bulk edit's refreshHeldCards) asked the library for negative ids; it now names whose cards (cardsWhose), and the decision's reread goes through it (scenario-approving-a-gathering-in-its-grid). user action: any card asked again in a gathering's view | gr-v2 | fixed |
| B-3 | 2026-12-18 | low: decision-mark.js says each source as the workbench's gather-card.js SOURCE_NAMES does, a second copy until V4 deletes the workbench's Gather. live: 3 sources | gr-v2 | open |
