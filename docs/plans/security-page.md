# Security page: the admin sees every security value, grouped by what it protects, and changes a few within bounds

Status: planned 2026-12-31 (owner's decision; Integration- and security-swept, the written plan reviewed by both). Built
after the door-hardening release is installed (owner, 2026-12-31: "Plan now, build after release"). Remains: SP1, SP2,
SP3a, SP3b, SP4a, SP4b, SP4c.

Live count: none in a library. The values are code constants (about 90, inventoried 2026-12-31 against f547758a3 and
the door-hardening branch dh-dv5); none is read from a setting or the environment today, 4 are shown (Admin > Settings
> This PC), about 12 are typed by hand into page and message text. The instances an editable value meets are the
accounts file's open sessions and outstanding invites, made by the real writers (sign-in, Invite), and the share and
drop links (Share, Gather), each carrying its own stored end.
Domains: Integration and apps (servers, routes, accounts, alerts, the admin page); security reviews every unit.

Owner, 2026-12-31: "The numeric values that matter for durations, expiry, etc should be added to a admin security page
grouped by function (research how other devices group/organize security settings)" and "Also check those home photo
storage solutions". Answers the same day: "Show, some editable" (every value shown with its default; a short list --
session lengths, invite and link lifetimes, alert thresholds -- changeable within bounds, stored server-wide beside the
accounts file like ceilings.json) and "Plan now, build after release".

## What others do (research, 2026-12-31)

- **Google Workspace**: Security > Access and data control > Session control (web session length, 14 days default); the
  admin console's own session is 1 hour, fixed.
- **Microsoft Entra**: Password protection holds smart lockout (threshold 10, duration 60 s, growing with each lock).
- **Okta**: session lifetime and idle time in the sign-on policy; lockout in the password policy.
- **Synology DSM**: Security: Auto Block (attempts, window, expiry in days), Account Protection (trusted and untrusted
  clients), Login settings.
- **Nextcloud**: Admin > Security, brute-force protection.
- **Phones**: iOS Privacy & Security and Face ID & Passcode; Android Security & privacy.
- **Home photo apps**: Immich (System Settings: password login and OAuth on or off; sessions per device). PhotoPrism
  (every value an environment or config option needing a restart: session idle 7 d, longest 14 d, doubled with 2FA;
  login limit 10 per address, 3 an hour; 500 requests per address). Synology Photos (per-link password and expiry date;
  the admin limits sharing). Ente (per-user Security: passkeys, active sessions; per-link expiry presets 7 and 30 d, a
  device limit, downloads off).

Lessons taken: a setting sits with what it protects; it is shown in the app with its default beside it, not left in a
config file; most products ship these as fixed defaults and let few be changed. So: one Admin page, groups named for
what they protect, every value shown, a short list editable within bounds that only tighten today's defaults.

## The groups

Sign-in protection (lockouts, passwords, Sign in with Google); Sessions and confirming it's you; Ways in (invites,
phone links, passkeys); Join requests; Public links; Guest uploads; Flood protection (threads, bodies, decodes,
connections, the refused-requests log); Alerts (what tells the phone, and its budget); The public address (its watch).
A `Limit` (failures, window, lock) is one value shown as one sentence, never three rows.

