# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-11 | wrong: tagpup/services/thumbnails.py _warm_one: `thumbs warm --apply` stops the whole run with "the cache folder cannot be written" when one photo's file could not be stamped again after it was decoded (its share did not answer within 1 s, or it changed): _make keeps nothing then (kept=False), and warm reads every not-kept as an unwritable cache. Seen twice on photo_index today, each right after a share timeout, with the cache folder writable. | open |
