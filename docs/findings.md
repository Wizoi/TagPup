# Findings

This file records every review finding, bug report and known problem: what was found, and where it stands. A finding that exists only in a conversation gets lost, and a decision that is not written down gets made again.

**This file holds the open findings.** A closed row (status starting `fixed`, `built`, `decided`, `closed`,
`accepted`, ...) is moved, byte for byte and with its number, to
`history/findings_closed_0001-0250.md` and so on ([index](history/README.md)) -- one file per 250 numbers.
A reference such as "#726" is found by its number there. The owner's decisions are collected in
[DECISIONS.md](DECISIONS.md); the rules that came out of findings are in [INVARIANTS.md](INVARIANTS.md).

- **Add a row when something is found**, before fixing it.
- **Severity** *(owner, 2026-10-09; CLAUDE.md, "Keeping the project small")*: start the Finding with `data:` (can lose or
  corrupt data), `wrong:` (a wrong result the owner sees) or `low:`. Only `data` and `wrong` block a merge; `low` rows are
  batched. Older rows carry none.
- **Status** is one of:
  - `open`
  - `fixed`: give the commit, by its hash or, for a row added in the same commit, its subject.
  - `not reproduced`: say what was tried.
  - `left as is`: say why.
  - `tabled`: say until when.
  - `planned`: give the phase in [ARCHITECTURE.md](ARCHITECTURE.md).
  - `watching`: nothing to do until it is reported again or reproduced *(owner, 2026-11-02)*. The row is moved by
    `tools/add_findings.py --watch N "why"` to [watching.md](watching.md): not counted open, not brought up in a report;
    **read watching.md when an issue is reported**, to see whether it is one of those. A reproduced one goes back here by hand.
- **Queued work** *(owner, 2026-11-24)*: a row whose Finding starts `work:` is work to do or in flight, kept here instead
  of a prose handoff. It never blocks a merge and `--open` does not list it; `tools/add_findings.py --work` does. Its status
  is `queued`, `claimed: <branch> <date>` (`--claim N`, refused when already claimed, closed or blocked; a claim over a day
  old whose branch has no commit in the last day is shown STALE and may be claimed again) or `blocked: #NNNN` /
  `blocked: owner decides <question>`; it closes (`fixed:`, `decided:` ...) and is archived like any row.
  `--note N "text"` appends a dated line to `work/N.md` (never rewritten); closing the row moves the notes to
  `history/work/N.md`. A branch's `B-n` row has no notes: `--take` it first.
  **Who does what**: the main session claims, on the trunk, before it launches a worker (`--claim N --branch <the
  worker's branch>`, committed); a claim made inside a worktree edits this table and conflicts on merge. A worker only
  notes (`--note N`), which writes a file of its own and merges cleanly, and records in a note what did not work and any
  follow-up. When it finishes, its last note is `metrics: agent=<type> model=<m> effort=<e> turns=<n> review-rounds=<n>`,
  so a phase end can tell whether a worker's size and effort paid off (a convention, not parsed). `--work` lists the rows
  that can be started first (`queued`, then `claimed`, then `blocked`; a row blocked on a closed `#NNNN` is shown
  UNBLOCKED and listed with the queued). A session starts with `--work`, not a handoff memory; a handoff is written only
  when a session must stop right now, and says so.
- **Decisions the owner makes** are marked *(owner, date)*. Don't reopen them without a new fact.
- **Never put real names here.** The library is photographs of real people.
- **Numbering is the main session's.** A worker does not number rows into this file (two branches that both do collide on
  merge). It writes `| ? |` rows with `tools/add_findings.py rows.md --branch-file docs/findings_pending/<branch>.md`
  (provisional `B-1`, `B-2`; never write a `B-n` into code or a commit message) and the main session, merging the branch,
  runs `tools/add_findings.py --take docs/findings_pending/<branch>.md`, which numbers the rows after the highest number
  in this file **and the archives**, and removes the file. `tools/add_findings.py --status N "fixed: abc"` sets a status
  (in the archive if the row is there); `--archive` moves the rows whose status closed.