## The mechanisms

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| A duration in words | `tagpup/core/durations.py` (new; imports nothing of services), used by the catalogue and by every service sentence; pages: `web/common/durations.js` (new). A sentence is made by one of them, never both | Integration | new |
| Every security value's key, group, label, unit and default | `tagpup/services/security_values.py` (the catalogue): each default a reference to the constant where it lives, never a number typed again. Nothing in services imports it but home_status. The values held in `tagpup/web/` (app.py THREADS, MOST_BODY, CONNECTIONS...; share_routes, oidc, responses, accounts_routes) come in a `Here`-like tuple built by activity_routes from those modules, app.py's through `current_app` as `_lifecycle()` is reached (services may not import web, tests/test_layers.py) | Integration | new |
| An editable value's current value, default and bounds | `tagpup/services/security_settings.py`, a leaf (imports only core): `file_in(data_folder)`, the place of the home this process serves set once at server start where alerts and accounts get theirs (`value()` with none set raises, never defaults), `value(name)`, `bounds(name)`, a private whole-file write; the editable constants deleted from their old modules (SP4a, SP4b) | Integration | new |
| The one write | `accounts.change_security_value(name, value, by)` (accounts imports alerts already, so the leaf cannot): bounds and cross-value rules asked through the leaf, the file written, then an account event (name, old, new, who) of what was written, then the phone told; the route calls only it | Integration | new |
| Reading at use time | every reader calls `security_settings.value(name)` when it acts; the file re-read when its mtime or size changed (the ceilings pattern, `resources.ceilings_read`) | Integration | new |
| A lowered cap reaching what is open | at use, never by an UPDATE: `accounts.session` takes a session's end as the least of its stored end, last seen + its lifetime and opened + the cap, each by today's values (`_expiry`, `_text`); an invite of the INVITE purpose is good until the lesser of its stored end and created + today's INVITE_LIFETIME. A PHONE_LINK row is never shortened or lengthened by this | Integration | new |
| The admin's read | `GET /api/activity/security` in `tagpup/web/activity_routes.py`, ADMIN in `auth.NEEDS` (the public door's capped session refused), `Cache-Control: no-store`; the reply says `may_edit` | Integration | new |
| The admin's write | `POST /api/activity/security/set` in activity_routes, gated as the public address's switch is (owner's answer Q3): ADMIN in `auth.NEEDS` (the public door's capped session refused), kept out of SIGNED_IN_MAY; at this PC its own browser's alone and at the private address the admin's (`_may_switch`, one gate for both routes, not a copy), who confirms first when not confirmed in the last 10 minutes (`accounts.unconfirmed`, 409 `confirm`); no THIS_PC_ONLY entry | Integration | new |
| The page | `web/workbench/admin-security.js` (+ `admin-security.css`), a fourth card in `PAGES` of `web/workbench/admin.js` with a `security` part in `home_status.overview`; rows from `settingRow` (settings-rows.js), as settings-here.js | Integration | new |
| Values a page states | the reply it already fetches: the invite and phone-link replies carry `expires_at` (accounts_routes.py:97, account_routes.py:113); the share sheet's choices and preselected default from the share reply (SP3a); a page or reply reached unsigned states no number (help.html, privacy.html, add-phone.html reworded) | Integration | existing replies |

The reply: `{"groups": [{"id", "title", "values": [{"key", "label", "value", "default", "unit": "seconds"|"days"|
"count"|"bytes"|"limit", "set_in": "code"|"security file", "editable": null|{"min", "max", "step"}}]}], "file",
"ignored": [...], "may_edit"}`, `set_in` in the vocabulary of `home_status._fixed`. Never in it: the ntfy server or
topic; the security file's full path at a remote door.

## What holds (sweeps and written-plan reviews, 2026-12-31)

