# Apple ID source: the owner signs in an Apple ID once, and a gathering fetches the event's photos and videos from that iCloud Photos library and the Shared Library it belongs to

Status: proposal (2026-12-19), from DECISIONS 2026-12-19 "AN APPLE ID SIGN-IN IS A GATHERING SOURCE; ONLY APPLE'S
SESSION IS KEPT". Nothing built. The owner decides the units and answers the questions at the end; the security reviewer
reads "Security points" before A1 is briefed.
Live count (read-only, 2026-12-19): no Apple item anywhere yet (a new source). The home's gather file holds 4
connections (Google 1 connected; Microsoft 2 connected, 1 removed), 6 gatherings, and candidates by source: OneDrive 828,
Google Picker 76, drop 1. The six libraries hold 0 HEIC rows; photos whose camera names Apple or an iPhone: 122 of 60,426
in photo_index, 0 in the other five (the owner's iPhone photos reach the library as JPEG today).
Domains: Integration (the connection, routes, the fetch), Views (Settings' card and dialog, the Select step's card), Files
(only if A4 is chosen: HEIC on arrival); integration reviews the seams, the security reviewer the sign-in.
No migration: `store/gather.SOURCES` is a tuple, not a CHECK ("a later source is one more name here"), and
`connected_accounts.service` is free TEXT; the Shared Library is a second place of one connection in `source_cursors.place`.

## The sweep: what the source reuses, what is new

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| A connection's row: whose, list, status, last used, needs sign-in, remove | `services/connected_accounts.py` (`listed`, `connection`, `_needs_sign_in`, `remove`, `_lock_of`), `store/connected_accounts.py` | Integration | existing: one function added to keep a sealed session that came by no OAuth (`kept_session`), beside `_keep`; `remove` drops the seal (no OAuth revoke) |
| A secret at rest | `core/dpapi.py` `seal`/`unseal` (current user, ENTROPY); `connected_accounts._opened` (unopenable = sign in again) | Integration | existing, unchanged |
| "Sign in again" to a reader | `connected_accounts.NotUsable` / `REFUSED_SIGN_IN`; the fetch's `_stopped_by` turns it into the source's sentence | Integration | existing, unchanged |
| Apple's sign-in (password, then the code, then trust) and a session restored from its seal; listing a library; nothing else | `services/sources/icloud.py`, the ONLY importer of pyicloud (guard: `tests/test_rules_have_one_owner.py`, as ExifTool's) | Integration | new |
| A sign-in begun and waiting for its code | `icloud._ceremonies`, the shape of `connected_accounts._ceremonies`: in memory, CEREMONY_SECONDS, the admin who began it, used once | Integration | new, same rule |
| Routes | `web/connected_routes.py` (`/api/connected/apple/start`, `/api/connected/apple/code`); `web/auth.NEEDS` ADMIN; not on the public door's blueprint list | Integration | existing file |
| Settings card and the sign-in dialog | `web/workbench/connected.js` (an Apple card beside Google's and Microsoft's; the dialog through `web/common/dialog.js`) | Views, Integration | existing file |
| The Select step's card | `web/tagpup/gathering-icloud.js` beside `gathering-onedrive.js`, put in the step by `gathering-select.js`, the frame and lines from `gathering-sources.js` | Views | new module, existing frame |
| Fetch: job, cursor, stop and go on, `seen`, take-in | `jobs/gather_fetch.py`, `services/gather_fetch._Run` (`LISTERS` gains `icloud`), `source_cursors` | Integration | existing; `_pages` asks the lister for its page (one loop, not a second) |
| A gathering's window on the listing | `icloud.listed` (as `onedrive.listed`), chosen by `gather_fetch._Run._near` | Integration | new, same rule |
| A file's bytes | `https_json.download` to the pre-signed address, `icloud.serves_files` naming Apple's content hosts | Integration | existing, unchanged (if A0 finds the address needs no cookie) |
| Date and identity on arrival | `gather_fetch.arrive`: the file's own Date Taken in the gathering's zone wins, Apple's asset date only when the file holds none; remote id `<zone>:<master record name>` | Integration | existing, unchanged |
| Duplicates (a photo also picked from Google, a JPEG twin) | `gather_duplicates` (same bytes, near time 5 s, `seen` by remote id) | Files | existing, unchanged |
| Dependency | `requirements.txt`: `pyicloud==<the version A0 read>`, with the comment the others carry (why, licence, a major checked before taken) | Integration | existing file |
| HEIC to a JPEG the library takes | `tagpup/files/` beside `images.py` (only on question 1's answer (b)) | Files | new, A4 |

Reused unchanged: DPAPI, the row lifecycle, needs-sign-in, the fetch job and its one-source-at-a-time queue, cursors,
take-in, arrive, duplicates, import, provenance, the review. New: one module that talks to Apple, two routes, one Settings
card and dialog, one Select card. What does not fit the OAuth shape (no client, no redirect, no refresh token) stays in
`icloud.py`; `connected_accounts.SERVICES`' OAuth paths (`begin`, `finish`, `_client`) refuse `apple`.

Facts A0 must read, not assumed here: pyicloud's (timlaing fork) version, its `Requires-Dist` and each licence (upstream
is MIT; expected: requests, srp, keyring, click, certifi, tzlocal); where it writes its session (a cookie jar and a
session JSON under `cookie_directory`, in plain text by default) and whether it reads or writes the Windows Credential
Manager (keyring) when given no password; whether the object keeps the password after the SRP step; the versions a real
asset carries (original HEIC, full-size JPEG rendering, medium JPEG, Live Photo motion, an edit's rendering, RAW
alternative); whether the all-photos listing is ordered by asset date (so a window is found by halving ranks, about 16
small queries for 60,000); how the Shared Library zone is listed and whether an item says which participant added it;
whether a download address needs a cookie; how long a trusted session lives; whether a logout ends it at Apple.

