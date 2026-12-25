# Admin redesign: the admin sees on one page whether anything is wrong, and reaches every admin job from it in one of four pages with tabs

Status: built 2026-12-25, AR1-AR14 and AR6b merged (what differs: "As built", at the end); reviewed as written by the
Integration, Data and Views owners and the security reviewer (their changes are in the text).

The look: [admin-mockups/admin.html](admin-mockups/admin.html), the approved second mockup (fictional names and
numbers). Where this plan and the mockup differ, "What the mockup shows that is not built" below says so; nothing else
differs.

Live count (2026-12-24, read-only, this PC): 8 library files (all at schema 41); fewer than ten people in the
accounts file, with more than one admin; under 100 account events; the largest library's journal 11,926 changes; 6 admin entries at the
rail's foot today (Status, Usage, History, Users, Links, Settings), each a page of its own way.
Domains: Integration and apps (Status, servers, routes, the rail's addresses), Data and journal (accounts, settings, the
journal's list), Views, search and AI (what people looked at, the card's turn); integration reviews the seams, the
security reviewer every unit that touches a door, a route or an account.

Decision for AR1, AR2, AR3, AR4: DECISIONS 2026-12-24 ("four pages by job", tabs across the top; "Status is built first").
Decision for AR5, AR6, AR6b: DECISIONS 2026-12-24 (one Admin entry, its overview of cards, Needs attention once, on it).
Decision for AR7, AR8, AR9: DECISIONS 2026-12-24 (End one session, Remove one passkey; a person's page of its own;
sign-in events at the foot of Sign-in and doors).
Decision for AR10, AR11: DECISIONS 2026-12-24 (Activity keeps the library's changes, and what people looked at).
Decision for AR12, AR13: DECISIONS 2026-12-24 (Settings by scope; values decided outside the pages shown locked).
Decision for AR14: DECISIONS 2026-12-24 (My account lists your own signed-in devices: "sure").
The door on a sign-in event (AR7, AR9), the last hand-over's time (AR2, AR3) and the logs' error counts (AR4): DECISIONS
2026-12-24 ("the yes's and maybes lets do it").

## Where each page lives

- **Status stays the page it is, `/activity/`**, under no library and gated whole to an admin, given the trail "Admin /
  Status" and five tabs in its hash: `#now`, `#jobs`, `#libraries`, `#resources`, `#logs`. Bookmarks go on working.
- **The overview and the other three are views of the workbench**, under one hash name: `#admin` · `#admin/people`,
  `#admin/people/signin`, `#admin/people/sharing`, `#admin/people/person?id=<account id>` ·
  `#admin/activity/changes[?by=..&what=..]`, `#admin/activity/looked` · `#admin/settings/library`, `/home`, `/pc`.
  (`home` is the tab "Everyone", `pc` "This PC and this browser". A person is named by account id, never by login.) An
  unknown page or tab shows the overview, or the page's first tab, and the address is replaced. The workbench with no
  hash opens `#admin` for an admin (it opened Settings), History for a contributor.
- **A view is known by its address's first part**, before `/` or `?`, in both places that ask: `views.js` (`askedView`,
  `mayUse`) and `rail.js` (`viewShown`). A tab or query change shows the page's module again, as a filter of History's
  does today, so `leaving` is asked for a tab through the one way out there is, with no second hook.
- A tab replaces the address (no history step a tab); a card, a person's page and Status are real steps, so Back
  returns.
- **The rail's foot has one entry for an admin, Admin**, with the count of Needs attention. A contributor's foot has
  History (their own changes, as today) and no Admin; a viewer's has neither.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| The trail and the row of tabs (roles, arrow keys, wrapping at phone width) | `web/common/page-tabs.js` + `.css` | Integration (the page shell) | new (AR1); Status and the workbench both use it |
