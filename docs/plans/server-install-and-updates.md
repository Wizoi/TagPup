# Server install and updates: TagPup runs on the home server, installed once, and updates itself from each release

Status: the prep is building (owner, 2026-12-27), on the desktop only; nothing moves. Q1-Q12 answered 2026-12-26.
The prep's units D1, U1-U6 merged by 2026-12-29; the install is being reworked so that the service installs itself (owner, 2026-12-30: SI1-SI6, "The service installs itself" below).
U7 (the cut-over), U8, the MCP on its port and the headless desktop routes wait for the owner to say the move starts.

The owner (2026-12-26): move TagPup and the sites it serves from the desktop to the home server; development stays on
the desktop; "an installer run once on the server", no repository on the server; the owner pushes from the desktop and
the server "picks the change up by itself"; "research the proper steps ... build a design for this that we can work
through". Then: "there is no moving of live folders, they are all on [the server] already."

Live count (2026-12-26, read-only, this PC):
- Every live library root maps first to the server's share in this PC's `machine_roots.json`; the D: copies are only
  second fallbacks. Rows store root-relative paths (`tagpup/core/paths.py`, `tagpup/config.py` `machine_roots`), so no
  row changes and no photo moves: the server needs only its own `machine_roots.json` naming its local folders
  (`D:\ServerFolders\Pictures\...`).
- The data folder: 63 GB, of which 57 GB is `backups/`, 1.3 GB `cache/`, and 8 library files of about 4.8 GB together
  (the largest 3.9 GB), plus `accounts/`, `collections/`, `gather/`, `usage/`, `audit/`, `locks/`, `logs/`.
- The server: no graphics card (as of 2026-10); 32 GB of memory (the owner, 2026-12-26: "it's enough").

Domains: Integration (install, hand-over, the entry points, the jobs' lifecycle) owns most of it; Data (a migration
unattended, backups, the move of the data folder); Views and AI (the card, the models, on a machine with or without one);
Security (who reaches the server's doors, passkeys, the update's authenticity). Integration reviews the seams.

## The summary

1. GitHub builds a **release** of `main`'s newest commit when a feature's last stage end starts it, once the whole suite is green on
   the owner's PC (owner, 2026-12-31; 2026-12-30 to 31, after a green GitHub run of every tier; before, for every push
   to `main` that passed `--fast`): one zip of the code (what
   `scripts/code_snapshot.copy_code` already calls the code), its lock files, a `VERSION.txt`, a SHA-256 list, and a
   GitHub attestation of where it was built. Releases are made immutable.
2. A **one-time installer** on the server (a short PowerShell script attached to each release) installs `uv`, a pinned
   Python, the release, its packages, and a Windows service. No git, no checkout.
3. The service runs a small **host** that starts the version `current.txt` names, restarts it after a crash, and starts
   the new version after an update.
4. Inside the running server, an **update check** (a recurring job) looks at GitHub every few minutes, downloads a newer
   release, checks its hash and attestation, unpacks it beside the others, builds its packages only when its lock file
   changed, checks that it starts, and then hands over **when the server is idle**, with the drain the launcher already has
   (`tagpup.launcher`). A version that does not come up is rolled back; a migration backs the library up first, as now.
5. The desktop keeps the checkout, the sandboxes and the tests. Its own installed copy is retired at the cut-over, and its
   data folder put out of reach, so nothing on the desktop writes the libraries again. The MCP server and the CLI run on
   the server, reached from the desktop by SSH.

## The target picture

```mermaid
flowchart LR
  subgraph Desktop["Desktop (development)"]
    checkout["checkout + worktrees"] -->|git push main| GH
    claude["Claude sessions"] -->|ssh: MCP over stdio| mcp
    browser1["browser"] -->|tailnet, private door| doors
  end
  subgraph GH["GitHub (public repo)"]
    stageend["a feature's last stage end, its whole run green here"] -->|dispatch on main, its sha| rel["release.yml: zip + locks + SHA256SUMS + attestation"]
  end
  subgraph Server["Home server"]
    svc["Windows service (WinSW)"] --> host["host: start, watch, roll back"]
    host --> web["TagPup server (versions\\<current>)"]
    web -->|recurring job: check every N min| rel
    web --- data["home: data\\ + machine_roots.json + machine settings"]
    web --- photos["D:\\ServerFolders\\Pictures (local disk)"]
    mcp["MCP / CLI (same version)"] --- data
    doors["doors 8090 / 8091 / 8092 on loopback"] --- web
    ts["Tailscale: serve + Funnel node"] --> doors
  end
  phones["phones, family"] -->|Funnel / tailnet| ts
```

On the server the home is one folder, for example `D:\TagPup`:

```
D:\TagPup\
  data\                      the libraries, accounts, collections, gather, usage, backups, logs (moved from the desktop)
  machine_roots.json         each root -> D:\ServerFolders\Pictures\...
  machine.json               this machine's deployment values: the doors' host names, the update channel, the GPU variant
  app\                       what the installer and the updater write
    current.txt              the version the service starts
    versions\<when>-<commit>\    the code of a release (the newest and two before it)
    envs\<lock hash>\        one Python environment per lock file, shared by the versions that use it
    updates\                 downloads in progress, the update state the Admin page reads
    service\                 WinSW's exe, its xml, its logs
```

## Today: what ties the install to a checkout

| Where | What it assumes |
|---|---|
| `scripts/install_app.py` `version_name`, `_update`, `is_ancestor`, `stale` | The version's name and "is it newer" come from `git -C REPO_ROOT` (rev-parse, status, merge-base). |
| `scripts/install_app.py` `LAUNCHER` | Each launcher runs `%TAGPUP_HOME%\scripts\install_app.py --if-changed` before it starts: TAGPUP_HOME is the checkout. |
| `scripts/install_app.py` `default_python` | The launchers run the **checkout's** `.venv\Scripts\python.exe`: the installed copy has its code but not its packages. A package change reaches it only by hand, and it moves under a running version. |
| `scripts/install_app.py` `install` | `copy_code(folder, REPO_ROOT)` copies the working tree (`--untracked-files=no`: an untracked file under `tagpup/` would be copied). |
| `tagpup/config.py` `home` | Unset, TAGPUP_HOME is the code folder: a run from the checkout opens the checkout's `data/`. |
| `tagpup/config.py` `machine_roots_path` | `machine_roots.json` is in the home (the checkout today). Not in git. |
| `tagpup_web.py` (resource watch) | "A checkout" is a home holding `.git`; that picks the `dev` layer and the sweep. |
| `tagpup/launcher.py` `default_installed`, `folder()` | The install, the servers' records, the GPU lock and the resource records are in the user's `%LOCALAPPDATA%`; a service account's is another profile. `config.own_home_environment` already names each of these variables. |
| `tagpup/launcher.py` `start_server`, `hand_over` | The new server is a detached process the install starts. Under a service, the service must own the process, or it believes the app stopped. |
| `tagpup/web/desktop.py` | The folder dialog, Show in Explorer, open in its program act on the desktop of the machine the server runs on: on a headless server nobody sees them. |
| `tagpup/core/dpapi.py` | A connected account's token is sealed for this Windows user on this PC: copied to the server it opens nothing; each connection there says "sign in again" (by design). |
| `tagpup/web/auth.py` `relying_party` | A passkey's relying party is the door's host name. A passkey made at the desktop's tailnet name does not work at the server's. |
| DECISIONS 2026-09-25 | "The server and jobs run as one always-on process started at login from the Startup folder, not as a Windows service." |
| DECISIONS 2026-12-21 | The MCP server is a local stdio program that reads each library file itself. |

What already fits: the hand-over (drain, wait for work, end, start, check it answers, start the old one again:
`tagpup.launcher.hand_over`), `current.txt` written atomically, three versions kept, a version's `--check`, the install
lock, a backup before each migration (`store/schema.py`, `db.backup(..., "migration-N")`), the refusal of a library newer
than the code (`schema.newer_problem`), snapshots, and the recurring-job runner in the server
(`tagpup.jobs.recurring`, DECISIONS 2026-09-25: no Windows Task Scheduler).

## The research, one choice each

1. **Release pipeline: GitHub Releases, built by a workflow a feature's last stage end starts on `main` once the whole suite is green
   on the owner's PC** (`on: workflow_dispatch`, its `commit` input the sha that run was green on, refused unless it is
   `main`'s tip; owner, 2026-12-31; it followed a green `tests` run on `main` until then). Releases are public, permanent and downloadable without a token; turned on, immutable releases stop an
   asset or tag being changed after it is published. Integrity: `SHA256SUMS` in the release, checked by the updater in
   Python, plus `actions/attest-build-provenance`, checked with `gh attestation verify --repo <owner>/<repo>`, which
   proves the zip was built by this repository's workflow and not uploaded by hand.
   Alternatives: Actions artifacts (expire after 90 days at most, need a token to download); a package index (PyPI or
   GitHub Packages: a wheel cannot carry `web/` and the launchers simply, and installs from a public index we do not need);
   code signing with a certificate (costs, and Windows SmartScreen does not apply to a zip the updater unpacks).
   Channels: every release GitHub builds is a **prerelease**; the release the server takes is GitHub's "latest" (not a
   prerelease). Which pushes are promoted is the owner's question Q1.
