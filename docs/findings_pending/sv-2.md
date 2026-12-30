# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 storage-view SV2 build | low: the plan (docs/plans/storage-view.md, "Contract rows to add") and the SV2 brief put the `storage` -> each folder's owner contract row in "docs/ARCHITECTURE.md's cross-domain table", but ARCHITECTURE.md has no such table: the numbered cross-domain contract table is the Integration charter's (.claude/agents/tagpup-owner-integration.md). SV2 added the row to ARCHITECTURE.md's "Where to look" (concern -> owner -> guard) and no numbered row to the charter, since SV1, SV3 and the hardening stage would each take the same next number in parallel. live: 3 (the three rows the plan names: SV1, SV2, SV3) | open |
| B-2 | 2026-12-30 storage-view SV2 build | low: `storage._disk` asks `shutil.disk_usage` of `recycle_bin.nearest_existing(folder)` (an `os.path.isdir` climb) with no bound: on a share that stops answering each would hold the walk, and the walk's lock, as long as Windows waits, unlike the folders' own listings (`shares.listing`, UNANSWERED). live: 0 (every folder of the owner's home is on C:, counted 2026-12-30 by a read-only walk: 11 rows, one volume); no bound built | decided: no live instance, not built |
