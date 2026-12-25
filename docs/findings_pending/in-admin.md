# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 tagpup-worker on in-admin | low: a library with no root folders was told in its row "sync ... offers none to review", with the new folders found inside its own listed just below (`web/activity/sync.js`; `sync.waiting_for_review` lists them, tests/test_the_folders_to_review_have_one_source.py). user action: a new folder made inside one the library holds, in a library with no roots set. | fixed: the sentence says what is offered; the page test of the running sync asserts it (it fails on the old sentence) |
| B-2 | 2026-12-25 tagpup-worker on in-admin | low: the MCP tool `sync_state` no longer carries `review_folders`, which it had only through `/api/sync`'s answer (`services.sync.last`). user action: asking the MCP server how many folders wait. | decided: the count is Admin's, by one source (`sync.waiting_for_review`); each run's own counts still come with `last_run` |
