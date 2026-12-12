# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 faces four tabs cut 2 | low: an index the owner runs through the CLI (another process) does not ask the server to build Unknown Faces ahead; only the end of a run of the server's own index queue does, and a server start. The first click after such an index waits for the build (92.6 s on photo_index, timed read-only 2026-12-12). user action: run a long index through TagPup CLI.cmd. | decided: the server cannot hear another process's index without polling (event-driven first); the server's next start, or the click, builds it, and a click while it builds waits on one build |
| B-2 | 2026-12-12 faces four tabs cut 2 | low: the idle release now keeps each library's Unknown Faces grid for the life of the process (photo_index: 7,392 cards, 4.47 MB as JSON, timed read-only 2026-12-12), where it used to let every Identify cache go after the idle period. live: 1 grid a library, 6 libraries. | decided: the plan's "built ahead of the click and kept"; everything else of the Identify caches is still let go idle (tagpup.jobs.identify.release_caches) |
| B-3 | 2026-12-12 faces four tabs cut 2 | low: Identify Faces' caches (GridCache, BuildProgress per library) moved from module globals of tagpup.web.face_routes and faces_page_routes to module globals of tagpup.jobs.identify (grid_caches, build_progress), so the runtime's build ahead and the routes share one; the web names are aliases. live: 2 globals. | decided: the smallest change that lets the runtime (which may not import web) write the cache the routes read; holding them on the Runtime, as index_queues are, is the alternative if the Integration owner prefers it |
