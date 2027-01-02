# Working on TagPup

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 Faces page Spec](SPEC_FACES.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
---

Notes for changing this codebase: how to run things, how the tests work, and the traps
that have cost real time. The specs describe what the system does; this describes what
it is like to work on. [ARCHITECTURE.md](ARCHITECTURE.md) describes where the code is
going, and [findings.md](findings.md) tracks known problems.

## Running things

The virtualenv has `python.exe` but **no `pip.exe` and no `Activate.ps1`**. Invoke the
interpreter by path:

```
.venv/Scripts/python.exe -m pip install ...
.venv/Scripts/python.exe -m unittest discover -s tests -t . -p "test_*.py"
.venv/Scripts/python.exe -u tagpup_cli.py --db ridge-track.db index "D:\path\to\folder"
```

**The packages are two lists and five locks.** `requirements.txt` is the runtime list (what `tagpup/` imports),
`requirements-test.txt` the test list over it (what only `tests/`, `tools/` and `scripts/` import). A name added to
either is locked before it is used: `.venv/Scripts/python.exe tools/lock_packages.py` (uv on PATH, or named by `UV`)
writes, with hashes, for Python 3.11.9: `locks/cpu.txt` (GitHub's runs), `locks/cu121.txt` (a server's) and
`locks/test.txt` for Windows, then `locks/linux-cpu.txt` and `locks/linux-test.txt` for Linux x86_64 at the Windows
locks' versions but those of torch, torchvision and the sympy torch drags (`APART_ON_LINUX` in the tool, each at the
version it names): Linux takes a torch past 2.5.1, the last release with CVE-2025-32434 (a `weights_only=True` load
runs code), which Windows cannot leave (PyTorch's CUDA 12.1 index ends at 2.5.1). A torch is named there only once its
photo, text and face vectors are proven against 2.5.1's (the tool's comment says how); 2.16.0 has no `torch.jit.load`,
which loads the face detector. It keeps every version the locks already pin; `--upgrade-package NAME` takes a
newer one. It stops at the first lock uv refuses, the locks before it already rewritten: a refusal at
`locks/linux-cpu.txt` or `locks/linux-test.txt` can be a package with no Linux wheel (every lock is of wheels alone).
`tests/test_github_tests_what_a_server_installs.py` fails a list and a lock that disagree. GitHub installs the locks
with uv (`tests.yml`); this PC's `.venv` is installed by hand as before, and nothing syncs it.

The suite is `unittest`; **pytest is not installed**. A plain `-m unittest tests.<file>`, or the discover above, runs in
a temporary home of its own whatever `TAGPUP_HOME` says (`tests/__init__.py`); a test file run directly, or a discover
without `-t .`, is refused by `tagpup.config.home()` unless the test makes its own home (#5842).

**ffmpeg is a prerequisite** of the server and of the CLI's `index`, `thumbs warm` and `sync --apply` (owner,
2026-11-06): `winget install Gyan.FFmpeg`. Without it they start nothing and say so (`tagpup.config.ffmpeg_problem`);
an install says it too, and installs. The tests that make clips need it as well.

**A server run from the repository reloads on `.py` changes** (`scripts/reloader.py`). Saving any Python file
restarts it, which drops every piece of in-memory state — the index queue, the identify cache — and can leave an
indexer subprocess running with nothing watching it. Check for a running server before editing, and run long indexes
through the CLI where no reloader can reach them.

**Run the apps from an installed copy** to stop that. `scripts/install_app.py` (a dry
run; `--apply` to install) copies the code into `%LOCALAPPDATA%\TagPup\versions\<when>-<commit>`
and writes `TagPup.cmd` and `TagPup CLI.cmd` beside
it (and removes the old `TagTuner.cmd` and `TagTuner.lnk`). They run that copy with `TAGPUP_HOME` set to the checkout, so `data/` -- the
libraries, which hold their own settings -- stays where it is. Saving a file in the repository changes nothing they are
running. To update, install again; the two versions before stay, and `current.txt`
names the one the launchers start.

**Switching a library's photo model** (phase 5; docs/SPEC_TAGPUP_CLI.md, `embed-photos` and `set-photo-model`),
through `TagPup CLI.cmd`, with `--db` naming the library, one library at a time:

1. Back up first: `snapshots list` shows a daily from today. The running app takes one each day (the scheduled job
   `snapshots`); with none from today, run that job now from the Activity page. The CLI has no command to take one.
2. `embed-photos --model ViT-SO400M-14-SigLIP2:webli`: the dry run counts the photos to embed, those with no file, and
   the time (about 40 minutes for photo_index). Then the same with `--apply`, logged (redirect it). Ctrl+C stops it
   after the photo under way; run it again to make the rest. Repeat until it embeds nothing new.
3. `set-photo-model ViT-SO400M-14-SigLIP2:webli`: the dry run says the gate's counts and whether the switch passes, and
   how many words Suggest will make again. Then with `--apply`: note the change id it prints; `undo <id> --apply`
   switches back.