| What the home is now: doors and who may come in, sessions per door, versions, hand-over, migrations, each library's row, the values fixed outside the pages | `tagpup/services/home_status.py` | Integration | new (AR2); it asks each fact's owner and decides none |
| Which doors listen, under which names | `launcher.running()` records and `security.remote_hosts/private_hosts/public_host` | Integration | existing |
| What needs attention, and how many | `services/activity.needs_you` | Integration | existing, extended (AR5); the overview and the rail's count are its two readers |
| How a resource and its ceiling are said | the server's reply, `services/resources` | Integration | moved from the page's TITLES and MARKED (AR4) |
| An admin address: page, tab, query; and where the old ones went | `web/common/rail.js` (`adminAddress`, `adminPlace`), the old-hash table in `web/workbench/views.js` | Integration | new (AR6) |
| Who may open a view | the rail entry's `needs`, as today; the server's `auth.NEEDS` decides | Integration | existing |
| End one session; list a person's sessions | `services/accounts.sessions_of`, `end_session` over `store/accounts` | Data | new (AR7) |
| A person's own sessions, and ending one of them | `services/accounts.your_sessions`, `end_your_session`: the person is the asking session's; the read and the DELETE are AR7's | Data | new callers (AR14) |
| A browser's own text said as a device ("Chrome on Windows") | `web/common/devices.js` | Integration | new (AR8); My account reads it too (AR14) |
| The door an account event came through | `events.door` in the accounts file, written by `services/accounts._event` alone | Data | new column (AR7) |
| How long the last hand-over took | `last_hand_over.json` beside `current.txt` in the installed folder, written by `launcher.hand_over`, read by `home_status` | Integration | new (AR2) |
| How many errors a log holds | `tagpup/logs.py` `error_counts()`, counted from the files when the Logs tab asks | Integration | new (AR4) |
| A request to a library other than the page's | `api.inLibrary(name)` in `web/common/api.js` (same header, wait and refusals) | Integration | new (AR11) |
| Remove one passkey, whoever asks | `services/accounts.remove_passkey` | Data | existing, asked by an admin too (AR7) |
| "This would leave no way in" | `services/accounts.signs_in_without` (LAST_WAY_IN) | Data | existing |
| A change's line, across libraries | `services/journal.lines` a library; merged in `services/activity.changes` | Data | existing + new merge (AR10) |
| What people looked at, across libraries | `services/usage.looked` | Views | new reader of the one usage file (AR10) |
| Whether a setting is set or at its default, and back to default | `services/settings.described`: each row says `at_default`; the write is the one `change` | Data | one new field (AR12), existing write |

## What is removed, and when

| Removed | In |
|---|---|
| Status's one long page: the timeline and its fold, Needs you (moved to the overview), the page's copies of resource words | AR1 (timeline), AR4 (words), AR6 (Needs you) |
| Five of the six admin entries on the rail; the addresses `#settings`, `#users`, `#links`, `#usage` (kept only as a table that sends an old bookmark on) | AR6 |
| The Users view as one list with everything in every row; the Links view | AR8, AR9 |
| Usage as a view of its own; its Recording tab | AR11, AR13 |
| Settings as one list; the two raw text boxes for library folders and ignored folders (they went round the checks of Change folders... and Manage folders...); "Elsewhere" and "About" | AR12, AR13 |

`#history` stays: it is the contributor's (and the public door's admin's) view of their own changes. For an admin it
opens `#admin/activity/changes`, its query kept. No route is removed but those the last reader leaves, named by the
unit.

## How each merge leaves the trunk usable

AR1 re-lays Status with what it already knows, behind the same rail entry. AR2, AR5, AR7 and AR10 are servers with no
page. AR3 and AR4 fill Status's tabs. **AR6 is the switch**: the Admin entry, the overview, and the three pages with
their tabs, each tab holding the view that exists today (People: Users; Sharing: Links; Changes: History; Looked at:
Usage; Settings: Settings), so nothing is out of reach from its merge on. AR6 also makes each page's own module, state
slot and stylesheet, so that AR8, AR11 and AR12 touch different files and may go at the same time (they meet only in
the specs and `tests/owners.py`, where a merge keeps both). An install after any merge is whole.

