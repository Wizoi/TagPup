# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 gather redesign V1 | low: a gathering's card carries no `late` yet: the column `candidates.late` is S2's gather upgrade 4, not on the trunk, so tagpup/services/library_view.py gathering_cards reads none; the card gains it in the read of gather_review.cards_of (its _CANDIDATE) when S2 merges. live: 0 (no gather file holds the column, counted read-only 2026-12-18). | decided: no live instance, not built |
| B-2 | 2026-12-18 gather redesign V1 | low: /api/library/ids and /api/library/cards answer a gathering only to the admin (auth.admin_here, 403 otherwise), but no test drives a viewer at the remote door against them; the rule is the albums' moved verbatim, whose own tests cover it. user action: a family viewer signed in at the remote door opens ?view=gathering&value=3. | fixed: 6121afde test of a viewer and the public-door admin refused, failing without the check |
