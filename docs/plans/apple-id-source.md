# Apple ID source: the owner signs in an Apple ID once, and a gathering fetches the event's photos and videos from that iCloud Photos library and the Shared Library it belongs to

Status: proposal (2026-12-19), revised the same day with the security review and the owner's answers. From DECISIONS
2026-12-19 "AN APPLE ID SIGN-IN IS A GATHERING SOURCE; ONLY APPLE'S SESSION IS KEPT" and "A CONNECTED ACCOUNT IS ITS
ADMIN'S OWN, SET UP FROM A GEAR ON THE GATHERING PAGE". Nothing built. The owner decides the units.
Whose a connection is (the admin who set it up, #5402) and the gear it is set up from are
`docs/plans/connections-per-admin.md`'s (being written), not this plan's: A1 needs its unit C1.
Live count (read-only, 2026-12-19): no Apple item anywhere yet (a new source). The home's gather file holds 4
connections (Google 1 connected; Microsoft 2 connected, 1 removed), 6 gatherings, and candidates by source: OneDrive 828,
Google Picker 76, drop 1. The six libraries hold 0 HEIC rows; photos whose camera names Apple or an iPhone: 122 of 60,426
in photo_index, 0 in the other five (the owner's iPhone photos reach the library as JPEG today).
Domains: Integration (the connection, routes, the fetch), Views (the gear's Apple card and dialog, the Select step's
card), Files (only if A4 is built: HEIC on arrival); integration reviews the seams, the security reviewer the sign-in.
No migration: `store/gather.SOURCES` is a tuple, not a CHECK ("a later source is one more name here"), and
`connected_accounts.service` is free TEXT; the Shared Library is a second place of one connection in `source_cursors.place`.

## The sweep: what the source reuses, what is new

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| A connection's row: whose, list, status, last used, needs sign-in, remove | `services/connected_accounts.py` (`listed`, `connection`, `_needs_sign_in`, `remove`, `_lock_of`), `store/connected_accounts.py`; whose and who sees it per connections-per-admin.md C1 | Integration | existing: `kept_session` added beside `_keep` to keep a sealed session that came by no OAuth; `remove` drops the seal (no OAuth revoke) |
| A secret at rest | `core/dpapi.py` `seal`/`unseal` (current user, ENTROPY); `connected_accounts._opened` (unopenable = sign in again) | Integration | existing, unchanged |
| "Sign in again" to a reader | `connected_accounts.NotUsable` / `REFUSED_SIGN_IN`; the fetch's `_stopped_by` turns it into the source's sentence | Integration | existing, unchanged |
| Apple's sign-in (password, code, trust), a session restored from its seal, listing a library; nothing else | `services/sources/icloud.py`, the ONLY importer of pyicloud (guard: `tests/test_rules_have_one_owner.py`, as ExifTool's) | Integration | new |
| Every HTTP request pyicloud makes | `icloud._Guarded`, the session icloud.py hands pyicloud (Security 4) | Integration | new |
| A sign-in begun and waiting for its code | `icloud._ceremonies` (Security 2), the shape of `connected_accounts._ceremonies` | Integration | new, same rule |
| Routes | `web/connected_routes.py` (`/api/connected/apple/start`, `/api/connected/apple/code`), this PC's alone (Security 1) | Integration | existing file |
| The Apple card and the sign-in dialog | the gear's connections panel C1 builds (its module named there); the dialog through `web/common/dialog.js` | Views, Integration | existing after C1 |
| The Select step's card | `web/tagpup/gathering-icloud.js` beside `gathering-onedrive.js`, put in the step by `gathering-select.js`, the frame and lines from `gathering-sources.js` | Views | new module, existing frame |
| Fetch: job, cursor, stop and go on, `seen`, take-in | `jobs/gather_fetch.py`, `services/gather_fetch._Run` (`LISTERS` gains `icloud`), `source_cursors` | Integration | existing; `_pages` asks the lister for its page (one loop, not a second) |
| A gathering's window on the listing | `icloud.listed` (as `onedrive.listed`), chosen by `gather_fetch._Run._near` | Integration | new, same rule |
| A file's bytes | `https_json.download(url, take, hosts=icloud.serves_files)`: `serves_files` is a host ending `.icloud-content.com`, nothing else | Integration | existing, unchanged (a cookie, if A0 finds one needed, goes through `_Guarded`) |
| Date and identity on arrival | `gather_fetch.arrive`: the file's own Date Taken in the gathering's zone wins, Apple's asset date only when the file holds none; remote id `<zone>:<master record name>` | Integration | existing, unchanged |
| Duplicates (a photo also picked from Google, a JPEG twin) | `gather_duplicates` (same bytes, near time 5 s, `seen` by remote id) | Files | existing, unchanged |
| Dependency | `requirements.txt`: `pyicloud==<the version A0 read>`, with the comment the others carry (why, licence, a major checked before taken) | Integration | existing file |
| HEIC to a JPEG the library takes | `tagpup/files/` beside `images.py` | Files | new, A4, only if A0 finds HEIC with no full-size JPEG |

Reused unchanged: DPAPI, the row lifecycle, needs-sign-in, the fetch job and its one-source-at-a-time queue, cursors,
take-in, arrive, duplicates, import, provenance, the review. New: one module that talks to Apple, two routes, one gear
card and dialog, one Select card. What does not fit the OAuth shape (no client, no redirect, no refresh token) stays in
`icloud.py`; `connected_accounts.SERVICES`' OAuth paths (`begin`, `finish`, `_client`) refuse `apple`.

**Facts A0 reads and writes here** (counts and field names only; each a fact, not an assumption):
- pyicloud (timlaing fork): the version, its `Requires-Dist` and every transitive dependency with its licence (expected:
  requests, srp, keyring with pywin32-ctypes on Windows, click, certifi, tzlocal; fido2 or not); upstream is MIT.
- Files: what pyicloud writes under `cookie_directory` (an LWPCookieJar and a `.session` JSON; default `%TEMP%\pyicloud`),
  when, in plain text or not, and whether an in-memory jar can stand in for both (then no folder at all).
- Keyring: whether pyicloud reads or writes the Windows Credential Manager when given `password=None`, and on which calls.
- The password: whether `PyiCloudSession` re-runs SRP with a stored password on a 421, 450 or 500; where the `srp.User`
  and the password are kept (which object, which attribute); the earliest point it may be dropped around
  `validate_2fa_code` and `trust_session` with the sign-in still finishing.
- Hosts and paths: every host a sign-in, a restore, a listing and a download reach (the fixed tuple of Security 4, and
  how a partitioned CloudKit host is named); the CloudKit paths a listing needs (`records/query`, `zones/list`;
  `changes/database` only if the Shared Library needs it); whether a download address needs a cookie.
- An asset's versions (original HEIC, full-size JPEG rendering, medium JPEG, Live Photo motion, an edit's rendering, RAW
  alternative); how many unedited HEIC assets lack a full-size JPEG (decides A4); whether an edit's rendering keeps the
  original's Date Taken (decides question 2).
- The listing: whether all-photos is ordered by asset date (a window found by halving ranks, about 16 small queries for
  60,000); how the Shared Library zone is listed and whether an item names the participant who added it.
- The session: how long a trusted session lives; whether pyicloud's logout ends it at Apple.

Steady-state writer: imported files are ordinary files in the event folder; the watcher, folder sync and index keep them
right as any other (as event-gathering.md). A connection's seal is written only by `icloud.py` through
`connected_accounts.kept_session`, at sign-in and after each listed page (Apple rotates its session token; Security 5).
One-offs: none. A0's script is not merged.

## Units (each one domain, each leaving the trunk whole)

Decision for A0: owner, 2026-12-20, approved A0 ("A0 Apple spike"; to run it signed in once at this PC).
Decision for A1:
Decision for A2:
Decision for A3:
Decision for A4:

| Unit | Delivers | Domain | Lines | Needs |
|---|---|---|---|---|
| A0 | Spike: a script run by the owner at this PC, signed in with their Apple ID, printing counts and field names only (never a name, a path, an address or a picture); the facts above written into this plan | Integration (owner signed in) | script + note | none |
| A1 | Sign-in as a connection: the dependency pinned, `icloud.py` sign-in, restore and `_Guarded`, `kept_session`, the two routes, the gear's Apple card and dialog, the pyicloud guard, Security 1-7's tests | Integration (+ Views for the card) | ~1,100 | A0; connections-per-admin.md C1 |
| A2 | The own library as a source: `SOURCES` + `icloud`, the Select card, `listed` by the window, the fetch's page step, the still of a Live Photo, an edit's rendering | Integration (+ Views for the card) | ~900 | A1 |
| A3 | The Shared Library as a second place of the connection: its card line, its cursor place, its credit | Integration | ~400 | A2 |
| A4 | HEIC with no full-size JPEG converted on arrival (only if A0 counts any): a decode-only HEIF reader, the original's Exif kept in the JPEG | Files | ~400 | A0, A2 |

Live count / user action: A1, the owner adds an Apple account under the gathering page's gear; A2/A3, the owner presses
Fetch on a gathering's iCloud card (no live rows: a new source).

**How it fails** (each unit's brief carries its own lines):
- Server restarted (or an update handed over) between the password and the code: the ceremony was in memory only; the
  code's POST names a ceremony there is none of and is told "expired" ("took too long, or the server restarted
  meanwhile"); nothing was written; the owner types the password again and Apple sends a new code. A ceremony folder
  left by the stopped server is removed at the next start (Security 2). (A1)
- The owner closes the tab at the code step: the ceremony expires at CEREMONY_SECONDS and is dropped, with its folder,
  at the next start or code POST or at forget(); A1 drops the password at the earliest point A0 found. (A1)
- A wrong code: said, the ceremony kept for 3 tries, then ended ("Sign in again"); never retried by TagPup. (A1)
- Rapid clicks: the dialog's button is disabled while its POST is out; a second start by the same asker ends their
  first ceremony (its folder removed), so one code at a time is awaited. (A1)
- Apple's 503 or throttling at sign-in: one sentence ("Apple is not taking sign-ins right now: try again in a few
  minutes"), never retried automatically (each retry sends the owner another code). (A1)
- Advanced Data Protection with web access off, or a security-key Apple ID: refused before the connection is kept (A1
  reads the photos service once before `kept_session`), with the sentence that names the iPhone setting. (A1)
- The seal does not open (another Windows user, another PC, a copied gather file): `dpapi.unseal` raising is
  needs-sign-in, the source lists nothing (test in A1). (A1)
- The code is asked mid-fetch (Apple ended the session, or the password changed): the job never asks a person; on a 421
  the restore retries by token once, never by SRP, then `_needs_sign_in`, the source stopped "Apple asks for the password
  and code again: sign in again under the gathering page's gear, then Fetch again"; its cursor keeps the page. (A1, A2)
- Session ends between listing a page and downloading it, or a download address runs out: the page is listed again once
  (as OneDrive's STALE_PAGE), its addresses new; a second refusal is the case above. (A2)
- Apple answers 5xx or 429 to a page or a file: `Unavailable`, the source stopped with AWAY ("Apple: Fetch again later");
  no back-off loop on the job thread. (A2)
- Two libraries (or two gatherings) using one Apple ID: connections live in the home's gather file, one serves every
  library; the fetch job runs one source at a time per process, so one session is never used by two fetches; a sign-in
  again mid-fetch takes `_lock_of(account_id)`, and the fetch's rotated token is dropped because the seal changed
  (Security 5); the next page reads the new seal. The CLI fetches nothing. (A1, A2)
- A 60,000-photo library: the window's first rank is found by halving (about 16 one-record queries), then pages read
  until past the window's end and its margin; nothing walks the whole library on an event's gathering. A photo added or
  deleted at Apple mid-fetch shifts ranks by one: each page starts one rank early, the repeat skipped by `seen`. (A2)
- HEIC with no full-size JPEG: until A4 (or if A0 counts none and A4 is not built), counted "not taken (HEIC)" in the
  source's line, never a silent skip, never a candidate the import then refuses. (A2)

**What the owner sees.** The gathering page's gear (connections-per-admin.md C1): "Add Apple account": Apple ID and
password, then "Type the code Apple showed on your iPhone", then the card (the Apple ID address, shown to its admin
only; connected / needs sign-in; last used) with Sign in again and Remove. Remove signs the session out at Apple when A0
found logout works, and says to check Apple's devices list (Settings > your name on the iPhone) either way. The Select
step: one card per Apple connection, "iCloud Photos" (A3 adds "Shared Library" under it); after Fetch, the job line and
the card's line ("214 photos, 9 videos taken in; 31 Live Photo motions left at Apple; 2 not taken (HEIC)"). A sign-in
takes a few seconds plus the code; the window's search a few seconds before the first file. Sign in again is possible
at this PC only (Security 1): from a phone the card says so.

**Browser tests** (DECISIONS 2026-12-19, #5383; Chromium at 1440x900 and 390x844, Flask's test client, a home of its own,
the pyicloud seam faked inside `icloud.py`, fictional names): A1 `tests/test_connecting_an_apple_account_in_a_browser.py`
(the gear, add, password step, code step, a wrong code's sentence, the needs-sign-in card); A2 and A3 extend
`tests/test_a_gathering_s_cards_in_a_browser.py` (the iCloud card, its fetched line, its stopped "sign in again" line, the
Shared Library line). Scenario tests: A1 `tests/test_an_apple_account_is_connected_with_its_code.py` (Security 2-7's
cases live here), A2 lifts `tests/test_a_gathering_fetch_stops_and_says_why.py`; each new file in `tests/owners.py`.

## Security points (from the security review, 2026-12-19; each with its owner and the test that guards it)

1. **The door.** Both routes are entries of `security.THIS_PC_ONLY`, placed before `("/api/connected", _CONNECTED)` as
   `/api/connected/clients` is, so the first entry a path is under is theirs; they are NOT in `SIGNED_IN_MAY` and NOT in
   `auth.NEEDS`: the remote door refuses them whoever is signed in, the public door has no such blueprint. Classed in
   `tests/test_write_routes_are_classified.py` (the home's gather file: no face, tag or photo). The connection a sign-in
   makes is the asker's (`auth.acting`), whose and who sees it per C1. Owner: Integration. Guards:
   `test_what_is_this_pcs_alone_is_refused_at_the_remote_door` (tests/test_the_remote_door.py),
   `tests/test_every_route_answers_this_pc_or_says_why.py`.
2. **The ceremony.** `/start` (Apple ID, password) answers a ceremony id, `secrets.token_urlsafe(32)`, kept in
   `icloud._ceremonies` with the asker, the pyicloud object and its expiry (CEREMONY_SECONDS). `/code` takes
   `{ceremony, code}`: an unknown, used or expired id is "expired" and nothing is written; a wrong code counts, the third
   ends it; a right one pops it before the connection is kept. `icloud.forget()` clears them, as
   `connected_accounts.forget` does. If A0 finds pyicloud needs a folder, each ceremony has its own under the home
   (never `%TEMP%`), removed when the ceremony ends and, for one a stopped server left, at the server's start. Owner:
   Integration. Guard: the scenario test (a used id, an expired id, a fourth code, a restart's leftover folder removed).
3. **Files, keyring, the password.** Kept: Apple's session token, trust token and cookies, one DPAPI seal in
   `connected_accounts.token`; nothing else, nowhere else. The Windows Credential Manager is never read or written. The
   password is never stored and is dropped at the earliest point A0 found; no restore re-runs SRP. The owner accepted,
   2026-12-19, that this seal opens the whole account for anyone running as this Windows user (question 9). Owner:
   Integration. Guards (A1's scenario test): no file under `%TEMP%\pyicloud` or a ceremony folder after a sign-in and a
   fetch (a stray planted there is removed at start); a fake `keyring` module whose every call raises, and sign-in,
   restore and fetch all pass; no string equal to the password anywhere in `vars()` of the kept object, walked
   recursively; a 421 restore retries by token once, makes no SRP call, then needs sign-in; the unsealed row's keys are
   exactly `session_token`, `trust_token`, `cookies`; `dpapi.unseal` raising is needs-sign-in and lists nothing.
4. **The HTTP seam.** Apple's session is the whole account (mail, drive, deleting photos), unlike Google's and
   Microsoft's read-only scopes. `icloud.py` hands pyicloud `_Guarded`, a session whose `request()` is TagPup's and
   raises `icloud.Refused`, sending nothing, for any host outside `icloud.HOSTS` (a fixed tuple, A0 confirms), any
   CloudKit path other than `records/query` and `zones/list` (`changes/database` only if A3 needs it; `records/modify`
   refused), any method other than GET and POST. A file's bytes go by `https_json.download` with `serves_files` a host
   ending `.icloud-content.com` only. The allow-list of pyicloud attributes `icloud.py` may call (no delete, upload,
   album or device call) stays as a second ring. Owner: Integration. Guard: A1's scenario test drives a `records/modify`
   and a `www.icloud.com` call through the kept object, each `Refused` with nothing reaching the fake transport, and
   fails on a pyicloud call outside the allow-list.
5. **The rotated token.** After a listed page, the new session token is written under `_lock_of(account_id)` only when
   the seal in the row is the one the page was read with; otherwise (signed in again, removed) it is dropped. Owner:
   Integration. Guard: the scenario test signs in again between a page's read and its write; the newer seal stands.
6. **Logs.** An event logs the connection's id and service, the step that ended and Apple's status number; never the
   Apple ID address, the password, the code, a token or a cookie. The `pyicloud` logger is held at WARNING, its password
   filter kept. Owner: Integration. Guard: A1's scenario test captures the root logger at DEBUG over a sign-in, a wrong
   code, a 421 restore and a fetch, with distinctive fixture values (Apple ID, password, code, session token, trust
   token, scnt, cookies), and finds none in any record, the request log line, a 500 reply or the job run's row.
7. **Where the password and code travel.** Typed in TagPup's dialog (`type=password`; the owner declines the browser's
   save prompt, nothing in TagPup stores it), sent once each in a POST body (X-TagPup, same origin, `security.refusal`),
   never in an address, a GET, a reply, `/api/usage` or the journal; to Apple only through pyicloud's SRP step. The code
   route is the beginning asker's, 3 tries, used once (Security 2); the start route this PC's alone (Security 1). Remove
   calls Apple's logout best-effort when A0 found it works (a failure does not stop the Remove), and points to Apple's
   devices list. Owner: Integration (routes), Views (the dialog). Guards: the browser test (the password field's type;
   no password in any request's address), Security 6's capture.

## The owner's answers (2026-12-19)

1. A HEIC photo: Apple's full-size JPEG where the asset has one, else converted to JPEG on arrival (A4, built only if A0
   counts unedited HEIC assets with no full-size JPEG); until then counted "not taken (HEIC)".
2. An edited photo: the edited version, if A0 shows its rendering keeps the original's Date Taken (else asked again).
3. A Live Photo: the still only; its motion left at Apple and counted.
4. Where an Apple sign-in is typed: this PC alone (Security 1).
5. A Shared Library item's credit: the participant who added it when Apple says so (A0 checks), else the connection's
   admin.
6. Hidden and Recently Deleted: never fetched.
7. A backfill from iCloud: not now; the iCloud card shows only on an event's gathering.
8. The A0 spike: yes, the owner signs in once at this PC before A1 is briefed.
9. The DPAPI seal of a whole-account session: risk accepted; Remove signs out at Apple best-effort when A0 found logout
   works, and points to Apple's devices list.
10. The Apple ID address: shown to its admin only, never logged.
