# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install W2 | low: `account.WindowsFacts` defaults groups, privileges and the domain role to none and False only so that a caller naming two facts keeps working: `tests/test_a_release_is_installed_whole.py` passes `facts=(VIRTUAL_ACCOUNT + "1-2-3", False)` to `install.install`, a file not W2's. Passing a `WindowsFacts` there would let the defaults go and every caller name the domain role. user action: none, a test's stand-in only (live: 1 caller). | open |
