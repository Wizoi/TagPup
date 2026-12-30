# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 fix-6187-cap worker (GitHub run 52812324554, tier=all on e33f621bf) | low: two requests for one photo's thumbnail at once can fail the second on Windows: in the pool, `tests/test_thumbnails.py` TwoAtOnce got one answer of two (`2 != 1`), the second thread raising `PermissionError` [Errno 13] from `thumbs._read`'s `open` of the entry the first had just put in place (`os.replace`); `_read` catches FileNotFoundError and NotADirectoryError alone, so `services.thumbnails.serve` raises and the page gets no picture for that request. Passed alone on the same run. Which process held the entry (the writer's rename, the runner's scanner) is not known. user action: two requests for one photo's thumbnail at once (the grid and the photo page asking together), under load | open |
