# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-05 | low: after an index stopped part way (Cancel, Ctrl+C), a new photo the card had already made a vector of is worked LAST by the next run, not first: `PhotoEmbeddings.keep` gave it a row (mtime NULL, a row nobody read) and its vector, so `photo_fingerprints.owed` gives it (NO_FINGERPRINT, UNEXAMINED) and `work_tier` puts it in the catch-up tier, behind the changed photos and the catch-up before it in the walk (probed in a sandbox: stopped after z1's vector, the next run worked z2, a2, a1, a3, a4, z1). The order only: it is still worked in that run, and nothing is lost; at most the photos since the last recorded batch (PHOTO_CHUNK, 100) a stop. To put it first, `work_tier` would need to tell a row nobody read from a read one, which its reasons do not carry (the plan says None: no row): a question for the plan's owner, not built. user action: stop an index of a folder of new photos part way, then index it again | open |
| B-2 | 2026-12-05 | low: in `tagpup_cli.py index` a photo among images_to_process that `owed` does not list is taken as new (`work_tier(None)`), though a photo with a row whose own stamp does not describe its file while its vector's does is also neither owed nor current, and would be sorted first. live: 0 (counted read-only in photo_index, kr-track, renton_parkrun, mu_dance and MVYSO: 0 rows with mtime NULL; the only rows whose stamp differs from their vector's, 19 in photo_index, are all newer than the vector: owed STALE) | decided: live 0, no branch written |
