# The admin at the private door: what this PC's own door gets, but its desktop

Status: built 2026-12-20, TA1 merged 430d26b54 (as built, at the end).
Reviewed 2026-12-20 before merge: tagpup-security-reviewer (sound; 5 lows folded: the public door's two registered
POSTs in the guard, the provider writes' recent sign-in, the LIBRARY_FREE note, two stale comments) and
tagpup-owner-integration (2 wrongs folded: the page's eight rules, batch-strip.js does not gate; 2 lows folded).

The admin signed in at the private Tailscale door (8443 -> 8091) gets what this PC's own door (127.0.0.1:8090) gets:
the Status page and its routes, roots, a library made, sign-in providers, a service's client. What stays this PC's is
what acts on this PC's desktop (a folder dialog, a photo opened in its program, File Explorer) and what is the
launcher's or the bootstrap's (the drain, the first admin). The public door (Funnel, 8092) is out of scope: the admin
stays capped to a contributor there (DECISIONS 2026-12-18), and nothing here changes it.

Live count (2026-12-20, by the main session): at 127.0.0.1:8090 `/api/me` gives `can` = view, contribute, admin, share,
this-pc; `/activity/` answers 403 at 8091 and at 8092. The owner found the Status page missing on the tailnet (the user
action). At the trunk (7fc043e1d) the remote door refuses 13 prefixes whoever asks (`security.refused_by_door`); 8 more
are open by role (`security.SIGNED_IN_MAY`).

Domains: Integration (the doors, routes, pages' controls; security.py and auth.py are its); a security review of every
change to them (`tagpup-security-reviewer`).

Decision for TA1: owner, 2026-12-20: "we should not hide things through the local addresses since we already have an
admin tailscale access. i mean, they can do worse damage from there."

Precedent: DECISIONS 2026-12-11, "THE TAILNET IS THIS PC, THE ACCOUNTS INCLUDED".

## The sweep: every door-refused entry and every control behind `this-pc`

The rule (the owner's): a thing opens to the admin signed in at the private door unless it acts on this PC's desktop
(b) or is the launcher's or the bootstrap's (c).

### (a) Opens to the admin signed in at the private door

| Entry (security.THIS_PC_ONLY) | Routes | Names a library? | Page control today | Control after |
|---|---|---|---|---|
| `/activity` | the page and its files: `page_blueprint`'s eight rules (tagpup/web/libraries.py), `/activity/ /activity/<name>.css /activity/<name>.js /activity/common/<name>.js /activity/common/<name>.css /activity/common/fonts/<name>.woff2 /activity/common/icons/<name>.ico` and `.png`, `.svg` | no (LIBRARY_FREE) | rail Status `needs: 'this-pc'` (web/common/rail.js) | `needs: 'admin'` |
| `/api/activity` | now, batches, batches/cancel, jobs, jobs/run, resources/dismiss, sync, snapshots, models/unload, server, timeline, logs, logs/<name>, /raw, /download, and RH8's resources | no (LIBRARY_FREE) | the Status page; job-line.js asks only at `this-pc`; batch-strip.js asks /batches after a write at any door and catches the refusal (CANNOT_TELL) | the page by its route; job-line.js at `can('admin')`; batch-strip.js unchanged (the admin at the private door now gets the list, a family member's refusal stays caught) |
| `/api/roots` | GET, change-location, add, remove | yes | Settings' roots `'this-pc'` (web/workbench/settings.js) | `'admin'` |
| `/api/databases/create` | POST | no (LIBRARY_FREE) | the pill's last row `can('this-pc')` (web/common/chrome.js) | `can('admin')` |
| `/api/accounts/sign-in-providers` | GET, POST, /remove | no (LIBRARY_FREE) | the Users view asks it when `/api/accounts` says `this_pc` (web/workbench/users.js, its one reader) | asked whenever no first admin is wanted (the Users view is the admin's at both doors); `this_pc` leaves `/api/accounts` and its spec row (`first_admin` keeps the local door test) |
| `/api/connected/clients` | GET, POST, /remove | no (LIBRARY_FREE) | `can('this-pc')` (web/workbench/connected.js) | `can('admin')` |

Each route gets an ADMIN row in `auth.NEEDS` (a GET row for the reads, a POST row for the writes; the page's eight as
the `/workbench/` block is spelled); the library-free ones join `auth.LIBRARY_FREE`, the page's by adding `"/activity/"`
to its `startswith(("/workbench/", "/faces/"))`. The NEEDS comment says a LIBRARY_FREE ADMIN row (jobs/run naming a
library in its body, databases/create) holds only while `accounts.ROLES` has no admin: a per-library admin would move
the library into the URL. A new route under `/api/activity` later has no row and is refused at the remote door
until it gets one (`require`: NOT_OFFERED; `test_every_route_is_classified_for_roles` names it): it fails closed.

Already open by role, unchanged: the library's views (`/api/library`, `/api/today`, `/api/photo-thumb`,
`/api/video-file`, `/api/clip`), `/api/accounts`, the Usage views, collections, shares, albums, connected, gather, drop.

Decided not to open in this unit, though the rule would: `/api/name-faces` (6 routes) and `/api/autocomplete-folder`.
No page calls either at the trunk (grep of web/, 2026-12-20; only test fakes name `/api/autocomplete-folder`): opening
them adds remote surface with no instance (CLAUDE.md, "A special case needs a real instance"). They stay refused at
the remote door; whether they are deleted is proposed to the main session, not built here.

### (b) Stays this PC's: it acts on this PC's desktop

| Entry | What it does | Typed alternative on the page | Control after |
|---|---|---|---|
| `/api/browse-folder` | opens a folder dialog on this PC's screen | yes, everywhere it is offered: the folder manager ("Or type a folder's path"), the roots dialog (location field), the new-library dialog (root field), a gathering's folder field | Browse... behind `'this-pc'` in all four: folder-manager.js and gathering-folders.js already; **new-library.js and roots-dialog.js have none** and become reachable at the private door with this unit, so they gain it |
| `/api/photo/open` | opens the photo in this PC's default program | not needed: the page shows the photo itself (by id) | `openPhotoInDefaultApp` (web/tagpup/photo.js, the file name's click, web/tagpup/main.js) asks only at `can('this-pc')`; elsewhere the name is not offered as clickable (its title says it opens on this PC only). Today it asks and is refused at the remote door |
| `/api/photo/open-explorer` | File Explorer on this PC | not needed | already `data-needs="this-pc"` on its menu item (web/tagpup/index.html; the call is in grid.js) |
| (no route) Copy file path | this PC's path, of no use to another browser | n/a | already `can('this-pc')` (web/common/photo-menu.js) |

Also: `web/common/share-sheet.js` `maySharePublicly` names `can('this-pc')` beside `can('admin')`; it is redundant
(the local door's `can` holds every capability) and goes, so `this-pc` is named only by desktop controls.

### (c) Stays this PC's for a reason the owner would accept

- `/api/server/drain`: a launch's or an install's on this machine, held to the launcher's token (tagpup.web.lifecycle).
- `/api/accounts/first-admin`: the bootstrap. Before an admin exists nobody can sign in at the remote door at all.

## The single owner of the rule

- **The server**: `security.THIS_PC_ONLY` stays the one table of what answers this PC's address at the local door;
  `security.SIGNED_IN_MAY` (the entries a signed-in person reaches by role at the remote door) gains the (a) prefixes,
  so `refused_by_door` is exactly (b), (c) and the two routes no page calls. Who among the signed-in may is
  `auth.NEEDS` (ADMIN), as for accounts and usage today. Their refusal sentences say "from this PC, or by the admin
  signed in" as `_USAGE` does.
- **The pages keep two capabilities with one meaning each** (`/api/me`'s `can`, web/common/me.js):
  `admin` is the home admin's powers, which the server already grants at the local door and to the uncapped admin at
  the private door (`auth.may`; a library role is never admin but the home admin's, `accounts.ROLES`); `this-pc` is
  this PC's own door only: its desktop. A control for an (a) route needs `admin`; a control for a (b) route needs
  `this-pc`.
- **Not chosen**: granting `this-pc` to the admin at the private door. The (b) controls would then show there and be
  refused, so the pages and the server would disagree. **Not chosen**: a new capability. `admin` already names exactly
  the person (no per-library admin role exists: live 0).
- **A recent sign-in for a way in, only.** The rule already in the trunk: what makes a way in asks a session opened in
  the last `accounts.RECENT_SIGN_IN` (an email, `set_email`; a passkey added). The Google client set or removed
  (`POST /api/accounts/sign-in-providers`, `/remove`) is a way in (it decides which Google sign-ins are taken), so at the
  remote door it asks the same, through one helper of `tagpup.services.accounts` (today's `_signed_in_lately`, made
  public and used by all three), answering `SIGN_IN_AGAIN`'s sentence; the local door asks nothing, as for an email.
  Not asked for roots, a library made, or a service's client (`/api/connected/clients`, a gathering's API client, no
  way in): a stolen admin session at the private door can already add and index any folder of this PC
  (`/api/folder/add`, `index-start`, the admin not held to the roots), make an admin and delete photos, so a second
  gate there buys nothing (the owner: "they can do worse damage from there").
- **The public door**: the admin is capped there (`Person.capped_here`, a session opened there capped at every door), so
  every (a) route's ADMIN row refuses them. Defence beside it, following connected/gather/drop: the blueprints that are
  wholly the admin's, `activity_routes` and `roots_routes`, are not registered on the public door's app
  (`tagpup.web.app.create_app`, `public`).

## The guard and the records

- `tests/test_the_remote_door.py`: the admin signed in at the private door gets every (a) route (no 403); a viewer and a
  contributor there get NOT_YOUR_ROLE; at the public door the routes of the two unregistered blueprints answer 404,
  and `POST /api/databases/create` and `POST /api/accounts/sign-in-providers` (registered there) answer the capped
  admin NOT_YOUR_ROLE, as they do a public-door session presented at the private door, so the test fails if
  `capped_here` or `require`'s LIBRARY_FREE role goes; the provider write with a session older than RECENT_SIGN_IN
  answers SIGN_IN_AGAIN; each (b) and (c) route is refused by door for the admin. The existing
  `test_what_is_this_pcs_alone_is_refused_at_the_remote_door` and `test_every_route_answers_this_pc_or_says_why.py`
  lists follow the new sort.
- **`this-pc` is the desktop's, both ways** (a new test in an existing file, no new test file): each web/ module that
  names `'this-pc'` is listed with the door-refused route its control calls (or "no route" for Copy file path), and
  each listed route is `refused_by_door`; each web/ module that calls a door-refused route is listed with where its
  `'this-pc'` lives (the module itself, or its page's html: grid.js's open-explorer is gated in
  web/tagpup/index.html). A new
  `'this-pc'` on an (a) control, or a Browse... without it, fails here.
- The page test (`tests/frontend/scenario-a-role-sees-only-what-it-may-do.test.mjs`): the admin at the private door
  (`can` without `this-pc`) sees Status in the rail and no Browse...; a contributor sees neither.
- docs/SPEC_TAGPUP_GUI.md: each (a) route's row says "this PC, or the admin signed in at the private door";
  docs/INVARIANTS.md's door row likewise; the docstrings and comments of security.py (the two "Before /api/accounts"
  and "Before /api/connected" comments in THIS_PC_ONLY among them), auth.py, activity_routes.py, roots_routes.py,
  accounts_routes.py and web/common/me.js say the new sort.
- docs/DECISIONS.md, one row written by TA1: "THE ADMIN SIGNED IN AT THE PRIVATE DOOR HAS THIS PC'S POWERS, BUT ITS
  DESKTOP (owner, 2026-12-20: <the words above>): Status, roots, a library made, sign-in providers and a service's
  client answer the admin signed in at the private door (8091) as at this PC; the folder dialog, a photo opened in its
  program and File Explorer stay this PC's (each page offers a typed path where it offers Browse...); the drain and the
  first admin stay this PC's. Setting the Google client at the private door asks a sign-in in the last 10 minutes,
  as setting an email does. The public door is unchanged: the admin is capped there (2026-12-18). Extends 2026-12-11
  THE TAILNET IS THIS PC."

## How it fails, and the owner's scenario

- The owner on the laptop or phone on the tailnet, signed in as the admin at the private address, opens Status from
  the rail and sees what 127.0.0.1:8090 shows: Run now, Unload models, cancel a batch, dismiss a warning, the logs.
- A family member signed in at the private door (viewer or contributor): no Status in the rail, and the routes answer
  "Your role ... does not allow this".
- The admin at the Funnel name: capped; no Status; `/activity/` is not served there.
- A cookie stolen at, or a session opened at, the public door and sent to the private door: capped, refused.
- A folder chosen at the private door: no Browse...; the typed path is checked by the server as at this PC (roots,
  new library: the same services and their refusals). A POST to `/api/browse-folder` anyway: 403 by door.
- Two at once: the admin at the private door and this PC both on Status pressing Run now: the recurring runner's own
  rule, as two tabs at this PC today. Rapid clicks: the same.
- An update while working: a Status page left open at the private door only watches (`lifecycle.WATCHING`: GETs under
  `/activity/` and `/api/activity/`), so it does not hold off the update's quiet moment; the test checks a remote
  session's poll is counted as watching too.
- A read that fails: the accounts file unreadable at the remote door answers 503 as today; a log that cannot be read is
  the logs route's own sentence.

## Order

RH8 (the resource-health stage, the owner's first priority) changes `tagpup/web/activity_routes.py`,
`web/common/job-line.js` and docs/SPEC_TAGPUP_GUI.md, and adds `/api/activity/resources`. `tagpup/web/security.py`,
`tagpup/web/auth.py` and `web/common/rail.js` are not RH files, but once `/api/activity` is open by role, RH8's new
route fails `test_every_route_is_classified_for_roles` until it has a NEEDS row: a coupling across the two stages. So
**TA1 is built after the resource-health stage ends**, and classifies RH8's route itself. The stage workflow
expresses dependencies only within a stage; the main session launches this stage once RH's closing report is in.

## Cuts

1. **TA1, the private door's admin** (Integration; about 350 lines, most of them tests). The NEEDS rows and the
   SIGNED_IN_MAY entries, the public door's two blueprints, the recent sign-in on the provider writes, the page
   controls above, the guard and scenario tests, the spec, INVARIANTS and DECISIONS rows. One merge. Reviewers: `tagpup-owner-integration`, `tagpup-security-reviewer`.

As built (2026-12-20). TA1 430d26b54 (workflow with RH9, 14:15-15:17; build 38 min, reviews 3-7, fix 9.5, quick
review 4, merge 1). The admin at the private door (8091) gets Status (page_blueprint's nine rules, the svg icons
route the ninth), roots, New library, the sign-in providers and a service's client; the folder dialog, a photo opened
in its program, File Explorer, the drain and the first admin stay this PC's. The file name in the photo panel is not
clickable away from this PC (web/tagpup/photo-path.js). The ten-minute rule on the Google client is asked by its one
writer, `oauth_clients.save` / `remove` (#5578, wrong, fixed d4fc1e597), with its own sentence
`oauth_clients.SIGN_IN_TO_SET_GOOGLE` (#5577, #5582); `oidc.ISSUERS` is `oauth_clients.SIGNS_IN` (#5583). New browser
test tests/test_the_admin_at_the_private_door_opens_status_in_a_browser.py (I25). Decided: barring the public name at
8091 (#5580; it would leave the admin no way to add a passkey for the public name, since auth.relying_party takes the
Host as the passkey's site and the public door refuses a capped admin's passkey); a recent sign-in for roots or a
library made at the private door (#5581). Open: the phone's page has no Status link (#5576, the owner decides).
Stage end f58ff4c0e: TA1 met C2's gear (gathering-accounts.js read the clients behind 'this-pc'), fixed to 'admin'
(#5589); fast 4728 tests, node 2999/0; GitHub tier=all 50695196764 on f58ff4c0e: 694 files, 0 failed.
