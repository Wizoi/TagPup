# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 resource health RH6 | low: an index child past a ceiling is asked to stop through its stop file (IndexQueue.ask_to_stop), which the indexer reads only at its wait for the card and between its bake's chunks (tagpup_cli.py); in its embeddings phase the ask is not heard and kill_tree comes 60 s on, what the run wrote kept as a power cut keeps it and settled by the file journal at the next start. user action: an index child going past a ceiling in its embeddings phase | decided: the plan's "A write in flight" (ask the way Cancel asks, 60 s, kill_tree); the index's own Cancel leaves a running run alone by design (IndexQueue.cancel) |
| B-2 | 2026-12-20 resource health RH6 | low: the server's watch judges its trees by the production layer's ceilings even when it runs from a checkout and writes its records as layer dev; the development layer's ceilings are the sweep's (an orphan's hour) and hold no private_mb for a server's index child. user action: running the server from the repository | decided: one set of ceilings for a server's children wherever it runs (tagpup/jobs/resource_watch.py, Watch._ceilings_judged) |
| B-3 | 2026-12-20 resource health RH6 | low: the test layer writes no `near` record: a test file's look past half a ceiling is in its peaks and the run's report, and the file either ends past the ceiling, failing, or ends by itself within its 600 s. user action: a test file using half a ceiling | decided: `near` is the production layer's, a long-lived tree the owner is warned of (Needs you); a test file is warned of by failing |
