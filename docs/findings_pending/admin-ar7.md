# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 tagpup-security-reviewer on AR7 | low: tagpup/store/accounts.py end_session_named names a session by its implicit rowid (sessions has a TEXT PRIMARY KEY, so SQLite may renumber rowids on VACUUM); person_id and created_at are matched with it, so a renumbering could end a different session only when one person opened two in the same second. Nothing VACUUMs the accounts file (db.compact is the CLI compact on a library) -- live: 0. | decided: no live instance, not built |
| B-2 | 2026-12-24 tagpup-reviewer on AR7 | low: `web/workbench/users.js` `eventLine` prints no `event.door`, so new sign-ins and failures show no door in Users until AR9 (older rows still carry it in `detail`). user action: the admin opens Users after a sign-in at either door with AR7 installed and AR9 not. | fixed: `eventLine` prints `, at the <door> door` when `door` is sent and `detail` does not already say it; scenario-managing-who-signs-in.test.mjs fails on the old code |
| B-3 | 2026-12-24 tagpup-owner-data on AR7 | low: "a body's id is an int and not a bool" written a fifth time (`accounts_routes._number` beside `auth.remove_passkey`, `connected_routes`, `gather_routes`, `tagpup_routes`); the two passkey-remove routes refused a bad id with two sentences. live: 5 copies. | fixed: `responses.is_row_id` and `responses.NAME_A_PASSKEY` are the one owner of the two passkey routes and `accounts_routes`; the other three copies (connected, gather, tagpup routes) are not moved here, reported to Integration; test_a_bad_passkey_id_is_refused_in_one_sentence_by_both_routes fails on the old code |
| B-4 | 2026-12-24 tagpup-owner-integration on AR7 | low: the Users view's event line no longer says the door (same fact as the reviewer's row on `eventLine`). user action: an admin opens Users after AR7 is installed. | fixed: with the reviewer's row, `eventLine` prints `event.door` |
