# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (held H-9, door-hardening DH7) | low: a 500 on /api/ answered the raw exception text at every door (`tagpup/web/app.py` `_api_failure`), and routes put the exception or the photo's path in their answer (`tagpup/web/responses.py` `photo`, `tagpup/web/tagpup_routes.py` `photo_thumb`, `tagpup/services/photos.py` `page_copy`'s 404, the Activity lists' `error`): an OSError names the home's and the share's paths to a person at a remote door. user action: any remote request that raises (a share away mid-read). Fixed: `responses.told` is the one place -- at a remote door a status of 500 or more (`responses.error`, the photo's plain page) says "Something went wrong (ref xxxx)", the detail in the server's log under the reference; a route saying a caught exception's text in a 4xx or a 200 says it through told; page_copy's 404 no longer says the path back; this PC's door says the detail as before. Guard: `tests/test_a_route_tells_a_failure_through_responses.py` (fails on the old code: 7 sites) | fixed: test_a_failure_tells_a_remote_person_nothing_of_the_house (7 of its 8 tests fail on the old code) |
