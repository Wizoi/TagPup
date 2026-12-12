# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 | wrong: Faces quick wins: Unmatch, Exclude and Restore work once a page load: updateMatchingSelectionUI no longer resets `disabled`, which assign.js sets on each write. | open |
| B-2 | 2026-12-12 | wrong: Faces quick wins: Assign Cluster in the Ungrouped bucket asks for a name in the Assign field, now hidden with the selection bar when nothing is selected. | open |
| B-3 | 2026-12-12 | wrong: Faces quick wins: a folder's "left / total" sums only the listed photos, so its total changes with Show matched (photo_index: 1,873 of 2,213 folders; one reads 125 / 197 off and 125 / 507 on). | open |
| B-4 | 2026-12-12 | low: Faces quick wins: the lone-faces note still says these resembled nothing beside the ranked heading "On their own". user action: open any person with named faces in Name faces | open |
