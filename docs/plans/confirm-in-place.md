# Confirm in place: a way in asked more than 10 minutes after signing in is confirmed on the same page, not by signing out
Status: planned 2026-12-20, two units (CIP1 the server, CIP2 the pages). Closes #5597.
Live count (2026-12-20, read-only through db.readonly_uri, counts only): the home's accounts file is at version 5 and
holds 4 people: an enabled admin with a password and 1 passkey of the private address; an enabled admin with no
password and no passkey, an email set and no Google account bound yet (Google-only: 1); a contributor with 1 passkey
and no password; one disabled person. 3 sessions (1 at the public door, 2 at the private door). No phone link open.
Domains: Data (the accounts file, the rule), Integration (the routes, the reply kind, the one page helper); the security
reviewer red-teamed the design (2026-12-20) and reviews both units.

What the owner can do afterwards: at the private address, My account opened an hour after signing in, Add a passkey shows
a small "Confirm it's you" box on the same page. They type their password (or use a passkey they already have), and the
passkey prompt follows with no other step. The same box guards Add a phone for the public address (PP1), an email set on
the Users page and the Google client set or removed. A confirm counts for 10 minutes, for that session only.

Decision for CIP1, CIP2: owner, 2026-12-20: chose "Confirm in place (Recommended)", shown as: "No signing out. When the
10 minutes have passed, a small 'Confirm it's you' box appears on the same page: type your password or use a passkey you
already have, and the action carries on. Same protection as today. Also covers the coming Add-this-phone link, which has
the same 10-minute rule." (DECISIONS 2026-12-20)

Decided here (by the main session's orchestrator, on the security, Data and Integration sweeps; reversible):
- A confirm marks the session, it does not renew it: a new `sessions.confirmed_at`; the token and `created_at` stay.
  Replacing or rewriting the session would move the 90-day cap (`_expiry` counts MOST_SESSION from `created_at`), so a
  stolen cookie whose holder knows the password could keep itself forever, and it would sign the person's other tabs
  out. An event-derived answer is refused: events carry a person, not a session, so one tab's confirm would vouch for a
  stolen session of the same person. Accounts version 5 to 6, additive, run at the remote door's start as 2-5 were; it
  is not a library migration (add-a-phone-passkey.md). An older installed door meeting version 6 answers 503 until
  reinstalled: every door is installed in one hand-over.
- Five wrong passwords in the box end that session in the same write (a "locked" event), beside the existing lock of
  the login for 15 minutes (ACCOUNT_LIMIT): a session that guesses is taken to be stolen. The person signs in again.
- A capped session is never offered the box: ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS (and the security layer's refusals of an
  email or a Google client at the public door) still answer first, as a plain refusal. The confirm routes refuse a capped
  session too, before anything is begun or written.
- A person with no password and no passkey (live 1: the Google-only admin) has nothing to type: the box says so and
  offers Sign out, as today's sentence did. A Google re-sign-in inside the box is not built (it needs a ceremony bound to
  the session, `prompt=login`, a fresh `auth_time` and the subject rule); a finding if the owner wants it.