- **A merge carries its own rows** *(retro 2026-12-10, #4267)*: no findings-only commit after it. The main session runs
  `git merge --no-ff --no-commit <branch>`, then one `tools/add_findings.py --take docs/findings_pending/<branch>.md
  --status N "fixed: <the branch's commit>" ... --archive`, stages docs/findings.md, docs/history/ and the removed
  pending file, and commits the merge: its rows numbered, its rows closed and archived in the commit that brings the fix.
  A finding recorded before its fix (a review's, a bug the owner hit) is still a commit of its own.

Findings fixed before 2026-09-23 are in the git log (`git log --grep="^fix"`). This file starts with what was still open or decided on that day.

| # | Found | Finding | Status |
|---|---|---|---|
| 5402 | 2026-12-19 security review of docs/plans/apple-id-source.md | data: any admin may fetch through, sign in again or remove any other admin's connected account: tagpup/services/gatherings.py `_connection` and connected_accounts `access_token`, `remove` and the sign-in-again route read a connection by id alone, and `store.listed` lists every owner's connections to every admin; for an Apple connection that is another admin's whole iCloud library. The single place: `connected_accounts.connection()` and `listed`, owner = the acting admin (DECISIONS 2026-12-19, a connected account is its admin's own). user action: a second admin, made from Users, gathers with the first admin's account id. | open |
| 5411 | 2026-12-20 RH2 build | low: tagpup.ml.gpu.card_use reads who holds the turn through read_holder() -> folder(), which under test (the runner imports the tests package, so TAGPUP_NO_MODEL_WEIGHTS is set) makes a temporary folder of the runner's own: a look made a folder. tools/run_tests.py lists it for the next run (own_home.delete_after_exit) and registers own_home.forget_own_list at exit before gpu's removal, so a killed run's folder is deleted and a whole run leaves no list; the simpler shape is card_use reading the holder without making a folder (gpu is Views and AI's, not this branch's file). user action: every run of tools/run_tests.py. | open: a question for the Views and AI owner |
| 5420 | 2026-12-20 resource health RH3 | low: Windows' process table (Toolhelp32: pid, parent, image) is now walked in two places: `tagpup/core/resources.py` `process_table` (the sweep needs parents) and `tagpup/files/lock_owners.py` `running` (names only). The plan gives listing processes to `tagpup/core/processes.py`; RH3's brief allowed `resources.py` alone, so the walk was written there. live: 2 walks. Fix: move `process_table` into `processes.py` beside `_threads_of`, and have `lock_owners.running` read it (files may import core). | open: needs processes.py and lock_owners.py, not RH3's files |
| 5421 | 2026-12-20 resource health RH3 | low: the test run's holder record is named in two places: `tools/run_tests.py` writes `RUN_LOCK + ".holder.json"` and `tools/watch_resources.py` `run_lock_held` reads the same name (read rather than taking the lock: taking it even for a moment would make a run starting then wait). live: 2 spellings. Fix: `run_tests.HOLDER`, read by both. | open: needs tools/run_tests.py, not RH3's file |
| 5422 | 2026-12-20 resource health RH3 | low: the sweep's kept pids (the servers registry and the live owners of running job_runs rows) are gathered in `tools/watch_resources.py` `kept`, because `tagpup/core` may import neither. RH4's 15-minute sweep in `tagpup/jobs/` cannot import `tagpup.launcher` either (tests/test_layers.py), so it would gather them a second time. live: 1 gatherer (running job_runs rows in the 7 live libraries: 0; registry: 1 server). user action: an index run from the repository's CLI whose console is closed. Fix: RH4 decides the one place both reach. | open: RH4's question |
| 5440 | 2026-12-20 owner, Task Manager | wrong: every TagPup process commits about 2.4 GB it never uses, which the owner sees in Task Manager's commit column and in the machine's commit charge: each running `python -m tagpup.mcp` 2,489 MB private (102 MB resident), the server's imports 2,472 MB, the CLI's 2,463 MB, counted 2026-12-20 on this PC (16 logical CPUs). Not a query: numpy's and faiss's bundled OpenBLAS each reserve a buffer per thread as they load (numpy 6 to 497 MB, faiss to 2,430 MB, scipy +500 MB); faiss reaches the MCP through tagpup/services/search.py, which imports tagpup/ml/vector_index.py. OPENBLAS_NUM_THREADS alone bounds both (1: numpy 15 MB, faiss 23 MB; 4: 112 and 504 MB); only the tests set it (tests/__init__.py), no entry point does. Fix: one owner sets it before numpy loads, first in each entry point (the MCP 1, the server and the CLI 4), the owner's own value kept. | fixed: 80f6e3f5e tagpup.core.math_threads, first in each entry point; the MCP commits 79 MB running (was 2,491), the server's imports 543 (2,472), the CLI's 537 (2,463); I57 fails on the old code |
| 5441 | 2026-12-20 math threads | low: a server started by a launcher of another TagPup version (an install's hand-over, TagPup.cmd of the new copy replacing an older server) is given the launching process's OPENBLAS_NUM_THREADS, which math_threads.use keeps as though the owner had set it: a version that changes WORKING runs its first server on the launcher's number until the next start. user action: install a version whose math_threads.WORKING differs from the running one's. | decided: by design; a launcher of the new copy carries the new copy's number, the cost is one server's thread count until its next start, and telling a parent's number from the owner's would add a second variable for no live case |
| 5442 | 2026-12-20 math threads | low: only OPENBLAS_NUM_THREADS is set, not OMP_NUM_THREADS or MKL_NUM_THREADS as the brief listed: measured, it alone bounds numpy's, faiss's and scipy's OpenBLAS (faiss 2,430 to 23 MB on 1), while torch takes its CPU thread count from OMP_NUM_THREADS (8 here, unchanged by OPENBLAS_NUM_THREADS) and a FAISS search already sets its OpenMP to 1 (vector_index.SEARCH_THREADS). user action: none; a decision of this cut. | decided: one variable, the one that bounds the buffers; torch and FAISS's OpenMP left as they are |
| 5443 | 2026-12-20 review of math threads | low: owner-facing tools that load numpy still ran OpenBLAS on 16 threads and committed the 2.4 GB: tools/doctor.py (imports tagpup.services.inspect), tools/metadata_check.py, tools/watch_resources.py (and tools/run_tests.py through tagpup.ml.gpu); so did scripts/clear_duplicate_captions.py, measure_pipeline_holdouts.py and prepare_test_environment.py. user action: the owner runs tools/doctor.py or metadata_check.py. | fixed: 8be0cc2f4 each owner-facing tool and kept script calls math_threads.use before its first tagpup import (LOOKING; measure_pipeline_holdouts WORKING); scripts/make_scrfd_torchscript.py left, it imports no tagpup and runs in a torch-only venv; the sandbox scripts are #5446's |
| 5444 | 2026-12-20 review of math threads | low: the scenario test starts three programs by name, so a new entry point that loads numpy is never asked. user action: a new tools/ program imports tagpup.services. | fixed: 319ee1ce8 EachProgramSetsItsMathThreadsFirst in tests/test_rules_have_one_owner.py; it listed doctor, metadata_check, run_tests and watch_resources before the fix |
| 5445 | 2026-12-20 follow-up review of math threads | low: scripts/measure_pipeline_holdouts.py calls math_threads.use after `import sandbox`, and sandbox.py has already loaded numpy (tagpup.services.identify), so its own holdout math still runs OpenBLAS on 16 threads and commits about 2.4 GB while the children it starts get 4. user action: running scripts/measure_pipeline_holdouts.py. | fixed: acb10888f its call moved above import sandbox; numpy loads with 4 |
| 5446 | 2026-12-20 follow-up review of math threads | low: #5443 left scripts/measure_identify_faces.py and measure_suggest_folder.py as "importing no numpy", but both load it through scripts/sandbox.py, as do verify_workflow.py and generate_screenshots.py; none sets a number. user action: running any sandbox measurement. | fixed: acb10888f scripts/sandbox.py sets WORKING before its tagpup imports, so every sandbox script and the servers it starts get 4 |
| 5447 | 2026-12-20 follow-up review of math threads | low: the guard's LOADS_NUMPY lists only numpy, faiss, tagpup.services and tagpup.ml, but tagpup.store, tagpup.files, tagpup.runtime and tagpup.jobs load numpy too: tools/audit_dump.py (tagpup.store.write_audit) commits 2.4 GB and the guard passes it; the guard's direct-import limit is not said. user action: the owner runs tools/audit_dump.py. | fixed: acb10888f LOADS_NUMPY adds tagpup.store, files, runtime, jobs; audit_dump sets LOOKING (the guard failed on it before); the docstring says it reads direct imports and not scripts/ |
| 5448 | 2026-12-20 follow-up review of math threads | low: #5443 and #5444 are closed `fixed:` with no commit, and #5443's reason for the two sandbox scripts is wrong. user action: none (the record). | fixed: acb10888f #5443 and #5444 carry their commits and #5443's reason is corrected |
