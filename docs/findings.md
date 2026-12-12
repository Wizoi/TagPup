# Findings

This file records every review finding, bug report and known problem: what was found, and where it stands. A finding that exists only in a conversation gets lost, and a decision that is not written down gets made again.

**This file holds the open findings.** A closed row (status starting `fixed`, `built`, `decided`, `closed`,
`accepted`, ...) is moved, byte for byte and with its number, to
`history/findings_closed_0001-0250.md` and so on ([index](history/README.md)) -- one file per 250 numbers.
A reference such as "#726" is found by its number there. The owner's decisions are collected in
[DECISIONS.md](DECISIONS.md); the rules that came out of findings are in [INVARIANTS.md](INVARIANTS.md).

- **Add a row when something is found**, before fixing it.
- **Severity** *(owner, 2026-10-09; CLAUDE.md, "Keeping the project small")*: start the Finding with `data:` (can lose or
  corrupt data), `wrong:` (a wrong result the owner sees) or `low:`. Only `data` and `wrong` block a merge; `low` rows are
  batched. Older rows carry none.
- **Status** is one of:
  - `open`
  - `fixed`: give the commit, by its hash or, for a row added in the same commit, its subject.
  - `not reproduced`: say what was tried.
  - `left as is`: say why.
  - `tabled`: say until when.
  - `planned`: give the phase in [ARCHITECTURE.md](ARCHITECTURE.md).
  - `watching`: nothing to do until it is reported again or reproduced *(owner, 2026-11-02)*. The row is moved by
    `tools/add_findings.py --watch N "why"` to [watching.md](watching.md): not counted open, not brought up in a report;
    **read watching.md when an issue is reported**, to see whether it is one of those. A reproduced one goes back here by hand.
- **Queued work** *(owner, 2026-11-24)*: a row whose Finding starts `work:` is work to do or in flight, kept here instead
  of a prose handoff. It never blocks a merge and `--open` does not list it; `tools/add_findings.py --work` does. Its status
  is `queued`, `claimed: <branch> <date>` (`--claim N`, refused when already claimed, closed or blocked; a claim over a day
  old whose branch has no commit in the last day is shown STALE and may be claimed again) or `blocked: #NNNN` /
  `blocked: owner decides <question>`; it closes (`fixed:`, `decided:` ...) and is archived like any row.
  `--note N "text"` appends a dated line to `work/N.md` (never rewritten); closing the row moves the notes to
  `history/work/N.md`. A branch's `B-n` row has no notes: `--take` it first.
  **Who does what**: the main session claims, on the trunk, before it launches a worker (`--claim N --branch <the
  worker's branch>`, committed); a claim made inside a worktree edits this table and conflicts on merge. A worker only
  notes (`--note N`), which writes a file of its own and merges cleanly, and records in a note what did not work and any
  follow-up. When it finishes, its last note is `metrics: agent=<type> model=<m> effort=<e> turns=<n> review-rounds=<n>`,
  so a phase end can tell whether a worker's size and effort paid off (a convention, not parsed). `--work` lists the rows
  that can be started first (`queued`, then `claimed`, then `blocked`; a row blocked on a closed `#NNNN` is shown
  UNBLOCKED and listed with the queued). A session starts with `--work`, not a handoff memory; a handoff is written only
  when a session must stop right now, and says so.
- **Decisions the owner makes** are marked *(owner, date)*. Don't reopen them without a new fact.
- **Never put real names here.** The library is photographs of real people.
- **Numbering is the main session's.** A worker does not number rows into this file (two branches that both do collide on
  merge). It writes `| ? |` rows with `tools/add_findings.py rows.md --branch-file docs/findings_pending/<branch>.md`
  (provisional `B-1`, `B-2`; never write a `B-n` into code or a commit message) and the main session, merging the branch,
  runs `tools/add_findings.py --take docs/findings_pending/<branch>.md`, which numbers the rows after the highest number
  in this file **and the archives**, and removes the file. `tools/add_findings.py --status N "fixed: abc"` sets a status
  (in the archive if the row is there); `--archive` moves the rows whose status closed.
