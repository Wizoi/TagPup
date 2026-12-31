# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 ra-r5 build (retro action R5) | low: the integration owner's contract table went to a page of its own, `docs/domains/integration-contracts.md`, not a section of `docs/domains/integration.md` (the brief's default): the domain's page is read whole for a domain pass and in a stage's planning, and 84,652 bytes of table there would cost each of those reads what the charter cost each owner run. The new page also writes down the numbering the table already kept: a row keeps its number, a new one takes the next after the last, a removed number is not given again (live: 104 rows numbered 1 to 107, 29, 45 and 52 removed). | decided: a worker's choice the brief allowed ("unless you find a single better one"); the main session may fold it into integration.md at merge |
