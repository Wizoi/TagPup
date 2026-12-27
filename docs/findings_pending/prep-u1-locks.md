# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-27 server-prep U1 | low: setup.ps1 still installs with `.venv\Scripts\pip.exe install -r requirements.txt`: the venv has no pip.exe (CLAUDE.md), and after the split requirements.txt is the runtime list alone, without its torch index, so a fresh setup would get PyPI's CPU torch and none of requirements-test.txt (playwright, ruff, pyexiftool, py-spy). user action: running setup.ps1 on a new checkout. Not U1's file (U1's files: requirements*, locks/, tests.yml); the fix is setup.ps1 syncing locks/cu121.txt and locks/test.txt through uv, or saying where the locks are. | open |
| B-2 | 2026-12-27 server-prep U1 | low: decided: the locks are made and installed with `--index-strategy unsafe-best-match` (tools/lock_packages.py `INDEX_STRATEGY`, tests.yml). PyTorch's index also carries older copies of PyPI packages (certifi among them), and uv's default `first-index` stops there: `uv pip sync locks/cpu.txt` without it failed with "no version of certifi==2026.6.17" (run 2026-12-27). Every pin carries its hashes, so the strategy picks only among files the lock already names. live: 3 locks. | decided: the hashes bound it; the alternative (a pyproject with an explicit torch index) adds a project file for two packages |
| B-3 | 2026-12-27 server-prep U1 | low: docs/plans/metadata-step-x.md (X5) says "one requirements file ... a second file would be a concept for one line" for pyexiftool; U1 (plan server-install-and-updates, owner 2026-12-27) splits the list, so pyexiftool, playwright, py-spy and ruff are on requirements-test.txt. The older plan's sentence is history, not a rule. live: 1 sentence. | decided: superseded by the U1 plan's split |
