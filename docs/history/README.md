# History

Design logs and closed findings. **Read only when asked, or to learn why something is as it is.**
Nothing here is current by itself: a number, a date, a branch name or a "not built yet" in these files is as it
was on the day it was written. The current design is [../ARCHITECTURE.md](../ARCHITECTURE.md) (a map),
[../INVARIANTS.md](../INVARIANTS.md) (the rules) and [../DECISIONS.md](../DECISIONS.md) (the owner's decisions).

## The former ARCHITECTURE.md

On 2026-10-09 (a feature freeze; trunk 17afc1b) `docs/ARCHITECTURE.md` was 504 KB, more than a session can read.
It became a map, and every section it no longer holds moved here **verbatim**, one file per theme. The map's last
section lists each former heading and the file it is in, so a comment that says "docs/ARCHITECTURE.md, phase 9d-1"
or "Roots and machines" still resolves.

| File | Holds |
|---|---|
| [ARCHITECTURE_phases.md](ARCHITECTURE_phases.md) | The original Runtime, "Where everything goes" and Data model text; phases 1 to 7 (foundations, services, store, data model, one owner per rule, one server, models in the package, pages, no shims, MCP); phase 10; the Decisions and Progress tables as they stood |
| [ARCHITECTURE_jobs_sync_journal.md](ARCHITECTURE_jobs_sync_journal.md) | Phase 7.5 (the journal, migrations, file changes), 7.6 (settings in the library), 8 (sync, snapshots, recurring jobs, the watcher, always-on, self-update), 8.5 (Activity), the file access check |
| [ARCHITECTURE_roots_and_markers.md](ARCHITECTURE_roots_and_markers.md) | Roots and machines (the root-relative stored path, adoption, Verify, relocation) and folder ids (the `.tagpup` marker) |
| [ARCHITECTURE_library_views_and_search.md](ARCHITECTURE_library_views_and_search.md) | Phase 9: derived tables, thumbnails, the windowed grid, the navigator, bulk edits by id, the owner's reviews, search, camera and lens words, the searchable-fields backlog |
| [ARCHITECTURE_identity.md](ARCHITECTURE_identity.md) | Identity by id (stage 1) and People by id, stage 2: a person is a tag-tree node's id |
| [ARCHITECTURE_faces_and_naming.md](ARCHITECTURE_faces_and_naming.md) | Faces on the photo, Name faces from tags, the face-region backlog, the owner's decisions for the AI pipeline |

## How the work is run

[orchestration-research-2026-12-19.md](orchestration-research-2026-12-19.md): our main session + orchestrator +
worker/reviewer pipeline compared with what practitioners running many Claude agents do, our measured stage times
(2026-12-18..19), and the changes the owner approved; the reasoning behind `.claude/agents/tagpup-orchestrator.md` and
`.claude/workflows/tagpup-stage.js`.

## Closed findings

[../findings.md](../findings.md) holds the open findings. A row whose status closed (fixed, built, decided,
accepted, ...) is moved here byte for byte, with its number, into the file of its range of 250 numbers
(`tools/add_findings.py --archive`; it numbers new rows from the highest number across both). On 2026-10-09,
987 rows were archived and 97 stayed.

| File | Numbers | Rows |
|---|---|---|
| [findings_closed_0001-0250.md](findings_closed_0001-0250.md) | 1 to 250 | 250 |
| [findings_closed_0251-0500.md](findings_closed_0251-0500.md) | 251 to 500 | 250 |
| [findings_closed_0501-0750.md](findings_closed_0501-0750.md) | 501 to 750 | 250 |
| [findings_closed_0751-1000.md](findings_closed_0751-1000.md) | 751 to 1000 | 249 |
| [findings_closed_1001-1250.md](findings_closed_1001-1250.md) | 1001 to 1250 | 250 |
| [findings_closed_1251-1500.md](findings_closed_1251-1500.md) | 1251 to 1500 | 250 |
| [findings_closed_1501-1750.md](findings_closed_1501-1750.md) | 1501 to 1750 | 250 |
| [findings_closed_1751-2000.md](findings_closed_1751-2000.md) | 1751 to 2000 | 250 |
| [findings_closed_2001-2250.md](findings_closed_2001-2250.md) | 2001 to 2250 | 246 |
| [findings_closed_2251-2500.md](findings_closed_2251-2500.md) | 2251 to 2500 | 242 |
| [findings_closed_2501-2750.md](findings_closed_2501-2750.md) | 2501 to 2750 | 240 |
| [findings_closed_2751-3000.md](findings_closed_2751-3000.md) | 2751 to 3000 | 248 |
| [findings_closed_3001-3250.md](findings_closed_3001-3250.md) | 3001 to 3250 | 250 |
| [findings_closed_3251-3500.md](findings_closed_3251-3500.md) | 3251 to 3500 | 248 |
| [findings_closed_3501-3750.md](findings_closed_3501-3750.md) | 3501 to 3750 | 244 |
| [findings_closed_3751-4000.md](findings_closed_3751-4000.md) | 3751 to 4000 | 249 |
| [findings_closed_4001-4250.md](findings_closed_4001-4250.md) | 4001 to 4250 | 248 |
| [findings_closed_4251-4500.md](findings_closed_4251-4500.md) | 4251 to 4500 | 23 |

Rows as counted 2026-12-10. A work row's notes (`docs/work/<n>.md`) move to [work/](work/) when the row closes
(`tools/add_findings.py`).