- **No reader acts on an out-of-bounds value**: `value(name)` runs the same bounds and cross-value check as the write
  on every read; a hand-edited entry out of bounds, of the wrong type (bool, float, string) or unknown is ignored, the
  default holds, and it is listed in `ignored`; never clamped to the nearest bound. A cross-value rule broken by a hand
  edit puts every value of that rule back to its default. A file missing: every default. A file that becomes
  unreadable or not an object while the server runs: the last good values kept in the process, a logged warning, the
  phone told, a line on the page; at a start, every default (today's behaviour, since every default is a ceiling).
  Never `Unavailable`: a session check that refuses locks the owner out. A session check does not open the file each
  request (mtime and size).
- **Editable values only tighten** (owner's answer Q2): each one's ceiling is today's default; an alert budget's floor
  is above 0. A test per editable value that its max + 1 and min - 1 are refused.
- **Cross-value rules, asked in the one write and at each read**: SHORT_SESSION <= LONG_SESSION <= MOST_SESSION; a
  public link's default is finite and among EXPIRY_DAYS; a sharer's default link lifetime is the lesser of that default
  and SHARER_DAYS.
- **A lowered cap reaches what is open, a raised one what is used**: by the check at use above, a hand edit as surely
  as the page; the first request past a lowered end is 401; a raised length reaches a session at its next touch. Share
  links and drop links keep the end they were made with, and the page says so. A test that an outstanding phone link's
  end is unchanged by any change.
- **A change is told and kept**: the account event always kept; one phone alert per write, sent after the file is
  written, outside every per-kind budget (Back to default across twelve values cannot silence the next change); when the
  phone was not told, the page says so. The alert's sentence names no value and no setting (it goes to a third-party
  server). A test of a change after the budget is spent.
- **No accounts-file schema bump**: SCHEMA_VERSION stays 7; the event is a free-text kind through `_event`; nothing is
  stored in a session or invite row. The security file has a `version` key of its own.
- **Read at use, not import, for the editable values only**: the module-level sentences and copies that freeze an
  editable value become functions (accounts.py SIGN_IN sentences stating a session length or invite lifetime;
  share_links `make(days=DEFAULT_DAYS)` and share_routes.py:293; drop.py CLOSES and its kin; link_tokens SHARER_DAYS
  sentence); the cookie max-age (auth.py:726) reads `value()`. Sentences of fixed values (RECENT_SIGN_IN's "10
  minutes", HOW_LONG of the fixed EXPIRY_DAYS) are made from their constant once, at import, never typed; TAKEN_LIMIT and
  PASSCODE_LIMIT stay aliases.
- **One process a door**: every door is one server process; a second exists only in a hand-over or a sandbox, each
  reading the file of its own home. No CLI, indexer or job reads these values (Integration's grep, 2026-12-31).
- **Visitors are told only what they are told today**: no page or reply reached unsigned states a limit, a threshold, a
  session cap or a lifetime; a test over the unsigned replies and static pages keeps it.
- **A remote admin's read needs no extra confirm** (decided 2026-12-31, the security review's question): the defaults
  are in the public repository, an edit can only tighten them, and that session already sees every other admin page.

Fixed, shown only (security sweep, 2026-12-31): RECENT_SIGN_IN, PHONE_LINK_LIFETIME (it mints an admin passkey), the
EXPIRY_DAYS set, SHARER_MOST and SHARER_OPEN, CEREMONY_LIFETIME, SEEN_EVERY, EVENTS_KEPT (the evidence), PASS_SECONDS,
every `Limit`, MIN_PASSWORD, COST, DOOR_SIDE, PICTURE_SECONDS, KNOWN_KEPT, and every flood and decode value.

## Owner's questions (asked through the main session, 2026-12-31)

- **Q1, the file (a one-way choice)**: `security-settings.json` beside the accounts file (`security_settings.file_in`,
  as alerts.file_in), written only by `accounts.change_security_value` through `POST /api/activity/security/set`; no
  accounts-file version bump. Recommended: yes.
- **Q2, the editable list and bounds**, each only tightening (min to max, the max today's default): SHORT_SESSION 1 h to
  12 h; LONG_SESSION 1 d to 30 d; MOST_SESSION 7 d to 90 d; INVITE_LIFETIME 1 d to 7 d; a public link's default
  lifetime 1, 7 or 30 d [30 d]; SHARER_DAYS 1 to 30 d; a drop link's longest 1 to 30 d; MOST_FULL 50 to 500 a day;
  MOST_VIEWS 300 to 3,000 a day; MANY_PHOTOS_A_DAY 50 to 500; and the phone's alert budget, PER_HOUR 3 to 10 [5] and
  PER_DAY 10 to 40 [20] (more alerts loosen nothing). Everything else shown only. Recommended: as listed.
- **Q3, where a value is changed**: this PC's own browser only (as phone alerts are), or also the private door by an
  admin confirmed in the last 10 minutes (as the public-address switch is). Recommended: this PC only.

Owner's answers, 2026-12-31 (AskUserQuestion, verbatim): Q1 "Yes, new file (Recommended)"; Q2 "As listed
(Recommended)"; Q3 "Also private address"; Q4 "Yes (Recommended)". Q3 is not the recommendation: the write is gated as
the public-address switch is (the write's row above), and SP4a's scenario tests the private address both confirmed and
not.
- **Q4, a lowered cap**: ends open sessions and shortens outstanding invites at their next use (share and drop links
  keep their own end). Recommended: yes.

Decision for SP1, SP2, SP3a, SP3b: owner, 2026-12-31: "Show, some editable" (every value shown, grouped, read from its
one owner) and "Plan now, build after release".
Decision for SP4a, SP4b, SP4c: owner, 2026-12-31: "Show, some editable" (a short list changeable within bounds, stored
server-wide beside the accounts file); the list, bounds, file and door as the owner answers Q1 to Q4 above.

Steady-state writer: none in a library. A value changes only through `accounts.change_security_value`; every reader
asks `security_settings.value()` when it acts. One-offs: none.

## Cuts

Each within about 1,200 added lines; a unit touching web/ carries a changed `tests/*_in_a_browser.py` (1440x900 and
390x844); SP1, SP3a, SP4a and SP4b touch no web/ file. Files several units touch, so the order below is a stack:
activity_routes.py, auth.py, security.py, security_values.py (SP1, SP3a, SP4a, SP4b); accounts.py, share_links.py,
drop.py, link_tokens.py (SP3a, SP4a, SP4b); admin-security.js (SP2, SP4c); SPEC_TAGPUP_GUI.md,
integration-contracts.md, tests/owners.py (every unit). SP2 and SP3a may run side by side.

- **SP1, the catalogue and the read** (server only): `tagpup/core/durations.py`; `security_values.py` with every
  inventoried value in its group, defaults by reference, the web-held values through the tuple; `GET
  /api/activity/security`; the spec entry, the route-table test, a contract row; a scenario: the admin at this PC and at
  the private door reads every group, the public door's capped admin is refused; a renamed constant fails the catalogue's
  test.
- **SP2, the page** (after SP1): `admin-security.js` + css as the fourth card, the overview's `security` part, groups as
  sections, each value with its default and where it is set, read-only; `sign_in_events_days` and `looked_at_days` move
  out of `home_status._fixed` and settings-here.js FIXED to it, the Settings card's count follows; a browser test.
- **SP3a, server sentences from the value** (after SP1; needs dh-dv5 merged): every server sentence that states a
  security value made from its constant through `core.durations`; the share reply carries the lifetimes a link may take
  and its default, for the sheet; the tests that retype a number assert the sentence made from the value.
- **SP3b, page text from the value** (after SP3a): account.html, account.js, passkeys.js, confirm.js, users.js and
  signin.js show the server's sentence or the `expires_at` of the reply they fetch; share-sheet.js's choices and
  preselection from the share reply; help.html, privacy.html and add-phone.html reworded to state no number;
  `web/common/durations.js`; the unsigned-pages test; a browser test.
- **SP4a, the file and the sessions** (after SP3a): `security_settings.py`; `accounts.change_security_value`; `POST
  /api/activity/security/set` gated as the public address's switch (Q3); the event; the change alert outside the budget; SHORT_,
  LONG_ and MOST_SESSION and INVITE_LIFETIME editable, their constants deleted, the check at use; the catalogue's
  `editable`, `ignored` and `may_edit`; a scenario: change, refused out of bounds or at another door, read by the next
  request, at the private address asked to confirm then taken, a hand-edited file ignored entry by entry, a lowered cap ends an open session at its next request, a phone
  link unchanged.
- **SP4b, the links and the alarms** (after SP4a): the link default, SHARER_DAYS, the drop's longest, MOST_FULL,
  MOST_VIEWS, MANY_PHOTOS_A_DAY, PER_HOUR and PER_DAY editable, constants deleted, readers switched, the cross-value
  rules for links; a scenario: each read at use, the sheet's default follows the value, a lowered budget does not
  silence the change alert.
- **SP4c, the edit controls** (after SP4b and SP2): on the page each editable value a field with its bounds and its
  default, Back to default, the ignored entries said, the server's refusal shown, "the phone was not told" said;
  editable where `may_edit`, read-only elsewhere; a browser test.
