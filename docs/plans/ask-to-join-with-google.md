# Ask to join with Google: anyone may ask with their Google account; the admin lets them in or turns them away

Live count: the accounts file holds 2 people (1 with an email, 0 with a Google account bound), Google configured
(read-only, 2026-12-12). Domains: Integration (the sign-in routes, the identity add-on, the sign-in, welcome and Users
pages) and Data (the accounts file's schema). Every cut gets `tagpup-security-reviewer`.
Owner, 2026-12-12: "I would like to have people register with Google, if I preset them up cool, else they register in
with no access and would be turned away with a message unless I grant it to them (or deny)"; and yes to Continue with
Google on the invite's welcome page.
Status: design, owner approved; one cut.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| A request to join: a person made by a Google sign-in whose verified email no account has | `accounts.sign_in_with_oidc` (the one Google path), through `_add` | Data | new: the person is made with no grants, their Google account bound, `asked_at` set |
| Whether a person is asking (asked, never let in, not turned away) | `people.asked_at` (accounts file version 4, additive; version 4 also adds `people.may_share INTEGER NOT NULL DEFAULT 0`, whether the admin lets the person make public links, its checks and switch another thread's) | Data | new column; cleared by the admin's Let in, never by the person |
| Let in | the Users view's Asking to join list: a role in the libraries the admin picks (`set_grant`), then `asked_at` cleared, one write | Integration | existing `set_grant`, one new route `/api/accounts/let-in` |
| Turn away | `disable` (existing): the person stays, so asking again answers the turned-away sentence, not a new request; Let in undoes it in its one write | Data | existing |
| Remove a request | `remove_request` (`/api/accounts/remove-request`): one who asked and was not let in (asking or turned away), deleted with every row of theirs; asking again is a new request | Data | new (security review) |
| No library, no session | `_open_session`'s callers refuse a non-admin with no grant: `WAITING` while asking, `NO_ACCESS` otherwise | Data | new rule in the one place every way in ends |
| The invite's welcome page: Continue with Google | `POST /api/signin/oidc/<provider>/start`, the welcome page's form with the token in its body and the door's own Origin (a GET naming an invite is refused): the callback binds that Google account and its verified email to the invited person and spends the invite | Integration | new; the invite is the authority, so the Google email need not match one the admin typed |

Rules:
- A request is made only at a remote door, only for a verified Google email, only when Google is configured. At most
  `ASKING_LIMIT` (20) people asking at once; past it the sentence says the admin is not taking requests now. The
  address limits of sign-in count each attempt as today.
- The request keeps the email, the name Google gives (`name` scope added to `openid email`; the display name, editable
  by the admin) and Google's `sub`. A login is made from the email's local part, made unique. No password, no passkey.
- The asker sees one sentence on the sign-in page: "Thanks, you've asked to join. The admin will let you in." Again
  until let in. Turned away: "The admin hasn't let this account in." Neither opens a session or says more.
- The Users view lists the people asking first, each with their email, when they asked, and Let in (libraries and a
  role, viewer by default) or Turn away. The rail's Users button shows their count.
- A person the admin made with no library (as today) is answered `NO_ACCESS` at sign-in rather than an empty app.
- The privacy page says that asking to join keeps your name and Google email, while you ask and if turned away, until
  the admin removes them (Remove); let in, they are your account's. A role granted one who asks ends their asking.
- Events: `asked to join`, `let in` (libraries and role), `turned away` (disable's own), `request removed` (the email's
  domain only).

Steady-state writer: a stranger's Google sign-in at a remote door makes the request; the admin's Let in or Turn away
settles it; nothing is automatic and no command is run.

Failure modes: two sign-ins of one new Google account at once make one request (the email is UNIQUE; the second reads
the first's row); a request made while the admin lets someone else in changes nothing of theirs; the admin lets in a
person who was turned away by Enable (re-invite) as today; a stranger filling the list hits ASKING_LIMIT and the
address limits; the invite link with Google spent by two browsers at once lets in one (the invite's `used_at` is set in
the same write).
