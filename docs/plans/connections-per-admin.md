# Connections per admin: each admin sees, gathers through, signs in again and removes only the accounts they set up, from a gear on the gathering page

Status: proposal (2026-12-19), from DECISIONS 2026-12-19 "A CONNECTED ACCOUNT IS ITS ADMIN'S OWN, SET UP FROM A GEAR ON
THE GATHERING PAGE"; C1 fixes #5402 (`data`). Nothing built. The owner decides the units and answers the questions at the end.
Live count (read-only through `db.readonly_uri`, 2026-12-19): the home's gather file holds 4 connections, every one
`owner_person_id` 1 (Google 1 connected; Microsoft 2 connected, 1 removed), none made for another person; the accounts
file holds 4 people, 1 admin (id 1, not turned off), so this PC acts as person 1 (`accounts.this_pcs_owner`) and every
live row's owner is the acting admin: nothing changes for them, no stamp, no migration. 6 gatherings, all `created_by`
1; their sources by connection: Google Picker on connection 2 (4), OneDrive on connection 1 (7); 0 sources whose
connection's owner is not the gathering's maker; 10 contributors carry a connection.
Domains: Integration (the service, its routes, the gather routes and fetch), Views (the gathering page's cards and the
gear); integration reviews the seams.

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
|---|---|---|---|
| Is this connection the asker's (the owner rule) | `services/connected_accounts.connection(data_folder, asker, account_id, service)` and `listed(data_folder, asker)`; the SQL predicate `owner_person_id = ?` in `store/connected_accounts.one` / `listed` | Integration | existing, changed (#5402) |
| Who asks | `web/auth.acting()` through each blueprint's `_asker()` (connected_routes, gather_routes) | Integration | existing |
| A connection signed in again, removed, its folder chosen | `connected_accounts.begin(account_id=)`, `remove`, `choose_folder`: each asks `connection()`'s rule, never a read by id alone | Integration | existing, changed |
| A token to read with | `connected_accounts.access_token` / `asked`, by id, reached only after a request's `connection()` | Integration | existing, unchanged |
| Whose a gathering's source's connection is (yours, another admin's, removed) | `services/gatherings.one`, one read of `connected_accounts` in the gather read it already makes (replaces its `listed()` for `past`) | Integration | new reply field `connection` |
| The admin's accounts: add, sign in again, remove | `web/tagpup/gathering-accounts.js`, a dialog from a gear in the gathering's head (moved from `web/workbench/connected.js`) | Views, Integration | moved |

Decision for C1: owner, 2026-12-20, approved C1 ("C1 per-admin rule"), with Q1 answered "Revoke automatically".

Decision for C2: owner, 2026-12-20, approved C2 ("C2 accounts gear"), with Q2 answered "Select step only".

Decision for C2a: owner, 2026-12-20, C2 built at 1,428 added lines and refused by the merge budget: "Cut into two merges"
-- "(a) the gear beside the Settings list, (b) the Settings list removed; ~700 lines each, each re-reviewed".

Decision for C2b: owner, 2026-12-20, the same answer: "Cut into two merges" -- "(a) the gear beside the Settings list,
(b) the Settings list removed; ~700 lines each, each re-reviewed".

Steady-state writer: a connection made afterwards is written by `finish` with `owner_person_id` the ceremony's admin, as
today; `owner_person_id` has no other writer (no UPDATE names it), so a check then a write never races a change of owner.
One-offs: none. The live rows already name the acting admin.

## The sweep: every reader and writer of a connection, and the rule each must ask

At this PC every request acts as the home's first admin not turned off (`auth.acting` -> `accounts.this_pcs_owner`); at the
private remote door, as the admin signed in. So "the owner" is the acting admin's person id in both; a second admin reaches
their own accounts only at the private door (Q3). The callback already refuses a ceremony of another admin (`finish`:
`ceremony["owner"] != asker`; `test_a_callback_finished_by_another_admins_session_stores_nothing`).

| Caller (file: function) | Reads the connection by | Today | After C1 |
|---|---|---|---|
| connected_routes `listed` -> `connected_accounts.listed` | all rows | every admin's | `listed(data, asker)` |
| connected_routes `sign_in_again` -> `begin(account_id=)` | `store.one(id)` | any admin's | the owner rule; NO_SUCH |
| connected_routes `remove` -> `remove` | `store.token_of(id)` | any admin's, revoked at Google | the owner rule; NO_SUCH, nothing revoked |
| gather_routes `gather_onedrive_folders` -> `onedrive.folders` -> `connection()` | `listed()` | any admin's | `connection(asker)` |
| gather_routes `gather_onedrive_choose` -> `onedrive.choose` -> `choose_folder` | `store.one(id)` | any admin's | the owner rule |
| gather_routes `gather_source_add` -> `gatherings.add_source` -> `_connection` | `connection()` | any admin's | asker passed through |
| gather_routes `gather_google_session` -> `picker_session` -> `_connection`, `_of_the_connection` (`listed()` for status) | `connection()`, `listed()` | any admin's | asker passed through |
| gather_routes `gather_fetch_again` -> `gatherings.added_source` | `_connection` for OneDrive only; **none for google_picker** | any admin's; Google not asked at all | `connection(asker)` for every source naming a connection, before `FETCHER.ask` |
| `gatherings.one` (`scans` for `past`) | `listed()` | all rows (reads folders only) | one read in its gather read; adds `connection` |
| `jobs/gather_fetch` -> `services/gather_fetch` `_token`, `_asked`; `gatherings.end_session`; `onedrive._Asker` | `access_token(id)`, `asked` | by id | unchanged: begun only by a press C1 checks |
| web/workbench/connected.js (Settings' list), web/tagpup/gathering-google.js, gathering-onedrive.js, gathering-sources.js (`connectedOf`, `goneSources`, `accountSaid`: "account_name (for_name)") | GET /api/connected | every admin's | the asker's alone; C2 reads `connection` for a source not listed |

No MCP tool, CLI command or doctor check reads a connection (grep, 2026-12-19). The redirect URIs registered at Google and
Microsoft are `<door>/api/connected/<service>/callback` (connected_routes `CALLBACK`, `_base`): the page that began a
sign-in travels in the ceremony's `next`, and a OneDrive card already begins one from the gathering page, so moving the
page changes nothing at the providers: no one-way change there.

## Units (each leaving the trunk whole)

| Unit | What | Domain | Lines (est.) | After |
|---|---|---|---|---|
| C1 | The owner rule in the service and every caller above; `gatherings.one`'s `connection` field; SPEC `/api/connected`, `/api/gather/one`; scenario test I58 | Integration | ~450 | - |
| C2 | The gear and its Accounts dialog on the gathering page; the cards read `connection`; Settings' list removed; browser test | Views, Integration | ~800 added, ~350 removed | C1 |
| C2a | C2's first merge (owner, 2026-12-20): the gear and Your accounts on the Select step, the cards read `connection`, the server's sentences point at the gear, the browser test (I59); Settings' list stays beside it, both reading `/api/connected` | Views, Integration | under 1,200 added | C1 |
| C2b | C2's second merge: Settings' list removed (Settings keeps the services' clients, a line pointing at the gear, the no-ceremony callback's sentence), its tests moved to the dialog, SPEC's Settings text, the Apple plan's rows | Integration, Views | small added, ~300 removed | C2a |

C2 was built whole on `claude/connections-c2-gear` (reviewed, every `wrong` fixed) and is merged as C2a then C2b, cut
from that branch's code, not built again.

**C1, the owner rule.** `store/connected_accounts.one(cursor, account_id, owner)` and `listed(cursor, owner)` carry the
predicate; `connection()` and `listed()` take the asker (None asks nothing: `[]`, NotFound), and `begin`, `remove` and
`choose_folder` read through the same `store.one(..., owner)`. `gatherings.add_source`, `picker_session`,
`added_source` (every source naming a connection, Google's too) and `onedrive.folders` / `choose` take the asker from
their route. Another admin's connection answers exactly as one not there (NO_SUCH, NOT_CONNECTED), never "not yours".
`gatherings.one` adds each source's `connection`: `"yours"`, `"another"` (another admin's, no account name sent),
`"removed"`. Test `tests/test_a_connection_is_its_admins_own.py` (I58, Integration, in owners.py), two admins made
through `accounts.set_admin`, each signed in at the private door (as `test_connecting_accounts` does): admin B lists
none of A's; sign-in-again, remove, folders, choose, sources/add, google/session and fetch of A's id each answer as not
there, Google never asked to revoke, `FETCHER.ask` never called; A's gathering naming A's connection, opened by B,
shows its result with `connection: "another"` and no account name; A at this PC still lists and fetches through it.
Run first on the old code: it fails on every route.
How it fails. *Two admins at once*: the rule is asked inside each read; `owner_person_id` never changes, so nothing to
serialize beyond what is (ceremonies by state, the per-connection refresh lock). *Removed while a fetch runs*: as today,
`access_token` raises NotFound and the source stops NO_CONNECTION. *Its admin lowered or turned off* (Q1, owner 2026-12-20: revoke automatically): after the
accounts write that lowers or turns them off commits (`accounts.set_admin` lowering, `accounts.disable`), each of their
connections is removed through the one `connected_accounts.remove` path (revoked at the provider best-effort, the seal
dropped whatever the provider answers, the event saying which revokes failed); a run already queued stops
NO_CONNECTION; raised again, they connect again. One call from the accounts service, after its transaction (never a
network call inside it); the test lowers B and asserts B's rows removed, Google asked to revoke once, A's untouched. *A read that fails*: the gather file unreadable is Unavailable, as today, never
an empty list taken as "none". *What the owner sees*: nothing changes for the live home (1 admin owns all 4 rows).

**C2, the gear.** A gear on the gathering's Select step, beside the source cards (Q2, owner 2026-12-20), opens "Your accounts": per service, the admin's connections
(name, whose, status, last used) with Sign in again and Remove, and Add account (several per service; Apple joins when
the Apple ID plan's A1 is built here, not in Settings). The sign-in's `next` is the gathering's own address, so the
callback lands back on it and `common/connected-back.js` says its sentence in the dialog. Google's "Connect another
Google account" opens the gear instead of Settings in a new window; the OneDrive card's Connect and Sign in again stay
on the card. A source whose `connection` is `"another"` is a card with its result, "Connected by another admin", no
verb; `"removed"` keeps "no longer connected". Settings loses its Connected accounts list (web/workbench/connected.js's
rows go to the dialog); what stays there is Q4's, plus one line pointing at the gear and the no-ceremony callback's
sentence (`SETTINGS_PAGE` unchanged). Tests: `scenario-connecting-accounts.test.mjs` moves to the dialog;
`tests/test_the_admin_s_accounts_in_a_browser.py` opens a gathering at 1440x900 and 390x844, the gear, the dialog with a
Google and a OneDrive account, and B's view of A's source card (DECISIONS 2026-12-19, #5383).
How it fails. *Rapid clicks*: one request at a time, as connected.js does now (`oneWrite`). *The tab closed mid sign-in*:
the ceremony runs out (CEREMONY_SECONDS), nothing stored. *Switching library*: the dialog's replies of the old page are
dropped (another library is another page). *Removed in another tab*: the page re-reads on focus, as the Select step does.
*Update while open*: api.js waits out the 503.

## Questions only the owner can answer (each with a recommendation)

1. **An admin lowered or turned off: their connections.** Kept, unused and untouchable by anyone, theirs again if raised;
   their sources on gatherings show their result, "Connected by another admin". Or revoked and removed at the lowering
   (automatic, one-way at Google). *Recommend kept*: lowering is undone from Users; nothing reads them meanwhile.
   **Owner, 2026-12-20: revoke automatically** (C1, above).
2. **Where the gear is.** On every gathering's head, the Name step's too (there is no gathering list on the desktop page),
   or only on the Select step beside the cards. *Recommend the head*, every gathering and the Name step.
   **Owner, 2026-12-20: the Select step only.**
3. **This PC acts as the first admin.** At this PC the gear shows that admin's accounts; a second admin sees and manages
   theirs only at the private address. *Recommend accept* (live: 1 admin); the gear says whose accounts they are.
4. **The services' clients** (Microsoft's client set in Settings' Connected accounts, Google's in Users' Sign-in settings)
   are this PC's, not an admin's. *Recommend they stay in Settings* under "Services' clients", this PC's door only, and the
   gear says "Set the Microsoft client in Settings first" when it is not set. **Owner, 2026-12-20: stay in Settings.**
5. **Admin B opening admin A's gathering.** B sees A's source's result with "Connected by another admin", no account name,
   no verb, and may add their own account to it. *Recommend so*; gatherings themselves stay every admin's (not decided
   otherwise).
6. **Order beside the Apple ID plan.** *Recommend* C1 before A1 (the security fix first) and C2 before A1's page part, so
   Apple's card is built once, in the gear; apple-id-source.md's rows naming `web/workbench/connected.js` change with C2.
