# HEVC playable copy: a phone clip this browser cannot decode says why truthfully and plays from a copy kept outside the photo folders, the original untouched
Status: built 2026-12-20, H1-H3 merged (as built, at the end); reviewed by the Media and Integration owners 2026-12-20
(6 wrong and 13 low, all folded in here: the findings of this plan's merge)
Live count: 35 of the 40 newest clips of photo_index are Pixel 8 Pro HEVC Main 8-bit (L5.2, hvc1, 3840x2160 30 fps, yuvj420p
full range, bt709, ~43 Mbit/s, AAC), counted 2026-12-20 by the main session and recounted by camera in the repro. photo_index
holds 2,934 clips (~778 GiB), each with a non-empty, distinct `photos.document_id` (counted read-only 2026-12-20). How many
are HEVC is not in the index (no codec column) and is not counted. Finding: the repro's `wrong` row (claude/video-hevc-repro).
Domains: Media (the rule, the making, the panel); Files (the stop before a write); Views (the cache store beside the
thumbnails); Integration (the route, the drain, the page's reply). Integration reviews the seams.

## What was measured (2026-12-20, the repro)
Installed Google Chrome 159, its own profile in a sandbox, RTX 3080: with hardware video decode on, the newest library clip's
byte copy and seven cut variants (hev1 tag, TV range, x265 4K and 1080p) all play through D3D11VideoDecoder, and TagPup's page
plays the copy and offers Make smaller. With hardware video decode off (`--disable-accelerated-video-decode` or
`--disable-gpu`), every HEVC sample loads with no MediaError, `videoWidth` 0 and its sound playing ("skipping invalid or
unsupported video track"), H.264 still plays, and the page shows exactly what the owner saw: the sentence about the HEVC
extension, no Convert, no Make smaller. Chrome on Windows decodes HEVC only on the graphics card; the Windows HEVC Video
Extension decides nothing for Chrome; the codec, range, tag, level, size and the server's ranges are ruled out. Why the owner's
own Chrome has no hardware HEVC decode is unmeasured (the owner will look at its chrome://gpu). DECISIONS 2026-11-09 item 4
("HEVC is left alone: the owner has the HEVC extension and Chrome plays it") rests on a cause that is not the cause.
A synthetic 4K30 10 s clip converts in 5 s with Convert's settings (libx264 CRF 23 medium); real footage is slower, unmeasured.

## Decisions
Decision for H1: owner, 2026-12-20: "Yes (Recommended)" (amend DECISIONS 2026-11-09 item 4 and the panel's sentence)
Decision for H2a, H2b, H3: owner, 2026-12-20: "Yes, on click only (Recommended)" (a playable copy in the library's cache) and "Survive saves (Recommended)" (the copy's lifetime)
Main session, 2026-12-20 (reversible, not the owner's): asking for a copy is ADMIN only for now (`auth.NEEDS`), the page hides
the button when `can` lacks it; playing a made copy (`/api/video-file ... copy=playable`) stays VIEW. A copy costs this PC a
4K x264 encode and disk; the remote doors' phones decode HEVC themselves.
Owner, 2026-12-20, on chrome://gpu: "Will check later" (go ahead with the plan).

| Mechanism | The ONE place it lives | Its owner | New or existing |
| What a clip needs to play | `tagpup/files/convertible.py` `plan_for`: HEVC stays NOTHING (so `held_clips`, `convert.NEEDS` and `photos.py`'s `convertible.REPLACES[plan.action]` are unchanged); its sentence tells the truth (H1) | Media | existing |
| A copy is offered | a pure `convertible.plays_from_a_copy(video)` (HEVC), answered as a field `copy` beside `action` in `/api/clip/convert-plan`'s reply; `REPLACES` gains no key | Media | new, one function |
| Only the browser knows it cannot decode | `web/tagpup/media.js` `videoFailed` / `pictureMissing` (error 4, or `videoWidth` 0 after loadeddata), then asks `/api/clip/convert-plan` as today | Media | existing |
| Making an H.264 copy of a clip into a folder | one module, `tagpup/services/clip_makings.py`, lifted out of `held_clips` (`ask`, `_made`, `_converted`: a second ask joins, temp claimed and removed, STOPPED on drain), keyed by DESTINATION (made folder + copy name), so two libraries' copies of one clip are two makings, serialised by `clip_convert.CONVERSIONS`; ffmpeg only through `tagpup/files/clip_convert.py`. It owns `running`, `stop_all`, `reopen` and the drain's held work for both callers (`lifecycle.py` asks it); `held_clips` keeps `NOT_HELD` and `span`, re-exports nothing | Media | existing mechanism, lifted |
| Stop a making before its source is written | `clip_makings.stop(source)` stops every making whose source is that file; the one door every write of a file passes before touching it calls it (`tagpup/services/file_changes.py` `exclusively`, and `recycle_bin.delete_file` where a delete does not pass there): rename, delete, Convert and a tag, title or date patch. A copy is kept only when `shares.stamp_of(source)` after its verify equals before; else it is dropped, said, and asked again. A contract-table row in docs/OWNERS.md, Files reviews. `media.js` `holdForWrite` does not cover ffmpeg's handle and is not relied on | Media (Files decides the door) | new contract row |
| Where a library's copies live, and their names | `tagpup/files/thumbs.py`, one store of two roots: `Library.thumbs` and `Library.playable` = `cache/<name>/playable` (`tagpup/core/library.py`), this PC, under no root, never indexed, synced or journaled. A copy is `<id>_<short_hash(document_id)>.mp4` in thumbs' `_shard`: keyed by the clip's picture, so it survives a tag, title or date save, a rename, a move and a snapshot restore (Convert carries the document id); NOT thumbs' stamp key | Views (Media asks) | existing store, a second root |
| A copy removed with its clip | `services/thumbnails.py` `forget(library, ids)` removes under both roots; called wherever a clip row is removed: the Delete's settle (`photos.py`, today) and sync's removal of a row (new caller, Files reviews). A copy whose `document_id` hash differs is replaced when the next one is made; a crash's `clip_convert.temp_of` temp older than `TEMPORARY_AGE` and unclaimed is swept when a making starts in that folder. No schedule (`thumbnails.sweep` has no caller and is not given one) | Views / Media | existing path, one new caller |
| Make a copy (the owner's click) | `POST /api/clip/playable-copy` `{id}` (no path: a path-named clip has no row, so no key; refused 400 with a sentence): starts or joins the making. Reply: 200 `{under_way: true}` or `{ready: true, v}`; 400 a file problem; 503 with Retry-After for a moment's refusal (the share, the drain); 503 when there is no ffmpeg. Classified a write (it writes only under `cache/`), ADMIN in `auth.NEEDS` (`/api/clip` is SIGNED_IN_MAY, `security.py`). Not a third mode of `/api/clip/convert`: that replaces the original, is admin-only by its nature and refuses a second ask; two kinds of clip making (Convert's and the copy's) remain, to collapse later | Integration | new route |
| Play the copy | `/api/video-file?id=...&copy=playable&v=<the copy's v>`: answers a `Video` of the copy (its size, mtime, `video/mp4`) through `read_span`; 404 with a sentence when there is none; `_clip_asked` and its 403/409/503 rules kept. `copy` goes in `roots_ingress`'s no-path keys | Integration | existing route, one key |
| How big the copies are | `thumbnails.stats` counts the copies' bytes beside the thumbnails' (35 4K copies are GBs on C:) | Views | existing |

Nothing writes into a photo folder; Convert and Make smaller (`tagpup/services/convert.py`, which delete the original) are not
changed and are never offered for an HEVC clip: a Pixel original is never deleted or replaced. Refused by both owners' sweeps: a
copy beside the original (a second row per clip, a second writer into photo folders, a mirror owed on every save) and a Convert
that keeps the original (two rows). Two libraries holding one folder each make their own copy (twice the cost, said here).

Steady-state writer: a clip added or changed afterwards needs nothing run: the page asks for a copy only when it cannot decode the
clip and only on the owner's click; a save keeps the copy (same document id); a clip whose row goes takes its copy with it
(`forget`); a copy of an older document id is replaced at the next making.
One-offs: none.

## Cuts (each one worker, within the branch budget)
- **H1, the truth in the panel** (Media, small). `plan_for`'s HEVC sentence says what decides (a browser
  decodes HEVC only where it can on the graphics card; in Chrome, graphics acceleration, chrome://gpu); still NOTHING, no
  destructive offer; `convertible.py`'s docstring corrected; a DECISIONS row amending 2026-11-09 item 4 with the measured cause. No `web/` file (a page change merges only with a browser test: H3 has it).
  Fails when: the sentence names a file or a person; it promises a cure not measured; a test pins the old sentence.
- **H2a, the making lifted** (Media; Integration reviews the drain). `clip_makings` out of `held_clips`, keyed by destination,
  `running`/`stop_all`/`reopen` and the drain's HELD work moved (`lifecycle.py`, its sentence counting both callers, `Work.library`
  None), no behaviour change: `tests/test_a_held_clip_shown_and_played_in_review.py` and `test_background_work_is_waited_for.py`
  pass, importing the new module's names (no re-exports). Fails when: an update drains mid-making (STOPPED, temp removed); two
  asks of one held clip (one making). Builds beside H1.
- **H2b, the library's copy on the server** (Media; Files, Views, Integration and security review). `Library.playable`, the name,
  `stop(source)` and its door, `plays_from_a_copy` and the reply's `copy` field (its spec line and test in this cut), the POST
  route with `auth.NEEDS`, `copy=playable`, `forget` under both roots and its sync caller, the temp sweep, `stats`. Route guards
  to pass: `test_write_routes_are_classified.py`, `test_roots_ingress_keys_cover_the_routes.py` (`copy`),
  `test_every_route_a_viewer_reaches_withholds_the_hidden_tag.py` (keep `_clip_asked`), `test_every_route_answers_this_pc_or_says_why.py`,
  `test_spec_accuracy`, `test_what_a_clip_needs_to_play.py`. Fails when: two clicks or two pages ask at once (one making,
  joined); two libraries ask for one clip (two makings, two copies, neither 404s); the clip is renamed, retagged, Converted or
  deleted while its copy is made (stopped first; a changed stamp drops the copy); the server updates mid-making; the share stops
  answering (503, nothing half written kept); the disk fills (the problem said, the temp removed); a held clip in review is still
  played as before (its plan unchanged). A new Media scenario, C13: "an HEVC clip this browser does not decode is played from its
  copy, made once on the owner's click, kept through a save, removed with its row".
- **H3, the panel plays the copy** (Media; Integration reviews). On an undecoded clip whose plan says `copy`: a made copy plays at
  once; else "Make a playable copy" is offered (hidden when `can` lacks it), the page polls the POST (a second ask joins) until
  `ready`, then points the player at `copy=playable` (`media.js` reads a non-ok video-file as UNREAD, so it never points there
  first); switching clip or library mid-making says nothing about the clip left; the status sentence says what the browser can
  and cannot decode, and `media.js` FORMAT (its fallback) loses "needs the HEVC extension". A `tests/*_in_a_browser.py` scenario (C13) in the installed Chrome with `--disable-accelerated-video-decode`
  and its own user-data-dir (Playwright's own Chromium plays neither HEVC nor H.264), skipped where Chrome is absent; never the
  owner's Chrome.

Order: H1 and H2a in parallel; H2b after both (it changes `convertible.py` beside H1 and builds on H2a); H3 after H2b
(its route and the reply's `copy` field).

As built (2026-12-20, workflow 13:12-15:17). H1 965407d78: the panel's HEVC sentence names what decides (Chrome decodes
HEVC only on the graphics card; chrome://gpu shows whether it can), DECISIONS amends 2026-11-09 item 4 (#5509-#5511).
H2a aa06759b7: `tagpup/services/clip_makings.py` lifted out of held_clips, keyed by destination, the drain's kind
MAKING (#5520-#5524). H2b a1a9e7362: `Library.playable` (`cache/<name>/playable`, `<id>_<short_hash(document_id)>.mp4`),
`clip_makings.stop(source)` at the four per-file doors (`file_changes._carry`, `file_changes.rename_all`,
`file_only.send`, `convert.convert_clip`), not at `file_changes.exclusively` (it holds every photo write: #5538),
POST /api/clip/playable-copy (ADMIN), `/api/video-file?copy=playable`, C13; 18 kr_band clips with no document id are
refused with a sentence (#5539); the ask-without-wait fix (#5536, wrong, fixed 3762c9de6) (#5536-#5553). H3 98b7c2bd6:
the panel offers Make a playable copy where no picture is decoded and the plan says `copy`, plays a made copy at once,
and FORMAT no longer promises the Windows extension; browser test
tests/test_an_hevc_clip_plays_from_its_copy_in_a_browser.py (#5574, #5575; #5489 fixed). H3's fix round (one address
for the copy in file-addresses.js, no offer for a clip with no document id, a gone copy falls back, a whole-second v)
was committed on a detached head and missed H3's merge; merged afterwards as claude/hevc-h3-fix (#5584-#5588).
Stage end: fast 4718 tests, the stale coverage map the one red (remade 31cd70c0c); node 2997/0. The cause in the
owner's own Chrome (hardware decode off or absent) stays unmeasured: the owner will check chrome://gpu later.
