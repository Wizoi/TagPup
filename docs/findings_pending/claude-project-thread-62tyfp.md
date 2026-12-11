# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-11 logins cut 3a | low: the plan's local-door rule "a proxy header on a request for a local name is refused" (Two doors; Failure modes, first bullet) is not built in 3a: the brief keeps the local door's rules as today, and tests/test_playing_a_video.py serves a clip by id to Host localhost with X-Forwarded-For. A proxy that rewrites Host to localhost still reaches the local door's routes (it is refused only a file by its path, security.own_browser). Main session or owner: build it in 3b, changing that test, or decide it. user action: a deployment points a proxy that rewrites Host to localhost at 8090. | open |
| B-2 | 2026-12-11 logins cut 3a | low: auth.Door reads the session from accounts.db on every remote-door request (accounts.session, one read, a write at most once a minute) rather than the plan's in-memory map refreshed every 30 seconds ("Accounts and sign-in", Sessions). The brief allows a lookup per request; tests/test_the_remote_door.py holds a burst of 50 photos to 50 reads and no scrypt. A revocation is seen at the next request, sooner than the plan's 30 seconds. live: 0 (no accounts file in the live home, counted 2026-12-11). | decided: no live instance, not built |
| B-3 | 2026-12-11 logins cut 3a | low: the drain gate's own 503 (tagpup.web.lifecycle.wrap, outside auth.Door as the plan orders them) carries no Content-Security-Policy, X-Frame-Options or Referrer-Policy at the remote door; every other remote answer does (auth.HARDENING, held by tests/test_the_remote_door.py). The body is a JSON error with no markup. user action: a family member's page asks during an install's drain. | open |
