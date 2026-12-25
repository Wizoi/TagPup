# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 tagpup-reviewer on AR6b | low: web/common/connected-back.js:17 the Google client's link named the Sign-in and doors tab, which Admin does not have yet (AR9's); landed on People told nothing. user action: Admin > Settings > Google client box. Fixed: links `adminAddress('people')`, "Admin, People"; scenario-connecting-accounts asserts it. | fixed |
| B-2 | 2026-12-24 tagpup-reviewer on AR6b | low: docs/SPEC_FACES.md:90/:95 named rail Status and Settings entries that do not exist. user action: a reader of the spec. Fixed: words say Admin holds Status, Admin's Settings. | fixed |
| B-3 | 2026-12-24 tagpup-owner-integration on AR6b | low: connected-back.js:14 same Sign-in and doors link as the first row, one concern; user action: at this PC open Admin, Settings, Connected accounts. Fixed with it; wrote the words Admin, People. | fixed |
| B-4 | 2026-12-24 tagpup-owner-integration on AR6b | low: connected.js:116 sentence for a non-admin, a branch with no live instance (a contributor is refused the admin view first), live: 0. Fixed: branch and sentence removed; line 130 still returns for a non-admin. | decided: no instance, so the branch and its sentence are removed |
| B-5 | 2026-12-24 tagpup-owner-integration on AR6b | low: SPEC_TAGPUP_GUI.md:319/:323 and SPEC_FACES.md:90/:94 described the rail and Users AR6 removed. user action: reading the spec. Fixed: words now say Admin, People and Admin's Status card. | fixed |
| B-6 | 2026-12-24 tagpup-owner-integration on AR6b | low: server spellings of Admin's addresses (connected_accounts.SETTINGS_PAGE, activity.AT_PEOPLE) had no guard against rail.js adminAddress. live: 2 server spellings. Fixed: scenario-using-the-rail.test.mjs reads both constants and compares them to adminAddress; the page stays the owner of the spelling. Continues #5787. | fixed |
