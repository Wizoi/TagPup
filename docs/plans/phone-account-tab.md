# The phone's bar: My account a tab, Review left to the desktop
Status: planned 2026-12-20, one unit (P1).
Live count (2026-12-20, read-only, by the orchestrator): the home's accounts file holds 4 people, 2 passkeys and 2
sessions (1 at the public door, 1 at the private door); data/gather/gather.db holds 6 gatherings with 165 candidates
pending, which stay reviewable on the desktop's gathering view.
Domains: Views (the phone page, web/tagpup/mobile-*); Integration reviews the seams (/account reached from the phone,
the doors, any route left with no page caller).

What the owner can do afterwards: on the phone, signed in at either door, a My account tab in the bottom bar opens
/account (name and email, password, passkeys, sessions, sign out), and Back returns to the screen the tab was pressed
on. The phone page no longer has a Review tab or screen: a gathering is reviewed on the desktop.

Decision for P1: owner, 2026-12-20: the Review tab: "works better on desktop"; My account: "Tab in the bottom bar";
not part of it: "Do not start redesign of users/status and such until I give the go".

| Mechanism | The ONE place it lives | Its owner | New or existing |
| who is signed in, the account's address, Back from it | web/common/me.js (`whoIsSignedIn`, `ACCOUNT_ADDRESS`, `openingAccountFrom`) | Integration | existing: reuse |
| the bar of tabs, which tab is lit, hidden over a full screen | web/tagpup/mobile-tabs.js | Views | existing: one tab added, one removed |
| the phone's way to the account | mobile-account.js: the tab, replacing the picture at the top of Albums (Today when Albums are hidden) | Views | existing: moved |
| a gathering reviewed | the desktop's gathering view (web/tagpup/gathering-*.js, web/common/gather-decide.js) | Views | existing: unchanged |

Decided here (reversible, by the main session's orchestrator): the tab replaces the picture at the top of Albums, so
the account has one way in on the phone (the owner moved it off the bar to that picture on 2026-12-13; the 2026-12-20
answer puts it back on the bar). The tab is shown only while someone is signed in, as the picture was: at this PC's own
door there is no account and no /account, so no tab there.

Steady-state writer: none; no data is written or changed. One-offs: none.

Not part of it: a Status link on the phone's page (#5576, open, the owner decides); the admin screens' redesign study.

## How it fails, and the owner's scenario
- Rapid taps: two quick taps on My account open /account once, and Back returns to the screen in one step; quick taps
  across tabs add one step per change of tab, as today.
- A page open at the private door (an admin, a family member) and at the public door (the capped admin): the tab shows
  for anyone signed in; /account answers at both doors (at the public door it already says a passkey is added at the
  private address).
- A phone at this PC's own door (or a narrow window there): nobody is signed in, /account does not exist, no tab.
- An update while working: a phone whose history holds the Review screen (left open before the update, then Back or a
  reload) opens a screen that exists (the bar's first), never a blank page; a gathering half reviewed loses nothing (each
  decision was sent as it was pressed).
- /api/me not answered yet, or failing: no tab until it says who is signed in (as the picture did).

## Cuts
1. **P1, the phone's bar** (Views; ~200 lines added, ~1,300 removed: mobile-review.js, mobile-review-sends.js,
   mobile-review-picture.js, the Review section of mobile.html, its state, its css, its frontend scenario (V54) and the
   phone-only replies test and fixture if nothing else reads them). The browser scenario of the bar on the phone.
   Reviewers: `tagpup-owner-views-ai`, `tagpup-owner-integration`.
