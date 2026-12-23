# iCloud shared album by link: the owner pastes a shared album's public link into a gathering, and its Fetch brings in the album's photos and videos, only the new ones on each later press, with no Apple ID

Status: proposal (2026-12-22), from DECISIONS 2026-12-22 "ICLOUD SHARED ALBUMS ARE A GATHERING SOURCE, BY A PASTED
PUBLIC LINK AND THROUGH THE APPLE ID SIGN-IN" (owner: "this is the primary way other photos are shared with us - along
with the icloud method"). Swept by Integration, Views, Files and the security reviewer the same day; the written plan reviewed by Integration
(3 `wrong` folded in: Fetch and Remove reaching the source, `SERVICE_OF`, the `SOURCE_SAID` row) and the security
reviewer (2 `wrong` folded in: the album key never the token, the listing's byte cap). Nothing built. The
owner decides the units. The signed-in routes (pyicloud, a sealed session) are `apple-id-source.md`'s; this plan shares
no code with them: no Apple ID, no session, no connection.
Live count: a new source; no gathering source or candidate of it exists (`store/gather.SOURCES` has no such name).
Measured (the owner's spike run, 2026-12-22, `apple-id-source.md`, "Shared albums by a public link"): one album, 525
items (488 photos, 37 videos) listed in about 21 s; photos are Apple's reduced copies (long edge median 2049 px),
videos 720p at most; each item has `photoGuid`, `dateCreated`, `batchDateCreated` (date added), contributor names,
`caption`, derivatives with `checksum`/`fileSize`/`width`/`height`; a second `webstream` with the `streamCtag` answers
0 items and the same tag. Not measured: whether `dateCreated` is the photo's taken time (question 3), and what a
changed album answers to an old `streamCtag` (so `seen` is the rule, the tag only a shortcut).
Domains: Integration (the source, the fetch, the stored link), Views (the card and the paste); Files reviews arrival
and duplicates, unchanged; integration reviews the seams, the security reviewer the stored key.
No migration: `SOURCES` is a tuple, not a CHECK; the link is a gathering's source row (`source_cursors`, keyed
`(source, gathering_id, account_id 0, place)`; `place` in the key since upgrade 3).

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| A pasted string to a token, or refused | `services/sources/icloud_link.parsed` (Security 3, 4) | Integration | new |
| Apple's album endpoints (`webstream`, `webasseturls`, the one 330 hop) and their hosts | `icloud_link` (`serves_api`, `serves_files`), asked through `https_json.ask(body=, hosts=)`; a 330's host is read from its JSON body, as `ask` already returns a 3xx body | Integration | new module, existing HTTP owner unchanged |
| A link kept | `gatherings.add_source` -> `_started` -> `store.put_source`, the one writer of a source row (as a Picker session is kept); the token as a `core/dpapi.seal`, base64, under the cursor's `link` key; `add_source` hands `_started` `{'for_name': None, 'account_name': <the album's name>, 'for_person_id': None}`. The source's `place` (its album key) is the SHA-256 hex of the token: the token itself is never a key, an id or a file name | Integration | existing; `add_source` gains the source |
| A link source named by a request | `gatherings.source_key`: for `icloud_link` the request's `folder` is the place (fullmatch `[0-9a-f]{64}`, else Refused), so Fetch and Remove reach it (today every source but OneDrive is keyed `""`); `_source_shown` sends `folder` = the place and `folder_name` = the album's name for `icloud_link` as for OneDrive | Integration | existing, one arm each |
| Only new items | the cursor's `ctag` (kept by `from_start`: `PICKS['icloud_link'] = 'link'`, `ctag` joins `OWN`, in `store/gather_review.py`; `runs_again` true for a done link source); `gather_duplicates.seen` by remote id `<place>:<photoGuid>` | Integration | existing, extended |
| The fetch's page loop | `gather_fetch._Run._pages` with a `bearer=None` arm for an accountless source (`_token` is not asked; `connected_accounts.asked` already passes a falsy bearer through); `icloud_link.takes_token = serves_api` for the loop's `hosts=`; `LISTERS["icloud_link"]` | Integration | existing loop, one arm |
| A stopped album ("the link no longer opens the album") | `icloud_link.gone(status)` raising `_SourceStopped(ALBUM_OFF)`, as `onedrive.NoStart`; shown by `_stopped_by` -> `_source_shown` -> the card's `said` | Integration | existing path, new sentence |
| Whose a source is on the page | `gatherings.one`: `connection = known.connection if source in SERVICE_OF else None` (today account 0 reads `NONE`, "removed", and `cardlessSources` draws "no longer connected": a seam `wrong` this unit fixes). `SERVICE_OF` does NOT gain the source: `_senders` and `added_source`'s `_connection` would name it a connection and refuse every Fetch | Integration | existing, fixed |
| Date on arrival | `gather_fetch.arrive`: the file's Date Taken wins; the item's `dateCreated` is the service's date only when the file holds none; `compressed=True` | Integration (the call), Files (the rule: `dates.instant_taken`) | existing, unchanged |
| Who sent an item | `LISTERS[*].items` gain a seventh field, the sender's name (None for Google and OneDrive); `_take(..., sender)` resolves it through `store.gather_review.contributor_of(conn, g, "icloud_link", 0, name, None, at)` in one `gather.write`, cached per name for the run, the cursor's `contributor` for None: a typed-name sender as the drop's guest (question 2) | Integration | existing, called per item |
| Duplicates | `gather_duplicates` (same bytes; near 5 s within the gathering, the larger first) | Files | existing, unchanged |
| The card and the paste | `web/tagpup/gathering-icloud.js`, put in the Select step by `gathering-select.js`; the field through `web/common/dialog.js` `askName` with a `type: 'password'` option; the card's line `lineOf` lifted from `gathering-onedrive.js` into `gathering-sources.js` (one rule, two sources); a row in `SOURCE_SAID` (`web/common/gather-decide.js`) and its icon | Views | one new module, existing frame |

Reused unchanged: the fetch job and its one-source-at-a-time queue, `take_in`/`arrive`, holding, duplicates, review,
import, provenance, `remove_source`. New: one module that talks to Apple's album endpoints, one card module.
Not chosen: the link as a `connected_accounts` row (that file is OAuth end to end: `begin`, `finish`, `_refreshed`,
`remove`, `remove_every` index `ENDPOINTS[service]`; a link would be a branch in each, with no sign-in to do again).

Decision for SA1:
Decision for SA2:

## Units

| Unit | Delivers | Domain | Lines | Needs |
|---|---|---|---|---|
| SA1 | The source, server only: `icloud_link.py` (parse, hosts, `webstream` with its one 330 hop, `webasseturls` 25 guids a request, items, `gone`, caps), the stored link through `add_source`, `source_key`'s and `_source_shown`'s arms, `SOURCES`/`PICKS`/`OWN`/`runs_again`/`LISTERS` (not `SERVICE_OF`), `_pages`' accountless arm, the per-item sender, `gatherings.one`'s `connection` per kind; the `SOURCE_SAID` row and its logo (`web/common/gather-decide.js`, `web/common/icons/`) with `tests/fixtures/view_rules.json` (`tests/test_view_rules_follow_the_server.py` and the frontend's SOURCE_SAID test hold `SOURCES` and `SOURCE_SAID` equal); Security 1-6's tests in one scenario file; one case in `tests/test_the_admin_s_accounts_in_a_browser.py` (a candidate of the source shows its mark); the route `/api/gather/sources/add` taking `{source: "icloud_link", link}` | Integration | ~1,000 | none |
| SA2 | The card: "Add a shared album" on the Select step, the paste dialog, one card per album (its name, its line, Fetch, Remove), `lineOf` lifted; the browser test | Views | ~500 | SA1 |

SA1's one `web/` change is the source's row in `SOURCE_SAID` (adding to `SOURCES` forces it), so it carries a browser
case (the merge budget asks one of any `web/` change); its sentences are the server's and read true before SA2's card
exists. SA2 touches no `tagpup/` file.

**How it fails** (each unit's brief carries its own lines):
- The album's owner turns Public Website off, or deletes the album: `webstream` answers a 4xx; the source stops with
  ALBUM_OFF, "This album's link no longer opens it: its owner may have turned off Public Website. Ask them for the
  link again, or remove the album." What it brought in stays; the sealed link stays until the owner removes the album
  (question 4). Never a "Fetch again later". (SA1)
- Apple answers 5xx, 429 or nothing: `Unavailable`, AWAY ("Fetch again later"), the cursor's place kept; no back-off
  loop on the job thread. (SA1)
- A download address expires between `webasseturls` and the download: the addresses are asked again once for that
  page of 25; a second refusal counts the item failed and the fetch goes on. (SA1)
- Interrupted part-way (server restarted, an update handed over): the next press goes on; what was taken in is `seen`
  by remote id, never downloaded twice; `ctag` is written only when a run ends DONE, so a cut run lists again. (SA1)
- Rapid clicks / two presses: one fetch per source at a time (the job's queue); a second paste of the same link in the
  same gathering is the same `place` (the token's SHA-256) and refused "This album is in the gathering already". (SA1)
- One album in two gatherings: two source rows, each its own seal and cursor; a photo already in the first gathering's
  library is held (`_holder`) as for any source. One album pasted into two libraries' gatherings: the same. (SA1)
- A large album (thousands of items, videos up to about 50 MB): `MOST_ITEMS` 5,000 a listing, said if passed; an item
  whose download outruns its stated `fileSize` stopped and counted failed; the existing stop-and-go-on bounds a run. (SA1)
- A pasted string that is not an album link (an iCloud Drive link, a Google link, a bare word, text around it):
  refused before anything is sent, "That is not an iCloud shared-album link." (SA1)
- A reduced copy of a photo the library holds in full (the sender's own original already imported): it arrives as new
  (other bytes, other pixels), and the owner may import a 2049 px copy beside the original. Accepted with the owner's
  limits ("that is fine", DECISIONS 2026-12-22); the card says the copies are Apple's reduced ones. A check against the
  library's own photos by time and picture is a change to Data's fingerprints, not this plan. (SA1, SA2)
- The seal will not open (another Windows user runs the server, the gather file restored on another PC):
  `dpapi.Unsealable` caught in the lister as `connected_accounts` does; the source stops, "Paste the album's link
  again", nothing sent. (SA1)
- A video whose 720p copy holds no date: `taken_at` is the item's `dateCreated` ("service"), as Picker videos today. (SA1)

**What the owner sees.** The gathering's Select step: "Add a shared album", a field (its text hidden as a password's)
"Paste the album's link (iCloud > the album > Share > Public Website)". Then a card named with the album's name as
Apple gives it, "Apple's reduced copies (photos about 2048 px, videos 720p)", Fetch and Remove; after Fetch, the line
OneDrive's card has ("Brought in 214; 31 already in the library"); on a later Fetch only what was added since; stopped,
its sentence. Each candidate's details say "Sent by <the contributor's name> from an iCloud shared album" (question 2).
The link is never shown again, in the card, a reply, a page address or a log.

**Browser test** (Chromium at 1440x900 and 390x844, Flask's test client, a home of its own, Apple's endpoints faked in
`icloud_link`, fictional names): SA2 `tests/test_an_icloud_album_s_card_in_a_browser.py` (add, the field's type, a
refused paste's sentence, the card's fetched line, its stopped ALBUM_OFF line, no link in any request address).
Scenario test: SA1 `tests/test_a_gathering_fetches_a_shared_album_by_its_link.py` (Security 1-6's cases, only new items
on a second press, a cut run going on, ALBUM_OFF), lifting `tests/test_a_gathering_fetch_stops_and_says_why.py`; each
new file in `tests/owners.py`, its scenario id the next free one at the merge.

## Security points (from the security review, 2026-12-22; each with its owner and the test that guards it)

1. **The link at rest.** It is a replayable read key to photos of real people, many minors. Kept as one DPAPI seal
   (`core/dpapi.seal`) under the source cursor's `link` key; read only by the lister when it asks Apple; nowhere else.
   The source's `place` is a SHA-256 of the token (never the token); `_source_shown` sends chosen fields, never the
   cursor or its `link`. Owner: Integration. Guard (SA1's scenario test): the gather file read raw holds no substring of
   a distinctive fixture token, nor do its `seen` and provenance rows; `/api/gather` replies hold none.
2. **Where it never appears.** Not the request log (`web/app.py` logs the path; the link travels in a POST body), not an
   exception's text (`https_json` names the host only; the lister never formats an address into a sentence), not a job
   run row, `/api/usage`, the journal, a candidate's provenance (its remote id is `<place>:<photoGuid>`, the place the token's SHA-256). Owner:
   Integration. Guard: the root logger captured at DEBUG over a paste, a listing, a 330 hop, `webasseturls`, a download,
   a failed download and a 500 reply: the fixture token in none.
3. **Hosts, redirects, the token's shape.** The token `fullmatch`es Apple's alphabet and length (letters and digits;
   the unit takes the bounds from the owner's album, counted, never the token itself) before any request; the album's
   host is derived from the token by the module, never taken from the paste. `serves_api(host)`:
   `p\d{1,3}-sharedstreams\.icloud\.com` fullmatch; a 330's `X-Apple-MMe-Host` accepted only when it holds, one hop.
   `serves_files(host)`: `[a-z0-9-]+(\.[a-z0-9-]+)*\.icloud-content\.com` fullmatch, checked on `url_location` before
   it is put in an address, and `url_path` fullmatching `/[^?#\s]*`; the address is `https://` + both, nothing else
   (no `@`, port or query in an address TagPup composes). `ask` follows no redirect; `download` only within `hosts`. Owner: Integration. Guard: a 330
   naming another host, a `url_location` of `127.0.0.1` or `cvws.icloud-content.com.evil.example`, an `http://`
   address: each refused, nothing reaching the fake transport; a token holding `/`, `..`, `%2e`, `#`, `@` refused first.
4. **The paste.** Accepted: `https://www.icloud.com/sharedalbum/#<token>` (the token in the fragment), parsed by
   `urlsplit`, scheme and host compared exactly, then Security 3; any other shape refused. TagPup never asks the pasted
   address itself. A second shape (`share.icloud.com/...`) only with a real one the owner pastes. Owner: Integration.
   Guard: a table of pastes refused and the one shape accepted.
5. **Limits.** `MOST_ITEMS` 5,000 a listing; the `webstream` answer read through `ask` with its `MOST_BYTES` (1 MiB
   today, which 525 items already approach) raised to 16 MiB for this call only, a parameter whose default is
   unchanged, and an answer past it stops the source saying the album is too large to read; `webasseturls` 25 guids a request; a download stopped past its item's
   stated `fileSize` and refused above 200 MB; `download`'s timeout kept; the fetch's stop-and-go-on bounds a run.
   Owner: Integration. Guard: SA1's scenario test (an item sending more than it stated is counted failed; a 6,000-item
   answer stops at MOST_ITEMS and says so).
