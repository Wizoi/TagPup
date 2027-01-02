# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-02 windows-start-check WA | low: a refusal of `tagpup/deploy/attestation.py` carries one of four kinds, not the brief's two: DIFFERS (a file not the release's, an extra file, a link, gh refusing), UNREADABLE (a read that fails: a `__pycache__` held, gh missing or past its time, a signer file unreadable), BELOW (under the floor) and LOCK_DIFFERS ("needs a newer image"), so RB reads "below the floor" and "lock not the image's" from the kind and writes no second classifier of the sentence; user action: an update refused at a start (the plan's scenario). | decided: four kinds, RB's way out by kind (tests/test_a_release_is_installed_whole.py) |
| B-2 | 2027-01-02 windows-start-check WA | low: the trust folder's name `trust` is spelled once, `tagpup.deploy.TRUST`, which scripts/install_app.py --service (the installer's hand-over) imports, so there is no second spelling for a test to hold equal as the brief asked; `without_bytecode` says Windows' or a container's way out by the trust it is given (an Image or a Trust, as `signer_of` and `below_the_image` do), not by `os.name`, so a container's host tested on Windows keeps its words; user action: Install-TagPup.ps1 run as administrator. | decided: one constant; words by the trust given |
