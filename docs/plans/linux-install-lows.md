# The linux-install lows: seven closed in one stage, the Windows start check planned apart
Status: planned 2027-01-02; seven units, NB NR NW NS NU NH NA, one stage (tagpup-stage); no route, no reply shape, no
schema, no migration, nothing written to a library. #6848 (the Windows host checks a version against its release at
start) is not in this stage: it waits on the owner's answers and gets a plan of its own.
Live count: code counts on trunk 130b16a8f (2027-01-02), read by this plan's orchestrator. No live Linux server or
container (the owner's WSL2 harness only), so every row but #6845 is a user action in the linux-install scenarios.
- #6828: `.claude/hooks/merge-budget.mjs` `judgeCommit` skips the page and test-file rules for a merged ref already in
  `main` or `origin/main`, never the line count or the one-off rule. user action: `git merge origin/main` in a branch
  more than the budget behind.
- #6846: `tools/run_tests.py` `SETTLE = 1.0`: a process still ending 1 s after its file ended is a leak. user action:
  a stage end's run on a busy machine (8 such records on 2027-01-01, none left at the run's end).
- #6845: `tests/test_no_test_waits_a_fixed_time.py` `_sleeps_in` reads `time.sleep`, a bare `sleep` and `Event().wait`,
  not `page.wait_for_timeout`; live: 4 loops that wait a time in `tests/test_a_gathering_s_cards_in_a_browser.py` and
  `tests/test_a_photo_never_analysed_says_where_to_start_in_a_browser.py` (the two files BT1 named are mended).
- #6835: `tagpup/services/sync.py` `could_not_look` says a first sync of a root (every folder not looked at a root not
  yet recorded) as `recorded_runs.SHARE`, whose meaning and next step name a share asleep; `web/activity/sync.js`
  `notLookedAt` reads `folders_not_looked_at` only. user action: the first whole sync of a root on a Linux server.
- #6850: `tagpup/deploy/updater.py` `_stage` downloads the zip before `install.install` refuses a lock not the image's
  (`attestation.needs_a_newer_image`); release.json beside the zip carries `locks` (`scripts/build_release.py:167`).
  user action: an update in a container to a release whose lock changed.
- #6851: `tagpup/deploy/host.py` (:814) stops with "No version before it is kept ..., so nothing was started" and names no
  way out, while docs/CONTAINER.md ("When a start refuses") says the sentence names the fix. user action: a restart
  after a file in the app volume changed, the last update steady.
- #6862: `tagpup/deploy/account.py:58` `WindowsFacts` defaults groups, privileges and the domain role; no product caller
  leaves them out (`token_facts` names all five); the test callers that do: `tests/not_elevated.py` `FACTS`, and
  `facts=(..., False)` in `tests/test_a_release_is_installed_whole.py` (1) and
  `tests/test_the_host_keeps_the_server_running.py` (4). user action: none.
Domains: Integration and apps (the guards, the runner, deploy, the Activity page), Files (sync), Views and AI (two
browser scenario files).

