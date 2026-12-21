# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 phone account tab P1 | low: GET /api/gather/candidates' `status` parameter has no page caller once the phone's Review is gone: page callers 0 (web/tagpup/mobile-review.js was the only one; the desktop's gather-decide.js keepOne asks `id`, `stack` and `limit` alone); tests/test_the_gather_review_replies.py and docs/SPEC_TAGPUP_GUI.md's route line still name it. The phone's other routes keep page callers: /api/gather (gathering-name.js), /one (gathering-head.js), /candidates `stack` and `limit` (gather-decide.js keepOne), /picture (gathering-view.js), /decide (gather-decide.js). user action: none any page offers; no caller in tagpup/, scripts/ or tools/ either. Fix: drop `status` from the route, or keep it as the route's filter and say so. | open |
