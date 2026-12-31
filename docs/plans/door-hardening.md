# Door hardening: the remote doors hold under an automated flood, a session in the wrong hands does little, and a person hears of it on their phone

Status: planned 2026-12-30 (owner's decisions; Integration, Data, Views/AI and security swept; the written plan reviewed
by Integration, Data and security; three security reads). Nothing built.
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
| Feature end | last | the whole suite on the trunk's tip, then the release | every stage closed |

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