## What happens when

- **An admin ends a session, their own included.** Sign out on a row ends that session at its next request. The server
  marks the asker's own session; its button says "Sign out here", and the page goes to sign-in after it. No
  confirmation: it only takes access away and a sign-in gives it back. Two presses, or two admins: the second reply
  says `changed: 0`, the page says "Already signed out" and draws the list the server now has. A session is named by
  its row (the table's own rowid: its key is the token's hash), the moment it was made and its person, all three
  matched in the one DELETE, whose count is `changed`: a row number reused later matches nothing. No migration. The
  token or its hash never leaves the server.
- **A person signs out one of their own devices, on My account** (AR14). Whose sessions is read from the session the
  request's cookie is, never from the request: a person named in the address or the body is not read, and another's row
  matches nothing in the DELETE, which holds the person (`changed: 0`). For everyone who has an account, whatever their
  role, at both doors that ask for sign-in; this PC's own door has no account page. At the public door it is the same
  page and the same list, every device at either door, for an admin capped there too: Sign out everywhere else already
  ends all of them there, and ending one only takes access away. So it asks no password and no confirmation. The list
  never holds a network address, at either door (a stolen public session would read where the others are): the admin's
  page of a person has it. **The device in use** is first, says "This device" and has no button of its own: Sign out
  below the list is its way, as today, and clears the cookie. Should a request end it all the same, from a second tab
  with an old list, it is ended as any other, and the next request goes to sign-in. A device already gone says "Already
  signed out" and the list is drawn from the answer. The list unread says so in its card; name, password, Sign out and
  Sign out everywhere else go on working.
- **An admin removes a passkey, their own or another's.** Refused when it would leave the person no way in, by the rule
  the person's own page has (LAST_WAY_IN); the sentence says what to do instead: New invite link, or Turn off. Removing
  the admin's own public-door passkey is allowed and says that the public door will not let them in until they add one.
  This PC always lets its owner in. Removing a passkey ends no session, and the page says so beside the list: "Devices
  already signed in stay signed in; sign them out below."
- **Two admins on one person's page.** Every write names what it changes and answers with the person as they now are;
  the page redraws from the answer. A person turned off meanwhile is shown so. No lock, no poll.
- **Old links and bookmarks.** `/activity/` opens Now. Status's own old hashes go to the tab that holds the thing now
  (`#needs`, `#server` to Now; `#sync`, `#snapshots` to Libraries; `#timeline` to Jobs). `#users`, `#links`, `#usage`,
  `#settings`, `#history?...` open their new place, the address replaced, for an admin; for anyone else they say what
  they say today. Google's and Microsoft's way back after connecting (`/workbench/#settings`, `#users`) is changed in
  the servers' words and held by the table for a sign-in started before the update.
- **A contributor, a viewer or the public door's admin opens an Admin address.** `#admin...` says the view is not open
  to their role; the rail has no entry. `/activity/` answers the refusal page. Every route behind it answers 403
  (NOT_YOUR_ROLE) to a lesser role, the public door's admin among them; those under `/api/activity/` are not registered
  at the public door at all (404). Signed out: sign-in, then back. The new routes each get their `auth.NEEDS` ADMIN
  row, and a `LIBRARY_FREE` one where asked by `api.site`: a route without a row is refused at the remote door. A test
  asks every new route as each role at each door.
- **Switching library with a tab open.** The address keeps its hash. Settings' This library reads the new library,
  after asking about unsaved changes. Changes and Looked at list every library with a Library filter, and are not
  changed by the pill. People, Sharing and Settings' other tabs are the home's: the pill changes nothing in them.
  Status has no pill.
- **A source that does not answer.** Each pane reads its own source while its tab is shown, says its own failure in its
  own head ("Not read since 14:06: ...", Try again), and keeps its last answer marked old. A library that cannot be
  read is a row saying so, never a missing row; a share that does not answer is judged by `files/shares.py`'s bounded
  look. The accounts file unread is "could not be read", never "no sessions" or "no one". The overview's cards and
  Needs attention are separate parts of one reply, each with its own error: the rail's count is then shown stale, never
  zero.
