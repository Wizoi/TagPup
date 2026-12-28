# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-27 server-prep U3a | low: the U3a brief's version-name rule `^[0-9TZ]+-[0-9a-f]{7,40}$` matches no name build_release.py makes (`YYYYMMDD-HHMMSS-<12 hex>`, two dashes): tagpup/deploy/release.py's VERSION_NAME is the release workflow's own prune pattern `^[0-9]{8}-[0-9]{6}-[0-9a-f]{12}$`, and tests/test_a_release_is_installed_whole.py holds it to be in release.yml. live: 0 releases named otherwise (the workflow names every tag) | decided: the workflow's pattern, held equal by a test |
| B-2 | 2026-12-27 server-prep U3a | low: release.json, SHA256SUMS, the manifest FORMAT and the zip's name are spelled in scripts/build_release.py and again in tagpup/deploy/release.py (the product cannot import a script); a test holds them equal. The single place is release.py: build_release.py (not U3a's file) should import them from it. user action: none; a change to one without the other fails the test | open |
| B-3 | 2026-12-27 server-prep U3a | low: machine.json's api_base may be a loopback address only over https: the find and fetch go through tagpup/services/https_json.py, which asks only https, so a plain-http test server (the plan's U5a tests) cannot be reached; U5a's tests fake https_json's `download` (passed in as `get`), as its docstring invites. user action: U5a writing a local http server test | decided: https only, the one https path kept; U5a fakes `get` |
| B-4 | 2026-12-27 server-prep U3a | low: tagpup.deploy.DOOR_VARIABLES spells tagpup.config.DOOR_VARIABLES again, because the host (U4) imports no tagpup layer and machine.json's `doors` is checked against it; a test holds the two equal. live: 3 names, the same in both | decided: kept twice for the host's stdlib-only rule, held equal by a test |
