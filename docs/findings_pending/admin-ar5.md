# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR5 | low: the first `/api/activity/attention` after the server's once-a-minute look is over the plan's 100 ms: `resource_health.warnings` reads all seven days of records again when one is added (91 ms of 4.7 MB), `graphs(1)` too for the overview (76 ms). Timed in a sandbox of the live sizes through the test client: attention 38 ms median, 119 ms just after a record; overview 100 and 261. user action: the Admin page asking the count once a minute. | open: the file is not AR5's; `resource_records.read` reading only what was added since would settle both |
| B-2 | 2026-12-24 admin-redesign AR5 | low: a share is judged by `activity.roots_there` (`shares.folder_state`), not by `shares.known_stamp` as the brief says: known_stamp gives None for a share away and for a folder missing alike, so an item could not say which. The look is the same bounded one, one a share, and a share taken as away answers without a wait. user action: a root renamed on a share that answers. | decided: the page's own row (`/api/activity/libraries`) reads it the same way |
| B-3 | 2026-12-24 admin-redesign AR5 | low: only a resource warning has a Dismiss: a failed run, a share, a person asking, folders to review and an installed version leave when their cause is settled, and no second store of dismissals is made. user action: an admin wanting an item gone with its cause still there. | decided: an item that could be put away with its cause standing would make the count untrue |
| B-4 | 2026-12-24 admin-redesign AR5 | low: the overview says no number of open share links and invites: `share_links.listed` sweeps the expired ones, a write, and this reply writes nothing. user action: an admin looking at the People card. | decided: the card opens the page that lists them; a count needs a read of its own in share_links |
