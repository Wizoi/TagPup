# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-16 event gathering wave 4, walking the owner's path after install | data: a finished gathering kept taking guests' files: `gatherings.finish` left its drop link open and `drop.lookup` asked only the link's closing instant and closed_at, so the guest's page still said the link was open and took files; a finished gathering's candidates are wanted by nothing (gather_imports.unwanted), so each was never reviewed and was swept away while the guest was told it was sent. Live (read-only, this task): 1 gathering, finished, with a drop link, closed by hand since; 0 drop candidates in finished gatherings. | fixed: 761e7a724 (finish closes the link in its write; lookup, chunks and the list read finished_at with the link; make and reopen 400; the three drop scenario tests failed on the old code) |
| B-2 | 2026-12-16 event gathering wave 4, walking the owner's path after install | low: after a OneDrive source finished (Done, its files taken in), the Add source panel still said "Fetching the photos of ... from OneDrive": the panel's adding sentence stayed after the source it started was done or stopped (web/workbench/gather-add.js). user action: add a OneDrive source and wait for it to finish with the panel open. | fixed: 7c90ba792 (the V55 case failed on the old gather-add.js) |
