# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 tuner names | low: live: 90 files named the Faces page "tuner" or "TagTuner" (classes, helpers, test names, comments) after it became a page of TagPup on 2026-12-11. Renamed to the Faces page's name in one mechanical commit. Kept on purpose: the `tagtuner.*` localStorage keys (a browser's saved choices), the "tuner" port key in the launcher records the hand-over tests build, TagTuner.cmd/.lnk and tagtuner.ico in the installer's retirement and its test, the tagtuner log file name, DECISIONS and history. | fixed: renamed |