| Mechanism | The ONE place it lives | Its owner | New or existing |
| when a session was last proven (opened or confirmed) | `sessions.confirmed_at` (accounts version 6); `store.session` reads it, one new `store.confirm_session(conn, token_hash, at)`; `accounts.session()` fills `Person.confirmed_at` = the later of `created_at` and `confirmed_at` (the field `signed_in_at` renamed, no second field) | Data | new column, renamed field |
| the 10-minute rule | `accounts.confirmed_lately(person)` (today's `signed_in_lately`, renamed), asked unchanged by `_may_add_passkey` (passkey_options, add_passkey, make_phone_link), `set_email`, `oauth_clients._not_lately` (save, remove) | Data | existing rule, renamed |
| the refusal that asks for a confirm | one refused kind `CONFIRM` in `tagpup/core/result.py`, answered 409 `{"confirm": true, "ways": [...]}` by the one row in `tagpup/web/responses.py` STATUS; never 401 (the pages' sign-out) and never `sign_in_again` (a connected account's, gathering-accounts.js) | Integration | new kind, one row |
| which ways a person may confirm by | one helper in `services/accounts` (`confirm_ways(person)`): `password` when they have one and the door takes it (`_passkey_only`), `passkey` when they have a passkey of the private address; an empty list for the Google-only person | Data | new helper |
| the password check | `accounts._confirmed(path, found, password, address)` (the lifted check: `_keys`/`_admit`/`_settle`, `_verifies` with `_decoy`, the failure recorded); `sign_in`'s own copy of the verify folded into it; the confirm calls it | Data | existing, made the one |
| the passkey check | a ceremony purpose `PASSKEY_CONFIRM` bound to the session's person (`_begin`, `_used`, one use, 5 minutes), `allowCredentials` their own passkeys of the private address; the assertion checked by one helper lifted from `sign_in_with_passkey` (`checked_sign_in`, `used_passkey`, counted under `_keys`) that both call | Data | new purpose, lifted helper |
| the confirm itself | `accounts.confirm_by_password(path, person, token, password, address)`, `confirm_passkey_options(...)`, `confirm_by_passkey(...)`: refused for a capped person first; on success `confirm_session` + a "confirmed" event (by password / by passkey, its name), bumping the write count so `auth`'s cached `session()` answer refreshes | Data | new |
| the routes | `POST /api/account/confirm` {password}, `POST /api/account/confirm/passkey/options`, `POST /api/account/confirm/passkey` {ceremony, credential} in `tagpup/web/account_routes.py`: signed in, LIBRARY_FREE, X-TagPup as every account post; NEEDS, the route lists and docs/SPEC_TAGPUP_GUI.md beside the passkey rows | Integration | new |
| the box, the confirm and the one retry | `web/common/confirm.js` `confirmedIfAsked(send)`: runs `send()`; on a 409 `confirm` shows the box (`askOwner` with a field, `web/common/dialog.js`), posts the chosen way, retries `send()` once; wrapped at the three callers, never inside api.js | Integration | new module |
| the passkey ceremony in the page | `web/signin/passkey.js` moved to `web/common/passkey.js` (web/common may not import web/signin; page-modules.test.mjs), every importer moved with it | Integration | existing, moved |
| the callers | `web/signin/passkeys.js` (Add a passkey), `web/signin/account.js` (Add a phone for the public address), `web/workbench/users.js` (an email set; the Google client set or removed) | Integration | existing: wrapped |

Steady-state writer: none automatic. `confirmed_at` is written only by a confirm the person makes, and dies with its
session row (Sign out, Sign out everywhere, disable, set_admin through `_ways_in_ended`). Nothing on a photo or a
library. One-offs: none (version 6 runs at the remote door's start, `store.upgrade`).

## How it fails, and the owner's scenario

The owner's scenario: My account opened an hour after signing in at the private address; Add a passkey; the box; the
password; the passkey prompt follows with no other step, and the passkey is listed. Ten minutes later Add a passkey asks
again.
- Wrong password three times: each says so in the box, which stays open; the fifth ends the session (the page then
  answers 401 and goes to Sign in, as any ended session does); the login is locked 15 minutes as for sign-in.
- The box open while the session ends (Sign out everywhere from another tab, the 90-day end): the confirm answers 401
  and the page goes to Sign in; nothing is written.
- Two tabs: a confirm in one counts for the other (one session); the second tab's box, if open, confirms again
  harmlessly. A confirm in one browser never counts for another session of the same person.
- A confirm, then the action refused for another reason (LAST_ADMIN, an email taken, a passkey the device refuses, the
  phone link not an admin's): the action's own sentence is shown; the box does not open again for 10 minutes.
- Rapid clicks: one box at a time (a second `confirmed()` while one is open waits on it, never a second box); the confirm
  route is one write; a double-posted passkey answer is refused by `_used` (one use).
- A person with only Google: the box says they have no password or passkey to confirm with and offers Sign out.
- Safari may refuse the passkey prompt after the confirm's two requests (its user gesture expires): the page then shows
  "Confirmed. Press Add a passkey again." and the next press runs within the 10 minutes without a box.
- A capped session (the public door): no box; today's sentence.
- An older installed door against version 6: 503 until reinstalled (one hand-over installs every door).

Tests: one scenario file for the server (a way in asked after 10 minutes, confirmed by password, by passkey, five wrong
ending the session, a sign-in assertion not confirming, a capped session refused, a confirm at day 89 not moving the
expiry, a confirm in one session not counting for another), mapped in tests/owners.py; the five tests pinning 400 for
the old sentences move to 409 `confirm`. The pages' box in a browser: My account (Add a passkey, Add a phone) with a
session aged past 10 minutes in the sandbox, and the Users page's email.

## Cuts

1. **CIP1, the server** (Data, Integration): version 6 and `confirm_session`; `confirmed_lately`; the CONFIRM kind and its
   409 row; `confirm_ways`; the password and passkey confirms and their three routes; the scenario test. The three
   sentences (SIGN_IN_AGAIN, SIGN_IN_TO_SET_AN_EMAIL, oauth_clients.SIGN_IN_TO_SET_GOOGLE) say both ways, true before
   and after CIP2 ("Confirm it's you first, or sign out and sign in again: ..."). No web/ file: the pages show the
   sentence as today, so the trunk is whole between the merges.
2. **CIP2, the pages** (Integration), on CIP1: `web/common/confirm.js`; `passkey.js` moved to web/common; the three
   callers wrapped (the box is keyed on the flag, never the words); the browser tests. No file of tagpup/services.