2. **Packages: `uv`, a lock file per machine kind, one environment per lock hash.** `uv pip compile` turns a short
   runtime list into a pinned lock with hashes, one per variant (`cpu`, `cu121`: torch's index differs; Windows gets CPU
   torch from PyPI otherwise). `uv python install 3.11.9` gives the same Python as CI (`tests.yml`). The updater builds
   `envs\<hash of the lock>\` with `uv venv` + `uv pip sync --require-hashes`, writes a `ready` mark last, and a version
   whose lock is unchanged reuses the environment: a normal update copies code only; torch is downloaded only when the
   lock changes, from uv's cache when it can. Alternatives: pip + `requirements.txt` (slower, no lock with hashes by
   default, no managed Python); a shared venv updated in place (a running version's packages change under it, and a
   rollback has no packages to go back to); a wheelhouse built in CI (the CUDA torch wheels are about 2.5 GB a release);
   embeddable Python (no venv or pip without work, and DLL search quirks with torch).
   The test-only packages (`playwright`, `pyexiftool`, `py-spy`) leave the runtime list.
3. **The service: WinSW v2.15.0, running the host, under a dedicated local account.** WinSW is MIT, one exe and one XML
   file, restarts on failure (`onfailure`), rolls its logs by size, and the installer can write both files. The account
   is a local user (for example `tagpup-svc`) given Modify on `D:\TagPup` and on the picture folders, and "log on as a
   service"; its own profile holds nothing TagPup needs, because the home holds it all (the variables of
   `own_home_environment` point into the home). Alternatives: NSSM (no release in about a decade); Servy (newer, a GUI,
   mostly written up by its author); a pywin32 service (service code inside the product, and a frozen-environment
   problem with venvs); Task Scheduler at boot "whether logged on or not" (runs in session 0 too, but restarts nothing,
   and it is what DECISIONS 2026-09-25 chose against); auto-logon plus the Startup folder as today (a password stored
   for auto-logon, a desktop session the server must keep open). The GPU question (7) can change this one: see Q4.
4. **Self-update: poll, stage, verify, check, switch when idle, watch, roll back.** GitHub cannot reach in, and a webhook
   would add an internet route to the doors; polling every 10 minutes is six requests an hour, far below the 60 an hour
   an IP may make without a token. The download is staged in `app\updates\`, verified, unpacked to
   `versions\<name>.partial` and renamed only when whole; `current.txt` is replaced atomically (as today). After the
   switch the host waits for the new version to answer `/api/server` with its own version (the launcher's `wait_for`);
   if it does not, and every library still opens with the previous version (D1), the host writes the previous
   version back and starts it. Three
   versions kept (today's `KEEP`). Admin shows the state and has "Hold updates" and "Check now".
   How others do it: Home Assistant offers a backup before each update and says plainly a restore is not a rollback;
   Immich asks users to read release notes and take care with automatic tools; Watchtower, the usual container
   auto-updater, was archived in December 2025; Velopack-style desktop updaters stage the package, apply on exit,
   restart, and keep the last good one. TagPup's case is closest to Velopack's pattern with Home Assistant's backup:
   it owns both the app and its data.
   **Updating the updater**: the update check is code of the release, so it updates with it. The host is the one piece
   that runs across updates; it is small, stdlib plus `tagpup.core.processes`, and it is replaced at the next service
   restart (the host exits with a "restart me" code when the new release's host differs, and WinSW starts it again).
   A release whose update check is broken is repaired by running the installer again (its repair mode installs the
   latest release).
5. **Migrations unattended: as today, plus a check before the switch.** A migration already backs its library up first
   (SQLite's backup API, consistent while the file is open) and a library newer than the code is refused. The release's
   manifest names its schema; the updater knows before it switches whether the update migrates. After a migration
   that only adds, the previous code still opens the library (D1); after a destructive one it cannot, and a rollback
   is a restore of the `before-migration` copy, which loses the writes since, so it is never automatic. Whether a migrating release waits for the owner's click is Q3.
6. **Dev, test, prod.** The desktop is development: the checkout, worktrees, sandboxes (`scripts/sandbox.py`, a home of
   its own), the page tests in a browser the agent launches. GitHub is test: the whole suite nightly
   and by hand. The server is production. Config splits three ways: the product (the public repo: code, defaults, nothing of
   this family's); the deployment values (the private repo: the doors' host names, the channel, the repository to
   update from), copied once into the server's `machine.json`; secrets and data (`data/accounts/...`, the Google client
   file, the library files) in neither repo, moved once with the data folder. A staging install on the desktop is
   possible later (the same installer, the prerelease channel, a sandbox home) but not needed first: Q2.
7. **The card.** Three ways, the owner's to pick (Q4):
   - **A card in the server.** Everything stays as built; the server installs the `cu121` lock. Open: a CUDA program in a
     Windows service runs in session 0, and reports differ on whether a consumer card answers there with no user signed
     in (one NVIDIA forum thread finds no device until a user signs in; Jellyfin runs NVENC headless as a service). S0
     tests it before the service choice is final; if it fails, the fallback is auto-logon plus a logon task.
   - **The desktop as the card's worker.** The server serves; the desktop runs indexing and Suggest's heavy work and
     sends results back. This is a new feature (a worker protocol through the server's API, its sign-in, the card's turn
     across two machines), never the desktop writing the server's SQLite over the share: SQLite's WAL mode does not
     work over a network file system. Its own plan, after the move.
   - **CPU only.** Nothing to buy. What slows: indexing new photos (CLIP and faces per photo), a model switch's
     re-embedding (days rather than hours), clip conversions (ffmpeg on the CPU, against the owner's rule that ffmpeg
     uses the card where faster). Suggest on already-indexed photos reads stored vectors and changes little. S0 measures
     seconds per photo on the server with a CPU build in a sandbox before the owner chooses.
8. **The desktop and phones afterwards.** Browsers only: the desktop is one more tailnet device and signs in at the
   private door (DECISIONS 2026-12-20: the admin there has this PC's powers but its desktop). The pieces that read files:
   the **MCP server** keeps DECISIONS 2026-12-21 (stdio, reads the files itself) by running on the server through SSH:
   Claude's MCP command becomes `ssh <server> "D:\TagPup\app\TagPup MCP.cmd"` (Windows' OpenSSH server, key sign-in,
   reached over the tailnet). The **CLI** (long indexes, `sync --apply`, `undo`, `snapshots`) runs on the server the same
   way, or over Remote Desktop. `tools/doctor.py` likewise. `tools/` for development (watch_resources, run_tests,
   findings) stays on the desktop and never points at the server's data.

## The units

Each unit is one branch of about 1,200 lines or fewer, leaves the desktop working as it does today until the cut-over,
and has scenario tests that run on GitHub in homes of their own. "Fails how" names what the tests cover.

**S0. The server's facts and the owner's answers (no code; the owner runs it, a session never connects to the server).**
A read-only checklist the owner runs on the server: Windows version, memory, free space on C: and D:, CPU, any card and
its driver, whether OpenSSH Server, Tailscale and ffmpeg are installed, the folder each library root lives in. If a card
is planned: a 20-line CUDA check run once as a service and once signed in. With a CPU build in a sandbox home: seconds
per photo for an index of 50 sample photos. The answers to Q1-Q8.

**D1. Libraries and code drift apart (Data; Integration reviews the updater's part).** Owner's answers Q11, Q12.
- A second number beside `schema_version`: the oldest code (by its `LATEST`) that may open the library (working name
  `oldest_reader`). A migration that only adds (a column NULL in every row there was, a new table, a new index) leaves
  it where it was; a destructive one raises it to itself. `newer_problem` refuses a library only when the code's
  `LATEST` is below the library's `oldest_reader`, no longer whenever the library is newer.
- An additive migration qualifies only if older code's writes keep the library right: NULL means "not filled", and the
  migration names the writer that fills it (the indexer, a sync, a derived refill, `journal.DERIVED_COLUMNS`); it adds
  no trigger and no `NOT NULL` that older code's writes break. A check in `schema` asks each migration for it (the
  migration's `kind` already says ADDITIVE or DESTRUCTIVE).
- A destructive change is cut in two: a release that expands (adds; the new code uses the new shape), then, at least a
  release later, one that contracts (drops what no code since reads).
- The baseline rises on the support window (Q12): a step is folded in only when the release that brought it is more
  than 6 months old. A release's manifest (`release.json`, U2) names its baseline and its `LATEST`.
- The rule "one migration in flight" (CLAUDE.md) is reworded when this is built, as the owner agreed (2026-12-26):
  one destructive (contract) migration in flight; additive ones ride in any release. CLAUDE.md is not changed
  before D1 merges.
Fails how: older code writing a row of a library a newer code migrated (the new column NULL, filled by its writer when
the newer code is back: a scenario test runs old code, new code, old code, new code on one library); a migration marked
additive that is not (the check refuses it at build time); an undo across an expand and its contract (`schema_gap_blocker`,
as now).

**U1. A runtime package list and lock files.** Split `requirements.txt` into the runtime list and the test list; `uv pip
compile` locks per variant (`cpu`, `cu121`) with hashes, committed; CI installs from the lock it tests (the `cpu` one)
so what GitHub tests is what the server runs; a test fails when the runtime list and a lock disagree. The desktop's
`.venv` is unchanged (it may sync from the `cu121` lock).
Fails how: a lock that cannot resolve on Windows (compiled with `--python-platform windows`); a package only the tests
import left in the runtime list (a test walks `tagpup/` imports against the runtime list).

**U2. The release workflow.** `.github/workflows/release.yml`: started by a feature's last stage end on `main` with the sha its whole run was green on (refused unless it is `main`'s tip), check out that commit,
make the zip with `copy_code` (one list of what the code is), write `VERSION.txt` (`<UTC stamp>-<short commit>`, the
name `commit_of` already reads) and `release.json` (version, commit, schema `LATEST` and baseline (D1), the lock hashes, the minimum host
version), `SHA256SUMS`, attest, publish a prerelease; promote per Q1; delete prereleases older than 30 days. Immutable
releases turned on in the repository's settings (the owner, once).
Fails how: two pushes close together (the workflow's concurrency group builds the newer; an older one finishing late is
not promoted over a newer); tests passing on a branch (no release); a zip missing a program (the build runs the zip's
`tagpup_web.py --check` before it publishes, as `install` checks for its launchers now).

**U3. Install from a release, without a checkout.** `scripts/install_app.py` takes `--release <zip or "latest">` beside
the checkout: the version name from `VERSION.txt`, never git; the code unzipped, not copied from a working tree; the
environment from the release's lock (`tagpup/deploy/environments.py`: build `envs\<hash>` with uv, `ready` written
last, reuse when present, remove the ones no kept version uses); launchers that run that environment's Python and a home
that is a data folder, not the code. `tagpup/deploy/release.py` owns the manifest and its checks (hash, attestation,
schema). The desktop's checkout install keeps working, now also with its own environment.
Fails how: interrupted while unzipping or building (`.partial` folders and no `ready` mark are removed at the next run;
`current.txt` never names an unready version); a full disk (checked before the download: the zip, the unzipped code, and
an environment if the lock is new); two installs at once (today's `INSTALL_LOCK`).

**U4. The service and its host.** `tagpup/deploy/host.py`: read `current.txt`, run the version's `--check`, start its
server (through `processes`), wait for it to answer, restart it after a crash with a growing wait, and after an update
roll back when it does not come up (only when every library still opens with the previous version: D1,
`schema.judged` with that release's baseline and `LATEST`; the rollback's sentence says History refuses the undo of the
rows changes made before the update until it is installed again). The installer writes WinSW's XML (the host as
the program, restart on failure, logs rolled by size into `app\service\`, the environment: TAGPUP_HOME and the
`own_home_environment` variables pointed into the home, the door variables from `machine.json`) and installs the service
under the account. `--open none`; the desktop routes answer "this server has no desktop" when the process has no
interactive session (one rule in `web/desktop.py`, the pages hiding the buttons it names).
Fails how: the server rebooted mid-update (the host starts what `current.txt` names, which is whole by construction); a
version that crashes at start three times (the previous one comes back, the reason kept for Admin); the host killed
(WinSW restarts it); the service stopped by hand while work runs (the stop asks the server to drain first, within WinSW's
stop timeout).

**U5. The update check.** A recurring job `updates` in `tagpup.jobs.recurring` (the server only, as snapshots are):
every 10 minutes ask GitHub for the release of the server's channel; when newer (and a library is below its baseline:
first the newest release whose baseline every library meets, a required stop, D1): download to `app\updates\`, verify,
unpack, build the environment if the lock is new, run the new version's `--check`; then wait until idle (no Suggest, no
index, no bulk write, no migration: the drain's own rule, `Lifecycle`), write `current.txt`, drain, and exit with the
host's "start the new version" code. The state (`app\updates\state.json`, written by the job alone: last check, what it
found, what it is waiting for, the last failure) is shown on Admin's Status with "Check now" and "Hold updates". A
migrating release follows Q3.
Fails how: a download cut half way or a wrong hash (deleted, tried again at the next check, said on Admin after three);
no network (nothing changes); a newer release while one is staged (the staged one is finished and switched; the next
check takes the newest, skipping the ones between); two checks at once (one job, one lock); the owner working on a long
bulk edit (the switch waits for idle; Admin says "an update is waiting for: the bulk edit"); a page left open (says
TagPup was updated, as now); a version older than the running one in the channel (never taken unattended, as
`is_ancestor` refuses today).

**U6. The one-time installer and its repair mode.** `Install-TagPup.ps1`, attached to each release: install uv (winget
or Astral's installer), `uv python install 3.11.9`, check ffmpeg and gh, download and verify the latest release, then hand
over to the release's own `install_app.py --release ... --service --home D:\TagPup`. It asks for nothing it can find;
it reads `machine.json` (copied from the private repo) and refuses a home with no `machine_roots.json`. Run again, it
repairs: reinstalls the latest release and the service, keeping the home.
Fails how: run twice at once (the install lock); run on a machine with a TagPup server already answering (it hands over,
as an install does now); missing ffmpeg (said, as `ffmpeg_problem` says it today).

**U7. The cut-over (a runbook, one small script).** Done once, by the owner with the main session, on a quiet evening:
1. Stop the desktop's server and take the final snapshot of each library.
2. Copy to the server's home with SQLite's backup API (`db.copy_database`, never a file copy of an open WAL library):
   the 8 libraries, `accounts/`, `collections/`, `gather/`, `usage/`, `audit/`. `cache/` is rebuilt; `backups/` per Q6.
3. Write the server's `machine_roots.json`: each root to its folder under `D:\ServerFolders\Pictures`. Check with the
   CLI's `roots` and `tools/doctor.py` on the server that each library's files are found (no row changes).
4. Start the service; check each door answers; Tailscale on the server in unattended mode, `tailscale serve` to the
   doors, both alias nodes moved, the public one with Funnel (Q5).
5. Sign in again: each connected account (DPAPI). Passkeys are not made again: both doors keep their names (Q5).
6. Put the desktop's copy out of reach: rename the checkout's `data/` (for example `data.on-server-2027-01-xx`), so a run
   from the checkout, the desktop's installed copy and the desktop's MCP find no library (`launcher.has_libraries`), and
   remove the desktop's launchers and Startup entry.
One-off: the copy script calls `db.copy_database`; it is deleted when its dry run says 0 left to copy.
Fails how: a write on the desktop after the snapshot (the desktop's server is stopped first and its launchers removed);
a share path the server spells differently (step 3's check before the service starts); the move found wrong after a day
(the desktop copies are untouched; going back loses the server's writes since, so it is a decision, not a script).

**U8. The desktop afterwards.** Claude's MCP entry through SSH (the `.mcp.json`-style setting the desktop holds, in the
private repo); a `TagPup MCP.cmd` and `TagPup CLI.cmd` written on the server by the installer; the docs (CLAUDE.md
"Running things", DEVELOPMENT.md's install section, ARCHITECTURE "The installed copy") rewritten for a server install;
`install_app.py`'s checkout mode kept for sandboxes and a desktop staging install (Q2). DECISIONS rows for what this
changes (service not Startup folder; the MCP over SSH).
Fails how: the server unreachable (the MCP says it cannot reach the server; nothing falls back to the desktop's old
copies, which are renamed away).

**Later, its own plan: the card.** Whatever Q4 decides beyond "a card in the server" or "CPU only".

Order: the prep (P1-P10, below: S0, D1, U1, U2, U3, U5, U4 on the desktop staging home), then U6 on the server, U7 on
the owner's evening, U8 the week after.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| What the code is | `scripts/code_snapshot.copy_code` | Integration | existing: reused by the release build |
| The runtime packages, pinned | the runtime list and its locks (U1) | Integration | new |
| A release: built, attested, promoted | `.github/workflows/release.yml` | Integration | new |
| A release's manifest and its checks | `tagpup/deploy/release.py` | Integration (Security reviews) | new |
| An environment per lock | `tagpup/deploy/environments.py` | Integration | new |
| Install a version (checkout or release) | `scripts/install_app.py` `install` | Integration | existing: changed |
| Drain, wait, end, check it answers | `tagpup.launcher` (`make_way`, `starts`, `wait_for`) | Integration | existing: reused |
| Start, watch, roll back under the service | `tagpup/deploy/host.py` | Integration | new |
| Check for, stage and switch to an update | `tagpup/deploy/updater.py`, run as recurring job `updates` | Integration | new |
| A library backed up before a migration; newer refused | `tagpup/store/schema.py` | Data | existing |
| The oldest code that may open a library; the baseline's window | `tagpup/store/schema.py` (D1) | Data | new |
| Where each root is on this machine | `machine_roots.json`, `tagpup/config.py` | Data | existing |
| This machine's deployment values | `machine.json` in the home, read by the host into the environment | Integration | new |
| The desktop routes on a machine with no desktop | `tagpup/web/desktop.py` | Integration | existing: changed |

Decision for D1, U1, U2, U3, U4, U5, U6: owner, 2026-12-27: "lets start all prework (with everything still on desktop) .
Nothing is moving yet, but lets update all of the other things to make it easier when ready". U6 is built and
rehearsed on the desktop in a sandbox home; it is run on the server only at the move.

Steady-state writer: after the cut-over, a release published is taken by the server's `updates` job with no command
run; a photo added on the server is the watcher's and the indexer's as now (on a local disk, so the watcher sees it at
once).
One-offs: U7's copy script (calls `db.copy_database`), deleted when its dry run says 0 left.

## How it fails, across the units

| What happens | What the owner sees | Why it is safe |
|---|---|---|
| The download stops half way | nothing; Admin says "download failed, trying again" after three | staged in `app\updates\`, verified before unpacking |
| The server reboots during an update | the old or the new version starts, never half of one | `.partial` until whole, `current.txt` replaced atomically |
| Two updates at once | one runs | one job; the install lock; the hand-over lock |
| A new version will not start | the previous version back within minutes; Admin says why | the host's rollback (no library migrated) |
| A migration fails | that library refused with its sentence; the others served | each migration backs up first and runs in its transaction |
| A version that only added to the schema is bad | the previous version back, as for any bad version | the previous code still opens the library (D1) |
| A version with a destructive migration is bad | Admin says "rolled back code cannot open the migrated library: restore or fix forward" | never an automatic restore; a fix pushed is the usual way |
| An install far behind | it steps through a required-stop release, then the newest | each release names its baseline (D1) |
| The owner is mid-edit | the update waits until idle; then a page banner, a reload | the drain rule the launcher already uses |
| GitHub or the network is down | nothing | the running version keeps running |
| A tampered or hand-uploaded zip | refused, said on Admin | hash and attestation checked before unpacking |

Tests: scenario tests in homes of their own, on GitHub, against a release served by a small local HTTP server in the
test (a zip made by the release build's own function): "an update arrives while a bulk edit runs", "the download is cut
off", "the machine restarts at each step of an update" (the updater stopped after each step, then started again),
"a release that does not start is rolled back", "a release that migrates", "a release with a wrong hash", "two checks at
once". The service itself (WinSW) is checked by hand in S0 and the U6 dress rehearsal on the desktop; a test does not
install a Windows service.

## The owner's answers (2026-12-26)

Design only: nothing is built until the owner says the move starts (2026-12-26: "we should not start this yet").

- **Q1: (c)** the server takes only a release the owner promotes (GitHub's "latest"); every release a feature's last stage end starts
  is a prerelease (2026-12-31; until then a green GitHub whole-suite run, before that every passing push). Admin may say that a newer prerelease waits.
- **Q2: (b)** a staging install on the desktop: it takes every prerelease, through the same installer and update check
  as the server, in a sandbox home (`scripts/sandbox.py`'s kind: library copies, roots at empty folders, never the live
  share); the owner tries it there, then promotes. It is the first user of a release, so U2, U3 and U5 have a real
  instance before the server exists.
- **Q3: (a)** a release that migrates is applied when idle, each library backed up first.
- **Q4: (c) for now**, a card perhaps later, "it should invisibly pick up the card if it appears and then use it". The
  models already choose the card when torch sees one (`tagpup/ml/clip.py` and `tagpup/ml/scrfd_adaface.py`:
  `"cuda" if torch.cuda.is_available() else "cpu"`), and `clip_convert.gpu_encodes` looks for NVENC once a process. So
  the server installs the CUDA build of torch (the `cu121` lock) even with no card (follow-up answer: "Always CUDA
  build"): it runs on the processor today and on a card after its driver and a restart, with no second code path. CI
  keeps the `cpu` lock. Left for the day a card arrives: S0's session-0 check.
- **Q5:** keep the public name (the Funnel node moves under it). **Revised 2026-12-26** (the owner: "change tagpup funnel
  to make a private alias too, like the tagpup alias"): the private door gets a name of its own too, a third node beside
  the public one, so it no longer carries the machine's name and moves to the server unchanged:
  - a userspace `tailscaled` node as the public one is (its own state folder and pipe, started at logon on the desktop,
    unattended on the server), named `tagpup-admin` (the owner, 2026-12-26), not the machine's name; tailnet only: `tailscale serve` 443 to the remote
    door (8091), never Funnel. The private address loses its `:8443`.
  - No code: the private names are `TAGPUP_REMOTE_HOSTS` less `TAGPUP_PUBLIC_HOST` (`security.private_hosts`), and a
    passkey's site is the name without its port (`auth.relying_party`). The alias goes first among the private names,
    so an admin's invite link uses it; the machine's name stays beside it until the passkeys made there are made again,
    then leaves the list.
  - Passkeys, counted 2026-12-26 (read-only, the desktop's accounts file): 3. The admin's with no door recorded (the
    private address's) is made again once, at the alias. The admin's phone one (`public`) is untouched. A family
    member's with no door recorded was most likely made by an invite at the public name (an invite's host is the
    first of `TAGPUP_REMOTE_HOSTS`, the public one), so untouched too; the row does not record its site, so the first
    sign-in after the change tells. After that each moves with its alias, and the cut-over makes none again.
  - The MCP's address (Q9) is `/mcp` on the alias, so Claude's setting does not change at the cut-over either.
  - At the cut-over each alias moves: the desktop's node removed from the tailnet first, so the server's node takes the
    same name (Tailscale gives a taken name a suffix).
- **Q6: (a)** the backups stay on the desktop as an archive.
- **Q7, Q8:** accepted (2026-12-26): the desktop routes hidden on a server with no desktop; two DECISIONS rows when
  built (a service with a small host; the MCP as below).
- **Q9: (b)** (2026-12-26: "q9 can keep it as its own process"). The owner asked whether a separate process is needed when
  the app always runs: not for uptime, but it is the cheaper build. `tagpup/mcp/server.py` is already its own program
  (`build().run("stdio")`); on a port it is the same program with MCP's HTTP transport, whereas inside the app it would
  join Flask (WSGI) to the MCP library's Starlette (ASGI) in the app's process. Its queries on `faces` stay out of the
  pages' process, and it answers while the app hangs.

- **Q11, Q12: libraries and code may drift apart** (the owner, 2026-12-26: "the schema diffs before were made to just
  keep diffs for one version at a time, we may need to adjust ... to let users drift between multiple versions"; agreed
  to both recommendations). What copes today (read 2026-12-26): a library at any schema from the baseline (32) runs
  every step to `LATEST` in one go (`schema.MIGRATIONS`, 33 to 41), so skipping releases forward works; an undo made at
  an older schema is allowed unless a migration between touched a table the journal keys (`journal.schema_gap_blocker`).
  What does not: older code opens no newer library (`schema.newer_problem`), even after a migration that only added a
  column (8 of 33 to 41 only added; 33 alone destroyed), so the host's rollback stops after every migration; and the
  baseline rose as the owner's oldest snapshot aged out (DECISIONS 2026-10-15), so an install further behind is refused
  (`TooOld`) with no way forward.
  - **Q11: (yes)** each library carries a second number, the oldest code that may open it (unit D1).
  - **Q12: (a support window)** a step is folded into the baseline only when it is more than 6 months old, and the
    updater goes through a required-stop release for a library below a release's baseline (D1, U5).

**Q9. The MCP server on a port of the server's, instead of SSH?** (a) as above: stdio through SSH; (b) an MCP program of
its own on a port of the server's (the doors' next), MCP's Streamable HTTP, still reading each library file itself, so it
answers while the app is down or mid-update; started and watched by the host beside the server; reached only on the
tailnet through `tailscale serve`, never Funnel; a token in Claude's MCP setting; read-only, as now; (c) an endpoint
inside the app at a door (it would stop with the app: refused by DECISIONS 2026-12-21).
Recommended: (b). DECISIONS 2026-12-21 named this as the fact that reopens it ("a client off this PC"); (b) keeps the
reasons that decision gave (it reads the files, answers when the app does not); the server then needs no SSH server for
the MCP (the CLI is run over Remote Desktop). It adds a port and a token: the security reviewer reads it.

**The MCP's token** (the owner agreed, 2026-12-26):
- **Kept** in the accounts file, owned by `tagpup.services.accounts`, as one more kind of credential beside sessions and
  invites: only its SHA-256 is stored (as `_token_hash` stores a session's), with the admin who made it, a name ("desktop
  Claude") and when it was made. No second credential mechanism, no token file.
- **Made** on Admin, at the private door only, by an admin signed in with a passkey: "MCP access, New token", shown once
  to copy. The server's CLI makes one too, for the first time and for a lost one (over Remote Desktop).
- **Held** on the desktop in a Windows user environment variable, and Claude's user-scope MCP setting names it:
  `claude mcp add --transport http --scope user tagpup https://<private door's name>/mcp --header "Authorization: Bearer
  ${TAGPUP_MCP_TOKEN}"`. Never in a repository, public or private.
