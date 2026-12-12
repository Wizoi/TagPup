# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 public links viewer | low: photos.width/height are stored before the Orientation turn (images.picture_size), so any public use of them gets a sideways-stored photo's shape wrong. user action: share a photo stored on its side. | decided: the share page takes each photo's shape from its upright grid picture; /data carries no sizes |
| B-2 | 2026-12-12 public links viewer | low: the browser test of the share page skips where Playwright has no Chromium, and the GitHub workflow installed the playwright package but not its browser, so the nightly run skipped it. user action: the nightly run. | fixed: bc575800 The nightly run installs Playwright's Chromium |
| B-3 | 2026-12-12 public links viewer | low: the plan's "The viewer" still described the big gold band and a date range; the page now has a slim strip and no dates. user action: read the plan. | fixed: bc575800 the plan's viewer is described as built |
