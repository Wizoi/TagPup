# Passkeys and Google sign-in: family sign in at the remote door with Face ID, a fingerprint or their Google account, with no password

Live count: the accounts file holds 2 people (1 with an email, 2 with a password), 8 sessions (read-only, 2026-12-12).
Domains: Integration (the remote door's sign-in routes, the identity add-ons, the pages) and Data (the accounts file's
schema); integration reviews the seams. Every cut gets `tagpup-security-reviewer`.
Owner, 2026-12-12: "Yeah and add Google" after the research reply: passkeys first, then one OIDC add-on with Google as
its first provider; Microsoft by settings only; no Apple, Facebook, GitHub or email links.
Status: design; nothing built.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Who may sign in, sessions, events, the sign-in limits | `tagpup/services/accounts.py` | Data | existing: every new way in ends in its `_open_session` and its limits |
| The accounts file's tables and its version (1 to 2: `passkeys`, `ceremonies`) | `tagpup/store/accounts.py` | Data | existing; the upgrade is additive, made by the remote door's start (one write), and read() then asks for 2 |
| A pending ceremony (a passkey challenge; an OIDC state, nonce and PKCE verifier), one use, five minutes | `ceremonies` table, through `services/accounts.py` | Data | new; shared by both cuts, so a restart or a second process loses nothing |
| WebAuthn: options, attestation and assertion checked | `tagpup/services/passkeys.py` over `webauthn` (py_webauthn, Duo Labs; pinned major in requirements.txt) | Integration | new; never our own CBOR or COSE |
| The relying party: its id is the remote name without its port, its origins every `TAGPUP_REMOTE_HOSTS` entry | read from the door's configured names, never from a request's Host | Integration | new |
| OpenID Connect: discovery, the start URL, the code exchange, the ID token checked | `tagpup/web/identity/oidc.py` | Integration | new; a provider is configured by the admin on this PC (the Users view, local door only): its client id and secret, kept in a file of their own beside the accounts file (`data/accounts/sign-in-providers.json`), the secret write-only (no reply or log ever carries it); google alone has a known issuer and no other is offered (microsoft dropped unused, live 0). Owner 2026-12-12: the environment does not reach an installed server reliably, so no environment values |
| Who a verified email is | `accounts.person_by_identity(email=)`, case-folded, the admin's account only | Data | existing; never an account made, a role granted or a library opened |
| An account's email, which Google matches | the Users view, `/api/accounts/email` (admin), and the person's own My account, `/api/account/details` (built 2026-12-12: their password asked, their other sessions ended, its event naming the old and the new address) | Integration | new: today email is set when an account is added and on My account |
| The sign-in, welcome and the signed-in person's passkey pages | `web/signin/`, the rail's menu beside Sign out | Integration | existing pages |

Rules:
- A passkey asks for user verification (Face ID, fingerprint, PIN) and is discoverable; sign-in sends no
  `allowCredentials`, so no login is typed. The sign count is checked when the authenticator keeps one (synced passkeys
  send 0). A passkey of a disabled person, or a credential not in the table, fails with `accounts.FAILED`'s sentence and
  counts against the address limit.
- An invite can be accepted with a passkey instead of a password; the person then has no password (`password_hash`
  already nullable). A password stays a way in for whoever set one.
- Google: code flow with PKCE (S256), state bound to a short `__Host-` cookie, nonce in the token, `iss`, `aud`,
  `exp`, signature against the provider's published keys, `email_verified` true. Scopes `openid email` only. An email
  that matches no account answers one sentence on the sign-in page: ask for an invite. The client secret is pasted once on this PC, kept only in that file, never in the repository, the accounts file, a reply or a log.
- Both end in the core's session cookie: revocation, roles, grants and the event list work the same however a person
  came in. Events: `passkey-added`, `passkey-removed`, `signed-in` with `detail` naming the way in.
- Remote door only. The local door signs no one in, as today.

Steady-state writer: the person adds or removes their own passkeys from the rail's menu; the admin sets an email in
the Users view, and the person their own on My account (a self-set email is a way in once Google matches it, so setting
one asks the password and ends their other sessions, and the Users view's events name each address set; a passkey-only
person, who has no password, needs a passkey's check there before this cut lets them change it); nothing is automatic
and no command is run.
One-offs: none.

Cuts:
1. **Passkeys** (Integration with Data; about 900 lines): schema 2 and its upgrade, `ceremonies`, `services/passkeys.py`,
   the routes (register options and register for the signed-in person, sign-in options and sign-in, the welcome
   page's passkey path, list and remove own), the pages, the scenario tests (a phone's passkey signs in, a disabled
   person's fails, a replayed challenge fails, an origin of another host fails, two tabs' ceremonies at once).
2. **OIDC add-on, Google first** (Integration; about 700 lines): `identity/oidc.py`, the start and callback routes
   (`/api/signin/oidc/<provider>/start`, `/api/signin/oidc/<provider>/callback`), the sign-in page's "Continue with
   Google", the Users view's email, tests against a fake provider (a forged token, a wrong audience, an expired token,
   a reused state, a state from another browser, an unverified email, an unknown email). Waits for the owner's
   Google client (redirect URIs on the remote name, with and without :8443).
