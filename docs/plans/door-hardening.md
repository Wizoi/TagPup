# Door hardening: the remote doors hold under an automated flood, a session in the wrong hands does little, and a person hears of it on their phone

Status: planned 2026-12-30 (owner's decisions; Integration, Data, Views/AI and security swept; the written plan reviewed
by Integration, Data and security; three security reads). Built 2026-12-31: 33 units merged, the whole suite green on
8ad1d65bc and released from it, but for DV4's review fixes, which never reached the trunk ("As built", below).
Domains: Integration (doors, routes, jobs, the hand-over, the CLI), Data (the accounts file, the journal, stored
switches), Views/AI (Suggest, what a view withholds), Files and Media beside them for photo copies and clips; the
security reviewer red- and blue-teams every unit.

This page says only the defences. Each unit's brief carries what it fixes, and each fix's finding is recorded in the
merge that lands it.

## The decisions

- No captcha. Global ceilings hold whatever the number of addresses (owner, 2026-12-30, Q-S1: "A").
- Alerts reach a person as an ntfy phone notification: one plain sentence, no names or addresses (owner, 2026-12-30,
  Q-S2: "A"). Later answers the same day added a new passkey, a link made public, a person's day of views or downloads
  far above normal, and a contributor's day of changes to the kinds.
- Asking to join stays open at the public address, held by the ceilings, and each new request sends a notification
  (owner, 2026-12-30, Q-S3: "B, and use notify when we get one").
- A switch on Admin and a CLI command close the public address: only that address, at once, a short sentence for
  visitors, the local and private addresses keep working, closed across restarts until reopened (owner, 2026-12-30,
  Q-S4: "A"). Closing also signs out everyone who signed in through it (Q-H2: "B"). The button says "Close the public
  address" (Q-H9: "Close the public address (Recommended)").
- The CLI changes the switch and the alert settings by asking the running server through a route only this PC reaches;
  the server is the one writer (Q-H10: "Through the server (Recommended)").
- Reading, downloading and changing are counted by the server per person per day and alert; nothing is refused for
  volume (Q-H11: "Alert only, never refuse"; contributor: "Undo-by-person first (Recommended)").
- No accounts-file version 8: a server rolled back meets a newer accounts file and refuses every remote sign-in
  (`store/accounts.py` checks the version for equality). Every unit reads what the file already holds.
- The ntfy server and topic are the owner's values, set at this PC; never in the repository, a page's answer or a log.

Decision for DH1, DH2, DH3, DH4, DH5a, DH5b: owner, 2026-12-30: "A" to each of Q-S1, Q-S2 and Q-S4, Q-S3 "B, and use notify when we get one", and the answers Q-H1 to Q-H10 the same day (above and in each brief).
Decision for DH6a, DH6b, DH7, DH8, DH9, DN1, DN2, DN3, DN4, DN5: owner, 2026-12-30: "review and ensure we are protected" (the review; each low fixed or decided by the rules).
Decision for DH10: owner, 2026-12-30: "Yes, after one pass (Recommended)" (the browser security rule on the local address too).

## The mechanisms, each with its one place