- **A merge carries its own rows** *(retro 2026-12-10, #4267)*: no findings-only commit after it. The main session runs
  `git merge --no-ff --no-commit <branch>`, then one `tools/add_findings.py --take docs/findings_pending/<branch>.md
  --status N "fixed: <the branch's commit>" ... --archive`, stages docs/findings.md, docs/history/ and the removed
  pending file, and commits the merge: its rows numbered, its rows closed and archived in the commit that brings the fix.
  A finding recorded before its fix (a review's, a bug the owner hit) is still a commit of its own.

Findings fixed before 2026-09-23 are in the git log (`git log --grep="^fix"`). This file starts with what was still open or decided on that day.

| # | Found | Finding | Status |
|---|---|---|---|
| 4433 | 2026-12-12 Google sign-in review | wrong: any site can make a visitor's browser GET /api/signin/oidc/google/callback?state=x (an img tag); each counts a failed sign-in against the address, and ADDRESS_LIMIT then locks password and passkey sign-in from it for 60 minutes; 30 GETs to /start spend BEGUN_LIMIT. Fix: a callback with no binding cookie or an unknown ceremony is refused before the limits, counting nothing; start and callback refuse a request whose Sec-Fetch-Dest is present and not document. | fixed: 275f5aeb test run against the old code failed first |
| 4434 | 2026-12-12 Google sign-in review | wrong: the Google way in cannot be removed: an account's email can be set but never cleared, and New invite leaves it, so a person whose invite was reset still signs in with Google. Decided (main session): set_email takes "" as none; the Users view offers Clear; New invite's title says Google sign-in by email stays unless the email is cleared. | fixed: bf5191b6 test run against the old code failed first |
| 4435 | 2026-12-12 Google sign-in review | low: the callback's code and state are logged in the request line of a slow or failed request (app.py _as_sent). user action: a slow Google sign-in. Fix: the query left off for /api/signin/ paths. | fixed: 3cc7e3d0 test failed on the old code first |
| 4436 | 2026-12-12 Google sign-in review | low: oidc._fetch lets http.client.HTTPException (a connection Google cut mid-reply) escape as a 500 instead of Unavailable; nothing tests _fetch itself (https only, the size cap, the error mapping). user action: Google's reply cut off mid-sign-in. | fixed: dd5f02ef test failed on the old code first (IncompleteRead) |
| 4437 | 2026-12-12 Google sign-in review | low: oidc_start asks Google's discovery before the address's limits, so a flood of starts reaches Google each time, and a Google that does not answer is asked again at every tap. user action: tapping Continue with Google repeatedly while Google is away. Fix: limits first; a discovery failure remembered about 30 seconds under one lock. | fixed: f47c7d3b test failed on the old code first |
| 4438 | 2026-12-12 Google sign-in review | low: an account is matched by email alone, so a Google account that later holds that address (a recycled or re-assigned address) signs in as the person. user action: a relative's email address passed to someone else. Decided: the provider's sub recorded at the first sign-in, a different sub refused until the admin sets the email again. | fixed: 623b8993 test run against the old code failed first |
| 4439 | 2026-12-12 Google sign-in review | low: microsoft is listed in ISSUERS, LABELS and the no-provider sentence with no client of it set anywhere. live: 0 (no providers file names it). Decided: removed. | decided: removed in 27611347 (live: 0) |
| 4440 | 2026-12-12 Google sign-in review | low: the ID token checks miss guard tests: alg none and HS256 signed with the public key, an audience list with a foreign azp, a bare issuer, and the binding cookie's __Host- flags; and a foreign azp beside a single audience is accepted. user action: a token minted for another client of the same Google project. | fixed: cf6ddd2a the single-audience foreign azp test failed on the old code first |
| 4441 | 2026-12-12 Google sign-in review | low: the session cookie is set in two places (password and passkey sign-in, and the OIDC callback), each spelling its flags. user action: a later change to the cookie's flags made in one of them. | fixed: f612330e auth._with_session, one set_cookie(COOKIE) left |
| 4442 | 2026-12-12 Google sign-in review | low: requirements.txt's PyJWT floor (2.8) is not checked against the release that accepts issuer as a list, which the ID token check passes. user action: a fresh install resolving an older PyJWT. | fixed: f7392454 floor 2.13, the installed release whose _validate_iss takes a container, read in its source; no changelog in the package to date it earlier |
| 4443 | 2026-12-12 Google sign-in review | low: the client secret is kept in data/accounts/sign-in-providers.json, while the plan said the environment. user action: the owner pasting the secret in the Users view. Decided (owner via main session, 2026-12-12): the file, since the environment does not reach an installed server reliably. | decided: the file, DECISIONS row afbb5520 (owner via main session 2026-12-12) |
| 4444 | 2026-12-12 Google sign-in review | low: /api/accounts/email at the remote door asks no recent sign-in, though an email set is a way in; its event does not say what the email was. user action: an admin's session left open on a shared device. Decided: the 10-minute rule passkeys use, and the event names the old address's domain. | fixed: 865aa057 test run against the old code failed first |
| 4445 | 2026-12-12 Google sign-in cut 2 | low: a Google sign-in that fails for any reason but an uninvited email or Google away says the password sentence (FAILED: login or password), naming a password never typed. user action: cancel at Google's account chooser. | fixed: b8db4148 PROVIDER_FAILED; test failed on the old code first |
| 4446 | 2026-12-12 Google sign-in cut 2 | low: a microsoft provider would trust its email without email_verified, which Microsoft's tokens do not carry. live: 0 (no providers file names it); closed with the microsoft provider's removal. | decided: the microsoft provider removed in 27611347 (live: 0) |
