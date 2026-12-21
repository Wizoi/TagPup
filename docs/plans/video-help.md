# Video help: a clip that will not play says "Why won't this play?", and the Help page at every door explains why and how to fix it
Status: planned 2026-12-20 (owner's decision); swept by the Media, Views and Integration owners, then reviewed by
Integration (1 wrong, folded in: the phone plays no copy) and security (3 lows, nothing blocks) 2026-12-20
Live count: 35 of the 40 newest clips of photo_index are Pixel 8 Pro HEVC (counted 2026-12-20 by the main session,
docs/plans/hevc-playable-copy.md); the owner's own Chrome failed on one with hardware video decode off (#5489,
DECISIONS 2026-12-20). How many of the library's 2,934 clips are HEVC is not in the index (no codec column).
Domains: Integration (the Help page, its route at every door); Media (the desktop video panel's link); Views (the phone
page's link). Integration reviews the seams.

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
|---|---|---|---|
| "this clip is HEVC, a copy plays" | `tagpup.files.convertible.plays_from_a_copy`, surfaced as `copy` in GET /api/clip/convert-plan (`tagpup/services/photos.py`) | Media | existing: reuse, no new field, no canPlayType, no page-side codec rule |
| the panel's HEVC sentence | `convertible.py` (the HEVC sentence, DECISIONS 2026-12-20) | Media | existing: unchanged; the Help page does not re-spell it |
| the video FAQ: entries, fix steps | `web/signin/help.html`, a "Video" section, entry `id="video-will-not-play"` | Integration | existing page, new section |
| /help at every door | `tagpup/web/app.py` `_page_routes`: `/help` and `/signin/<name>.css` leave the `REMOTE_DOOR`-only branch | Integration | existing route, now at the local door too |
| the desktop link | `web/tagpup/clip-convert.js` `draw()` toggles one anchor in the clip actions row (`web/tagpup/index.html`) | Media | new anchor, existing draw |
| the phone link | `web/tagpup/mobile-photo.js` (its clip error and a picture that never draws ask the same convert-plan) | Views | new anchor, existing problem line |

Decision for VH1: owner, 2026-12-20: "start some sort of video FAQ and add this in there with the fix steps, and a link to it if the video fails to play in future" (DECISIONS 2026-12-20)

## What VH1 builds (one unit, one branch, about 400 lines)
1. **The Help page at every door.** `/help` today is served only at the remote doors (`app.py` registers `SIGNIN_PAGES`
   inside `if DOOR == REMOTE_DOOR`); at this PC's door it is a 404. Only `/help` and `/signin/<name>.css` (its style)
   move out of that branch, in an OPEN row of their own in `tests/test_every_route_answers_this_pc_or_says_why.py`
   ("the door's help, the same text for everyone; no photo, path or name"). `/about`, `/privacy` and `/terms` stay at
   the remote doors: at this PC's door their words are false (invitation only, a Sign in button, usage recorded), so the
   help's footer drops its About / Privacy / Terms links. The remote doors already hold `/help` and
   `/signin/<name>.css` PUBLIC (`auth.py`); nothing changes there. Every link on the page answers at every door: the
   "<- Sign in" header link and the closing "Sign in" link point at `signin`, which this PC's door does not have, so
   they become `href="./"` (relative, the pages' convention; `/` at a remote door sends a stranger to sign in), and
   `tests/test_the_remote_door.py`'s every-link scenario (`:599-611`, which builds `"/" + name`) learns `./` and is
   extended to this PC's door for `/help`. Static HTML, no inline script (the remote door's CSP).
2. **The video FAQ, first entry** ("Why won't this video play?", `id="video-will-not-play"`, an id kept stable once
   shipped: it is the link's contract), in a "Video" section written so more entries follow:
   - Why: Chrome has no software HEVC (H.265) decoder (patent licensing), so it shows an HEVC picture only through the
     graphics card's hardware decoder; H.264 has a software decoder and always plays. Often the sound plays and the
     picture stays black.
   - How to check: open `chrome://gpu` and read the "Video Decode" line: "Hardware accelerated" is good; "Software only.
     Hardware acceleration disabled" is the problem.
   - The fix: Chrome Settings > System > "Use graphics acceleration when available" on, then Relaunch. If `chrome://gpu`
     still says disabled, read its "Problems Detected" section; a blocklisted driver is fixed by updating the graphics
     driver.
   - The fallback: if you are the admin, "Make a playable copy" on the video's panel on the PC's page: the copy, kept
     outside the photo folders, plays on that page (the phone page plays the original only); the original stays as it
     is (DECISIONS 2026-12-20, docs/plans/hevc-playable-copy.md).
3. **The link "Why won't this play?"**, `href="/help#video-will-not-play"`, `target="_blank" rel="noopener noreferrer"`
   (as the phone's Location link), on both pages, only where the entry applies. The href is a literal and absolute on
   purpose: `/help` answers at the root of every door, never under a library prefix; nothing from a reply enters it.
   - Desktop: an anchor in the clip actions row beside `#btn-clip-copy`, shown by `clip-convert.js` `draw()` when the
     convert-plan said `copy: true` and no copy plays (`offerCopy`'s offer arm and its NO_IDENTITY refusal arm, admin or
     not: the anchor carries no `data-needs`, or `me.js` hides it from a viewer), hidden when the copy plays (`mainVideo.dataset.copy`, as the button) and when another photo is shown. Never
     for GONE, AWAY, a 409, UNREAD or a REENCODE plan: those never reach `offerCopy`. The status line stays text-only.
   - Phone: today `mobile-photo.js` says "This clip will not play here. Play it on the PC." on an `error` and says
     nothing when the picture never draws (sound, a black poster: Chrome without hardware decode). On either (the
     `error`, or `loadeddata` with `videoWidth === 0` and no `error`, the guard the desktop's `pictureMissing` keeps)
     it asks the same convert-plan through `api.fetch` (as `media.js` `sayWhatItNeeds` reads `res.ok` and `body.copy`),
     once per clip shown (keyed by the clip's route, so a swipe back and forth does not ask again: each ask is one
     ffprobe); when it says `copy: true` the problem line carries the link. A refusal, an error or any other reply:
     the sentence alone, as today.

## How it fails
- A clip that fails for a reason that is not HEVC (file gone, share away, a REENCODE codec, damaged): no link, on both
  pages; the browser test's negative clip proves it.
- A playable copy already made: on the PC's page the copy plays, no can't-play state, no link; the copy gone from the
  cache later brings the offer and the link back (the C13 test's second case). The phone page never plays a copy (it
  asks the original), so there the link still shows after a copy is made; the help's fallback says the copy plays on
  the PC's page. A phone that plays the copy is a later cut of the HEVC plan, the owner's call.
- A viewer (not admin): the link shows, the entry leads with the Chrome fix; the copy paragraph says it is the admin's.
- The phone: the convert-plan ask refused or failing (a phone on the LAN at this PC's door gets a 403: `/api/clip` is
  this PC's only there, as `/api/video-file` already is): the old sentence, no link, nothing worse than today. A
  picture slow to arrive on a slow share is not "missing": the `videoWidth === 0` ask waits for `loadeddata` with no
  error, as the desktop. From a home-screen phone app the new tab opens the system browser without the session: `/help`
  is PUBLIC, so it still answers (not a bug to fix).
- Each door: /help answers 200 at this PC's door (8090), the private door (8091) and the public door (8092), signed out
  and signed in, and every link and style on it answers at that door.
- A page opened while signed out at a remote door: PUBLIC, the same text; nothing from the URL is echoed.
- An update while a tab is open: `send()` reads the file each request with no-store; the anchor id never changes.

The owner's scenario: a clip will not play; the panel says so with a link "Why won't this play?"; the help explains,
and turning on graphics acceleration and relaunching makes it play.

Steady-state writer: none (a static page and a link drawn from the existing convert-plan reply).
One-offs: none.
Cuts: VH1 alone (about 400 lines with tests; the link must not ship before /help answers at this PC's door, so the route
and the links merge together). Stays out of the library grid (#5637's files: grid.js, vgrid.js, library-source.js,
library-view.js, photo.js and the rest of the grid).