| Mechanism | The ONE place it lives | Owner |
|---|---|---|
| Who counts as somebody using the app, for an update's hand-over | `web/lifecycle.py` `Lifecycle`, reading the person the Door resolved; the Switch's own record in `updates/state.json` holds how long a person may defer | Integration |
| The sign-in limits, the global ceiling, a lock kept across a restart | `services/accounts.py` (`_keys`, `_admit` in the password path, one "is this login held" reader); read back from the account events | Data |
| Requests to join: asked and waiting, expiry, counts | two predicates in `store/accounts.py`; counted from the account events in `_add`'s write; the sweep in the next request's write | Data |
| A phone alert | `services/alerts.py` `tell(kind)`: fixed sentences, at most one integer, a budget per kind, sent through `services/https_json.py` on a `runtime.Background`, after the write commits | Integration |
| The alert settings | a file beside the accounts file, written only by the server, through a route only this PC reaches; pages see "set" or "not set" | Integration (Data reviews) |
| The public address's switch | `services/public_door.py`; one accounts write ends the sessions opened there and records the event; `auth.Door` asks it first at the public door | Integration (Data reviews) |
| Requests a door may hold at once | `web/app.py` `by_port`: a cap in flight per door and per person at the remote doors, the local door's share reserved | Integration |
| A photo copy's size and decodes at once | `services/photos.py` / `web/responses.py`: the sizes the pages ask, a few decodes at once per door | Files, Views |
| What a failure tells a remote person | `web/responses.error`: at a remote door a status of 500 or more says one fixed sentence and a short reference to the log line | Integration |
| A count of refused requests | `auth.Dressed` counts; `tagpup/logs.py` keeps a log of its own, a line a minute | Integration |
| Suggest runs and bulk edits under way | `jobs/suggestions.py`'s registry of runs; `services/batches.claim` | Views/AI, Integration |
| Bytes served, counted per person | one table of the routes that serve bytes and one `after_request` in `web/app.py`; `services/usage.py` counts in memory and writes once a minute | Integration |
| History's lines; undoing one person's changes since a time | `services/journal.py` (lines keyed by group and maker; the undo loop through the one per-change undo, a dry run by default) | Data |
| A person's ways in | `services/accounts.py` and `store/accounts.py` (the invite, a new passkey's confirm, session lifetimes, ceremonies counted by purpose and person) | Data |
| A share link's limits | `services/share_links.py` `make` and every writer of a public token | Integration, Data |

Contract rows to add: `accounts` -> `alerts.tell`; `resource_health` -> `alerts.tell`; `auth.Door` -> `public_door.closed`;
`usage` -> `alerts.tell`; `journal` -> `alerts.tell`.

Steady-state writer: no photo or clip is written by this plan but by the undo a person asks for, through the existing
per-change undo. No one-off.

## The units

Each one concern, about 1,200 added lines or fewer. `Depends on` names the units whose code it builds on and every unit
whose files overlap its own. Scenario ids are taken past those other plans hold (linux-install I88-I96, D24, F22-F27;
storage-view I107-I110).

| Unit | What | Depends on | Reviewers | Scenario |
|---|---|---|---|---|
| DH1 | An update waits only for a person, and a person at most a day | - | Integration, security | I97 |
| DH4 | Phone alerts: every kind and sentence, the settings set at this PC | DH1 | Integration, Data, security | I98 |
| DH8 | A count of refusals kept | DH4 | Integration, security | I102 |
| DV1 | An invite starts a person's ways in afresh | - | Data, security | D27 |
| DV2 | Ceremonies counted by purpose and person | DV1 | Data, security | D28 |
| DH2 | Sign-in holds under a flood | DV2, DH4 | Data, security | D25 |
| DH3 | Requests to join expire and are counted | DH2 | Data, Integration, security | D26 |
| DC1 | History's lines keep each maker apart | - | Data, security | D29 |
| DC2 | Undo one person's changes since a time | DC1, DH4 | Data, Integration, security | D30 |
| DC3 | A day of changes far above normal alerts | DC2 | Data, security | D31 |
| DH5a | Close the public address: the service, the door, the sessions, the CLI | DH3, DH8, DC2 | Integration, Data, security | I99 |
| DH5b | The switch on Admin | DH5a | Integration, security | I113 |
| DV6 | Ending a person's other sessions is confirmed; session lifetimes by role | DH5a | Integration, Data, security | I106 |
| DV3 | A new passkey is confirmed and announced | DV6 | Data, Integration, security | I103 |
| DV5 | A share link's limits, its end, and an announcement | DV3 | Integration, Data, security | I105 |
| DH6a | Requests in flight capped per door | DH1 | Integration, security | I100 |
| DH6b | Photo copies and decodes bounded per door | DH6a | Files, Views/AI, Media, security | I111 |
| DH7 | A failure tells a remote person nothing of the house | DH6b | Integration, security | I101 |
| DN4 | The local address binds this PC only | DH7 | Integration, security | none |
| DH9 | Suggest runs and bulk edits held per person | DH7 | Views/AI, Integration, security | V84 |
| DV4 | Bytes served counted per person, alert only | DH9, DN4, DH4 | Integration, Views/AI, security | I104 |
| DH10 | The browser rules on every answer | DV4, DV3 | Integration, security | I114 |
| DN1 | A guest's upload taken in off the request thread, guests per link bounded | DH6a | Integration, Files, security | I112 |
| DN2 | Reserved file names complete | - | Files | none |
| DN3 | ffmpeg reads only files | - | Media, security | none |
| DN5 | A title and a tag have a size | - | Files, security | none |
| DV7 | A viewer's photo panel withholds by the row | - | Views/AI, security | V85 |
| DH11 | The public address watched: a regular look at the install's public address; not answering alerts | DH4 | Integration, security | I115 |