Steady-state writer: imported files are ordinary files in the event folder; the watcher, folder sync and index keep them
right as any other (as event-gathering.md). A connection's seal is written only by `icloud.py` through
`connected_accounts.kept_session`, at sign-in and after each listed page (Apple rotates its session token).
One-offs: none. A0's script is not merged.

## Units (each one domain, each leaving the trunk whole)

Decision for A0:
Decision for A1:
Decision for A2:
Decision for A3:
Decision for A4:

| Unit | Delivers | Domain | Lines | Needs |
|---|---|---|---|---|
| A0 | Spike: a script run by the owner, signed in with their Apple ID, printing counts and field names only (never a name, a path or a picture); the facts above written into this plan | Integration (owner signed in) | script + note | none |
| A1 | Sign-in as a connection: the dependency pinned, `icloud.py` sign-in and restore, `kept_session`, the two routes, the Settings card and dialog, the pyicloud guard | Integration (+ Views for the page) | ~1,100 | A0 |
| A2 | The own library as a source: `SOURCES` + `icloud`, the Select card, `listed` by the window, the fetch's page step, Live Photo and edited-version rules per the owner's answers | Integration (+ Views for the card) | ~900 | A1 |
| A3 | The Shared Library as a second place of the connection: its card line, its cursor place, its credit | Integration | ~400 | A2 |
| A4 | HEIC on arrival per question 1 (only if (b)): a decode-only HEIF reader, the original's Exif kept in the JPEG | Files | ~400 | A0, A2 |

Live count / user action: A1, the owner adds an Apple account in Settings; A2/A3, the owner presses Fetch on a
gathering's iCloud card (no live rows: a new source).

**How it fails** (each unit's brief carries its own lines):
- Server restarted (or an update handed over) between the password and the code: the ceremony was in memory only; the
  code's POST finds none and says SAID "expired" ("took too long, or the server restarted meanwhile"); nothing was
  written; the owner types the password again and Apple sends a new code. A session folder of pyicloud's (if A0 finds it
  cannot save to memory) is per ceremony and removed after each call and at the server's start. (A1)
- The owner closes the tab at the code step: the ceremony ends at CEREMONY_SECONDS, the password dropped with it. (A1)
- A wrong code: said, the ceremony kept for 3 tries, then ended ("Sign in again"); never retried by TagPup. (A1)
- Apple's 503 or throttling at sign-in: one sentence ("Apple is not taking sign-ins right now: try again in a few
  minutes"), never retried automatically (each retry sends the owner another code). (A1)
- Advanced Data Protection with web access off, or a security-key Apple ID: refused before the connection is kept (A1
  reads the photos service once before `kept_session`), with the sentence that names the iPhone setting. (A1)
- The code is asked mid-fetch (Apple ended the session, or the password changed): the job never asks a person; the
  restore fails once silently with the trust token, then `_needs_sign_in`, the source stopped "Apple asks for the password
  and code again: sign in again under Connected accounts, then Fetch again"; its cursor keeps the page. (A2)