- **An update installed while Admin is open.** The page's requests wait out the hand-over as every page's do and the
  banner offers a reload; an open tab, a filter and unsaved settings stay. Status's requests go by `api.site` under
  `/api/activity/`, which the drain does not count, so an open Status never holds an update back; Now shows the
  hand-over.
- **Phone width.** Under 900 px the rail stays the narrow column of icons it is today, Admin in it, always. Tabs wrap
  onto a second line; tables become one block a row; the page never scrolls sideways at 390 px. The phone's own page
  gets no Admin tab: My account's Status card becomes an Admin card that opens the overview.

## What the mockup shows that is not built, for want of a source

The Faces server's door (there is no such server now); "newer in the code folder" (replaced by the version installed
and not yet running) and the nightly tests, both refused by the owner (2026-12-24: only "the yes's and maybes" of what could be
recorded); how many lines a log holds;
the Smart Rename preview; a device's friendly name where the browser's own text cannot be shortened to one. "Albums
hidden" is this browser's, not everyone's, so it is shown under This browser. The phone strip that hides the rail is
not taken: the trunk's narrow column keeps Admin in reach. **Sharing lists only what someone other than its maker can
reach** (a collection with members, a public link, a drop link, a published album): a collection is private, even from
the admin (docs/plans/collections.md), and stays so. My account's link
to the same page at this PC is not in this work.

Steady-state writer: two facts are stored that were not. The door of an account event, by the one `_event` at each
sign-in, from the first start of the version that has it; earlier events stay without one (no backfill: their text, where it
names the door, is shown). The last hand-over, by each hand-over that finishes. One migration, the accounts file's step 7
(AR7), an added column; no library file changes, no new setting, no job. Each page reads its owners when it is shown. A photo, person or library added later is in the next read.
One-offs: none.

## Cuts

Server units touch no file under `web/`. Every page unit adds or lifts a `tests/*_in_a_browser.py` scenario, at desktop
width and at 390 px. A new scenario takes the id given here.

| Unit | What it does | Needs | About |
|---|---|---|---|
| AR1 | Status's trail and five tabs over what it shows today; Recent runs under Jobs in place of the timeline (V80) | - | 700 |
| AR2 | `home_status` and its routes `/api/activity/home`, `/api/activity/libraries` (I63) | - | 660 |
| AR3 | Now: Doors, Running now, Version and install; Libraries: a row each (V81) | AR1, AR2 | 710 |
| AR4 | Resources as tiles and limits, worded by the server; Logs' tab, with error counts (V82) | AR3 | 700 |
| AR5 | Needs attention complete and counted; `/api/activity/overview`, `/api/activity/attention` (I64) | AR2, AR4 | 550 |
| AR6 | The Admin entry, the overview, the three pages' frames, old addresses sent on (I65) | AR4, AR5 | 900 |
| AR6b | Every other page's way into Admin: the account card, the connected accounts' return, words, specs, tutorial (I68) | AR6 | 300 |
| AR7 | Accounts: a person's sessions, end one, remove a passkey as admin, events by person, kind, door and time, the door recorded (D17) | AR2 | 740 |
| AR8 | People's list and a person's page (D18) | AR6, AR7 | 920 |
| AR9 | Sign-in and doors with Sign-in events; Sharing: links, drop links, shared collections, albums (D19) | AR6b, AR8 | 830 |
| AR10 | `/api/activity/changes` and `/api/activity/looked` over every library (I66) | AR5, AR7 | 550 |
| AR11 | Activity's Changes, with Undo, and Looked at (I67) | AR6, AR10 | 750 |
| AR12 | Settings, This library: set or default, back to default, folders by their dialogs (D20) | AR6 | 750 |
| AR14 | My account: your own signed-in devices, and signing one out (I69) | AR6b, AR7, AR8 | 400 |
| AR13 | Settings, Everyone and This PC and this browser, locked values, search over the three (D21) | AR9, AR11, AR12 | 700 |

