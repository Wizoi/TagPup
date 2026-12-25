# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 tests-own-home, build | low: a test file run directly (`python tests/<file>.py`), or by a discover without `-t .`, that makes no home still reads the user's own folders beside the home: `tagpup.resource_records.folder()` and `tagpup.launcher.folder()` fall back to %LOCALAPPDATA%\TagPup without asking `tagpup.config.home()`, so the refusal of #5842 does not reach them. user action: `python tests/test_run_tests_keeps_failures.py` in the checkout reads the owner's ceilings (the plan's audit names it and test_coverage_map; read only, nothing written was seen). A refusal there would be asked in those two functions | open |
| B-2 | 2026-12-25 tests-own-home, build | low: a test that runs the CLI through click's CliRunner, run directly with no home, fails with `1 != 0` and not with the refusal's sentence, which click keeps in `result.exception`: nothing of the owner's is opened, but the reader is not told the command to use. user action: `python tests/test_reindex_keeps_face_decisions.py` (2 of its 3 tests); by `-m unittest tests.<file>` or `tools/run_tests.py` it passes | open |
