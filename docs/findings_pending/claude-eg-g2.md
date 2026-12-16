# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-16 event gathering G2 | low: the brief's contract asked for a 401-style answer when a Google connection needs signing in again; `/api/gather/google/session` answers 409 with `sign_in_again: true` instead, since web/common/api.js sends the page to TagPup's own sign-in on any 401 (the owner would be signed out of TagPup for Google's refusal). The page (N1/G3) reads `sign_in_again` and offers Sign in again under Connected accounts. user action: Pick from Google with a connection whose access was revoked at Google. | decided: 409 with sign_in_again, never 401 (gather_routes.gather_google_session; tests/test_a_gathering_fetched_reviewed_and_imported.py TheOwnerPicksFromGoogle) |
| B-2 | 2026-12-16 event gathering G2 | low: the brief's contract listed a gathering that is not the admin's among the 400s; the session route answers 404 for a gathering not there or of another library, as every other /api/gather route does (gatherings._owned's NotFound), and 403 for one who is not an admin (auth.NEEDS). user action: a stale page presses Pick from Google for a gathering removed meanwhile. | decided: 404, one answer for a gathering not there across the gather routes |
| B-3 | 2026-12-16 event gathering G2 | low: a second press of Pick from Google starts the source over with a new session and does not delete the previous one at Google; that session is never read again and runs out at Google by itself (its expireTime). Only a session fetched whole, or made and then not added, is deleted. user action: press Pick from Google twice. | decided: left to run out at Google; nothing reads it again |
