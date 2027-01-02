# Working on TagPup

Short on purpose. Every rule here is one that has actually cost time on this project. The reasoning, and the incident
behind each rule, live in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md); this is what to do. A rule a guard enforces is one
line naming its owner and its guard; a rule with no guard keeps its words here. A rule broken twice moves into a guard.

**New code goes where [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) puts it.** That file is a map: the layers, what each
package owns, the data model on one page, the processes, and where to look for each concern. Check it before adding a
module, a route or a query. **[docs/INVARIANTS.md](docs/INVARIANTS.md)** is one page of the rules whose violation loses
data, each with its owner and the test that enforces it; review against it. **[docs/DECISIONS.md](docs/DECISIONS.md)**
is the owner's decisions, dated, not reopened without a new fact. **[docs/history/](docs/history/README.md)** holds the
design logs (the phases, as built, with measurements) and the closed findings; read it only when asked. **Record every
review finding in [docs/findings.md](docs/findings.md) before fixing it**: a worker's rows in its own file
(`tools/add_findings.py --branch-file`), numbered by `--take` in the merge; a row is committed with its fix, never alone
(retro 2026-12-30).

**Imports**: from the package (`from tagpup.store import db`); `scripts/` holds programs, imported only by their tests; a
module that moves takes every importer with it and leaves nothing at its old name (`tests/test_layers.py`).

## Running things

```
.venv/Scripts/python.exe tools/run_tests.py --fast      # the fast tier, the loop while editing
.venv/Scripts/python.exe tools/run_tests.py             # every tier: once at a feature's end, on its merged trunk
# add --real-exiftool only after an ExifTool version change or a change to code that shapes its commands (owner, 2026-11-24)
.venv/Scripts/python.exe tools/affected_tests.py        # the test files a change reaches
.venv/Scripts/python.exe -m unittest discover -s tests -t . -p "test_*.py"
node --test tests/frontend/*.test.mjs                   # the glob: `node --test tests/frontend/` fails on harness.mjs
.venv/Scripts/python.exe -m ruff check .                # also inside the suite (tests/test_lint.py)
```

No `pip.exe`, no `Activate.ps1`, no pytest: invoke the interpreter by path. `ruff.toml` selects rules that catch defects;
one wrong for this codebase is turned off there with a comment saying why, rather than working around it. What a worker
runs: `.claude/agents/tagpup-worker.md`. **A stage ends with one run, here, on its merged trunk, of the tests its owners
named at planning; a feature's last stage runs the whole suite instead**, never beside another run (owner, 2026-12-30,
#6306; 2026-12-31), and only that green whole run lets a release be started; GitHub's nightly run is a safety net no
release waits on (owner, 2026-12-31). The tiers, the flaky re-run and the logs: docs/DEVELOPMENT.md, "Running things".

**The owner runs the apps from an installed copy** (`%LOCALAPPDATA%\TagPup\*.cmd`, made by `scripts/install_app.py`),
with `TAGPUP_HOME` set to the repository: saving a file here changes nothing they are running, and a merge reaches them
only when the app is installed again (`--apply` hands over to the new version without a window, `tagpup.launcher.hand_over`;
docs/DEVELOPMENT.md). Install after a merge without asking (owner, 2026-12-11). A sandbox or test is a home of
its own (`tagpup.config.own_home_environment`): never start a server in the owner's home to measure or test. An app
started from the repository restarts whenever a `.py` is saved, orphaning any indexer: check for one before editing.
Run long indexes through the CLI (`TagPup CLI.cmd`).

## Rules that keep being broken

Each names its one owner and the guard that fails the build when it is broken.
- **Never call `sqlite3.connect`**: `tagpup/store/db.py` owns journal mode, busy timeout, the per-file write lock and the
  retry (`tests/test_db_access.py`).
- **Never call `subprocess` yourself**: `tagpup/core/processes.py` (`start`, `run`, `kill_tree`, `is_alive`) gives every
  child a hidden console (`tests/test_rules_have_one_owner.py`; what the owner does: `tests/test_processes_single_owner.py`).
- **Never import ExifTool into the product**: it is the tests' oracle only; `tests/oracle.py` owns its session (drains
  both pipes, a deadline a command) and nothing in `tagpup/` imports it (`tests/test_rules_have_one_owner.py`).
