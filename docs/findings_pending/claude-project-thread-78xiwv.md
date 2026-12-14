# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-13 | data: shared collections: a viewer who owns a collection is shown the name and path of a hidden-tag folder a contributor member added (services.collections.opened kept every zero-count folder for the owner), and the owner's remove of a hidden photo id answers removed: 1, telling it is there. | fixed: 54ac5b69 |
| B-2 | 2026-12-13 | wrong: shared collections: renaming a shared collection to Favorites makes it the owner's Favorites with its members kept: their adds light hearts on the owner's grid, and the pages offer no way to unshare it (the rule was asked only in set_member). | fixed: 54ac5b69 |
| B-3 | 2026-12-13 | wrong: shared collections: nothing tested that a member, even one allowed to make public links or the admin, is refused make, update and address of the owner's collection's link and sees `link: null`; share_links.make resolved the collection for a member before refusing. | fixed: 54ac5b69 |
| B-4 | 2026-12-13 | low: shared collections: GET /api/collections/members gave any collection owner, a viewer at the public door included, the login of everyone holding the library; a name falling back to a bare login showed it too. live: 3 accounts | fixed: 54ac5b69 |
| B-5 | 2026-12-13 | low: shared collections: the Share with family sheet's busy flag outlived the sheet, so a change in a second sheet opened before the first's write returned was dropped silently. user action: change a member, Close, open another collection's Share and change at once | fixed: 54ac5b69 |
| B-6 | 2026-12-13 | low: shared collections: the accounts file was read twice for one Share list and on every collection opened though no name was used. user action: open a collection | fixed: 54ac5b69 |
| B-7 | 2026-12-13 | low: shared collections: a membership outlives its grant (comes back when the grant is restored), a disabled owner's collection stays readable to its members, and anyone may share with anyone without the receiver accepting. user action: the admin removes and restores a grant | decided: by design (plan, As built): the door refuses a member without a grant, the owner sees and can take them off, a restored grant is the admin's own act; a disabled owner's collection stays with its members; sharing inside the family needs no acceptance, Leave is the later answer |
| B-8 | 2026-12-13 | low: shared collections: no test held a Can-view member refused a remove, a member's remove of another's folder item, or a disabled or ungranted account refused as a member. user action: a member demoted to Can view takes items out | fixed: 54ac5b69 |
| B-9 | 2026-12-13 | low: shared collections: memberships and added_by are keyed by login, kept when an asking account is removed; a later account of the same login would inherit them. live: 0 | decided: no live instance, not built (live: 0 members; an asking account holds no grant, so it is never a member) |
