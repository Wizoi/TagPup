# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 worker, #5386 | low: the page keeps its own copy of when a folder has nothing to analyse (web/tagpup/suggestions.js:71-79 `somethingToSuggest`, "the server's _succeeded"), which no longer agrees with the server's rule (tagpup/jobs/suggestions.py `_done`: a photo analysed with other people than the library knows now is analysed again). In a library view the button is always on, so a held folder is unaffected; a folder the library does not hold (a look) whose photos are all analysed keeps Start Photo Analysis disabled, so a person named since is not offered on its photos. user action: open a folder the library does not hold, Start Photo Analysis, name a face of another folder on the Faces page, open Actions on the first folder again. | open |
| B-2 | 2026-12-19 worker, #5386 | low: decided in the fix: a suggestion saved before suggestions carried the people stamp (`people_known` in suggestions.raw) counts as made with other people, so each such photo is analysed once more at its folder's next Start Photo Analysis (never automatically), and while that run waits for the card its line still counts them done (start's count is of photos with a suggestion; the run's count drops to the photos left once the model is ready). live: 2,599 rows over the six libraries (583, 546, 0, 239, 67, 1,164), counted read-only 2026-12-19. | open |
