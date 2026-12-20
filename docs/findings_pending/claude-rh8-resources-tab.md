# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 RH8 resources tab | low: the plan says the Resources tab shows "the last `ceilings` record" beside the limits in force; a `ceilings` record is written only when what is ignored changes and never when the file is fixed, so the last one can say an entry is ignored after the owner corrected it. The tab shows the file's ignored entries as read now (resource_records.ceilings_read, which writes nothing) instead. user action: fix a mistyped entry in ceilings.json and open Status. | decided: the tab reads the file now; the `ceilings` record stays Needs you's event (resource_health.WARNED) |
| B-2 | 2026-12-20 RH8 resources tab | low: .claude/agents/tagpup-owner-integration.md's Scope still says resource_health's warnings are "told on Needs you and the batch strip"; RH8 removed the strip line (owner, 2026-12-20: Status page only). The charter is not a worker's file. live: 1 (one phrase in one charter line). | open: the main session changes the phrase to "told on the Status page" |