AR1 and AR2 start together. AR5 waits for AR4, AR7 for AR2, and AR10 for AR5 and AR7, because they share files
(`auth.py`, the specs), not ideas.

### AR1: Status in tabs
`web/common/page-tabs.js` (tablist, arrow keys, wrapping) and `web/activity/*`: `#now` (Needs you until AR6, running
now, the server), `#jobs` (jobs, recent runs: the timeline's reply cut to runs, no fold), `#libraries` (sync and
snapshots as today), `#resources`, `#logs`. Each pane polls only while its tab is shown and the page is looked at.

### AR2: what the home is now
`home()`: `{doors: [{name, address, who, listening, sessions}], version: {running, installed, started, pid, hand_over,
migrations}, fixed: {...}}`, each part `{error}` alone when its source fails; `libraries()`: a row a library, its
photos, in-step, running, last snapshot and how many kept, schema, needs. `fixed` is every value decided outside the
pages with where it is set (installer, code, ceilings file) from the constants that decide it, never written twice.
Sessions are counted by door where not expired; which port is which door is this module's join of `launcher.running()`
and `security`'s names. Nothing here opens a library to write, ensures a schema, or stamps a setting:
`services.settings.read` and `schema.version_of`, never `settings.of`, `state.settings` or `store.settings.read`; the
photo count is one indexed COUNT. Asked when a tab is shown, never by the 3 s poll. Which machine a private address
names is the admin's to see and is never sent at the public door (the prefix is not registered there).

**The last hand-over**: `launcher._hand_over` writes `{at, seconds, old, new}` once the new version answers: `seconds`
from asking the old server to finish until the new one answers (not the check before it, while the old one serves).
`home()`'s `version.last_hand_over` is that record or null. Written whole (`write_json`); a write that fails is logged and
never fails the hand-over. It lies beside `current.txt`, never in `launcher.folder()`, whose `clear_stale` removes every file
that is no living server's at the next start. Only an install's hand-over is recorded, not a launch that replaced an older
server, and the words say "the last install's". One that did not finish writes nothing, and the record says when it was made. The record is
the installing version's to write, so the first is from the install after this one.

**`hand_over` as built** (#5731, accepted by the main session 2026-12-25): a version installed and not running here, with
what this server is busy with. The other server's record is not it: a draining server refuses every request
(`tagpup/web/lifecycle.py`, 503, `/api/activity/` too), so no page could have shown it.

### AR3: Now and Libraries
The two replies drawn as the mockup shows them; Jobs' and snapshots' buttons keep their routes, and a library's row its
folders to review with their list. Hand-over: in progress, or "The last install's, <when>, took 14 s", or "None recorded yet".

### AR4: Resources and Logs
The reply carries each resource's words, unit, ceiling and when it warns; the page's tables of them go. Tiles, limits,
then the graphs; the card's tile says who has its turn and holds Unload models now. Logs: condensed first; a run opens
to its lines; follow, raw, older, download as today. Each log says how many errors it holds, by
`GET /api/activity/logs/errors` (`{name: count}`), asked once the tab is drawn and beside the list, never by its poll's
reply. Counted on opening, not as written: nothing is stored, and a log is at most 5 MB (`MAX_BYTES`; the whole folder 16
MB here), its records told apart by the reader's own rule (`_records`), at ERROR or above, a traceback being part of its
record. Kept in memory by name, size and modified time, so only a log that grew is read again. A program's own
current file is counted, its rotated copies are not, and the words say "in this file". A log unread has no count, never 0.

### AR5: what needs attention
`needs_you` gains three kinds: a library whose share does not answer, folders waiting for review, a version installed
and not running. Each item: `{key, severity, title, why, next, actions: [{label, address | post}]}`, one per cause,
worded on the server. People asking to join are an item too, so the count is the whole of what waits. `/attention` is
the items and count alone: the rail asks it only once `/api/me` has said admin (a contributor asking would cost a
refusal and a second `/api/me` on every page), once a page load and when the window is looked at again, through
`web/common/poll.js`; it is computed fresh, never cached, from the latest runs, the warnings and the stored states, and
timed against the live home's sizes (under 100 ms; a share is judged by its known stamp, not a new wait). A `post`
action (Sync now, Dismiss) is the existing route; Sync now is confirmed in place as Jobs' Run now is. `/overview` adds
the four cards' facts, each its own part and error.

### AR6: the switch
`rail.js`: one entry `admin`, History shown to a contributor alone, the badge from `/attention`.
`web/workbench/admin.js`: the overview; `admin-people.js`, `admin-activity.js`, `admin-settings.js`: a page's trail and
tabs, each tab mounting the existing view; `admin.css`. The rail entry's new `unless: 'admin'` (History's) is asked in
`rail.js` alone. The old-hash table, which carries each address's query and a new library's welcome (Settings takes it
when shown, as now). `/api/me`'s `asking` goes with its one reader: who asks to join is counted in one place. Needs you
leaves Status, whose Now says how many and links to them.