Decision for DV1, DV2, DV3, DV4, DV5, DV6, DV7, DC1, DC2, DC3: owner, 2026-12-30: "Can we do a deep dive on those and model ways things may attempt to work around and look for holes?", and the same day's answers on passkeys, links, views and undo (each brief quotes them).
Decision for DH11: owner, 2026-12-30: "Yes, add it (Recommended)" (a fifth alert kind, "The public address is not answering.", from a regular check of the public address).

DH11's mechanism: `jobs/resource_watch.py` looks at the public address through `services/https_json.py`;
`services/resource_health.py`'s rule calls `alerts.tell` after three looks unanswered. Why the address can go dark (the
node that serves it stops at a Windows session change) is the deployment's to fix, not the product's.
Decided the same day, no unit: who may take the hidden tag off a photo ("Contributors too"); a link's passcode lock
across addresses stays ("Keep it (Recommended)").

The files that stack them: `services/accounts.py` (DV1, DV2, DH2, DH3, DH5a, DV6, DV3, DV5), `web/auth.py` (DH1, DH4,
DH8, DH5a, DV3, DH10), `web/app.py` (DH1, DH6a, DH7, DN4, DV4, DH10), `tagpup_cli.py` (DH4, DC2, DH5a),
`services/journal.py` (DC1, DC2, DC3), `services/photos.py` and `web/responses.py` (DH6b, DH7, DV4).

Another plan (linux-install, on hold) later touches `web/auth.py`, `web/security.py`, `services/accounts.py`,
`store/accounts.py`, `web/accounts_routes.py`, `services/photos.py` and `web/tagpup_routes.py`; it rebases on these
merges. Its key-file sealing (L8) takes the sign-in providers file and also the alert settings file; its L2 owns a
rename that never lands on a file.

## Stages (2026-12-31)

Merged before the stages: DV1, DH1, DN3, DV2, DC1, DN2, DN5, DV7. The rest run as stages side by side, each ending with
one run of the tests its owners picked. An order is kept only for a real dependency, a function one unit adds that
another calls or the same function (main session, 2026-12-31); units in one file but different functions run side by
side and are resolved at the merge. For the units not yet merged this replaces the `Depends on` column and the
paragraph on the files that stack them.

| Stage | Wave | Units (order inside the stage) | Starts when |
|---|---|---|---|
| H0, the two in review | 0 | DH6a (its second quick review); DH4 (its fixes, quick review) | now |
| H1 remote answers, Suggest held, copies bounded | 0 | DH7; DH9; DH6b after DH7 (`photos.page_copy`) | now |
| H2 refusals counted, the local bind, browser rules | 0 | DH8; DN4; DH10 after DH8 (`auth.Dressed`) | now |
| H3 undo by person, other sessions confirmed | 0 | DC2; DV6 | now |
| H4 sign-in, joining and changes under a flood | 1 | DH2; DH3; DC3 | DH4 merged (`alerts.tell`) |
| H5 close the public address, watch it | 1 | DH5a; DH5b and DH11 after DH5a (its route, `public_door.closed`) | DH4 merged |
| H6 what a person or a guest takes, counted and bounded | 1 | DV4; DN1 | DH4 and DH6a merged |
| H7 a person's passkeys and links | 1 | DV3; DV5 after DV3 (the sign-out answer) | DH4 merged |
| H8 the wave's four follow-ups | 2 | DN6; DV8; DH6c; DV5b, side by side | H1-H7 merged |
| Feature end | last | the whole suite on the trunk's tip, then the release | every stage closed |

