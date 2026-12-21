# Add a phone for the public address: the admin signs in at the public door with a passkey made from a link
Status: planned 2026-12-20, one unit (PP1). Closes #5592.
Live count (2026-12-20, read-only through db.readonly_uri, by the orchestrator and the Data owner): the home's
accounts file is at version 4 and holds 4 people, 1 admin (enabled, a password, 1 passkey, for the private name), 2
passkeys, 3 sessions (1 at the public door, 2 at the private door), 1 pending invite, and 5 failed admin sign-ins at
the public door (the owner's tries on the phone). Every library file is at schema 41: no library migration in flight.
Domains: Data (the accounts file), Integration (the routes at the doors, the sign-in pages); the security reviewer
red-teamed the design (2026-12-20, twice) and reviews the unit.

What the owner can do afterwards: at the private address (8091), signed in within the last 10 minutes, My account
offers "Add a phone for the public address". It shows a link and its QR, good for 10 minutes and once. Scanned on the
phone, it opens the public address (8092), makes a passkey there for the public name, and signs the phone in with a
contributor's powers. Later the phone signs in at the public address with that passkey, capped as before. Nothing else
of the admin's changes: their password, other passkeys and sessions stay.

Decision for PP1: owner, 2026-12-20: chose "Add-this-phone link (Recommended)": "At the private address, My account gets
'Add a phone for the public address': a one-time link (or QR) good for 10 minutes. Opened on the phone at the public
address, it makes a passkey there. You still get only a contributor's powers at the public door. Needs a plan and a
security review before building." (DECISIONS 2026-12-20)

Decided here (by the main session's orchestrator, on the security review; reversible):
- A passkey made by the link is the public door's for good: every session it opens is a public-door session, capped at
  every door, wherever it is presented (the owner's "You still get only a contributor's powers at the public door"). It
  holds if the public name is ever served at the private door too (the #5580 path), where `relying_party` would accept
  it. The admin's uncapped passkeys stay the ones made at the private address while signed in there.
- The link is the admin's alone. A contributor or viewer already signs in at the public door with a password or adds a
  passkey there directly (`passkey_options` refuses only a capped session).
- `ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS` stays: a capped session (a cookie stolen on the internet) still adds no way in.
  The link's authority is an uncapped session opened in the last 10 minutes at the private door; its sentence and the
  account page's capped hint now name the link as the way.
- An accounts-file version (4 to 5, additive) is not a library migration (versions 2-4 shipped the same way, upgraded
  at the remote door's start, plans passkeys-and-google-sign-in.md, ask-to-join-with-google.md). An older installed app
  meeting version 5 answers 503 until reinstalled (`_check_version`, exact): every door is installed in one hand-over.

| Mechanism | The ONE place it lives | Its owner | New or existing |
| the one-time token (hash, person, expiry, used once) | the `invites` table with a `purpose` column (`invite` / `phone`), as `ceremonies.purpose` discriminates; `store.replace_invites(..., purpose)`, `store.invite()` and `use_invite` take it | Data | existing table, one column (accounts version 5) |
| an invite never accepts a phone link | `services/accounts._invited(..., purpose)`: `accept_invite`, `welcome_options`, `accept_invite_with_passkey`, the welcome page's Google start refuse a token whose purpose is not `invite` (INVITE_GONE, nothing written) | Data | existing: one argument |
| who may make one | `accounts.make_phone_link(path, person, address)`: admin, not capped, signed in lately; one `_may_add_passkey(person)` lifted from `passkey_options` and `add_passkey` and used by all three | Data | new function, lifted rule |
| the public name in the link | `auth.public_address()` (TAGPUP_PUBLIC_HOST), checked to be one of `security.remote_hosts()`; never `remote_hosts()[0]` or `accounts_routes._invite_link` (the private name) | Integration | existing: reuse |
| the link taken only at the public door, for the public name | the taking service (`phone_link_options`, `add_passkey_from_phone_link`) refuses unless `door == PUBLIC_DOOR` and `party.id == security.hostname_of(security.public_host())`; nothing written | Data (the rule), Integration (passes door and party) | new |
| the passkey is the public door's | `passkeys.door` (NULL private, `public`), written by the link's acceptance; `sign_in_with_passkey` opens the session at `PUBLIC_DOOR` when the passkey's door is public; `auth.Door._remote` caps it as today | Data | new column; existing cap rule |
| who counts as an admin who can sign in | `store.admins_who_sign_in` counts a passkey only when its door is not public (LAST_ADMIN) | Data | existing query, one clause |
| ending an open link | one helper `_ways_in_ended(conn, person_id)` (all sessions ended + the person's phone links ended) called by `set_admin`, `disable`, `invite` and `sign_out_everywhere`; `remove_asker` deletes invites already; a new link replaces the person's unused one; the taker re-reads `is_admin` and `disabled_at` in its own write | Data | new helper replacing four direct calls |
| the ceremony | a ceremony of purpose `passkey phone` carrying the link's hash in `invite_hash`, as `PASSKEY_WELCOME` (`welcome_options`, `accept_invite_with_passkey`'s `used[1] == token_hash`) | Data | existing table |
| the routes | `POST /api/account/phone-link` (ADMIN, LIBRARY_FREE, `tagpup/web/account_routes.py`); `POST /api/add-phone/passkey/options`, `POST /api/add-phone/passkey` (PUBLIC rows beside `/api/welcome/passkey*` in `tagpup/web/auth.py`); `/api/account` gains `public_address` | Integration | new |
| the phone's page | `web/signin/add-phone.html` + `add-phone.js`, one `app.SIGNIN_PAGES` entry and a PUBLIC `NEEDS` row; the ceremony through `web/signin/passkey.js` (`makePasskey`) and `signin.js` (`readyCeremony`, `ask`, `send`), never a copy | Integration | new page, existing ceremony code |
| the button, the link and its QR | `web/signin/account.js` (the button shown only for an admin, uncapped, with a public address), `web/common/qr.js` `qrSvg` (the one QR maker, drawn in the page, never a third-party image) | Integration | existing: reuse |
| which door a passkey is for | `accounts.passkeys_of` returns `door`; /passkeys and My account say "for the public address" beside it, so the admin can see and remove one | Integration | existing list, one field |

Steady-state writer: none automatic. A link is made only by the admin's press and ends on its own at 10 minutes, on use,
or by the four writes above. Nothing on a photo or a library. One-offs: none (the version 5 step runs at the remote door's
start, `store.upgrade`, as versions 2-4 did).

Not part of it: a capped session removing the admin's other passkeys (today a public-door session may remove its own
person's passkeys; the admin keeps the password at the private address; a finding if the owner wants it shut); a list of
the admin's sign-in events on My account (the Users page lists events).

## How it fails, and the owner's scenario
The owner's scenario: at the desk, signed in at the private address, My account, Add a phone for the public address; a
link and a QR appear with "good for 10 minutes, once"; the phone's camera opens it at the public address; Add a passkey;
the phone's passkey prompt makes one; the phone lands on the photos, a contributor. Days later, the phone at the public
address, Sign in with a passkey, in.
- Two links at once: the second ends the first (the first answers "This link no longer works: make a new one").
- A link opened twice (two tabs, two phones): the options do not spend it; the answer's write spends it once
  (`UPDATE ... WHERE used_at IS NULL AND expires_at > ?`); the second gets the sentence, no passkey, no session.
- Expired mid-ceremony (a ceremony begun at minute 9): the answer checks the link at its own time; refused, nothing
  written.
- The admin lowered, disabled, re-invited or signed out everywhere while a link is out: the link is ended in that write
  and refused after; a link taken by a person no longer admin or disabled is refused in the taking write.
- The link opened at the private address (a tailnet member, a QR seen over a shoulder): refused, no passkey for the
  private name, nothing written. At this PC's own door (8090): the routes are not there (404).
- The token in the address: after `#`, as an invite's (`/add-phone#<token>`): never in a query string, a request log
  (`app._as_sent` logs `full_path`), a Referer or a server's history; the page drops it from the address bar
  (`history.replaceState`) and sends it in a POST body.
- A capped session asks for a link (the admin at the public door): refused by the route's ADMIN need (capped is a
  contributor) and by the service.
- No public name configured: `/api/account` says `public_address: null`, the button is not shown; the route refuses with
  one sentence.
- A phone with no passkey support: the page says the device offers no passkeys here (PASSKEY_NOT_ADDED's sentence); the
  link is not spent and works again within its 10 minutes.
- The link opened on this PC's browser at the public address: a public-door passkey on this PC, capped; harmless, and
  listed on /passkeys as for the public address.
- An interceptor who takes the link first: a contributor's powers at the public door and a passkey listed on the
  admin's /passkeys as for the public address with the address it was added from; the owner's phone is told the link
  no longer works; the admin removes that passkey at the private address.
- Events: "phone link made" (the admin, their address), "passkey added" with "<name>, from a phone link" (the phone's
  address), "signed in" door public by passkey; never the token. An unknown or ended link writes no event (as an invite
  does; `_may_begin` limits an address's tries).

## Cuts
1. **PP1, the link** (Data and Integration; ~900 added: service + store + version 5 ~150, routes + NEEDS + spec ~70,
   scenario tests ~250 (I60), the page + button + QR + css ~190, jsdom ~60, browser test ~170). One unit within the
   budget. A browser test of the page (`tests/*_in_a_browser.py`, merge-budget.mjs); the ceremony itself in Chromium's
   virtual authenticator (CDP `WebAuthn.addVirtualAuthenticator`, a first use here) or, if that fails, the browser test
   proves the button, QR and page up to the prompt and the Python software authenticator (`Phone`,
   tests/test_signing_in_with_a_passkey.py) proves the ceremony. Reviewers: `tagpup-security-reviewer`,
   `tagpup-owner-data`, `tagpup-owner-integration`.