- **Checked** by the MCP program before any tool runs: the header's hash looked up read-only in the accounts file at each
  request, so a token revoked on Admin, or its admin disabled, stops at the next call with no restart. The MCP writes
  nothing (DECISIONS 2026-10-28), so no "last used" is kept.
- **Reached** only on the tailnet: the MCP listens on loopback; `tailscale serve` maps `/mcp` on the private door's name
  to it over HTTPS (Tailscale's certificate); never Funnel. The token travels only inside TLS.
- **Q10. Does the token expire?** (a) never, revoked on Admin; (b) after a year, Admin warning a month before.
  **Answered (a)** (2026-12-26): the tailnet already limits who can reach it, and an expiry would stop Claude's MCP without warning in
  a session. The security reviewer reads the whole of this.

## Prep: what can be done before the move

Split by whether it needs the server. None of it starts until the owner says so.

**The owner, no code, any time:**
- P1. S0's checklist on the server: Windows version, memory, disk free, CPU, Tailscale, ffmpeg; and, once U6 can
  install a release into a sandbox home there, an index of 50 sample photos timed (memory is not in question: 32 GB, the owner 2026-12-26).
- P2. GitHub: two-factor sign-in on the account, branch protection on `main`, immutable releases turned on. Done
  2026-12-27 (owner: "Add the rule (Recommended)"): a ruleset on `main` refuses a force-push and deleting it, no
  pull request required. Immutable releases wait until U2's workflow has published.
  2026-12-28 (owner): two-factor sign-in was already on ("2-factor signon is already setup for github");
  "nobody else can push.", so no ruleset on tags is needed and immutable releases are optional.
- P3. The private repo: a `machine.json` for the desktop staging home and one for the server (the doors' names, the
  channel: `prerelease` for staging, `latest` for the server).
- P10. The private door's alias (Q5), on the desktop: the node made and started at logon, the alias added first to
  `TAGPUP_REMOTE_HOSTS`, the admin's private-door passkey made again at it, then the machine's name taken out. No code;
  the private repo's runbook (family-deploy) records it. Done 2026-12-28 (owner): the `tagpup-admin` node is live and
  the machine's-name door is retired (the runbook, family-deploy 32be4bc). The family's own web address is a
  redirect at its registrar to the public door: no TagPup change.

**Code, proven on the desktop staging home first** (each a unit as above; the staging home is each one's instance):
- P4 = U1, the runtime list and its locks. It also ends today's fragility: the installed copy runs the checkout's
  `.venv`, so a package change reaches a running version by hand (`install_app.default_python`).
- P5 = U2, the release workflow: a prerelease of `main` each feature's last stage end starts, promotion by the owner.
- P6 = U3, an install from a release with its own environment; the staging home is its first install.
- P7 = U5, the update check, on the staging home's prerelease channel.
- P8 = U4, the host: on the desktop it runs the staging install from a logon task; the Windows service is the server's.
- P11 = U6, the one-time installer and its repair mode, rehearsed on the desktop into a sandbox home.
- P9 = D1, libraries and code drift apart: first of the code units, since U4's rollback and U5's required stops
  read it; its instance is the staging home rolled back across an additive migration.

### The prep's merges (2026-12-27, the planning run, with the Data and Integration owners)

Uncuttable for U1: its lock files are generated (`uv pip compile --generate-hashes`) and run to thousands of lines; a lock
cut in two does not install, and the runtime list, the locks, CI's install and the test that keeps them agreeing change
in one merge or GitHub tests a list the server does not run.

U3 and U5 are each cut into merges that leave the trunk whole (each brief's `Unit:` line names U3 or U5 with a note):
- U3a: `tagpup/deploy/release.py` (the manifest and its checks) and `environments.py` (an environment per lock), used
  by nothing yet but their tests. U3b: `scripts/install_app.py --release`, on U3a.
- U5a: `tagpup/deploy/updater.py`: check, download, verify, unpack, environment, the new version's `--check`,
  `state.json`, Hold; the recurring job `updates`, registered only when the process runs under the host (a variable
  the host sets), so the owner's installed copy and a checkout never update themselves.
- U5b: the switch (idle, `current.txt`, drain, the host's exit code), after U4. U5c: Admin's Status (the update state,
  "Check now", "Hold updates", a newer prerelease waiting, Q1), the one unit with a web/ change and its browser test.
Order: D1 and U1 first, side by side; U2; U3a; then U3b and U5a side by side; U4 after U3b and U5c after U5a, side by
side; U5b after U4 and U5a; U6 last.

D1, settled with the Data owner:
- `oldest_reader` is a nullable column on `schema_version`, added by migration 42 (ADDITIVE); `schema._Run.migrate`
  writes it in the transaction that records a step that raises it; `schema.oldest_reader(conn)` reads the largest.
  Steps 32-41 all count as raising it, so every library reads 42 after D1 (no code below 42 reads the number).
  `schema.opens(found, reader, baseline, latest)` is the one judge: `problem_on`, `_ensure` (an allowed newer library
  returns before the migration runner takes its lock), the long-lived recheck, and U4/U5 with a manifest's numbers.
- `Migration` gains `older_writes` (the writer that fills what the step adds when older code wrote the row; None: the
  step raises the number; only an ADDITIVE step may name one), and `schema.SHIPPED` holds each step's date, kept when
  the step is folded into the baseline. A step qualifies only when a static check passes (no new trigger, no
  `NOT NULL` column on a table that existed; tests/test_migrations.py) and it adds no row older code would misread (a new
  meaning in an existing table, 37's shape) and no derived value an older write leaves stale rather than NULL (40's).
- The window (Q12): a raise of the baseline folds in only steps shipped at least 183 days before it. BASELINE 32
  (raised 2026-10-15, before the window) is the one dated exception (owner, 2026-12-27: "Record the exception
  (Recommended)").
- Migration 42 runs on the live libraries (8, all at schema 41 on 2026-12-27; one nullable column, no row
  rewritten; one-way: code from before D1 refuses a library at 42), owner, 2026-12-27: "Yes, migration 42
  (Recommended)".
- With older code allowed on a newer library, a hand-over's old server is no longer refused by the recheck while the
  new one migrates an additive step: both may write, and D1's scenario covers it. Code from before D1 opens no library
  at 42 (as today it opens none newer than it): the host counts such a previous version as "does not open".

Where each piece lives (the written-brief reviews, 2026-12-27): U3a owns the one `machine.json` reader (repo,
channel, API base, variant, doors; read from that file only, no route writes it), the constant that says a process
runs under the host, and the find and fetch of a channel's release; U3b extracts the launcher's `current.txt`
writer (`launcher.write_current`), which U4 and U5b call. A release is verified with `gh attestation verify
--signer-workflow` of this repo's release.yml from `main`; gh missing or failing refuses, never skips; the manifest
is read from inside the verified zip. The host starts a version with an allow-list of variables (the home, the
servers folder, the doors from `machine.json`, and a PATH of the tools folder's program folders, which
`host\tools.json` records, and System32), never `own_home_environment`, which is for tests.

The host (U4) stays stdlib plus `tagpup.core.processes`: it asks the previous version's `tagpup_web.py --check`
(which says whether every library opens, through `schema.opens`) rather than importing `schema`. Its "start the new
version" exit code lives beside `launcher.PORTS_TAKEN`.

The desktop rehearsal: U4 and U6 stop at WinSW's XML written and the host run in the foreground or from a logon task, in
a home of their own with free ports and their own `TAGPUP_SERVERS` (`own_home_environment`), never reaching the owner's
server through `launcher.folder()`. Installing the service (elevated, a local account) is the owner's, by hand. The
release workflow publishes a draft, attaches its assets, then publishes it as a prerelease: immutable releases lock
assets at publish, and still allow deleting a release (its tag name is not reused; ours are unique).

**Server only, when the move starts:** U6 run on the server (built in the prep), the MCP on its port with its token (Q9, Q10), the desktop routes on a headless
machine (Q7: no instance until a headless server exists), U7 the cut-over, U8.

### The service installs itself (2026-12-30, the planning run, with the Integration owner and the security reviewer)

The owner, 2026-12-30, to "Which design should the server install follow?": "Service installs itself (Recommended)".
The option as it was put: "The elevated installer only prepares the tools folder, the service account, the folders'
rights and the service, and drops the checked release zip. The service then installs that first release with its own
account, through the same path it already uses for every update. No elevated run writes anything the service can
write, so this whole class goes away, and two install paths become one."
And, 2026-12-30, to "Which account should the TagPup Windows service run as on the server?": "Virtual account
(Recommended)" (the option: `NT SERVICE\TagPup`, no password, cannot sign in, nothing expires, registered by the
installer in one call; another machine's shares reached only as the computer, which no root needs: the photos are on
the server's own disk; the server's CLI becomes a question for the move).

Why: the security review of branch prep-host-tools-envs (the fix for #6040, #6041, not merged) showed the elevated
installer steered by the service's account wherever it writes, removes or opens under `<app>`, which that account may
modify: a junction swapped in around the environment lock's open (the lock's files written into another folder,
observed), `rmtree` through a junction swapped in after the look (a tree deleted as Administrator, observed), and
`make_current` writing the launchers through an `<app>` junction into all-users Startup. Checking each path loses the
race, as checking each file did for the tools folder (2026-12-28): the rights are set, never asked.

**The rule.** No elevated run writes, removes or opens anything under `<home>` or `<app>`. The elevated installer works
in `<Tools>` (administrators-only, set on every run, d83166adf) and in its own staging folder; it grants the service's
account its rights on `<home>` once and registers the service. Everything under `<home>` and `<app>` is written by the
service's account alone: a link it plants there steers only itself.

**What Install-TagPup.ps1 keeps**: `<Tools>` set each run; uv, Python 3.11.9, gh and ffmpeg at their pins; and, new in
`<Tools>`:
- `<Tools>\service`: WinSW's exe and XML. The XML names the host's Python, `<Tools>\host\start.py`, the home, the port
  and the tools folder (`--tools`), so `tools.json` (`host.put_tools`, `read_tools`) goes; it also carries `--repo`,
  `--channel` and the service SID the installer computed (`S-1-5-80-...`), and its `workingdirectory` is `<Tools>\host`
  (at a first start nothing under `<app>` exists; P-I11, P-S2, P-S5). WinSW's `logpath` stays
  `<app>\service`, written only by WinSW running as the account; WinSW is never run elevated (the service is registered,
  stopped and removed through the service manager, SI6), since a WinSW command run elevated appends its log there.
- `<Tools>\host`: the bootstrap host (`start.py` and HOST_FILES from the verified release). `start.py` runs on an allow-list,
  asked of its own token in-process (ctypes: the user SID, CheckTokenMembership of S-1-5-32-544; no child started
  before it): only as the service SID the XML names, or, in an install made with `-NoService` (a mark in `<Tools>` the
  elevated run writes), in the foreground with Administrators not enabled (a filtered UAC token, the desktop
  rehearsal's). Everything else is refused before it opens anything under `<app>`: LocalSystem, LocalService,
  NetworkService, an elevated administrator (P-S4, P-S5). The refusal is one function in `host.py` taking the token
  facts, which `start.py` calls from its own `<Tools>\host` copy (P-I8, P-I9). Then it runs the newer of `<app>\host`'s host (the host's own update, `put_host`, as
  the account) and its own. `put_host`'s proof copy and `_folder`'s link check defended an elevated writer; they go.
- `<Tools>\drop\<tag>\`: the release the run verified: its zip, SHA256SUMS, its attestation bundle, and the code it
  unpacked. Made anew each run as Put-Pinned makes a folder, older drops removed by the elevated run alone (its own
  folder). The service only reads it. Nothing secret is put in `<Tools>` (Users read it).
- Repo and channel from its arguments (`-Repo`, a new `-Channel`), never from `machine.json`; the host refuses a
  `machine.json` naming another repo than the XML's `--repo`, nothing fetched, said (P-S2); whether a server answers,
  asked over loopback (`/api/server`), its version printed only when it is named as a version.

**What it stops doing**: `install_app.py --release` (versions, envs, current.txt, launchers, every removal under
`<app>`), `$RoomAsk`, step 8's hand-over (`launcher.make_way` run elevated on a record the account writes), reading
`machine.json`, `machine_roots.json`, the servers' records or current.txt, and `--service` writing under `<app>` (the
host, `tools.json`, the XML, `Start TagPup host.cmd`). A home with no `machine_roots.json` is said by the host at its
first start, not refused by the installer.

**The one install path**: `tagpup/deploy/install.py` `install(...)`: room (the zip, the code, an environment when the lock
is new), `release.take`, the lock's bytes checked against the checked `release.json` (c13ee3730's 21 lines, which are not on the
trunk, re-implemented, P-I7), the environment built with `uv pip sync --no-build --require-hashes` always (`--no-build`
re-implemented too; the locks checked wheels-only: a lock with an sdist-only line is refused), the version's own
`--check`, then the prune of versions and environments no kept version uses. The prune keeps the newest 3, the new one,
the current one, and the host state's `previous` and `rolled_back.to` (the rollback's target, P-I14). `to_remove`,
`versions`, KEEP, `leave_what_is_open` and `open_by_running_pythons` move from `scripts/install_app.py` into
`install.py` (one copy; `install_app.py` imports them, P-I15). `install` takes INSTALL_LOCK itself, for `take` and for
the prune only, never over the environment's build, which would block a by-hand install and the switch for an hour
(P-I13). gh and uv are started by their absolute path, given by one resolver in `tagpup/deploy` from the PATH's
folders, never the cwd, refused when absent (P-S3). `install` never writes
current.txt, whose writer stays `serving.write_current`, called by `install_app.py --release` after `install` and by the
switch (`updater.Switch`). Its callers: `updater._stage` (a download) and `install_app.py --release` (the host's first
start from the drop; a desktop sandbox). `install_release`, `zip_holds` (and the ps1's `$RoomAsk`, which imports it),
`has_its_programs`'s release call, the release half of `make_current` and RELEASE_LAUNCHERS are deleted;
`has_its_programs` itself stays for the checkout install (the ae726d6 guard, P-I6). A release install writes no launcher (the server's CLI is U8's, at the
move). It runs on the base Python with the standard library only (probed 2026-12-30: `tagpup.deploy.updater` loads 37
tagpup modules, no third-party one); `install.py` imports no `job_runs`.

**A release verified with no token** (spike, 2026-12-29: `gh attestation verify --bundle` on release
20261228-221740-8a49aea2b582 exited 0 with no `GH_TOKEN` and an empty gh config, 1 on a changed file): release.yml
attaches the attestation bundle as an asset before it publishes, and `release.attested_by` verifies with `--bundle`. The
service's account then needs no gh sign-in (a virtual account cannot sign in). The service verifies every release
again, the first included: one path, no skip keyed on where a zip lies. A release with no bundle (the one prerelease
before this) is refused, said.

**The first start** (and a repair's newer zip): with nothing running, the host takes the drop when its release is newer
than the version current.txt names (any, when it names none) and not as new as the state's `rolled_back` `from`
(`release.newer`, with `STAMP` and `VERSION_NAME`, moves to `tagpup/deploy/__init__.py` in SI1, which the host and the
updater both ask; it says what it compares and what a name that is no version does, P-I10). The drop is found only
from `--tools` (the XML), never under `<app>`, `<home>` or from a variable (P-S16), and passes the gates a download
passes (`newer`, `rolled_back` `from`, `libraries_judged`, `take` given the drop's tag, D-7, P-I21); `machine.json` (its
repo the XML's) is read before the drop is taken (P-I12). The drop of the tag current.txt names is taken again when that
version's folder is missing or its `--check` fails (a repair, P-I16). It runs
`<Tools>'s Python -I <drop>\code\scripts\install_app.py --release <drop zip> --to <app> --home <home> --apply` with its
own `environment()`, then reads current.txt. A failure with no version stops the host with the install's last line,
kept in its state for Admin; with one, it is said, kept, and the version current.txt names is started. A service stop
during the install ends the install's tree. A newer release on the channel needs no drop: the running server's update
check takes it as now. A `-Release` zip (offline, or not the channel's newest) is taken at the host's next start; the
installer says so.

**The account and the service** (SI6): the installer creates the service with `NT SERVICE\TagPup` as its account
(never LocalSystem, not for a moment) and `start= demand`, sets its required privileges to SeChangeNotifyPrivilege alone
(SeImpersonate is not kept: a service account holding it is no boundary from SYSTEM), reads the account and the
privileges back, and only then sets it automatic (P-S14); its ImagePath, WinSW's exe in `<Tools>\service`, quoted. Every
run reads the service's account and privileges and stops when they are not as set (P-S6). WinSW is never run elevated:
register, stop and remove go through the service manager (D-4).
The owner, 2026-12-30, to "On the server, may other local accounts read TagPup's home folder (the libraries, accounts
and backups) and its app folder?": "No other account (Recommended)" (the option: only Administrators, SYSTEM and
`NT SERVICE\TagPup` (Modify); the owner's own sign-in opens `D:\TagPup` only when elevated, and Explorer's "Continue"
adds that account to the folder for good). So the installer makes `<home>` and `<app>` (`<home>\app`, always; `-To` is
refused for a service install, P-I18) itself, once, empty, each refused when it is a reparse point or exists holding
what the installer did not make, with a protected DACL: Administrators, SYSTEM, and the account Modify, the root's entry
without Delete (inherit-only Modify for what is beneath), granted on the folder's handle, the folders above walked as
Get-AboveProblem walks `<Tools>`'s, never `icacls /T` (D-3, P-S11, P-S12, P-S13). A folder it made, already carrying
the grant, is left untouched and said. Python, uv and ffmpeg (NVENC) are checked to run under those privileges before the
cut is kept.

**The desktop rehearsal** stays as it was: the installer run elevated into a sandbox home with `-Tools` its own and
`-NoService` (it registers nothing and grants nothing on this PC), then the host run in the foreground as the owner, not
elevated.

**How the rows close**: #6040 and #6041 close `fixed` at SI5, where the installer stops running an install (the
environment is built only by the service's account), with `--no-build` and the checked lock bytes re-implemented by
SI1, guarded by SI5's behavioural test (P-S8): the installer run with `-NoService`, `-To` and `-TagPupHome` absent, and
again with each a junction to a canary folder, exits 0, the absent stay absent, and the canary's listing and stamps are
unchanged.
prep-host-tools-envs is not merged: its rows (its pending file, B-1..B-3; round 1's E-I1..E-I5, E-R1..E-R6, S-1..S-5)
are about code that never reaches the trunk and close with it; what of them applies to the trunk is in the rows recorded
with this section. Its worktree and branch are removed once SI5 merges.

| Unit | What | Depends on | Est. added / removed |
|---|---|---|---|
| SI1 | `tagpup/deploy/install.py`, the one install path; `_stage` and `--release` call it; no launcher in a release install; an update prunes and asks room | none | 450 / 300 |
| SI2 | the attestation bundle: release.yml attaches it, `attested_by --bundle`, `fetch` takes it | SI1 (release.py, install_app.py, the ps1, the installer test) | 200 / 60 |
| SI3 | the service's files in `<Tools>`: `--service` writes WinSW, the XML with `--tools`, `--repo`, `--channel` and the service SID, the bootstrap `start.py` on an allow-list; `tools.json` goes | SI2 (install_app.py, the ps1, the installer test) | 400 / 350 |
| SI4 | the host takes the drop at a start, through the updater's gates | SI3 (release.py, host.py) | 350 / 100 |
| SI5 | Install-TagPup.ps1 drops the release and writes nothing under `<home>` or `<app>`; the runbook | SI4 | 350 / 450 |
| SI6 | the installer makes `<home>` and `<app>` with their rights once and registers the service under `NT SERVICE\TagPup` with its privileges | SI5 (Install-TagPup.ps1) | 300 / 50 |

The chain is linear, SI1 > SI2 > SI3 > SI4 > SI5 > SI6: SI2 and SI3 both edit `install_app.py`, the ps1 and the installer
test (P-I5). Each unit deletes the scenarios it kills, changes its charter rows (row 105 names `tools.json`, `put_tools`,
`code.txt`, I81; rows 19, 101-103 `--release` and the stage), ARCHITECTURE.md (:68, :195; Scope gains
`tagpup/deploy/install.py`) and takes its scenario ids, the next free in `tests/owners.py`, in the same commit (P-I24,
P-I25). The rows of the sweeps that hold on the trunk are recorded in findings.md, each naming its unit, and closed by its merge:
SI1 #6101, #6103; SI3 #6097, #6100, and #6099 with SI6; SI5 #6098, #6102.

**Review (2026-12-30).** The sweeps (security D-1..D-10, Integration X-1, X-2) and the written-plan reviews (Integration
owner P-I1..P-I25, security reviewer P-S1..P-S23), one decision each, by unit:

SI1:
- P-I1: SI1 is given the ps1 and removes `$RoomAsk` (ps1:156-163, :625), which imports `zip_holds` and `variant_of`; room
  becomes `install`'s.
- P-I2: SI1 is given `tests/test_the_server_installer_runs_once_and_repairs.py` (:476, :504-508) and
  `tests/test_a_server_is_installed_from_a_release.py` (:131, :180-189, :237, :245, :279-283); the repair-of-launcher
  scenario is deleted there.
- P-I6: `has_its_programs` is kept for the checkout install (install_app.py:466); only its release call (:590) goes.
- P-I7, P-S21: c13ee3730 (release.py, install_app.py, their test) and `--no-build` are re-implemented, guarded: the uv
  argv holds `--no-build` and `--require-hashes`; a lock whose SHA-256 is not `release.json`'s builds nothing; a lock with
  an sdist-only line is refused.
- P-I10: `newer`, `STAMP` and `VERSION_NAME` move to `tagpup/deploy/__init__.py`; it says what `newer` compares and what a
  name that is no version does.
- P-I13: `install` takes INSTALL_LOCK itself, for `take` and the prune only (updater.py:289-302; install_app.py:98).
- P-I14: the prune keeps the host state's `previous` and `rolled_back.to` (host.py:484-497); a scenario.
- P-I15: `to_remove`, `versions`, KEEP, `leave_what_is_open`, `open_by_running_pythons` move to `install.py`; one copy.
- P-I22: `--release latest` stays (the desktop sandbox); `--local-build` stays for tests and the checkout's own build,
  never passed by the host.
- P-S3: one resolver in `tagpup/deploy` gives gh's and uv's absolute path from the PATH's folders, never the cwd,
  refused when absent (release.py:261, environments.py:128); guard: `attestation_command()[0]` and `_uv`'s argv[0] are
  absolute.
- D-9, X-1: a service install writes no launcher under `<app>` (install_app.py:127, :138, :493, :785).
- X-2 (low, user action: each update with a new lock keeps about 5 GB): an update prunes and asks room through `install`.

SI2:
- P-I3: SI2 is given the ps1's verify (download the bundle, `--bundle`, ps1:608-609) and the three tests holding it equal
  to `release.attestation_command` (installer test :494; `test_a_release_is_installed_whole.py`:168;
  `test_the_server_stages_a_newer_release.py`:210). The ps1's "gh signed in" check stays: the administrator's gh
  downloads the release.
- P-I23: the bundle is written into `dist/` after attest and before `gh release create` (release.yml:149-170); its asset
  name once in release.py; `tests/test_a_release_is_built_from_a_commit.py` holds release.yml to it.
- P-S17: `attestation_command` keeps `--repo`, `--signer-workflow`, `--source-ref`, `--deny-self-hosted-runners`
  (release.py:261-263) and adds `--bundle`; never `--custom-trusted-root`; no fallback to the API lookup when the bundle
  is absent. Guard: the argv test, the ps1-equals-release.py test with `--bundle`, one nightly real-gh case: a valid
  bundle from another repository refused.
- P-S18 (low, user action: a release whose bundle asset is replaced): the bundle is capped at MOST_ANSWER, fetched by its
  fixed name; an oversized one is ReleaseRefused.
- P-S19 (low, user action: an offline install): `-Release` requires the bundle beside it, copied with it (Copy-Given);
  `-Release` without one stops before anything is put in `<Tools>`.

SI3:
- D-1: the bootstrap `start.py` in `<Tools>` refuses before it opens anything under `<app>` (host.py:470 runs only after
  START_PY imported code code.txt names).
- D-4, P-S6, P-I19: WinSW is never run elevated; the sentence telling the admin `TagPup.exe install` (install_app.py:783-790)
  and HOST_BY_HAND under `<app>` go. Guard: no shipped text names `<exe> install`.
- D-5: `--tools` in the XML in `<Tools>`; TOOLS, `put_tools`, `read_tools` (host.py:164, :169) go.
- P-I4: SI3 is given installer test :481, :607; `test_the_service_is_set_up_for_winsw.py`:118, :142;
  `test_the_host_keeps_the_server_running.py`:114-118, :414. `--service` keeps its arguments until SI5.
- P-I8, P-I9: the refusal is one function in `host.py` taking the token facts, scenario-tested; `start.py` calls its own
  `<Tools>\host` copy's; Host.run's SYSTEM_SID/`account_sid` check goes or is that call; tests that start the host pass
  the facts in (GitHub's runner is an elevated administrator).
- P-I11: the XML's `workingdirectory` is `<Tools>\host`.
- P-S2: the XML carries `--repo` and `--channel`.
- P-S4: `start.py` asks its token in-process (ctypes), starts no child before it. Guard: `start.py` with a spy on
  `processes.run` refuses with zero children; the XML's `workingdirectory` is under `--tools`.
- P-S5: the allow-list (above). Guard: a table over SYSTEM, LocalService, an elevated admin, a filtered admin, the
  service SID.
- P-S7: `--service` takes `--to` and `--home` as strings for the XML only (no `take_install_lock` :805, `read_current`
  :740, `machine(home)` :751). Guard: `--service --apply` with both naming absent paths exits 0 and neither exists after.
- P-S22 (low, user action: a first start with a temporary profile): `environment()` sets TEMP, TMP and GH_CONFIG_DIR under
  `<app>` (host.py:95-98). Guard: an `environment()` test, each under installed.

SI4:
- D-7, P-I21: the drop passes a download's gates (updater.py:240, :243-246; release.py:406); the host passes the drop's
  tag (a new argument) and `take` holds the zip to it.
- D-8 (low): the first install runs the verified unpack in `<Tools>\drop\<tag>\code` with `<Tools>`' Python `-I`; old
  drops removed only by the elevated run.
- P-I12: `release_home_problem` changes (install_app.py:525, :635, :653): a home with no `machine_roots.json` is said by
  the host, not refused; Host.run reads `machine.json` (its repo the XML's `--repo`) before the drop is taken.
- P-I16: the drop of the tag current.txt names is taken again when that version's folder is missing or its `--check`
  fails.
- P-I20 (low): the drop folder is one constant in `tagpup/deploy/__init__.py`; the installer test holds the ps1's equal.
  SI4 added `deploy.DROP`, `DROP_CODE` and `ZIP` alone (the ps1 drops nothing before SI5): SI5's drop brings the test
  holding the ps1's `drop`, `code` and zip name equal to them. The host says at a start why a drop older than the
  version current.txt names is left; SI5's installer says, for a `-Release` zip, that it is taken at the host's next
  start only when newer than the version running (`/api/server`).
- P-S2: a `machine.json` naming another repo is refused, nothing fetched, said.
- P-S15: the host's command holds no `--local-build`, has `-I`, its Python and script under `--tools`; a drop with one
  changed byte or no bundle leaves no version and no current.txt, the reason in the state.
- P-S16: the drop is found only from `--tools`. Guard: a drop planted under `<app>` or named by a variable is not taken.

SI5:
- D-2, S-4/B-3: the elevated run opens, writes and removes nothing under `<home>` or `<app>` (ps1:121-122 via :621/:646,
  :472-480, :625, :645; install_app.py:493-509, :543, :669, :741, :751; release.py:376, :429; environments.py:149).
- P-I17 (low): SI5 adds `-NoService` and `-Channel`; the by-hand host command is written only by a `-NoService` run, into
  `<Tools>\service`, with the `-NoService` mark. A service install removes a mark left there (the allow-list would stay
  widened); until SI5 nothing writes one, so no install made by a prerelease of SI3 or SI4 can be started, and none is
  installed or promoted. `--repo` becomes required once the ps1 passes it. The runbook names WinSW's log
  (`<app>\service`) as where a service that stops at once says why, and SI5 rewrites what SI3 made false:
  docs/DEVELOPMENT.md on `app\host\tools.json`, `<home>\app\service` and `Start TagPup host.cmd`, and the ps1's
  docstring and step 8.
- P-I18 (low): a service install's app folder is `<home>\app` always; `-To` is refused for it.
- P-I25 (low): SI5 runs `tools/retro_metrics.py --branch` before its last commit.
- P-S8: the behavioural guard (above, How the rows close).
- P-S9: ValidatePattern on `-Repo`, ValidateSet('latest','prerelease') on `-Channel`. Guard: `-Repo "a/b --x"` and
  `-Channel other` stop before any download.
- P-S10: the loopback `/api/server` ask is a raw HttpWebRequest, no redirect, no proxy, no credentials, 5 s, a 4 KB cap,
  the tag matched to `$VersionName`; it decides nothing but a printed line. Guard: fake listeners (302, HTML, 10 MB,
  ANSI escapes, silent): the same exit, none of their bytes printed.
- P-S20 (low, user action: a repair by hand): `install` asks the same refusal `start.py` does: the one function
  SI3 made (P-I9, in a file of HOST_FILES, so `start.py`'s `<Tools>\host` copy holds it), the token facts injectable
  for tests.
- P-S23 (low, user action: the move): the runbook names the grant of `NT SERVICE\TagPup` per photo root (read, or Modify
  for the roots TagPup writes), never Administrators.

SI6:
- D-3, P-S11, P-S12, P-S13: `<home>` and `<app>` made by the installer, as above (the owner's answer, "No other account");
  the junction case observed once in the test. Guard: the DACL read back; a junction planted at `<home>` or `<app>` stops
  the run.
- D-4, D-10, P-S6, P-S14: the service created on demand, privileges set, both read back, then automatic; read again each
  run. Guard: a fake `sc qc` answering LocalSystem stops the run; on GitHub's admin runner only (skipped when not
  elevated, never on this PC): register a test service, assert its account, the quoted ImagePath and `sc qprivs` =
  SeChangeNotifyPrivilege alone, then remove it.

What holds (security): a zip replayed under a newer tag (`_manifest(archive, tag)`, release.py:398; ps1:615-616);
GH_TOKEN, GH_HOST and proxy variables (`environment()`'s allow-list, host.py:125-139); zip slip (`_unsafe`,
release.py:400-403); `<Tools>` set administrators-only each run (d83166adf). D-6 (low): Users read `<Tools>`; nothing
secret is put there.

Decision for SI1, SI2, SI3, SI4, SI5, SI6: owner, 2026-12-30: "Service installs itself (Recommended)" (the option
above: the installer prepares the tools folder, the service account, the folders' rights and the service, and drops the
checked release; the service installs it through the path of every update); and, for SI6, owner, 2026-12-30: "Virtual
account (Recommended)" and "No other account (Recommended)". Nothing is installed anywhere (0 services).

## Owner's questions

**Q1. Which pushes does the server take?** (Asked before 2026-12-30, when every passing push was released.) (a) every push to `main` that passes `--fast`; (b) only after that commit
passes the nightly whole suite; (c) only when the owner promotes one (one click on GitHub).
Recommended: (a), with "Hold updates" on Admin. It is what happens today (an install after each merge, the whole suite
nightly), and (b) delays every fix by up to a day. The nightly run can still un-promote: a failing nightly marks its
release as not to be taken, and the server stays where it is.

**Q2. A staging install on the desktop?** (a) none: the sandbox for checking a change, the server's rollback for the
rest; (b) the desktop installs every prerelease into a sandbox home, and the server takes a release only after it has
run on the desktop for an hour.
Recommended: (a) to start. (b) is a later small change if an update ever surprises.

**Q3. A release that migrates a library: automatic or a click?** (a) applied when idle like any other, the library
backed up first; (b) staged, and Admin shows "an update that changes the libraries is ready" with an Apply button.
Recommended: (a). One migration is in flight at a time (CLAUDE.md), each already backs up, and today's installs run them
without asking. This is a one-way choice on the live libraries, so it is the owner's.

**Q4. The card.** (a) a card in the server; (b) the desktop as the card's worker, a plan of its own;
(c) CPU only, accepting slower indexing and conversions. Not decided here; S0's measurements first.
If (a): the service can be WinSW only if S0's check shows the card answers in a service with nobody signed in; if not,
the server signs in automatically and the host starts from a logon task instead (the rest of the design is unchanged).

**Q5. The doors' names.** The public door's name (the Funnel node) can move to the server unchanged: remove the old node
from the tailnet, start the second node on the server, give it the same name. Public links and the passkeys made at the
public door keep working. The private door's name is the machine's own, so passkeys made at the desktop's private door
must be made again at the server's (the server's local door, over Remote Desktop, is the way in if one is lost).
Recommended: keep the public name; make the private-door passkeys again on the cut-over evening.

**Q6. The backups folder (57 GB).** (a) leave it on the desktop as an archive and start the server's backups fresh;
(b) copy it to the server. Recommended: (a); the server's snapshots begin at the cut-over, and the desktop's copy is kept
until the owner removes it.

**Q7. Desktop features on a headless server.** The folder dialog, Show in Explorer and open in its program cannot work
there. Recommended: hidden when the server has no desktop (U4); the Roots dialog's typed path stays.

**Q8. DECISIONS this reverses.** "Not a Windows service" (2026-09-25) becomes a service with a small host, because a
server runs with nobody signed in; the MCP server stays stdio and reads the files itself (2026-12-21) but on the server,
through SSH, because the files are no longer on the desktop. Recommended: record both as new rows with these facts.

## Risks

- **A desktop process writing the old copies after the move.** The checkout's `data/` is the default home; a run from
  the checkout with roots on the live share would write real photos with a stale library. U7 step 6 renames it; the
  test for it is that nothing on the desktop finds a library afterwards.
- **The session-0 card question** (Q4) can change the service choice; S0 answers it before U4 is built.
- **The tailnet's trust.** Today "the tailnet is this PC" (DECISIONS 2026-12-11): any tailnet device reaching the local
  door through `tailscale serve` is trusted. On the server that trust is the same, but the machine is always on and holds
  everything; the security reviewer reads U4 and U7 against it.
- **The repository the server updates from is a trust root.** Whoever can push to `main` and pass the whole suite can run code on
  the server. Branch protection on `main` and the attestation check limit it to this repository's workflow; the owner's
  GitHub account needs two-factor sign-in.
- **Disk.** Three versions are small; a CUDA environment is several GB, and two may exist while a lock changes. U3
  checks space first.
- **Nothing owner-specific in the public repo.** This plan, the installer and the workflow name no machine, library or
  family value; those are in `machine.json` and the private repo.

## References

- GitHub, immutable releases: https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases
  and https://github.blog/changelog/2025-10-28-immutable-releases-are-now-generally-available/
- GitHub, artifact attestations: https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations ;
  `gh attestation verify`: https://cli.github.com/manual/gh_attestation_verify ; offline:
  https://docs.github.com/en/enterprise-cloud@latest/actions/how-tos/secure-your-work/use-artifact-attestations/verify-attestations-offline
- GitHub, REST rate limits (60 an hour without a token): https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- uv, sync and lock: https://docs.astral.sh/uv/concepts/projects/sync/ ; `uv pip compile`: https://docs.astral.sh/uv/pip/compile/ ;
  environment variables: https://docs.astral.sh/uv/reference/environment/ ; PyTorch indexes: https://docs.astral.sh/uv/guides/integration/pytorch/
- WinSW: https://github.com/winsw/winsw ; its XML: https://github.com/winsw/winsw/blob/v2/doc/xmlConfigFile.md ; logs:
  https://github.com/winsw/winsw/blob/v2/doc/loggingAndErrorReporting.md
- Servy, NSSM and WinSW compared (by Servy's author): https://dev.to/aelassas/servy-vs-nssm-vs-winsw-2k46
- A scheduled task "whether logged on or not" runs in session 0: https://techcommunity.microsoft.com/blog/askperf/help-my-scheduled-task-does-not-run8230/375528
- CUDA in a Windows service: https://forums.developer.nvidia.com/t/cudagetdevicecount-fails-to-detect-device-in-windows-service/273671 ;
  Jellyfin, NVENC headless and its service install: https://jellyfin.org/docs/general/post-install/transcoding/hardware-acceleration/nvidia ,
  https://jellyfin.org/docs/general/installation/advanced/windows
- Tailscale unattended on Windows: https://tailscale.com/kb/1088/run-unattended
- Velopack, how an update is staged and applied: https://docs.velopack.io/integrating/overview , https://docs.velopack.io/packaging/deltas
- Watchtower archived: https://linuxiac.com/docker-update-tool-watchtower-reaches-end-of-maintenance/
- Immich, upgrading: https://docs.immich.app/install/upgrading
- Home Assistant, updates and backups: https://www.home-assistant.io/faq/do-updates-break-things/ , https://home-assistant.io/blog/2025/02/05/release-20252
- SQLite, the backup API: https://sqlite.org/backup.html ; WAL and network file systems: https://www.sqlite.org/wal.html
- Passkeys, the relying party ID: https://web.dev/articles/webauthn-rp-id ; related origins: https://passkeys.dev/docs/advanced/related-origins/
- OpenSSH Server on Windows: https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse
