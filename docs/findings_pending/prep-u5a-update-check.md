# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-27 server-prep U5a | low: a home with no library yet never runs the job `updates`: a job not run per library is claimed in the home's first library by name (`recurring._record_library`, "no library" otherwise), so a server installed (U6) before its libraries are copied (U7) checks for no update until they are. user action: U6 run on the server before U7's copy | decided: U7 follows U6 on the move's evening, and the installer itself installs the latest release; a claim with no library would be a second claim mechanism beside `job_runs` |
| B-2 | 2026-12-27 server-prep U5a | low: a release whose own `--check` fails on this machine (launcher.starts, ffmpeg missing, say) is downloaded, verified and checked again at every check, every ten minutes, said on the third in a row (`updater.SAY_AFTER`); nothing remembers a refused release. user action: a release published whose check fails on the server only | decided: tried again on purpose, so a machine fixed since (ffmpeg installed) takes it with no command; a release is the code alone, a few MB, and its environment is built once per lock |