6. **The door.** The add route is `/api/gather/sources/add`, ADMIN (`auth.NEEDS`), under `/api/gather`'s
   `security.THIS_PC_ONLY` entry (and `SIGNED_IN_MAY`): this PC and an admin at the private door, never the public
   door. Question 1's (b) would need a route of its own, a `THIS_PC_ONLY` entry before `/api/gather` outside
   `SIGNED_IN_MAY`, since `/sources/add` also serves Picker sessions. Owner: Integration.
   Guards: `tests/test_the_remote_door.py`, `tests/test_write_routes_are_classified.py` (a viewer's and a contributor's
   POST refused).

Steady-state writer: imported files are ordinary files in the event folder; the watcher, folder sync and index keep them
right as any other (as event-gathering.md). A link source's row is written only by `gatherings.add_source` (the link)
and the fetch's `keep` (its counts and `ctag`).
One-offs: none. The spike's script is not merged and not copied.

## Questions for the owner (2026-12-22)

1. Where a link may be pasted: (a) where every gathering source is added, this PC and the private door (an admin on
   the phone over the tailnet, where a family member texts the link); (b) this PC only, as an Apple ID sign-in.
2. Who an album's item is credited to: (a) the contributor Apple names for it, a typed-name sender of the gathering as
   a drop guest is; (b) the admin who pasted the link. Apple's date added and its caption reach nothing either way
   (no field holds them; a photo's dates are its file's).
3. Which items a Fetch downloads: (a) those whose `dateCreated` falls in the gathering's window and its margin, once
   one counted run of the spike shows `dateCreated` is the taken time; (b) the whole album every time, the review
   marking those out of the window.
4. An album whose link stopped answering: (a) its sealed link kept until the owner removes the album (turned back on,
   the link may answer again); (b) the seal dropped at the first refusal, the album pasted again to go on.
