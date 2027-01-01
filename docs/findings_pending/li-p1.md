# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install P1 | low: docs/DEVELOPMENT.md ("Running things", the server installer's paragraph) still says the installer downloads ffmpeg 9.0.2, gyan.dev's full build; since P1 it takes the BtbN win64-gpl build `locks/ffmpeg.json` pins, from the release mirroring it. Not this unit's file. live: 1 sentence. | open |
| B-2 | 2027-01-01 linux-install P1 | low: release.yml's ffmpeg step keeps its SHA-256 as a literal (`FFMPEG_SHA256`) beside reading `locks/ffmpeg.json`, because `tests/test_a_release_is_built_from_a_commit.py` (L11's) asks every download of the job that writes the zip for exactly one `_SHA256` env literal; `tests/test_github_tests_what_a_server_installs.py` holds the literal equal to the file. A rule that let the step read the file instead would leave tests.yml's form the only one. live: 1 step. | open |
| B-3 | 2027-01-01 linux-install P1 | low: decided by the worker, not the owner: the pin is BtbN's `autobuild-2026-12-31-12-43` release-branch build n9.1-70-g8012bd6348 (9.1, the version release.yml took; not the master `N-` build), its `renew_by` 2027-12-31 (a year; BtbN keeps a month-end build about two years, and the mirror keeps it regardless). live: 1 pin. | open |
