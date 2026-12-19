# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 | low: a key pressed while a candidate's details popover is open (decision-mark.js keyWhileInfo) could decide a card other than the one whose details show (K, X, U act on the selection) or leave the view (Escape). user action: K pressed with the (i) of another card open | y8-candidate-source | decided: any key but a bare modifier closes the popover and does nothing else, so K, X and U decide nothing while it is open; tests/frontend/scenario-a-candidates-source-and-details.test.mjs (V70), 6a4b5e98d |
| B-2 | 2026-12-19 | low: the details popover of a candidate whose account was disconnected or whose source row was removed could go blank. live: 0 (0 of 8 senders' connections removed, 0 of 898 candidates' source rows gone, gather.db read-only) | y8-candidate-source | decided: no branch written; the popover reads what the candidate keeps -- its sender's display name (contributors, never deleted; connected_accounts.remove marks a connection removed) and its source -- through gather_review.cards_of's inner join, so neither event blanks it |
| B-3 | 2026-12-19 | wrong: a video candidate's play mark lies under its decision mark: both at the picture's lower left (style.css .thumbnail-play-mark bottom 8px left 8px, .decision-mark bottom 6px left 6px, the mark drawn after), so a gathering's card does not show it is a clip. live: 93 video candidates of 898 (gather.db read-only). Confidence likely (read from the stylesheet, no browser) | y8-candidate-source | open |
| B-4 | 2026-12-19 | wrong: a stacked candidate's Near match mark covers its select box: the box at the card's upper left (.thumbnail-checkbox-container top 6px left 6px of the card), the mark at the picture's upper left (.gather-near-mark top 6px left 6px, 9px in), the same z-index and drawn later. live: 121 stacked candidates of 898 (gather.db read-only). Confidence likely (read from the stylesheet, no browser) | y8-candidate-source | open |
