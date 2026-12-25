# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR2 | low: `docs/plans/admin-mockups/admin.html` names the stand-in `photos.example.ts.net`, which `tests/test_the_repository_names_no_real_machine.py` takes for a real tailnet: the fast tier fails on the trunk at d6ac57a6b, before this branch. Use `photos.example-tailnet.ts.net` there. live: 1 file. | open |
| B-2 | 2026-12-24 admin-redesign AR2 | low: the plan's `hand_over` ("the other server's record", and a server that takes no work) is hardly ever seen: a server refuses every request once its drain begins (`tagpup/web/lifecycle.py`, 503 UPDATING_MESSAGE, `/api/activity/` too), and the new one binds the old one's port after it ended, so two records of one port never live together. `home()` therefore says a hand-over from the version installed and not running here, with what this server is busy with, and lists other living servers of the installed app. user action: an install while an index runs. | decided: built so in `tagpup/services/home_status.py` |
