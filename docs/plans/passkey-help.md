# Passkey help: a passkey that will not save is explained on /help, and every passkey page links to it
Status: planned 2026-12-21 (owner's decision, 2026-12-20); one unit, PH1; no route, no reply shape, no page's
classification changes
Live count: the pages that make or use a passkey are the four that import `web/common/passkey.js` (sign-in
`web/signin/index.html`, `welcome.html`, `passkeys.html`, `add-phone.html`), plus `help.html`: five static pages
change (counted at c49d85cba, 2026-12-21). The instance: the owner's own phone, 2026-12-20, would not save a passkey
from the add-a-phone link until Android's Preferred service was changed (another password manager was set; Chrome
offered only another device, NFC or USB).
Domains: Integration and apps (the door's pages, `web/signin/`, and the help at every door); no other domain's file.

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
|---|---|---|---|
| the passkey FAQ: why, the fix on Android and iPhone, the test, a fresh link, one address one passkey | `web/signin/help.html`, a "Passkeys" section, entry `id="passkey-will-not-save"` | Integration | existing page (VH1, e73a831a2), new section |
| /help at every door | `tagpup/web/app.py` `_page_routes` (VH1) | Integration | existing, unchanged |
| the "Having trouble with a passkey?" link | static HTML on each of the four passkey pages, `href="help#passkey-will-not-save"` | Integration | new anchor, no script |

Decision for PH1: owner, 2026-12-20: "this should also go into the faq, and perhaps a little link to note if user is having problems."

## What PH1 builds (one unit, one branch, about 200 lines with tests)
1. **The entry** "My passkey will not save" (`id="passkey-will-not-save"`, stable once shipped: it is the links'
   contract, as `video-will-not-play`; the help's comment naming the linking pages lists the four), in a "Passkeys"
   section (`h2 id="passkeys"`, entries `h3`, as Video) written so more entries follow:
   - Why: the device has no passkey service turned on; or a password manager is set as the phone's service that keeps
     no passkeys, so the browser offers only "another device", NFC or a USB key; or the link opened in a camera's or
     app's own viewer, which cannot make a passkey.
   - Android: Settings > Passwords, passkeys & accounts (named a little differently by some phone makers: search
     Settings for "passkeys") > Preferred service = Google Password Manager; Chrome signed in to the Google account; a
     screen lock (PIN, pattern or fingerprint) set. Open the link in Chrome, not the camera's viewer.
   - iPhone or iPad: iCloud Keychain (Passwords) on in Settings, a passcode set; open the link in Safari.
   - Test the device at `https://webauthn.io` (Register, then Authenticate): when it fails there, the device is the
     problem, not TagPup.
   - Then: a phone link (Add a phone) works once for 10 minutes, so make a fresh one on My account at the private
     address; an invite link: ask the admin for a new one; on Your passkeys or the sign-in page: try again.
   - One line: a passkey works only at the address it was made on; the private address and the public address each need
     their own (Add a phone on My account, at the private address, makes the public address's).
   Worded true at every door: at this PC's door nobody signs in, and the entry still reads as help, not an instruction
   that fails there.
2. **The link** "Having trouble with a passkey?" on `index.html`, `welcome.html`, `passkeys.html` and `add-phone.html`:
   `href="help#passkey-will-not-save"` (relative, the door pages' convention: they answer at the root of the remote
   doors), `target="_blank" rel="noopener noreferrer"` (a tap must not leave a one-time link's page or its token),
   small (the page's existing note style, no new colour or corner), static and always shown: the page that hides its
   passkey button because the browser has no passkeys (a camera's viewer) is exactly where the link is needed.
3. **The scenarios**: the add-phone browser test (I60) at a phone's width finds the link within the screen and
   following it lands on the entry; `tests/test_the_remote_door.py`'s help scenario (VH1) asserts the entry at every
   door, and a scenario that each of the four pages' `help#<id>` links names an id `help.html` holds.

## How it fails
- A device with no passkeys at all (the camera's in-app viewer, `passkeysWork()` false): the button stays hidden as
  today; the link shows; the entry's first cause names this case.
- A one-time link's page (add-phone, welcome) and the trouble link tapped: a new tab; the page and its token stay.
- An id renamed later: the scenario that every `help#<id>` link names an id `help.html` holds fails.
- At this PC's door `/help` holds the entry too; the four pages answer only at the remote doors, unchanged.
- `webauthn.io` is a third party: a link the person chooses, `rel="noopener noreferrer"`, nothing sent but the visit;
  never loaded by the page itself (the remote door's CSP is unchanged).
- An update while a tab is open: the pages are sent no-store, the id never changes.

The owner's scenario: a family member's phone (or the owner's) will not save a passkey from the add-a-phone link;
they tap "Having trouble with a passkey?", read why, change Android's Preferred service to Google Password Manager,
ask for a fresh link and the passkey saves.

Steady-state writer: none (static pages).
One-offs: none.
Cuts: PH1 alone. Stays out of the library grid (#5637's files) and every `web/tagpup/` file.
