# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 faces-four-tabs cut 3 | low: the Undo bar's undo put back only cards the grid had drawn: a face named or excluded while its card was not drawn (beyond the first screenful, or on another band tab behind a decision) came back on the server but not on the page. user action: Y on a decision whose faces sit on the grid's Maybe tab, then Z. | fixed: 7d9a8892 and bd1f61d6: removeFacesFromGrid keeps an undrawn face's record and putFacesBack restores it; the decision view puts back a decided face of another tab (faces-one-decision-at-a-time, the Undo scenario) |
| B-2 | 2026-12-12 faces-four-tabs cut 3 | low: a decision is held while its write is on its way (buttons and keys), not drawn ahead optimistically with the write queued behind; on a share a large group's Yes waits for its files. user action: Y on a group of many photos on a share. | decided: one write at a time, as state.writing holds the selection bar; the next decision's crops are asked for ahead so it shows the moment the write ends; no queue to reorder an Undo against |
| B-3 | 2026-12-12 faces-four-tabs cut 3 | low: Not a person excludes with no reason question and no Ignore Cluster confirmation, and Someone else naming an existing person asks no "Are you sure"; the grid's buttons ask both. user action: N or S on a decision. | decided: one key is one decision, each undone by Z (History's undo); the reason is the server's default, not a person; a name no tag has is still asked about before a tag is made |
