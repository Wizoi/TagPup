# Resource health: every layer writes down what it used, a rogue tree is stopped at a ceiling, and the owner is told

Status: built 2026-12-20, RH1-RH9 merged (as built, below); the main session's three hooks remain.

The owner (2026-12-20): "when running, you need to be checking things like ports used, udp, tcp, anything, gpu
resources, etc to ensure that during development, testing and production that they are managed and in a healthy state
... whether this means subscribing to events and checking them occasionally, or noting new 'unexpected' ports from the
software or extra gpu usage, i want this to be a well managed application." Then, same day: "Let's get this done first,
then we can continue with the other things."

Live count (2026-12-20, ~08:15-08:40, read-only, this PC):
- Windows' ephemeral range is 49152 + 16,384 ports for TCP and for UDP (`netsh int ipv4 show dynamicport`);
  `TcpTimedWaitDelay` is not set (the default, 120 s). Exhaustion needs about 136 new connections a second held for two
  minutes, or 16,384 sockets bound at once.
- The System log holds Tcpip port-exhaustion events: TCP (4231) 2026-12-17 12:12:18 and 2026-12-19 03:47:54, UDP (4266)
  2026-12-20 01:45:34; 12 since about 12-08, one (12-12 06:07:16) 3 s before a test run's log was made, the others with
  no TagPup tool at work. The owner's symptom: the phone over Tailscale says "no longer connected".
- Now, system-wide: TCP 423 (Bound 159, Established 149, Listen 65, TimeWait 46, CloseWait 4), UDP 64. The most Bound
  sockets: a browser 60, Claude Code processes 14 + 7 + 7, the installed server 6.
- The installed server (one process): TCP 24 (Listen 6 on 8090/8091/8092 over two families, Bound 6, Established 12),
  UDP 0, 814 handles, 102 threads, 58 MB working set. Each `tagpup.mcp`: TCP 3, UDP 0, about 410 handles, 33 threads.
  The Funnel node (a tailscaled the owner's deploy starts, not the product): UDP 2.
- The card: 2,917 of 10,240 MiB used, 1%, no TagPup process on it. `nvidia-smi --query-compute-apps` lists 27 pids
  with `used_memory` "[N/A]": under Windows' display driver a process's own card memory is not reported, so "GPU memory
  with no turn held" is judged by a TagPup pid being on the card at all, and by the card's total against its baseline.
- A look costs: `netstat -ano` 42 ms, `nvidia-smi --query-gpu` 48 ms, `wevtutil qe System` (Tcpip, 3 newest) 39 ms.
- Waste found: four bash `until ...; do sleep N; done` loops of a dead session (2026-12-18), alive two days.
- Product code opens TCP sockets only (`tagpup/web/app.py` `_listening`, `tagpup/launcher.py` `answering`); nothing in
  `tagpup/` does UDP. Six product spawn sites, all through `processes.start` (clip_convert, video_frames, launcher,
  indexing, desktop, processes itself).
- The owner's own Port Watch (a scheduled task outside this repository) names the top socket holders system-wide over
  4,000 TCP / 1,500 UDP. It is not TagPup's to remove: no session uninstalls it (a session did on 2026-12-20, by an
  earlier line of this plan, and Windows logged five port events after it that the product could not attribute). It
  comes off only when one of its snapshots has named the source and that source is fixed, by its own project
  (port-watch/README.md). The product records its own trees and the system totals at each Tcpip event, and names no
  other program.

Measured (2026-12-20, RH5; a rough estimate, the owner: "we can always tweak it later"). In use, not idle: the owner was
going through photos in the installed server and using this PC and its graphics card for other work.
- The window: `tools/watch_resources.py --seconds 7200 --server`, read from 11:04:57 to 12:11:33: 774 looks about 5 s
  apart (26 late, none failed), one server throughout (one pid, version 20261219-234135: no install restarted it). 481
  looks with `RUN_LOCK` free; the 293 with it held (11:17-11:42, other sessions' test runs; 12:09-12:11, the `--fast`
  run below) give the same server peaks.