- **Never load a model on the GPU yourself**: `tagpup/ml/gpu.py`, one process at a time; take a turn through
  `tagpup.runtime` (`begin` for Suggest, `gpu_turn` for the indexer) (#750; `tests/test_gpu_single_owner.py`).
- **Never spell or compare a photo path by hand**: `tagpup/core/paths.py` (`stored()`, `key()`, `sql_equals()`,
  `sql_under()`); in the pages `pathKey` / `samePath` (`web/common/paths.js`) (`tests/test_rules_have_one_owner.py`,
  `tests/frontend/path-helpers.test.mjs`).
- **Never look at a photo path yourself** (stat, exists, isdir, a listing): `tagpup/files/shares.py` (`stamp_of`, `there`,
  `known_stamp`, `folder_state`, `listing`) bounds each look on a share; the pages and jobs ask `services.photos`
  (`tests/test_photo_looks_have_one_owner.py`).
- **A library's settings live in the library**, read through `tagpup.services.settings` and changed only by a journaled
  change; an entry point reads them from the library it was given (`tagpup.runtime.library_settings`); nothing reads
  `config.ini` (`tagpup/config.py` owns only where the libraries are) (`tests/test_config_single_owner.py`).
- **Never convert between a person's name and their tag by hand**: identity is a leaf (`Rowan Thackeray`), the tag a path
  (`People/Rowan Thackeray`): `leafOf`, `rootOf`, `samePerson`, `photoAlreadyHas` in `web/common/vocabulary.js`;
  `tagpup.core.vocabulary` and `taxonomy.person_paths()` in Python (`tests/test_vocabulary.py`, `tag-vocabulary.test.mjs`).
- **A bulk write must tell the index what it wrote**: every file write goes through `file_changes.write_fields`, which
  records what the file holds in its row (`photos.follow_fields`) in the transaction that marks it done
  (`tests/test_rules_have_one_owner.py`, `tests/test_derived_writers.py`).
- **A page's `main.js` only wires it, and starts it at the very end**; each feature is a module in `web/tagpup/` or
  `web/faces/`, the page's mutable state is `state` in `state.js`, a call back up goes through `upper` (`hooks.js`)
  (`tests/frontend/page-state.test.mjs`, `tag-vocabulary.test.mjs`, `tuner-starts-last.test.mjs`).
- **A page's request goes through `web/common/api.js`** (`api.json`, `api.fetch`, `api.image`, `api.url`); a bare `fetch`
  reaches no library (`tests/frontend/database-routing.test.mjs`; one scope per module: `page-modules.test.mjs`).
- **A test's data is made by the code that makes the real thing**: a photo row through `tests/photo_rows.py` (`add_read`,
  `add_unread`), a page's record as the page builds it (#246, #247; `tests/test_fixtures_make_photo_rows_like_the_indexer.py`);
  a test that selects or creates a library runs in a home of its own (`tests/test_tests_have_homes_of_their_own.py`).

**SQL on this library is not SQL on a test fixture.** Hundreds of thousands of faces, most carrying a
6 KB crop, and every one of these has shipped:
- `LIKE` is not equality. It ignores case and reads `_` and `%` as wildcards, so
  `IMG_0001.jpg` also matches `IMGX0001.jpg` -- in an `UPDATE`, other photos change.
- A function on a column (`LOWER(path) = ?`) cannot use its index. Neither can a
  comparison whose collation differs from the index's. (`LOWER(path)` and `LIKE` on a path column fail
  `tests/test_rules_have_one_owner.py`; a collation mismatch has no guard.)
- Never select a BLOB you do not use. `SELECT *` on `faces` is ten seconds cold.
- A query in a per-item loop that answers the same thing each time belongs outside it.
- Check `EXPLAIN QUERY PLAN` against `data/photo_index.db` (read-only, via
  `db.readonly_uri`) for anything that touches `faces` or `photos`.
- Look at real rows before writing a lookup. A fixture seeded through the helper under
  test agrees with the helper, not with the data.

**Never put real names in tests, fixtures, comments or commit messages.** This library is photographs of real people,
many of them minors. Use fictional names of the same shape.

## Before changing behaviour