- Session ends between listing a page and downloading it, or a download address runs out: the page is listed again once
  (as OneDrive's STALE_PAGE), its addresses new; a second refusal is the case above. (A2)
- Apple answers 5xx or 429 to a page or a file: `Unavailable`, the source stopped with AWAY ("Apple: Fetch again later");
  no back-off loop on the job thread. (A2)
- Two libraries (or two gatherings) using one Apple ID: connections live in the home's gather file, one serves every
  library; the fetch job runs one source at a time per process, so one session is never used by two fetches; a sign-in
  again mid-fetch waits on `_lock_of(account_id)` and the next page reads the new seal. The CLI fetches nothing. (A1, A2)
- A 60,000-photo library: the window's first rank is found by halving (about 16 one-record queries), then pages read
  until past the window's end and its margin; nothing walks the whole library on an event's gathering. A photo added or
  deleted at Apple mid-fetch shifts ranks by one: each page starts one rank early, the repeat skipped by `seen`. (A2)
- HEIC: per question 1; until A4, a HEIC with no JPEG rendering is counted "not taken (HEIC)" in the source's line, never
  a silent skip, never a candidate the import then refuses. (A2)

**What the owner sees.** Settings > Connected accounts: "Add Apple account": Apple ID and password, then "Type the
code Apple showed on your iPhone", then the card (Apple ID address, connected / needs sign-in, last used) with Sign in
again and Remove; Remove says Apple keeps the session until it ends or the owner signs it out in Apple's devices list. The
Select step: one card per Apple connection, "iCloud Photos" (A3 adds "Shared Library" under it); after Fetch, the job
line and the card's line ("214 photos, 9 videos taken in; 31 Live Photo motions left at Apple; 2 not taken (HEIC)").
A sign-in takes a few seconds plus the code; the window's search a few seconds before the first file.

**Browser tests** (DECISIONS 2026-12-19, #5383; Chromium at 1440x900 and 390x844, Flask's test client, a home of its own,
the pyicloud seam faked inside `icloud.py`, fictional names): A1 `tests/test_connecting_an_apple_account_in_a_browser.py`
(add, password step, code step, a wrong code's sentence, the needs-sign-in card); A2 and A3 extend
`tests/test_a_gathering_s_cards_in_a_browser.py` (the iCloud card, its fetched line, its stopped "sign in again" line, the
Shared Library line). Scenario tests: A1 `tests/test_an_apple_account_is_connected_with_its_code.py`, A2 lifts
`tests/test_a_gathering_fetch_stops_and_says_why.py`; each new file in `tests/owners.py`.

## Security points (the security reviewer reads these before A1)

1. Where the password and the code travel: typed in TagPup's dialog (`type=password`, no `autocomplete` saving),
   sent once each in a POST body (X-TagPup, same origin, `security.refusal`), never in an address, a GET, a reply,
   `/api/usage` or the journal. The password goes to pyicloud's SRP step (Apple never receives it in clear) and is
   dropped when the ceremony ends; A0 says whether the pyicloud object holds it, and A1 clears it after the SRP step.
2. Which door may start a sign-in: recommended this PC's alone (`security.THIS_PC_ONLY` for both routes, question 4);
   never the public door (the blueprint is not registered there, and an admin is capped there anyway).
3. Kept: Apple's session token, trust token and cookies, one DPAPI seal in `connected_accounts.token`; no plain file
   outlives a call; the Windows Credential Manager is never read or written (keyring); a gather file copied to another
   user or PC opens nothing and its connection asks to sign in again.
4. Unlike Google's and Microsoft's read-only scopes, Apple's session is the whole account (mail, drive, deleting
   photos) for about two months. `icloud.py` calls only reads: a test fails on any pyicloud call outside a short allowed
   list (no delete, upload, album or device call).
5. What an event logs: the connection's id and service, the step that ended and Apple's status number; never the Apple ID
   address, the password, the code, a token or a cookie. The `pyicloud` logger is held at WARNING and its password
   filter kept; A1's test captures every log record of a sign-in and a fetch and finds none of those strings.
6. Brute force: the code route is the beginning admin's, used once, 3 tries; the start route is admin-only at this PC.

## Questions only the owner can answer (each with a recommendation)

1. A HEIC photo (an iPhone's default): (a) Apple's full-size JPEG rendering where the asset has one, else not taken and
   counted; (b) as (a), else converted to JPEG on arrival with a decode-only reader (unit A4, a new dependency and its
   licence); (c) Apple's medium JPEG (a smaller picture). Recommended: (b), A4 built only if A0 finds unedited HEIC
   assets lack a full-size JPEG.
2. An edited photo: the edited version (what the family sees in Photos) or the untouched original? Recommended: the
   edited version, if A0 finds its rendering keeps the original's Date Taken.
3. A Live Photo: the still only, its 3-second motion left at Apple and counted, or both as a photo and a clip (the
   library has no pairing, DECISIONS 2026-11-02)? Recommended: the still only.
4. Where may an Apple sign-in be typed: this PC alone, or also the private remote address (as Google's and OneDrive's
   connections may)? Recommended: this PC alone (a password and code cross no network; Sign in again from a phone is
   not possible).
5. A Shared Library item's credit: the participant who added it when Apple says so, else the connection's person? Or
   always the connection's person? Recommended: the participant when Apple says (A0 checks), else the connection's.
6. Hidden and Recently Deleted: never fetched? Recommended: never.
7. A backfill (a gathering of no event folder) from iCloud, which walks the whole library? Recommended: not now; the
   iCloud card shows only on an event's gathering until asked.
8. A0 needs the owner's Apple ID signed in once at this PC (about 15 minutes, a code on their iPhone). Recommended: yes,
   before A1 is briefed: what A0 reads decides question 1 and A1's session handling.