- The installed server, its busiest look: TCP held 30 (each state at its most: Listen 6, Established 18, Bound 6,
  FIN_WAIT_2 5), TIME_WAIT on
  its ports 5 (2 new a minute), UDP 0, children 7 (an index it started, 11:48-11:50, and an ffmpeg), handles 873,
  threads 105, private bytes 3.3 GB alone and 14.0 GB with its index child's tree (the child about 11 GB). TagPup's
  processes together (the server, four `tagpup.mcp`, CLI and test runs): TCP held 43, UDP 0, 44 processes at most.
- One `--fast` run (12:09:42-12:16:11; 370 files in 385 s on 4 processes; 3 files failed, failing on the trunk before
  this unit, their records counted): the run's tree held TCP 3, TIME_WAIT 0, UDP 0, children 34, handles 3,749 in one
  process, threads 40, private 1,530 MB; the file with the most: children 11 and handles 2,985 (a browser test), private
  691 MB, wall 24 s; none of its processes on the card, nothing left behind.
- The machine, the owner's other programs in it (never TagPup's baseline): TCP 718 at most in every state, 680 in the
  ephemeral range, TIME_WAIT 378 (about 189 new a minute), UDP 164 (87 ephemeral). Nothing came near the ephemeral
  range: the machine itself used 4% of its 16,384 ports and 2% of the about 8,200 new a minute that exhaust it in 120 s,
  the server and the run a fraction of that. The card: 576 to 9,994 of 10,240 MiB, the owner's own GPU work; a TagPup
  pid on it only during the server's index (23 looks).

Domains: Integration and apps (servers, jobs, the tier runner, the Status page, processes), Views and AI (the card);
integration reviews the seams. Data is not touched: nothing is stored in a library.

## The three layers (equals)

| Layer | What runs there | What checks it | When | Where the record goes | Who reads it |
|---|---|---|---|---|---|
| Development | the repo-run app; worker worktrees; Claude sessions' shells and agents | the app: the production watcher (RH4), its layer `dev` because it runs from a checkout; shells and agents: the orphan sweep (`resources.orphans`, RH3), run by `tools/watch_resources.py` and every 15 min by the always-on server when its home is a checkout | the app as production; the sweep on demand, at a session start (proposed hook), and the server's 15 min net | the machine's resource folder, `dev-*` files | the Status page's Resources tab and Needs you; the main session |
| Testing | `tools/run_tests.py`, each file's process tree and servers; the nightly run on GitHub | the tier runner (RH2) | its start and end, each file's start and end, a 5 s sample while it runs | the machine's resource folder, `test-*` files; the run's own report lines (the log GitHub keeps) | the Status page; the run's report; the main session reading the nightly log |
| Production | the installed server, its jobs and children, the Funnel node, a hand-over | the server's watcher (RH4), a thread of the server | events: start, each child started or ended, each GPU turn taken or given, each job run ended, a hand-over begun, a Tcpip event; a 60 s sample as the net | the machine's resource folder, `prod-*` files | the Status page; Needs you; the server's log (one line per warning) |

