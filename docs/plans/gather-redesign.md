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
