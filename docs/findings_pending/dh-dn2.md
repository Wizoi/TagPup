# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (a reported automated bot attack) | low: `renaming.RESERVED_NAMES` (`tagpup/core/renaming.py`) lacked the superscript COM and LPT forms Windows also keeps for devices, so `safe_file_name` left such a name as it was. user action: a file or folder name sent with such a name | fixed: "A device's name with a superscript digit is refused like the others"; `tests/test_renaming.py` `ANameSentFromOutsideThatWindowsKeepsForADevice` fails on the old code |