## The single place of each mechanism

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| Starting, ending and listing children; the registry of children this process started (`started_here`: the one list of the children `start()` made, those meant to outlive a job among them, told to listeners); `Job.members` / `job_members` stay the list of a held tree (the runner's); a tree's snapshot uses one or the other, never both summed; a process's handles and private bytes (`counts`: `GetProcessHandleCount` and `GetProcessMemoryInfo`, new calls beside the existing thread snapshot) | `tagpup/core/processes.py` | Integration | existing; `started_here` and `counts` new |
| Looking at sockets and the Tcpip events: `netstat -ano` (TCP every state, TIME_WAIT's pid 0 attributed by a tree's own ports; UDP) and `wevtutil qe System` (4227/4231/4266 since a bookmark), each run through `processes.run` with a deadline; a tree's snapshot; the orphan sweep | `tagpup/core/resources.py` | Integration | new |
| The card's use: `nvidia-smi` (used/total, the pids on it) through `processes.run`, beside who holds the turn; the one place that reads this process's `torch.cuda.memory_reserved()` (only when `torch` is already in `sys.modules`: importing it costs 3 s and makes a context). "On the card" (holds a context) is not "holds the turn" | `tagpup/ml/gpu.py` (`card_use`) | Views and AI | new function in the existing owner |
| The ceilings: every limit, its starting value, its layer, and the judgment `over(snapshot)` | `tagpup/core/resources.py` `CEILINGS` (the test run's file wall time, today `run_tests.FILE_TIMEOUT`, moves here) | Integration | new; one existing limit moved in |
| Stopping a tree that went over: only a tree this process started (a test file's job, the server's child, an orphan under the checkout), through `processes.kill_tree`, with its record | the caller's layer: `tools/run_tests.py`, `tagpup/jobs/resource_watch.py`, `resources.orphans` -- each judged by `over()` alone | Integration | new |
| The records: the machine's folder, one writer a file, a line a record, 7 days kept, the size bound, read back bounded | `tagpup/resource_records.py` (beside `tagpup.logs` and `tagpup.launcher`). Not a section of `tagpup.logs`: the logs are per home (`data/logs/`), the records per machine in `%LOCALAPPDATA%` beside the server registry, written by a test run and a sweep that are no home's; it reuses `launcher.write_json` and the logs' bounded tail read where they fit rather than a copy | Integration | new |
| A record made a warning: the kinds, the collapse, resolved or dismissed | `tagpup/services/resource_health.py` (`warnings`, `dismiss`); its one caller that logs is the server's watcher, which reads `warnings()` after each sample and writes one server-log line for each warning new since the last | Integration | new |
| Telling the owner | Needs you on the Status page (`services/activity.needs_you`, `web/activity/needs.js`) only: no line on the library pages' batch strip (owner, 2026-12-20; RH8 removed the strip line and the `resource_warnings` field RH7 added) | Integration | existing, extended |
| The graphs | `web/activity/resources.js`, route `GET /api/activity/resources` | Integration | new |

## Decisions made here (sensible defaults from the owner's directions; not owner questions)

- **No new dependency.** No psutil (owner, 2026-12-20: "No psutil unless it is clearly needed"): sockets by `netstat`, the
  card by `nvidia-smi`, the events by `wevtutil`, all through `tagpup.core.processes`; handles, threads and private bytes
  by the Windows calls `processes.py` already makes (`GetProcessHandleCount`, its thread snapshot, `GetProcessMemoryInfo`).
  No chart library: inline SVG through `web/common/dom.js`. A unit that wants either says why in its report.
- **Per machine, beside the server registry, not in a library.** Sockets, children and the card belong to the PC, not to
  a library: three libraries would hold three copies, a library file brings its migrations (one in flight at a time),
  and a test home must not see the owner's. The folder is `%LOCALAPPDATA%\TagPup\resources` (`TAGPUP_RESOURCES`), set
  per home by `config.own_home_environment` as `TAGPUP_SERVERS` is, so a test's server writes into its own home.
- **Files, not a database.** One JSON line a record; one writer a file, named `<layer>-<source>-<pid>-<yyyymmdd>.jsonl`
  (the server: `prod-8090-<pid>`; a test run: `test-run-<pid>`; the sweep: `dev-sweep-<pid>`): no lock between the server,
  a test run and the sweep, and a hand-over's two servers write two files. Kept 7 days by the file's date: any writer
  deletes older files at its start, the server once a day. Bound: a file stops taking samples at 16 MB and writes one
  `capped` record (events and kills still go in); the folder is read for the page newest first and stops at 64 MB.
  A sample is about 600 bytes: the server's 60 s net is about 0.9 MB a day, a test run about 45 KB.
- **The record**: `{"t": <local ISO time>, "layer": "dev"|"test"|"prod", "source": <who wrote it>, "kind":
  "sample"|"start"|"end"|"child"|"port"|"gpu"|"exhaustion"|"near"|"growth"|"leak"|"kill"|"capped"|"ceilings", "tree": {"pid",
  "what", "started"}, "tcp": {<state>: n}, "time_wait": n, "udp": n, "listening": [port], "children": n, "handles": n,
  "threads": n, "private_mb": n, "gpu": {"used_mb", "total_mb", "ours_on_card": [pid], "turn": <holder or null>},
  "system": {"tcp": {<state>: n}, "udp": n}, "said": <one sentence>}`; a `kill` or a `near` adds `"limit", "value",
  "ceiling", "from"` (`over()`'s: the value used, "default" or "file"), a `kill` also `"ended": [pid],
  "asked_to_stop_first": bool`; `ceilings` says what this PC's ceilings.json had that was ignored. No path of a photo, no library's name, no person in any record.
- **Unexpected**, each judged against the tree's own baseline: a listening port this tree did not bind (the server's are
  the ports `app.bind` opened); a child not in `processes.started_here()`; growth: handles, threads, private bytes or held sockets rising
  over a 6 h window by more than half the baseline with no work under way. A process naming a TagPup folder that this
  server did not start (the Funnel node, a CLI index run by hand) is recorded as related, never stopped.
- **The card.** The owner's rule (2026-12-20): "GPU by itself is fine. If the indexer is running for a particular task
  and the GPU is being used, I don't see a problem. If the indexer is not running or not really doing anything and the
  GPU is being used, that's a problem. Look for unexpected things." So the card is judged by work, not by the turn.
  Expected on it: a TagPup pid whose work is under way: it holds the turn, or it is a child of a `running` job_runs row
  or a Suggest `begin` still open (the index child baking on the CPU after giving the turn up is under way;
  `tagpup_cli.py`), or it is the server while it holds the turn or within its idle release (`runtime.py`). Unexpected,
  recorded and warned: a TagPup pid on the card with no work under way (a finished index child that has not exited, a
  model loaded outside `tagpup/ml` (#750), the server's context kept long after its idle release); this process's
  `memory_reserved()` above 0 for 120 s with no work under way. (A third state, the card's used total over its
  lowest seen by 512 MiB for 10 min with no TagPup work, was built in RH4 and is removed by RH9: in use it fired on
  the owner's own GPU work, #5486.) A CUDA context (about 200 MiB) lives until its process ends
  (measured 2026-12-20), so a pid with no work under way on the card is the signal, whatever its memory. None of these
  is a kill: the warning names the pid and what it last did; a process that stays so past a ceiling is RH6's to judge
  like any other own tree.
- **Ceilings, starting values** (set from RH5's measurement, 2026-12-20, the server in use: each at least 10 times the
  busiest measured look and at most a quarter of what Windows allows, rounded; `near` is half a ceiling). They sit far
  above the measured normal and far below Windows' limits (about 16,384 ephemeral ports).

  | Limit (one tree unless said) | Starting value | Measured in use (2026-12-20) | Windows |
  |---|---|---|---|
  | TCP sockets held, all states but TIME_WAIT | 2,000 | server 30; a test file 3 | 16,384 ephemeral |
  | TIME_WAIT on the tree's ports | 4,000 | server 5; a test file 0 | 16,384 |
  | TIME_WAIT churn, new a minute, two samples running | 1,500 | server 2; a test file 0 | about 8,200 a minute exhausts |
  | UDP endpoints | 200 | 0 | 16,384 |
  | Child processes alive | 200 | server 7 (an index and an ffmpeg); a test file 11 | -- |
  | Handles in one process | 40,000 | server 873; a test file 2,985; the test run 3,749 | about 16 million |
  | Threads in one process | 2,000 | server 105; a test file 40 | -- |
  | Private bytes of a tree | test file 8 GB; a server child 24 GB | a test file 691 MB; the server's index child about 11 GB | the commit limit, 96 GB on this PC |
  | Wall time | test file 600 s (moved from `FILE_TIMEOUT`); an orphan under the checkout 1 h | a test file 24 s | -- |
  | System-wide, recorded and warned, never acted on | TCP in the ephemeral range 4,000; UDP 4,000 | 680 / 87 (the owner's programs in it) | 16,384 |

  A server child's private bytes cannot meet both sides: ten times its index's 11 GB is above the whole commit limit,
  so it is a quarter of the limit (24 GB, about twice the index). The system-wide pair is judged only by the quarter:
  the machine's totals are not TagPup's baseline.
- **Tweaking a ceiling** (the owner, 2026-12-20: "make it easy to tweak/adjust"). `CEILINGS` holds the defaults. This
  PC's `ceilings.json`, in the resource folder beside the records (`%LOCALAPPDATA%\TagPup\resources\ceilings.json`;
  `TAGPUP_RESOURCES` moves it with them), changes any limit by its name in `CEILINGS`: a number for every layer it holds
  in, or numbers by layer, as `{"tcp_held": 3000, "seconds": {"test": 900}}`. Each check reads it
  (`resource_records.Writer.ceilings()`, handed to `over()`), so a change holds from the next check, with no restart. A
  name `CEILINGS` does not have, a layer the limit does not hold in, a value that is not a positive number, or a file
  that cannot be read is ignored, its default holding, and said in one `ceilings` record (again only when what is
  ignored changes), never a crash. RH8's Resources tab shows the limits in force (`resources.in_force`) and the file's
  path.
- **What a ceiling stops, and only that.** Only a tree this process started: in testing a file's job (the file fails,
  named, with the limit, value and ceiling); in production a child of the server (an index child, an ffmpeg) -- never the
  server, never a CLI run by hand, never another program, which are recorded and warned; in development only a shell
  or a sleep (`bash.exe`, `sh.exe`, `cmd.exe`, `powershell.exe`, `sleep.exe`) whose parent ended and whose command line
  names the checkout, a worktree of it, or the project's Claude scratch folder, older than an hour. A python under the
  checkout with no parent is recorded `orphan`, never ended: a repo-run server is started by the launcher, which exits,
  and lives for days; so does a CLI index from a closed console. Any pid in the server registry
  (`launcher.read_servers`) or in a `running` row of `job_runs` is never ended by the sweep, named so in its code.
  A shell with a live session is recorded only. Throttling and refusing work are not built.
- **A write in flight.** A server child over a ceiling is first asked to stop the way its own Cancel asks (the index
  queue's `IndexQueue.cancel`, `tagpup/jobs/indexing.py`; a batch's `batches.cancel` / `stop_all`), and given 60 s; only
  then `kill_tree`, the record saying `asked_to_stop_first`. An ffmpeg child has no cancel: it is `kill_tree`d at once,
  its scratch output removed by `clip_convert`'s own failure path; a convert writes beside the clip and moves last. What
  a kill leaves half-done is what a power cut leaves: the file journal settles it at the next start
  (`tests/test_a_crash_part_way_is_settled_at_the_next_start.py`).
- **Warnings** (`resource_health.warnings`, the one place): a kill, a `near`, an unexpected port or child, a TagPup pid
  on the card with no work under way, growth, a Tcpip exhaustion event (with TagPup's own share of the system's sockets at that
  minute), a test run that left a process or a listening port (since 2026-12-25 not told: `resource_health.NOT_TOLD` leaves the test layer out of `warnings()`, DECISIONS 2026-12-25; the Resources tab's graphs mark it). Each says what happened and when, which process, test
  or job, the layer, and what to do. Collapsed by (kind, layer, subject): one item with its count, first and last time.
  An event kind (kill, exhaustion, leak, unexpected) stays until dismissed; a state kind (near, growth, card with no
  turn) resolves itself when the newest sample no longer shows it. Dismissed keys live in `dismissed.json` in the
  resource folder, written by `POST /api/activity/resources/dismiss`.
- **Where it shows.** Needs you on the Status page is the call-out, a group `resources` beside the jobs' kinds, and
  the Resources tab marks it; the Status page only (owner, 2026-12-20): no line on the library pages' batch strip. The server's log gets one line a new warning.
- **The route**: `GET /api/activity/resources?days=7` (the samples down-sampled to at most 2,000 points a series, the
  events and kills whole, per layer and source) and `POST /api/activity/resources/dismiss`; under `/api/activity`, so
  this PC only (`security.THIS_PC_ONLY`, the Status page's rule: the admin at this PC), recorded in
  docs/SPEC_TAGPUP_GUI.md beside `/api/activity/server`.
- **The measurement never sits beside another run.** RH5 measures a `--fast` run by that run's own record: the runner
  takes `RUN_LOCK`, so the run measured is the only test run on the PC. The idle hour is
  `tools/watch_resources.py --seconds 3600 --server` against the installed server, read-only, starting nothing; each
  sample says whether `RUN_LOCK` was held, and RH5 counts only the samples when it was not.

## How it fails, and what each part does about it

- **The watcher itself leaks or hangs**: one thread, one sample at a time; a sample that runs past its interval skips
  the next and records `late`; each tool run has a 20 s deadline and is ended by `kill_tree`; the watcher's own children
  are in its `started_here()` and its own counts are in each record, so a watcher that grows warns about itself.
- **A sample on a busy box**: `netstat` over 16,000 rows is still one run; a sample that fails records `kind: "sample"`
  with `"said"` the failure and no counts -- never a zero that reads as "none".
- **Two servers / a hand-over mid-sample**: each server writes its own file and judges only its own tree; the old one's
  listeners on the same ports are another tree. The watcher is a `runtime.Background` task whose `busy()` is always
  false (a sampler, like the grids built ahead, contract row 91) and whose `stop()` returns within the drain's deadline
  after writing one `end`; it is listed in `tests/test_background_work_is_waited_for.py` with that reason.
- **Interrupted part-way**: a line is written whole or not at all (one `write` of the line, opened for append); a
  reader skips a torn last line.
- **A test home**: `own_home_environment` moves `TAGPUP_RESOURCES`; `tests/test_tests_have_homes_of_their_own.py`
  covers it, so no test writes into the owner's records.
- **Rapid clicks / two tabs on Dismiss**: dismiss is idempotent by key; `dismissed.json` written whole (`launcher`'s
  json-written-whole helper).
- **GitHub's nightly**: no Status page there; the runner's report ends with its resource lines, read from the run's log.
- **A Claude session's stray loop**: the orphan sweep records it; a ceiling stops it after an hour if orphaned and a
  shell or a sleep. A repo-run server or a CLI run with no parent is recorded, never stopped.

## Decision lines

Decision for RH1, RH2, RH3, RH4: owner, 2026-12-20: "when running, you need to be checking things like ports used, udp,
tcp, anything, gpu resources, etc to ensure that during development, testing and production that they are managed and
in a healthy state"; and, relayed the same day, "Record and report first ... every layer writes down what it used".
Decision for RH5: owner, 2026-12-20, relayed: "the starting values, with a note that they sit far above the measured
normal (from unit 0's measurement) and far below Windows' limits"; "Unit 0, the measurement, can be the first unit of the
stage if it has to run before the limits are set".
Decision for RH6: owner, 2026-12-20, relayed: "each layer also gets a hard ceiling ... it is stopped through
tagpup.core.processes.kill_tree, with a record naming what tripped and why".
Decision for RH7: owner, 2026-12-20, relayed: "A resource warning must reach the owner without them opening the Resources
tab and reading a graph ... Use the Status page's existing call-out path".
Decision for RH8: owner, 2026-12-20, relayed: "The existing Status page ... gets a Resources tab. It graphs the collected
data for the last 7 days ... Make it its own unit, after the recording units." And, asked where else a warning shows:
"Status page only" (RH8 removed RH7's batch-strip line and the `resource_warnings` field).
Decision for RH4: owner, 2026-12-20, on the card: "If the indexer is running for a particular task and the GPU is being
used, I don't see a problem. If the indexer is not running or not really doing anything and the GPU is being used,
that's a problem. You want to look for unexpected things or things that shouldn't be happening."
Decision for RH9: owner, 2026-12-20, asked whether the card's "over baseline" warning may be dropped (#5486: in
66 min in use it was over its line in 342 of 774 looks from the owner's own GPU work, no TagPup process on the
card): "Drop it (Recommended)".
Uncuttable for RH4: owner, 2026-12-20: 1,281 lines after its review rounds, about 80 over; 1,370 after the last
round's wrong (a kept card state bounded by what the look read and by six blind looks). The server's watch, its
card judged by work and the fixes its reviews required (B-6/B-23: a card warning reaches Needs you with the next
step for its own state; B-24/B-25: a look that cannot read keeps the state before it, bounded) merge together. A cut that merges the
watch without them gives the owner a warning with the wrong next step, and the reader's part alone is about 35 lines,
too few to bring it under the budget.

Steady-state writer: nothing is written to a photo or a library. Each layer's own process writes its records as it
runs (the server, the tier runner, the sweep); no command is run to keep them.
One-offs: none. RH5's measurement is two runs of tools that stay (`tools/watch_resources.py`, `tools/run_tests.py`).

## Cuts (each one merge within the budget, each leaving the trunk whole)

1. **RH1, the looks and the records** (Integration; the card's function Views and AI): `processes.started_here` and
   `counts`; `core/resources.py` (netstat, wevtutil, a tree's snapshot, `CEILINGS` with the starting values above,
   `over`); `gpu.card_use`; `tagpup/resource_records.py`; `TAGPUP_RESOURCES` in `own_home_environment`. Nothing calls
   them yet but their tests. ~700 lines.
2. **RH2, the test layer records** (after RH1): the tier runner writes its run's and each file's records, its report
   ends with the run's peaks, a file that left a process or a listening port is recorded `leak` (not yet failed).
   ~400 lines.
3. **RH3, the development layer** (after RH1): `resources.orphans` (the sweep, records only) and
   `tools/watch_resources.py` (`--seconds N [--server] [--out]`, `--sweep`). ~450 lines.
4. **RH4, the production layer** (after RH1, RH3): `tagpup/jobs/resource_watch.py` on the server's background tasks:
   the events, the 60 s net, the baseline, the unexpected, growth, the Tcpip events, related processes, the 15 min
   sweep when the home is a checkout; layer `dev` when the server runs from a checkout. It does not touch
   `services/activity.py` (RH7's), so RH4 and RH7 run side by side. ~700 lines.
5. **RH5, the measurement** (after RH2, RH3): one idle hour of the installed server and one `--fast` run, by the tools
   above; the plan's Live count gains a "Measured" block, the ceilings table and `CEILINGS` take the values. ~60 lines.
6. **RH6, the ceilings act** (after RH4, RH5): `over()` called by the runner (the file fails and is named; its
   `FILE_TIMEOUT` read from `CEILINGS`), by the server's watcher (ask to stop, 60 s, `kill_tree`), by the sweep (orphan
   shells only); `kill` records; a scenario where a launcher-started server pid under the checkout, its parent gone,
   survives the sweep. ~600 lines. Each of the three checks, and the
   runner's `FILE_TIMEOUT`, calls `over(..., changed=writer.ceilings())` (this PC's `ceilings.json`, read at each check)
   inside a guard, since `ceilings()` can raise OSError; a test that a value in the file changes what acts, and a guard
   that every `resources.over(` in `tagpup/` and `tools/` passes `changed`. Its subject is a server child's tree alone
   (the index child), not the server with its children: the measurement's tree passed 12 GB twice at an index's
   start (14,338 MB), the child alone never; a test seeded from those two looks. A `near` is written only for a
   ceiling that acts (`system_tcp_ephemeral` is warned only: its half, 2,000, sits within three times the 680 the
   owner's other programs reached).
7. **RH7, the warnings** (after RH1): `services/resource_health.py`, the `resources` group in `needs_you`, needs.js
   drawing it, the dismiss route, the batch strip's line (merged; the line is removed by RH8, owner 2026-12-20). ~600 lines.
8. **RH8, the Resources tab** (after RH4, RH7; shows the last `ceilings` record and the file's path beside the limits in force): `GET /api/activity/resources`, `web/activity/resources.js` (SVG lines:
   sockets by state with UDP and TIME_WAIT, ports listened on, children, handles, card memory; marks for kills,
   unexpected ports and Tcpip events; a layer filter), the limits in force and where each comes from (`resources.in_force`
   with `Writer.ceilings()`) and the path of this PC's ceilings.json, the spec row; and removes RH7's batch-strip line and the
   `resource_warnings` field of `/api/activity/batches` with their tests and spec words (Status page only). ~700 lines.
9. **RH9, the card's over-baseline state removed** (after RH4; Views and AI, Integration): the arm in
   `resource_watch._card_judged`, `_State.baseline` / `over_since`, `resources.CARD_OVER_MB` / `CARD_OVER_SECONDS`,
   `resource_health.CARD_STEPS["over baseline"]` and their tests; a scenario that the card filling with no TagPup
   process on it writes no `gpu` record. Deletes; adds only the scenario. Live: 0 `gpu` records on this PC.

As built (2026-12-20). RH1 12f4b976d, RH2 b19103c6a, RH3 edd122435, RH7 3151e17d5, RH4 c71e0a725 (run 1);
RH5 af39d856b, RH8 82d848aad, RH6 9e1546917 (workflow, 12:09-13:50); stage end 5fc6c36e6: the one `--fast` found
5 files red, two from the RH4 stage's end (the no-jobs guard read two docstrings as servers, 1199d9382; the axis
guard and the watch's thread-local, which holds one run's memory and no library, named in HOLDS_NO_LIBRARY,
5fc6c36e6, reviewed by the data owner), one from RH6 (d5997ed2e), one from HEVC H2a (b46cc9f26) and the coverage
map by age; node 2965/0. RH5 kept the ceilings in the table above (the private-bytes pair at a quarter of the
commit limit, B-3); RH6 stops a server child's tree (asked first through the index queue's stop file, 60 s) and a
test file's job, writes `near` for the server and related trees, never stops them, and ends an id only with the
start time it was judged by. RH8's tab reads `ceilings.json` without writing (`resource_records.ceilings_read`).
RH9 5daf43235 (owner on #5486: "Drop it"): the card's over-baseline state removed, a card filling with no TagPup
process on it writes no `gpu` record. The coverage map remade at 5fc6c36e6 (GitHub run 50686509423) 31cd70c0c;
#5487 (the three files red after RH4) fixed 199cee1c3.

Proposed to the main session (a hook and CLAUDE.md are not a worker's): a PreToolUse hook refusing a Bash `until` or
`while` loop with `sleep` and no `timeout` or deadline (the dead session's four loops); a SessionStart hook running
`tools/watch_resources.py --sweep`; and, after RH3, CLAUDE.md's "Watch an OS-level symptom" line naming
`tools/watch_resources.py`, with `tools/watch_processes.ps1` deleted once it also logs spawns. The owner approved all
three (2026-12-20); the main session makes them after the stage.