4. `.venv/Scripts/python.exe tools/doctor.py --db <library>`: the library's checks after the switch.
5. Once the owner is content with the new model (the switch can be undone until now): `retire-photo-vectors`, the dry
   run naming the own key, the photos holding it, and the old key's vectors and words that go. Then with `--apply`, the
   apps closed: a snapshot first (the way back; the change's undo and the switch back are refused after it). Then
   `compact`, with the apps closed, gives the space back.

The old model's vectors stay beside the new until step 5; nothing reads them after the switch.

**Logs are in `data/logs/`**: `tagpup_web.log` (the one server) and `tagpup_mcp.log`, one per
program, rotating at 5 MB and keeping five old files. The server's holds everything its console
shows, plus every request slower than a second (`slow: GET /api/... took 2.31s`) and
every request that failed, with its traceback. Look there before reproducing a report.
Each run of the indexer writes a file of its own (`indexer-<library>-<started>-<pid>-<n>.log`, `tagpup.logs.run_log`),
the CLI's `index` too; the CLI's other commands log to the console only: redirect it when it matters.

**Time a click, in a sandbox.** `scripts/measure_identify_faces.py` copies a library
(SQLite's backup API; the original opened read-only), snapshots the code, runs the server
on it as its own process with the sandbox as `TAGPUP_HOME` on a free port, drives the
Identify grid in headless Chromium, and deletes the sandbox afterwards, saying so if it
cannot. It times Ignore Cluster by default and New Person with `--action new-person`,
each from the click until the page is usable again. Take the baseline with it before a
change and the result with it after ("Performance work", below).

**The suite's tiers.** `tools/run_tests.py --fast` runs only the fast tier (`tests/tiers.py`): scenario tests, which run
a whole job, a crash or two writers at once, slow ones, the hand-over and the 68,000-photo library, and the page tier,
the `tests/frontend/*.test.mjs` files (175 on 2026-12-09) (each run as `node --test <file>`; never the folder, which holds `harness.mjs`),
are left out; `--no-slow` leaves out slow and page. The default is every tier, run once at a feature's last stage end on its merged trunk here (owner, 2026-12-30, 2026-12-31; another stage end runs the test files its owners named at planning) and by GitHub's nightly run on the trunk: about 3,600
Python tests and 2,200 page tests; the page tier alone is about 2,550 file-seconds, about 320 s across 8 processes
(2026-11-24; four at most from 2026-12-10, twelve since 2026-12-30). `--fast` took 215 s with four (306 files, 2026-12-10); every tier took 716 s with twelve (744 files, 2026-12-30). `--owner` and `--scenarios` run an owner's Python files and print the `node --test` line for its page
tests. `--size sqlite` runs only the files that start no process (pure and sqlite; `tests/owners.py` SIZES, derived
from the names each file uses and kept by `tests/test_every_test_file_has_its_size.py`, which prints the lines to
paste). `--owner X --size sqlite` took 1 to 47 s an owner (2026-11-24, 8 processes); data's 47 s is the slow tier's
`test_roots_at_scale`, and 15 s with `--fast`. A Flask app counts as subprocess. A file that fails is run once more alone: if it passes, the report says "flaky: passed alone" and keeps the first
output; if it fails twice it fails.

**The suite also runs on GitHub** (`.github/workflows/tests.yml`, owner 2026-12-11): every tier each night on the trunk (10:00 UTC; a schedule runs from main's copy of the file, so it starts once main holds it), and by hand (the Actions tab's Run workflow, or `gh workflow run tests.yml --ref <branch> -f tier=all`, `fast` or `map`). No release waits on a run here (owner, 2026-12-31). No push starts a run (owner, 2026-12-30): a stage end's run here is the stage's check (its owners' pick; the whole suite at a feature's end, owner 2026-12-31). A run tests its own commit and is named for its tier (`tests, tier all`). A Windows machine, Python 3.11 in `.venv`, the versions in `locks/cpu.txt` and `locks/test.txt` (CPU torch), ExifTool 13.69 (13.59 left SourceForge, 2026-12-15: a pinned version 404s once the next is out, so the pin is moved, not mirrored) and ffmpeg. The checkout has no `data/`, so a test that reached a real library would fail there. ExifTool's kept answers and the corpus are saved by the nightly run and read by every run after it. A failed run's `data/logs/run_tests-*.log` is kept as the run's artifact.

**Releases** (`.github/workflows/release.yml`, docs/plans/server-install-and-updates.md, U2): a run started by hand on `main` (a feature's last stage end starts one once the whole suite is green here, `-f commit=<that sha>`, refused unless it is `main`'s tip; owner, 2026-12-31: no GitHub run of the suite gates it) makes a **prerelease** of `main`'s tip on the public repository, named `<UTC stamp of the commit>-<12 characters of it>`: a zip of that commit's code (`scripts/code_snapshot.py`'s list: the folders, the launchers, the locks), `release.json` (the commit, the schema's `LATEST` and `BASELINE`, each lock's SHA-256, the oldest host it runs under), the server's installer (below) and `SHA256SUMS`, each attested. `scripts/build_release.py <commit> <folder>` builds one here exactly as GitHub does, and refuses one whose zip is not the code or whose own `tagpup_web.py --check` fails (the server's launcher, what it imports at start, and ffmpeg; a module only a route, a job, the CLI or a model loader imports is not tried there, the `tests` run before it is). A run started on another branch makes none, and never holds up one that does. Nothing marks a release latest: **the owner promotes one** on the release's page, in two steps, since GitHub never lets a prerelease be the latest: clear "Set as a pre-release", then tick "Set as the latest release". A server takes only the latest (Q1). Prereleases older than 30 days are deleted; a promoted release is kept because it is no longer a prerelease. Before turning immutable releases on, promote one published release once with them on, to see the pre-release mark can still be cleared: if it cannot, no release could be promoted. The attestation proves this repository's `release.yml` on `main` made the assets; the commit a release is of is its `release.json`'s.

**The server's installer** (`scripts/Install-TagPup.ps1`, docs/plans/server-install-and-updates.md, U6 and "The
service installs itself"; its security model in one page: docs/SERVER_SECURITY.md): attached to every release beside the zip, in its `SHA256SUMS` and attested with it. Run on a
server in an administrator's PowerShell, with `-Repo <owner>/<repo>` and `-Channel latest` (or `prerelease`) typed by
the administrator, it works in `<tools>` and a folder of its own, and makes the home and `<home>\app` once, empty:
nothing under either is read, written, removed or opened, since the service's account, `NT SERVICE\TagPup`, writes both
and a link it put there would steer an administrator's run (#6098, #6102; I87). Each is made protected, granting
Administrators and SYSTEM, and `NT SERVICE\TagPup` Modify (on the folder itself without Delete, so that account can
neither remove nor rename it; it may still empty `<home>\app` and make that folder a junction, which every run's look
refuses before it reads or writes), no one else (owner, 2026-12-30, "No other account"), the rights given in the call
that makes it and never set after (I88): the owner's own sign-in opens `D:\TagPup` only elevated, and Explorer's
Continue gives that account a right on it for good, which every run after says with the command that takes it away. A
home in `<tools>` (or `<tools>` in it), on a `subst`, mapped or non-NTFS drive, that is a link, under one, or that is
there holding what the installer did not make (the data drive's own TagPup folder, or one inheriting the drive's
Authenticated Users Modify) is refused, nothing granted: name a new one, or empty it and copy what it held in after the
run. One the installer made whose owner, inheritance or entries were changed since is refused, what differs said with the
command that puts it back. Never `icacls` the home or anything in it but with the commands the installer names, each on the
folder itself (`icacls <home> /remove:g *<sid>`, `/grant`, `/inheritance:r`, `/setowner`), never `/T`, whose walk follows a
junction the service's account put there. It refuses a `<tools>` under a folder that is a link or that another
account owns or may delete, empty or change the rights of, sets `<tools>` administrators-only on every run (owner
Administrators, a protected root, everything beneath reset by `icacls /T`; never asked file by file; one it did not
make is made again when empty and refused when not, since `icacls /T` follows a junction and setting rights takes out
no file another account put there), and downloads gh 2.102.0, ffmpeg (the BtbN month-end gpl build `locks/ffmpeg.json`
pins, NVENC included, from the release of `-Repo` mirroring it; `-Ffmpeg <zip>` names that zip downloaded already) and
uv on every run, each refused unless its zip's SHA-256 is the publisher's pinned in the script, gh and ffmpeg unpacked
into a `<tools>\gh`, `<tools>\ffmpeg` made anew: nothing is
taken from where a program was found. It asks gh whether it is signed in (`<tools>\gh\gh.exe auth login` signs it in)
and keeps Python 3.11.9 in `<tools>`; the service's XML names `<tools>` (`--tools`) and the host gives its server a PATH
of those folders and System32 alone (I81). Never grant a right inside `<tools>`: if one was granted, remove the folder
before the next run, since setting its rights again takes out no file put there meanwhile. It downloads the newest
release of `-Channel` (or takes `-Release <zip>`, its `SHA256SUMS` and `attestation.jsonl` beside it, as a release
publishes them), checks its hash and attestation before running any of it (a given zip, `-Release`'s and its
SHA256SUMS or `-Ffmpeg`'s, is read only as a copy in an administrators-only folder), and drops it for the host:
`<tools>\drop\<tag>` holds the zip, its SHA256SUMS and bundle and the code it unpacked, made anew on each run (kept when
it holds those bytes), every other drop removed. Then that release's own `install_app.py --service` writes the host
(`<tools>\host\start.py`) and WinSW's exe and XML (`<tools>\service`), and the installer registers the service through
the service manager (`sc.exe`; WinSW is never run elevated, it would write its log in `<home>\app\service`): as `NT
SERVICE\TagPup`, never LocalSystem, `"<tools>\service\TagPup.exe"` quoted its program, on demand until its required
privileges are `SeChangeNotifyPrivilege` alone and the account, the program and the privileges are read back, only then
automatic (delayed), its restart on failure set last. It does not start it. Every run reads them first, before `<tools>` is set, and stops when they are
not as set, nothing written (a service changed to LocalSystem: stop and delete it, `sc.exe stop TagPup`, `sc.exe delete
TagPup`, then run the installer again); one a run ended part way (it has no restart on failure yet) is completed; one
disabled or set on demand since (`sc.exe config TagPup start= disabled`) is left as it is, said, never set automatic. It installs no version: the host installs the
drop at its start, as the service's account, by the path every update takes (`tagpup.deploy.install`), when it is newer
than the version `<home>\app\current.txt` names. Last it asks over loopback what answers on `-Port` (`/api/server`) and
says so; that decides nothing. Run again it repairs, the server left running: the host takes a newer drop at its next
start, and the server's own update check takes a newer release of the channel as it comes. Let the service's first
start finish (WinSW's log says `TagPup <tag> is installed from <drop>`) before running it again: a run that fetches a
newer release removes the drop the host is installing from, that install fails, and the service stops until it is
started again, when it takes the newer drop. `-WhatIf` prints each step
and runs nothing. A service's `<app>` is `<home>\app`, always (`-To` names a rehearsal's alone); `<tools>` is
`Program Files\TagPup` unless `-Tools` names another, a new or empty folder on this machine's own disk (not a `subst`
or mapped drive) in a folder only administrators may write: an administrator's run of the installer runs what is
there.

**Before the service's first start** (the owner, on the server):
1. After the installer's first run, in an elevated window, copy into the home the libraries and `machine_roots.json`
   (where this machine keeps each root of the libraries; a home without it is said by the host, whose server maps no
   root until it is there) first, `robocopy <from> <home> /E /XF machine.json`, and only then this machine's
   `machine.json` (from the private repository: its repo, channel, variant and doors; a repo other than the service's
   `-Repo` stops the host, said), on a line of its own, `robocopy <from> <home> machine.json`. The service is automatic
   already, and the host stops while the home holds no `machine.json`: copied last, a restart during the copy starts no
   server over a half-copied library. robocopy's default copies no rights, so each file takes the home's (never `/SEC`
   or `/COPYALL`). The installer reads none of them.
2. Each photo root grants `NT SERVICE\TagPup` read (`icacls <root> /grant "NT SERVICE\TagPup:(OI)(CI)RX"`), or Modify
   (`(OI)(CI)M`) for the roots TagPup writes (tags, renames, the Recycle Bin), one root at a time; never a right given
   through Administrators, which the service's account is not in.
3. Never `install_app.py --local-build` for a server, and never a drop's `install_app.py --release` run elevated (it
   refuses an elevated administrator and a system account, I86): the host installs it.
4. A service that stops at once says why in WinSW's log, `<home>\app\service` (an account refused, a `machine.json`
   of another repository, a drop that did not install).
5. Start it through the service manager once the home holds them, `machine.json` the last: `sc.exe start TagPup`, or
   run the installer again, which starts it when the home already holds `machine.json` (never WinSW's `TagPup.exe`
   run elevated). It starts by itself at each boot after.
6. At the move, before the cut is kept: Python, uv and ffmpeg run under the service's one privilege,
   `SeChangeNotifyPrivilege`. WinSW's log shows the first start's install (uv building the environment) and the server
   answering, and a video's thumbnail is made on the card (ffmpeg's NVENC). One that fails for a privilege it lacks
   (`sc.exe qprivs TagPup` names those it holds) is not given another without a new decision.

**The rehearsal on the desktop** (the owner's, in a home of its own; nothing of the installed TagPup, its libraries or
its ports is touched): `-NoService` registers nothing and grants nothing; it marks `<tools>` so, which lets the host
run in a window that is not elevated, and writes that window's command beside the XML.
1. An empty folder outside the checkout as the home (`<home>` below), holding `machine_roots.json` (`{}`) and
   a `machine.json` of the private repository's with `"variant": "cpu"` (the CUDA lock's environment is 5 GB) and no
   `doors`; and an empty folder beside it for uv and Python (`<tools>`).
