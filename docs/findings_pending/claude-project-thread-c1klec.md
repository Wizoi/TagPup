# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | low: a home file of its own schema is opened and made whole the same way three times: `store/usage.py` read/write, `store/collections.py` read/write (copied in collections cut 2), and the accounts store; one helper in `tagpup.store` could own "a home file, its version, made whole by its first write". user action: none needed, the copies agree today | Collections cut 2 | open |
| B-2 | low: decided in collections cut 2: a folder item is followed by its path only, and shown missing (count 0, with Remove) once the library holds no photo under it the asker can see; nothing else that names a library folder by path follows a rename (folders are derived from photo paths; added_folders keeps its path). For a viewer a folder whose photos all became hidden shows as missing under the name they added it by. live: 0 (no collection yet) | Collections cut 2 | open |
| B-3 | low: decided in collections cut 2: at this PC with no admin account the collections routes refuse with a sentence (services.collections.NO_ONE) rather than keep collections under a fixed this-PC owner, which would need a one-way move to the admin once one is made. user action: a fresh install with no accounts opens Collections | Collections cut 2 | open |
