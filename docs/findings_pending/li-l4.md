# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install L4 build | wrong: `tagpup_cli._stop_after_this_photo` (tagpup_cli.py, `kinds = (signal.SIGINT, signal.SIGBREAK)`) names `signal.SIGBREAK`, which Python's signal module has only on Windows: on a Linux server a CLI run that stops after its photo raises AttributeError before it begins; its sibling above (`_break_is_an_interrupt`'s `hasattr(signal, "SIGBREAK")`) already asks. No linux-install unit lists tagpup_cli.py. user action: `tagpup_cli.py index` on a Linux server. | open |
| B-2 | 2027-01-01 linux-install L4 build | low: tests/test_a_clip_converted.py `test_an_ffmpeg_that_ended_before_it_joined_this_process_is_said_failed_never_raised` tests a case the Windows arm of `processes.start(end_with_this=True)` no longer makes: ffmpeg is started suspended and put in this process's job before it runs (as `start`'s `job`), so it cannot end before it joins, and the test's mock of `end_with_this_process` is never reached; it passes on nothing. Its owner deletes it (the FAILED-by-exit-code half is what any clip refused at once shows). live: 1 test. | open |
| B-3 | 2027-01-01 linux-install L4 build | low: off Windows `processes.end_with_this_process(pid)` now raises OSError for a child `start()` did not start with `end_with_this` (nothing can ask PR_SET_PDEATHSIG of a process after its start), where it returned having done nothing; its one other caller, tests/oracle.py's ExifTool (pyexiftool asks PR_SET_PDEATHSIG itself), would raise on Linux. live: 0 (no test_on_linux file reads a photo through the oracle; the Linux job runs only those). | decided: live 0; the oracle's owner skips the call off Windows when a Linux test first needs the oracle |