### H8, the wave's follow-ups (owner, 2026-12-31: "Build them first", before the release)

| Unit | What | Reviewers | Scenario |
|---|---|---|---|
| DN6 | Close and Finish keep every file a guest was told was sent | Integration, Files | I41 (lifted) |
| DV8 | Usage says what the server sent, each day | Integration, Data | I104 (lifted) |
| DH6c | A public link's pictures take the decode turns | Integration, security | I111 (lifted) |
| DV5b | A person other than the admin holds at most 10 live links | security | I105 (lifted) |

Decision for DN6: owner, 2026-12-31: "Finish waits (Recommended)" (offered as: Finish takes in every file the guest was told "Sent." before it closes the link); then, told that Finish lets go of every file not kept, "Tell, then Finish again (Recommended)".
Decision for DV8: owner, 2026-12-31: "Yes, add it" (offered as: a total sent a day, photos and bytes, at the top of Usage); then "30 days, kept (Recommended)" and, for where, "The usage file (Recommended)".
Decision for DH6c: owner, 2026-12-31: "Finding + fix (Recommended)".
Decision for DV5b: owner, 2026-12-31: "Cap: 10 live links (Recommended)" (offered as: a person other than the admin may have at most 10 live links; an 11th is refused until one ends or is revoked).

- DN6: a whole upload (its guest answered "Sent.") is no longer removed by its link's Close: Close still stops every
  upload at once (DECISIONS 2026-12-18, the one stop), removes the ones being sent, and leaves the whole ones to the fetch
  job's take-in, which admits a file by its whole mark alone (a note is marked whole only inside a gather write that
  finds its link still open). Finish, while the gathering holds a whole upload not yet taken in, closes the guest link
  in that same write (a guest sending every few seconds cannot hold it off), is refused with one sentence giving the
  count, and asks the take-in; the next Finish ends it once those files are in the review. Cancel and Make a new link
  remove them as today.
- DV8: the remote doors' counted answers also add to one total a UTC day: the photos sent whole, the views and the
  bytes, people and links together, never the admin or this PC (DV4's rule). Each answer counts once, a clip once when
  its range starts at 0 (later parts add bytes only), a ZIP adds its bytes. Kept in the usage file (version 2, table
  `sent_days`, one writer), with recording off too; clearing a person's usage leaves it; Usage shows today and the last
  30 days at its top; days past 90 are deleted.
- DH6c: a public link's picture made from its photo (share_links' `_made`, photos.public_copy) takes the same decode
  turn as a page's copy at a remote door (photos.decoding), keyed by its link alone where a page's is keyed by its
  person; links together take at most one turn fewer than the door has, so signed-in family always keep one; a picture
  kept from a view before takes none; a ZIP asks again while the door is busy, within a bound, and drops no picture;
  this PC's preview none.
- DV5b: link_tokens.may_give, the one rule of a link's limits, also asks how many live links the maker already gives,
  counted in the write that adds one, so two at once never make an eleventh; `limits()` tells the page the number. A
  link revoked, expired or whose collection is deleted frees its place at once; a link paused while its maker is away
  counts; changing a link is not capped; drop links are not counted. The admin and this PC are not capped. Closes #6547.

## As built (2026-12-31)

