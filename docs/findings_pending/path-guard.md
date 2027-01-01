# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 | low: Integration: an absolute local path reaches a unit's history and the owner's pre-push check (`.githooks/pre-push`, a program outside the repository) refuses the merge's push, after the build, review and fix have been paid for. Three of seven security-page units were refused on 2027-01-01: two `Handoff:` commit messages named a scratch script by its full path under the user's profile (`.claude/agents/tagpup-worker.md` puts the handoff in the commit message, and a worker's scratch folder is under the profile), and a review's finding row in docs/findings_pending/ named a file by its full worktree path. The main session rewrote the three branches and merged them by hand. user action: any worker that hands off at the commit point, or any review row that quotes a file by the path its tool printed. Fixed: `.githooks/commit-msg` refuses such a message on every commit, `tools/add_findings.py` such a row, status or watch reason, and the worker's handoff paragraph says so; the tests failed on the old code first. | fixed: path-guard |
