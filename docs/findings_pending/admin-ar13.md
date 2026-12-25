# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 tagpup-owner-data on AR13 | low: `web/workbench/settings-rows.js` (`keepRows`) hid a This library row whose field held an unsaved value when the words typed did not match it, and the save bar still counted it and Save still sent it; a locked group's consequence boxes hidden the same way left Save disabled with no box in sight. user action: type a value, then a search word the row does not hold, then Save. | fixed: a row holding a change not saved (`settings-row-changed`, set by `settings.js` `showStanding`) and a locked group opened (`settings-group-open`) are never hidden by the search; `tests/frontend/scenario-finding-a-setting.test.mjs` "a row holding a change not saved stays in sight" failed on the old code (shown was only candidates.tags) |
| B-2 | 2026-12-25 tagpup-owner-integration on AR13 | low: `.claude/agents/tagpup-owner-integration.md` contract row 26 did not name `web/workbench/settings-here.js` `readFixed` as a reader of `/api/activity/home`'s `fixed`, nor its guard `tests/test_finding_a_setting_in_a_browser.py` (a browser test, nightly). user action: the admin opens Settings, This PC and this browser | fixed: row 26 names the reader and its guard; docs/SPEC_TAGPUP_GUI.md names no reader list of `/api/activity/home` (its Status and Libraries lines say what each shows), nothing to change there |