| Stage | Units: merge | Wall | Stage end (picked tests) |
|---|---|---|---|
| before the stages | DV1 969e38552, DH1 9328a7f2a, DN3 67b4fcf22, DV2 e191d801d, DC1 b6bd5214f, DN2 9cc3cbade, DN5 aa6ada1a9, DV7 ff8e392a8 | - | - |
| H0 (hand-run) | DH6a 9e68f8834, DH4 36c3fb6d2 | - | - |
| H1 | DH7 1ad28a9a7, DH9 ee63eec47; DH6b NEEDS_CONTEXT, run again as H1b: 52b0e195f | 49.5m; H1b 35.3m | 4.5m; 1.2m |
| H2 | DH8 32bcd2542, DN4 cae8dd39e, DH10 d1658ea7c | 65.2m | 1.6m |
| H3 | DC2 4cc8a9f74, DV6 620d3072a; DC2b (#6395) 1eb25ddea as H3b | 53.4m; H3b 77.5m | 2.7m; 2.5m |
| H4 | DH2 5a78e4ab5, DH3 265909f26, DC3 21700cbcf | 85.2m | 5.7m |
| H5 | DH5a 032c2277c, DH5b 047635caa, DH11 67695861b | 74.8m | 1.5m |
| H6 | DV4 682053d86, DN1 2913bb4d1 | 86.6m | 5.5m |
| H7 | DV3 d2db1c228, DV5 855e37beb (a first run blocked at DV3's quick review) | 121.2m | 4.2m |
| H8 | DV5b 713f139d8, DH6c 3a4a3f93d, DV8 405206681 (fix round 58f9849a6), DN6 fca3b8566 (fix round af2d9f0fb) | 50.1m | 5.2m, red once: d2588ae97, 44c222cee |

Wave 0 (H1-H3) ran 01:16-02:21, wave 1 (H4-H7, H1b, H3b) 07:34-09:35, H8 11:39-12:29, all on 2026-12-31. A unit's
steps across the stages: build 5-31 min, reviews 1.6-7.6, fix 2.8-38, quick review 1-20, merge 0.5-3.3; reviews found
43 `data`/`wrong` rows. The whole suite ran alone on 8ad1d65bc (after fix-6400): 773 files, 10205 tests, 0 failed;
release run 53035140210 (success) and the install are of that commit.

Three units' fix rounds were committed on a detached head in their worktrees, so the workflow merged their builds only:
DN6's (27ad76e72, #6574-#6578) and DV8's (f4dd01af1..22a4b6115, #6569-#6573, two `wrong`) were merged by the closing
run as 58f9849a6 and af2d9f0fb, after the release (their picked tests and the whole node suite green on af2d9f0fb).
DV4's (d8a1882c9: 16 rows, 8 `wrong`: an original sent for a `size` counted a view, a look counted twice in Usage, one
photo id of two libraries counted once, an alert not queued lost for the day) was not on the trunk and conflicted with
DV8 in 11 files: it is landed again as branch dv4-reland (255b2abb6..537889613). DV8 built a ZIP's bytes in the day's
total only; dv4-reland builds a ZIP's photos reaching the alert, each taken whole as its answer begins (baab92c48). Its
review fix round (B-17..B-28 of its branch file): a copy is a download at 2,560 px or 80% of the photo's long side
(80acc2498), the admin's session capped at the public door counted (5e85b6f1f), a link counts the photo it sent
(51c30cd03), one answer tells its alert once with all it held and a re-ask waits a minute (f1ee1fd31), who passed a
mark an accounts event (9c14fb5f1), a second, louder mark at 5,000 (1527c772c), a link's picture asked by the same
full-size rule (e0068a609) and the events list naming a link's mark by its link and maker (69d2a08a5). Then the suite
and a release.

## How it fails, across the units

- Two processes at once (an update's hand-over): each counts alone in memory; both read the same account events and
  the same switch file; counts that must agree across processes are read from the account events.
- A crash half way: the switch file is written first, then the one accounts write; a start that finds the address
  closed runs that write again. A lock's event is the record a restart reads back.
- A read that fails: an unreadable switch file means closed; an unreachable ntfy server delays no request.
- What the owner sees: one sentence for every refused sign-in and request to join (no sentence tells a stranger which
  rule held); the phone's sentences name no person, address, host, library or path.

## How it is proven

Every unit carries a scenario, named for what the person lives through, that fails on the old code and passes on the
new. The briefs name each one.
