# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-02 linux-install-lows NH | low: in a container, a version refused or not starting whose version before it is refused or does not open the libraries either stops idle saying `Install a version that starts.` (`tagpup/deploy/host.py`, `Host._roll_back`), with no server running to install one from, and names no way out. user action: a restart after a file changed in both versions' folders in the app volume, mid-update. | open |
