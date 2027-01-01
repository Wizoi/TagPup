# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install L8 | low: the brief's "a key that lies on a volume's device" is read by `tagpup/core/sealing.py` as: the key file's st_dev equals its folder's, so a key kept as a file of a volume or of the image is refused and only a key mounted on its own (a compose secret at /run/secrets/tagpup-key) is taken. A decision of this unit, not copied from the plan: the main session or owner confirms the reading. user action: the owner puts the key file on the server as the install says. | open |
| B-2 | 2027-01-01 linux-install L8 | low: an iCloud album link is sealed for its purpose only (identity ""), not bound to its source row as a connected account's token is to its connection: its writer (`tagpup/services/gatherings.py`) and reader (`tagpup/services/gather_fetch.py`) would have to pass the source's place, and they are not this unit's files. live: 0 album-link sources. | decided: no live instance, not built |
| B-3 | 2027-01-01 linux-install L8 | low: docs/SERVER_SECURITY.md still says a connected account's tokens are sealed with Windows DPAPI in `tagpup/core/dpapi.py`; the module is now `tagpup/core/sealing.py` and seals by a key file off Windows. Not this unit's file (the security page's). live: 1 line. | open |
| B-4 | 2027-01-01 linux-install L8 | low: `tagpup/core/sealing.py` imports `cryptography`, which requirements.txt does not name: it arrives only as a dependency of `webauthn` (requirements-test.txt names it for the tests). A product import should be named where the product's packages are; requirements.txt is not this unit's file. live: 1 import. | open |