2. A release's assets into a folder of their own (`<assets>`): `gh release download <tag> --repo <owner>/<repo> --dir
   <assets>`.
3. Check the installer before running it: `gh attestation verify <assets>\Install-TagPup.ps1 --repo
   <owner>/<repo> --signer-workflow <owner>/<repo>/.github/workflows/release.yml --source-ref refs/heads/main
   --deny-self-hosted-runners`, and its `Get-FileHash` against `SHA256SUMS`.
4. In an administrator's PowerShell of the account step 5's window is (the key is granted to it alone): `powershell -NoProfile -ExecutionPolicy Bypass -File
   <assets>\Install-TagPup.ps1 -TagPupHome <home> -Repo <owner>/<repo> -Channel prerelease -Tools <tools> -Release
   <assets>\TagPup-<tag>.zip -Port 8190 -NoService -WhatIf`, then again without `-WhatIf`. 8190, not 8090: the
   installed TagPup answers there (the installer says what answers on the port).
5. In a window that is not elevated: `<tools>\service\Start TagPup host.cmd`. The host installs the drop as the
   owner's account (what the install said in `<home>\app\host\install.log`) and starts it on 8190; Ctrl+C stops both.
   Run elevated, it is refused.
6. Run step 4 again (without `-Release`, for the channel's newest), the host left running: the drop is kept, or the
   newer one dropped, which the host takes at its next start (Ctrl+C, then step 5).
7. Afterwards: remove `<tools>` and `<home>`: a `<tools>` marked `-NoService` lets the host run in any window not
   elevated (a service install of it removes the mark).

**A test run takes its turn, fits the machine, and leaves nothing** (2026-12-09: eleven `--fast` runs at once, from
agents in worktrees of their own, held 76 GB of commit, the oldest five hours on, and Windows ran out of it, taking the
editor, the browser and the sessions; `tests/test_a_test_run_takes_its_turn_and_leaves_nothing.py`, I24).
- *One run at a time on the machine.* `tools/run_tests.py` holds a lock on `%TEMP%\tagpup-run-tests.lock`, the same
  for every worktree and the main checkout, for the whole run (`tools/test_map.py` and `affected_tests.py --run` too). A
  second run waits, saying once which run holds it (its pid, checkout and start) and again each minute, and starts when
  it is let go; a run killed lets go with it.
- *Jobs from the free commit.* `--jobs` defaults to at most 12, fewer when the machine's available commit above a floor of
  8 GB holds fewer files of 1 GB (`FLOOR`, `PER_FILE`, `MAX_JOBS`). Below the floor a run refuses at once, saying the
  commit free and the floor; a lane waits before its next file while the machine is below it. A whole `--fast` run's
  processes peaked at 1.5 GB (2026-12-10), where each of eight files at once could hold 2.4 GB before.
- *Nothing left running.* Every process a run starts, and theirs, is in the run's job (`processes.end_with_this_process`
  on its own id): killing the run, from Task Manager too, ends them all at once, a `tests/own_home.py` reaper with them
  (its homes are then left in `%TEMP%`, until the next run deletes them at its start and says how many: each
  process's list of its homes is named by its id and start, `own_home.left_by_ended_processes`). A finished run gives what its files left (the reapers deleting their homes)
  120 s (`LEFT_WITHIN`). A file past a ceiling of the test layer (`tagpup.core.resources.CEILINGS`, this PC's
  `ceilings.json` changing any: still running after 600 s, ten times the slowest; 2,000 TCP sockets held; 200 children;
  40,000 handles; 8 GB private) is ended with everything it started and fails naming the limit, its value and its
  ceiling, a `kill` record beside it; a file that left a process of its own running (its `leak`) fails too, naming it.
  Each file runs in a job of its own inside the run's
  (`processes.Job`, joined before its first instruction), so what a file started is that file's, never another lane's:
  a file whose process has ended while something it started still holds its output is not a timeout; 30 s on
  (`HELD_WITHIN`) what is left in its job is ended, and it keeps its exit code and output, with a line naming them.
- *One BLAS thread.* Every test process does its BLAS on one thread (`tests/__init__.py`: `OPENBLAS_NUM_THREADS`,
  `OMP_NUM_THREADS`): OpenBLAS reserved a buffer for each of 16 threads, in numpy's copy and faiss's, 2.4 GB of commit
  before a file's first test; 23 MB on one. The programs set their own the same way, first in each entry point
  (`tagpup.core.math_threads`: the MCP one, the server and the CLI four), which a test run's one keeps. The discover command above names the checkout as the top folder (`-t .`),
  so each file imports as `tests.<file>`, as the runner runs it, and the package first; without it `discover -s tests`
  never imported the package and its one process loaded numpy on every thread (#4250).
- *What it used, written down* (docs/plans/resource-health.md, the test layer;
  `tests/test_a_test_run_writes_down_what_it_used.py`, I24). A run holding the lock writes
  `%LOCALAPPDATA%\TagPup\resources\test-run-<pid>-<day>.jsonl` (`tagpup.resource_records`; a test's runs, their own
  folder): a `start` naming the checkout, a `sample` about every 5 s of its job (a tick each, whatever a look costs) (sockets by state, UDP, TIME_WAIT and how many a
  minute, children, handles, threads, private bytes, the card), each file's `end` with its peaks and the ports it
  listened on, a `leak` for a file whose process ended while its job still held a process of its own (its own_home
  reaper and a console host are not one) naming the file, the pids and the ports, the same for what still runs 120 s
  after the last file, and the run's `end`; a run killed leaves no `end` ("ended unrecorded"; a run keeps one file from its start, past midnight too). A look that fails is a
  sample saying why, never a zero, and the files run on. The report ends with `Resources (...)`: the run's peaks, the
  file with the most of each, the card, and each leak -- the lines GitHub's nightly log keeps. Nothing fails for what
  it used yet; the ceilings act from RH6.

**The suite's times.** Every run, green or not, keeps each file's time in `tests/.durations.json` (with each file's test
count, `_tests`) and each Python test's in `tests/.test_durations.json`; both are generated by the runner, ignored by git
and never edited by hand. A file run again alone keeps its second time; a deleted file's key goes at the next run. Each
save merges into the file on disk under a lock and replaces it whole, so a run stopped part-way leaves the last whole file
and a second run at once does not spoil the first's. `tools/run_tests.py --slowest 20` prints the 20 slowest files and
tests recorded, and runs nothing: the numbers a speed change is measured against (docs/plans/fast-trustworthy-test-suite.md). A feature's last stage ends with one run of the whole suite on its merged trunk, here; another stage, with the test files its owners named at planning (the page tests with it; owner,
2026-12-30), never beside another run (two or three at once on one machine tripped load-sensitive tests); a feature's last
stage end then starts the release of main without waiting for it (no GitHub run of the suite gates it), and GitHub runs
every tier each night as a safety net. A break either finds goes back to the worker
with the file names, and a change made after a review runs only the files it touched.

**ExifTool's answers are kept for the tests** (owner, 2026-11-24; `tests/exiftool_replay.py`, scenario I16).
`tools/run_tests.py` gives each file's process a keeper by default: a command it has seen before for the same file bytes,
arguments, config and ExifTool is answered from what it kept (its output, and the bytes of each file it wrote), with no
ExifTool started; a command it has not runs the real ExifTool and is kept, unless ExifTool failed it (a file held
open fails a write once, and that is no answer to replay). The kept answers are the machine's, shared by
every worktree, in `%LOCALAPPDATA%\TagPupTestCache\exiftool` (one folder per ExifTool installed), trimmed after each run
to 1 GB, the entries used longest ago first. `--real-exiftool` runs every command for real and keeps each answer: **run it only when the ExifTool installed changes
(a new version also misses every key, so replay re-records by itself) or when code that directly shapes what ExifTool is
asked or how it answers changes (`tests/oracle.py`: nothing in the product starts it); never as part of every full sweep** (owner, 2026-11-24), and it refreshes what is kept. It runs the product's own DocumentID
mint and starts ExifTool at `with` (a replay run mints from a seeded generator and starts ExifTool
only for a command it cannot answer). A file run alone with plain
`python -m unittest tests.<file>` is never given a keeper: every command is ExifTool's (set `TAGPUP_TEST_EXIFTOOL=replay`
to give it one). The files whose claim is ExifTool's own behaviour (its process, its encoding, its errors, what it does
with a fault, its writes compared with TagPup's) always run it: `STAYS_REAL` in `tests/exiftool_replay.py`, each with
its reason. A test that passes replayed and fails with `--real-exiftool` is a hidden input the key misses: a finding.

**An install hands over to the running server.** Each launcher installs a newer clean commit, then replaces a server
of another version still running once it has finished its work; `scripts/install_app.py --apply` does the same itself:
it waits for the running server's work, ends it and starts the new version on the same ports with no window, so an
open page shows the "updated" banner (`tagpup.launcher.hand_over`). `--no-restart` only installs. An install refuses a
`--home` holding no library.

## Performance work

Read this before claiming anything got faster. Every line of it was paid for by
shipping a "43s → 0.19s" result for a screen that was exactly as slow as before.

**A performance claim is a claim about a user action.** The unit is the thing the
person described — "ignoring a cluster is slow" means click Ignore Cluster, wait until
the app is usable. Not an endpoint, not a query, not a function. If the report names a
click, the result names the same click or there is no result.

**Measure the scenario, not your hypothesis.** The failure was measuring
`POST /exclude` then `GET /person-matches` — a pair of calls the app never makes,
invented because the suspect was the server. It made the hypothesis look right while
the real cost, a full DOM rebuild in the browser, was never in the number at all. Ask
what the app actually does on that click, in order, and time exactly that.

**Baseline first, with the harness that will report the result.** Reproduce the
reported slowness before changing a line. A harness that cannot reproduce it is not
measuring the reported thing, and every conclusion drawn from it afterwards is about
something else. If the baseline comes out fast, the harness is wrong — not the report.

**The browser is half the system.** Server timings are a diagnosis, never a result.
Rendering tens of thousands of cards, clearing tens of thousands of `img.src`, and
rebuilding the DOM cost seconds, and no server timing can see any of it.
`scripts/measure_identify_faces.py` drives the real app in a real browser; use it, or
write its equivalent for the screen in question.

**Usable, not merely returned.** A page that removes the cards and *then* blocks for
ten seconds rebuilding passes a "are the cards gone" check. Wait for the main thread
as well.

**Validate in a sandbox; never in the app somebody is using.** Copy the library, copy
the code, give it its own `TAGPUP_HOME` and a free port, and run it as a separate
process. All four, not some of them — a copy on a different port that still lives in
`data/` shows up in the database picker of the app they have open, and code run from
the repo shares the reloader with their server. `scripts/measure_identify_faces.py`
builds that sandbox and deletes it afterwards; measurement runs should leave nothing
behind and nothing changed.

**Delete what you created, and say so if you cannot.** The first version of that script
used `rmtree(..., ignore_errors=True)` and quietly left 2.7 GB in the temp directory on
every run, because Windows had not released the server's file handles yet. Retry, then
report.

**Don't edit `.py` while somebody is testing from the repository.** The reloader
restarts the server and wipes every in-memory cache, so their run and yours are both
measuring a cold start. Say when you are about to, or wait. (The installed apps are not
affected.)


## Tests

| suite | command | count |
| --- | --- | --- |
| Python | `.venv/Scripts/python.exe -m unittest discover -s tests -t . -p "test_*.py"` | 3,603 (the loader's count, 2026-10-16) |
| Python, across the cores | `.venv/Scripts/python.exe tools/run_tests.py` | the same |
| Python, what a change affects | `.venv/Scripts/python.exe tools/affected_tests.py --run` | a subset |
| Frontend | `node --test tests/frontend/*.test.mjs` | 1,586 (2026-10-16) |
| Lint | `.venv/Scripts/python.exe -m ruff check .` | runs inside the Python suite |

`tools/affected_tests.py` picks the test files that import what changed since the last
commit (`--since` for another point), directly or through other modules, or name a
changed file; use it while working. A change to a core module (`paths`, `db`, `schema`)
reaches most of the suite anyway. The full suite runs once at a feature's end on this PC and each night on
GitHub (owner, 2026-12-30): what a test reaches through a subprocess or a file named at run time is not an
import.

For a file of `tagpup/`, it asks the per-test coverage map first (`tests/coverage_map.txt.xz`, made by
`tools/test_map.py`): the tests that entered a function the diff changes, by name (`--tests`), not
every file importing the module; a change that runs at import (a module or class body, a def line, a
decorator) reaches every test that entered the file. The map is by function, not line, traced in each
test's own process and threads (coverage.py is not in the venv); a test file that starts a Python
child, failed or wrote nothing is taken by its imports as before. `tools/test_map.py covers
tagpup/x.py[::name]` lists the tests that reach a function, `tools/test_map.py unique <test or file>`
what only it reaches: the input for retiring a test (docs/plans/fast-trustworthy-test-suite.md), with
the charter, since coverage says what ran and not what was checked. The map is made again by the tool
on a clean tree and committed, never edited; `tests/test_coverage_map.py` fails when it was edited or
`tagpup/`/`tests/` changed more than a day of commits after the commit it names.

`tools/run_tests.py` runs each test file as its own process across half the cores, each
with a `TAGPUP_HOME` of its own. A file that named the checkout's own `data/` or
`config.ini` -- or imported a test file that did -- would run in a lane of its own, one
after another; none does since the tests moved into homes of their own
(findings.md, #14), and `tests/test_tests_have_homes_of_their_own.py` keeps it so.
A failed run's output is also kept in `data/logs/run_tests-<time>.log` (the last ten),
and the run names the file; a file that exits 0 having run no tests fails (#101).

Use the glob for the frontend suite. `node --test tests/frontend/` treats `harness.mjs`
as a test file, finds no tests in it, and reports a failure that is purely the
invocation.

### The frontend harness

Each page is ES modules: `web/<page>/index.html` starts `main.js`, whose main closure
runs on `DOMContentLoaded`, and it imports the modules both pages share from
`web/common/` (as `./common/<name>.js`, relative to the page, so the server serves them
under the library's URL). `tests/frontend/harness.mjs` loads the real `index.html` into
jsdom and evaluates the page's modules in its window as one strict script: in the order
the browser runs them, import lines dropped and `export` words taken off
(`pageModules`, `pageScript`). jsdom cannot load modules, and modules run under node
would keep their timers on node's clock, which closing the window cannot stop. The
harness stubs `fetch` and drives the app through DOM events. What is under test is the
shipped files.

Because a page's modules share one scope there, the loader refuses what a browser would
treat differently: a name declared at the top of two of a page's modules, a renamed,
default or namespace import, an import of something not exported, and a name used from
another module without importing it (`tests/frontend/page-modules.test.mjs`). The
shared modules hold no DOM state, and node tests import them directly
(`tests/frontend/common-modules.test.mjs`, `path-helpers`, `tag-rules`).

Two jsdom gaps are shimmed there, both of which have masqueraded as application bugs:

- **`CSS.escape`** does not exist. Without it `selectPhoto` throws before it can open
  the details panel.
- **`scrollIntoView`** does not exist. Unshimmed it throws, and where that call sits
  inside a promise chain the rejection is swallowed by an outer `.catch` and surfaces
  as "Error loading people". That one cost an hour.

When a frontend test fails in a way that makes no sense, check whether jsdom implements
the API before suspecting the app.

### Guards worth knowing about

Some tests exist to stop a whole class of mistake rather than to cover a feature:

- `tests/test_spec_accuracy.py` fails when a route exists in the code but not in the
  spec. Add the endpoint to the spec in the same commit.
- `tests/frontend/dom-contract.test.mjs` fails when a script looks up an element id the
  markup does not define, and when a retired concept (`Unmatched`) returns.
- `tests/test_path_locker.py` covers locks left behind by a killed process.
- `tests/test_keyword_fields.py` covers a tag being written whole rather than
  scattered into its segments.
- `tests/frontend/person-tag-form.test.mjs` covers a person being written as the tag
  they are filed under. Face recognition and the suggester both speak in leaf names, so
  every path that accepts one has to resolve it before writing; the ones that did not
  added a person a second time, bare, beside the `People/<name>` already there.
- `tests/frontend/tag-vocabulary.test.mjs` fails on a raw `.split('/')` in a page's
  modules outside the helpers, and on a closure-level `let` in `web/tagpup/main.js`
  declared after the startup call but read above it. See the next section for why
  both exist.
- `tests/frontend/common-modules.test.mjs` fails when a page's module declares its own
  copy of a helper `web/common/` exports, which would quietly shadow the import.
- `tests/frontend/database-routing.test.mjs` fails on a `fetch(` or an `/api/` image
  `src` in a page that does not go through `web/common/api.js`.
- The single-owner guards (`test_db_access`, `test_rules_have_one_owner`,
  `test_config_single_owner`) all check one list of files,
  `tests/shipped_sources.py`: the launchers, `scripts/` and `tagpup/`. When each kept
  its own list, the database guard skipped `runner.py`, which opened its own connection.
- `tests/test_layers.py` fails package code whose imports go up a layer
  ([ARCHITECTURE.md](ARCHITECTURE.md)), or that imports an old `scripts/` module by
  name. It also fails a `scripts/` module that imports `tagpup` without importing
  `_root` first.
- `tests/test_sandbox_has_all_the_code.py` builds the measurement tools' sandbox and
  makes the app inside it, in an interpreter that cannot see the repository.
  Moving code into `tagpup/` once broke that sandbox without any test noticing.

A test that makes a library, or needs settings, logs or anything else a library keeps
beside it, takes a home of its own from `tests/own_home.py`: `own_home.for_class(cls)`
in `setUpClass`, `own_home.for_test(self)` in a test, then `home.library("x.db")`.
Without one, the servers create libraries in the checkout's `data/`, where the owner's
are, and read the checkout's `data/`. A test that shows an old `config.ini` is ignored
writes it with `home.write_old_config({...})`. A server a test starts holds its library
until the process ends, so a home it still holds is deleted once the process has gone.

## Traps

**Trailing whitespace breaks exact-match patching.** `web/tagpup/main.js` and others
carry trailing spaces on many lines, so a quoted block retyped from a diff will not
match. Match with trailing whitespace tolerated, or locate the block by its boundaries.

**Backslashes and unicode escapes do not survive a shell heredoc.** `"D:\\x"` and
`\u2014` written into a patch script through bash come out mangled, producing invalid
JavaScript escapes or a literal em-dash where the source has `\u2014`. Write patch
scripts with a file-writing tool rather than a heredoc, or locate lines by index.

**Abort a patch script before it writes and nothing is written.** Several multi-part
patch scripts failed on their last assertion, silently discarding the earlier edits that
had already succeeded in memory. If a patch reports a failure, re-check every part of it,
not only the part that failed.

**Never convert between a person's name and their tag by hand.** A person has two
shapes and they are not interchangeable: their identity is a leaf (`Hazel Brookmire`),
which is what the faces table, the suggester and `photo.people` speak in, and their tag
is a path (`People/Hazel Brookmire`), which is what the keywords must hold and what the
server matches on, exactly. Use `leafOf`, `rootOf`, `samePerson` and `photoAlreadyHas`
in `web/common/vocabulary.js`, `preferPathed` in `web/tagpup/tags.js`,
and `taxonomy.person_paths()` in Python.

Every bug in this area was a site doing the conversion itself, and none of them looked
related: clicking a recognised face added the person a second time in the bare form;
the `×` on a selection chip removed nothing while still rewriting every selected file;
a suggested `Activity/Cross Country` was written as `Cross Country`.

**`web/tagpup/main.js` starts itself at the very end, and must stay that way.** The
`?path=` startup block calls into most of the app. Run from anywhere but the bottom of
the closure it can reach a `let` declared further down, and reaching a `let` early does
not give you `undefined` — it throws, which takes the rest of the closure's body with
it. Every binding below that point is then permanently uninitialised, so **the error a
user sees names an unrelated line**.

That is not hypothetical. `checkIndexingStatus` touched `indexProgressTimer`, declared
2,300 lines below; the throw left `facesRequestToken` uninitialised too, and the
visible failure was `Error scanning folder: Cannot access 'facesRequestToken' before
initialization` — two removes from the line at fault, and it survived one fix that
addressed only the symptom. `tests/frontend/tag-vocabulary.test.mjs` enforces the
position.

**Never call `sqlite3.connect` directly — use `tagpup/store/db.py`.** This program is always
a reader and a writer at once, from many threads: both servers handle each request on
its own thread, the suggester runs a thread pool, and indexing runs in a background
thread beside all of it. `db.py` owns the journal mode, the busy timeout, the per-file
write lock and the busy retry. `tests/test_db_access.py` fails if a module connects on
its own, because such a connection gets none of it.

This was learned the slow way: `database is locked` was fixed three times in one
afternoon, appearing from a different write path each time — recording faces, then tag
embeddings, then the embedding cache — because each site had its own settings. See
[DATABASE.md](DATABASE.md) for why WAL alone does not fix it.

**Indexing writes to photos that have no identity.** A path is a bad name for a photo —
rename it and the index row describes something that no longer exists, while the photo
looks unindexed. `tagpup/files/identity.py` reads `XMP-xmpMM:DocumentID`, which most photos
already carry (1,075 of 1,129 sampled here), and mints `xmp.did:<uuid>` into the few
that do not. That means a normal index pass *writes* to some files: only the index's
bake does (`tagpup/services/bake_after_index.py`), once the folder's batches are recorded,
the identity a field of its journaled internal change, and only into a photo whose
picture decoded in full and whose file does not end in zeros (written alone, its bake
current, only into one the index recorded this run: DECISIONS 2026-11-27) --
a truncated file took an identity, which changed its modified time, which queued it for
indexing again (#407). `Fields.whole` only reads. The row follows the write in the
transaction that marks it done (`store.photos.follow_fields`), so the next pass finds it
current (#1599). An index with `--skip-faces` runs no bake, and mints nothing.

## Maintenance scripts

All of these are dry-run by default and take `--apply` to write.

A bulk operation of the library is a service on one scaffold, `tagpup.services.maintenance` (sync's and Name faces
from tags', run by the CLI and the server): the operation plans (reads only), and its dry run rehearses the change --
applies and undoes it inside a transaction that is rolled back, and says whether the undo restored every row exactly.
With `--apply` the scaffold records the change in the library's journal (`tagpup.store.journal`; the `changes` and
`change_rows` tables, DATABASE.md) instead of copying the library: applied only where every row is still what the plan
read, else refused whole, naming the rows. It returns a `Result` whose `changed` is what the write changed, read from
the database, not what was planned, and whose `details["change"]` is the change's id. `tagpup_cli.py history` lists
the changes, `undo <id>` rehearses taking one back and `undo <id> --apply` does. The MCP server (`tagpup.mcp`) only
reads: its `history` lists the changes, showing paths and names only with `reveal=true`.

A whole copy of a library (`db.backup()`: SQLite's backup API, into `backups/` beside the library, `data/backups/`
for the libraries in `data/`) is taken only by a migration that rewrites data, `index --reset` and `compact`. Each
library keeps its newest five (`db.KEEP_BACKUPS`), and none past 30 days (`db.BACKUP_DAYS`, looked at by the daily
snapshot job): making a sixth deletes the oldest, and a month on a monthly snapshot taken after it stands.
`tests/test_bulk_scripts_back_up.py` lists every place that may copy a whole library, and why.

| script | what it does |
| --- | --- |
| `scripts/verify_workflow.py` | End-to-end pass over the app's pages against a throwaway copy of a database. |
| `scripts/clear_duplicate_captions.py` | A one-off (DECISIONS 2026-11-06, title and caption are two values): clears the XMP Description, IPTC caption and EXIF ImageDescription that hold exactly a photo's own title, as one journaled change. Dry run counts from the index (and how many photos newly show their IPTC caption); `--apply` writes, with a line per chunk, over hours on a share; Ctrl+C keeps what was written, run again to continue; `--library` takes a name in the data folder or a .db path. Run with the app idle, after a backup. Deleted once it has run on the three libraries. |

## Things that were true and are worth not re-learning

- **Re-indexing does not destroy curation.** `services.faces.record_batch(overwrite=False)` skips
  photos that already have faces, so manual names and exclusions survive. This has been
  verified across three full runs of the main gallery.
- **A candidate list is keyword-driven.** A face is offered under a name because its
  photo's keywords mention that name — not because it resembles anyone. This surprises
  everybody who meets it, including the person who built it.
- **Unknown Faces is mostly photos with no people keywords at all.** Of 6,393 unnamed
  faces with no name to file them under, 5,464 were in photos naming nobody.
- **ExifTool's two traps bound the product until it left it (DECISIONS 2026-12-07)**: an empty list is "no change"
  (clearing a last keyword took an explicit `-TAG=`), and a batch fails whole when one file is unreadable (it once cost
  500 files their metadata). They hold for anyone driving ExifTool, the oracle included.

## The incidents behind CLAUDE.md's working rules

CLAUDE.md keeps each rule as a line; the story of a rule whose incident is not told elsewhere (docs/INVARIANTS.md, the
closed findings in docs/history/, docs/retros/) is here.

- **Find the existing owner before briefing a new tool.** A worker asked for a new repair script had half of it built
  before `refresh_rows` turned out to own the job.
- **Test the scenario the owner works in.** Both bugs that reached the owner on 2026-09-28 lived between features each
  tested alone.
- **A one-way choice is asked first.** Two were built, reviewed and thrown away in one day (automatic roots; a row for
  every photo of an added folder).
- **The review loop ends at the second round.** The 9d-1 resume ran six rounds, each finding a deeper way to shift a
  photo twice; the fix that ended it (the journal keeps every change a job may still need) was the owner-of-the-rule fix
  nobody asked for until round six. Wording and polish are batched, not re-reviewed.
- **Commit before launching background agents.** Two restarts on 2026-10-03/04 killed five agents; the uncommitted work
  survived only because it sat in a worktree.
- **One session per phase.** Most of the cost was context re-read, not work (docs/retros/2026-10-16-freeze.md).
