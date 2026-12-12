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
| 4406 | 2026-12-12 passkeys cut 1 | low: the accounts file is upgraded to version 2 only when the remote door starts; a home whose server starts with no TAGPUP_REMOTE_HOSTS keeps version 1 and its Users view answers 503. user action: remove TAGPUP_REMOTE_HOSTS after accounts were made by an older TagPup. Fix: upgrade at every door's start. | fixed: 67013bd9 the upgrade runs at every door's start |
| 4407 | 2026-12-12 passkeys cut 1 | low: during an install's hand-over the new server upgrades the accounts file while the old one drains; the old server's sign-in checks answer 503 for its last seconds. user action: install while family are signed in. | decided: fails closed (503, nobody admitted) for the old server's last seconds of a hand-over; no state lost |
| 4408 | 2026-12-12 passkeys cut 1 | low: adding a passkey while signed in answers accounts.FAILED, a sentence naming a login and password never typed. user action: cancel Add a passkey on the Passkeys page. | fixed: Adding a passkey whose answer does not check out says a sentence of its own, not the sign-in's |
| 4409 | 2026-12-12 passkeys cut 1 | low: an invite now also removes the person's passkeys (decided in this cut: an invite resets every way in). user action: New invite in the Users view. | decided: an invite resets every way in, so a lost phone is cut off by a new invite; the Users view says so on the button (e82db6ab) |
| 4410 | 2026-12-12 passkeys cut 1 | low: a TAGPUP_REMOTE_HOSTS entry written name:443 never admits a browser's Host at the door, so its passkeys cannot be used either. live: 0 | decided: no live instance, not built |
| 4411 | 2026-12-12 security review of passkeys cut 1 | wrong: a stolen session can add a passkey, which survives Sign out everywhere. Fix: add_passkey's options and add refuse a session opened more than 10 minutes ago, with a sentence of its own. | fixed: e11faced a passkey is added only within 10 minutes of a sign-in |
| 4412 | 2026-12-12 security review of passkeys cut 1 | wrong: a passkey-only person shows Invited, no password yet in the Users view, and a re-invite would delete their passkey. Fix: people() reports a passkey count; users.js says not accepted only with neither. | fixed: e82db6ab the Users view counts passkeys |
| 4413 | 2026-12-12 security review of passkeys cut 1 | wrong: the 1 to 2 upgrade runs only at the remote door's start, so the Users view on this PC answers 503 when the remote door is not bound. Fix: open_accounts at every door's start. | fixed: 67013bd9 open_accounts at every door's start, this PC's too |
| 4414 | 2026-12-12 security review of passkeys cut 1 | wrong: the public passkey options routes write a ceremony row per request with no limit. Fix: count begun ceremonies per address in the limiter, cap pending rows, index expires_at, prepare options on first pointer-down. | fixed: 5ef5a241 30 ceremonies an address in 15 minutes, 200 pending, index on expiry; 0587e9e8 the page asks on pointer down |
| 4415 | 2026-12-12 security review of passkeys cut 1 | low: no test guards that a re-invite removes the person's passkeys. user action: New invite in the Users view. | fixed: 613c5e3d guard test |
| 4416 | 2026-12-12 security review of passkeys cut 1 | low: accept_invite_with_passkey checks the admin flag after use_invite, so at the public door an admin's invite is used up. user action: an admin opens their invite at the public door. | fixed: ad897040 the admin flag checked before the invite is used |
| 4417 | 2026-12-12 security review of passkeys cut 1 | low: the relying party follows the Host among all configured names at either door. user action: open the public door at the admin's name. | decided: not built. Which configured name belongs to which door is the Host check's (security.refusal, one rule for both doors); a relying party split by port would be a second, different rule, and would break a remote door reached portless through a proxy on 443 (security.remote_hosts' own example). The spec line now claims only what the code does. Live: TAGPUP_REMOTE_HOSTS holds 1 name with a port and 1 without (counted 2026-12-12). |
| 4418 | 2026-12-12 security review of passkeys cut 1 | low: a ceremony row names no relying party. user action: begin a ceremony at one name and answer at another. | decided: the challenge is a nonce; the answering door checks the origin and rpIdHash against its own relying party |
| 4419 | 2026-12-12 follow-up review of passkeys cut 1 | wrong: a passkey button asks for its ceremony only on pointerdown or focus; iOS Safari does not focus a tapped button, so the fetch is still in flight when the click awaits it, and Face ID may never appear (Safari lets only a tap start a passkey); after a cancel nothing is prepared, so every later tap waits on a fetch. user action: a relative taps Sign in with a passkey on an iPhone. Fix: ask ahead on load and after each attempt as before, and on pointerdown or focus when what is held is stale. | fixed: bb244b06 the ceremony asked on load and after each attempt |
| 4420 | 2026-12-12 follow-up review of passkeys cut 1 | low: the 200-pending cap refuses a signed-in person's add with PASSKEY_NOT_ADDED, whose sentence blames the device. user action: strangers begin ceremonies from several addresses for a few minutes. Fix: a sentence of its own for a limit or the cap. | fixed: 4cb21ec9 BUSY |
| 4421 | 2026-12-12 follow-up review of passkeys cut 1 | low: the welcome page's passkey options refuse a limit or the cap with FAILED, a sentence naming a login and password the person never typed. user action: an invited person taps Use a passkey from a shared address that began 30 ceremonies. Fix: the same sentence of its own. | fixed: 4cb21ec9 BUSY |
