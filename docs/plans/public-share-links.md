# Public share links: anyone holding a link sees one collection's photos, and nothing else of the library
Status: a proposal, waiting on the owner's answers (owner request, 2026-12-12). Nothing is built until he agrees.
Builds on: personal collections (the collections thread; one library each, private to their owner, folders live) and
[logins-roles-and-public-access.md](logins-roles-and-public-access.md) (the doors, `auth.NEEDS`, the public door 8092
behind Tailscale Funnel at the home's public name). That plan left "guests and public links" to "its own plan": this is it.
Live count: not a data feature. Links today: 0. Collections today: 0 (not built yet).
Domains: Integration (a new route family at the public door, `NEEDS`, the hardening headers); Views (which photos a link
holds, the hidden tag); Files (the stripped copy of a photo and a clip). Data: one table in the home's collections file.
The security reviewer (`.claude/agents/tagpup-security-reviewer.md`) reviews the design and every cut.

## In one screen

- **A link shows a frozen copy of a collection.** When you make it, TagPup records which photos the collection holds at
  that moment. A photo added to a live folder later does not appear until you press **Update link** ("12 new photos
  since you shared"). It does shrink on its own: a photo deleted, hidden, or taken out of the collection disappears.
- **What a stranger gets is a picture, not a file.** Every image is re-encoded on this PC, at most 2048 px on its long
  side, with no EXIF, GPS, XMP, IPTC or JPEG comment, no file name, no path, no tags, no people's names. Captions and
  dates are off unless you tick them. Downloads are off unless you tick them, and then give the same stripped picture,
  never the original file.
- **The link is the key.** 192 random bits, stored only as a hash. It can expire (default 30 days), be revoked at once,
  and carry an optional passcode. Image addresses are per link, so a copied image address dies with the link.
- **Only the admin makes links** at first. The admin sees every live link in the home on one page and can revoke any.
- **One small new route family, `/s/`, served only at the public door** (and at this PC, to preview). It never names a
  library, never takes a photo id, and is the only thing at the public door a stranger can reach besides sign-in.
- **Search engines and link previews are kept out**: `noindex` everywhere, `robots.txt` disallows `/s/`, and a link
  pasted into a chat shows the TagPup pup, not one of the photos.

## How others do it, and what TagPup takes

Read 2026-12-12.

| App | What a link shows | Metadata | Controls | What TagPup takes |
|---|---|---|---|---|
| **Google Photos** | A shared album by link; with Collaborate on, anyone with the link can add photos | A sharing setting can hide location from people you share with | Link sharing on or off; turning it off and on again makes a new link and kills the old | Revoke means the old link is dead; a fresh link is a new token. Never "collaborate" by link. Its 2019 lesson: image URLs that outlived the album. |
| **iCloud shared albums, public website** | An album, as a web page at icloud.com/sharedalbum | Location and most metadata removed; photos around 2048 px, video 720p (reported by users; Apple documents only the toggle) | Public Website on or off; deleting the album removes the site | The 2048 px stripped copy as the default; off the web when the album goes. |
| **Immich** | A shared link to an album or a pick of photos | "Show metadata" off strips it, including dates | Expiry, password, allow download, show metadata, a description | Expiry, passcode, allow download, show dates as the link's few options. |

None of the three keeps a link growing invisibly from a folder: an album is changed by a person on purpose. That is why
a TagPup link is frozen and updated by a press (decision 2).

## The threat model

Who attacks: anyone on the internet who finds or guesses a link; a person a link was sent to who forwards it; a chat
app's preview server; a search engine; a scanner hammering the Funnel name. What they must never get: a photo not in the
link, anything about the library (its name, folders, paths, tags, people), a photo's location, the original file, or a
foothold on the signed-in app.

| Attack | The defence | Its guard (a test, in the cut that builds it) |
|---|---|---|
| Guess a link | 32 bytes of HMAC-SHA256 of the link's id and made_at under the home's secret (32 random bytes in `collections/share-links.key`, made by the first make), base64url; stored as its SHA-256, which is still the lookup. Not "SHA-256 only": the address is recomputable by whoever holds the home's secret file and the collections file (decision B-1 below) | the token's length and alphabet; the collections file holds no token; the key gone, the address is refused, never a wrong one |
| Try many links | An unknown token answers 404 like any other path; 30 unknown tokens from one address in 10 minutes refuse that address for 15 minutes (the sign-in limits' code, `services/accounts.py`) | the 31st try is refused |
| Brute-force a passcode | 5 wrong passcodes for one link in 15 minutes lock that link's passcode for 15 minutes, for everyone; 20 from one address refuse the address. Passcode stored as scrypt, as passwords are. Right passcode gives a cookie for that link only (`__Host-tagpup-s`, `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/s/`, 24 hours) | the 6th try is refused even when right |
| Reach another photo | No route under `/s/` takes a photo id, a path or a library. Each picture is `/s/<token>/i/<n>`: `n` is the item's place in the link's frozen list. The server looks up the link, then item `n`, then that photo's file: nothing a request says can name anything else | a request for `n` past the end, a photo id, `..`, and another link's `n` all answer 404 |
| Reach the app | `/s/` is a blueprint with no access to the library routes; at the public door `NEEDS` gives `/s/...` the need `public`, and nothing else new is public. The page loads its own `share.js` and `share.css` and the door's `common/` theme, never `api.js` | `test_every_route_is_classified_for_roles` lists the new rules; a link's page fetches nothing outside `/s/` and `/common/` |
| Read the location or names inside a picture | Every picture is re-encoded from pixels with no metadata at all. **Today's smaller copy (`files/images.smaller_copy`) is not enough: checked 2026-12-12 with a made-up JPEG, it drops EXIF and XMP but carries the JPEG comment (COM) through**, and a comment can hold a name. The link's copy passes an explicit empty set and is checked for any APP1, APP13 or COM segment | the test feeds a JPEG carrying EXIF GPS, XMP, IPTC and a comment, and finds none of them in the answer |
| Read the location inside a clip | A clip is offered as a copy made by ffmpeg with `-map_metadata -1 -map_chapters -1` and no `udta`, at most 1080p, made when the link is made and kept in the cache. A clip that cannot be made so is left out of the link, and the Share dialog says how many | the test reads the copy's boxes: no `©xyz`, no `udta` |
| Read what a name or caption reveals | Off by default: no file name (a download is called `<link title> 007.jpg`), no folder, no tag, no people. Captions and Date Taken only if the sharer ticked them, read at serve time | the page's JSON holds no key the options did not allow |
| A photo becomes private after sharing | Every answer asks again: a photo now carrying the hidden tag, deleted, or out of the collection answers 404 and drops from the page | hide a shared photo: the link no longer serves it |
| A forwarded link | Expiry (1 day, 7 days, 30 days default, or never), revoke at once, and Update link which keeps the address. Revoke drops the in-memory map at once, as a session's sign-out does | an expired or revoked link's pictures answer 410 the next request |
| A copied image address | The address contains the link's token, so it dies with the link; answers carry `Cache-Control: private, max-age=3600` so no shared cache keeps them | an image address after revoke answers 410 |
| Search engines | `X-Robots-Tag: noindex, nofollow, noimageindex` on every `/s/` answer and `<meta name="robots">` on the page; `/robots.txt` at the public door disallows everything but the door pages | the headers on each answer |
| Link previews (Messages, WhatsApp) | The page's Open Graph card is the TagPup pup and "Photos shared with you", never a photo or the link's title unless the sharer ticks "show title in previews". A preview server fetching the page cannot read a passcode-protected link at all | the page's `og:image` is the pup |
| The token leaking from the page | `Referrer-Policy: no-referrer` (already on the remote door's answers), no third-party anything, the token never logged: the slow-request log writes `/s/<hidden>` | the log line holds no token |
| A crowd of strangers | Pictures are made once per link and cached (the thumbnail cache's folder, keyed by link and item), so a hundred views read the share once; a link answers at most 30 pictures a second to one address | the second view reads no photo file |
| The admin's cookie at the public door | Unchanged: the public door already refuses an admin's session, and `/s/` needs no session at all | existing |

## Key decisions (for the owner)

1. **Who can make a public link.** Proposed: the admin only at first; a contributor or viewer can make and keep a
   collection, but the Share button says "Ask the admin to share this". A per-person "may share publicly" switch can come
   later if family ask. *Alternative:* contributors too.
2. **A live folder in a shared collection.** Proposed: **frozen at sharing, updated by a press**. The link holds the
   photos the collection held when it was made; the collection page shows "12 new photos since you shared" with
   **Update link**, which keeps the same address. Removals and newly hidden photos always drop at once. Why: you look
   at what you share before strangers do; a photo dropped into a folder next month, perhaps one you would never share,
   should not reach the internet with nobody looking. *Alternative:* a "keep adding new photos" tick, off by default.
3. **Downloads.** Proposed: off by default; on gives the stripped picture at up to 2048 px (a ZIP of all of them for
   "Download all"). Originals are never offered by a public link: an original carries its location. *Alternative:*
   "full size, metadata removed" as a third choice.
4. **Default expiry.** Proposed: 30 days, with 1 day, 7 days and Never offered; Never asks once more.
5. **Clips.** Proposed: included as stripped 1080p copies made when the link is made. *Alternative:* photos only in
   the first version.

### Decided by the main session, 2026-12-12 (each can be flipped)

- **B-1, the address again.** The admin who made a live link may see its address any time: the Share sheet asks
  `GET /api/shares/address` (admin-only, never in `link` of `/api/collections/photos`, never logged). No new column:
  the token is derived (the "Guess a link" row), Revoke and a new link give a new id and so a new address, Update link
  keeps it. *To flip:* make tokens random again in `share_links.make` and drop the route; links made since stay
  addressable until revoked.
- **B-2, one live link a collection.** Make link on a collection that has a live link is refused (409), checked in
  the same write as the insert, so two tabs at once make one; the sheet shows the one there is. *To flip:* drop the
  check in `share_links.make`.
- **B-3, the public name is declared.** `TAGPUP_PUBLIC_HOST` names the public door; unset, Make link gives the path and
  says why. Never guessed from `TAGPUP_REMOTE_HOSTS`.

## The viewer (mockups alongside)

`/s/<token>` is a page of its own in the door's colours, built after Google Photos' and iCloud's shared albums (as built 2026-12-12): a slim gold strip with the TagPup mark, the title large, one line with the count and "Shared by" the sharer's display name (or "Shared from TagPup"), Slideshow beside the title (below it on a phone), then a justified grid that fills the width with each photo at its own shape (rows about 240 px, 130 on a phone; each shape read from the photo's upright grid picture, never from stored sizes). One to three photos are shown large and centred. A tap opens a lightbox on black: the photo fitted, "3 / 24", arrows and keys on a desktop, swipe on a phone, a slideshow fading every 4 s. The passcode and ended screens are one centred card with the pup and nothing else. No date range (the dates option is not offered), no sign-in link, no library name, no menu.

In the app: the collection's menu gets **Share publicly** (the slot the collections thread keeps), a sheet with the
link, Copy, the options of decisions 3 to 5 plus "show captions", "show my name" and an optional passcode, and the
admin's **Public links** list (Workbench, beside Users): each link's collection, who made it, its photo count, views,
last opened, expiry, and Revoke.

## Where each piece lives

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Which photos a collection holds now | `collections.photo_ids` (the collections thread) | Views | new there; the link only calls it |
| A link: make, update, revoke, look up by token, the limits | `tagpup/services/share_links.py`, its rows in the home's collections file via `tagpup/store/db.py` | Data | new |
| A stripped picture and a stripped clip | `tagpup/files/images.py` (a `public_copy` beside `smaller_copy`), the clip's through `tagpup/core/processes.py` | Files, Media | new function in existing modules |
| The `/s/` routes and their headers | `tagpup/web/share_routes.py`, classified in `auth.NEEDS`; registered only at the public door and this PC's | Integration | new |
| The admin's links list and Share sheet | `tagpup/web/workbench_routes.py` (admin), the collection page's module | Integration | existing pages |
| The viewer | `web/share/` (`index.html`, `share.js`, `share.css`), the door's `common/` theme | Integration | new |

Data: `shares` (id, token_hash, collection_id, made_by, made_at, expires_at, revoked_at, passcode_hash, options as
columns: download, captions, dates, show_name, clips; title, updated_at) and `share_items` (share_id, n, photo_id, document_id: the photo's as its row held it (a rename keeps it, a restored library's other photo has another), so a restored library cannot put another photo behind an item),
in the home's collections file beside the collections. Deleting a collection revokes its links.

Steady-state writer: a photo changed or hidden after sharing is asked again on every answer (no stored copy of its
metadata); a photo added to a shared folder waits for Update link (decision 2). No one-off scripts.

## Cuts (after collections are merged)

1. The link and its routes: `share_links` service and tables, `/s/` at the public door with the stripped picture,
   the threat-model tests, the admin's Make link and Revoke. Security review.
2. The viewer page and passcode, the Share sheet, the Public links list, Update link.
3. Clips and Download all, if decisions 3 and 5 keep them.

Sources: Google Photos sharing controls, https://support.google.com/photos/answer/6280921 and
https://support.google.com/photos/answer/9789702 ; iCloud shared albums public website,
https://support.apple.com/guide/icloud/mme985ae44d8/icloud (size and metadata as reported in Apple Community threads,
not documented by Apple); Immich sharing, https://docs.immich.app/features/sharing/ .
