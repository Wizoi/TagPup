# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-28 server-prep U1 follow-up | low: setup.bat runs setup.ps1 without passing its arguments on, so `setup.bat -Variant cpu` installs the CUDA 12.1 build all the same. user action: running setup.bat on a machine without an NVIDIA card. The fix is `%*` on its powershell line; not one of this branch's files. | open |
