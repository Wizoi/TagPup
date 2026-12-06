# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-05 | low: an index phase's progress line in its run's log (indexing.PhaseLog, #3646) is due when a minute AND a hundredth of its photos have passed (runs.Paced, the rarer of the two, as the sync's walk is paced): an index of photo_index's 60,390 photos at 2 a second logs about two hundred lines in its eight hours, and its last line can be about five minutes old (a hundredth is 604 photos, 302 s); the live position stays the run's row (job_runs.tell, every 10 s) on the Activity page's Now. user action: the owner opens Logs for a long index | decided: the log's size bounded before its freshness; the row says where it is now |
| B-2 | 2026-12-05 | low: the picture review's progress lines (#3646) are paced on the machine's clock (runs.Paced's time.monotonic), not on the review's `clock` argument, which is its budget's: a test of the budget counts each look at that clock, and a progress look would spend one. user action: the owner opens Logs for a picture review | decided: two clocks, each named in a comment where it is used |
| B-3 | 2026-12-05 | low: a snapshot logs its start and its end and nothing between (#3646): the copy is one step of the backup API (db.copy_database), with nothing to say part way; photo_index's last 20 snapshots took 24 s at the median and 174 s at most (job_runs, counted 2026-12-05). user action: the owner opens Logs for the snapshots job | decided: start and end lines only |