### AR6b: the ways in from other pages
The account page's Status card becomes Admin's; `services/connected_accounts.SETTINGS_PAGE`, `connected-back.js`'s
words, `gathering-accounts.js`, `madeLibraryAddress` name the new places; SPEC_TAGPUP_GUI, SPEC_FACES, ARCHITECTURE,
TUTORIAL.

### AR7: accounts, the server
`GET /api/accounts/sessions?person=`; `POST /api/accounts/sessions/end`; `POST /api/accounts/passkeys/remove` (the
person in the body, as the routes beside them); `GET /api/accounts/events` with `person`, `kind`, `door`, `days`, `before` (an
event's id). A session's keys are exactly `id, created_at, last_seen_at, expires_at, keep, door, user_agent, address,
yours`; what a browser or a stranger wrote (the agent, a passkey's name) is drawn as text. The writes go through
`_change`, LAST_WAY_IN asked in the same write, each event's detail saying by whom (`_by`), as every write there does;
replies `changed: 0|1` and the person as they are now. `_ways_in_ended` is not used for one session (it also ends the
phone link).

**The door**: step 7 of the accounts file, `ALTER TABLE events ADD COLUMN door TEXT`. `_event` takes it; "signed in",
"failed" and "locked" hold the door the request came by, the server's own word for it (`_door_here`), never a host name nor
anything the request says. So `_record_failure`, `_confirmed` and `_asserted` take `door` and every caller passes it: password,
passkey, provider, invite, and a confirm in place (its request's door). One caller missed would hide a stranger's guesses from
the Door filter. Every other event has none. The texts "door X, by Y" and "the admin, by Y at door X" become "by Y" and
"the admin, by Y": the door is said once; a phone's passkey used at the private door adds "as a public session". NULL reads "not recorded". The file is brought up by the start of the version
that has it, as steps 2 to 6 were; an older server left running meanwhile says the file is of another version, as then.

### AR8: People and a person
The list: access, ways in, last seen, state, filters; asking to join at its head. The person's page: libraries and
role, admin, ways in, signed in, may share and what they share, their events, turn off. Every write there is today
stays, and one is new: Turn on (`/api/accounts/enable`), as the mockup's list shows it for one turned off. It gives back
what they had, so its question names their role, their ways in and the public links that open again. A browser's text is said as a device by `web/common/devices.js`, made here.

### AR9: Sign-in and doors, Sharing
Ways to sign in, the apps' clients (from Settings and Users' foot), Doors read-only from `/home`, Sign-in events with
filters by person, kind, door and time; a door chosen (matched exactly, one of the doors' words, anything else empty) lists only events that hold it, and says
since when they do: the oldest event with a door.
Sharing: the public links and drop links the home lists today, and the collections and albums of everyone, by one new
read `collections.shared_by_everyone` (names and counts, no photo; named beside `_may` as the admin's read), with the
filters.

### AR10: across the libraries, the server
`changes(libraries, by, kind, days, limit)`: the newest `limit` of `journal.lines` of each, merged, cut to `limit`,
each line naming its library, the unreadable named. Show more asks a larger `limit`, as History does: there is no
cursor, for a change's id is one library's. A line is placed by its newest change (`latest`, new on a group's line,
whose `created` is its oldest). Undo stays the library's own route, `/<library>/api/history/<id>/undo`.
`usage.looked(libraries, who, days)`: folders by library, people by distinct days over all of them, counted from the
one usage file, folders and photos the library still holds alone.

### AR11: Activity
`history.js` draws one list for both the contributor's own and the admin's; an admin's row undoes in its own library
through `api.inLibrary` (rehearsed, then confirmed, in place), and `changed-elsewhere.js` marks that library, not the
page's. Looked at: the two lists of the mockup over every library, by Who and When; a library chosen shows today's
Popular and People whole, by the same routes: photos ranked, areas, quiet areas, each person's days and detail, every
period and the "Since" line. Nothing Usage shows today is lost. Usage's Recording becomes a module of its own, still
reached from Looked at until AR13.

### AR12 and AR13: Settings
A row says "set" with the default, or "default", as the server's `at_default` says; Back to default writes the default
through the same change. **The library's folders and its ignored folders have no Back to default and no text box**:
their default is empty, and writing it would take every folder out of the library; they are changed by Change
folders... and Manage folders... alone, and the page never sends them. This library takes a new library's welcome
(Manage folders opened at the root). The save bar names what is unsaved and Leave asks, a tab included. Kept off the
doors, models and audit space keep their warnings and locks. Everyone: recording, with clear. This PC: `/home`'s
`fixed`, each with where it is set, no control. This browser: look, layout, albums. The Google and Microsoft clients
leave Settings here (AR9 put them on People). The search filters the rows of the three tabs and says how many each
holds.

### AR14: your own devices on My account
`GET /api/account/sessions` and `POST /api/account/sessions/end` (`id`, `created_at`) beside `sign-out-elsewhere` in
`tagpup/web/account_routes.py`, `NEEDS` VIEW and `LIBRARY_FREE`, over `your_sessions` and `end_your_session`, which find
the person by `_for_yourself`'s rule (the person re-read in the write) and call AR7's read and DELETE. A row's keys are
AR7's without `address`, and `door` is its word, never a host name. The id is never trusted alone: id, made and person are matched together, as AR7 does. The event is "signed out" with "by themselves, another device, signed in at the public door" (or the private one) in its text. The card "Where you're signed in" of
`web/signin/account.html` lists them, the device in use first, then the latest seen: the device's words, when signed in,
last seen, "Public address" or "Private address", and Sign out. Sign out everywhere else stays, shown when there is another
row; `elsewhere` goes from `/api/account` if the list is its last reader. At 390 px a row is a block, its button full
width.

## As built (2026-12-25)

What differs from the text above and from the mockup:
- `hand_over` is a version installed and not running here (#5731, #5733; AR2 above).
- `listening` is one value for the three doors, which one server holds (#5736).
- A share that does not answer is judged by a bounded look at its folder, not by a known stamp (#5766, #5785).
- Only a resource warning has Dismiss (#5767). The overview does not count open links and invites (#5768).
- A person's page does not say the door of their last visit, when an invite ends or who invited them (#5819).
- Sign-in events open on Any time (the mockup: 7 days). Shared collections and albums have no Open.
- My account says "at the public door" and "at the private door", not "Public address" and "Private address".
- Session times are in UTC, on a person's page and on My account. Layout is a control on a phone only.

Not built, by the owner's answers of 2026-12-24 (docs/DECISIONS.md): the nightly test results, whether the code folder is
newer than the installed version, and "the same page at this PC".