**Name where each side gets its data.** When two things disagree, find both sources before touching either.
Adjusting a threshold to make two lists agree hides the fact that they were different lists.

**The second fix for one symptom is not a fix** (`add_findings` refuses a third without its guard, #3344); **a decision on where a value is written lists its writers and readers first, and a rule on the value is asked in the one write every writer goes through.**

**Watch an OS-level symptom before fixing it** (a window, a port held, a file that will not delete): run
`tools/watch_resources.py` while it happens (`--seconds N --out f.jsonl` samples TagPup's trees, sockets and the
card; `--sweep` finds orphans) and read which process did it; `tools/watch_processes.ps1` still names who spawned a
window until watch_resources logs spawns. A loop that sleeps has a deadline (`.claude/hooks/no-open-loops.mjs`).

**Wait for the thing itself, never for a time** (owner, 2026-12-30): a test and the product wait on the event, file,
port or state they need, and a deadline only bounds that wait (tests: `tests/waiting.py` `wait_until`, guarded by
`tests/test_no_test_waits_a_fixed_time.py`; the product has no guard yet). A test that passes alone and fails on a busy
machine is broken unless it is a timing test. The full run expects every test to pass: a test written to fail first
fails on its branch only, and none merges failing.

**A one-time command or backfill is briefed with its steady state first**: "a photo added or changed afterwards: which
writer keeps it right, with no command run?" Unless the answer names a command, it is a one-off script that calls that
service, never a copy of it, and is deleted only when its dry run says 0 left, the merge saying so in a line
`<name>: dry run 0 left`; a one-off (a `scripts/` program, or a service only a script calls) never merges over the
budget (`.claude/hooks/merge-budget.mjs`; retros 2026-10-28, 2026-11-13).

**Check the destination before moving data into it.** Re-pointing rows at paths that
already had rows created 233 duplicate faces.

**A write reports what it changed, not what it attempted**; a finding about one closes `fixed` only with `wrote N`
(`tools/add_findings.py`, `tests/test_add_findings.py`).

**Performance work**: a speed claim is a claim about a user action, timed in a real browser in a sandbox, baseline
first. Read docs/DEVELOPMENT.md, "Performance work", before claiming anything got faster.

## Working in few turns

A worker's standing rules (how the work fails, one-way choices, findings, what it runs, its report) are in
`.claude/agents/tagpup-worker.md`; delegate multi-file work to it in a worktree, and the brief says only the task, the
domain and which files are its, plus what is particular to the task. Commit before launching any background agent.
A stage of two or more units is planned and closed by a background `tagpup-orchestrator`
(`.claude/agents/tagpup-orchestrator.md`) and run by the main session as the `tagpup-stage` workflow
(`.claude/workflows/tagpup-stage.js`: each unit on its own, merges as each passes, one test run at the end); the main
session relays, answers, runs the workflow and installs.
- Edit through `tools/patch.py` from a script written with the Write tool, never a shell heredoc (a hook refuses one
  holding an escape), one script per concern (patch, lint, test).
- Before briefing a new tool, script or module, find the existing owner: grep `tagpup/services/`, the MCP server's
  tools and `scripts/`. A feature across two domains is planned first ([docs/plans/README.md](docs/plans/README.md)),
  and each worker launch for it cites `Plan: docs/plans/<name>.md` (`.claude/hooks/plan-first.mjs` refuses one without).
- A brief names how the work fails (interrupted part-way, two at once, a read that fails, the real data's shape (for a file the owner has, its box layout captured as the fixture before the fix), what
  the owner sees) and the scenario the owner works in (rapid clicks, switching library mid-folder, two libraries
  holding one folder, an update while working).
- A one-way choice -- a stamp or migration on the live libraries, anything automatic on the owner's data, a new meaning
  for an existing idea -- is the owner's or the main session's, asked before it is built.
- The agent for the size: `tagpup-worker-small` for a bounded fix, `tagpup-worker` for design and anything touching
  sync, the journal or writes; `tagpup-reviewer` for a branch's first review, `tagpup-quick-reviewer` only after a fix of
  a `wrong`/`data` row; a branch gets each domain's owner, `-integration` only for its own or across two. After any
  change more than one agent made, a reviewer before committing. A one-file fix is often cheapest done directly.
- A number told to the owner about their libraries is one counted this session, not relayed.
- A worker brief is ONE concern, at most three numbered items (`plan-first.mjs` refuses more), names what remains.
- Decide by the rules here and in docs/ARCHITECTURE.md; ask the owner only what they alone can answer. The cheapest
  correct change first: no extra backup, no workaround around the model where the model can be fixed.

## Keeping the project small

Each domain keeps the seven conditions of health by its owner's review of every change ([docs/OWNERS.md](docs/OWNERS.md)):
no reach-ins, no rule written twice, no hidden coupling, no concept that could collapse, no branch without an instance,
scenario tests owned and mapped, no open `data`/`wrong` finding.
A feature is taken one at a time, its live count in the brief, planned by the owners of the domains it touches (a sweep
first, the single place that owns each rule named), built by one worker who checks its diff against the seven conditions,
reviewed once by each owner: it adds no debt, or it is refused.
- **A branch adds about 2,000 lines or fewer, one concern**; a larger piece is cut into merges that each leave the trunk
  whole, a deletion is never over budget (git's `commit-msg` hook, `.githooks/` with `core.hooksPath`, refuses a merge
  commit over it unless an `Over budget: <reason>` line comes with a branch removing as many lines as it adds, or with
  `Plan:` + `Unit:` lines whose plan says `Uncuttable for <unit>: <reason>`; DECISIONS 2026-10-16, 2026-12-18, 2027-01-01).
- **At most two review rounds**, the ownership question ("which single place should own this?") in the second; a round
  after it only for a finding that can change a file or lose data. A finding carries a severity: `data` (can lose or
  corrupt data), `wrong` (a wrong result the owner sees), `low`. Only `data` and `wrong` block a merge; a merge or phase-end report quotes `tools/add_findings.py --open`.
- **One destructive migration in flight at a time**: none new until the last has run on every live library; an additive one that declares its older writer (`schema.Migration`, `tests/test_migrations.py`) rides in any release.
- **A feature's brief states its live count** (under about 20, a one-off script) **and its plan `Unit:`, which the owner decided** (`plan-first.mjs`).
- **Each branch removes at least as many concepts, shims or tests as it adds**, or says why: a merge adding a test file
  net carries `Tests added: <reason>` or `Lifted: <file>`, given by the worker who wrote the tests
  (`.claude/hooks/merge-budget.mjs`, #6307, #6312).
- **Test files are named for what they test, never for a review round** (a `..._followup` is renamed when touched).
- **A special case needs a real instance** (owner, 2026-10-11). Every fallback, compatibility arm, defensive branch and
  'what if' path cites a live count above zero (counted this session, read-only) or the user action, through the real
  writers, that produces it; with neither, the write that could make it is refused at the source and the branch is not
  written. A new `low` finding says `live: N` or `user action:` (a review's: `live: N` above 0, or an action in the
  unit's scenarios; retro 2026-12-30), and `live: 0` closes it `decided` (`tools/add_findings.py`).
- **Tests answer scenarios, not code** (owner, 2026-10-11). A test is a scenario a person lives through (rapid clicks, a
  crash half way, two libraries, an update while working), grouped by domain owner and named for it; a test that only
  restates what a function does is too granular and misses the scenario between functions. New work adds or lifts a
  scenario test, and deletes the granular tests it makes redundant. Every test file has one owner in `tests/owners.py`
  (`tests/test_the_test_map.py`).
- **A `low` finding is fixed or recorded as by design**, with its reason in its own row, closed `decided:` (a
  decision that changes behaviour still gets a DECISIONS row); no third state, no list of accepted debt (owner, 2026-10-15),
  unless nothing can be done until it is reported again or reproduced: then `tools/add_findings.py --watch` moves it to
  docs/watching.md (owner, 2026-11-02). A finding is verified against the trunk, and a live count where it names one,
  before it is reported or briefed.

## Before committing

- One concern per commit. `git add -A` has lumped two together twice; stage by path.
- Every fix gets a test, **run against the old code first** to prove it fails.
- Bulk operations on photos or databases: dry-run by default, `--apply` to write, and back up first.
- Re-read the diff. The spec tests fail on undocumented routes and schema drift.
