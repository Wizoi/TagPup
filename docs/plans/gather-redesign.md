# Gather redesign: the owner gathers an event's photos as a folder that does not exist yet, in three steps, in TagPup's own folder view

Status: approved 2026-12-18 (DECISIONS 2026-12-18, two rows; canvas https://claude.ai/artifact/EYaC5Z7m6d9Gc6xMUfkDY6); building.
Live count (read-only, 2026-12-18): 3 gatherings (1, 2 finished; 3 open: 1 approved, 113 pending, 8 rejected, 1 duplicate);
635 candidates of finished gatherings with a remote id that never reached the library (615 rejected + 20 pending), each
blocking a re-fetch today (#5061). Findings it closes: #5061-#5065.
Domains: Views (the page, the `gathering` view kind), Integration (gatherings, routes, the drop), Files (the `seen` rule,
near matches, Create folder); integration reviews the seams. No library migration: the gather file's own upgrade 4
(`tagpup/store/gather.py` `_UPGRADES`) carries every new column.

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| What blocks a re-fetch ("sent before") | `store/gather_duplicates.seen`: imported, or held by an open gathering | Files | existing: narrowed |
| Near match (burst frames) | `services/gather_duplicates.NEAR_SECONDS`, measured on the live gatherings first | Files | existing: widened |
| End a gathering (finish or cancel) | `services/gatherings.end(how)`; `gather_review.finish` writes `finished_at` and `cancelled_at` | Integration | new, replaces `finish`'s body |
| Change dates | `services/gatherings.redate`, checks shared with `create` (`_window_checked`) | Integration | new |
| Fetch one source, only when pressed | `services/gather_fetch.fetch(..., only=)`; `sources/add` no longer fetches | Integration | existing: narrowed |
| Count before copying (OneDrive) | `services/gather_fetch.count`, downloads and writes nothing | Integration | new |
| A new folder named at the start | `gatherings.create(new_folder=)` stores `planned`; `gatherings.saved_into` on the first Save (Create folder + `point_at`) | Integration, Files for `make_folder` | new around existing |
| Late guest uploads | `drop.receive`: `_ended` = closed by the owner; past `closes_at` taken and marked `candidates.late` | Integration | existing: changed |
| The gathering's grid | the TagPup page's view kind `gathering` (store `KINDS`, `_source_of`, `library-source.js LIBRARY_KINDS`), ids and cards from the gather file in the card record shape | Views | new kind, existing grid |
| A card's decision | `web/tagpup/decision-mark.js` (sibling of face-mark.js) | Views | new |
| Keep / Reject / Undo decision | a `verbs.js` row; the sender `gather-decide.js` moved from the workbench as is | Views | moved |
| Title and caption of a candidate | `web/tagpup/gather-describe-row.js` over `POST /api/gather/describe`, caption-box.js's rules | Views | new |
| Near-match compare | `web/tagpup/gather-compare.js`, the pairing rule of `gather-card.js stacked()` | Views | new, moved rule |

Steady-state writer: a photo saved from a gathering reaches the library through `gather_import.import_approved` (exists);
a gathering's candidates are written only by the fetch, the drop and the decide/describe routes. No one-off: the 635
blocked candidates are freed by the rule itself (cut S1), nothing is rewritten.

## Units, in merge order (each one domain, each under the branch budget, each leaving the trunk whole)

The old workbench page serves until V4. S1 and V1 can be built at once (different files).

- **S1 (Files)**: `seen` blocks only an imported candidate or one an open gathering holds; NEAR_SECONDS measured on
  gatherings 1-3 (pairs within 2, 3, 5 and 8 s that look alike) and set. Scenario: two gatherings with one remote id, the
  finished one's rejected fetched again, the open one's skipped. ~150 lines.
- **S2 (Integration)**: gather upgrade 4 (`planned`, `cancelled_at`, `late`), `end(how)`, `POST /api/gather/cancel`
  (lets go of every unsaved candidate, approved too, closes the drop link; while a fetch runs the end is written first
  and the files let go once it stops), Finish asks only when kept ones are unsaved (409 `still_approved: N`). Scenario:
  cancel while a fetch runs. ~400.
- **S3 (Integration)**: `POST /api/gather/dates` (`redate`); narrowing deletes nothing, a running fetch keeps its window
  until the next Look in. Scenario: dates changed mid-fetch. ~200.
- **V1 (Views, server and page model)**: view kind `gathering`: ids and cards from the gather file in the card shape
  (`id, name, taken, thumb, media, title` plus `status, source, contributor, size, width, height, stack,
  out_of_window, duplicate_of_photo_id, in_folder, late`), Show and Set aside as a parameter of the ids request, order
  `taken_at` then id; refused in a union or a search; `view_rules.json` follows. Scenario: reopening a gathering whose
  folder is live (the folder's photos greyed `in_folder`, no id twice, order total). ~600.
- **V2 (Views, page)**: V1's `?view=gathering&value=<id>` opens the view, the one address of a view (Back, reload
  and Ctrl-click follow it; no hash spelling beside it, main session 2026-12-18), and V3 links in by it; decision
  mark; hover details; Keep / Reject / Undo decision shown only with a selection, K / X / U; `gather-decide.js`
  moved; grid.js's `data-path`, heart and face mark guarded on the kind in one place. Scenarios: rapid clicks on
  marks (last press wins, none lost); a selection of 30 kept while a fetch adds more. ~700.
- **S4 (Integration)**: fetch one source on its press (`only=`), `GET /api/gather/sources/count`, Google start-over
  without a stale FETCHING_NOW (#5063); the owner's `again` press runs a done OneDrive source over (#5138, I48). Scenario: Look in on one source restarts no other. ~500.
- **S5 (Integration)**: `create` with a planned new folder and `saved_into` on the first Save; two Saves at once make one
  folder. Scenario: an update while the page is open mid-Save (503 waited, Save replayed once). ~300.
- **S6 (Integration)**: late guest uploads: past the link's end a guest may still begin and finish uploads, each
  candidate marked late, until the owner closes the link. Scenario: an upload begun after the end date. ~150.
- **V3 (Views, page)**: the step strip (Name, Select with the source cards and their logos, Approve), Save N to the
  folder / Save N more, the menu (Keep all undecided, Change dates, Finish, Cancel), the title and caption row, the
  compare overlay; the Google picker in one window. Scenario: switching library mid-gathering. ~900, cut again if over.
- **V4 (deletion)**: web/workbench/gather*.js and gather.css (2,187 lines), the workbench's `gather` view, the rail's
  Gather and `gather-folder.js` pointed at the TagPup page; tests re-pointed to the scenario files, the granular ones
  deleted.

Decision for S1, S2, S3, S4, S5, V1, V2, V3, V4: DECISIONS 2026-12-18, "GATHER IS A FOLDER THAT DOES NOT EXIST YET, IN
THREE STEPS" and "GATHER: NEW PHOTOS START UNDECIDED; NEAR MATCHES INCLUDE BURST FRAMES; CANCEL AND CHANGE DATES AS
DRAWN; REAL LOGOS" (owner, 2026-12-18: "love it, lets build it").

Decision for S6: DECISIONS 2026-12-18, "GATHER: A GUEST MAY BEGIN NEW UPLOADS AFTER THE LINK'S END" (owner,
2026-12-18: "1 - b").

The phone's review (mobile-review.js, `/api/gather/candidates`) stays as it is this round and moves onto the
`gathering` kind later (owner, 2026-12-18: "2 - later"); V4 keeps `/api/gather/candidates` as the phone's.

## Owner sweep 1 (2026-12-19)

The owner tried the installed page (340af2f09) and sent a first sweep; findings recorded 2026-12-19 (owner sweep 1
rows). Live count (read-only, 2026-12-19): 4 gatherings (3 and 4 open, 1 and 2 finished); source rows 7 (Google 3, all
one account; OneDrive 4 by date + 1 folder, all one account); connected accounts 2 (one Microsoft, one Google). No gather
upgrade for W1-W3. Units, each one concern under the branch budget:

- **W1a (Views)**: the size toggle relayouts the grid in every library view (grid.js's relayout no longer waits on a
  disk folder's shown photos). Scenario: L -> M -> S -> L, the card height follows each. ~60.
- **W1b (Views)**: the gathering view's layout: no navigator; one header on the Name step, no select-all box there, no
  refresh of a library view it does not have; To anchored to From (one date pair for the Name step and Change dates);
  the filter strip above the photos with one titled dropdown and the fetch's status line; the strip's count said as the
  shown ones, a candidate set aside outside the dates named. Scenario V65. ~400.
- **W2 (Files, Views)**: a new folder's Inside lists only folders holding no photos directly; `photos.folder_to_make`
  refuses a gallery parent. ~60.
- **W3a (Integration, Files)**: an item a fetch skips names its holder: `gather_duplicates.seen` returns the gathering
  holding it, the source's line says "held by the open gathering N" (one line builder for Google and OneDrive), and
  `gather_fetch.count` does not offer held items as new. ~250.
- **W3b (Views, Integration)**: one Google Photos card per connected Google account, naming it; connect another account
  from the Select step. ~400. Built after the main session's answer on the source design.
- **W4 (Integration, Views)**: a OneDrive source is an account and its folder, chosen once at Connect (Camera Roll by
  default; gather upgrade 5, additive, the live by-date and folder rows carried through it); the card's one verb "Bring
  in new photos" scans that folder over the gathering's dates and brings in the new ones. ~700.

Decision for W1a: the owner's words, 2026-12-19: "when i went from L to M to S and then back, the L sizing seemed to lock
and it looked off".
Decision for W1b: DECISIONS 2026-12-19, "THE GATHERING VIEW HAS NO NAVIGATOR" and "A GATHERING'S FILTER IS ONE TITLED
DROPDOWN IN A STRIP ABOVE THE PHOTOS"; the owner's words, 2026-12-19: "There is a doubling of the header, New gathering
in there twice with a random checkbox" and "When setting the start date, anchor the end date to begin after the start date".
Decision for W2: DECISIONS 2026-12-19, "A NEW FOLDER IS MADE ONLY INSIDE A FOLDER THAT HOLDS NO PHOTOS DIRECTLY".
Decision for W3a: the owner's words, 2026-12-19: "selecting images did not bring them back when i clicked ok. it says it
did, but it did not show anything"; DECISIONS 2026-12-19, "A PHOTO SITS IN ONE OPEN GATHERING AT A TIME".
Decision for W3b: DECISIONS 2026-12-19, "GOOGLE PHOTOS SOURCES ARE PER ACCOUNT" (built as drawn, no upgrade: main session,
2026-12-19).
Decision for W4: DECISIONS 2026-12-19, "A ONEDRIVE SOURCE IS AN ACCOUNT AND A FOLDER, LOCKED WHEN IT IS ADDED, WITH ONE ACTION".
Decision for X1: the owner, 2026-12-19, on #5251: an event gathering's out-of-the-dates photos are not grouped into suggested folders; they are
kept or rejected under the Outside the dates filter. A backfill's folder suggestions at Save stay.

## Owner sweep 2 (2026-12-19)

The owner tried the installed page (e64186619) and sent a second sweep; findings recorded 2026-12-19 (owner sweep 2
rows). Units, each one concern under the branch budget (Views):

- **Y1**: every menu on the gathering page stays fully on screen (the Showing dropdown, the header's "..." menu),
  positioned in one place.
- **Y2**: a candidate opens large in the library's photo viewer (Esc / Close, arrows), never a new tab.
- **Y3**: "+ Add more" removed; the step strip's Select is the way back to the source cards.
- **Y4**: step 2 shows done once a Google Photos or OneDrive source has brought in photos (the owner may move on); step 3 stays pressable as before.
- **Y5**: the gathering view shows no Selection details panel; the grid takes the width.
- **Y6**: the select-all checkbox always carries a visible label ("Select all" / "N selected") in every library view.
- **Y8**: a candidate card shows its source's logo and an info button opening its details in page (after Y1).
- **Y9 (Files)**: an extended-XMP part's GUID and digest compare without case (Pixel Motion Photos through Google Photos
  name them in lowercase); a row read empty is re-read by the steady-state writer; a failed Save placed again once fixed.
- **Y10 (Views, Integration)**: step 4, Finish: what was saved, what waits, what is let go; one button, "Save N and finish"
  or "Finish", one server entry (after Y4 and Y9).
- **Y11 (Views)**: the Name step's kind as three option cards with their icons, the icon also in the header and the open
  list (after Y1).

Decision for Y1: the owner's words, 2026-12-19: "Dropdowns are off the screen".
Decision for Y2: DECISIONS 2026-12-19, "A GATHERING'S CANDIDATE OPENS IN THE LIBRARY'S PHOTO VIEWER, NEVER A NEW TAB".
Decision for Y3: DECISIONS 2026-12-19, "A GATHERING'S SELECT STEP HAS ONE WAY IN: THE STEP STRIP".
Decision for Y4: DECISIONS 2026-12-19, "A GATHERING'S STEP 2 IS DONE ONCE A GOOGLE PHOTOS OR ONEDRIVE SOURCE HAS BROUGHT IN
PHOTOS".
Decision for Y5: DECISIONS 2026-12-19, "THE GATHERING VIEW HAS NO SELECTION DETAILS PANEL".
Decision for Y6: the owner's words, 2026-12-19: "That box by itself is confusing, what is it for?"; main session, 2026-12-19:
the select-all checkbox always carries a visible label.
Decision for Y8: DECISIONS 2026-12-19, "A CANDIDATE'S CARD SHOWS ITS SOURCE AND AN INFO BUTTON".
Decision for Y9: the main session's Files investigation, 2026-12-19, finding #5314 (wrong): the extended-XMP case
comparison refuses 31 live rows.
Decision for Y10: DECISIONS 2026-12-19, "A GATHERING ENDS AT ITS STEP 4, FINISH, WITH ONE BUTTON".
Decision for Y11: DECISIONS 2026-12-19, "A NEW GATHERING'S KIND IS CHOSEN FROM THREE CARDS, EACH WITH ITS ICON".
