# After the admin redesign: a test never reaches the owner's home, test leaks leave Needs attention, and people read "address"

Status: built 2026-12-25 (tests-own-home 9d6a9f460, test-warnings c52465f8f, address-wording 8a048837f). Three units on their own; no migration; no product file shared between them.

Live count: of 495 `tests/test_*.py` files, 330 make no home of their own. The 307 of them that open no
browser were run one by one by plain unittest in a scratch home, an audit hook naming what each opened there
(2026-12-25): 8 reach the home. Three upgrade an older accounts file as they build the app
(`test_roots_ingress_keys_cover_the_routes`, `test_shared_taxonomy_routes`, `test_spec_accuracy`; `create_app` calls
`open_accounts` at every door, so TAGPUP_REMOTE_HOSTS is not needed for it); three write run logs into `data/logs`, two of
them graphics-card tickets too (`test_a_row_describes_its_file_one_way`, `test_one_photo_whatever_its_spelling`,
`test_reindex_keeps_face_decisions`); two read the resource ceilings (`test_coverage_map`,
`test_run_tests_keeps_failures`). The other 23 open a browser and were not run. Test-layer warnings: 8 of the 11 things
Needs attention held on 2026-12-24 (#5770). Address: about 40 texts, in 11 page files and 5 server files.
Domain: Integration and apps (all three). The Data owner reviews tests-own-home (the accounts file, what a home is); the
security reviewer reviews address-wording (texts of sign-in and accounts).

Decision for tests-own-home: finding #5842 (wrong) of 2026-12-25, a defect that reached the owner's live accounts file;
the main session's brief of 2026-12-25 says the owner agreed to it (the DECISIONS row of that day does not name it).
Decision for test-warnings: DECISIONS 2026-12-25 ("Agree with recommendations"; reopens #5770).
Decision for address-wording: DECISIONS 2026-12-25 ("Agree with recommendations"; #5840).

**Until tests-own-home is merged and in the worktree at hand, nobody (worker, reviewer, merge) runs a test by plain
`python -m unittest`, from the main checkout or a worktree, unless TAGPUP_HOME is a scratch home: run
`tools/run_tests.py <files>`.** #5842 is what happens otherwise.

## tests-own-home: a test run's home is never the owner's (#5842)

`tagpup.config.home()` is where every data path starts, and it falls back to the code folder. `tools/run_tests.py` gives
each file a home; plain unittest gives none. Two places, each owning one half:

- **Refused at the source, `tagpup.config.home()`**: in a process whose own main program is a test run (unittest, or a file
  in `tests/`), with no mark that a test home was given, it raises one sentence naming the command to use. This is what
  holds for every way of running a test, one not thought of included.
- **Given, `tests/__init__.py`**: such a process with no mark gets a temporary home (`own_home_environment`, deleted by
  `tests/own_home.py`'s reaper) before anything reads one, whatever TAGPUP_HOME it inherited. So `-m unittest tests.X` and
  `discover -s tests -t .` simply work.

The mark is one variable, set by whoever makes a test's home (`tests/__init__.py`, `OwnHome`, `run_tests.file_env`) and
inherited by the processes a test starts. An inherited TAGPUP_HOME is not a mark: the installed launchers set it to the
owner's. "Is this process's main program a test run" is one function in `tagpup/core`, taken out of
`tagpup.ml.under_test`, which calls it; the inherited no-weights flag is no part of it. `run_tests.file_env` uses
`own_home_environment` too: today TAGPUP_REMOTE_HOSTS, TAGPUP_PUBLIC_HOST, TAGPUP_ALLOWED_HOSTS, TAGPUP_SERVERS and the
rest reach each file from the shell.

No test needs the checkout's data: `run_tests` gives each file an empty home and they pass. A test that reads the code
reads it by its own path.

Not caught by the rule, and shown not to be: the runner itself (it imports `tests`, and its main program is no test), `tools/covered_unittest.py`, `tools/timed_unittest.py`,
`tools/metadata_check.py`, `tools/test_map.py`, `scripts/sandbox.py`, the apps and the CLI. `own_home.py --reap`'s main program is a
file in `tests/`, and the runner starts it with no mark: so the refusal is inside `home()`, asked when a path is wanted,
and never at an import. `tests/__init__.py` imports `tagpup` and `own_home` only when it has a home to give:
`tests/test_a_test_run_takes_its_turn_and_leaves_nothing.py` copies it alone into a folder with neither. The one test of
the fallback to the code folder, in `tests/test_config.py`, empties the environment and so the mark: it proves the
fallback in a process that is no test.

The proof runs only in a scratch copy of the code with a planted accounts file of an older version in its own `data/`.

## test-warnings: Needs attention holds no test-layer warning

One rule where a warning is shown, `resource_health._shown`, which `warnings()` and `dismiss()` both ask: a record of the
layer `resources.TEST` makes no warning. `activity.attention` reads `warnings()` alone, so Needs attention and the count
on Admin follow. `dev` and `prod` warn as before.

Findable: Status, Resources is unchanged (`graphs()` does not ask `_shown`). A test's leak, kill, unexpected port or
child is a mark on the graphs and a line in "Marked on the time line", under Testing, with the `test` button to see
that layer alone; near a ceiling and growth are the graph's own line. A mark of a test cannot be dismissed any more and
goes with its record after 7 days; one dismissed before stays drawn dismissed. A mistyped `ceilings.json` is still told:
the server's own look writes the record as `prod`. A dismiss of a test's key, from a
page open since before, answers `dismissed: 0`, as for any warning no longer shown.

## address-wording: what a person reads says "address"

Owner of the words in the pages: `web/common/doors.js`; on the server: one mapping beside `PUBLIC_DOOR` in
`tagpup/services/accounts.py`. Every other place asks one of the two or is a plain sentence.

- Words: "This PC", "private address", "public address". The tab is **Sign-in and addresses**; its hash
  `#admin/people/signin` stays, so links and bookmarks work.
- Tables: section "Addresses", columns "Address" (its name) and "Answers at" (what it is reached by); a person's sessions
  "Signed in at" and "From"; the filter "Any address". No sentence says "address" for two things at once.
- Stored events keep what they hold. New ones are written with "address"; an old one ("signed in at the public door",
  "door remote") is turned to the same words as it is shown, by one function in `doors.js` that `eventWords` calls.
- Not renamed: names in code, css classes, ids, `data-*`, hashes, API keys and values (`door`, `doors`, `doors_since`),
  routes (`/s/<token>/door`), headers, login keys ("... at door ..."), and log lines, which are not a page's text.

## Closes

The merge of each unit closes what it answers, with `tools/add_findings.py --status`: tests-own-home #5842, address-wording
#5840. test-warnings reopens and answers #5770, already archived: its row gets a line saying so.