Decision for NB, NR, NW, NS, NU, NH, NA: owner, 2027-01-02: "Let's close those remaining items" (the eight open lows of
linux-install; #6848 planned apart, its one-way choices asked first; relayed by the main session 2027-01-02).

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| a trunk merged into a working branch is not the branch's own | `.claude/hooks/merge-budget.mjs` `judgeCommit`'s `inTrunk` | Integration | existing, now skips the line and one-off rules too |
| when a process a file left is a leak | `tools/run_tests.py` `_file_record`, its wait bounded by a deadline, not judged at it | Integration | existing |
| a loop that waits a time in a test | `tests/test_no_test_waits_a_fixed_time.py` `_sleeps_in` | Integration | existing, reads `page.wait_for_timeout` |
| why a sync did not do its work | `tagpup/services/sync.py` `could_not_look`; the kinds' words `tagpup/services/job_runs.py` `FAILURES` | Files; Integration | existing; a first sync of roots is `WAITED` |
| what the Activity page says a sync did not look at | `web/activity/sync.js` `notLookedAt` | Integration | existing, reads `roots_not_recorded` |
| whether a release can run on the image | `tagpup/deploy/attestation.py` `needs_a_newer_image` (the install's, unchanged) and the updater's choice before download | Integration | existing; the updater asks release.json's lock hash first |
| the way out of a container stopped at its start | `tagpup/deploy/host.py`, the stop with no version before it; docs/CONTAINER.md "When a start refuses" | Integration | existing sentence names it |
| a token's facts | `tagpup/deploy/account.py` `WindowsFacts`, every field named by every caller | Integration | existing, defaults gone |

## The units
- **NB** (#6828; tagpup-worker-small; Integration): `judgeCommit` judges no rule of a merged ref already in `main` or
  `origin/main` (a trunk merged into a working branch); that branch's own lines are judged when it merges into the
  trunk. The hook's doc comment says so; `tests/frontend/merge-budget.test.mjs` has the scenario.
- **NR** (#6846; tagpup-worker-small; Integration): the leak judged by the process ending: the wait for what a file left
  is bounded by a deadline (STOP_WAITS or a named one of about that length), a pid no longer in the job is ended, and
  only what still runs at the deadline is a leak; `tests/test_run_tests_keeps_failures.py` has the scenario.
- **NW** (#6845; tagpup-worker-small; Integration's guard, Views' files): the guard reads `page.wait_for_timeout(n)` in a
  loop's own body as a loop's sleep; the 4 loops wait on what they need (a locator, `wait_for_function`, the request
  seen) and keep any frame's wait for a screenshot outside the loop or with its `# wait:` reason. `networkidle` is a wait
  on the network's state, bounded by Playwright's deadline: decided, no guard.
- **NS** (#6835; tagpup-worker; Files, Integration): when every folder a sync did not look at is under a root not yet
  recorded, `could_not_look` returns a `WAITED` failure with M3's sentence (the next run settles it, never Needs you;
  `FAILURES[WAITED]`'s meaning names a first sync of a root too); a mix keeps `SHARE`. `notLookedAt` says the roots not
  recorded apart from the folders not looked at. Lifts `tests/test_the_admin_syncs_a_library_from_its_row_in_a_browser.py`
  (V81) and `tests/frontend/activity-page.test.mjs`.
- **NU** (#6850; tagpup-worker; Integration, security): in a container the updater does not download a release whose
  release.json `locks` hash for the variant is not the image's lock's: the check's state says "needs a newer image"
  and the fix (`attestation.NEWER_IMAGE`), nothing fetched. release.json only chooses what to download: the install's
  own check is unchanged.
- **NH** (#6851; tagpup-worker-small; Integration): the stop with no version before it names the way out (pull the image
  again, or remove the app volume, docs/CONTAINER.md "When a start refuses"), matched by the doc.
- **NA** (#6862; tagpup-worker-small; Integration, security): `WindowsFacts` has no defaults; every test caller names
  the five facts (`tests/not_elevated.py` `FACTS` one place the tests share).

Order: NA after NH (both change `tests/test_the_host_keeps_the_server_running.py`); every other unit shares no file.
Each lifts an existing test; no scenario id is added.

## How it fails
- NB: a working branch merging the trunk is let through whatever the trunk adds; that branch merged into the trunk is
  still judged on its own lines (MERGE_HEAD not in main); a ref missing (no origin/main) counts as not in the trunk.
- NR: a process that never ends is still a leak at the deadline, named; a listing that fails claims no leak (as now);
  a run of many files is not slowed when nothing is left.
- NW: the guard fails a loop that waits a time, passes one that waits on a locator; a screenshot's frame wait has its
  reason on its line.
- NS: a first sync of two roots, one also holding a share asleep: SHARE, both sentences; the daily run is still tried
  again within the hour; an older TagPup reading the run reads a kind it knows.
- NU: release.json with no `locks` entry for the variant is not taken (every release newer than a running version
  carries one); a lying release.json only makes the updater skip or download, never install; outside a container
  nothing changes.
- NH: a version refused with one before it kept still starts that one (unchanged).
- NA: a caller passing two facts fails at once, not later as a domain role of False.

The owner's scenarios: a worker merging the trunk into a long branch (NB); a stage end's run on a busy machine (NR); a
browser test on a busy machine (NW); a new Linux server's first daily sync, read on the Activity page (NS); an update
from the Update page of a container when the new release needs a new image (NU); a container restarted after its app
volume changed, read in `docker compose logs` (NH).
