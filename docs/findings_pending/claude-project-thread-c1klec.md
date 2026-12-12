# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | low: a home file of its own schema is opened and made whole the same way three times: `store/usage.py` read/write, `store/collections.py` read/write (copied in collections cut 2), and the accounts store; one helper in `tagpup.store` could own "a home file, its version, made whole by its first write". user action: none needed, the copies agree today | Collections cut 2 | open |
| B-2 | low: decided in collections cut 2: a folder item is followed by its path only, and shown missing (count 0, with Remove) once the library holds no photo under it the asker can see; nothing else that names a library folder by path follows a rename (folders are derived from photo paths; added_folders keeps its path). For a viewer a folder whose photos all became hidden shows as missing under the name they added it by. live: 0 (no collection yet) | Collections cut 2 | open |
| B-3 | low: decided in collections cut 2: at this PC with no admin account the collections routes refuse with a sentence (services.collections.NO_ONE) rather than keep collections under a fixed this-PC owner, which would need a one-way move to the admin once one is made. user action: a fresh install with no accounts opens Collections | Collections cut 2 | open |
| B-4 | low: decided in collections cut 2's pages: the panel asks /api/collections?photos= only for a selection of up to 200 photos, the most library_view.read_ids reads (MAX_CARDS); beyond that it lists the collections without saying which hold the selection. The route's SPEC line does not name the 200. user action: select more than 200 photos in a library view | Collections cut 2 pages | open |
| B-5 | low: decided in collections cut 2's pages: a folder opened from the disk (?path=) has no Collections section in its panel: its photo records carry no ids (services.photos gives an id to a clip only), and the add route takes ids. user action: open a folder from the disk and select photos | Collections cut 2 pages | open |
| B-6 | low: collections cut 2's pages left out "Add this folder to a collection" in a folder's Actions menu for the branch's budget; /api/collections/add takes {id, folder} and nothing in the pages sends it yet. user action: none until it is built | Collections cut 2 pages | open |
