# Event gathering: the owner gathers an event's photos and videos from family, guests, Google and OneDrive into one review, and files the keepers into the event folder with where each came from

Status: approved by the owner 2026-12-15 (design walkthrough; all six questions answered). Nothing built.
Live count: none yet (a new feature over new tables; nothing to backfill). Count event folders with a date range per library in S3.
Domains: Data (the new tables), Files (holding area, import, duplicates, Takeout reader), Media (video in review), Views (review pages, drop page, clusters), Integration (routes, jobs, accounts, Google and OneDrive sources, drop link); integration reviews the seams.

**What it is.** A *gathering* belongs to one event folder: a time window (start, end, zone), the sources switched on, an optional drop link, and the contributors seen. Every source produces *candidates* into a *holding area* outside every library. The owner reviews them in one queue (by contributor, duplicates stacked, out-of-window items dimmed at the end and clustered into suggested new folders), tags and captions, and approves. Import copies approved files into the event folder through the one write path, with provenance. Photos and videos alike.

**Owner decisions (2026-12-15).**
- Drop link: anyone with the link and a passcode, after typing their name; closes on a date the owner sets. Upload only: it never lists or shows anything.
- Sources in order: drop link (covers photos received by text), Google (where most event photos gather), OneDrive (some family back up there), Takeout backfill. Apple skipped for now (Apple users use the drop link).
- Accounts: any admin connects several accounts (their own and a family member's); that family member may also be an admin connecting their own. Each connection records whose account it is, which sets the credit. Admin-only for now; owned per person so it can open later. A Connected accounts page in Settings lists each person's connections (service, account name, status: connected / needs sign-in / last used), adds another (several of the same service allowed), signs one in again, and removes one (revoking it at the service).
- Out-of-window items: dimmed at the end of the queue, AND grouped by time into suggested new folders ("Nov 22, 2:10 to 5:40 PM: 18 photos, 3 videos, from 3 people. Create folder?"). A cluster needs at least 8 items or 2 contributors; one inside an existing folder's dates is offered to that folder.
- Duplicates: keep the larger original, list every sender in provenance, the kept file's sender is the photographer.
- Sync is one way into TagPup. Nothing is ever changed or deleted at Google or Microsoft, and no library file is removed because it vanished from a service.

**Service facts that bound it (checked 2026-12-15).** Google Library API reads only app-created items since 2025-03-31; the Picker is the only way to user photos: manual sessions, no date filter (the person searches by date inside it), max 2,000 items, 60-minute download URLs, `=d` drops GPS, `=dv` for video once processed; video downloads are compressed (rclone docs), so a Google-picked video is labelled "compressed copy". OneDrive Graph: full read, date taken, delta; `sharedWithMe` retired after Nov 2026 (a shared folder added to the person's OneDrive is reachable). Scopes read-only: `photospicker.mediaitems.readonly`, `Files.Read`. Client ids and secrets are the installer's own (Google Cloud and Azure app registrations), kept outside the repo.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Gatherings, candidates, connected accounts, provenance rows | a new home file beside accounts (`data/gather/gather.db`, its own folder so the library picker never offers it), opened only through `tagpup.store.db`; `tagpup/store/gather.py` | Data | new |
| Holding area | one folder under `TAGPUP_HOME` outside every root; content hash on arrival | Files | new |
| Import into the event folder, provenance written into the file | `tagpup/services/gather_import.py` through the one write path; name clash gets a suffix | Files | new over existing write path |
| Duplicate check | remote id seen, same hash (candidate or library, via `photo_fingerprints`), near match by time within 2 s and similar picture | Files | new over existing fingerprints |
| Time clusters to suggested folders | reuse `tagpup/core/clustering.py` where it fits | Views | new caller |
| Connected accounts (OAuth, several per person, DPAPI tokens, remove = revoke) | `tagpup/services/connected_accounts.py` | Integration | new |
| Sources | `tagpup/services/sources/` one add-on each: `drop`, `google_picker`, `onedrive`, `takeout` behind one small interface (list in window / pick session / pushed) | Integration (Takeout reader: Files) | new |
| Routes and background fetch | `tagpup/web/gather_routes.py`; fetch as a job with progress on Activity | Integration | new |
| Review pages | desktop Gather panel and queue; phone queue; drop page (public, upload only) | Views | new |
| Video in review | poster frame, play on hover or tap, "compressed copy" label | Media | new over existing frames |

Steady-state writer: imported files are ordinary files in the event folder; the watcher, folder sync and index keep them right as any other. Provenance rows follow a moved file as the photo row does.
One-offs: none.
How it fails (each unit's brief names its own): a drop upload cut off half way (chunked, resumable, nothing in holding until whole); two uploads of the same file at once (hash claim); a Google session whose 60 minutes run out mid-download (the rest re-picked, said); a token revoked at the service (the account shows "sign in again"); the event folder renamed while its gathering is open (follows the folder's id); import while the sync job walks (waits its turn, said); the share away during import (nothing half written; retried).

Cuts (one domain each, worker brief cites `Plan: docs/plans/event-gathering.md`, at most three items):

| Unit | Delivers | Domain | Lines | Needs | Wave |
|---|---|---|---|---|---|
| S1 | Google picker spike: shared albums, partner photos, video quality; a script and a note, no merge | Integration (owner signed in) | script | Google client id | 1 |
| S2 | OneDrive spike: personal "Request files", delta, date taken | Integration (owner signed in) | script | Azure app id | 1 |
| S3 | Door check: can the public sign-in door serve an unauthenticated upload route; what of the logins plan is built | Integration | note | none | 1 |
| F1 | Storage tables and migrations | Data | ~300 | none | 1 |
| F2 | Holding area and import with provenance | Files | ~400 | F1 | 2 |
| F3 | Duplicate check | Files | ~300 | F1 | 2 |
| F4 | Time clusters to suggested folders | Views | ~300 | F1 | 2 |
| G1 | Connected accounts | Integration | ~300 | F1 | 2 |
| T1 | Takeout reader (JSON pairing, Exif wins) | Files | ~400 | F1 | 2 |
| G4 | Connected accounts page in Settings (list, add several per service, sign in again, remove) | Views | ~250 | G1 contract | 3 |
| F5 | Routes and fetch job | Integration | ~350 | F2, F3 | 3 |
| F6 | Desktop review queue | Views | ~700 | F5 contract | 3 |
| F7 | Phone review queue | Views | ~400 | F5 contract | 3 |
| F8 | Video in review | Media | ~200 | F2 | 3 |
| D1 | Drop link service (token, passcode, closing date, rate limit, chunked upload, type by content) | Integration | ~400 | F2, S3 | 3 |
| D2 | Drop page and QR | Views | ~400 | D1 contract | 4 |
| D3 | Security review of drop link and accounts, findings fixed | Integration | review | D1, G1 | 4 |
| G2 | Google picker source | Integration | ~300 | G1, S1, F5 | 4 |
| G3 | "Pick from Google" buttons | Views | ~200 | G2 contract | 4 |
| O1 | OneDrive source | Integration | ~400 | G1, S2, F5 | 4 |
| O2 | "From your accounts" panel | Views | ~250 | O1 contract | 5 |
| T2 | Takeout backfill review by month | Views | ~300 | T1, F4, F6 | 5 |
| R1 | Scenario tests for the four scenarios, small committed test library | Integration | ~400 | wave 4 | 5 |

Units in one wave run in parallel, each its own worker in its own worktree. The first real gathering works after wave 4.
Design doc with scenarios and references: kept by the owner outside the repo.
