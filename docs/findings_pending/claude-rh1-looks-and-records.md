# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 resource health RH1 | low: scripts/sandbox.py's Sampler parses nvidia-smi's CSV itself (utilisation and memory every interval, `_card_line`) beside `gpu.read_card` (memory used and total, the pids on the card, one look): two readers of nvidia-smi's answer. live: 1 (the Sampler, a measurement tool) | decided: two different questions (a stream of utilisation over a measurement, one look at the card's memory and processes); joining them would put a stream's shape in gpu.py. Worth asking again when RH3's tools/watch_resources.py samples the card |
| B-2 | 2026-12-20 resource health RH1 | low: decided in RH1, not copied: a snapshot's `handles` and `threads` are the most in one process of the tree and its `private_mb` the tree's sum, because the plan's ceilings are worded "in one process" and "of a tree"; a graph of a tree of several processes shows its largest process's handles, not their total. user action: none (no caller yet) | decided: the record holds what the ceiling judges (resources.snapshot, resources.over) |
| B-3 | 2026-12-20 resource health RH1 | low: decided in RH1: the TIME_WAIT churn ceiling (1,500 a minute, two samples running) is judged as the TIME_WAITs on the tree's ports divided by two minutes (TcpTimedWaitDelay unset here: 120 s), since netstat cannot tell a new TIME_WAIT from one a sample saw already. user action: none (no caller yet) | decided: resources._churn; RH5 measures and may move the value |
| B-4 | 2026-12-20 resource health RH1 | low: the test file's wall time, 600 s, is in resources.CEILINGS and still in tools/run_tests.py FILE_TIMEOUT until RH6 makes the runner read it (the plan's order; run_tests.py is not RH1's file). user action: changing one of them | decided: held equal by tests/test_what_a_tree_uses_is_looked_at.py until RH6 moves it |
